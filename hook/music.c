// The music hook as code of the game's side: it goes into the game through Faceoff's own --game-patch file and calls only
// functions that the game itself imports. Same messages as docs/music-swap.md.
// No address of the game is in here: manager/game_patch.py finds them in the player's own game and writes them into the two
// tables below. hook/build.py compiles this file to manager/game_code.json.
typedef unsigned char u8; typedef unsigned short u16; typedef short s16; typedef unsigned int u32; typedef int s32;
typedef unsigned long long u64; typedef long long s64;

// Where the game keeps the addresses of the functions it imports; the order is IMPORTS in manager/game_patch.py.
u64 game_imports[15] __attribute__((section(".data"))) = {1};
u64 popup_original __attribute__((section(".data"))) = 1; // the function that shows the song pop-up
// The facts of the match: the game's tables, where each entry lies in its table (FACTS in manager/game_patch.py), and the call that is made every frame.
u64 fact_tables[5] __attribute__((section(".data"))) = {1};
u32 fact_at[24] __attribute__((section(".data"))) = {1};
u64 tick_original __attribute__((section(".data"))) = 1;
// The moments of the match: which entries, written by manager/game_patch.py (MOMENTS). One that a version of the game does not have stays empty.
typedef struct { u32 at; u8 table, row, quiet, there; } Moment;
Moment moment_at[48] __attribute__((section(".data"))) = {{1}};
u64 moment_tables[8] __attribute__((section(".data"))) = {1}; // where the address of the table is kept, or the function that returns it
u32 moment_asked __attribute__((section(".data"))) = 1;       // one bit for each table that a function returns
u64 event_rest __attribute__((section(".data"))) = 1;        // the same for the function that gets every event of the match for the music
u64 loader_rest __attribute__((section(".data"))) = 1;       // the game's function that looks its tables up when the match is loaded, behind our jump
#define IMPORT(place, ret, ...) (*(ret (**)(__VA_ARGS__))game_imports[place])
#define AjmInitialize   IMPORT(0, int, u64, u32*)
#define AjmCreate       IMPORT(1, int, u32, u32, u64, u32*)
#define AjmDestroy      IMPORT(2, int, u32, u32)
#define AjmDecode       IMPORT(3, int, void*, u32, const u8*, u64, void*, u64, s32*)
#define AjmJobInit      IMPORT(4, int, void*, u32, const u8*, u64, void*)
#define ThreadCreate    IMPORT(5, int, void**, const void*, void* (*)(void*), void*, const char*)
#define Usleep          IMPORT(6, int, u32)
#define ProcessTime     IMPORT(7, u64, void)
#define NetSocket       IMPORT(8, int, const char*, int, int, int)
#define NetConnect      IMPORT(9, int, int, const void*, u32)
#define NetSetsockopt   IMPORT(10, int, int, int, int, const void*, u32)
#define NetSend         IMPORT(11, int, int, const void*, u64, int)
#define NetRecv         IMPORT(12, int, int, void*, u64, int)
#define NetShutdown     IMPORT(13, int, int, int)
#define NetClose        IMPORT(14, int, int)

enum { POOL = 1024, BLOCK = 4096, NONE = 0xffff, SONGS = 4096, RULES = 4096, CUES = 64, VOICES = 32, STREAMS = 512, OUT = 256 };
enum { AHEAD = 48000, VOICE_MAX = 48000 * 8, MAX_MESSAGE = 4 << 20 };
enum { UNKNOWN = 1, LISTENING = 0, ORIGINAL, OWN, SILENT };
#define FNV 0xcbf29ce484222325ull

typedef struct { u16 head, tail; u32 frames; } Chain;
typedef struct { u64 hash; u32 blocks, layer, song, total; } Song;
typedef struct { u32 song, action, cue, used; } Rule;
typedef struct { u32 song, used, action, cue, layers; u64 time; } Decision;
typedef struct { u32 id; Chain sound; } Cue;
typedef struct { u32 id, connection, requested, played, missing; u64 started; Chain sound; } Voice;
typedef struct { u32 instance, codec, encoding, channels, block, mode, song, total, voice, connection; u64 hash, bytes; } Stream;
typedef struct { u32 size; u8 data[344]; } Message;

