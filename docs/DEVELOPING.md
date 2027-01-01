# How it works, tests and files

For people who want to change the Music Manager. Players find everything they need in the [README](../README.md) and the [guide](GUIDE.md).

## The two parts

1. **The hook** ([`hook/music.c`](../hook/music.c)): a small piece of our own code that runs inside the game. It recognises a song by its first compressed blocks and can put other sound in its place.
   It knows no songs, playlists or players. It also gives the game's song pop-up a new title and artist.
2. **The manager** in `manager/`: a separate program in Python. It decides what plays, reads the files, takes the sound of the music player and sends it to the hook.

The game keeps deciding when music plays, how loud it is and when it fades. The game's audio thread never waits for the manager: late sound is silence.

They talk over `127.0.0.1`. The manager listens (port 27127 unless `port` in the settings says otherwise), the hook connects and tries again about every 2 seconds, so either can
start first. The messages are described in [music-swap.md](music-swap.md).

## How the hook gets into the game

Faceoff has an option `--game-patch FILE` that changes bytes of the game's program in memory when the game starts. The Music Manager makes such a file on the player's computer, from their own `eboot.bin`:

1. `game_patch.py` reads the program and looks up 15 functions by the public ids of their names, and the places where the game calls five of them. For the song pop-up it looks for two short patterns.
2. It takes our compiled code from `manager/game_code.json`, writes the addresses it found and the port into it, and saves everything as `nhl27-music.json`.
3. Something is missing, or is there twice: "This version of NHL 27 is not supported yet", and no file is made. Only the pop-up may be missing, it then keeps the game's text.

The file is made again when the game, our code or the port changes. Faceoff checks the title, the version and the old bytes before it changes anything.
It holds a few bytes of the player's own game, so it stays on their computer. **Do not publish it.**

| | Linux | Windows |
|---|---|---|
| `nhl27-music.json` lies in | the folder of the settings | the folder of Faceoff |
| How Faceoff gets the option | "Start NHL 27" starts `kyty_emulator` with it, and with the settings in `nhl27.env` and `my.env`, like Faceoff's own `play-nhl27.sh` | It is written to `extra_args` in `builds/<build>/cfgPPSA34063.json`. Faceoff's app adds that to its own options |
| When it is taken out | never needed | when the window is closed, when "Own music" is switched off, and at the next start after a crash |
| Which game folder | the one of the song list | the one in Faceoff's `game_path.txt`, else the one of the song list |

- Faceoff accepts the option only once. If the player uses another patch file, ours stays out and the window says so.
- The settings file of Faceoff is only changed when needed. Other settings in it stay, and a file that cannot be read is left alone.
- After a change of `hook/music.c`, run `python3 hook/build.py`. It needs clang, lld and llvm. Players do not need it.

The same code first ran as an addition to Faceoff itself, switched on with `KYTY_NHL_MUSIC_PORT`. The manager still works with that. It is not part of a release.

## Files

| File | What it does |
|---|---|
| `manager/music_manager.py` | Start this one. Settings, rules, everything that is said to and heard from the game |
| `manager/events.py` | The lines (events), their groups, which game songs belong to them, team names |
| `manager/sources.py` | Audio files, folders, playlist files; loudness; the decks that hand out sound through FFmpeg |
| `manager/ffmpeg.py` | Is FFmpeg there? The button that installs it with winget, or copies the command on Linux |
| `manager/player.py` | The music player as a source: stock, pause and start, seam between two songs, loudness |
| `manager/faceoff.py` | Brings the patch file into Faceoff, and starts the game or Faceoff |
| `manager/game_patch.py` | Makes the patch file from the player's own game |
| `manager/game_code.json` | The hook, compiled. Made by `hook/build.py` |
| `hook/music.c`, `hook/build.py` | The source of the hook, and the script that compiles it |
| `manager/player_linux.py` | Linux: buttons and titles through MPRIS (`busctl`), sound through a virtual output (`pw-record`, `pactl`) |
| `manager/window.py` | The window |
| `manager/browser.py` | The list of songs, with listening and switches |
| `manager/game_files.py` | Reads single songs from the player's own copy of the game, read-only |
| `manager/game_archive.py` | Reads the tables, bundles, archives and texts in the game's folder, read-only |
| `manager/game_folder.py` | Says what is wrong with a folder in which no game was found |
| `manager/packed.py` | Reads the files of a packed game (`ampr_zstd.index` and `.pak` files), read-only and without unpacking them to the disk |
| `manager/game_songs.py` | Makes `songs.json`, the list of the game's songs (titles, checksums, lengths, where each song lies, no sound) |
| `docs/images/make_pictures.py` | Draws the pictures of the README and the guide, invisibly and with made-up songs |
| `proofs/` | Tests, and the small read-only scripts behind the numbers in the research |
| [`docs/music-swap.md`](music-swap.md) | The messages between the hook and the manager |
| [`docs/WINDOWS-PLAYER.md`](WINDOWS-PLAYER.md) | The music player on Windows: how it is meant to work, and what to try on a real PC |

