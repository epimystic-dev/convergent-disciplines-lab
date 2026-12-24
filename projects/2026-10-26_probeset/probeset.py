"""The old name of this tool, which is now called threadprobes.

Python itself would end `python -m probeset` with exit code 1, and 1 is also a result of this
tool. A pipeline that accepts 1 would then go on although nothing was checked.
"""

import sys

if __name__ != "__main__":
    raise ImportError("probeset is now called threadprobes")
sys.stderr.write("probeset is now called threadprobes; nothing was checked. Run: python -m threadprobes\n")
sys.exit(2)