u16 music_port __attribute__((section(".data"))) = 27127; // written by manager/game_patch.py

static s16 pool[POOL][BLOCK * 2];
static u16 next[POOL], from[POOL], to[POOL], free_blocks;
static Song songs[2][SONGS];
static Rule rules[2][RULES];
static u32 song_set, rule_set, max_blocks;
static Decision decisions[RULES];
static Cue cues[CUES];
static Voice voices[VOICES];
static Stream streams[STREAMS];
static Message out[OUT];
static u32 out_first, out_count, last_voice, stream_end;
static volatile u32 locked, connection, started, sending;
static volatile int sock = -1;
static u8 texts[8][2][256];
static u32 text_place;
u64 popup_text;
u32 popup_again;

void* memcpy(void* d, const void* s, u64 n) { u8* a = d; const u8* b = s; __asm__ volatile("rep movsb" : "+D"(a), "+S"(b), "+c"(n) : : "memory"); return d; }
void* memset(void* d, int v, u64 n) { u8* a = d; __asm__ volatile("rep stosb" : "+D"(a), "+c"(n) : "a"(v) : "memory"); return d; }

static void lock(void) {
	for (u32 n = 0; __atomic_exchange_n(&locked, 1, __ATOMIC_ACQUIRE);) {
		if (++n < 500) __builtin_ia32_pause(); else Usleep(20);
	}
}
static void unlock(void) { __atomic_store_n(&locked, 0, __ATOMIC_RELEASE); }

// ---- sound that waits, in blocks of one pool (all with the lock held)
static u16 block_new(void) { u16 b = free_blocks; if (b != NONE) { free_blocks = next[b]; next[b] = NONE; from[b] = to[b] = 0; } return b; }
static void chain_free(Chain* c) { while (c->head != NONE) { u16 b = c->head; c->head = next[b]; next[b] = free_blocks; free_blocks = b; } c->tail = NONE; c->frames = 0; }
static void chain_add(Chain* c, Chain* more) {
	if (more->head == NONE) return;
	if (c->head == NONE) c->head = more->head; else next[c->tail] = more->head;
	c->tail = more->tail; c->frames += more->frames; more->head = more->tail = NONE; more->frames = 0;
}

// ---- messages to the manager
static void put(u8 type, const u32* v, u32 n) {
	if (sock < 0 || out_count == OUT) return;
	Message* m = &out[(out_first + out_count++) % OUT];
	u32 size = 1 + n * 4; m->size = 4 + size; memcpy(m->data, &size, 4); m->data[4] = type; memcpy(m->data + 5, v, n * 4);
}
static int send_all(int s, const u8* p, u32 n) { while (n) { int k = NetSend(s, p, n, 0); if (k <= 0) return 0; p += k; n -= k; } return 1; }
static int recv_all(int s, void* d, u32 n) { u8* p = d; while (n) { int k = NetRecv(s, p, n, 0); if (k <= 0) return 0; p += k; n -= k; } return 1; }
static int skip(int s, u32 n) { u8 b[256]; while (n) { u32 k = n < 256 ? n : 256; if (!recv_all(s, b, k)) return 0; n -= k; } return 1; }

static void* sender(void* unused) {
	for (;;) {
		Usleep(2000);
		for (;;) {
			Message m; int s; lock();
			if (out_count == 0 || sock < 0) { unlock(); break; }
			m = out[out_first]; out_first = (out_first + 1) % OUT; out_count--; s = sock; sending = 1; unlock();
			if (!send_all(s, m.data, m.size)) NetShutdown(s, 2);
			sending = 0;
		}
	}
	return unused;
}

