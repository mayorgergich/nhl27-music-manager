#!/usr/bin/env python3
"""Builds the Linux AppImage: one file with the app, a private copy of Python and the parts of Qt the app uses. Runs on
Linux (x86-64).

  python tools/build_linux.py              -> dist/NHL27-Music-Manager-<version>-linux-x86_64.AppImage

The downloads are pinned with their SHA-256 and kept in dist/downloads.
"""
import hashlib
import io
import json
import lzma
import os
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST, PARTS = ROOT / "dist", ROOT / "tools/linux"
ID = "nhl27-music-manager"
GITHUB = "https://github.com"
PYTHON = (f"{GITHUB}/astral-sh/python-build-standalone/releases/download/20261215/"
          "cpython-3.14.11%2B20261215-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz",
          "af8720bd1e0d71d84f3da6cbf0d8ac93fc1bc381e868f173c880a3f134bd0b19")
RUNTIME = (f"{GITHUB}/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64",
           "2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d")
APPIMAGETOOL = (f"{GITHUB}/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage",      # for its mksquashfs
                "ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0")
WHEELS = {   # project: (version, file, sha256)
    "PySide6-Essentials": ("6.12.1", "pyside6_essentials-6.12.1-cp310-abi3-manylinux_2_34_x86_64.whl",
                           "a00502f8690532b30eb5a40fc2b9268cb43448c668030812f29b542c09f5cec2"),
    "shiboken6": ("6.12.1", "shiboken6-6.12.1-cp310-abi3-manylinux_2_34_x86_64.whl",
                  "d03e14ac31e1c14929ac3962120000165a14d87ffef518c6b06457786c1b6f03"),
}
DEBIAN = "https://deb.debian.org/debian/"
X11 = (      # small X11 libraries Qt needs and some systems lack; used only where the system has none
    ("pool/main/libx/libxcb/libxcb-randr0_1.14-3_amd64.deb",
     "bc80d4f9a07ff56a14947339d6e26bcfa3da4100fa2c8ada80589fef88bb5138"),
    ("pool/main/libx/libxcb/libxcb-render0_1.14-3_amd64.deb",
     "3d653df34e5cd35a78a9aff1d90c18ec0200e5574e27bc779315b855bea2ecc0"),
    ("pool/main/libx/libxcb/libxcb-shape0_1.14-3_amd64.deb",
     "d0f942240fc5c1b11514c726a1cba1bad80506a15c837ce2a9f11c9b313c4851"),
    ("pool/main/libx/libxcb/libxcb-shm0_1.14-3_amd64.deb",
     "0751b48b1c637b5b0cb080159c29b8dd83af8ec771a21c8cc26d180aaab0d351"),
    ("pool/main/libx/libxcb/libxcb-sync1_1.14-3_amd64.deb",
     "53e7f18c8a95b2be2024537a753b6bd914af5f4c7aeed175f61155a5a3c8fe88"),
    ("pool/main/libx/libxcb/libxcb-xfixes0_1.14-3_amd64.deb",
     "939b29a4eaad5972ba379c2b5f29cf51d7d947b10e68cc2fe96238efcd3d63c2"),
    ("pool/main/libx/libxcb/libxcb-xinerama0_1.14-3_amd64.deb",
     "967eab7a4160fc1d989b9a489220174654feb4c71c02c9e95e66fea5db35a605"),
    ("pool/main/libx/libxcb/libxcb-xkb1_1.14-3_amd64.deb",
     "91d9359576312d2d868114b49d4fddeb264542fe98d5dbb7bd0b7f61cec86562"),
    ("pool/main/libx/libxkbcommon/libxkbcommon-x11-0_1.0.3-2_amd64.deb",
     "c786f80d1a5405e96167ebbebdd7d100b356c0a3ae0f87fb6f65f05f2e723f72"),
    ("pool/main/libx/libxkbcommon/libxkbcommon0_1.0.3-2_amd64.deb",
     "d74d0b9f0a6641b44c279644c7ac627fa7a9b92350b7c6ff37da94352885bcfc"),
    ("pool/main/x/xcb-util-cursor/libxcb-cursor0_0.1.1-4_amd64.deb",
     "bab731cd0143303f77461dd0a03ad20807bd3d767d5d6af6a11ff99c3b7aeac3"),
    ("pool/main/x/xcb-util-image/libxcb-image0_0.4.0-1+b3_amd64.deb",
     "36a381bb18c9f349a53457c66b3d1825631f3e50c4f6c12326cf05257302172d"),
    ("pool/main/x/xcb-util-keysyms/libxcb-keysyms1_0.4.0-1+b2_amd64.deb",
     "aed1436db9a3e63b10d00c4ed16248b5c82b5dd2963a83a761f406af65eb4b49"),
    ("pool/main/x/xcb-util-renderutil/libxcb-render-util0_0.3.9-1+b1_amd64.deb",
     "be4b38a63e65c84e2f1322f044d05a9baa677e0f3dc68b742a0a109a3ff40ae9"),
    ("pool/main/x/xcb-util-wm/libxcb-icccm4_0.4.1-1.1_amd64.deb",
     "f323194cb04cd4e5ae064fafec39db6dcf8a431cbd65a0bc53fa6c359862d8ff"),
    ("pool/main/x/xcb-util/libxcb-util1_0.4.0-1+b1_amd64.deb",
     "4c48af51fb2ac1be0490067e7450aeda27bf6c6c395165de02199eee4835336f"),
)
# Qt: the same Python modules as in the Windows zip, and the Linux plugins behind them.
QT_MODULES = ("QtCore", "QtGui", "QtWidgets", "QtDBus")
PLUGINS = (r"platforms/libq(xcb|wayland.*|offscreen)\.so", r"platformthemes/libqxdgdesktopportal\.so", r"xcbglintegrations/.*\.so",
           r"wayland-[^/]+/.*\.so", r"imageformats/libq(svg|jpeg|ico)\.so", r"iconengines/libqsvgicon\.so")
