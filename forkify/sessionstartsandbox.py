#!/usr/bin/env python3
"""SessionStart hook. Make this session's folder in the project's .git/saddler."""

import json
import sys

from pretoolusewrite import record


if __name__ == "__main__":
    record(json.load(sys.stdin))
