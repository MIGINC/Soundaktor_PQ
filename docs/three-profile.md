# `-3profile`: a sound level for each driving profile

These recipes contain `pq-dcc` and also change the dataset (`DB_02DATA`, 53 bytes). `pq-dcc-3profile` was tested
in a car (Passat B7, A-CAN).

## Why

With `pq-dcc` alone, the profile changes, but all profiles sound the same. The up! dataset fills only map 0, and
each `Car` row selects map 0 for Normal and Sport and "no change" (`0xFF`) for Comfort.

## The change

| Dataset offset | Field | Change |
|---|---|---|
| `0x190`–`0x5BB` | Voice tables of maps 1 and 2: order (pitch), phase, gain, delay, load, rpm and speed curve selection, waveform | Copy of map 0 |
| `0x612`, `0x614` | Output clip of maps 1 and 2 | Copy of map 0 |
| `0x622` | Map gain of map 1 (Comfort) | 0 (silent) |
| `0x624` | Map gain of map 2 (Sport) | Same as map 0 (88, where 128 = 1.0) |
| `0x90` + 32 × row + 22…24 | `Car` rows 0–7: Comfort, Normal, Sport | `1, 0, 2` |
| `0x00` | Dataset sum | Corrected |

`Car` byte 20 (`Default`) stays 0. At start-up, and when the car sends "no profile", the module plays the Normal
sound.

Sport has the same level as Normal, so it sounds the same as the original file. A louder Sport is possible (map gain
above 88), but the up! sound already reaches full scale at high load above approximately 4000 rpm. There a louder
Sport clips more and gets only a little louder.

The change is the same for both accepted input files. Only the rpm axis differs, so each has its own IPS file and
hash. ODX block checksums of `DB_02DATA`: `721B88D6` (PQMOD, 600–5500 rpm) and `4B806066` (500–8150 rpm).

## Test

- Emulator, Passat A-CAN log: Comfort is silent within 1 s of the switch. Sport is within ±0.5 dB of the original
  file, with the same spectrum. No fault.
- Car: Passat B7, A-CAN. Comfort is silent, and Normal and Sport play.
