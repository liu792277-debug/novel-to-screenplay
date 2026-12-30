#!/usr/bin/env python3
"""Backward-compatible V67/V69 entry point in v67-screen-transition skill forwarding to stage2-screenplay-v72 validator."""
import importlib.util
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2] / 'stage2-screenplay-v72' / 'scripts' / 'validate_screenplay.py'
SPEC = importlib.util.spec_from_file_location('screenplay_v72', SOURCE)
CORE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CORE)
validate = CORE.validate

if __name__ == '__main__':
    CORE.main()
