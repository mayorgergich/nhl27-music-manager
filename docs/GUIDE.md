# Guide to the Music Manager

Download and first start are in the [README](../README.md).

- [The window](#the-window)
- [Two kinds of lines](#two-kinds-of-lines)
- [Music from your player or browser](#music-from-your-player-or-browser)
- [Your own files](#your-own-files)
- [Teams and home arenas](#teams-and-home-arenas)
- [Volume and mixing](#volume-and-mixing)
- [The song browser](#the-song-browser)
- [Starting the game](#starting-the-game)
- [Recipes](#recipes)
- [Good to know](#good-to-know)
- [If the music is not right](#if-the-music-is-not-right)

## The window

- **On the left:** "All teams", and below it the teams of every league in the game. A click on a league opens it. "Find a team" searches all of them. "3 own" behind a team means three settings of its own.
- **On the right:** one line for each moment, in the order of an evening: before the game, during play, goals, after, more.
- **A click on the text of a line** opens the rest of its settings: another file, start time, shuffle, how often. On a line with the game's music it opens the [song browser](#the-song-browser).
- **My player everywhere** sets all music lines to the player. **Game music** sets every line back; teams keep their own settings. **Undo** takes either back, until you change something else.
- **At the bottom left:** your version, and **Check for updates**. If there is a newer one, the button becomes "Get" with its number and opens the download page.

## Two kinds of lines

**Music lines** are for longer music: menus, team intro, whistles, big moments, penalties, intermission, win, loss, Creation Zone songs and the scenes.

| Choice | What you hear |
|---|---|
| Game music | the game's own songs |
| Music player | whatever your music player or browser plays |
| File | one file, always the same |
| Folder | a folder, or a playlist file (m3u, m3u8, pls) |
| Silence | nothing |

**Event lines** are for short moments: goal horn, goal song, goal against, organ, Cup win, anthem, X-Factor and HUT.
They take a **file**, a **folder** of files, silence, or the game's own sound. The music player is not offered here, because it cannot start at the
exact moment of a goal. A file at an event is heard once.

**A goal horn** sounds on top of the music that is running, your own horn as well as the game's. Your music gets a little quieter for as long as the horn sounds.

**Before a face-off** your song gets quieter for a second and a half, and it is silent when the puck is dropped. It does not play while the puck is in play.

The usual file types work, for example mp3, flac, ogg, opus, m4a, wav and wma. You can also drag a file or a folder onto a line.

## Music from your player or browser

> On Windows this part is **experimental, not yet tried on a real Windows PC**. What follows was seen on Linux.

- **Start the music before the game.** "Player: automatic" takes the player that is playing. If you have several, pick one at the top right.
- **The player is paused and started for you**, together with the game's music. You need not touch it.
- **You hear it in the game, not beside it.** While the game runs, the player's sound goes into the game instead of your speakers. After the game the player is
  paused and back on its usual output.
- **Pause it yourself**, and the game's own music comes back with the next song. Press play in the player to get yours back.
- **Your song changes only when the game starts a song.** In the menus your music simply goes on. In a match every whistle gets a new song.
- **A match begins with a new song.** If your player was on in the menus, its song fades out. Then it can be quiet for up to about 2 seconds, until the player has the next one.
  That one song goes on until the puck is dropped, and the first whistle after that has the next song.
- **"New each time"** decides that for each line. Click on the text of the line to find it. Lit: a new song each time. Not lit: the song goes on where it was.
- **The player needs a "next" button** for new songs. If your player or web page has none, its song just goes on.
- **With a browser, all of its sound goes into the game**, also a video in another tab. Close what you do not want to hear.
- Leave the volume inside the player at normal. The Music Manager makes quiet music louder, but only up to a limit.

The game's song pop-up shows the title and artist of your song, without a cover.

Tried in the game on Linux: Cider, and Helium (a browser built on Chromium). Other players should work if your desktop's media keys can control them.
If you use a streaming service, check its terms: they still apply to you.

## Your own files

- **Listen** plays your file on your speakers, from its start time on.
- **File** has a start time: click on the name of the file, write `0:42`, and it always begins there. That is handy for the chorus of a goal song.
- **Folder** plays a folder in the order of the file names, and a playlist file in its own order. Turn on **Shuffle**, or it begins with the same song each time you start the game.
- Loud and quiet files are brought to the same loudness.
- Title and artist come from the tags in the file. Without tags the file name is used, best as `Artist - Title.mp3`.
- Web addresses and missing files in a playlist file are left out. A yellow "!" says how many.

## Teams and home arenas

![The lines of one team](images/team.png)

Pick a team on the left to give it its own goal song, horn, whistles and more. Each line there begins with "Default": it plays what is set under All teams. "Shared by all teams" means that the game picks from the same songs in every arena. Each arena has one goal horn of its own.

- **A team's settings count in its home arena.** If your team plays away, the settings of the home team count.
- The game tells which arena it is when the match loads. The button "Arena: ..." shows which one it is.
- If a version of the game does not tell, the team's intro does. Then clubs without an intro of their own use the settings for all teams.
- **My pro's goal** is under "All teams": the song for a goal by your own player in Be a Pro, in every arena. It plays where the game plays a goal song.
- The game plays a TV tune before the intro, when the teams are first shown. The song of **Team intro** begins there and goes on in the intro. A setting for **Broadcast** counts for the tune instead.
- The game also blows the horn just before the intro: a team's own horn sounds there too.

## Goal songs for single players

Click on **Players** on the left, type a name and choose the file. The song plays when this player scores, in every arena, if the game plays a goal song at that moment.

- It comes before the song of the team. **My pro's goal** comes before both.
- The player is known by first and last name, so the song stays after a trade. Two players with the same full name share it.
- Somebody who is not in the list, such as a rookie of your franchise: type first and last name as the game writes them, and press Enter.
- "Game sound" keeps the game's own goal song for this player, also where the team has one of yours.

## Volume and mixing

- Every line with something of yours has a volume from 10 to 150 %. It works at once, also in the middle of a song. **Double-click the slider** to go back to 100 %.
- At 100 % your music is as loud as the game's in the menus. In the arena it is somewhat louder, so that it comes through.
- Your music goes in before the game mixes its sound, so the music volume in the game's own settings should count as well.
- **Always, Every 2nd, Every 3rd** and so on mixes your music with the game's. "Every 3rd" means two songs of the game, then one of yours.

## The song browser

![The songs of one line](images/songs.png)

Click on the number of songs in a line to see them all. On a line with music of your own, click on its text first. The arrow lets you listen, the tick switches a song on or off, and the search field helps with long lists.
If the line plays a folder of yours, you can change between "My files" and "Game".

The game picks its songs itself and does not know that you switched one off. When it picks that song, this happens:

- **Horns, anthem, Be a Pro scenes, TV highlights, broadcast, Cup win, X-Factor and HUT:** silence, because no other song fits there.
- **All other lines:** you hear another song of the same line instead.
- **All songs of a line are off:** silence.

A song that is off in your own folder is simply left out. If you switch off all of them, the game's own music plays.

About half of the game's songs have a title. The others have a name like "Whistle 5". Listen to find out which one it is.

## Starting the game

- **The game folder** is the one with the folders `Data` and `Patch` in it. If it is the wrong one, or files are missing, the line at the top says what is wrong. Packed copies (`ampr_zstd` files) work too. Nothing is unpacked to your disk.
- **Own music** is the main switch. It counts from the next start of the game. When it is off, the game plays its own music, as if the Music Manager were not there.
- **…** beside the start button chooses another Faceoff folder.
- **Linux:** "Start NHL 27" starts Faceoff's emulator with the settings of Faceoff's own start script (`nhl27.env` and your `my.env`, for example `SCREEN=2560x1440`).
  The messages of the game go to `play_log.txt` in the Faceoff folder. If you start the game with Faceoff's script instead, there is no own music.
- **Windows:** you can also open Faceoff yourself, as long as the Music Manager is open before you press **Play NHL 27**. After a change of the switch, wait a second or two before you press it.
- **Online play (Windows):** turn "Own music" off first. Faceoff takes only one patch file for each start, so the two do not work together. Own music was only used offline so far.
- **After an update of the game** the list of songs is made again by itself, and the patch file too. If the new version does not fit, the window says so. Then turn "Own music" off to play.

## Recipes

**My streaming playlist at every whistle.** Turn on shuffle in your player and start the playlist. Set *Whistles* to "Music player". Then start the game.
Set *Big moments*, *Home penalty* and *Away penalty* the same way if you like.

**My music everywhere.** Click on **My player everywhere**.

**My own horn for my team.** Pick your team on the left. Set *Goal horn* to "File" and choose the file. Set *Goal song* to the song that should follow, with a start time.

**No more songs I dislike.** Click on the number of songs in the line, listen, and take away the tick.

**A quiet arena.** Set *Whistles*, *Big moments* and *Organ* to "Silence".

**A little of both.** Set *Whistles* to a folder with your favourites, turn on "Shuffle" and choose "Every 3rd".

## Good to know

- **A song lasts at most as long as the game's own.** The game's whistle songs run 11 to 87 seconds, but play often stops them earlier. Home goal songs run 29 to 98 seconds,
  horns 2 to 50 seconds (more than half of them under 7), organ pieces about 3. A longer file is cut off there.
- **A new song from a player takes about two seconds.** At most whistles you do not notice, because it is fetched while the puck is in play. When the game starts one song right after another, there can be a short silence.
- **Most intermission songs belong to the line *Whistles*.** The game uses 19 of its 23 intermission songs at whistles too. Set both lines if you want the same everywhere.
- **The menus have two sorts of music.** Set both *Menu songs* and *Menu theme*.
- A song that already runs when the Music Manager starts stays the game's own. Yours comes with the next one.
- It cannot yet play a song just for the goals of your own Be a Pro player.

## If the music is not right

| What you see or hear | What to do |
|---|---|
| A yellow "!" on a line | Hold the mouse over it to read the reason, for example "no playable file" |
| The game's own music, although you chose the player | Is the player open, and did you pause it? Start a song in it and wait for the next song of the game |
| The game's own music everywhere, and the dot is grey | The game was started without the Music Manager. See [Starting the game](#starting-the-game) |
| The wrong player is used | Choose yours at the top right instead of "automatic" |
| The same song at every whistle | The player or web page has no "next" button, or it repeats one song |
| Your team's settings do nothing | Are you playing at home? The button must say "Arena:" and your team |
| Your horn is missing before the match | It comes from the second match in that arena on |
| No music at all | Look at the music volume in the game's settings, and for "Silence" in the window |
| The player is silent after the game | It is paused. Press play |
