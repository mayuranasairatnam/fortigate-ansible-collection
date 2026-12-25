"""
Load this checkout through its collection namespace without installing it.
"""

import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for name, path in [
    ("ansible_collections", ROOT.parent.parent),
    ("ansible_collections.netauto", ROOT.parent),
    ("ansible_collections.netauto.fortigate", ROOT),
]:
    if name not in sys.modules:
        package = types.ModuleType(name)
        package.__path__ = [str(path)]
        sys.modules[name] = package
