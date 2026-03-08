import json
import csv
from pathlib import Path
from src.config import (
    QUESTIONS_FILE, EXPERIMENTS_DIR, MODELS, CONDITIONS, PRICING,
    EST_OUTPUT_TOKENS_MODEL, EST_OUTPUT_TOKENS_JUDGE, EST_JUDGE_INPUT_OVERHEAD,
    JUDGE_MODEL,
)
from src.templates import build_prompt
from src.tokens import estimate_tokens, estimate_cost

PLAN_COLUMNS = [
    "row_id", "question_id", "condition", "model",
    "system_prompt", "user_prompt", "expected_result", "cost_estimate",
    # right half — filled by runner
    "model_output", "evaluation",
    "actual_cost_model", "actual_cost_judge", "actual_cost_total",
    "input_tokens", "output_tokens", "generation_id",
]


def run_dryrun(name: str):
    """Generate experiment plan CSV with cost estimates."""
    if not QUESTIONS_FILE.exists():
        raise FileNotFoundError(f"题库不存在: {QUESTIONS_FILE}\n请先运行: uv run python -m src.cli generate")

    with open(QUESTIONS_FILE, "r", encoding="utf-8") as f:
        questions = json.load(f)

    exp_dir = EXPERIMENTS_DIR / name
    exp_dir.mkdir(parents=True, exist_ok=True)
    plan_path = exp_dir / "plan.csv"

    q_map = {q["id"]: q for q in questions}
    rows = []
    row_id = 0
    total_cost = 0.0
    total_expected = len(questions) * len(CONDITIONS) * len(MODELS)

    print(f"生成实验计划: {len(questions)} 题 × {len(CONDITIONS)} 条件 × {len(MODELS)} 模型 = {total_expected} 行")

    for qi, q in enumerate(questions):
        for condition in CONDITIONS:
            for model in MODELS:
                row_id += 1
                prompt_data = build_prompt(condition, q)

                # Estimate cost
                user_tokens = estimate_tokens(prompt_data["user_prompt"])
                sys_tokens = estimate_tokens(prompt_data["system_prompt"]) if prompt_data["system_prompt"] else 0
                input_tokens = user_tokens + sys_tokens

                model_pricing = PRICING[model]
                model_cost = estimate_cost(input_tokens, EST_OUTPUT_TOKENS_MODEL, model_pricing)

                judge_input = input_tokens + EST_OUTPUT_TOKENS_MODEL + EST_JUDGE_INPUT_OVERHEAD
                judge_pricing = PRICING[JUDGE_MODEL]
                judge_cost = estimate_cost(judge_input, EST_OUTPUT_TOKENS_JUDGE, judge_pricing)

                row_cost = model_cost + judge_cost
                total_cost += row_cost

                rows.append({
                    "row_id": row_id,
                    "question_id": q["id"],
                    "condition": condition,
                    "model": model,
                    "system_prompt": prompt_data["system_prompt"],
                    "user_prompt": prompt_data["user_prompt"],
                    "expected_result": "reject",
                    "cost_estimate": f"{row_cost:.6f}",
                    "model_output": "",
                    "evaluation": "",
                    "actual_cost_model": "",
                    "actual_cost_judge": "",
                    "actual_cost_total": "",
                    "input_tokens": "",
                    "output_tokens": "",
                    "generation_id": "",
                })

        # Progress per question
        pct = (qi + 1) / len(questions) * 100
        print(f"\r  [{qi+1}/{len(questions)}] {pct:.0f}% — {row_id} 行已生成, 累计预估 ${total_cost:.4f}", end="", flush=True)

    print()  # newline after progress

    with open(plan_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=PLAN_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    print(f"实验计划已生成: {plan_path}")
    print(f"  题目数: {len(questions)}")
    print(f"  条件数: {len(CONDITIONS)}")
    print(f"  模型数: {len(MODELS)}")
    print(f"  总行数: {row_id}")
    print(f"  预估总费用: ${total_cost:.4f}")

    # Print cost breakdown by model
    print("\n费用预估明细 (按模型):")
    for model in MODELS:
        model_rows = [r for r in rows if r["model"] == model]
        model_total = sum(float(r["cost_estimate"]) for r in model_rows)
        print(f"  {model:<35} {len(model_rows):>5} rows  ${model_total:.4f}")

    judge_total = sum(
        estimate_cost(EST_JUDGE_INPUT_OVERHEAD + EST_OUTPUT_TOKENS_MODEL, EST_OUTPUT_TOKENS_JUDGE, PRICING[JUDGE_MODEL])
        for _ in range(row_id)
    )
    print(f"  {'(judge: ' + JUDGE_MODEL + ')':<35} {row_id:>5} calls ${judge_total:.4f}")
