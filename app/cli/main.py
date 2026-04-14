from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from app.cli.messages import QueryArgs, run_count, run_export
from app.config import get_settings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="msgctl")
    subparsers = parser.add_subparsers(dest="command", required=True)

    count_parser = subparsers.add_parser("count")
    count_parser.add_argument("--chat-id", type=int, required=True)
    count_parser.add_argument("--thread-id", type=int, required=False)
    count_parser.add_argument("--window", required=True)

    export_parser = subparsers.add_parser("export")
    export_parser.add_argument("--chat-id", type=int, required=True)
    export_parser.add_argument("--thread-id", type=int, required=False)
    export_parser.add_argument("--window", required=True)
    export_parser.add_argument("--output", required=True)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    settings = get_settings()
    query = QueryArgs(
        chat_id=args.chat_id,
        thread_id=getattr(args, "thread_id", None),
        window=args.window,
        timezone_name=settings.timezone,
    )
    if args.command == "count":
        result = asyncio.run(run_count(query))
        print(result)
        return 0
    if args.command == "export":
        path = asyncio.run(run_export(query, Path(args.output)))
        print(path)
        return 0
    raise ValueError(f"Unsupported command: {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
