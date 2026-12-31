"""Start LinuxShare's own helper modules without trusting the current directory.

``python -m module`` puts the working directory first on ``sys.path``. Started
from a directory someone else can write to (Downloads, /tmp, a cloned project),
a planted ``uuid.py`` or ``gi/`` would then run as the user. ``python -P`` fixes
this only on Python 3.11+, so a small bootstrap covers 3.10 as well.
"""

from __future__ import annotations

import os
import sys

# sys and runpy: sys is built in, and runpy is imported after '' is dropped.
_BOOTSTRAP = (
    "import sys\n"
    "sys.path[:] = [p for p in sys.path if p not in ('', '.')]\n"
    "root, module = sys.argv[1:3]\n"
    "if root not in sys.path: sys.path.append(root)\n"
    "sys.argv[:] = [module, *sys.argv[3:]]\n"
    "import runpy\n"
    "runpy.run_module(module, run_name='__main__', alter_sys=True)\n"
)


def module_command(module: str, *args: str) -> list[str]:
    """Return the argv that runs *module* from this installation."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return [sys.executable, "-c", _BOOTSTRAP, root, module, *args]
