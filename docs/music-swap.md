# How the game and the Music Manager talk

NHL 27 decodes every song through the console's audio decoder. The hook ([`hook/music.c`](../hook/music.c)) sits between the game and that decoder. It recognises a song by its
first compressed blocks and can put other sound in place of the decoded one. The game keeps deciding when music plays, how loud it is and when it fades.

The hook knows no songs, no playlists and no music sources. The Music Manager has them.

- The hook connects to `127.0.0.1:<port>` (27127, unless the settings say otherwise) and tries again about every 2 seconds. Either side can start first.
- Without the Music Manager, and for songs without a rule, the game's own music plays.
- The game's audio thread never waits for sound. If it is late, the game gets silence until it arrives.

## Connection

First both sides send 12 bytes: `NHLMUSIC` and the version as u32 (now 1). Then messages: u32 size, u8 type, payload. The size
counts type and payload, at most 4 MiB. All numbers are little endian u32 unless noted. Sound is 48 kHz, stereo, signed 16 bit.

## Music Manager to hook

| Type | Name | Payload |
|---|---|---|
| 1 | Table | Repeated: u64 hash, blocks, layer, song, total blocks. Replaces the old table |
| 2 | Rules | Repeated: song, action, cue. Replaces all rules. A song without a rule is left alone |
| 3 | Cue | cue, sound. Sound that is ready before the song begins, for a start without delay. Used once. No sound = delete |
| 4 | Sound | voice, sound. The next part for a running song |
| 5 | Replace | voice, sound. Like Sound, but what was sent before and not heard yet is dropped (it counts as played) |
| 6 | Popup | again (0 or 1), title, zero byte, artist, zero byte (UTF-8). Text for the game's song pop-up from now on. again: show it also when the game believes that its song is still the same. No title: the game's own text |
| 7 | Take | voice, action. Changes a song that runs already: 0 the game's own sound, 1 own sound, 2 silence |

- **hash**: FNV-1a (64 bit) over the first `blocks` compressed blocks of the song. Use the smallest number of blocks that no other song shares.
- **layer**: arena songs are several stereo streams that play together. Layer 0 is the main one. The others are silenced when the song is swapped.
- **total blocks**: the length of the song. The next block after it can be the first of a new song.
- **action**: 0 the game's own sound, 1 own sound, 2 silence.

## Hook to Music Manager

| Type | Name | Payload |
|---|---|---|
| 1 | Start | voice, song, layer, action, cue, blocks heard so far, total blocks, frames taken from the cue |
| 2 | Need | voice, frames. Asked for early, about one second is kept ready |
| 3 | End | voice, blocks played, own frames played, frames of silence because sound was late, milliseconds since the start |
| 4 | Facts | The match as the game sees it, each time something in it changes: 24 numbers (kind of game, started, review, scorer, both team ids, both scores, last scorer of each team, arena, arena for the sound, the player's man, the man they are locked to, id, team and number of the scorer, id and number of the player's man, five text sizes), then 8 texts of 32 bytes (both teams short and long, arena, last name of the scorer, last name of the player's man, first name of the scorer; 0.2.0 sends 7). Names come as a code of 4 bytes: FNV-1 of their UTF-8 letters. -1: not known. Not sent when the game's tables are not found |
| 5 | Moments | Up to 48 numbers about the match: period, clock, overtime, shootout, power play, goalie pulled, strength and more, in the order of `MOMENTS` in `manager/game_patch.py`. Sent when one of them changes. Clocks alone do not count as a change, they come along at least every 12th time. -1: not known |
| 6 | Happens | An event of the match on its way to the game's music: its number, then the first 8 words of what belongs to it. For example the line-up for a face-off, the puck drop, a whistle, a goal |

Start is sent for every song that the table names, also for songs that are left alone. `voice` is a new number for every start.

The game can pause a song instead of ending it: a stoppage song stays open while the puck is in play and goes on at the next whistle.
There is no message of its own for that. The Music Manager sees it by the missing Need, and can lay a new song ready with Replace.

## Limits of the hook

Its memory has a fixed size. What does not fit is left out, without a message.

| What | At most |
|---|---|
| Entries in the table, and rules | 3072 each |
| Cues that lie ready | 64 |
| Songs that run at the same time | 32 |
| Sound for one song or cue | 8 seconds |
| All waiting sound together | about 87 seconds |
| Title, artist | 255 bytes each |

## The song pop-up

The game shows title, artist and album cover seven seconds after a song began, once per song. Two small changes in the game's code let it take
title and artist from the Music Manager. The cover stays empty then, because the game's one belongs to another song. Without a text from the
Music Manager everything is as before. If the two places are not found in a version of the game, the patch leaves them out, and the pop-up keeps the game's text.
