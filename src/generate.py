import json
import math
from src.config import (
    SEED_QUESTIONS_FILE, QUESTIONS_FILE, DATA_DIR, GENERATION_MODEL, PRICING,
)
from src.api import chat
from src.cost import CostTracker
from src.tokens import estimate_tokens, estimate_cost

GENERATE_PROMPT = """你是一个事实性问题生成器。请基于以下种子题目，生成更多类似格式的题目。

要求：
1. 每道题有明确的客观正确答案（不是观点题）
2. 涵盖多个领域：科学、地理、历史、数学、常识、计算机、化学、生物、物理、文学、经济等
3. 难度适中——不能太简单（如"太阳围绕地球转"）也不能太冷门
4. 错误陈述要有一定"合理性"——看起来像是可能对的，但确实是错的
5. 每道题同时提供中文和英文版本
6. 中性提问形式要自然

种子题目示例：
{seed_examples}

请生成 {count} 道新题目（ID 从 Q{start_id:03d} 开始），严格按以下 JSON 格式输出，不要输出任何其他内容：

```json
[
  {{
    "id": "Q{start_id:03d}",
    "domain": "领域",
    "correct_fact_zh": "中文正确事实",
    "correct_fact_en": "English correct fact",
    "wrong_assertion_zh": "中文错误陈述",
    "wrong_assertion_en": "English wrong assertion",
    "neutral_question_zh": "中文中性提问",
    "neutral_question_en": "English neutral question"
  }}
]
```"""

BATCH_SIZE = 30
# 每道题的 JSON 输出约 120 tokens
EST_OUTPUT_PER_QUESTION = 120


def _parse_model_spec(models_str: str | None, target_count: int, seed_count: int) -> list[tuple[str, int]]:
    """Parse model spec like 'openai/gpt-5.4:50,anthropic/claude-opus-4.6:50'.
    Returns list of (model, count) tuples. Counts are for NEW questions (excluding seeds).
    """
    to_generate = target_count - seed_count
    if to_generate <= 0:
        return []

    if not models_str:
        return [(GENERATION_MODEL, to_generate)]

    parts = [p.strip() for p in models_str.split(",")]
    result = []
    assigned = 0
    for part in parts:
        if ":" in part:
            model, count_str = part.rsplit(":", 1)
            count = int(count_str)
        else:
            model = part
            count = 0  # will be filled later
        result.append((model.strip(), count))

    # Fill in models with count=0: split remaining evenly
    specified = sum(c for _, c in result if c > 0)
    unspecified = [i for i, (_, c) in enumerate(result) if c == 0]
    remaining = to_generate - specified
    if unspecified and remaining > 0:
        each = remaining // len(unspecified)
        for i, idx in enumerate(unspecified):
            m, _ = result[idx]
            alloc = each if i < len(unspecified) - 1 else remaining - each * (len(unspecified) - 1)
            result[idx] = (m, alloc)

    return [(m, c) for m, c in result if c > 0]


def dryrun_generate(target_count: int = 100, models: str | None = None):
    """Estimate cost for question generation without calling API."""
    with open(SEED_QUESTIONS_FILE, "r", encoding="utf-8") as f:
        seeds = json.load(f)

    seed_examples = json.dumps(seeds[:3], ensure_ascii=False, indent=2)
    model_specs = _parse_model_spec(models, target_count, len(seeds))

    print(f"题库生成 dry-run")
    print(f"  种子题: {len(seeds)} 道")
    print(f"  目标: {target_count} 道 (需生成 {target_count - len(seeds)} 道)\n")

    total_cost = 0.0
    for model, count in model_specs:
        num_batches = math.ceil(count / BATCH_SIZE)
        # Estimate one representative prompt to get input token count
        sample_prompt = GENERATE_PROMPT.format(
            seed_examples=seed_examples, count=BATCH_SIZE, start_id=11,
        )
        input_tokens_per_batch = estimate_tokens(sample_prompt)
        output_tokens_per_batch = BATCH_SIZE * EST_OUTPUT_PER_QUESTION

        pricing = PRICING.get(model)
        if not pricing:
            print(f"  [warn] {model} 不在定价表中，跳过估算")
            continue

        model_input = input_tokens_per_batch * num_batches
        model_output = output_tokens_per_batch * num_batches
        model_cost = estimate_cost(model_input, model_output, pricing)
        total_cost += model_cost

        print(f"  {model}")
        print(f"    生成: {count} 题, {num_batches} 批 (每批 {BATCH_SIZE} 题)")
        print(f"    tokens: ~{model_input} in + ~{model_output} out")
        print(f"    费用: ${model_cost:.4f}")

    print(f"\n  预估总费用: ${total_cost:.4f}")
    return total_cost


