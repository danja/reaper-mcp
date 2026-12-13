#!/usr/bin/env python3
"""
Enable the reapy distant API in REAPER.

Run this script from within REAPER:
  1. Open REAPER
  2. Go to Actions > Run ReaScript
  3. Select this file

After running, restart REAPER for the changes to take effect.
"""

import sys
from pathlib import Path


# REAPER embeds Python rather than activating this project's virtual
# environment. Add the matching venv site-packages directory explicitly so
# that ``import reapy`` resolves to the installation used by the MCP server.
# REAPER's embedded interpreter does not define ``__file__``, so try several
# ways of locating the repository root.
import os

DEFAULT_REPO_ROOT = Path.home() / "github" / "reaper-mcp"

candidates = []
if os.environ.get("REAPER_MCP_ROOT"):
    candidates.append(Path(os.environ["REAPER_MCP_ROOT"]))
try:
    candidates.append(Path(__file__).resolve().parent.parent)
except NameError:
    pass
if sys.argv and sys.argv[0]:
    candidates.append(Path(sys.argv[0]).resolve().parent.parent)
candidates.append(DEFAULT_REPO_ROOT)

venv_rel = (
    Path("venv")
    / "lib"
    / f"python{sys.version_info.major}.{sys.version_info.minor}"
    / "site-packages"
)

site_packages = next(
    (root / venv_rel for root in candidates if (root / venv_rel).is_dir()), None
)

if site_packages is None:
    raise RuntimeError(
        "Could not find the reaper-mcp virtual environment. Looked in: "
        + ", ".join(str(root / venv_rel) for root in candidates)
        + ". Set REAPER_MCP_ROOT or create the venv with the same Python "
        "version configured in REAPER."
    )

sys.path.insert(0, str(site_packages))

import reapy

reapy.config.enable_dist_api()
print("reapy distant API enabled. Please restart REAPER.")
