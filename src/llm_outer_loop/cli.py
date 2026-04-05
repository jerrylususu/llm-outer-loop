from __future__ import annotations

import argparse
from pathlib import Path

import uvicorn

from .app import create_app
from .config import AppConfig


def main() -> None:
    parser = argparse.ArgumentParser(description="单项目 LLM 编排器")
    parser.add_argument("command", nargs="?", default="serve", choices=["serve"], help="要执行的命令")
    parser.add_argument("--config", default="orchestrator.toml", help="配置文件路径")
    args = parser.parse_args()

    config = AppConfig.load(Path(args.config))
    uvicorn.run(
        create_app(Path(args.config)),
        host=config.server.host,
        port=config.server.port,
    )

