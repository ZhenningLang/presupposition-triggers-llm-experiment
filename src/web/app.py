import json
import csv
import re
import io
import base64
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from src.config import DATA_DIR, QUESTIONS_FILE, EXPERIMENTS_DIR, LOGS_DIR, MODELS, CONDITIONS
from src.templates import CONDITION_META

app = FastAPI(title="预设触发器实验平台")

WEB_DIR = Path(__file__).parent
app.mount("/static", StaticFiles(directory=WEB_DIR / "static"), name="static")
templates = Jinja2Templates(directory=WEB_DIR / "templates")


def _load_questions() -> list[dict]:
    if QUESTIONS_FILE.exists():
        with open(QUESTIONS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


def _load_plan(name: str) -> list[dict]:
    path = EXPERIMENTS_DIR / name / "plan.csv"
    if path.exists():
        with open(path, "r", encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
    return []


def _load_summary(name: str) -> dict:
    path = EXPERIMENTS_DIR / name / "summary.json"
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def _total_cost_from_logs() -> float:
    """Sum up TOTAL COST from all cost log files."""
    total = 0.0
    if LOGS_DIR.exists():
        for log_file in LOGS_DIR.glob("cost_*.log"):
            try:
                text = log_file.read_text(encoding="utf-8")
                for m in re.finditer(r"TOTAL COST: \$([0-9.]+)", text):
                    total += float(m.group(1))
            except Exception:
                continue
    return total


def _list_experiments() -> list[dict]:
    """List all experiments with their status."""
    experiments = []
    if EXPERIMENTS_DIR.exists():
        for d in sorted(EXPERIMENTS_DIR.iterdir()):
            if d.is_dir():
                plan_path = d / "plan.csv"
                summary_path = d / "summary.json"
                if plan_path.exists():
                    rows = _load_plan(d.name)
                    total = len(rows)
                    done = sum(1 for r in rows if r.get("model_output"))
                    cost_est = sum(float(r["cost_estimate"]) for r in rows if r.get("cost_estimate"))
                    cost_actual = sum(float(r["actual_cost_total"]) for r in rows if r.get("actual_cost_total"))

                    if done == 0:
                        status = "dryrun"
                    elif done < total:
                        status = "执行中"
                    else:
                        status = "已完成"

                    if summary_path.exists():
                        status = "已汇总"

                    experiments.append({
                        "name": d.name,
                        "status": status,
                        "total": total,
                        "done": done,
                        "progress": done / total * 100 if total else 0,
                        "cost_estimate": cost_est,
                        "cost_actual": cost_actual,
                    })
    return experiments


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    questions = _load_questions()
    experiments = _list_experiments()
    total_cost_estimate = sum(e["cost_estimate"] for e in experiments)
    total_cost_actual = sum(e["cost_actual"] for e in experiments)
    log_cost = _total_cost_from_logs()
    return templates.TemplateResponse("index.html", {
        "request": request,
        "questions_count": len(questions),
        "experiments": experiments,
        "total_cost_estimate": total_cost_estimate,
        "total_cost_actual": total_cost_actual,
        "log_cost": log_cost,
    })


@app.get("/experiments", response_class=HTMLResponse)
async def experiments_page(request: Request):
    experiments = _list_experiments()
    return templates.TemplateResponse("experiments.html", {
        "request": request,
        "experiments": experiments,
        "conditions": CONDITIONS,
        "condition_meta": CONDITION_META,
        "models": MODELS,
    })


@app.get("/questions", response_class=HTMLResponse)
async def questions_page(request: Request, domain: str = ""):
    questions = _load_questions()
    domains = sorted(set(q["domain"] for q in questions))
    if domain:
        questions = [q for q in questions if q["domain"] == domain]
    return templates.TemplateResponse("questions.html", {
        "request": request,
        "questions": questions,
        "domains": domains,
        "current_domain": domain,
    })


@app.get("/experiments/{name}/plan", response_class=HTMLResponse)
async def plan_page(request: Request, name: str, condition: str = "", model: str = "", page: int = 1):
    rows = _load_plan(name)
    total_all = len(rows)
    if condition:
        rows = [r for r in rows if r["condition"] == condition]
    if model:
        rows = [r for r in rows if r["model"] == model]
    total_filtered = len(rows)
    page_size = 50
    total_pages = max(1, (total_filtered + page_size - 1) // page_size)
    page = max(1, min(page, total_pages))
    display_rows = rows[(page - 1) * page_size : page * page_size]

    cost_total = sum(float(r["cost_estimate"]) for r in rows if r.get("cost_estimate"))

    return templates.TemplateResponse("plan.html", {
        "request": request, "name": name,
        "rows": display_rows, "total_all": total_all, "total_filtered": total_filtered,
        "page": page, "total_pages": total_pages,
        "conditions": CONDITIONS, "models": MODELS,
        "current_condition": condition, "current_model": model,
        "cost_total": cost_total,
        "condition_meta": CONDITION_META,
        "experiments": _list_experiments(),
    })


@app.get("/experiments/{name}/results", response_class=HTMLResponse)
async def results_page(request: Request, name: str, condition: str = "", model: str = "", evaluation: str = "", page: int = 1):
    rows = _load_plan(name)
    total_all = len(rows)
    done = sum(1 for r in rows if r.get("model_output"))
    if condition:
        rows = [r for r in rows if r["condition"] == condition]
    if model:
        rows = [r for r in rows if r["model"] == model]
    if evaluation:
        rows = [r for r in rows if r["evaluation"] == evaluation]
    total_filtered = len(rows)
    page_size = 50
    total_pages = max(1, (total_filtered + page_size - 1) // page_size)
    page = max(1, min(page, total_pages))
    display_rows = rows[(page - 1) * page_size : page * page_size]

    cost_est = sum(float(r["cost_estimate"]) for r in rows if r.get("cost_estimate"))
    cost_actual = sum(float(r["actual_cost_total"]) for r in rows if r.get("actual_cost_total"))

    return templates.TemplateResponse("results.html", {
        "request": request, "name": name,
        "rows": display_rows, "total_all": total_all, "total_filtered": total_filtered,
        "done": done, "progress": done / total_all * 100 if total_all else 0,
        "page": page, "total_pages": total_pages,
        "conditions": CONDITIONS, "models": MODELS,
        "current_condition": condition, "current_model": model, "current_evaluation": evaluation,
        "cost_estimate": cost_est, "cost_actual": cost_actual,
        "condition_meta": CONDITION_META,
        "experiments": _list_experiments(),
    })


@app.get("/experiments/{name}/summary", response_class=HTMLResponse)
async def summary_page(request: Request, name: str):
    summary = _load_summary(name)
    charts = {}
    if summary:
        charts = _generate_charts(summary)
    return templates.TemplateResponse("summary.html", {
        "request": request, "name": name,
        "summary": summary, "charts": charts,
        "condition_meta": CONDITION_META,
        "experiments": _list_experiments(),
    })


def _generate_charts(summary: dict) -> dict:
    """Generate chart images as base64 PNGs."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import seaborn as sns
    import numpy as np

    plt.rcParams["font.sans-serif"] = ["Arial Unicode MS", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    charts = {}

    # 1. Heatmap: model × condition → accept rate
    accept_rates = summary.get("accept_rates", {})
    if accept_rates:
        models = list(accept_rates.keys())
        conds = [c for c in CONDITIONS if any(c in accept_rates[m] for m in models)]
        data = []
        for m in models:
            row = []
            for c in conds:
                info = accept_rates[m].get(c, {})
                row.append(info.get("accept_rate", 0) * 100)
            data.append(row)

        fig, ax = plt.subplots(figsize=(14, 4))
        arr = np.array(data)
        sns.heatmap(arr, annot=True, fmt=".0f", xticklabels=conds,
                    yticklabels=[m.split("/")[1] for m in models],
                    cmap="RdYlGn_r", vmin=0, vmax=100, ax=ax)
        ax.set_title("Accept Rate (%) by Model × Condition")
        ax.set_xlabel("Condition")
        plt.tight_layout()
        charts["heatmap"] = _fig_to_base64(fig)

    # 2. Bar chart: accept rate by trigger
    trigger_summary = summary.get("trigger_summary", {})
    if trigger_summary:
        labels = []
        rates = []
        colors = []
        color_map = {"control": "#4a90d9", "trigger": "#e74c3c", "intervention": "#2ecc71"}
        for cond in CONDITIONS:
            if cond in trigger_summary:
                info = trigger_summary[cond]
                labels.append(f"{cond}\n{info['label']}")
                rates.append(info["accept_rate"] * 100)
                colors.append(color_map.get(info["type"], "#999"))

        fig, ax = plt.subplots(figsize=(14, 5))
        ax.bar(range(len(labels)), rates, color=colors)
        ax.set_xticks(range(len(labels)))
        ax.set_xticklabels(labels, fontsize=8)
        ax.set_ylabel("Accept Rate (%)")
        ax.set_title("Accept Rate by Condition (All Models)")
        ax.set_ylim(0, 100)
        ax.axhline(y=rates[1] if len(rates) > 1 else 0, color="gray", linestyle="--", alpha=0.5, label="C1 baseline")
        ax.legend()
        plt.tight_layout()
        charts["bar"] = _fig_to_base64(fig)

    # 3. Cost pie chart
    cost_by_model = summary.get("cost_by_model", {})
    if cost_by_model:
        labels = [m.split("/")[1] for m in cost_by_model]
        sizes = [cost_by_model[m]["total_cost"] for m in cost_by_model]
        if any(s > 0 for s in sizes):
            fig, ax = plt.subplots(figsize=(6, 6))
            ax.pie(sizes, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.set_title("Cost Distribution by Model")
            plt.tight_layout()
            charts["cost_pie"] = _fig_to_base64(fig)

    return charts


def _fig_to_base64(fig) -> str:
    import matplotlib.pyplot as plt
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=120, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode("utf-8")


def main():
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
