#!/usr/bin/env python3
"""Single executable entry point for the local South African finance adviser."""

from __future__ import annotations

import sys

import finance_cli


def main() -> int:
    arguments = finance_cli.parser().parse_args()
    return arguments.func(arguments)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc
    except KeyboardInterrupt:
        raise SystemExit(130)
