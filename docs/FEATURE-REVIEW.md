# Feature review

Date: 2026-12-31. Version: 0.1.0.

How it was made: the code and the tests were read, all offline tests were run again, and the first start was tried out without the game. What is
"confirmed" comes from the person who plays it. No code was changed.

**In short:** the heart of it works, and now with the official Faceoff. On Linux, music from a player in the menus, at whistles, penalties, intermissions and in the introduction is confirmed in the
game, and so are the player's own goal horn, the song pop-up and the start button. Most of what uses files of your own passes its tests but was not confirmed in the game.
On Windows nothing was tried on a real PC, and the music player there is experimental.

## Since this review: versions 0.2.0 and 0.3.0

| New | Test | State |
|---|---|---|
| The window: teams on the left, the moments of a game on the right; "My player everywhere", listening to your own files | `window_test` | **Confirmed**: opened and used, and a match played with it |
| The game tells teams, arena, score and scorer | `facts_test`, `patch_test` | Log of one Be a Pro match with teams from two European leagues |
| The teams of all leagues, and a team's settings in its home arena | `teams_test`, `window_test` | Offline. That the first of the two teams is the home team is seen with one goal only |
| A goal song for your own Be a Pro player (C2 below) | `my_goal_test` | Offline |
| 0.3.0: goal songs for single players | `players_test` | Offline. The last names of three scorers in real matches fit; a first name was not seen yet |

B9 is fixed: the line beside the team's name says "In the home arena". The rest of this page is about 0.1.0.

## Tests

All offline tests were run again for this review, 188 checks:
patch 35, swap 17, player 16, window 23, handover 10, overlap 8, highlights 33, songs off 17, song list 22, seam 7. What each of them does is in [DEVELOPING.md](DEVELOPING.md).

All passed, but one check of `song_list_test` failed in one of four runs. That is a real fault and not the test, see A1.

`highlights_test` and `window_test` are sensitive to a busy computer. No test can show how it sounds, and all of them ran on Linux.

## Every feature

- **Confirmed**: the person who plays it said so, with the running game, on Linux, game version 01.003.001.
- **Log**: the log of a real match shows it. Nobody was asked about it.
- **Offline**: a test without the game passes.
- **Untested**: only written.

### The way into the game

| Feature | What it does | Code | Test | State |
|---|---|---|---|---|
| Patch file from the player's own game | Brings the hook into the game with the unchanged Faceoff 0.72.1 | `game_patch.py`, `hook/music.c` | `patch_test` | **Confirmed** on Linux |
| "Start NHL 27", with a start command of its own | Starts the game with the patch file | `faceoff.py` (`start`), `--start` | `patch_test` | **Confirmed** |
| "Start NHL 27", with the Faceoff folder | The same with the settings of Faceoff's Linux package | `faceoff.py` (`script_settings`) | `patch_test`, with a made-up Faceoff | Offline |
| Windows: the option in Faceoff's settings | There while the window is open, gone afterwards | `faceoff.py` (`switch`) | `patch_test`. By hand with Faceoff's real app under Wine | Offline |
| Switch "Own music" | Off: the game's own music from the next start | `faceoff.py`, `window.py` | `patch_test` | Offline |
| A version that does not fit | Is said in the window, no patch file | `game_patch.py` | `patch_test`, with made-up versions | Offline |
| Another patch file of the player | Is not replaced, the window says so | `faceoff.py` (`switch`) | `patch_test` | Offline |

### Music from a player