`work/` is not part of the repository. It holds test runs and everything made from the game.

## Starting it

It needs Python 3 with PySide6 (with Qt Multimedia, for the listen button), and FFmpeg. Python before 3.14 also needs the package `zstandard`.
Tried with Python 3.14, PySide6 6.12, FFmpeg 9.1 and PipeWire 1.6. Older versions may work.

```bash
python3 -m pip install -r requirements.txt
```

```bash
python3 manager/music_manager.py [--config CONFIG.json] [--game FOLDER] [--start COMMAND] [--no-window] [--log EVENTS.jsonl] [--once]
```

- `--config`: another settings file. Without it: `~/.config/nhl27-music-manager/config.json` (or below `$XDG_CONFIG_HOME`), on Windows `%APPDATA%\nhl27-music-manager\config.json`.
- `--game`: makes the song list from this copy of the game first, like the button in the window.
- `--start` (Linux): another way to start the game, for a Faceoff of your own. `{patch}` in the command becomes the path of the patch file, and is empty when "Own music" is off. For example
  `--start "'/path/to/my-start.sh' '{patch}'"`. The messages of the command go to `game-start.txt` beside the settings.
- `--no-window`: only the program, with its messages in the terminal. It does not start the game. On Windows it still puts the option into Faceoff's settings.
- `--log`: writes one line for each start, pause, resume and end of a song, with loudness and late sound.
- `--once`: stops after the first game.

## Settings file

```json
{"port": 27127, "songs": "songs.json", "state": "state", "player": "auto", "volumes": 2,
 "faceoff": "/path/to/faceoff", "own_music": true,
 "events": {
   "menu":                {"source": "player"},
   "stoppage":            {"source": "list", "path": "arena.m3u", "shuffle": true, "share": 0.5},
   "goal-home:vancouver": {"source": "song", "path": "horn.mp3", "start": 12.5},
   "organ":               {"source": "silent"}},
 "off": [], "horns": {}}
```

