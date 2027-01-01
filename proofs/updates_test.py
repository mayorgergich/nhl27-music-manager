#!/usr/bin/env python3
"""The button "Check for updates", with made-up answers of GitHub and no connection. About 5 seconds.
usage: python3 updates_test.py --songs songs.json [--real: asks GitHub once as well]"""
import argparse, http.server, json, os, sys, tempfile, threading, time
os.environ["QT_QPA_PLATFORM"] = "offscreen"
here = os.path.dirname(os.path.abspath(__file__)); a = argparse.ArgumentParser(); a.add_argument("--songs", required=True); a.add_argument("--real", action="store_true"); a = a.parse_args()
sys.dont_write_bytecode = True; sys.path.insert(0, os.path.join(here, "..", "manager"))
import faceoff, music_manager, player, updates, window
from standin import B, ok
import standin

asked, answer = [], [200, b"[]"]


class GitHub(http.server.BaseHTTPRequestHandler):
    broken = False                              # not even a proper reply

    def do_GET(self):
        asked.append((self.path, dict(self.headers))); time.sleep(.3)
        if self.broken:
            self.wfile.write(b"nonsense\r\n\r\n")
            return
        self.send_response(answer[0]); self.end_headers(); self.wfile.write(answer[1])

    def log_message(self, *_):
        pass


real = updates.API; s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), GitHub); threading.Thread(target=s.serve_forever, daemon=True).start(); updates.API = f"http://127.0.0.1:{s.server_port}/releases"
player.backend = lambda: B; B.players = staticmethod(lambda: []); faceoff.running = lambda: False; work = tempfile.mkdtemp()
json.dump(dict(port=27178, songs=os.path.abspath(a.songs), volumes=2, events={}), open(work + "/config.json", "w"))
app = window.make_app(); w = window.Window(music_manager.Manager(work + "/config.json")); w.show(); opened = []
window.QDesktopServices.openUrl = staticmethod(lambda u: opened.append(u.toString()))


def spin(s):
    end = time.time() + s
    while time.time() < end:
        app.processEvents(); time.sleep(.01)


def press(status, releases):
    answer[:] = status, releases if isinstance(releases, bytes) else json.dumps(releases).encode(); w.newer.click(); now = w.newer.text(); w.newer.click(); spin(1.1); return now, w.newer.text()


V = music_manager.VERSION; rel = lambda *tags: [dict(tag_name=t, draft=False, html_url="https://example.com/bad") for t in tags]
spin(.7); ok(not asked and w.newer.text() == "Check for updates" and w.version.text() == "v" + V, "nothing is asked before the click")
ok(press(200, rel("v" + V, "v0.1.0")) == ("Checking\u2026", "Up to date") and len(asked) == 1, "the newest version is this one; a second click while it asks does nothing")
ok(V not in str(asked) and set(asked[0][1]) <= {"Host", "User-Agent", "Accept", "Accept-Encoding", "Connection"}, f"nothing about the player is sent: {asked[0][1]}")
ok(press(500, b"")[1] == "Try again" and press(200, b"<html>")[1] == "Try again" and press(200, {"message": "limit"})[1] == "Try again" and press(200, [])[1] == "Try again", "no proper answer: try again")
GitHub.broken = True; ok(press(200, [])[1] == "Try again", "a broken reply does not leave it stuck"); GitHub.broken = False
ok(press(200, json.dumps(rel("v" + V)).encode()[:-9])[1] == "Try again", "an answer that is cut off")
ok(press(200, [dict(tag_name="v99.0.0", draft=True)] + rel("v0.0.9", "nightly"))[1] == "Up to date", "drafts, older ones and other tags do not count")
w.grab().save(work + "/before.png")
ok(press(200, rel("v9.9.0", "v9.10.0", "v" + V))[1] == "Get 9.10.0" and not opened, "a newer one: 9.10 is more than 9.9")
n = len(asked); w.newer.click(); ok(opened == ["https://github.com/mayorgergich/nhl27-music-manager/releases/tag/v9.10.0"] and len(asked) == n, "the next click opens its page on GitHub, not an address from the answer")
w.version.setText("v10.10.10"); tight = []
for state in ("", "asking", "current", "newer", "failed"):
    w.news = state, "10.10.10"; w.show_news(); spin(.1); tight += [x.text() for x in (w.newer, w.version) if x.sizeHint().width() > x.width()] + [x.text() for x in (w.newer, w.version) if x.mapTo(w, x.rect().topRight()).x() > 232]
ok(not tight, f"every text fits, also with long numbers {tight}"); w.version.setText("v" + V); w.news = "", ""; w.show_news(); spin(.2); w.grab().save(work + "/update.png"); print("picture", work + "/update.png")
s.shutdown(); s.server_close(); ok(updates.check(V) == ("failed", ""), "no connection")
if a.real:
    updates.API = real; r = updates.check("0.0.1"); ok(r[0] == "newer", f"the real GitHub: {r}")
print("\nall good" if not standin.failed else f"\n{len(standin.failed)} failed", flush=True); os._exit(bool(standin.failed))
