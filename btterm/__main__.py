"""Ponto de entrada: `btterm` ou `python -m btterm`."""

from __future__ import annotations

import sys


def main() -> int:
    from .app import TerminalBR

    try:
        TerminalBR().run()
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
