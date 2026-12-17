"""GUI entry point used to build the standalone Windows executable."""

import os
import sys
from pathlib import Path

from nachalibre.gui import main


if __name__ == "__main__":
	# Keep generated settings, logs, and outputs beside the executable in Local AppData.
	if getattr(sys, "frozen", False):
		os.chdir(Path(sys.executable).resolve().parent)
	raise SystemExit(main())
