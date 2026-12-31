/* "NHL 27 Music Manager.exe": starts the app with the copy of Python next to it (runtime\pythonw.exe manager\music_manager.py).
   No C library and no Windows SDK needed: tools/build_windows.py builds it with clang, lld-link, llvm-dlltool and llvm-rc. */
typedef unsigned short WCH;
typedef void *H;
typedef struct { unsigned cb; WCH *r1, *desktop, *title; unsigned x, y, w, h, cx, cy, fill, flags; WCH show, r2; void *r3; H in, out, err; } STARTUP;
typedef struct { H process, thread; unsigned pid, tid; } PROC;
#define API(t) __declspec(dllimport) t __stdcall
API(unsigned) GetModuleFileNameW(H, WCH *, unsigned);
API(unsigned) GetFileAttributesW(const WCH *);
API(WCH *) GetCommandLineW(void);
API(int) CreateProcessW(const WCH *, WCH *, void *, void *, int, unsigned, void *, const WCH *, STARTUP *, PROC *);
API(int) AllowSetForegroundWindow(unsigned);
API(int) CloseHandle(H);
API(void) ExitProcess(unsigned);
API(int) MessageBoxW(H, const WCH *, const WCH *, unsigned);

#define MAX 32768
static WCH dir[MAX], python[MAX], script[MAX], line[MAX];

/* the compiler may put these in place of loops and struct zeroing */
void *memset(void *d, int c, unsigned long long n) { volatile char *p = d; while (n--) *p++ = (char)c; return d; }

static int add(WCH *to, int at, const WCH *text) {
    while (*text && at < MAX - 1) to[at++] = *text++;
    to[at] = 0;
    return at;
}

static void stop(const WCH *text) {
    MessageBoxW(0, text, L"NHL 27 Music Manager", 0x10);
    ExitProcess(1);
}

void start(void) {
    int n = (int)GetModuleFileNameW(0, dir, MAX);
    while (n > 0 && dir[n - 1] != '\\') n--;
    dir[n] = 0;
    add(python, add(python, 0, dir), L"runtime\\pythonw.exe");
    add(script, add(script, 0, dir), L"manager\\music_manager.py");
    if (GetFileAttributesW(python) == 0xFFFFFFFFu || GetFileAttributesW(script) == 0xFFFFFFFFu)
        stop(L"The other files of the app are missing.\n\n"
             L"Unpack the whole zip into a folder first (right-click the zip, Extract All), then start the app from there.");
    /* our own options, without the program's name in front */
    const WCH *rest = GetCommandLineW();
    int quoted = 0;
    while (*rest && (quoted || (*rest != ' ' && *rest != '\t'))) { if (*rest == '"') quoted = !quoted; rest++; }
    n = add(line, 0, L"\"");
    n = add(line, n, python);
    n = add(line, n, L"\" \"");
    n = add(line, n, script);
    n = add(line, n, L"\"");
    add(line, n, rest);
    STARTUP s = {0};
    PROC p = {0};
    s.cb = sizeof s;
    if (!CreateProcessW(python, line, 0, 0, 0, 0, 0, 0, &s, &p))
        stop(L"The app could not be started.\n\nA virus scanner may have blocked the file runtime\\pythonw.exe.");
    AllowSetForegroundWindow(p.pid);
    CloseHandle(p.thread);
    CloseHandle(p.process);
    ExitProcess(0);
}
