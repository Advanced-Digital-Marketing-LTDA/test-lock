"""Entry point. A lock that cannot check refuses (exit 2)."""
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    from testlock.cli import main

    code = main()
except SystemExit:
    raise
except BaseException:
    traceback.print_exc()
    print("test-lock could not check this, so it refuses it.", file=sys.stderr)
    code = 2
sys.exit(code)
