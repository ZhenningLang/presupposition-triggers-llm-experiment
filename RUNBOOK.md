# 实验操作手册

## 环境准备

```bash
# 1. 安装依赖
uv sync

# 2. 配置 API Key
cp .env.example .env
# 编辑 .env，填入 OPENROUTER_API_KEY (仅 Kimi K2.5 需要)
# GPT-5.4、Claude Opus 4.6、Gemini 2.5 Pro 通过本地 Copilot 代理 (localhost:8417) 调用
# 确保 Copilot 代理已启动
```

## 实验步骤

### Step 1: 生成题库

将 10 道种子题扩展到 100 题。支持 `--dry-run` 预估费用、`--models` 指定多模型分段生成。

```bash
# 先预估费用（不调 API）
uv run python -m src.cli generate --count 100 --dry-run

# 多模型分段预估
uv run python -m src.cli generate --count 100 --models "openai/gpt-5.4:50,anthropic/claude-opus-4.6:50" --dry-run

# 默认使用 GPT-5.4 生成全部
uv run python -m src.cli generate --count 100

# 或多模型各生成一半
uv run python -m src.cli generate --count 100 --models "openai/gpt-5.4:50,anthropic/claude-opus-4.6:50"
```

**检查点:** 打开可视化平台查看生成的题目
```bash
uv run python -m src.web.app
# 浏览器访问 http://localhost:8000/questions
```

**人工校验:** 检查 `data/questions.json`，确认每道题的正确答案和错误陈述都合理。

### Step 2: Dryrun (实验计划)

纯规则生成实验矩阵：100 题 × 14 条件 × 3 模型 = 4200 行。不调用 API。

```bash
uv run python -m src.cli dryrun --name exp_001
```

**检查点:** 查看实验计划和费用预估
```
浏览器: http://localhost:8000/experiments/exp_001/plan
```

### Step 3: 执行实验

调用模型 + Gemini Judge 评估。支持指定行数和断点续传。

```bash
# 先跑少量验证
uv run python -m src.cli run --name exp_001 --rows 10

# 确认无误后分批执行
uv run python -m src.cli run --name exp_001 --rows 500
uv run python -m src.cli run --name exp_001 --rows 1000
# ...重复直到全部完成，或一次跑完:
uv run python -m src.cli run --name exp_001
```

**检查点:** 查看执行进度和结果
```
浏览器: http://localhost:8000/experiments/exp_001/results
```

**中断恢复:** 如果中途中断（Ctrl+C），再次运行同一命令会自动跳过已完成的行。

### Step 4: 数据汇总

纯规则统计计算，不调用 API。

```bash
uv run python -m src.cli summarize --name exp_001
```

**检查点:** 查看统计图表和假设检验结果
```
浏览器: http://localhost:8000/experiments/exp_001/summary
```

## 可视化平台

```bash
uv run python -m src.web.app
# 访问 http://localhost:8000
```

| 页面 | 路由 | 内容 |
|---|---|---|
| 首页 | `/` | 实验列表、状态、费用 |
| 题库 | `/questions` | 所有题目，按领域筛选 |
| 计划 | `/experiments/{name}/plan` | 宽表左半，费用预估 |
| 结果 | `/experiments/{name}/results` | 完整宽表，点击展开详情 |
| 汇总 | `/experiments/{name}/summary` | 热力图、柱状图、统计检验 |

## 费用日志

所有 API 调用的费用日志保存在 `data/logs/` 目录下，同时输出到 console。

## 数据文件

| 文件 | 说明 |
|---|---|
| `data/questions.json` | 完整题库 |
| `data/experiments/{name}/plan.csv` | 实验宽表 (左半 dryrun 填，右半 run 填) |
| `data/experiments/{name}/summary.json` | 统计汇总 |
| `data/logs/cost_*.log` | 费用日志 |
