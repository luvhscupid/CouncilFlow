"""Entry point: `python -m councilflow`, or this file run directly (`python -I <path>`), as the installed `cf` does."""
import os
from pathlib import Path
import signal
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from councilflow.cli import main  # noqa: E402


def _stopped(signum, _frame):
    # Prevents: a host that stops a slow `cf check` leaving the run locked and the command still running.
    sys.exit(128 + signum)


if os.name != "nt":
    for s in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(s, _stopped)
sys.exit(main())
