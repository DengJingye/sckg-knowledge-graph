"""Source-checkout and installed-wheel paths for the standalone package."""

import os
from pathlib import Path


PACKAGE_ROOT = Path(__file__).resolve().parent
_SOURCE_ROOT = PACKAGE_ROOT.parents[1]
_CONFIGURED_HOME = os.getenv("SCKG_GRAPH_HOME")
if _CONFIGURED_HOME:
    PROJECT_ROOT = Path(_CONFIGURED_HOME).expanduser().resolve()
elif (_SOURCE_ROOT / "pyproject.toml").is_file():
    PROJECT_ROOT = _SOURCE_ROOT
else:
    PROJECT_ROOT = Path.cwd().resolve()
RESOURCE_ROOT = PACKAGE_ROOT / "resources"
DEFAULT_DATA_DIR = PROJECT_ROOT / "data" if (PROJECT_ROOT / "data").is_dir() else RESOURCE_ROOT / "data"
DEFAULT_CONTRACT_ROOT = (
    PROJECT_ROOT / "contracts" / "tools"
    if (PROJECT_ROOT / "contracts" / "tools").is_dir()
    else RESOURCE_ROOT / "contracts" / "tools"
)
DEFAULT_ENVIRONMENT_ROOT = (
    PROJECT_ROOT / "environments"
    if (PROJECT_ROOT / "environments").is_dir()
    else RESOURCE_ROOT / "environments"
)
DEFAULT_GRAPH_DIR = PROJECT_ROOT / "data" / "knowledge_graph_v2"
