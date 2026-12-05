#!/usr/bin/env python3
"""Backward-compatible V67/V69 entry point in v67-screen-transition skill forwarding to stage2-screenplay-v72 validator."""
import importlib.util
import json
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2] / 'stage2-screenplay-v72' / 'scripts' / 'validate_screenplay.py'
SPEC = importlib.util.spec_from_file_location('screenplay_v72', SOURCE)
CORE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CORE)
validate = CORE.validate

if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit('用法：validate_screenplay_v67.py <稿件.txt>')
    result = validate(Path(sys.argv[1]).read_text(encoding='utf-8-sig'))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result['ok'] else 1)
