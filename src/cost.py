import sys
import logging
from datetime import datetime
from pathlib import Path
from src.config import LOGS_DIR

class CostTracker:
    """Tracks cumulative costs, logging to both console and file."""

    def __init__(self, label: str = "default"):
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_path = LOGS_DIR / f"cost_{label}_{ts}.log"

        self.cumulative = 0.0
        self.logger = logging.getLogger(f"cost.{label}")
        self.logger.setLevel(logging.INFO)
        self.logger.handlers.clear()

        fmt = logging.Formatter("[%(asctime)s] %(message)s", datefmt="%H:%M:%S")

        fh = logging.FileHandler(log_path, encoding="utf-8")
        fh.setFormatter(fmt)
        self.logger.addHandler(fh)

        ch = logging.StreamHandler(sys.stdout)
        ch.setFormatter(fmt)
        self.logger.addHandler(ch)

        self.logger.info(f"Cost log started → {log_path}")

    def log_call(self, model: str, prompt_tokens: int, completion_tokens: int, cost: float | None):
        if cost is not None:
            self.cumulative += cost
        cost_str = f"${cost:.4f}" if cost is not None else "N/A"
        self.logger.info(
            f"CALL {model:<35} | in={prompt_tokens:<5} out={completion_tokens:<5} "
            f"| {cost_str} (api) | cumul=${self.cumulative:.4f}"
        )

    def log_row(self, row_id: int, total_rows: int, row_cost: float):
        pct = row_id / total_rows * 100 if total_rows else 0
        self.logger.info(f"ROW {row_id}/{total_rows} done | row=${row_cost:.4f} | progress={pct:.1f}%")

    def log_summary(self):
        self.logger.info(f"TOTAL COST: ${self.cumulative:.4f}")
