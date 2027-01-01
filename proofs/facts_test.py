#!/usr/bin/env python3
"""The facts of the match (teams, arena, scorer): our compiled code, as it goes into the game, reads made-up tables and tells the Music Manager. No game, no emulator. Needs gcc or clang, on Linux.
usage: python3 facts_test.py --work EMPTY_FOLDER"""
import argparse, json, os, shutil, struct, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__)); M = os.path.join(HERE, "..", "manager"); sys.dont_write_bytecode = True; sys.path.insert(0, M)
import game_patch
p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument("--work", required=True); a = p.parse_args()
os.makedirs(a.work, exist_ok=True); os.chdir(a.work); PORT = 4713; failed = 0; ours = json.load(open(os.path.join(M, "game_code.json"))); S = ours["symbols"]


def ok(good, text):
    global failed
    failed += not good; print("ok    " if good else "FAILED", text)


C = r'''
#include <arpa/inet.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>
typedef uint64_t u64; typedef uint32_t u32; typedef unsigned char u8;
static int zero() { return 0; }
static int thread(void** t, const void* x, void* (*f)(void*), void* v, const char* n) { pthread_t p; return pthread_create(&p, 0, f, v); }
static int nap(u32 us) { usleep(us > 100000 ? 100000 : us); return 0; }
static u64 now() { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000000ull + t.tv_nsec / 1000; }
static int sock(const char* n, int d, int t, int p) { return socket(d, t, p); }
static int conn(int s, const u8* a, u32 n) { struct sockaddr_in b = {0}; b.sin_family = AF_INET; memcpy(&b.sin_port, a + 2, 2); memcpy(&b.sin_addr, a + 4, 4); return connect(s, (void*) &b, sizeof b); }
static u64 calls; static u64 original() { calls++; return 0x1234; }
enum { FACTS = NFACTS };
static u8* table[5]; static const int of[FACTS] = {TABLE}; static const int step[FACTS] = {STEPS};
static u8 values[FACTS][90 * 64];
static void set(int f, int row, const void* v) { memcpy(values[f] + 5 * step[f] + row * step[f], v, step[f]); }   // the tables do not begin with row 0
static void num(int f, int row, int v) { set(f, row, &v); }
static void str(int f, int row, const char* v) { u8 b[64] = {0}; strncpy((char*) b, v, 63); set(f, row, b); }
int main(int c, char** v) {
	u8* code = mmap((void*) 0x960000000, MEMORY, PROT_READ | PROT_WRITE | PROT_EXEC, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0);
	FILE* f = fopen("code.bin", "rb"); fread(code, 1, MEMORY, f); fclose(f);
	static void* imports[15] = {zero, zero, zero, zero, zero, thread, nap, now, sock, conn, setsockopt, send, recv, shutdown, close};
	void* slots[15]; for (int i = 0; i < 15; i++) slots[i] = &imports[i];   // the code knows where the game keeps the addresses
	memcpy(code + AT_game_imports, slots, sizeof slots);
	u64 o = (u64) original; memcpy(code + AT_tick_original, &o, 8);
	for (int i = 0; i < 5; i++) { u64 t = (u64) &table[i]; memcpy(code + AT_fact_tables + 8 * i, &t, 8); }
	for (int i = 0; i < FACTS; i++) { u32 at = 0x18 + 0x30 * i; memcpy(code + AT_fact_at + 4 * i, &at, 4); }
	uint16_t port = PORT; memcpy(code + AT_music_port, &port, 2);
	static u8 objects[5][0x30 * (FACTS + 1)];
	for (int i = 0; i < FACTS; i++) { u8* b = objects[of[i]] + 0x18 + 0x30 * i; u64 p = (u64) (values[i]), s = step[i]; int first = -5; memcpy(b, &p, 8); memcpy(b + 0x18, &first, 4); memcpy(b + 0x20, &s, 8); }
	for (int r = -5; r < 80; r++) for (int i = 0; i < FACTS; i++) if (step[i] == 4) num(i, r, -1); else if (r >= 0) str(i, r, "");
	int w = -1; u64 (*tick)(u64) = (void*) (code + AT_facts_tick); u32 x; ((int (*)(u64, u32*)) (code + AT_w_initialize))(0, &x);
	#define FRAMES(n) for (int i = 0; i < n; i++) { if (tick(77) != 0x1234) return 3; usleep(2000); }
	FRAMES(600)                                       // no match yet: the tables do not exist
	for (int i = 0; i < 5; i++) table[i] = objects[i];
	num(3, 0, 5); num(4, 0, 1); num(5, 0, 0); num(0, 0, 77); num(1, 0, 9); str(2, 0, "Test Arena");
	num(7, 0, 501); num(7, 1, 502); str(8, 0, "AAA"); str(8, 1, "BBB"); str(9, 0, "Équipe de Test"); str(9, 1, "Second Team"); num(10, 0, 0); num(10, 1, 0);
	num(12, 0, 47); num(14, 47, 90001); num(16, 47, 80); str(18, 47, "Own"); FRAMES(100)
	num(6, 0, 47); num(11, 1, 47); num(10, 1, 1); num(15, 47, 1); FRAMES(100)      // a goal by the own player
	num(6, 0, 3); num(14, 3, 90002); num(15, 3, 0); num(16, 3, 11); str(17, 3, "First"); str(18, 3, "Other"); num(10, 0, 1); FRAMES(100)
	num(6, 0, 5000); FRAMES(50) num(6, 0, -7); FRAMES(50)                          // nonsense is not followed
	u64 none = 0; memcpy(objects[2] + 0x18 + 0x30 * 7, &none, 8); FRAMES(50)       // an entry that this game does not have
	u64 before = now(); for (int i = 0; i < 100000; i++) tick(77); fprintf(stderr, "%.2f us a frame\n", (now() - before) / 100000.0);
	for (int i = 0; i < 5; i++) table[i] = 0; FRAMES(100)
	printf("done\n"); return 0;
}'''
kinds = {"Arena": 0, "Game": 1, "Team": 2, "User": 3, "Player": 4}; text = ("FullName", "AbbrName", "FirstName", "LastName"); size = {"AbbrName": 8}
C = C.replace("NFACTS", str(len(game_patch.FACTS))).replace("{TABLE}", "{%s}" % ",".join(str(kinds[f.split("_")[0]]) for f in game_patch.FACTS))
C = C.replace("{STEPS}", "{%s}" % ",".join(str(size.get(f.split("_")[1], 48) if f.endswith(text) else 4) for f in game_patch.FACTS)).replace("MEMORY", str(ours["memory"])).replace("PORT", str(PORT))
for n, at in S.items():
    C = C.replace("AT_%s" % n + " ", "%d " % at).replace("AT_%s," % n, "%d," % at).replace("AT_%s)" % n, "%d)" % at)
