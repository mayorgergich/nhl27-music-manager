# The music player on Windows

**Experimental, not yet tried on a real Windows PC.** It is part of the Music Manager so that people with Windows can try it and tell us what they find.
It could not be tested here: Wine has neither of the two Windows functions it needs.

## What to try on a real Windows PC

About half an hour. You need nothing special, only a music player with a playlist.

1. Open your player and start a song. Does the Music Manager show its name, title and artist at the top right?
2. Set *Menu songs* and *Stoppage* to "Music player" and start the game. Is your music in the game, clean and at a good loudness? Is it silent beside the game?
3. In a match: is there a new song at each whistle, and is it there in time?
4. Close the Music Manager in the middle of a song. Is the player as loud as before? Try the same once more, but end the Music Manager in the Task Manager.
5. The same with a browser.

Then open an [issue](https://github.com/mayorgergich/nhl27-music-manager/issues) with your version of Windows (10 or 11), the player, and what happened at each point. Points that worked are just as useful.

**Is your player too quiet afterwards?** Open the volume mixer of Windows (right-click on the speaker in the taskbar) and turn it up there again.

---

The rest of this page is for developers. It was written as the plan, before the code. Where the two differ, the code is right.

## The parts

`player_windows.py` has the same parts as `player_linux.py`. Only `backend()` in `player.py` has to know about it.

| Part | What it does | On Windows |
|---|---|---|
| `players()`, `find(choice)` | The players that are open, with title, artist, state and whether they have "next" | Media sessions of Windows (`Windows.Media.Control`), the list behind the media keys |
| `press(player, button)` | Play, pause, next | The same media session |
| `Capture.read(size)` | The player's sound, 48 kHz, stereo, 16 bit | "Process loopback": Windows hands over the sound of one program and the programs it started |
| `Capture.attach(player)` | Takes the player off the speakers | See below, this is the hard part |
| `missing()` | Names of programs or packages that are not there; the window shows them | Whatever the building blocks below need |
| `Capture.close()` | Everything back as it was | Put the volume back, also after a crash |

## The hard part: silent on the speakers, but not in the game

On Linux the player is moved to an output of its own. Windows has no official function for that. Whether a program that is muted in the volume mixer can still be captured
is not in Microsoft's description, and what people report differs. So the plan must work both ways.

| Way | For it | Against it |
|---|---|---|
| **1. Turn the player down very far, and raise the captured sound by the same amount (try first)** | Nothing to install. Works if Windows takes the sound before the volume, and should also work if it takes it after | Open: how much quality is left. Something very quiet may be heard on the speakers |
| 2. Send the player to another output | Clean, like on Linux | Needs an output that nobody hears. The function is not documented by Microsoft and can change |
| 3. A virtual cable that the person installs | Known to work with other programs | One more thing to install and set up. Not to be shipped with the mod |

Way 1 can find out by itself how Windows behaves: measure the captured sound, turn the player down, measure again. If it stays the same, use it as it is. If it became quieter, raise it by that amount.
If nothing is left, say so in the window and point to way 3.

## Things that must not go wrong

- **A crash must not leave the player silent.** On Linux the sound system repairs that by itself, on Windows nobody does. Write the old volume to a file before it is changed. Put it back at the
  next start, and let a small second process put it back when the manager is gone.
- **The right program.** The media session names the app, not its process. The process has to be found by that name. A browser consists of many processes: take the first one, the capture includes those it started.
- **An old Windows.** Microsoft names build 20348 as the minimum, the makers of OBS name Windows 10 version 2004 for the same kind of source. So do not compare versions: try it, and show the "!" on the line if it fails.
- **Wine.** Both functions are missing there. The manager must then show the "!" and go on. That can be tested here.

## Building blocks to look at

| Package | For | Licence according to its page |
|---|---|---|
| `winrt-Windows.Media.Control` (pywinrt) | Titles and buttons | Not checked. A sister package says MIT |
| `proc-tap`, `process-audio-capture` | Sound of one program | MIT |
| `pycaw` | Volume of one program | Not checked |

None of them was tried or read. Before one is used: check its licence and read its code. Writing the capture ourselves with `ctypes` is possible too.

## What can be tested without Windows

- Everything in `player.py`: the tests already use a stand-in for the system part (`proofs/standin.py`).
- Finding the process by the name of the app, with made-up lists.
- Under Wine: the manager starts, the lines with the player show the "!", the other lines work.
- The file with the old volume: written before the change, read and removed at the next start.

## Sources

- Microsoft: [sample for capturing one application](https://learn.microsoft.com/en-us/samples/microsoft/windows-classic-samples/applicationloopbackaudio-sample/),
  [its parameters](https://learn.microsoft.com/en-us/windows/win32/api/audioclientactivationparams/ns-audioclientactivationparams-audioclient_process_loopback_params) (child processes, minimum build),
  [media sessions](https://learn.microsoft.com/en-us/uwp/api/windows.media.control)
- OBS: [guide for application audio](https://obsproject.com/kb/application-audio-capture-guide) (Windows 10 version 2004, virtual cable)
- Volume and capture, reports that differ: [OBS forum](https://obsproject.com/forum/threads/bypass-windows-volume-level-in-capture.176825/)
- Another output for one program: [EarTrumpet](https://github.com/wvware/EarTrumpet/blob/master/EarTrumpet/README.md), [winappaudiorouter](https://winappaudiorouter.readthedocs.io/en/stable/)
- Packages: [winrt-Windows.Media.Control](https://pypi.org/project/winrt-Windows.Media.Control), [proc-tap](https://pypi.org/project/proc-tap/), [process-audio-capture](https://pypi.org/project/process-audio-capture/), [pycaw](https://github.com/AndreMiras/pycaw/)
