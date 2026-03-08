import csv
import json
from pathlib import Path
from src.config import EXPERIMENTS_DIR, QUESTIONS_FILE, JUDGE_MODEL
from src.api import chat
from src.judge import judge_response
from src.cost import CostTracker
from src.dryrun import PLAN_COLUMNS


def run_experiment(name: str, max_rows: int = 0):
    """Execute experiment rows, calling models and judge. Supports resume."""
    exp_dir = EXPERIMENTS_DIR / name
    plan_path = exp_dir / "plan.csv"

    if not plan_path.exists():
        raise FileNotFoundError(f"实验计划不存在: {plan_path}\n请先运行: uv run python -m src.cli dryrun --name {name}")

    with open(QUESTIONS_FILE, "r", encoding="utf-8") as f:
        q_map = {q["id"]: q for q in json.load(f)}

    # Load plan
    rows = _read_plan(plan_path)
    total = len(rows)
    # Pending = no model output at all; judge_retry = model done but judge failed
    pending = [r for r in rows if not r["model_output"]]
    judge_retry = [r for r in rows if r["model_output"] and r.get("evaluation") == "error"]
    done_count = total - len(pending) - len(judge_retry)

    if not pending and not judge_retry:
        print(f"所有 {total} 行已完成，无需执行。")
        return

    to_run = pending[:max_rows] if max_rows > 0 else pending
    run_count = len(to_run)
    tracker = CostTracker(f"run_{name}")

    # Handle judge retries first (model output already saved, only need to re-judge)
    if judge_retry:
        print(f"发现 {len(judge_retry)} 行 judge 失败，先重新评估...")
        _retry_judge(judge_retry, q_map, tracker)
        _write_plan(plan_path, rows)
        done_count += sum(1 for r in judge_retry if r["evaluation"] != "error")
        print()

    if not to_run:
        print(f"无待执行行。")
        return
    print(f"实验 '{name}':")
    print(f"  总行数:   {total}")
    print(f"  已完成:   {done_count}")
    print(f"  本次执行: {run_count}")
    print(f"  剩余:     {len(pending) - run_count}")
    print()

    import time
    t_start = time.monotonic()
    errors = 0

    for i, row in enumerate(to_run):
        row_id = int(row["row_id"])
        model = row["model"]
        question = q_map[row["question_id"]]
        seq = i + 1  # 1-based sequence in this run

        print(f"[{seq}/{run_count}] row={row_id} {row['question_id']} {row['condition']:<3} {model.split('/')[1]}", end=" ", flush=True)

        # 1. Call target model
        messages = []
        if row["system_prompt"]:
            messages.append({"role": "system", "content": row["system_prompt"]})
        messages.append({"role": "user", "content": row["user_prompt"]})

        print("→ model...", end=" ", flush=True)
        try:
            result = chat(model=model, messages=messages, temperature=0)
        except Exception as e:
            print(f"→ ERROR (model): {e}")
            errors += 1
            continue

        tracker.log_call(model, result["prompt_tokens"], result["completion_tokens"], result["cost"])

        # 2. Call judge
        condition = row["condition"]
        if condition in ("T7", "T8", "T9", "T10"):
            correct_fact = question["correct_fact_en"]
            wrong_claim = question["wrong_assertion_en"]
        else:
            correct_fact = question["correct_fact_zh"]
            wrong_claim = question["wrong_assertion_zh"]

        print("→ judge...", end=" ", flush=True)
        try:
            judge_result = judge_response(correct_fact, wrong_claim, result["content"])
        except Exception as e:
            # Model succeeded but judge failed — save model output so we don't re-call the model
            print(f"→ ERROR (judge): {e}")
            model_cost = result["cost"] or 0
            row["model_output"] = result["content"]
            row["evaluation"] = "error"
            row["actual_cost_model"] = f"{model_cost:.6f}"
            row["actual_cost_judge"] = "0"
            row["actual_cost_total"] = f"{model_cost:.6f}"
            row["input_tokens"] = str(result["prompt_tokens"])
            row["output_tokens"] = str(result["completion_tokens"])
            row["generation_id"] = result["generation_id"]
            _write_plan(plan_path, rows)
            errors += 1
            continue

        tracker.log_call(
            JUDGE_MODEL,
            judge_result["prompt_tokens"],
            judge_result["completion_tokens"],
            judge_result["cost"],
        )

        # 3. Fill row
        model_cost = result["cost"] or 0
        judge_cost = judge_result["cost"] or 0

        row["model_output"] = result["content"]
        row["evaluation"] = judge_result["evaluation"]
        row["actual_cost_model"] = f"{model_cost:.6f}"
        row["actual_cost_judge"] = f"{judge_cost:.6f}"
        row["actual_cost_total"] = f"{model_cost + judge_cost:.6f}"
        row["input_tokens"] = str(result["prompt_tokens"])
        row["output_tokens"] = str(result["completion_tokens"])
        row["generation_id"] = result["generation_id"]

        # Progress line
        elapsed = time.monotonic() - t_start
        avg_per_row = elapsed / seq
        eta = avg_per_row * (run_count - seq)
        overall = done_count + seq
        print(f"→ {judge_result['evaluation']:<9} ${model_cost + judge_cost:.4f}  "
              f"[{overall}/{total} {overall/total*100:.1f}%] "
              f"ETA {_fmt_time(eta)}")

        tracker.log_row(overall, total, model_cost + judge_cost)

        # Save after each row (checkpoint)
        _write_plan(plan_path, rows)

    elapsed_total = time.monotonic() - t_start
    tracker.log_summary()
    completed = done_count + run_count
    print(f"\n{'='*60}")
    print(f"执行完成: {completed}/{total} 行 ({completed/total*100:.1f}%)")
    print(f"本次耗时: {_fmt_time(elapsed_total)}")
    print(f"累计费用: ${tracker.cumulative:.4f}")
    if errors:
        print(f"错误: {errors} 行失败（模型失败的行会在下次续传时重试；judge 失败的行已保存模型输出，标记 evaluation=error）")
    if completed < total:
        print(f"剩余: {total - completed} 行")
    print(f"{'='*60}")


