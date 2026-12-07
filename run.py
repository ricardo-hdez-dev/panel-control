#!/usr/bin/env python3
"""Lanzador del Centro de control."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from panel_control.app import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
