# Music Manager for NHL 27, version 0.2.0 (test version)

**New**

- **The teams of all leagues.** 382 teams in 23 leagues: NHL, PWHL, AHL, ECHL, the European leagues, juniors, national teams and alumni. Each can have its own intro, goal horn, goal song, whistles and more in its home arena.
- **My pro's goal:** a song for the goals of your own player in Be a Pro.
- **A new window:** teams on the left with a search, the moments of a game on the right. "My player everywhere" sets all music lines at once, and you can listen to your own files.

**What has been tried**

- **Tried in the game, on Linux:** the new window, and music from a player with it. In one Be a Pro match the game told both teams and the scorers correctly.
- **Not tried in the game yet:** music for teams outside the NHL, and My pro's goal. Both pass their tests without the game. **Please tell us how it went**, above all if the button "Arena: ..." names the visitors, or if your own goal plays the wrong song: [open an issue](https://github.com/mayorgergich/nhl27-music-manager/issues).
- **Windows:** still only tested under Wine. **Music from a player is experimental, not yet tried on a real Windows PC.** [What to try](https://github.com/mayorgergich/nhl27-music-manager/blob/main/docs/WINDOWS-PLAYER.md#what-to-try-on-a-real-windows-pc)

It works with the normal [Faceoff](https://github.com/MatusRiedl/nhl27-pc-faceoff) and NHL 27 version 01.003.001. No file of the game is changed, and there is no music in the download.

## Download

- **Windows 10 or 11:** `NHL27-Music-Manager-0.2.0-windows.zip`. Unpack it and open `NHL 27 Music Manager.exe`. It is not signed, so Windows may ask first: **More info**, then **Run anyway**.
- **Linux:** `NHL27-Music-Manager-0.2.0-linux-x86_64.AppImage`. Allow it to run as a program, then double-click it.

For your own files you also need FFmpeg. Windows: `winget install Gyan.FFmpeg`. Linux: the package `ffmpeg`.

**Coming from 0.1.0?** Close the old one and open the new one. Your settings stay. It reads the game's folder once more for the teams, which takes a few seconds.

## Good to know

- Leave the window open while you play. If you close it, the game's own music comes back.
- Turn "Own music" off before you play online with Faceoff.
- Not in the list: teams you made yourself, and the teams of HUT, World of CHEL, 3 on 3 and Pro-Am.
- After an update of the game it may say "This version of NHL 27 is not supported yet". Then turn "Own music" off to play, and look for a newer version.
