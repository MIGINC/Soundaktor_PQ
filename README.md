# Soundaktor_PQ

**More engine sound for your PQ car.** Most PQ35 and PQ46 cars (Golf 5 and 6, Passat B6 and B7, Scirocco, Tiguan
and more) never got a factory sound actuator. Now you can fit one: a Gen 2 Soundaktor with the **up! GTI** firmware
plays engine sound on a PQ drivetrain CAN, and with these patches it also follows your drive mode button. Sport and
Normal keep the full sound, and Comfort can be silent for the quiet drive home. Tested in a Passat B7.

I drive a VR6, so I don't need it myself. Here it is for the community.

## What this is

Tested firmware patches that let the VW Group sound actuator (Soundaktor, part number `907 159`) with the up! GTI
firmware run in other PQ cars and follow the car's drive mode. A small tool applies them to **your own** ODX
flash file and checks each step. The patches do these things:

- The module takes the driving profile (Comfort, Normal, Sport) from `Lenkhilfe_2`. PQ cars with DCC or a drive
  mode button send this message. The up! firmware expects `Charisma_01`, which PQ35 and PQ46 cars do not send.
- Optionally, each profile gets its own sound level: Comfort is silent, and Normal and Sport keep the stock sound.

The companion repo **[J533_PQ](https://github.com/MIGINC/J533_PQ)** patches the PQ gateway so that a tester on the
OBD port can reach the module.

This repo contains no VW files. You supply the ODX. The tool refuses a file that is not one of the exact files
that the patches were made from.

## Terms

- **Soundaktor, SAK, A9**: the sound actuator. It plays engine sound through a speaker or a structure-borne exciter.
  Its diagnostic address is A9 ("Struct. Borne Sound", J869).
- **Gen 2**: the Soundaktor hardware generation with the V850 microcontroller, for example `4H0 907 159 A`. The
  up! GTI firmware runs on this hardware.
- **App**: the application firmware in the module (ODX block `DB_01DATA`). The bootloader is not changed.
- **Dataset**: the sound data (ODX block `DB_02DATA`): the sound maps, the gain curves against rpm, load and speed,
  and the `Car` table that selects a map for each driving profile.
- **PQ, MQB, NSF**: VW Group platforms. PQ35 and PQ46 are, for example, the Golf 5 and 6 and the Passat B6 and B7.
  NSF is the up!.
- **A-CAN**: the drivetrain CAN bus (Antriebs-CAN), 500 kbit/s.
- **DCC**: adaptive dampers. On PQ cars the DCC button sets the driving profile in `Lenkhilfe_2` (`0x3D2`).
- **ODX**: the VW flash file for one part number and software version.
- **IPS**: a simple, standard format for binary patches.

## Why

The up! GTI app (SW `1S0 907 159` 0003) uses a PQ-style CAN matrix. On a PQ46 drivetrain bus it gets everything
it needs to make sound: `Motor_1`, `Motor_2`, `Bremse_1`, `Systeminfo_1` and `Ident`. Only `Charisma_01` (`0x385`) is
missing. Without it, the module stays on one sound and ignores the drive mode button. No fault is set.

PQ cars send the same profile coding in `Lenkhilfe_2` (`0x3D2`). The `pq-dcc` patch makes the app read it there. The
up! dataset uses one sound for all profiles, so `-3profile` gives each profile its own level. Details:
[`docs/pq-dcc.md`](docs/pq-dcc.md), [`docs/three-profile.md`](docs/three-profile.md).

## The ODX you need

The recipes fit `FL_1S0907159___0003`, the file with the **up! app**. Two community versions of this file are
accepted. Both are in the [NumberOneBot fork](https://github.com/NumberOneBot/mqb-soundaktor) at commit
[`3a39f38`](https://github.com/NumberOneBot/mqb-soundaktor/tree/3a39f380bde372ecc674c817731059535191e255):

| File in the fork | Also known as | Rpm axis of the sound |
|---|---|---|
| `firmwares/FL_1S0907159___0003.MODIFIED.odx` | `FL_1S0907159___0003.PQMOD.odx` | 600–5500 rpm |
| `firmwares/FL_1S0907159___0003.DIESEL_5500.odx` | | 500–8150 rpm (the names are swapped) |

The rpm axis is the only difference between the two. Use the 500–8150 file for an engine that revs past 5500 rpm.

> **CAUTION:** THE 1S0 FILES IN THE CURRENT VERSION OF THE FORK (`FL_1S0907159___0003_UNLOCKED.odx` AND
> `diesel_600-5500rpm/FL_1S0907159___0003_DIESEL_1_5500.odx`) CONTAIN AN **MQB** APP, NOT THE up! APP. THE TOOL REFUSES
> THEM, AND THEY DO NOT WORK ON PQ. USE THE FILES FROM COMMIT `3a39f38`.

## Recipes

| Recipe | What it does | Tested |
|---|---|---|
| `pq-dcc` | Profile from `Lenkhilfe_2` | In a car (Passat B7, A-CAN) |
| `pq-dcc-3profile` | `pq-dcc`, and Comfort silent, Normal and Sport stock | In a car (Passat B7, A-CAN) |

The module stays on diagnostic address A9. See [`docs/diagnostics.md`](docs/diagnostics.md) for how to reach it.

Each recipe changes a small number of bytes and corrects the app's own checksum, so its self-test still passes.

## Usage

The tool needs Python 3.8 or newer. You do not need to install other packages.

```
python odx_patcher.py list
python odx_patcher.py check FL_1S0907159___0003.PQMOD.odx
python odx_patcher.py apply FL_1S0907159___0003.PQMOD.odx pq-dcc-3profile
```

`apply` writes `FL_1S0907159___0003.PQMOD_PQ_DCC_3P.odx` in the folder of the input file. Use `-o <file>` to write it
to a different file. The tool does these steps:

1. It reads the flash ID from the ODX. If the file is for a different part or version, it stops.
2. It calculates a SHA-256 hash of each firmware block. If a block is not one of the known originals, it stops.
   The hash covers only the data, so line endings and the text format have no effect.
3. It applies the recipe's IPS patch to each block.
4. It compares the result with the output hash of the tested file.
5. It writes the new ODX. Only the data and the checksum (`CRC32_ADLATUS`) of the patched blocks change.

> **CAUTION:** KEEP YOUR ORIGINAL ODX. IF YOU FLASH IT AGAIN, THE MODULE GOES BACK TO THE ORIGINAL FIRMWARE.

Flash the new file as you flash a usual ODX for the A9 module (see [`docs/diagnostics.md`](docs/diagnostics.md)).

## Installation in the car

The module must be on the **drivetrain CAN (A-CAN)**. It reads engine, brake and vehicle data there. The patched file
was tested on a Passat B7 with the module on the A-CAN.

You do not need to code anything for the sound.

To reach the module with a tester through the OBD port, the gateway must route A9. The stock PQ gateway does not.
[J533_PQ](https://github.com/MIGINC/J533_PQ) adds the routes (route file `soundaktor-a9`, tested on a bench gateway
with software 1708, not yet in a car). Then type the address **A9** in VCDS to connect, because an auto-scan does not
show the module. Without routing, flash the module on the bench. See [`docs/diagnostics.md`](docs/diagnostics.md).

## Other sounds

The patch for the profile is in the app. Any Gen 2 `907 159` dataset runs behind the up! app, so you can put a
different sound into the patched file. See [`docs/sounds.md`](docs/sounds.md) for the tools and the limits. If you
change the dataset, the `-3profile` levels are lost, but the profile switch stays.

A tool to swap the sound and a catalogue of sounds can come later.

## Not supported

- `.frf` containers, and compressed or encrypted blocks. The tool shows a message and stops.
- Other Soundaktor apps (MQB, Audi) and other versions of the 1S0 file.

## Disclaimer

These patches are research. There is no warranty, and you flash at your own risk. A defective flash can make the
module unusable until you flash it again. Make sure that the result is legal in your country. This project has no
connection with Volkswagen AG.

## Credits

The dataset layout and the community files come from [jilleb/mqb-soundaktor](https://github.com/jilleb/mqb-soundaktor)
and the [NumberOneBot fork](https://github.com/NumberOneBot/mqb-soundaktor).

## License

MIT, see [LICENSE](LICENSE). Contributions, logs and corrections are welcome. Open an issue.
