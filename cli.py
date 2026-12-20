"""Command-line entry point: python cli.py input.wav [output-directory]"""
import sys, json
from pathlib import Path
from pipeline import run_one
from store import ROOT, OUTPUTS_DIR, load_config

if len(sys.argv) < 2:
    raise SystemExit("Usage: python cli.py AUDIO_FILE [OUTPUT_DIRECTORY]")
config = load_config()
result = run_one(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else OUTPUTS_DIR, config["processing"], config)
print(json.dumps(result, indent=2))
