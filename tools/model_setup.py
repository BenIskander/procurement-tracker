"""Explicit model installation, existing-bundle selection and image-path checks."""

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tracker.local_model import ModelManager


def default_cache():
    return os.environ.get("PROCUREMENT_ANALYSIS_CACHE") or str(
        Path(os.environ.get("LOCALAPPDATA", Path.home()))
        / "ProcurementTracker/analysis-cache"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", default=default_cache())
    commands = parser.add_subparsers(dest="command", required=True)
    install = commands.add_parser(
        "install",
        help="Download pinned assets or copy an existing verified local bundle",
    )
    choice = install.add_mutually_exclusive_group(required=True)
    choice.add_argument(
        "--download",
        action="store_true",
        help="Allow this one-time installation download",
    )
    choice.add_argument(
        "--existing",
        help="Local folder containing both model GGUFs and the pinned runtime ZIP",
    )
    commands.add_parser(
        "status", help="Read local installation status without downloading"
    )
    check = commands.add_parser(
        "check-image", help="Run a local PNG crop through the real vision components"
    )
    check.add_argument("image")
    clear = commands.add_parser(
        "clear", help="Stop inference and remove this application's model assets"
    )
    clear.add_argument("--confirm", action="store_true", required=True)
    args = parser.parse_args()
    manager = ModelManager(args.cache)
    try:
        if args.command == "install":
            print(json.dumps(manager.install(existing_dir=args.existing), indent=2))
        elif args.command == "status":
            print(json.dumps(manager.status(), indent=2))
        elif args.command == "check-image":
            result = manager.propose(Path(args.image).read_bytes(), {})
            print(
                json.dumps(
                    {"proposals": result, "metrics": manager.status()["metrics"]},
                    indent=2,
                )
            )
        else:
            print(json.dumps(manager.clear_cache(confirm=args.confirm), indent=2))
    finally:
        manager.stop()


if __name__ == "__main__":
    main()
