#!/usr/bin/env python3
"""
CLI entry for fortest (thin wrapper).
"""

import sys

from fortest.cli import main

if __name__ == "__main__":
    sys.exit(main())
