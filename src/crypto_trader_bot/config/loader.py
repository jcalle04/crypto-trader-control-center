from __future__ import annotations

from pathlib import Path

import yaml

from crypto_trader_bot.config.models import BotConfig, EnvSettings


def load_bot_config(config_path: Path) -> BotConfig:
    data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    return BotConfig.model_validate(data)


def load_env_settings() -> EnvSettings:
    settings = EnvSettings()
    settings.state_dir.mkdir(parents=True, exist_ok=True)
    settings.report_dir.mkdir(parents=True, exist_ok=True)
    return settings
