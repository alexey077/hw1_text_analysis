"""Start the same Python app using the preview daemon's host and port."""

import argparse
import os
from pathlib import Path
import sys


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--host", default="0.0.0.0")
parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "5173")))
parser.add_argument("--strictPort", action="store_true", help=argparse.SUPPRESS)
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
python = root / ".venv" / "bin" / "python"
executable = str(python) if python.exists() else sys.executable
os.chdir(root)
os.execv(executable, [executable, "-m", "uvicorn", "main:app", "--host", args.host,
                      "--port", str(args.port), "--no-access-log"])
