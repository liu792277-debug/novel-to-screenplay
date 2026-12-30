#!/usr/bin/env python3
"""Backward-compatible V67/V69 entry point forwarding to V72 canonical screenplay validator."""
import importlib.util
from pathlib import Path

SOURCE = Path(__file__).resolve().parent / 'validate_screenplay.py'
SPEC = importlib.util.spec_from_file_location('screenplay_v72', SOURCE)
CORE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CORE)
validate = CORE.validate

if __name__ == '__main__':
    CORE.main()
