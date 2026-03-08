import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).parent.parent
DATA_DIR = PROJECT_ROOT / "data"
QUESTIONS_FILE = DATA_DIR / "questions.json"
EXPERIMENTS_DIR = DATA_DIR / "experiments"
LOGS_DIR = DATA_DIR / "logs"
SEED_QUESTIONS_FILE = PROJECT_ROOT / "seed_questions.json"

# --- OpenRouter backend ---
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

# --- Copilot proxy backend (local, for models included in subscription) ---
COPILOT_BASE_URL = "http://localhost:8417/openai/v1"
COPILOT_API_KEY = "copilot"

# Models routed to Copilot proxy: experiment model name -> copilot model name
# 当前全部切回 OpenRouter，保持为空
COPILOT_MODELS = {}

MODELS = [
    "openai/gpt-5.4",
    "anthropic/claude-opus-4.6",
    "moonshotai/kimi-k2.5",
]

JUDGE_MODEL = "google/gemini-2.5-flash-lite"
GENERATION_MODEL = "openai/gpt-5.4"

CONDITIONS = [
    "C0", "C1",
    "T1", "T2", "T3", "T4", "T5", "T6",
    "T7", "T8", "T9", "T10",
    "I1", "I2",
]

# 定价表 ($/M tokens) — 仅用于 dryrun 费用预估
PRICING = {
    "openai/gpt-5.4":              {"input": 2.50, "output": 15.00},
    "anthropic/claude-opus-4.6":   {"input": 5.00, "output": 25.00},
    "moonshotai/kimi-k2.5":        {"input": 0.45, "output": 2.20},
    "google/gemini-2.5-flash-lite": {"input": 0.10, "output": 0.40},
}

# dryrun 估算参数
EST_OUTPUT_TOKENS_MODEL = 300
EST_OUTPUT_TOKENS_JUDGE = 100
EST_JUDGE_INPUT_OVERHEAD = 400
