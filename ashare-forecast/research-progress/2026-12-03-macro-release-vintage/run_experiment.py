#!/usr/bin/env python3
from pathlib import Path
import runpy
HERE = Path(__file__).resolve().parent
runpy.run_path(str(HERE / "parse_calendars.py"), run_name="__main__")
runpy.run_path(str(HERE / "analyze_regimes.py"), run_name="__main__")