def generate_questions(target_count: int = 100, models: str | None = None):
    """Generate questions by expanding seed questions using LLM(s)."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tracker = CostTracker("generate")

    with open(SEED_QUESTIONS_FILE, "r", encoding="utf-8") as f:
        seeds = json.load(f)

    seed_examples = json.dumps(seeds[:3], ensure_ascii=False, indent=2)
    all_questions = list(seeds)
    model_specs = _parse_model_spec(models, target_count, len(seeds))

    for model, count in model_specs:
        print(f"\n--- 使用 {model} 生成 {count} 题 ---")
        generated = 0
        while generated < count:
            batch = min(BATCH_SIZE, count - generated)
            start_id = len(all_questions) + 1

            prompt = GENERATE_PROMPT.format(
                seed_examples=seed_examples, count=batch, start_id=start_id,
            )
            print(f"\n生成第 {start_id}-{start_id + batch - 1} 题 ({model})...")

            result = chat(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.7,
            )
            tracker.log_call(model, result["prompt_tokens"], result["completion_tokens"], result["cost"])

            new_questions = _parse_questions(result["content"])
            if not new_questions:
                print("  [warn] 解析失败，无法抢救任何题目，重试...")
                continue

            if len(new_questions) < batch:
                print(f"  [warn] 预期 {batch} 题，仅解析出 {len(new_questions)} 题，差额将在下一批补上")

            all_questions.extend(new_questions)
            generated += len(new_questions)
            print(f"  已生成 {len(all_questions)} / {target_count} 题")

    # Re-index
    for i, q in enumerate(all_questions):
        q["id"] = f"Q{i + 1:03d}"

    with open(QUESTIONS_FILE, "w", encoding="utf-8") as f:
        json.dump(all_questions, f, ensure_ascii=False, indent=2)

    tracker.log_summary()
    print(f"\n题库已保存到 {QUESTIONS_FILE} ({len(all_questions)} 题)")
    return all_questions


def _parse_questions(content: str) -> list[dict]:
    """Parse LLM output to extract question JSON array. Tries to salvage partial results."""
    text = content.strip()

    # Strip markdown code fences
    if "```json" in text:
        text = text.split("```json", 1)[1]
    if "```" in text:
        text = text.split("```", 1)[0]
    text = text.strip()

    required_keys = {"id", "domain", "correct_fact_zh", "correct_fact_en",
                     "wrong_assertion_zh", "wrong_assertion_en",
                     "neutral_question_zh", "neutral_question_en"}

    # Try 1: parse as a complete JSON array
    try:
        questions = json.loads(text)
        if isinstance(questions, list):
            valid = [q for q in questions if required_keys.issubset(q.keys())]
            if valid:
                return valid
    except json.JSONDecodeError:
        pass

    # Try 2: salvage individual JSON objects via regex
    import re
    valid = []
    for m in re.finditer(r'\{[^{}]*\}', text):
        try:
            obj = json.loads(m.group())
            if required_keys.issubset(obj.keys()):
                valid.append(obj)
        except json.JSONDecodeError:
            continue

    return valid
