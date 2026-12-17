#!/usr/bin/env python3
"""{{title}}

Describe what this tool does here.

Usage:
    python3 {{module}}.py INPUT [-o OUTPUT] [-v]

Author:  {{author}}
Created: {{date}}
"""

import argparse
import logging
import sys
from pathlib import Path

log = logging.getLogger("{{module}}")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="{{title}}")
    parser.add_argument("input", type=Path, help="file to read")
    parser.add_argument("-o", "--output", type=Path, help="file to write (default: print)")
    parser.add_argument("-v", "--verbose", action="store_true", help="show more detail")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(levelname)s: %(message)s")

    if not args.input.exists():
        log.error("%s not found", args.input)
        return 1

    {{cursor}}text = args.input.read_text(encoding="utf-8")
    result = text

    if args.output:
        args.output.write_text(result, encoding="utf-8")
        log.info("Wrote %s", args.output)
    else:
        print(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
