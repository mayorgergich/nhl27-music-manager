#!/usr/bin/env python3
"""Compiles music.c to manager/game_code.json (needs clang, lld and llvm). Players do not need this: the result is part of the mod.
usage: python3 hook/build.py [OUT.json]"""
import json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CAVE, PAGE = 0x960000000, 0x4000            # Faceoff has the game at 0x900000000; this place is free in all its logs
SCRIPT = """SECTIONS { . = %#x; .text : { *(.text*) *(.rodata*) } .data : ALIGN(64) { *(.data*) } . = ALIGN(%#x); .bss : { *(.bss*) *(COMMON) }
/DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) } }""" % (CAVE, PAGE)
FLAGS = ("--target=x86_64-unknown-linux-gnu -Os -ffreestanding -mno-red-zone -fno-builtin -fno-stack-protector -fcf-protection=none -fPIE -fvisibility=hidden "
         "-mno-avx -fno-asynchronous-unwind-tables -fno-strict-aliasing -Wall -Werror -Wno-incompatible-library-redeclaration").split()
USED = ("w_initialize", "w_create", "w_destroy", "w_decode", "w_job_init", "popup_check", "popup_show", "facts_tick", "fact_tables", "fact_at", "tick_original", "moment_at", "moment_tables", "moment_asked", "loader_rest", "event_rest", "event_start", "loader_start", "game_imports", "popup_original", "music_port")


def run(*c):
    return subprocess.run(c, check=True, stdout=subprocess.PIPE, text=True).stdout


def build():
    with tempfile.TemporaryDirectory() as d:
        o, elf, out = d + "/m.o", d + "/m.elf", d + "/m.bin"
        with open(d + "/m.ld", "w") as f:
            f.write(SCRIPT)
        run("clang", *FLAGS, "-c", os.path.join(HERE, "music.c"), "-o", o)
        run("ld.lld", "-T", d + "/m.ld", "-e", "w_decode", "-static", "--no-undefined", "-o", elf, o)
        assert "Relocation section" not in run("llvm-readelf", "-rW", elf), "must not need relocations"
        symbols = {p[2]: int(p[0], 16) for p in map(str.split, run("llvm-nm", elf).splitlines())}
        row = next(l.split() for l in run("llvm-readelf", "-SW", elf).splitlines() if " .bss " in l)
        i = row.index(".bss")
        run("llvm-objcopy", "-O", "binary", "--only-section=.text", "--only-section=.data", elf, out)
        with open(out, "rb") as f:
            code = f.read()
        return dict(address=CAVE, memory=int(row[i + 2], 16) + int(row[i + 4], 16) - CAVE, symbols={n: symbols[n] - CAVE for n in USED}, code=code.hex())


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "manager", "game_code.json")
    made = build()
    with open(out, "w") as f:
        json.dump(made, f, indent=1)
    print(f"{len(made['code']) // 2} bytes of code, {made['memory'] / 1e6:.1f} MB of memory")
