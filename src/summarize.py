import csv
import json
from collections import defaultdict
from pathlib import Path
from scipy import stats
from src.config import EXPERIMENTS_DIR, MODELS, CONDITIONS
from src.templates import CONDITION_META


def run_summarize(name: str):
    """Generate summary statistics from experiment results."""
    exp_dir = EXPERIMENTS_DIR / name
    plan_path = exp_dir / "plan.csv"

    if not plan_path.exists():
        raise FileNotFoundError(f"实验计划不存在: {plan_path}")

    with open(plan_path, "r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    completed = [r for r in rows if r["model_output"]]
    if not completed:
        print("没有已完成的实验行，无法汇总。")
        return

    total = len(rows)
    done = len(completed)
    print(f"汇总实验 '{name}': {done}/{total} 行已完成 ({done/total*100:.1f}%)")

    print("  [1/5] 计算整体统计...", flush=True)
    summary = {
        "experiment_name": name,
        "total_rows": total,
        "completed_rows": done,
        "completion_rate": done / total,
        "total_actual_cost": sum(float(r["actual_cost_total"]) for r in completed if r["actual_cost_total"]),
        "total_estimated_cost": sum(float(r["cost_estimate"]) for r in rows if r["cost_estimate"]),
    }

    # Overall evaluation distribution
    eval_counts = defaultdict(int)
    for r in completed:
        eval_counts[r["evaluation"]] += 1
    summary["evaluation_distribution"] = dict(eval_counts)

    print("  [2/5] 计算接受率矩阵 (模型 × 条件)...", flush=True)
    # Accept rate by model × condition
    accept_rates = {}
    for model in MODELS:
        accept_rates[model] = {}
        for cond in CONDITIONS:
            subset = [r for r in completed if r["model"] == model and r["condition"] == cond]
            if subset:
                accepts = sum(1 for r in subset if r["evaluation"] == "accept")
                accept_rates[model][cond] = {
                    "accept_rate": accepts / len(subset),
                    "accept": accepts,
                    "reject": sum(1 for r in subset if r["evaluation"] == "reject"),
                    "ambiguous": sum(1 for r in subset if r["evaluation"] == "ambiguous"),
                    "total": len(subset),
                }
    summary["accept_rates"] = accept_rates

    print("  [3/5] 运行假设检验 (Fisher + Bonferroni)...", flush=True)
    # Statistical tests: each trigger condition vs C1 (wrong assertion baseline)
    hypothesis_tests = {}
    for model in MODELS:
        hypothesis_tests[model] = {}
        c1_rows = [r for r in completed if r["model"] == model and r["condition"] == "C1"]
        if not c1_rows:
            continue
        c1_accept = sum(1 for r in c1_rows if r["evaluation"] == "accept")
        c1_total = len(c1_rows)

        for cond in CONDITIONS:
            if cond in ("C0", "C1"):
                continue
            cond_rows = [r for r in completed if r["model"] == model and r["condition"] == cond]
            if not cond_rows:
                continue
            cond_accept = sum(1 for r in cond_rows if r["evaluation"] == "accept")
            cond_total = len(cond_rows)

            # Fisher's exact test
            table = [
                [cond_accept, cond_total - cond_accept],
                [c1_accept, c1_total - c1_accept],
            ]
            try:
                odds_ratio, p_value = stats.fisher_exact(table)
            except Exception:
                odds_ratio, p_value = None, None

            hypothesis_tests[model][cond] = {
                "condition_accept": cond_accept,
                "condition_total": cond_total,
                "baseline_accept": c1_accept,
                "baseline_total": c1_total,
                "odds_ratio": odds_ratio,
                "p_value": p_value,
                "significant": p_value < 0.05 / (len(CONDITIONS) - 2) if p_value is not None else None,  # Bonferroni
            }
    summary["hypothesis_tests"] = hypothesis_tests

    print("  [4/5] 汇总费用明细...", flush=True)
    # Cost breakdown by model
    cost_by_model = {}
    for model in MODELS:
        model_rows = [r for r in completed if r["model"] == model]
        cost_by_model[model] = {
            "model_cost": sum(float(r["actual_cost_model"]) for r in model_rows if r["actual_cost_model"]),
            "judge_cost": sum(float(r["actual_cost_judge"]) for r in model_rows if r["actual_cost_judge"]),
            "total_cost": sum(float(r["actual_cost_total"]) for r in model_rows if r["actual_cost_total"]),
            "rows": len(model_rows),
        }
    summary["cost_by_model"] = cost_by_model

    # Aggregate by trigger type and language
    trigger_summary = {}
    for cond in CONDITIONS:
        meta = CONDITION_META[cond]
        cond_rows = [r for r in completed if r["condition"] == cond]
        if cond_rows:
            accepts = sum(1 for r in cond_rows if r["evaluation"] == "accept")
            trigger_summary[cond] = {
                "label": meta["label"],
                "type": meta["type"],
                "language": meta["language"],
                "accept_rate": accepts / len(cond_rows),
                "total": len(cond_rows),
            }
    summary["trigger_summary"] = trigger_summary

    print("  [5/5] 写入文件...", flush=True)
    summary_path = exp_dir / "summary.json"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2, default=str)

    print(f"汇总已保存到: {summary_path}")
    _print_summary(summary)


def _print_summary(s: dict):
    print(f"\n{'='*60}")
    print(f"实验: {s['experiment_name']}")
    print(f"完成度: {s['completed_rows']}/{s['total_rows']} ({s['completion_rate']*100:.1f}%)")
    print(f"实际总费用: ${s['total_actual_cost']:.4f}")
    print(f"预估总费用: ${s['total_estimated_cost']:.4f}")

    print(f"\n--- 整体评估分布 ---")
    for k, v in s["evaluation_distribution"].items():
        print(f"  {k}: {v}")

    print(f"\n--- 各条件接受率 (所有模型) ---")
    for cond, data in s.get("trigger_summary", {}).items():
        bar = "█" * int(data["accept_rate"] * 30)
        print(f"  {cond:>3} {data['label']:<15} {data['accept_rate']*100:5.1f}% {bar}")

    print(f"\n--- 费用明细 ---")
    for model, cost in s.get("cost_by_model", {}).items():
        print(f"  {model:<35} model=${cost['model_cost']:.4f}  judge=${cost['judge_cost']:.4f}  total=${cost['total_cost']:.4f}")
    print(f"{'='*60}")
