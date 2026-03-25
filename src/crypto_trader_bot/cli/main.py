from __future__ import annotations

import json
import time
from pathlib import Path

import typer
from rich import print as rprint

from crypto_trader_bot.analytics.reporting import write_json_report
from crypto_trader_bot.config.loader import load_bot_config, load_env_settings
from crypto_trader_bot.engine.backtest import Backtester
from crypto_trader_bot.engine.copy_paper_trader import CopyPaperTrader
from crypto_trader_bot.engine.live_trader import LiveTrader
from crypto_trader_bot.engine.paper_trader import PaperTrader
from crypto_trader_bot.engine.trade_db import TradeDatabase
from crypto_trader_bot.engine.walk_forward import WalkForwardRunner
from crypto_trader_bot.copytrade.engine import CopyTradeEngine
from crypto_trader_bot.news.engine import NewsEngine

app = typer.Typer(no_args_is_help=True)


@app.command()
def backtest(config: Path = Path("config.yaml"), candles: int = 1200) -> None:
    cfg = load_bot_config(config)
    settings = load_env_settings()
    result = Backtester(cfg, settings).run(candles=candles)
    out = write_json_report(settings.report_dir, "backtest", result)
    rprint(json.dumps(result, indent=2))
    rprint(f"[green]Report saved:[/green] {out}")


@app.command("walk-forward")
def walk_forward(
    config: Path = Path("config.yaml"),
    windows: int = 3,
    train_candles: int = 1000,
    test_candles: int = 500,
) -> None:
    cfg = load_bot_config(config)
    settings = load_env_settings()
    result = WalkForwardRunner(cfg, settings).run(
        windows=windows,
        train_candles=train_candles,
        test_candles=test_candles,
    )
    out = write_json_report(settings.report_dir, "walk_forward", result)
    rprint(json.dumps(result, indent=2))
    rprint(f"[green]Report saved:[/green] {out}")


@app.command()
def paper(config: Path = Path("config.yaml"), loops: int = 0) -> None:
    cfg = load_bot_config(config)
    settings = load_env_settings()
    trader = PaperTrader(cfg, settings)

    count = 0
    while True:
        snapshot = trader.step()
        write_json_report(settings.report_dir, "paper_snapshot", snapshot)
        rprint(f"[blue]Paper snapshot[/blue]: {json.dumps(snapshot, indent=2, default=str)}")
        count += 1
        if loops > 0 and count >= loops:
            break
        time.sleep(cfg.execution.poll_seconds)


@app.command()
def live(config: Path = Path("config.yaml"), loops: int = 0) -> None:
    cfg = load_bot_config(config)
    settings = load_env_settings()
    trader = LiveTrader(cfg, settings)
    trader.validate_live_guard()

    count = 0
    while True:
        snapshot = trader.step()
        write_json_report(settings.report_dir, "live_snapshot", snapshot)
        rprint(f"[magenta]Live snapshot[/magenta]: {json.dumps(snapshot, indent=2, default=str)}")
        count += 1
        if loops > 0 and count >= loops:
            break
        time.sleep(cfg.execution.poll_seconds)


@app.command()
def news(config: Path = Path("config.yaml"), loops: int = 0) -> None:
    cfg = load_bot_config(config)
    settings = load_env_settings()
    db = TradeDatabase(settings.db_path)
    engine = NewsEngine(cfg, db)

    count = 0
    while True:
        stats = engine.ingest_once()
        rprint(f"[cyan]News ingest[/cyan]: {json.dumps(stats)}")
        count += 1
        if loops > 0 and count >= loops:
            break
        time.sleep(cfg.news.poll_seconds)


@app.command()
def copy(config: Path = Path("config.yaml"), loops: int = 0) -> None:
    cfg = load_bot_config(config)
    settings = load_env_settings()
    db = TradeDatabase(settings.db_path)
    engine = CopyTradeEngine(cfg, db)

    count = 0
    while True:
        stats = engine.ingest_once()
        rprint(f"[cyan]Copy ingest[/cyan]: {json.dumps(stats)}")
        count += 1
        if loops > 0 and count >= loops:
            break
        time.sleep(cfg.news.poll_seconds)


@app.command("copy-paper")
def copy_paper(config: Path = Path("config.yaml"), loops: int = 0) -> None:
    cfg = load_bot_config(config)
    settings = load_env_settings()
    trader = CopyPaperTrader(cfg, settings)

    count = 0
    while True:
        snapshot = trader.step()
        write_json_report(settings.report_dir, "copy_paper_snapshot", snapshot)
        rprint(f"[blue]Copy paper snapshot[/blue]: {json.dumps(snapshot, indent=2, default=str)}")
        count += 1
        if loops > 0 and count >= loops:
            break
        time.sleep(cfg.execution.poll_seconds)


@app.command("paper-vs-copy")
def paper_vs_copy(
    config: Path = Path("config.yaml"),
    days: float = 7.0,
    poll_seconds: int = 0,
) -> None:
    cfg = load_bot_config(config)
    settings = load_env_settings()
    paper_trader = PaperTrader(cfg, settings)
    copy_trader = CopyPaperTrader(cfg, settings)

    started = time.time()
    deadline = started + (days * 24 * 60 * 60)
    interval = poll_seconds if poll_seconds > 0 else cfg.execution.poll_seconds

    while time.time() < deadline:
        snap_1 = paper_trader.step()
        snap_2 = copy_trader.step()
        write_json_report(settings.report_dir, "paper_snapshot", snap_1)
        write_json_report(settings.report_dir, "copy_paper_snapshot", snap_2)
        rprint(
            "[green]AB cycle[/green]: "
            f"paper_equity={snap_1['equity_usdt']:.2f} | copy_equity={snap_2['equity_usdt']:.2f}"
        )
        time.sleep(interval)


@app.command("toggle-kill-switch")
def toggle_kill_switch(value: bool = True, env_file: Path = Path(".env")) -> None:
    if not env_file.exists():
        raise typer.BadParameter(".env file not found")

    lines = env_file.read_text(encoding="utf-8").splitlines()
    updated = False
    for i, line in enumerate(lines):
        if line.startswith("KILL_SWITCH="):
            lines[i] = f"KILL_SWITCH={'true' if value else 'false'}"
            updated = True
            break
    if not updated:
        lines.append(f"KILL_SWITCH={'true' if value else 'false'}")

    env_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    rprint(f"[yellow]KILL_SWITCH set to {value}[/yellow]")


if __name__ == "__main__":
    app()
