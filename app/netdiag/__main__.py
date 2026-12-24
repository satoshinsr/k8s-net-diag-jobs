"""Run every check in the list and print one sanitised report.

Exit codes: 0 nothing failed, 1 at least one check failed, 2 the check list is unusable.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import report
from .checks import run_check
from .config import ConfigError, load


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="netdiag", description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--format", choices=["json", "markdown"], default="json")
    args = parser.parse_args(argv)
    try:
        checks = load(args.config)
    except ConfigError as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        return 2
    result = report.build([run_check(check) for check in checks])
    print(json.dumps(result) if args.format == "json" else report.markdown(result), end="\n")
    return 1 if result["summary"]["fail"] else 0


if __name__ == "__main__":
    sys.exit(main())