| Feature | What it does | Code | Test | State |
|---|---|---|---|---|
| Menu music from the player | The player's song goes on from one menu song to the next, and after a match, also one that was left | `player.py`, `music_manager.py` (`start_song`, `on_end`, `place_of`) | `offline_player_test`, `handover_test`, `highlights_test` | **Confirmed** |
| New song at every whistle | Fetches the next song while the puck is in play | `music_manager.py` (`watch`, `on_need`) | `offline_player_test`, `handover_test` | **Confirmed** |
| Browser as the player | The same with a web page | `player_linux.py` | none with a real browser | **Confirmed** (Helium) |
| Player found by itself | Takes the one that plays | `player_linux.py` (`find`) | none, the tests replace it | **Confirmed** (Cider, Helium) |
| Pick one of several players | List at the top right | `window.py`, `player_linux.py` (`find`) | none | Untested |
| Penalty songs | Keep the player, stoppage music waits below | `music_manager.py` (`BACKGROUND`) | `overlap_test` | Home: **confirmed**. Away: offline |
| Hype songs over whistle music | The same | as above | `overlap_test` | Log |
| Whistle songs back to back | One song goes on in the next | `music_manager.py` (`FLOW`) | `overlap_test` | Log |
| Intermission with TV highlights | One song through both | `events.py` (`GO_ON`), `music_manager.py` (`take`) | `highlights_test` | **Confirmed** |
| No hole when the highlight loop starts again | Gives the sound back to the song that runs | `music_manager.py` (`hand_back`) | `highlights_test` | Offline |
| A match begins with a new song | After menu music from the player: the rest of that song fades out, up to about 2 s are quiet, then the new song | `music_manager.py` (`fade_menu`) | `highlights_test` | **Confirmed** |
| One song until the puck is dropped | Broadcast music, team intro and the first arena songs share it, the first whistle after that has the next one | `music_manager.py` (`OPENING`) | `highlights_test` | Log |
| The music makes room for a horn | It goes down to about a third while a horn sounds | `music_manager.py` (`dip`) | `highlights_test` | **Confirmed** in the introduction |
| Win | The player's music after a win | `events.py` | `handover_test` | Offline |
| Loss, Creation Zone songs, Be a Pro scenes, festival | The player's music there | `events.py` | none plays such a song | Untested |
| You pause the player | The game's own music comes back | `player.py` (`held`) | `offline_player_test` | Offline. Pressing play again: untested |
| Player back on its output after the game | Also when the manager crashes | `player_linux.py` (`close`) | `offline_player_test` | Offline |
| Title and artist in the game's pop-up | Shows your song, no cover | `music_manager.py` (`send_popup`), hook | `offline_player_test` | **Confirmed** |

### Your own files

| Feature | What it does | Code | Test | State |
|---|---|---|---|---|
| Song with a start time | One file, always from there | `sources.py` (`Deck`) | `offline_swap_test` | Offline |
| Folder, m3u8 | One after the other | `sources.py` (`find_tracks`) | `offline_swap_test`, `songs_off_test` | Offline |
| m3u, pls | The same | `sources.py` (`find_tracks`) | none | Untested |
| Shuffle for a folder | Another order each time | `sources.py` (`_open`) | none | Untested |
| Same loudness for all files | Measures each file once | `sources.py` (`Library`) | `offline_swap_test` | Offline |
| Every 2nd, 3rd, 4th, 10th | Mixes with the game's songs | `music_manager.py` (`decide`) | `offline_swap_test`, `songs_off_test` | Offline |
| Silence | Nothing plays | `music_manager.py` (`rule`) | `offline_swap_test`, `highlights_test` | Offline |
| Own goal horn, once, over the music | Several horns at once count as one | `music_manager.py` (`single`) | `offline_swap_test`, `highlights_test` | **Confirmed** at a home goal and in the introduction |
| Home goal song | One for all teams or one for each | `events.py`, `music_manager.py` | `offline_swap_test`, `highlights_test` | Offline |
| Away goal, organ, Cup win, anthem, X-Factor, HUT | Audio file at that moment | `events.py` (`TRIGGERS`) | none plays such a song | Untested |
| Drag a file or folder onto a line | Sets the line | `window.py` (`dropEvent`) | `window_test`, without the mouse part | Offline |

### Teams, volume, song browser