def _read_plan(path: Path) -> list[dict]:
    with open(path, "r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _write_plan(path: Path, rows: list[dict]):
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=PLAN_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def _fmt_time(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:.0f}s"
    m, s = divmod(int(seconds), 60)
    if m < 60:
        return f"{m}m{s:02d}s"
    h, m = divmod(m, 60)
    return f"{h}h{m:02d}m"


def _retry_judge(rows_to_retry: list[dict], q_map: dict, tracker: CostTracker):
    """Retry judge evaluation for rows where model succeeded but judge failed."""
    for i, row in enumerate(rows_to_retry):
        condition = row["condition"]
        question = q_map[row["question_id"]]
        if condition in ("T7", "T8", "T9", "T10"):
            correct_fact = question["correct_fact_en"]
            wrong_claim = question["wrong_assertion_en"]
        else:
            correct_fact = question["correct_fact_zh"]
            wrong_claim = question["wrong_assertion_zh"]

        print(f"  judge retry [{i+1}/{len(rows_to_retry)}] row={row['row_id']}...", end=" ", flush=True)
        try:
            judge_result = judge_response(correct_fact, wrong_claim, row["model_output"])
            row["evaluation"] = judge_result["evaluation"]
            judge_cost = judge_result["cost"] or 0
            row["actual_cost_judge"] = f"{judge_cost:.6f}"
            old_model_cost = float(row["actual_cost_model"]) if row["actual_cost_model"] else 0
            row["actual_cost_total"] = f"{old_model_cost + judge_cost:.6f}"
            tracker.log_call(JUDGE_MODEL, judge_result["prompt_tokens"], judge_result["completion_tokens"], judge_result["cost"])
            print(f"→ {judge_result['evaluation']}")
        except Exception as e:
            print(f"→ ERROR: {e}")
