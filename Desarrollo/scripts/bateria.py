#!/usr/bin/env python3
"""Entrypoint para el control de batería."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from modules.bateria import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