# What every Linux desktop brings and an AppImage must not (graphics drivers, C library, fonts, display servers).
SYSTEM = re.compile(r"(ld-linux-x86-64|libc|libm|libdl|librt|libpthread|libutil|libresolv|libgcc_s|libstdc\+\+|libz|libGL|libEGL|libGLX|"
                    r"libOpenGL|libX11|libX11-xcb|libxcb|libxcb-glx|libfontconfig|libfreetype|libdbus-1|libglib-2\.0|libgthread-2\.0|"
                    r"libdrm|libgbm|libwayland-(client|cursor|egl|server)|libgssapi_krb5|libbrotli(common|dec)|libzstd)\.so(\.\d+)*$")


def fetch(url, sha, name=None) -> bytes:
    path = DIST / "downloads" / (name or url.rpartition("/")[2].replace("%2B", "+"))
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        print("downloading", path.name)
        with urllib.request.urlopen(url, timeout=60) as r:
            path.write_bytes(r.read())
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != sha:
        sys.exit(f"{path} has the wrong checksum: delete it and try again")
    return data


def wheel(project) -> zipfile.ZipFile:
    version, file, sha = WHEELS[project]
    url = None
    if not (DIST / "downloads" / file).is_file():
        with urllib.request.urlopen(f"https://pypi.org/pypi/{project}/{version}/json", timeout=60) as r:
            url = next(u["url"] for u in json.load(r)["urls"] if u["filename"] == file)
    return zipfile.ZipFile(io.BytesIO(fetch(url, sha, file)))


