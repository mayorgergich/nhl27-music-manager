#!/usr/bin/env python3
"""Builds the Windows zip: the app, a private copy of Python, the parts of Qt the app uses, and the .exe that starts it.
Runs on any system that has LLVM (clang, lld-link, llvm-dlltool, llvm-rc) for the .exe.

  python tools/build_windows.py            -> dist/NHL27-Music-Manager-<version>-windows.zip

The downloads are pinned with their SHA-256 and kept in dist/downloads.
"""
import hashlib
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
NAME = "NHL 27 Music Manager"
PAGE = "https://github.com/mayorgergich/nhl27-music-manager"
PYTHON = ("python-3.14.10-embed-amd64.zip", "https://www.python.org/ftp/python/3.14.10/python-3.14.10-embed-amd64.zip",
          "90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159")
WHEELS = {   # project: (version, file, sha256)
    "PySide6-Essentials": ("6.12.1", "pyside6_essentials-6.12.1-cp310-abi3-win_amd64.whl",
                           "b5b31abbf2d5c64e8b756d81b198744ef62b0a3c47f0e33ca87523fdd369a9ea"),
    "shiboken6": ("6.12.1", "shiboken6-6.12.1-cp310-abi3-win_amd64.whl",
                  "2f1946526681a6b18c5cb9bc3dd40c30d1eb1e074d5ae092ab05ecdd9b50b8ff"),
}
# Qt: the Python modules the program imports, and the plugins behind them. The DLLs follow from what these files link to.
QT_MODULES = ("QtCore", "QtGui", "QtWidgets")
PLUGINS = ("platforms/qwindows.dll", "platforms/qoffscreen.dll", "imageformats/qsvg.dll", "imageformats/qjpeg.dll",
           "imageformats/qico.dll", "iconengines/qsvgicon.dll", "styles/qmodernwindowsstyle.dll")
LAUNCHER = ROOT / "tools/windows"
IMPORTS = {"kernel32": ("GetModuleFileNameW", "GetFileAttributesW", "GetCommandLineW", "CreateProcessW", "CloseHandle", "ExitProcess"),
           "user32": ("MessageBoxW", "AllowSetForegroundWindow")}


def fetch(name, url, sha):
    path = DIST / "downloads" / name
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        if url is None:
            project, version = next((p, v) for p, (v, f, _s) in WHEELS.items() if f == name)
            with urllib.request.urlopen(f"https://pypi.org/pypi/{project}/{version}/json", timeout=60) as r:
                url = next(u["url"] for u in json.load(r)["urls"] if u["filename"] == name)
        print("downloading", name)
        with urllib.request.urlopen(url, timeout=60) as r:
            path.write_bytes(r.read())
    if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
        sys.exit(f"{path} has the wrong checksum: delete it and try again")
    return zipfile.ZipFile(path)


def imports(b: bytes) -> list[str]:
    """The DLL names a Windows program or library links to (normal and delayed)."""
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    if b[pe:pe + 4] != b"PE\0\0":
        return []
    sections, opt = struct.unpack_from("<H", b, pe + 6)[0], struct.unpack_from("<H", b, pe + 20)[0]
    dirs = pe + 24 + (112 if struct.unpack_from("<H", b, pe + 24)[0] == 0x20B else 96)
    table = [struct.unpack_from("<IIII", b, pe + 24 + opt + 40 * i + 8) for i in range(sections)]

    def at(rva):
        for size, va, raw, ptr in table:
            if va <= rva < va + max(size, raw):
                return rva - va + ptr
        return None
    out = []
    for index, step, field in ((1, 20, 12), (13, 32, 4)):
        p = at(struct.unpack_from("<I", b, dirs + 8 * index)[0]) if struct.unpack_from("<I", b, dirs + 8 * index)[0] else None
        while p is not None:
            rva = struct.unpack_from("<I", b, p + field)[0]
            if not rva:
                break
            o = at(rva)
            out.append(b[o:b.index(b"\0", o)].decode("ascii"))
            p += step
    return out


def qt_files(z: zipfile.ZipFile) -> set[str]:
    names = set(z.namelist())
    want = {f"PySide6/{m}.pyd" for m in QT_MODULES} | {f"PySide6/plugins/{p}" for p in PLUGINS}
    want |= {n for n in names if re.fullmatch(r"PySide6/[^/]+\.py", n) or n in ("PySide6/PySide6_Essentials.json",)}
    missing = want - names
    if missing:
        sys.exit(f"not in the Qt package: {sorted(missing)}")
    dlls = {n.rpartition("/")[2].lower(): n for n in names if n.count("/") == 1 and n.endswith(".dll")}
    todo = [n for n in want if n.endswith((".dll", ".pyd"))]
    while todo:
        for d in imports(z.read(todo.pop())):
            n = dlls.get(d.lower())
            if n and n not in want:
                want.add(n)
                todo.append(n)
    return want


