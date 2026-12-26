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
    for s in (signal.SIGTERM, signal.SIGHUP):  # a second signal must not interrupt the clean-up
        signal.signal(s, lambda *_: None)
    sys.exit(128 + signum)


if os.name != "nt":
    for s in (signal.SIGTERM, signal.SIGHUP):
        if signal.getsignal(s) != signal.SIG_IGN:  # nohup stays nohup
            signal.signal(s, _stopped)
sys.exit(main())
