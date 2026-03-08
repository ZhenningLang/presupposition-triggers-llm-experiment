# 需求文档

## 背景

基于实验设计文档 `presupposition-triggers-llm-experiment.md`，构建一个完整的实验平台，用于测试语言学预设触发器对 LLM 事实判断能力的影响。

## 核心需求

### 总体要求

- 每个步骤都可检查
- 具备良好的可观测性（中间结果、实时费用统计等）
- 需要一个操作手册（RUNBOOK），包含一步步的实验操作指引
- 需要一个可视化平台，方便查看数据

### Step 1: 测试数据生成

- 命令行运行，页面看结果
- 一条单一的命令来生成试题
- 数据存储在本地 `data/` 目录
- 生成过程中有费用日志输出到控制台和日志文件
- 可视化平台有页面查看所有生成的题目
- 支持 `--dry-run` 预估费用
- 支持 `--models` 多模型分段生成（如 GPT-5.4 生成 50 题，Opus 4.6 再生成 50 题）

### Step 2: 实验 Dryrun

- 命令行运行，页面看结果
- 按规则生成：系统提示词、输入提示词、模型、费用预估
- 不调用 API

### Step 3: 实际运行

- 命令行运行，页面看结果
- 可以指定跑多少"行"实验
- 支持断点续传
- 填充：模型输出、结果评估、实际费用

### Step 4: 实验数据汇总

- 命令行运行，页面看结果
- 基于规则生成汇总数据

### 实验数据格式

- 按实验划分，每个实验一个大宽表
- 宽表列：系统提示词、输入提示词、模型、预期结果、费用预估 | 模型输出、结果评估、实际费用

### 评估模型

- 统一使用 Gemini 2.5 Pro（通过 Copilot 代理）
- 费用预估要包含评估费用

### 模型提供商

- GPT-5.4、Claude Opus 4.6、Gemini 2.5 Pro 通过本地 Copilot 代理调用（免费）
- Kimi K2.5 通过 OpenRouter 调用（按量计费）

## 技术选型决策

| 决策项 | 选择 | 原因 |
|---|---|---|
| 项目管理 | uv | 用户指定 |
| 可视化平台 | FastAPI + 原生 HTML/JS | 用户选择，轻量可控 |
| API 费用追踪 | Copilot 模型 $0 + OpenRouter `usage.cost` | 大部分模型走订阅免费 |
| 许可证 | MIT | 用户选择 |

## 参考

- 实验设计：`presupposition-triggers-llm-experiment.md`
- 技术 spec：`.factory/specs/2026-03-06-spec.md`
- OpenRouter API：https://openrouter.ai/docs/api/reference/overview