def launcher(target: Path, version: str):
    """The .exe with the app's icon and version (tools/windows/launcher.c). The same sources give the same bytes."""
    numbers = ",".join((version.split(".") + ["0"] * 4)[:4])
    names = {"FileDescription": NAME, "ProductName": NAME, "FileVersion": version, "ProductVersion": version,
             "OriginalFilename": target.name, "LegalCopyright": "MIT licence", "CompanyName": "NHL 27 Music Manager project"}
    values = "\n".join(f'VALUE "{k}", "{v}"' for k, v in names.items())
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)

        def run(*cmd):
            try:
                subprocess.run([str(c) for c in cmd], check=True, cwd=t)
            except (OSError, subprocess.CalledProcessError) as e:
                sys.exit(f"the .exe could not be built ({e}): LLVM is needed (clang, lld-link, llvm-dlltool, llvm-rc)")
        for n in ("launcher.c", "launcher.manifest", "icon.ico"):
            shutil.copy(LAUNCHER / n, t / n)
        (t / "app.rc").write_text(f"""1 ICON "icon.ico"
1 24 "launcher.manifest"
1 VERSIONINFO
FILEVERSION {numbers}
PRODUCTVERSION {numbers}
FILEOS 0x40004
FILETYPE 1
BEGIN
BLOCK "StringFileInfo" BEGIN BLOCK "040904B0" BEGIN
{values}
END END
BLOCK "VarFileInfo" BEGIN VALUE "Translation", 0x409, 1200 END
END
""", encoding="ascii")
        run("llvm-rc", "/no-preprocess", "/fo", "app.res", "app.rc")
        for dll, functions in IMPORTS.items():
            (t / f"{dll}.def").write_text(f"LIBRARY {dll}.dll\nEXPORTS\n" + "\n".join(functions) + "\n", encoding="ascii")
            run("llvm-dlltool", "-m", "i386:x86-64", "-d", f"{dll}.def", "-l", f"{dll}.lib")
        run("clang", "--target=x86_64-pc-windows-msvc", "-Os", "-Wall", "-Werror", "-fshort-wchar", "-ffreestanding", "-mno-stack-arg-probe",
            "-fno-stack-protector", "-c", "launcher.c", "-o", "launcher.obj")
        run("lld-link", "/nologo", "/subsystem:windows,6.02", "/entry:start", "/nodefaultlib", "/Brepro", "/dynamicbase", "/nxcompat",
            "/highentropyva", "/out:app.exe", "launcher.obj", "app.res", *(f"{d}.lib" for d in IMPORTS))
        shutil.copyfile(t / "app.exe", target)


def main():
    version = re.search(r'VERSION = "([^"]+)"', (ROOT / "manager/music_manager.py").read_text(encoding="utf-8"))[1]
    out = DIST / "windows" / NAME
    shutil.rmtree(out.parent, ignore_errors=True)
    runtime, site, lic = out / "runtime", out / "runtime/site-packages", out / "licenses"
    fetch(*PYTHON).extractall(runtime)
    pth = next(runtime.glob("python3*._pth"))
    pth.write_text(f"{pth.stem}.zip\n.\nsite-packages\n", encoding="ascii")
    lic.mkdir()
    shutil.move(runtime / "LICENSE.txt", lic / "Python.txt")
    for project, (_version, file, sha) in WHEELS.items():
        z = fetch(file, None, sha)
        keep = qt_files(z) if project.startswith("PySide6") else \
            {n for n in z.namelist() if not re.search(r"/tests?/|\.(pyi|lib|a|h|c)$|^bin/", n)}
        for n in sorted(keep):
            if ".dist-info/" not in n and not n.endswith("/"):
                z.extract(n, site)
        texts = [n for n in z.namelist() if re.search(r"\.dist-info/(licenses/|LICEN[CS]E|METADATA$)", n)
                 and not n.endswith(("/", "Qt-Commercial.txt"))]
        for n in texts:
            p = lic / project / n.split(".dist-info/", 1)[1].replace("licenses/", "")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(z.read(n))
    for f in sorted((ROOT / "tools/licenses").iterdir()):
        shutil.copy(f, lic / f.name)
    skip = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(ROOT / "manager", out / "manager", ignore=skip)
    shutil.copy(ROOT / "LICENSE", out / "LICENSE")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")                      # its pictures are only on the project's page
    readme = re.sub(r"\]\((?=docs/)", f"]({PAGE}/blob/main/", readme)
    (out / "README.md").write_text(re.sub(r"^ *!\[[^\]]*\]\([^)]*\) *\n\n?", "", readme, flags=re.M), encoding="utf-8")
    launcher(out / f"{NAME}.exe", version)
    target = DIST / f"NHL27-Music-Manager-{version}-windows.zip"
    target.unlink(missing_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(out.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(out.parent).as_posix())
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    print(f"{target}  {target.stat().st_size / 1e6:.1f} MB, {size / 1e6:.0f} MB unpacked, "
          f"sha256 {hashlib.sha256(target.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