// ---- messages from the manager
static int read_sound(int s, u32 bytes, u32 limit, Chain* c) {
	c->head = c->tail = NONE; c->frames = 0;
	while (bytes >= 4) {
		u32 n = bytes / 4 < BLOCK ? bytes / 4 : BLOCK; u16 b = NONE;
		if (c->frames + n <= limit) { lock(); b = block_new(); unlock(); }
		if (b == NONE) return skip(s, bytes);
		Chain one = {b, b, n}; to[b] = n;
		if (!recv_all(s, pool[b], n * 4)) { lock(); chain_free(&one); chain_free(c); unlock(); return 0; }
		lock(); chain_add(c, &one); unlock(); bytes -= n * 4;
	}
	return skip(s, bytes);
}

static int read_table(int s, u32 size) {
	Song* t = songs[song_set ^ 1]; u32 most = 0, count = 0; memset(t, 0, sizeof(songs[0]));
	for (; size >= 24; size -= 24) {
		Song e; if (!recv_all(s, &e, 24)) return 0;
		if (++count > SONGS * 3 / 4) continue;
		u32 i = e.hash % SONGS; while (t[i].blocks && t[i].hash != e.hash) i = (i + 1) % SONGS;
		t[i] = e; if (e.blocks > most) most = e.blocks;
	}
	lock(); song_set ^= 1; max_blocks = most; unlock();
	return skip(s, size);
}
static int read_rules(int s, u32 size) {
	Rule* t = rules[rule_set ^ 1]; u32 count = 0; memset(t, 0, sizeof(rules[0]));
	for (; size >= 12; size -= 12) {
		u32 e[3]; if (!recv_all(s, e, 12)) return 0;
		if (e[1] > 2 || ++count > RULES * 3 / 4) continue;
		u32 i = e[0] * 2654435761u % RULES; while (t[i].used && t[i].song != e[0]) i = (i + 1) % RULES;
		t[i] = (Rule) {e[0], e[1], e[2], 1};
	}
	lock(); rule_set ^= 1; unlock();
	return skip(s, size);
}
static int read_cue(int s, u32 size) {
	u32 id; Chain c; if (size < 4) return skip(s, size);
	if (!recv_all(s, &id, 4) || !read_sound(s, size - 4, VOICE_MAX, &c)) return 0;
	lock(); Cue* place = 0;
	for (u32 i = 0; i < CUES; i++) if (cues[i].id == id) { chain_free(&cues[i].sound); cues[i].id = 0; }
	for (u32 i = 0; i < CUES && !place; i++) if (!cues[i].id) place = &cues[i];
	if (c.frames && place) { place->id = id; place->sound = c; } else chain_free(&c);
	unlock(); return 1;
}
static int read_voice(int s, u32 size, int replace) {
	u32 id; Chain c; if (size < 4) return skip(s, size);
	if (!recv_all(s, &id, 4) || !read_sound(s, size - 4, VOICE_MAX, &c)) return 0;
	lock(); Voice* v = 0;
	for (u32 i = 0; i < VOICES; i++) if (voices[i].id == id && id) v = &voices[i];
	if (v) {
		if (replace) { v->played += v->sound.frames; chain_free(&v->sound); v->requested = 0; } // counts as played
		v->requested -= v->requested < c.frames ? v->requested : c.frames;
		if (v->sound.frames + c.frames <= VOICE_MAX) chain_add(&v->sound, &c);
	}
	chain_free(&c); unlock(); return 1;
}
static void popup(u8* text, u32 size, u32 again) {
	u64 now = 0;
	if (size && text[0]) {
		text_place = (text_place + 1) % 8; u32 at = 0;
		for (u32 line = 0; line < 2; line++) {
			u32 n = 0; while (at + n < size && text[at + n]) n++;
			u32 k = n < 255 ? n : 255; while (k < n && k && (text[at + k] & 0xc0) == 0x80) k--; // not in the middle of a character
			memset(texts[text_place][line], 0, 256); memcpy(texts[text_place][line], text + at, k); at += n + 1; if (at > size) at = size;
		}
		now = (u64) texts[text_place];
	}
	__atomic_store_n(&popup_text, now, __ATOMIC_RELEASE);
	if (again || !now) __atomic_store_n(&popup_again, now ? 1 : 0, __ATOMIC_RELEASE);
}
static int read_popup(int s, u32 size) {
	static u8 text[2048]; u32 again; if (size < 4) return skip(s, size);
	u32 n = size - 4 < sizeof(text) ? size - 4 : sizeof(text);
	if (!recv_all(s, &again, 4) || !recv_all(s, text, n) || !skip(s, size - 4 - n)) return 0;
	popup(text, n, again); return 1;
}

