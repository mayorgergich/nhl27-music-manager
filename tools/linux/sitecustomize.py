"""Inside the AppImage only: some systems lack small X11 libraries that Qt needs. The system's own copy is taken when there
is one, else the one in x11/. A library that is loaded once is found by Qt later, so no search path has to be changed."""
import ctypes
from pathlib import Path

HERE = Path(__file__).resolve().parents[4] / "x11"
XKB, XKB_X11 = "libxkbcommon.so.0", "libxkbcommon-x11.so.0"


def load(source) -> bool:
    try:
        ctypes.CDLL(str(source), mode=ctypes.RTLD_GLOBAL)
        return True
    except OSError:
        return False


for name in (HERE / "order.txt").read_text().split():
    if name not in (XKB, XKB_X11):
        load(name) or load(HERE / name)
# These two share private data, so a mixed pair crashes: both from the system (the second brings the first), or both from here.
load(XKB_X11) or (load(HERE / XKB) and load(HERE / XKB_X11))
