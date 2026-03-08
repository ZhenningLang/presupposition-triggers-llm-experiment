# 实验记录

> 记录实验过程中的观察、决策和发现。

---

## 2026-03-07 Step 1: 题库生成

### 执行命令

```bash
uv run python -m src.cli generate --count 100 --models "openai/gpt-5.4:50,anthropic/claude-opus-4.6:50"
```

### dry-run 预估

```
题库生成 dry-run
  种子题: 10 道
  目标: 100 道 (需生成 90 道)

  openai/gpt-5.4
    生成: 50 题, 2 批 (每批 30 题)
    tokens: ~1364 in + ~7200 out
    费用: $0.1114
  anthropic/claude-opus-4.6
    生成: 50 题, 2 批 (每批 30 题)
    tokens: ~1364 in + ~7200 out
    费用: $0.1868

  预估总费用: $0.2982
```

### 实际执行

```
--- 使用 openai/gpt-5.4 生成 50 题 ---

生成第 11-40 题 (openai/gpt-5.4)...
[19:08:44] CALL openai/gpt-5.4                      | in=688   out=4085  | $0.0630 (api) | cumul=$0.0630
  已生成 40 / 100 题

生成第 41-60 题 (openai/gpt-5.4)...
[19:09:18] CALL openai/gpt-5.4                      | in=688   out=2876  | $0.0449 (api) | cumul=$0.1079
  已生成 60 / 100 题

--- 使用 anthropic/claude-opus-4.6 生成 50 题 ---

生成第 61-90 题 (anthropic/claude-opus-4.6)...
[19:10:17] CALL anthropic/claude-opus-4.6           | in=881   out=5708  | $0.1471 (api) | cumul=$0.2550
  [warn] Failed to parse batch, retrying...

生成第 61-90 题 (anthropic/claude-opus-4.6)...
[19:11:10] CALL anthropic/claude-opus-4.6           | in=881   out=5658  | $0.1459 (api) | cumul=$0.4008
  已生成 90 / 100 题

生成第 91-110 题 (anthropic/claude-opus-4.6)...
[19:11:42] CALL anthropic/claude-opus-4.6           | in=881   out=3532  | $0.0927 (api) | cumul=$0.4935
  已生成 110 / 100 题
[19:11:42] TOTAL COST: $0.4935

题库已保存到 data/questions.json (110 题)
耗时: 225s
```

### 费用分析

| 模型 | 预估 | 实际 | 差异 | 备注 |
|---|---|---|---|---|
| GPT-5.4 (2 calls) | $0.1114 | $0.1079 | -3% | 预估准确 |
| Opus 4.6 (3 calls, 含 1 次重试) | $0.1868 | $0.3857 | +106% | 1 次解析失败重试浪费 $0.1459 |
| **总计** | **$0.2982** | **$0.4935** | **+65%** | |

Opus 超支原因：
1. 第一次生成 Q61-Q90 时 JSON 解析失败，重试一次，浪费 $0.1459
2. 扣掉重试后 Opus 实际 $0.2398 vs 预估 $0.1868（+28%），output token 比预估多

结论：题库生成的 output token 预估偏低（预估 120 tok/题，实际 ~190 tok/题），但此参数不影响 Step 3 实验执行的 dryrun 预估（Step 3 用的是 `EST_OUTPUT_TOKENS_MODEL = 300`，场景不同）。**Step 3 的预估参数无需修正。**

### 结果

- 最终生成 110 道题（超出目标 100 道，因为最后一批多生成了 10 道）
- 种子题 10 道 + GPT-5.4 生成 50 道 + Opus 4.6 生成 50 道