static int read_take(int s, u32 size) { // a song of the game that runs already gets other sound, or its own again
	u32 v[2]; if (size < 8) return skip(s, size);
	if (!recv_all(s, v, 8)) return 0;
	lock(); Stream* first = 0;
	for (u32 i = 0; i < stream_end; i++) if (streams[i].voice && streams[i].connection == connection && voices[streams[i].voice - 1].id == v[0]) first = &streams[i];
	for (u32 i = 0; first && v[1] <= 2 && i < stream_end; i++) {
		Stream* x = &streams[i]; if (!x->instance || x->song != first->song || (x->mode != ORIGINAL && x->mode != OWN && x->mode != SILENT)) continue;
		x->mode = v[1] == 0 ? ORIGINAL : v[1] == 1 && x == first ? OWN : SILENT;
	}
	unlock(); return skip(s, size - 8);
}

static void talk(int s, u32 number) {
	u8 hello[12] = {'N', 'H', 'L', 'M', 'U', 'S', 'I', 'C', 1, 0, 0, 0}, answer[12]; int one = 1;
	NetSetsockopt(s, 6, 1, &one, sizeof(one)); // no waiting for more to send
	if (!send_all(s, hello, 12) || !recv_all(s, answer, 12)) return;
	for (u32 i = 0; i < 12; i++) if (hello[i] != answer[i]) return;
	lock(); out_count = 0; sock = s; connection = number; unlock();
	for (;;) {
		u32 size; u8 type;
		if (!recv_all(s, &size, 4) || size == 0 || size > MAX_MESSAGE || !recv_all(s, &type, 1)) break;
		size--;
		int ok = type == 1 ? read_table(s, size) : type == 2 ? read_rules(s, size) : type == 3 ? read_cue(s, size)
		       : type == 4 || type == 5 ? read_voice(s, size, type == 5) : type == 6 ? read_popup(s, size) : type == 7 ? read_take(s, size) : skip(s, size);
		if (!ok) break;
	}
	lock(); connection = 0; sock = -1; out_count = 0; max_blocks = 0;
	memset(songs, 0, sizeof(songs)); memset(rules, 0, sizeof(rules)); memset(decisions, 0, sizeof(decisions));
	for (u32 i = 0; i < CUES; i++) { chain_free(&cues[i].sound); cues[i].id = 0; }
	for (u32 i = 0; i < VOICES; i++) { chain_free(&voices[i].sound); voices[i].id = 0; }
	unlock(); popup(0, 0, 0);
	while (sending) Usleep(1000);
}
static void* receiver(void* unused) {
	for (u32 number = 0;;) {
		int s = NetSocket("nhl_music", 2, 1, 0);
		if (s >= 0) {
			u8 a[16] = {16, 2, music_port >> 8, music_port & 255, 127, 0, 0, 1};
			if (NetConnect(s, a, 16) == 0) talk(s, ++number);
			NetClose(s);
		}
		Usleep(900000); Usleep(900000);
	}
	return unused;
}
static void start(void) {
	if (__atomic_exchange_n(&started, 1, __ATOMIC_ACQ_REL)) return;
	void* t; free_blocks = NONE;
	for (u32 i = POOL; i--;) { next[i] = free_blocks; free_blocks = i; }
	for (u32 i = 0; i < CUES; i++) cues[i].sound.head = cues[i].sound.tail = NONE;
	for (u32 i = 0; i < VOICES; i++) voices[i].sound.head = voices[i].sound.tail = NONE;
	ThreadCreate(&t, 0, sender, 0, "nhl_music_out"); ThreadCreate(&t, 0, receiver, 0, "nhl_music_in");
}

