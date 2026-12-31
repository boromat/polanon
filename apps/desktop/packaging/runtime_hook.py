"""Runs in the packaged program before anything else.

On Linux the program is started with ``LD_LIBRARY_PATH`` naming its own folder, and every program it
starts in turn, the default browser or tesseract, would load our libraries in place of its own. The
loader read the variable when this process began, so putting it back changes only the others.
"""

import os
import sys

if sys.platform.startswith("linux"):
    before = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
    os.environ.pop("LD_LIBRARY_PATH", None)
    if before:
        os.environ["LD_LIBRARY_PATH"] = before
