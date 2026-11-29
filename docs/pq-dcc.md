# `pq-dcc`: the driving profile from `Lenkhilfe_2`

This patch needs `FL_1S0907159___0003` with the up! app. It was tested in a car (Passat B7, module on the A-CAN). It
changes 13 bytes in `DB_01DATA`. The `-3profile` recipe contains the same change.

## What the up! app reads

The up! app receives these messages. A PQ46 drivetrain bus (Passat, logged at 100 Hz) sends all of them except
`Charisma_01`:

| Message | ID | On PQ46 A-CAN | Used for |
|---|---|---|---|
| `Bremse_1` | `0x1A0` | Yes, 100 Hz | Vehicle speed |
| `Motor_1` | `0x280` | Yes, 100 Hz | Rpm and torque (load) |
| `Motor_2` | `0x288` | Yes, 50 Hz | Engine code. The up! `Car` table has a wildcard row, so every engine code is accepted |
| `Getriebe_1` | `0x440` | Yes, 100 Hz | Gear. Only for profile changes |
| `Systeminfo_1` | `0x5D0` | Yes, 10 Hz | Vehicle type |
| `Ident` | `0x5D2` | Yes, 5 Hz | VIN |
| `Diagnose_1` | `0x7D0` | Yes, 1 Hz | |
| `Charisma_01` | `0x385` | **No** | Driving profile |

Without `Charisma_01`, the app uses the `Default` map of the dataset and sets no fault. The sound plays, but the drive
mode button has no effect.

## The change

`Charisma_01` byte 2 bits 0–2 and `Lenkhilfe_2` (`LH2_Sta_Charisma`, `0x3D2`, byte 1 bits 5–7) use the same coding:
0 = no profile, 1 = Comfort, 2 = Normal, 3 = Sport. So the patch changes only the ID and the bit position. The app
selects the map for the profile from the dataset's `Car` row (bytes 22, 23 and 24 for Comfort, Normal and Sport).

The block offset is the address minus `0x19000`, the load address of the app.

| Block offset | Address | Old → new | |
|---|---|---|---|
| `0x0E8A` | `0x19E8A` | `14 0E` → `48 0F` | RX mailbox 24 acceptance ID: `0x385` → `0x3D2`. The minimum DLC (3) fits the DLC of `Lenkhilfe_2` (7) |
| `0x46D6` | `0x1D6D6` | `4A` → `49` | Profile getter: read RX buffer byte 1, not byte 2 |
| `0x46DC` | `0x1D6DC` | `D0 86 07 00` → `D8 82 9D 82` | `andi 7` → `shl 24; shr 29` (bits 5–7) |
| `0xCF88` | `0x25F88` | `4A` → `49` | RX change detection: buffer byte 1, not byte 2 |
| `0xCF90` | `0x25F90` | `02` → `01` | RX change detection: mailbox byte 1, not byte 2 |
| `0xCF94` | `0x25F94` | `07 00` → `E0 00` | `andi 7` → `andi 0xE0` |
| `0xCF98` | `0x25F98` | `07` → `E0` | `andi 7` → `andi 0xE0` |
| `0x26FC0` | `0x3FFC0` | `FF FF` → `47 02` | Checksum correction |

## Checksums

The app checks its own code while it runs. It adds the low 16-bit halfword of each 32-bit word from `0x19000` to
`0x3FFDC`, and the sum must be 0. If it is not 0, the app sets a checksum fault (DTC for the internal checksum) and
plays no sound. The patch writes a correction value into an erased word at `0x3FFC0`. The block trailer at
`0x3FFCE`–`0x3FFDF` does not change.

The bootloader's start check reads only the halfword at `0x3FFDC`, which does not change. The ODX block checksum
(`CRC32_ADLATUS`) of `DB_01DATA` becomes `0CA30255`.

## Test

- Emulator (the real app and bootloader on a V850ES/Fx3 model, fed with a Passat A-CAN log): the profile follows the
  DCC button (Sport → Comfort in the log). The image flashed with the ODX through UDS is byte-identical to the
  expected image.
- Car: Passat B7, module on the A-CAN, flashed with the ODX. The profiles switch with the drive mode button.