def needs(b: bytes) -> list[str]:
    """The libraries a Linux program or library links to."""
    if b[:5] != b"\x7fELF\x02":
        return []
    at, size, count = struct.unpack_from("<Q", b, 32)[0], struct.unpack_from("<H", b, 54)[0], struct.unpack_from("<H", b, 56)[0]
    heads = [struct.unpack_from("<IIQQQQ", b, at + size * i) for i in range(count)]              # type, flags, offset, address, -, length

    def place(address):
        return next(o + address - v for t, _f, o, v, _p, n in heads if t == 1 and v <= address < v + n)
    dynamic = next(((o, n) for t, _f, o, _v, _p, n in heads if t == 2), None)
    if dynamic is None:
        return []
    tags = [struct.unpack_from("<QQ", b, dynamic[0] + i) for i in range(0, dynamic[1], 16)]
    tags = tags[:next((i for i, (t, _v) in enumerate(tags) if t == 0), len(tags))]
    text = place(next(v for t, v in tags if t == 5))
    return [b[text + v:b.index(b"\0", text + v)].decode().rpartition("/")[2] for t, v in tags if t == 1]


def qt_files(z: zipfile.ZipFile) -> set[str]:
    names = {n for n in z.namelist() if not n.endswith("/")}
    want = {f"PySide6/{m}.abi3.so" for m in QT_MODULES}
    want |= {n for n in names if re.fullmatch(r"PySide6/[^/]+\.py", n) or n == "PySide6/PySide6_Essentials.json"}
    want |= {n for n in names if any(re.fullmatch("PySide6/Qt/plugins/" + p, n) for p in PLUGINS)}
    if missing := want - names:
        sys.exit(f"not in the Qt package: {sorted(missing)}")
    libs = {n.rpartition("/")[2]: n for n in names if re.fullmatch(r"PySide6/(Qt/lib/)?[^/]+\.so[^/]*", n)}
    todo = [n for n in want if ".so" in n]
    while todo:
        for lib in needs(z.read(todo.pop())):
            n = libs.get(lib)
            if n and n not in want:
                want.add(n)
                todo.append(n)
    return want


def deb_libraries(data: bytes):
    """(name, bytes, linked name) of the libraries in a Debian package."""
    at = 8
    while at < len(data):
        name, size = data[at:at + 16].decode().strip().rstrip("/"), int(data[at + 48:at + 58])
        if name.startswith("data.tar"):
            with tarfile.open(fileobj=io.BytesIO(lzma.decompress(data[at + 60:at + 60 + size]))) as t:
                members = t.getmembers()
                for m in members:
                    base = m.name.rpartition("/")[2]
                    if m.issym() and ".so." in base:
                        yield base, t.extractfile(next(x for x in members if x.name.rpartition("/")[2] == m.linkname)).read(), None
                    elif m.isfile() and base == "copyright":
                        yield None, t.extractfile(m).read(), m.name.split("/")[-2]
        at += 60 + size + size % 2


