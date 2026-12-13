"""Install CouncilFlow 3 from this folder: `python <this folder>/install.py [cf init options]`, run inside your repo.

Keep this folder where it is afterwards: the installed `cf` command runs the package next to this file.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from councilflow.cli import main  # noqa: E402

sys.exit(main(["init", *sys.argv[1:]]))
