import click
from pathlib import Path


@click.group()
def cli():
    """预设触发器 LLM 实验工具"""
    pass


@cli.command()
@click.option("--count", default=100, help="目标题目数量")
@click.option("--models", default=None, help="模型分配，如 'openai/gpt-5.4:50,anthropic/claude-opus-4.6:50'")
@click.option("--dry-run", is_flag=True, help="仅预估费用，不调用 API")
def generate(count: int, models: str | None, dry_run: bool):
    """Step 1: 生成题库（调用 LLM 扩展种子题）"""
    if dry_run:
        from src.generate import dryrun_generate
        dryrun_generate(target_count=count, models=models)
    else:
        from src.generate import generate_questions
        generate_questions(target_count=count, models=models)


@cli.command()
@click.option("--name", required=True, help="实验名称 (如 exp_001)")
def dryrun(name: str):
    """Step 2: 生成实验计划（纯规则，不调 API）"""
    from src.dryrun import run_dryrun
    run_dryrun(name)


@cli.command("run")
@click.option("--name", required=True, help="实验名称")
@click.option("--rows", default=0, help="执行行数 (0=全部)")
def run_experiment(name: str, rows: int):
    """Step 3: 执行实验（调用模型 + 评估，支持断点续传）"""
    from src.runner import run_experiment
    run_experiment(name, max_rows=rows)


@cli.command()
@click.option("--name", required=True, help="实验名称")
def summarize(name: str):
    """Step 4: 生成统计汇总"""
    from src.summarize import run_summarize
    run_summarize(name)


if __name__ == "__main__":
    cli()
