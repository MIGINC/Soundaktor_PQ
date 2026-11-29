# Other sounds

The sound is in the dataset (`DB_02DATA`, 57,344 bytes), and the profile patch is in the app (`DB_01DATA`). The
two are independent. Any Gen 2 `907 159` dataset runs behind the up! app, so you can put a different sound into a
patched file and keep the profile switch.

## Where to get sounds and tools

- [jilleb/mqb-soundaktor](https://github.com/jilleb/mqb-soundaktor): ODX files for many cars (Audi, VW, Seat, Skoda,
  Porsche), an [010 Editor](https://www.sweetscape.com/010editor/) template that shows the dataset fields, and a
  010 script that exports the dataset and corrects its checksums. The wiki describes the fields.
- [NumberOneBot/mqb-soundaktor](https://github.com/NumberOneBot/mqb-soundaktor): `odx2bin.js` and `bin2odx.js`
  (Node.js) split an ODX into its blocks and build it again with the correct checksums. It also has more datasets,
  for example sounds from the exhaust actuator (`907 160`).

Neither repo has a one-step "swap the sound" tool. You take `DB_02DATA` (in some files `FD_2DATA`) from the donor
ODX, put it into your patched file in place of `DB_02DATA`, and correct the ODX block checksum. The app block must
stay the patched one.

## Conditions for the donor dataset

- **Format version 1.** Dataset byte `0x03` must be `01`. The up! app checks it and plays no sound with another
  value. The Skoda `5E0` datasets have `02` and do not work.
- **Size `0xE000`** (Gen 2). Gen 2.5 datasets (`0x18000`) must first be converted. The NumberOneBot fork has
  converted examples.
- **A `Car` row that fits your car.** The app compares each row (offset `0x90`, 8 rows of 32 bytes) with the engine
  code from `Motor_2` and the VIN from `Ident`. Use a row with engine code `?` (`0x3F`), a VIN of all `?`, and byte 31
  bit 7 clear (when bit 7 is set, the engine code must match exactly). The "UNLOCKED" files of jilleb have such
  rows. If no row fits, the module stays silent.
- **Correct checksums.** The u16 sum of the dataset (word at `0x00`) must make the total 0, or the app plays no
  sound. The tools above correct it.

## The profiles with another sound

The donor's `Car` row selects the map for each profile: byte 20 is the map at start-up, and bytes 22, 23 and 24
are the maps for Comfort, Normal and Sport (`255` = do not change). With `pq-dcc` these bytes are used as in the
donor car. Many MQB datasets already have different maps for each profile.

The `-3profile` change is part of the up! dataset. It is lost when you replace the dataset.

## Later

A tool to swap the sound with the same checks as `odx_patcher.py`, and a catalogue of tested sounds, can come later.