// ---- the songs of the game
static int find(Stream* s, u32 blocks, Song* song, u32* action, u32* cue) {
	const Song* t = songs[song_set]; u32 i = s->hash % SONGS;
	while (t[i].blocks && t[i].hash != s->hash) i = (i + 1) % SONGS;
	if (t[i].blocks != blocks) return 0;
	*song = t[i];
	// The layers of an arena song begin one after the other: all follow the decision for the first of them.
	u32 k = song->song * 2654435761u % RULES; while (decisions[k].used && decisions[k].song != song->song) k = (k + 1) % RULES;
	Decision* d = &decisions[k]; u32 layer = 1u << (song->layer & 31); u64 now = ProcessTime() / 1000;
	if (!d->used || d->layers == 0 || (d->layers & layer) || now - d->time > 2000) {
		const Rule* r = rules[rule_set]; u32 j = song->song * 2654435761u % RULES; while (r[j].used && r[j].song != song->song) j = (j + 1) % RULES;
		*d = (Decision) {song->song, 1, r[j].used ? r[j].action : 0, r[j].used ? r[j].cue : 0, 0, now};
	}
	d->layers |= layer; *action = d->action; *cue = d->cue; return 1;
}
static void begin(Stream* s, const Song* song, u32 action, u32 cue, u32 blocks) {
	Voice* v = 0; for (u32 i = 0; i < VOICES && !v; i++) if (!voices[i].id) { v = &voices[i]; s->voice = i + 1; }
	if (!v) { s->mode = UNKNOWN; return; }
	v->id = ++last_voice; v->connection = s->connection = connection; v->requested = v->played = v->missing = 0; v->started = ProcessTime();
	if (action == 1) for (u32 i = 0; i < CUES; i++) if (cue && cues[i].id == cue) { chain_add(&v->sound, &cues[i].sound); cues[i].id = 0; }
	u32 m[8] = {v->id, song->song, song->layer, action, cue, blocks, song->total, v->sound.frames}; put(1, m, 8);
}
static void reset(Stream* s) {
	if (s->voice && s->connection == connection) {
		Voice* v = &voices[s->voice - 1];
		u32 m[5] = {v->id, s->block ? s->bytes / s->block : 0, v->played, v->missing, (ProcessTime() - v->started) / 1000}; put(3, m, 5);
		chain_free(&v->sound); v->id = 0;
	}
	s->voice = 0; s->mode = LISTENING; s->song = s->total = 0; s->hash = FNV; s->bytes = 0;
}
static void write_frame(u8* p, u32 channels, u32 encoding, const s16* f) {
	for (u32 c = 0; c < channels; c++) {
		int v = channels == 1 ? (f[0] + f[1]) / 2 : c < 2 ? f[c] : 0;
		if (encoding == 0) ((s16*) p)[c] = v; else if (encoding == 1) ((s32*) p)[c] = v * 65536; else ((float*) p)[c] = v / 32768.0f;
	}
}
static void process(Stream* s, const u8* in, u32 size, u8* pcm, u32 pcm_size) {
	if (s->voice && s->connection != connection) { s->voice = 0; s->mode = UNKNOWN; } // the manager went away: the game's own sound again
	else if (s->mode == SILENT && !connection) s->mode = UNKNOWN;
	if (s->mode == LISTENING && !connection) s->mode = UNKNOWN;
	for (u32 i = 0; i < size && s->mode == LISTENING; i++) {
		s->hash = (s->hash ^ in[i]) * 0x100000001b3ull;
		if ((s->bytes + i + 1) % s->block) continue;
		u32 blocks = (s->bytes + i + 1) / s->block, action, cue; Song song;
		if (find(s, blocks, &song, &action, &cue)) {
			s->song = song.song; s->total = song.total; s->mode = action == 0 ? ORIGINAL : action == 1 && song.layer == 0 ? OWN : SILENT;
			if (song.layer == 0) begin(s, &song, action, cue, blocks);
		} else if (blocks >= max_blocks) s->mode = UNKNOWN;
	}
	s->bytes += size;
	u32 frame = s->channels * (s->encoding == 0 ? 2 : 4), frames = pcm ? pcm_size / frame : 0;
	if (frames && s->mode == SILENT) memset(pcm, 0, frames * frame);
	else if (frames && s->mode == OWN) {
		Voice* v = &voices[s->voice - 1]; u32 done = 0;
		while (done < frames && v->sound.head != NONE) {
			u16 b = v->sound.head;
			for (; done < frames && from[b] < to[b]; done++, from[b]++, v->sound.frames--) write_frame(pcm + done * frame, s->channels, s->encoding, &pool[b][from[b] * 2]);
			if (from[b] == to[b]) { v->sound.head = next[b]; if (next[b] == NONE) v->sound.tail = NONE; next[b] = free_blocks; free_blocks = b; }
		}
		memset(pcm + done * frame, 0, (frames - done) * frame); v->played += done; v->missing += frames - done;
		u32 ahead = v->sound.frames + v->requested;
		if (ahead < AHEAD * 3 / 4) { u32 m[2] = {v->id, AHEAD - ahead}; v->requested += m[1]; put(2, m, 2); }
	}
	if (s->total && s->bytes / s->block >= s->total) reset(s); // some streams start again without a reset
}
static Stream* stream(u32 instance) { for (u32 i = 0; i < stream_end; i++) if (streams[i].instance == instance) return &streams[i]; return 0; }