| Feature | What it does | Code | Test | State |
|---|---|---|---|---|
| Knows the arena | From the team's intro | `music_manager.py` (`set_home`) | `offline_swap_test`, `window_test` | Log |
| Settings for one team | Count in its home arena | `music_manager.py` (`link`) | `offline_swap_test`, `window_test` | **Confirmed** for a goal horn. Other lines: offline |
| Learns whose horn it is | For the horn before the intro | `music_manager.py` (`on_start`) | `highlights_test` | Log, one team |
| Arena louder at 100 % | 1.65 times the game's songs | `music_manager.py` (`ARENA_GAIN`) | `window_test` | **Confirmed** |
| Volume for each line | 10 to 150 % | `window.py` (`Volume`), `music_manager.py` (`louder`) | `window_test`, `handover_test` | **Confirmed** for the next song. In the middle of a song: offline |
| Songs with a quiet beginning | Start where the music begins | `player.py` (`_music`) | `handover_test` | Offline |
| Song browser: list, search, switches | One for each line | `browser.py` | `window_test` | Offline |
| Listen | Plays a song on the speakers | `browser.py` (`Listen`) | `window_test`, with stand-in speakers | Offline |
| Song switched off: another one, or silence | Reads the other song from the game | `music_manager.py` (`build_swaps`), `game_files.py` | `songs_off_test` | Offline |

### Around it

| Feature | What it does | Code | Test | State |
|---|---|---|---|---|
| Settings saved at once, older ones converted | | `music_manager.py` (`save`, `new_volumes`) | `window_test` | Conversion **confirmed** |
| Manager closed or crashed in a song | The game's own song comes back | hook | `offline_swap_test` | Offline |
| Manager started after the game | The hook looks for it about every 2 seconds. Songs that already run stay the game's own | hook | none in this repository | Offline, with the older hook |
| List of the game's songs | Made from the player's own game, with a button in the window, in about 6 s | `game_songs.py`, `game_archive.py` | `song_list_test` | Offline. One version of the game |
| New list after a game update | At the next start of the window, by itself | `music_manager.py` (`load_songs`), `window.py` | `song_list_test`, with a changed version number | Offline |
| Missing programs are named | At the top of the window and on the line. Those lines play the game's own music | `music_manager.py` (`build`) | `song_list_test` | Offline |
| Windows: start, window, song list, connection, silence | | all but `player_linux.py` | tried by hand under Wine, see A2 | Offline, Wine only |
| Windows: songs, folders, horns, listening | | `sources.py`, `browser.py` | none | Untested |
| Windows: music player | | `player_windows.py` | none with a real Windows PC | **Experimental, not yet tried on a real Windows PC** |

## Findings

### Solved since the first round

- **Nobody else had the hook.** It was an addition to Faceoff itself. Now the official Faceoff is enough, and nothing has to be accepted by its developer.
- **The song list** is made from the player's own game, with a button in the window.
- **Missing programs** (FFmpeg, `pw-record`, `pactl`, `busctl`) are named, and the game keeps its own music there.
- **A start without a console**, as with a double click on Windows, no longer crashes.

### A. Around the release

**A1. After "Choose the game folder" the window can stay without teams, or without any lines. Fixed for 0.1.0** (`patch_test.py`)**.** The new songs are set before the teams and lines that belong to them
(`load_songs` in `music_manager.py`). If the window looks in between, it takes the new songs with the old, empty rest, and does not look again. It helps to close and open the window.
Seen once in four runs of the test, and always when that moment was made longer (0.7 s, like a slow disk). A new player meets it at the very first step.
*Suggestion:* work out everything first and set `self.songs` last.

**A2. Windows.** The music player is the main reason to use this mod, and there it cannot be tested before the release. Decided: the first release has it, with the words
"experimental, not yet tried on a real Windows PC" in the window, the README and the release notes.

