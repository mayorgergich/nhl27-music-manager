# Music Manager for NHL 27, version 0.3.9 (test version)

**New in 0.3.9: softer endings**

- **Your goal songs no longer end abruptly.** They get quieter before the face-off and are silent when the puck is dropped. The same goes for whistles, penalties and the intro.
- **None of your music while the puck is in play.** It used to be heard for a moment when the game started a song right at the puck drop.
- **The intro song stays louder under the arena's horn.** It used to become much quieter there, which sounded as if the announcer muted it. Now it goes down only a little.
- Want to choose the fades yourself, or other music for power plays, tying goals and more? That is in [NHL 27 Manager](https://github.com/mayorgergich/nhl27-franchise-manager) from 0.11.0 on. It takes over your settings the first time you open its music page.

**What has been tried:** two full matches of the computer against itself on Linux, with test sounds from files. They were played with NHL 27 Manager 0.11.0, which has the same sound part. **Not in a match yet:** overtime and shootout. The silence for a song that starts right at the puck drop came after those matches and has only passed its tests. Nothing of this has been tried on a real Windows PC.

**Since 0.3.8: the intro song no longer starts over when the game freezes**

- If the game stood still for a few seconds during a team's intro, a song from an audio file could start again from its beginning. Now it goes on.
- Found in a real match on Linux. The fix passes its tests with a simulated freeze. A real match on Linux played fine with it, but did not freeze for that long.

**Since 0.3.7: your Team intro song starts with the opening tune**

- The game plays a TV tune before a team's intro, when the teams are first shown. Your song used to wait for the intro, often about 13 seconds. Now it starts with the tune and goes on in the intro, also from an audio file and for a single team.
- If you set **Broadcast**, that still counts for the opening tune. For one song all the way through, set Broadcast back to the game's own.
- Heard in a real match on Linux, with an audio file as the intro, also for a single team. Not yet tried on Windows.

**Since 0.3.6: every NHL team is always in the list**

- If you changed the game with another mod or tool, some NHL teams could be missing from the list. Now all 32 are there, and what you had set for them still counts.
- A sound that another mod replaced is marked **Changed by another mod**. The Music Manager doesn't know that sound, so it may be heard whatever you choose there.
- Goal horns keep their numbers when another mod replaced one of them.
- The list of songs is read again the first time, which takes a few seconds.
- Tested with a changed copy of the game's data, not in a running game.

**Since 0.3.5: FFmpeg with one click**

- Your own songs and goal horns need FFmpeg. When it is missing, the window now has a button **Install FFmpeg** (Windows). Windows' own installer (winget) downloads it in the background, and your songs are ready without a restart.
- Linux: the button copies the command for your system, for example for Ubuntu, Fedora, Arch and openSUSE.
- FFmpeg is free software by other people (GPL 3). It is downloaded only after your click, and it is not part of our download.
- **Tested with a stand-in for winget, not yet on a real Windows PC.** If you use the button, please [tell us how it went](https://github.com/mayorgergich/nhl27-music-manager/issues). When it does not work, the window says so and opens the download page.

**Since 0.3.4: packed games work.** Choose the folder with the `ampr_zstd` files as it is, nothing has to be unpacked. A player with a packed copy has confirmed it.

**Since 0.3.3: it says what is wrong with the game folder,** for example missing files, an archive that is not unpacked, or the folder of Faceoff. The folder to choose is the one with the folders `Data` and `Patch` in it.

**Since 0.3.2: Check for updates.** At the bottom left of the window. It asks GitHub only when you click, and sends nothing about you. Your settings stay when you change to a newer version.

**Since 0.3.1: clearer team pages.** A team's goal horn line says "The arena's own horn", no longer the number of horns in the whole game. Songs that every arena uses are marked "Shared by all teams", and "As all teams" is now "Default".

**New in 0.3.0: goal songs for single players**

- Click on **Players** on the left, type a name and choose a file. The song plays when this player scores, in every arena, if the game plays a goal song at that moment.
- 8,348 players to choose from, read from your own copy of the game. Somebody who is not in the list can be typed in.
- It goes by first and last name, so the song stays after a trade. Two players with the same full name share it.
- My pro's goal comes first, then the player's song, then the one of the team.

**What has been tried**

- **Not tried in the game yet:** goal songs for single players, My pro's goal, and music for teams outside the NHL. They pass their tests without the game. In real matches the game named the scorers in time and their last names were recognised, but **nobody has heard such a song yet**. First names, and players that were made up in the game, have not been seen in a real match.
- **Please tell us how it went**, also when it worked: who scored, what you had set, and what you heard. [Open an issue](https://github.com/mayorgergich/nhl27-music-manager/issues).
- **Windows:** still only tested under Wine. **Music from a player is experimental, not yet tried on a real Windows PC.** [What to try](https://github.com/mayorgergich/nhl27-music-manager/blob/main/docs/WINDOWS-PLAYER.md#what-to-try-on-a-real-windows-pc)

The teams of all leagues and the new window came with [0.2.0](https://github.com/mayorgergich/nhl27-music-manager/releases/tag/v0.2.0).

It works with the normal [Faceoff](https://github.com/MatusRiedl/nhl27-pc-faceoff) and NHL 27 version 01.003.001. No file of the game is changed, and there is no music in the download.

## Download

- **Windows 10 or 11:** `NHL27-Music-Manager-0.3.9-windows.zip`. Unpack it and open `NHL 27 Music Manager.exe`. It is not signed, so Windows may ask first: **More info**, then **Run anyway**.
- **Linux:** `NHL27-Music-Manager-0.3.9-linux-x86_64.AppImage`. Allow it to run as a program, then double-click it.

For your own files you also need FFmpeg: the window has a button for it.

**Coming from an older version?** Close the old one and open the new one. Your settings stay. From 0.2.0 or older it reads the game's folder once more for the players, which takes a few seconds.

## Good to know

- Leave the window open while you play. If you close it, the game's own music comes back.
- Turn "Own music" off before you play online with Faceoff.
- Not in the list: teams you made yourself, and the teams of HUT, World of CHEL, 3 on 3 and Pro-Am.
- After an update of the game it may say "This version of NHL 27 is not supported yet". Then turn "Own music" off to play, and look for a newer version.