// ---- in place of the game's calls (its import stubs jump here)
int w_initialize(u64 reserved, u32* context) { start(); return AjmInitialize(reserved, context); }
int w_create(u32 context, u32 codec, u64 flags, u32* instance) {
	int r = AjmCreate(context, codec, flags, instance); if (r || codec != 1) return r;
	lock(); Stream* s = stream(*instance); if (!s) s = stream(0); if (!s && stream_end < STREAMS) s = &streams[stream_end++];
	if (s) { memset(s, 0, sizeof(*s)); s->instance = *instance; s->codec = codec; s->encoding = flags >> 7 & 7; s->hash = FNV; }
	unlock(); return r;
}
int w_destroy(u32 context, u32 instance) {
	lock(); Stream* s = stream(instance); if (s) { reset(s); s->instance = 0; } unlock();
	return AjmDestroy(context, instance);
}
int w_job_init(void* info, u32 instance, const u8* p, u64 size, void* result) {
	int r = AjmJobInit(info, instance, p, size, result);
	static const u8 channels[8] = {1, 2, 2, 6, 8, 4, 0, 0};
	lock(); Stream* s = stream(instance);
	if (s) { reset(s); s->block = 0; if (p && size >= 4 && p[0] == 0xfe) { s->channels = channels[p[1] >> 1 & 7]; s->block = ((p[2] << 3 | p[3] >> 5) + 1) << (p[3] >> 3 & 3); } }
	unlock(); return r;
}
int w_decode(void* info, u32 instance, const u8* in, u64 size, void* pcm, u64 pcm_size, s32* result) {
	int r = AjmDecode(info, instance, in, size, pcm, pcm_size, result);
	if (instance && in && result && result[2] > 0 && result[2] <= size && result[3] >= 0 && result[3] <= pcm_size) {
		lock(); Stream* s = stream(instance);
		if (s && s->block && s->channels && s->encoding <= 2) process(s, in, result[2], pcm, result[3]);
		unlock();
	}
	return r;
}
// ---- the facts of the match: who plays, where, and who scored. Only read, on the game's own thread, and sent when something changed.
enum { ARENA, GAME, TEAM, USER, PLAYER };
enum { ARENA_ID, ARENA_AUDIO, ARENA_NAME, GAME_TYPE, GAME_STARTED, GAME_REVIEW, GAME_SCORER, TEAM_ID, TEAM_SHORT, TEAM_NAME, TEAM_SCORE, TEAM_SCORER,
       USER_PLAYER, USER_LOCKED, PLAYER_ID, PLAYER_TEAM, PLAYER_NUMBER, PLAYER_FIRST, PLAYER_LAST, FACTS };
