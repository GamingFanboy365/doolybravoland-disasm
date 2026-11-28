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
