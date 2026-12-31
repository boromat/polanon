"""What the packaged program runs: the same as ``python -m polanon_desktop``."""

import sys

from polanon_desktop.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