| Part | What is known |
|---|---|
| Manager starts, also without a console, reads its settings, talks to the game | Works under Wine |
| Song list from the game's folder | Works under Wine, 6.2 s, song by song the same list as on Linux |
| The option in Faceoff's settings | Works with Faceoff's real app under Wine. The game itself was not started |
| Silence on a line, a horn that is switched off, the game's own songs | Works under Wine with a stand-in for the game |
| Window, team view, song browser | All drawn under Wine |
| The patch file in the Windows version of Faceoff | Not tried |
| Songs, folders, own horns, listening | Not tried |
| Music player | **Cannot be tested with Wine**, which has neither the sound of a single program nor the titles and buttons of other programs. [What to try](WINDOWS-PLAYER.md#what-to-try-on-a-real-windows-pc) |

*Suggestion:* try files, horns and the song browser under Wine with a Windows FFmpeg before the release, and ask one person with a Windows PC to go through the list.

**A3. The Linux package of Faceoff was not tried.** The start button was confirmed with a Linux build from Faceoff's own source and a start command of its own (`--start`). Players will choose the folder of the ready-made package
instead. That way passes its test with a made-up Faceoff, but the real package has not been started from the window yet.
*Suggestion:* one start with the downloaded package before the release.

**A4. A version that does not fit stops the start. The window now adds "without Own music it starts".** The window says "This version of NHL 27 is not supported yet", but the button then does nothing: the game does not start on Linux, and Faceoff does not open on Windows.
It works again without the tick at "Own music", which the window does not say.
*Suggestion:* start without own music and say so, or add "Switch off Own music to play" to the text.

**A5. Without a game folder and with "Own music" off, the emulator is started without a game** (Linux). **Fixed for 0.1.0.** It ends at once with "The game stopped with code ...".
*Suggestion:* say "Game folder not found", as with the switch on.

**A6. Only one game version was at hand,** 01.003.001. The places in the game are looked up and not fixed, so an update may fit by itself, but nobody knows.

**A7. Most parts with your own files were not confirmed in the game.** The goal horn is. Still open are the rest of the table "Your own files", other settings for a team, and switched-off songs. A whole match to the end,
with a win or a loss, was not played yet either.
*Suggestion:* one planned evening at home with your own team: a goal song with a start time, a folder with shuffle at whistles, one song switched off, then a win or a loss to the end.

### B. What confuses somebody who sees it for the first time

**B1. Nothing happens at first.** All 24 lines start on the game's own music, and each has to be set by hand. Most people want one thing: "my player everywhere".
*Suggestion:* a button above the list that sets all music lines to the player, and one that sets everything back.

**B2. "Music player, 35 songs".** The number beside the choice counts the game's songs, not those of the player. With a folder the same place counts your files.
*Suggestion:* "35 game songs", and the tooltip "Songs of the game on this line" instead of "Songs".

**B3. "New song" looks like a button that skips a song.** It is a switch for "a new song each time".
*Suggestion:* "New each time".

**B4. The line *Intermission* covers only 4 of 23 intermission songs.** The other 19 are also whistle songs and follow *Stoppage*. Somebody who sets only *Intermission*
will mostly hear no change. In the same way many Creation Zone songs follow *Stoppage*, *Win* or *Loss*.
*Suggestion:* decide by the moment for these 19, for example when the TV highlight theme runs. If that is not safe, a tooltip on the line.

**B5. Two windows can overwrite each other's settings. Fixed for 0.1.0: the second one changes nothing.** The second window says "The manager is already open", but its controls still work and it saves. In the trial its save
erased the change of the first one. On Windows, closing the second window also takes the option out of Faceoff's settings, until the first one puts it back within ten seconds.
The same message comes when a different program uses the port.
*Suggestion:* switch the controls off in the second window, and use another text when the port belongs to something else.

**B6. A browser gives all of its sound to the game.** A video or a call in another tab is heard in the arena as well (`player_linux.py`, `belongs`).
*Suggestion:* a short tooltip on the player list when a browser is chosen.

**B7. Useful things are hidden.** Double click on the volume, dragging files onto a line, and the click on the number of songs. The tooltips only say "Volume" and "Songs".
*Suggestion:* put them into the tooltips: "Volume, double click for 100 %".

**B8. Words of the game's files.** "Hype", "Stoppage", "Menu theme", "Creation Zone songs" and "HUT moments" do not tell when they play.
*Suggestion:* a tooltip on each name: "Stoppage: whistles during play". For Creation Zone songs it is not known when the game uses them.

**B9. Team settings do nothing away from home, and the window does not say so.**
*Suggestion:* tooltip on the team list: "Counts in this team's home arena".

**B10. Small faults that stay silent. Fixed for 0.1.0: a damaged settings file is put aside.** Web addresses and missing files in a playlist are only named in the terminal. A start time that is not a time ("abc") is simply emptied. A damaged settings file
stops the program before a window opens.
*Suggestion:* use the "!" for the first, and put a damaged settings file aside and begin a new one.

### C. What people will miss

1. **Trying out your own file.** The song browser is not offered on a line set to "Song", so a goal song with its start time can only be heard by scoring. Suggestion: a listen button beside the start time.
2. **A goal song for your own Be a Pro player.** The most natural wish. The game has no song of its own for it, so the hook has to find out who scored.
3. **A folder that goes on where it was the last time.** Without shuffle every evening begins with the same song.
4. **Running in the background.** The window has to stay open. Suggestion: an icon in the tray, and starting together with the game.
5. **Which horn is whose.** The song browser shows 524 horns with numbers. Only those that the manager has learned carry a team.
6. **Copying settings**: from one team to another, and saving a whole set under a name.
7. **Skipping a song** from the window or the controller.
8. **Album covers** in the pop-up.

### D. Can wait

- Servers such as Navidrome and Jellyfin, and internet radio. A player for them works today through "Music player".
- About 2 seconds of silence when a hype song starts just as the song before ends. It was decided to leave that.
- Up to about 2 seconds of silence when a match begins, until the player has the new song. Players need 2 to 5 seconds for one, and only what is left of the menu's song can fill that.
- 1.9 seconds of silence once in the menu, shortly before a match. Cause unknown, nobody noticed it.
- Letters that the game's fonts may not have in the pop-up, for example Japanese.
- 392 of the game's 891 songs (horns not counted) have no title.
- Tests for what has none: shuffle, m3u and pls, choosing one of several players, and one song for each line that no test plays.

## Licence

**MIT** for everything in this repository, the same as the public franchise manager.

| Part | Licence | What follows |
|---|---|---|
| The manager and the hook | Our own code, MIT | The hook was first written as an addition to Faceoff, which is GPL-2.0. That addition is not part of the release. `hook/music.c` was written for the patch file, by the same author. It was compared with the source of Faceoff 0.72.1: the two share no line of more than 24 characters. The same holds for `game_patch.py`, `faceoff.py`, `game_archive.py` and `game_files.py`. The reader for the game's folder comes from the same author's franchise manager (MIT) |
| Faceoff | GPL-2.0 | Not in the release. It is a separate program that is started, or gets an option in its settings |
| PySide6 and Qt | LGPL-3.0, or GPL | In the downloads. Their licence texts go with them, and people must be able to exchange the files |
| FFmpeg inside Qt Multimedia | LGPL-2.1 or later | The ready-made Qt Multimedia brings FFmpeg libraries of its own. Leave them out of the downloads if the listen button works without them, or add their licence |
| FFmpeg, the program | LGPL or GPL, depending on the build | Not in the downloads, people install it themselves |
| Python, and small libraries in the downloads | Their own free licences | Their licence texts go with them |

This is a summary and not legal advice.

About streaming: the research notes advise not to advertise it, because the terms of the services still apply. The README explains how a player or a browser is used, names no streaming service, and points to the terms.