def main():
    version = re.search(r'VERSION = "([^"]+)"', (ROOT / "manager/music_manager.py").read_text(encoding="utf-8"))[1]
    out = DIST / "linux/AppDir"
    shutil.rmtree(out.parent, ignore_errors=True)
    lic, x11 = out / "licenses", out / "x11"
    x11.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(fetch(*PYTHON))) as t:
        t.extractall(out, filter="data")                                   # -> python/
    py = out / "python"
    lib = next(py.glob("lib/python3.*"))
    for extra in ("include", "share", "lib/pkgconfig", *(f"lib/{lib.name}/{d}" for d in ("test", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3"))):
        shutil.rmtree(py / extra, ignore_errors=True)
    for p in [*py.glob("lib/tcl*"), *py.glob("lib/tk*"), *py.glob("lib/itcl*"), *py.glob("lib/thread*"), *lib.glob("site-packages/pip*"), *py.glob("lib/libt*"), *py.glob("lib/libpython*"),
              *lib.glob("lib-dynload/_tkinter*")]:
        shutil.rmtree(p) if p.is_dir() else p.unlink()
    for p in py.glob("bin/*"):
        if not re.fullmatch(r"python3(\.\d+)?", p.name):
            p.unlink()
    site = lib / "site-packages"
    lic.mkdir()
    shutil.copy(lib / "LICENSE.txt", lic / "Python.txt")
    for project in WHEELS:
        z = wheel(project)
        keep = qt_files(z) if project.startswith("PySide6") else \
            {n for n in z.namelist() if not re.search(r"/tests?/|\.(pyi|a|h|c)$|^bin/", n)}
        for n in sorted(keep):
            if ".dist-info/" not in n and not n.endswith("/"):
                z.extract(n, site)
        for n in z.namelist():
            if re.search(r"\.dist-info/(licenses/|LICEN[CS]E|METADATA$)", n) and not n.endswith(("/", "Qt-Commercial.txt")):
                p = lic / project / n.split(".dist-info/", 1)[1].replace("licenses/", "")
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(z.read(n))
    for file, sha in X11:
        for name, data, package in deb_libraries(fetch(DEBIAN + file, sha)):
            target = x11 / name if name else lic / "x11" / f"{package}.txt"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    links = {p.name: [n for n in needs(p.read_bytes()) if (x11 / n).is_file()] for p in x11.iterdir()}
    order = []
    while len(order) < len(links):                                         # a library after the ones it links to
        order += sorted(n for n, needed in links.items() if n not in order and all(x in order for x in needed))
    (x11 / "order.txt").write_text("\n".join(order) + "\n", encoding="ascii")
    shutil.copy(PARTS / "sitecustomize.py", site / "sitecustomize.py")
    for f in sorted((ROOT / "tools/licenses").iterdir()):
        shutil.copy(f, lic / f.name)
    skip = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(ROOT / "manager", out / "manager", ignore=skip)
    shutil.copy(ROOT / "LICENSE", out / "LICENSE")
    shutil.copy(PARTS / "AppRun", out / "AppRun")
    (out / "AppRun").chmod(0o755)
    shutil.copy(PARTS / f"{ID}.desktop", out / f"{ID}.desktop")
    shutil.copy(ROOT / "manager/icon.svg", out / f"{ID}.svg")
    (out / ".DirIcon").symlink_to(f"{ID}.svg")

    here = {p.name for p in out.rglob("*.so*")}
    unknown = sorted({n for p in out.rglob("*") if p.is_file() and not p.is_symlink() for n in needs(p.read_bytes())
                      if n not in here and not SYSTEM.match(n)})
    if unknown:
        sys.exit(f"these libraries are neither in the package nor on every system: {unknown}")
    # the file is read-only when it runs: compile now, or every start would do it again (-s, -p: without this PC's folder names)
    subprocess.run([py / "bin/python3", "-IB", "-m", "compileall", "-qf", "--invalidation-mode", "unchecked-hash",
                    "-s", out, "-p", "/nhl27-music-manager", out / "manager", lib],
                   check=True, stdout=subprocess.DEVNULL)

    named = [str(p.relative_to(out)) for p in out.rglob("*") if p.is_file() and str(ROOT).encode() in p.read_bytes()]
    if named:
        sys.exit(f"these files name a folder of this PC: {named[:5]}")

    tool = DIST / "linux/appimagetool"
    tool.write_bytes(fetch(*APPIMAGETOOL))
    tool.chmod(0o755)
    subprocess.run([tool, "--appimage-extract"], check=True, cwd=tool.parent, stdout=subprocess.DEVNULL)
    squash = next((tool.parent / "squashfs-root").rglob("mksquashfs"))
    image = tool.parent / "app.squashfs"
    subprocess.run([squash, out, image, "-root-owned", "-noappend", "-comp", "zstd", "-Xcompression-level", "19", "-b", "1M", "-quiet", "-no-progress"],
                   check=True, env={**os.environ, "SOURCE_DATE_EPOCH": "0"})
    target = DIST / f"NHL27-Music-Manager-{version}-linux-x86_64.AppImage"
    target.write_bytes(fetch(*RUNTIME) + image.read_bytes())
    target.chmod(0o755)
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file() and not p.is_symlink())
    print(f"{target}  {target.stat().st_size / 1e6:.1f} MB, {size / 1e6:.0f} MB unpacked, sha256 {hashlib.sha256(target.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