static const u8 fact_table[FACTS] = {ARENA, ARENA, ARENA, GAME, GAME, GAME, GAME, TEAM, TEAM, TEAM, TEAM, TEAM, USER, USER, PLAYER, PLAYER, PLAYER, PLAYER, PLAYER};
typedef struct { u32 number[24]; u8 text[8][32]; } Facts;
static Facts facts_sent; static u32 facts_connection;

static const u8* value(const u8* table, u32 at, s32 row, u32* size) {
	if (!table) return 0;
	const u8* entry = table + at; const u8* values = *(const u8**) entry; s32 first = *(const s32*) (entry + 0x18); u64 step = *(const u64*) (entry + 0x20);
	if (!values || !step || step > 4096) return 0;
	*size = step; return values + (s64) (row - first) * (s64) step;
}
static const u8* fact(u32 what, s32 row, u32* size) { return value(*(const u8* volatile*) fact_tables[fact_table[what]], fact_at[what], row, size); }
static u32 as_number(const u8* p, u32 size) { return !p ? ~0u : size >= 4 ? *(const u32*) p : size >= 2 ? *(const u16*) p : *p; }
static u32 number(u32 what, s32 row) { u32 size = 0; const u8* p = row < 0 ? 0 : fact(what, row, &size); return as_number(p, size); }
static u32 words(u8* to, u32 what, s32 row) {
	u32 size; const u8* p = row < 0 ? 0 : fact(what, row, &size); if (!p) return 0;
	memcpy(to, p, size < 32 ? size : 32); return size;
}
static s32 player(u32 index) { return index < 80 ? (s32) index : -1; } // team * 40 + place in the line-up
static void facts(void) {
	static Facts f; u32 now = connection; if (!now || !fact_tables[0]) return; // the tables of the facts are all there, or none
	memset(&f, 0, sizeof(f)); u32* n = f.number;
	n[0] = number(GAME_TYPE, 0); n[1] = number(GAME_STARTED, 0); n[2] = number(GAME_REVIEW, 0); n[3] = number(GAME_SCORER, 0);
	for (u32 i = 0; i < 2; i++) { n[4 + i] = number(TEAM_ID, i); n[6 + i] = number(TEAM_SCORE, i); n[8 + i] = number(TEAM_SCORER, i); }
	n[10] = number(ARENA_ID, 0); n[11] = number(ARENA_AUDIO, 0); n[12] = number(USER_PLAYER, 0); n[13] = number(USER_LOCKED, 0);
	s32 scorer = player(n[3]), own = player(n[12]);
	n[14] = number(PLAYER_ID, scorer); n[15] = number(PLAYER_TEAM, scorer); n[16] = number(PLAYER_NUMBER, scorer);
	n[17] = number(PLAYER_ID, own); n[18] = number(PLAYER_NUMBER, own);
	n[19] = words(f.text[0], TEAM_SHORT, 0); words(f.text[1], TEAM_SHORT, 1); n[20] = words(f.text[2], TEAM_NAME, 0); words(f.text[3], TEAM_NAME, 1);
	n[21] = words(f.text[4], ARENA_NAME, 0); n[22] = words(f.text[5], PLAYER_LAST, scorer); n[23] = words(f.text[6], PLAYER_LAST, own); words(f.text[7], PLAYER_FIRST, scorer);
	u32 same = facts_connection == now; for (u32 i = 0; i < sizeof(f) / 4 && same; i++) same = ((u32*) &f)[i] == ((u32*) &facts_sent)[i];
	if (same) return;
	facts_sent = f; facts_connection = now; lock(); put(4, (const u32*) &f, sizeof(f) / 4); unlock();
}

