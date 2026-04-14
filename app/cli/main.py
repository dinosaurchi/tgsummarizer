from __future__ import annotations

import argparse
import asyncio
import json
from datetime import datetime


def build_parser() -> argparse.ArgumentParser:
    """Build the tgsumctl CLI argument parser."""
    parser = argparse.ArgumentParser(prog="tgsumctl", description="Telegram Topic Summary Bot CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # messages subcommand group
    messages_parser = subparsers.add_parser("messages", help="Query and export messages")
    msg_subparsers = messages_parser.add_subparsers(dest="subcommand", required=True)

    # messages count
    count_parser = msg_subparsers.add_parser("count", help="Count messages in range")
    count_parser.add_argument("--chat-id", type=int, required=True, help="Chat ID")
    count_parser.add_argument("--thread-id", type=int, default=None, help="Thread ID")
    count_parser.add_argument(
        "--from", type=str, required=True, dest="range_from", help="Start ISO datetime"
    )
    count_parser.add_argument(
        "--to", type=str, required=True, dest="range_to", help="End ISO datetime"
    )
    count_parser.add_argument("--json", action="store_true", dest="as_json", help="Output as JSON")

    # messages chunks
    chunks_parser = msg_subparsers.add_parser("chunks", help="Compute chunk plan for messages")
    chunks_parser.add_argument("--chat-id", type=int, required=True, help="Chat ID")
    chunks_parser.add_argument("--thread-id", type=int, default=None, help="Thread ID")
    chunks_parser.add_argument(
        "--from", type=str, required=True, dest="range_from", help="Start ISO datetime"
    )
    chunks_parser.add_argument(
        "--to", type=str, required=True, dest="range_to", help="End ISO datetime"
    )
    chunks_parser.add_argument("--batch-size", type=int, default=200, help="Batch size per chunk")
    chunks_parser.add_argument("--json", action="store_true", dest="as_json", help="Output as JSON")

    # messages export
    export_parser = msg_subparsers.add_parser("export", help="Export messages to markdown")
    export_parser.add_argument("--chat-id", type=int, required=True, help="Chat ID")
    export_parser.add_argument("--thread-id", type=int, default=None, help="Thread ID")
    export_parser.add_argument(
        "--from", type=str, required=True, dest="range_from", help="Start ISO datetime"
    )
    export_parser.add_argument(
        "--to", type=str, required=True, dest="range_to", help="End ISO datetime"
    )
    export_parser.add_argument("--offset", type=int, default=0, help="Offset for pagination")
    export_parser.add_argument("--limit", type=int, default=200, help="Limit for pagination")
    export_parser.add_argument("--format", type=str, default="md", dest="fmt", help="Output format")
    export_parser.add_argument("--stdout", action="store_true", help="Output to stdout")

    # messages stats
    stats_parser = msg_subparsers.add_parser("stats", help="Show message statistics")
    stats_parser.add_argument("--json", action="store_true", dest="as_json", help="Output as JSON")

    return parser


def main() -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args()

    if args.command != "messages":
        parser.print_help()
        return 1

    if args.subcommand == "count":
        return asyncio.run(_run_count(args))
    if args.subcommand == "chunks":
        return asyncio.run(_run_chunks(args))
    if args.subcommand == "export":
        return asyncio.run(_run_export(args))
    if args.subcommand == "stats":
        return asyncio.run(_run_stats(args))

    parser.print_help()
    return 1


async def _run_count(args: argparse.Namespace) -> int:
    """Run messages count command."""
    from app.cli.messages import run_count

    range_start = datetime.fromisoformat(args.range_from)
    range_end = datetime.fromisoformat(args.range_to)

    count = await run_count(
        chat_id=args.chat_id,
        thread_id=args.thread_id,
        range_start=range_start,
        range_end=range_end,
    )

    if args.as_json:
        print(json.dumps({"count": count}))
    else:
        print(count)
    return 0


async def _run_chunks(args: argparse.Namespace) -> int:
    """Run messages chunks command."""
    from app.cli.messages import run_chunks

    range_start = datetime.fromisoformat(args.range_from)
    range_end = datetime.fromisoformat(args.range_to)

    chunks = await run_chunks(
        chat_id=args.chat_id,
        thread_id=args.thread_id,
        range_start=range_start,
        range_end=range_end,
        batch_size=args.batch_size,
    )

    print(json.dumps(chunks, indent=2, default=str))
    return 0


async def _run_export(args: argparse.Namespace) -> int:
    """Run messages export command."""
    from app.cli.messages import run_export_stdout

    range_start = datetime.fromisoformat(args.range_from)
    range_end = datetime.fromisoformat(args.range_to)

    content = await run_export_stdout(
        chat_id=args.chat_id,
        thread_id=args.thread_id,
        range_start=range_start,
        range_end=range_end,
        offset=args.offset,
        limit=args.limit,
    )

    print(content, end="")
    return 0


async def _run_stats(args: argparse.Namespace) -> int:
    """Run messages stats command."""
    from app.cli.messages import run_stats

    stats = await run_stats()

    if args.as_json:
        print(json.dumps(stats, indent=2, default=str))
    else:
        print(f"Total messages: {stats['total_messages']}")
        print(f"Total versions: {stats['total_versions']}")
        runs = stats.get("completed_runs", {})
        for run_type, count in runs.items():
            print(f"Completed {run_type} runs: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
