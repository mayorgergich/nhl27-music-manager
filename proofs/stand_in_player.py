#!/usr/bin/env python3
"""A small music player with real buttons (MPRIS) for tests: mpv does the sound, as a child process like in a browser.
usage: stand_in_player.py NAME FILE...
STANDIN_DEVICE=OUTPUT: like some real players it always asks for this output, and closes its stream in a pause and opens a new one after it."""
import json, os, socket, subprocess, sys, tempfile, time
import dbus, dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

DBusGMainLoop(set_as_default=True)
name, files, base = sys.argv[1], sys.argv[2:], "org.mpris.MediaPlayer2"
device = os.environ.get("STANDIN_DEVICE")
pipe = os.path.join(tempfile.mkdtemp(), "mpv")
mpv = subprocess.Popen(["mpv", "--no-config", "--no-video", "--really-quiet", "--ao=pulse", "--gapless-audio=yes", "--loop-playlist=inf", "--input-ipc-server=" + pipe, *(["--audio-device=pulse/" + device] if device else []), *files])
s = socket.socket(socket.AF_UNIX)
for _ in range(50):
    try:
        s.connect(pipe); break
    except OSError:
        time.sleep(.1)
f = s.makefile("r")


def ask(*command):
    s.sendall(json.dumps({"command": command}).encode() + b"\n")
    while "error" not in (r := json.loads(f.readline())):
        pass
    return r.get("data")


class Player(dbus.service.Object):
    @dbus.service.method(base + ".Player")
    def Play(self): device and ask("set_property", "aid", "auto"); ask("set_property", "pause", False); print(time.time(), "play", flush=True)
    @dbus.service.method(base + ".Player")
    def Pause(self): ask("set_property", "pause", True); device and ask("set_property", "aid", "no"); print(time.time(), "pause", flush=True)
    @dbus.service.method(base + ".Player")
    def Next(self): ask("playlist-next", "force"); print(time.time(), "next", flush=True)
    @dbus.service.method("org.freedesktop.DBus.Properties", in_signature="s", out_signature="a{sv}")
    def GetAll(self, interface):
        if interface == base:
            return {"Identity": name, "DesktopEntry": name.lower()}
        return {"PlaybackStatus": "Paused" if ask("get_property", "pause") else "Playing", "CanGoNext": True,
                "Metadata": dbus.Dictionary({"mpris:trackid": str(ask("get_property", "playlist-pos")), "xesam:title": os.path.basename(ask("get_property", "path") or ""), "xesam:artist": dbus.Array(["Test"], "s")}, "sv")}


bus = dbus.SessionBus(); own = dbus.service.BusName(f"{base}.{name.lower()}", bus)
Player(bus, "/org/mpris/MediaPlayer2")
try:
    GLib.MainLoop().run()
finally:
    mpv.kill()
