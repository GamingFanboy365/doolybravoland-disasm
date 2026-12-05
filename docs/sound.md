# Sound driver

All of it is in the fixed bank. Names refer to `annotations/`.

## Music

`SoundUpdate` runs in every NMI.

- `sound_state` = 0 makes `SoundStartSong` reset the driver and set it to 1;
  `$FF` keeps the APU silent (`SilenceApu`). Code elsewhere starts a song by
  storing `song_id` and then 0 to `sound_state`.
- Music channels 0-2 (pulse 1, pulse 2, triangle) are always stepped.
  Channel 3 (noise registers) is stepped only for song 8.
- `SongHeaders` points, per song, at four 2-byte stream pointers, one per
  channel. Songs 0-7 belong to stage sets 0-7 and their data is in that set's
  bank, so the NMI reads it while the stage bank is mapped. Song 8's data is in
  bank 1, and songs 9-12 are in the fixed bank. Songs 10 and 12 use the same
  header.
- `SongTempo` gives the number of frames per tick.

Songs seen being started in the code:

| Song | Started by |
|---|---|
| 0-7 | stage start, from the stage set |
| 8 | bank 1 (`$A780`, `$B4AC`) |
| 9 | `StageClearFrameDone` |
| 10 | `$EF47` |
| 11 | `GameOver` |
| 12 | `WorldMap` |

### Note format

Two bytes per note:

1. `LLLL IIII`: `L` = length in ticks, `I` = instrument. The instrument
   indexes this channel's table in `MusicVolumeTables` (written to the
   channel's first register) and in `MusicSweepTables` (written to its second).
   A whole byte of 0 ends the song. The driver then goes back to
   `sound_state` 0, so the song starts again from the top, and
   `song_loop_count` goes up by one.
2. `xOOO PPPP`: `P` indexes `NotePeriods` (13 periods, entry 0 is 0), and the
   period is halved `O`-1 times. The result goes to the channel's period
   registers with the length-counter field set to 1.

## Sound effects

Three slots (`sfx_active`, `sfx_id`, `sfx_started`), all played on the noise
channel. Code starts one by setting `sfx_slot`, the slot's `sfx_id` and then
its `sfx_active` (e.g. `$D195`, `$D229`, `$DBC6`).

`UpdateSoundEffects` runs from the main loop, not the NMI. It calls
`StepSoundEffect` three times, but each call uses `sfx_slot`, not the loop
counter, so only the most recently started slot advances, by three steps per
pass.

Each step is two bytes, ended by a 0:

1. low nibble: index into `SfxVolume` (to `$400C`) and `SfxReg400D` (to
   `$400D`, a register the APU does not use).
2. `xOOO PPPP` as for music, using `NotePeriods`, but the routine treats the
   two period bytes the other way round, and writes the results to `$400E`
   and `$400F`. On the noise channel only the low four bits of the `$400E`
   value (plus bit 7) mean anything.

## Songs

Header word 0 drives pulse 1, word 1 pulse 2 and word 2 the triangle.
`SoundUpdate` reads word 3 (the noise channel) only for song 8; every other
song's word 3 points at a lone end byte.

| Song | Bank | Header | Started by |
|---|---|---|---|
| 0-7 | stage bank of the set (1-8) | `Song0Header`-`Song7Header` | `StartStage` (song = stage set) |
| 8 | 1 | `Song8Header` | the intro and the ending (bank 1) |
| 9 | F | `Song9Header` | `StageClearFrameDone` |
| 10 | F | `Song10Header` | `StartSong0A`, from every stage's event start |
| 11 | F | `Song11Header` | `GameOver` |
| 12 | F | `Song10Header` (shared) | `WorldMap` |

Songs 10 and 12 share one header and all their streams; `SongTempo` gives 10
a tempo of 3 and 12 a tempo of 6. `SongTempo` has 14 entries for 13 songs.

Things to know when changing the music:

- When channel 0 reaches its end byte, the other channels are still stepped
  in the same frame, and each one that also ends there bumps
  `song_loop_count` again, so it grows by 2 or 3 per loop. Its only reader
  tests for non-zero.
- Song 6's triangle stream is one tick longer than its pulse streams, and
  song 8's noise stream is 32 ticks longer than the others, so the end of
  each is never heard. Song 6's noise pointer is the triangle stream's own
  end byte.

## Sound effects in use

Only three of the ten `SfxStreams` entries are ever started: 0 (attack,
`HandleButtons`), 1 (jump, `HandleButtons`) and 3 (object defeated,
`ObjectDefeated`). Effects 2 and 4-7 are complete streams that no code
starts. Entries 8 and 9 point at `$F790`, which is the path pointer table
used by bank 6, not sound data.