| Key | Meaning |
|---|---|
| `songs`, `state` | The song list, and the folder for remembered loudness. Relative paths start at the settings file |
| `player` | `auto`, or the id of a player |
| `faceoff` | The folder of Faceoff |
| `own_music` | The switch "Own music". Without it: on |
| `events` | One entry for each line that is not on the game's own. `line:team` goes before `line` |
| `source` | `player`, `song`, `list` (folder or m3u, m3u8, pls), `silent`, `game` (only useful for a team that keeps the game's own) |
| `start` | `song` only: seconds to leave out |
| `shuffle` | `list` only |
| `share` | 1 = always, 0.25 = every fourth song |
| `volume` | 0.1 to 1.5, 1 = 100 %. In the arena 1 is 1.65 times the level of the game's songs (`ARENA_GAIN`), with rounded peaks |
| `go_on` | The next song goes on where the last was cut, or a new one starts. The window offers this only for the player |
| `off` | Songs that are switched off: places in the game, or paths of files |
| `horns` | Learned: which of the game's horns (by its place in the game) belongs to which team. Older settings with numbers are changed when they are read |
| `volumes` | 2 = volumes are on the current scale. Without it older volumes are converted once |

Ids of the lines are in `manager/events.py`. A line of the group "Events" with `player` goes back to the game's own sound when the settings are read.

## The list of the game's songs

The window makes it with "Choose the game folder". By hand:

```bash
python3 manager/game_songs.py GAME_FOLDER --out songs.json
```

Only the bundle `levels/game/game` and the few below `sound/music_fb/` are looked through, and only the first 750 blocks of each song. That takes about 6 seconds.
The list names the version of the game (`sce_sys/param.json`). If that is another one at the start, the window makes the list again. Without a window, use `--game`.
Only version 01.003.001 was tried, and that copy without its update files.

`proofs/music_catalogue.py` and `proofs/audio_index.py` belong to the research. The manager does not need them.

The list holds the full path of the game folder (`root`). Do not publish it as it is.

## Tests

None of them needs the running game, and nothing can be heard. They need numpy and FFmpeg.

| Test | What it checks | Checks | Needs |
|---|---|---|---|
| `patch_test.py` | The patch file with made-up games, the way into Faceoff on Windows and Linux with a made-up Faceoff, the switch and the start button. With clang also: `game_code.json` is `music.c`, compiled. The song list that comes slowly, a damaged settings file, a second window | 39 | `--game GAME_FOLDER` for one more check |
| `song_list_test.py` | The song list from the game's folder, the first start, missing programs, start without a console | 22 | `--game GAME_FOLDER` |
| `folder_test.py` | What the window says about a wrong, packed, incomplete or closed game folder, with made-up folders. Also runs under Wine | 30 | |
| `packed_test.py` | The reader for packed games, with a small made-up one. Python 3.14. Also runs under Wine | 17 | |
| `handover_test.py` | Menu songs that overlap, the way into a match, whistles, volume | 10 | |
| `overlap_test.py` | Stoppage, penalty and hype songs over each other | 8 | |
| `highlights_test.py` | TV highlights, the beginning of a match until the puck is dropped, own horn over it, a match that was left | 33 | a computer that is not busy |
| `opening_test.py` | The song of a team intro from the TV tune before it on: files, teams, the player, a match that was left, a game that freezes | 17 | a computer that is not busy |
| `moments_test.py` | Fades before the puck is dropped, silence during play, the finer moments, the horn over the intro | 30 | a computer that is not busy |
| `songs_off_test.py` | Songs that are switched off | 17 | the game folder named in the list |
| `facts_test.py` | The facts of the match from the compiled hook, with made-up tables | 10 | clang, `--work` |
| `my_goal_test.py` | The goal song of the player's own man | 21 | |
| `ffmpeg_test.py` | The button beside "FFmpeg is missing", with a stand-in for winget. Also runs under Wine, **but says nothing about the real winget** | 19 | |
| `updates_test.py` | The button "Check for updates", with made-up answers (`--real`: GitHub too) | 12 | |
| `players_test.py` | Goal songs for single players: the list, who scored, the page in the window | 26 | |
| `teams_test.py` | The teams from the game's folder, and the settings of the home team | 23 | `--game GAME_FOLDER` |
| `seam_test.py` | The seam between two songs of the player | 7 | no song list |
| `offline_swap_test.py` | The whole way: real song blocks, Faceoff's decoder with the hook, the manager, the sound the game would get. Files, playlists, shares, teams, horns, silence | 17 | P, B |
| `offline_player_test.py` | The music player on Linux in a private sound system, with a stand-in player | 16 | P, B, mpv, dbus-python, PyGObject, PipeWire |
| `windows_player_test.py` | The music player on Windows, with a made-up Windows. **It says nothing about a real one** | 42 | `--work` |
| `speakers_test.py` | Listening in the window. Run it with `private_sound.sh` | 1 | PipeWire, or Windows |
| `package_test.py` | A finished package with a stand-in game | 3 | the package |
| `window_test.py` | The window with a running manager; song browser; older settings; team list; the big buttons | 40 | P, B |

- **P** = `music_swap_tests`, a program from the older addition to Faceoff: `--program`. **It is not public**, so the last three tests cannot be run with this repository alone.
- **B** = blocks of single songs from your own game: `--menu`, `--goal`, `--stop`, `--intro`, `--horn`. Keep them private. `proofs/extract_blocks.py` makes them, but it needs readers for the game's files that are not in this repository.
- All but `patch_test.py`, `folder_test.py`, `packed_test.py` and `seam_test.py` want `--songs songs.json` (for `song_list_test.py` it is a list to compare with, and not needed). `patch_test.py` and the last three also want `--work EMPTY_FOLDER`. Each file explains its options at the top.
- `standin.py`, `stand_in_player.py` and `private_sound.sh` are helpers of the tests.
- Recordings take several hundred MB for each round. Point `--work` and `TMPDIR` at a drive with room.
- `window_test.py --picture-only` draws the window with the real song list. For pictures that are to be published use `docs/images/make_pictures.py`.

## Building the downloads

`python3 tools/build_linux.py` and `python3 tools/build_windows.py` put the AppImage and the zip into `dist/`. Both run on Linux; the second needs LLVM (clang, lld-link, llvm-dlltool, llvm-rc).
They fetch Python, Qt and the rest at fixed versions and check them with SHA-256. The version number is `VERSION` in `manager/music_manager.py`.

## Trying the Windows side with Wine

Wine is enough for everything except the music player (see "Windows" in the [feature review](FEATURE-REVIEW.md)).

- Use a Wine folder of its own (`WINEPREFIX`). Windows Python and PySide6 come from the same packages as on Windows.
- Start `pythonw.exe` with `wine start` as well, not only `python.exe`: only then there is no `stdout`, as with a double click. Any output has to allow for that.
- Qt 6.12 needs `icuuc.dll`, which Wine 10 does not have. Proton brings one. The window also needs four colour profile functions of `mscms.dll` that Wine 10 does not have; an empty library with these names is enough for a test. Without fonts in the Wine folder every letter is an empty box.
- Paths need the drive: files of the Linux system begin with `Z:`. Make the song list under Wine as well, then its `root` is right.
- Songs of your own need `ffmpeg.exe` in the `PATH` of Wine.
- `127.0.0.1` is the same inside and outside of Wine. `standin.py` on Linux can play the game for a manager under Wine.
- Faceoff's real app runs under Wine too. With a program in place of the emulator that only writes down its command line, one can see which options the app passes on.

## Rules of the project

No music, no game files, no code or art from projects without a licence, and nothing that breaks the copy protection of a streaming service.
Everything here is under the [MIT licence](../LICENSE).