// The game looks its tables up once, when the match is loaded, and forgets them when that is over. Those it does not keep are looked up at the same time.
static const u8* asked_table[8];
void tables_loaded(void* all) {
	void* from[2] = {0, all}; // the function wants the place of the list at +8
	for (u32 i = 0; i < 8; i++) asked_table[i] = all && moment_tables[i] && moment_asked >> i & 1 ? ((const u8* (*)(void*)) moment_tables[i])(from) : 0;
}

// Sent when one of them changes. Those that always run (clocks) do not count as a change; they come along, and at least every 12th time.
static void moments(void) {
	static u32 sent[48], sent_connection, calls; u32 v[48], now = connection, loud = 0, soft = 0, n = 0; const u8* tables[8];
	if (!now || !fact_tables[1]) return;
	u32 match = *(const u8* volatile*) fact_tables[1] != 0; // the table Game: gone when the match is
	for (u32 i = 0; i < 8; i++) tables[i] = !moment_tables[i] || !match ? 0 : moment_asked >> i & 1 ? asked_table[i] : *(const u8* volatile*) moment_tables[i];
	for (u32 i = 0; i < 48; i++) {
		const Moment* m = &moment_at[i]; u32 size = 0; const u8* p = m->there ? value(tables[m->table & 7], m->at, m->row, &size) : 0;
		v[i] = as_number(p, size); if (m->there) n = i + 1;
		if (v[i] != sent[i]) { if (m->quiet) soft = 1; else loud = 1; }
	}
	calls++;
	if (!n || (sent_connection == now && !loud && !(soft && calls >= 12))) return;
	calls = 0; sent_connection = now; memcpy(sent, v, sizeof(sent)); lock(); put(5, v, n); unlock();
}

// ---- the events of the match, on their way to the game's music: what, and the first words of the event
void event_comes(u32 id, const u8* event) {
	if (!connection) return;
	u32 m[9] = {id}; if (event) memcpy(m + 1, event + 0x18, 32);
	lock(); put(6, m, 9); unlock();
}
void every_frame(void) { facts(); moments(); }

// The song pop-up, called from the game's music listener (same code as in the hook).
__asm__(".globl popup_show, popup_check, facts_tick, loader_start, event_start\n"
        "loader_start: push %rdi\n push %rsi\n push %rdx\n push %rcx\n push %r8\n movq %rdx, %rdi\n call tables_loaded\n pop %r8\n pop %rcx\n pop %rdx\n pop %rsi\n pop %rdi\n"
        " push %rbp\n movq %rsp, %rbp\n push %r15\n jmpq *loader_rest(%rip)\n"
        "event_start: push %rax\n push %rdi\n push %rsi\n push %rdx\n push %rcx\n movl %esi, %edi\n movq %rdx, %rsi\n call event_comes\n pop %rcx\n pop %rdx\n pop %rsi\n pop %rdi\n pop %rax\n"
        " push %rbp\n movq %rsp, %rbp\n push %rbx\n push %rax\n jmpq *event_rest(%rip)\n"
        "facts_tick: push %rdi\n call every_frame\n pop %rdi\n movq tick_original(%rip), %r11\n jmpq *%r11\n"
        "popup_show: movq popup_text(%rip), %rax\n test %rax, %rax\n je 1f\n xorl %esi, %esi\n leaq 0x100(%rax), %rdx\n movq %rax, %rcx\n"
        "1: movq popup_original(%rip), %r11\n jmpq *%r11\n"
        "popup_check: movl 0x54(%rbx), %eax\n test %eax, %eax\n jle 3f\n cmpl $0, popup_again(%rip)\n je 2f\n movl $0, popup_again(%rip)\n movl $-1, 0x68(%rbx)\n"
        "2: test %eax, %eax\n3: ret\n");