open("game.c", "w").write(C); open("code.bin", "wb").write(bytes.fromhex(ours["code"]))
subprocess.run([shutil.which("gcc") or "clang", "-O1", "-w", "-pthread", "game.c", "-o", "game"], check=True)
json.dump(dict(port=PORT, songs="songs.json", events={}, volumes=2), open("conf.json", "w")); json.dump(dict(version=2, songs=[], root=""), open("songs.json", "w"))
open("log.jsonl", "w").close(); out = open("manager.txt", "w")
m = subprocess.Popen([sys.executable, os.path.join(M, "music_manager.py"), "--no-window", "--config", "conf.json", "--once", "--log", "log.jsonl"], stdout=out, stderr=out)
for _ in range(80):
    if "ready" in open("manager.txt").read():
        break
    time.sleep(.1)
g = subprocess.run(["./game"], capture_output=True, text=True, timeout=50)
try:
    m.wait(5)
except subprocess.TimeoutExpired:
    m.kill()
F = [d for d in map(json.loads, open("log.jsonl")) if d.get("event") == "facts"]; print("      ", len(F), "messages,", g.stderr.strip())
ok(g.returncode == 0 and "done" in g.stdout, "the code runs in every state of the tables and the game's own call is made each time")
ok(F and F[0]["teams"] == [-1, -1] and F[0]["names"] == ["", ""], "no match: nothing is known, nothing is guessed")
def first(f): return next((d for d in F if f(d)), None)
b = first(lambda d: d["teams"] == [501, 502] and d["user"] == 47)
ok(b and b["names"] == ["Équipe de Test", "Second Team"] and b["short"] == ["AAA", "BBB"] and (b["arena"], b["arena_audio"], b["arena_name"]) == (77, 9, "Test Arena") and b["scorer_id"] == -1, "both teams and the arena, also with other than English letters")
ok(b and (b["user_id"], b["user_number"], b["user_name"]) == (90001, 80, "Own"), "the player's own man")
s = first(lambda d: d["scorer"] == 47); ok(s and s["scorer_id"] == s["user_id"] == 90001 and s["scorer_team"] == 1 and s["scorer_name"] == "Own", "a goal by the player's own man")
s = first(lambda d: d["scorer"] == 3 and d["score"] == [1, 1]); ok(s and (s["scorer_id"], s["scorer_name"], s["scorer_team"]) == (90002, "Other", 0), "a goal by another player"); ok(bytes.fromhex(s["raw"][7]).split(b"\0")[0] == b"First", "with the first name")
s = [d for d in F if d["scorer"] in (5000, -7)]; ok(len(s) >= 2 and all(d["scorer_id"] == -1 and d["scorer_name"] == "" for d in s), "a place that cannot be is not followed")
s = F[-2]; ok(s["teams"] == [-1, -1] and s["names"][1] == "Second Team", "an entry that the game does not have is only left out")
ok(F[-1]["names"] == ["", ""] and len(F) < 40, "after the match nothing is left, and only changes are sent")
print("\nall good" if not failed else f"\n{failed} failed"); sys.exit(bool(failed))
