# Music Manager for NHL 27, version 0.1.0 (test version)

Your own music in NHL 27 on PC: from your music player or browser, or from your own files. In the menus, at every whistle, as goal horn and goal song.

It works with the normal [Faceoff](https://github.com/MatusRiedl/nhl27-pc-faceoff) and NHL 27 version 01.003.001. No file of the game is changed, and there is no music in the download.

**This is the first version, and a test version.**

- **Linux:** played with. Music from a player, the player's own goal horn, the song pop-up and the start button work in the game. Not tried yet: the ready-made Linux package of Faceoff, a whole match to the end, and most of what uses files of your own.
- **Windows:** the program and its connection to Faceoff's app were only tested under Wine. **Music from a player is experimental, not yet tried on a real Windows PC.**

If you try it, please tell us how it went, also when everything worked. [What to try on Windows](https://github.com/mayorgergich/nhl27-music-manager/blob/main/docs/WINDOWS-PLAYER.md#what-to-try-on-a-real-windows-pc)

## Download

- **Windows 10 or 11:** `NHL27-Music-Manager-0.1.0-windows.zip`. Unpack it and open `NHL 27 Music Manager.exe`. It is not signed, so Windows may ask first: **More info**, then **Run anyway**.
- **Linux:** `NHL27-Music-Manager-0.1.0-linux-x86_64.AppImage`. Allow it to run as a program, then double-click it.

For your own files you also need FFmpeg. Windows: `winget install Gyan.FFmpeg`. Linux: the package `ffmpeg`.

The first start is explained in the [README](https://github.com/mayorgergich/nhl27-music-manager#first-start).

## Good to know

- Leave the window open while you play. If you close it, the game's own music comes back.
- Take the tick off "Own music" before you play online with Faceoff.
- After an update of the game it may say "This version of NHL 27 is not supported yet". Then take the tick off "Own music" to play, and look for a newer version.
