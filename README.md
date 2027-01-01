# Music Manager for NHL 27

> [!IMPORTANT]
> **The Music Manager is now part of [NHL 27 Manager](https://github.com/mayorgergich/nhl27-franchise-manager), and this separate app has reached its end.**
> 0.3.9 is its last version. New features and fixes only go into NHL 27 Manager.
>
> **To change over:**
> 1. Close the Music Manager.
> 2. [Download NHL 27 Manager](https://github.com/mayorgergich/nhl27-franchise-manager/releases/latest) and open its **Music** mode. It copies your settings.
> 3. Start the game there. Use only one of the two apps at a time.
>
> New there: your own music in online play (with Faceoff 0.73 or later), goal songs for special goals, your own fades, and updates with one click.
>
> This page and its downloads stay online. Questions and problems: please go to the [issues of NHL 27 Manager](https://github.com/mayorgergich/nhl27-franchise-manager/issues).

Choose what plays in NHL 27 on PC: your own music in the menus and at every whistle, your own goal horn, silence, or the game's own songs.

It works with [Faceoff](https://github.com/MatusRiedl/nhl27-pc-faceoff), the program that runs the PS5 version of NHL 27 on a PC. You use the normal Faceoff, nothing in it has to be replaced.
The game still decides when music starts and stops. The Music Manager only changes what you hear.

![The window: one line for each moment in the game](docs/images/window.png)

The rest of this page is about version 0.3.9, the last one.

| | Linux | Windows |
|---|---|---|
| Music from a music player or a browser | Works in the game | **Experimental, not yet tried on a real Windows PC** |
| Your own goal horn | Works in the game | Not tried yet |
| Starting the game from the window | Works in the game (1) | Tried with Faceoff's app under Wine, without the game |
| Your own songs, folders and playlists, settings for one team, switching songs off | Passes its tests, not yet tried in the game | Not tried yet |
| **New in 0.2.0 and 0.3.0:** the teams of all leagues, goal songs for your Be a Pro player and for any other player | Passes its tests, not yet tried in the game (2) | Not tried yet |

(1) Tried with a Linux build made from Faceoff's own source. The ready-made Linux package of Faceoff has not been tried yet.

(2) In a real match the game did tell both teams and who scored. Nobody has heard the songs that depend on it yet.

If you try something that is not confirmed here, please [tell us how it went](#tell-us-how-it-went).

## What you need

- **NHL 27, version 01.003.001.** Other versions have not been tried. A packed copy (with `ampr_zstd` files) works too, you do not have to unpack it. That was tried on Linux with one packed copy, not yet on a real Windows PC.
- **Faceoff**, set up so that NHL 27 already runs with it. Tried with version 0.72.1.
- **FFmpeg**, for your own files and horns, for listening in the window, and for switching single songs off:
  - Windows: when it is missing, the window has a button **Install FFmpeg**. Windows' own installer (winget) then downloads it; a click accepts the licence of FFmpeg (GPL 3) and the terms of winget. You can also type `winget install Gyan.FFmpeg` in PowerShell. The button passed its tests with a stand-in for winget, not yet on a real Windows PC.
  - Linux: install the package `ffmpeg` of your system. When it is missing, a button copies the command for most systems.
- **On Linux, for music from a player:** PipeWire and the programs `pw-record`, `pactl` and `busctl`. Many desktops have them already.

If a program is missing, the window names it.

## Download

Get it from the [releases page](https://github.com/mayorgergich/nhl27-music-manager/releases). You do not need Python.

**Windows 10 or 11 (64-bit):** download `NHL27-Music-Manager-0.3.9-windows.zip`, unpack it (right-click, **Extract All**) and open `NHL 27 Music Manager.exe`.
The program is not signed, so Windows may ask before it starts: **More info**, then **Run anyway**.

**Linux (64-bit):** download `NHL27-Music-Manager-0.3.9-linux-x86_64.AppImage`. Right-click it, **Properties**, allow it to run as a program, then double-click it.

You can also [start it from the source](docs/DEVELOPING.md#starting-it).

## First start

1. Click on **Choose the game folder** (on Windows this is not asked if the program lies inside Faceoff's folder) and pick the folder of NHL 27, the one with the folders `Data` and `Patch` in it. (The Windows window for choosing a folder shows only folders, no files.)

   ![The first start](docs/images/first.png)

   The Music Manager makes a list of the game's songs. That takes a few seconds. It only reads, and changes nothing in the game.
2. **Choose what you want on each line.** At first every line plays the game's own music. A good start: click on **My player everywhere**.
3. Using a player? Open it and start a song now.
4. **Start the game:**
   - **Linux:** click on **Start NHL 27**. The first time it asks for the Faceoff folder, the one with `kyty_emulator` in it.
   - **Windows:** click on **Open Faceoff**. The first time it asks for the Faceoff folder, the one with `Faceoff.exe` in it. Then press **Play NHL 27** in Faceoff, as always.
5. When the game has found the Music Manager, the dot at the top turns green. **Leave the window open while you play.** If you close it, the game's own music comes back.

Next time you only need steps 3 and 4. Changes are saved by themselves, and they also count in a game that is running.

**Playing online (Windows)?** Turn **Own music** off before you start the game. Faceoff takes only one patch file for each start, so own music and its online play do not work together here. In [NHL 27 Manager](https://github.com/mayorgergich/nhl27-franchise-manager) they do, with Faceoff 0.73 or later.

## What you can choose

| Choice | What you hear |
|---|---|
| Music player | whatever your music player or browser plays, with a new song at each whistle |
| File | one file of yours, with a start time if you like |
| Folder | a folder or a playlist file (m3u, m3u8, pls) |
| Silence | nothing |
| Game music, Game sound | the game's own |

- **Goals, horns and other short moments** take files, not the player: a player cannot start at the exact moment.
- **Pick a team** on the left, from any league in the game, to give its home arena a goal song, a horn and whistles of its own.
- **My pro's goal** is the song for the goals of your own player in Be a Pro.
- **Players** on the left: a goal song for any player, by name.
- **Click on the number of songs** in a line to listen to the game's songs and switch single ones off.

The [guide](docs/GUIDE.md) explains every line and button, and has a few recipes.

## If it does not start

| What you see | What to do |
|---|---|
| "Song list missing", and every line says "0 songs" | Click on "Choose the game folder" |
| "No NHL 27 in this folder" | Choose the folder with the folders `Data` and `Patch` in it. The one just above it works too |
| "This packed game is incomplete" | Some of the `ampr_zstd` files are missing or damaged. Copy the game again |
| "This copy of the game is incomplete" | Files are missing, for example `layout.toc` in `Data` and `Patch`. Copy or unpack the game again |
| "There is only a package (.pkg) here", or "The game is still in an archive" | Choose the folder of the unpacked game |
| "This folder cannot be opened" | Check that the drive is connected and that you may open the folder |
| "This is the folder of Faceoff" | Choose the folder of NHL 27. Faceoff's own folder is asked for later, by the start button |
| "Game folder not found" | The game was moved, or no folder was chosen yet. Choose it again |
| "No Faceoff in this folder" | Windows: choose the folder with `Faceoff.exe`. Linux: the one with `kyty_emulator` and `nhl27.env` |
| "Faceoff not found" | The Faceoff folder was moved. Click on the start button and choose it again |
| "Faceoff has no build yet" | Open Faceoff once by itself and let it download its emulator |
| "Faceoff loads another patch file" | You have another `--game-patch` in Faceoff's settings. Only one can be used at a time |
| "This version of NHL 27 is not supported yet" | Turn **Own music** off, then the game starts with its own music. Look for a newer [NHL 27 Manager](https://github.com/mayorgergich/nhl27-franchise-manager) |
| "FFmpeg is missing" | Click the button beside it. As soon as FFmpeg is there, the line goes away by itself. Windows, if the button does not help: put `ffmpeg.exe` next to `NHL 27 Music Manager.exe` |
| Another program is missing | Install it and open the Music Manager again |
| "Waiting for the game", but the game runs | Close the game. Check that **Own music** has its tick, and start the game as in step 4, with the Music Manager open |
| "The game stopped with code ..." (Linux) | Look at the end of `play_log.txt` in the Faceoff folder |
| "The manager is already open" | Use the other window. If there is none, another program uses port 27127 |

Wrong music, or none? See [the guide](docs/GUIDE.md#if-the-music-is-not-right).

## What it does not do

- It brings **no music and no game files**. You use your own songs and your own copy of the game.
- It **changes no file of the game**. From your copy it makes a small patch file, and Faceoff loads that when the game starts. The patch file stays on your PC.
- On Windows it adds one option to Faceoff's settings for this game, only while it is open. When you close it, the option is gone.
- It **records nothing**. It goes online only when you click **Check for updates** (then it asks GitHub for the newest version, and sends nothing about you) or **Install FFmpeg** (then winget downloads FFmpeg). The sound of your player is passed on and not kept.
- It **breaks no copy protection**. It takes the sound that your player sends to the speakers. If you use a streaming service, its terms still apply to you.

**Updating:** there will be no newer version. Change over to [NHL 27 Manager](https://github.com/mayorgergich/nhl27-franchise-manager); it copies your settings.

**Removing it:** close the window and delete what you downloaded. The settings are in `%APPDATA%\nhl27-music-manager` on Windows and in `~/.config/nhl27-music-manager` on Linux.
On Windows you can also delete `nhl27-music.json` in the Faceoff folder. If the Music Manager was not closed normally, open and close it once before you delete it, so that Faceoff's settings are as before.

## Tell us how it went

Please open an [issue at NHL 27 Manager](https://github.com/mayorgergich/nhl27-franchise-manager/issues). Helpful are:

- your system, the version of Faceoff, and the music player
- what you had chosen on the line, what you heard, and what the window said (a picture is fine)

Please do not send `songs.json` or `nhl27-music.json`. They are made from your copy of the game and contain the names of your folders.

## More

- [Guide](docs/GUIDE.md): every line, button and setting
- [How it works, for developers](docs/DEVELOPING.md)
- [Feature review](docs/FEATURE-REVIEW.md): what is confirmed in the game, what is only tested, and what is missing

The Music Manager is under the [MIT licence](LICENSE). The downloads also contain Python and Qt, which keep their own licences.
This is a fan project. It is not made or approved by EA, the NHL or Faceoff.
