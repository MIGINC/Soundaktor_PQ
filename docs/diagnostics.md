# Diagnostics and flashing

The Soundaktor answers diagnostics on address **A9**: requests on `0x71C`, responses on `0x786`, functional requests on
`0x700`. The patches do not change this.

The sound does not need diagnostics or coding. You need diagnostics only to read faults and to flash.

## Through the OBD port: route A9 in the gateway

The stock PQ gateway (J533) drops `0x71C` and `0x786`, so a tester on the OBD port gets no answer from A9.
[J533_PQ](https://github.com/MIGINC/J533_PQ) adds these routes to your own gateway flash file (SGO). Use its route file
`soundaktor-a9`:

```
python j533_patcher.py route 7N0907530BR_1708.sgo @routes/soundaktor-a9.routes
```

Flash the new SGO onto the gateway (address 19), then connect to the Soundaktor by address. The gateway installation
list does not contain A9, so an auto-scan does not show the module. In VCDS, type **A9** in the address field. In
ODIS or other testers, select address A9 directly.

J533_PQ version 1 supports the gateway `7N0 907 530` with software 1708. The `soundaktor-a9` routes were tested on a
bench gateway (1708, flashed with ODIS), not yet in a car. Read its README before you flash a gateway.
Adding A9 to the gateway installation list also works, but it is not described here.

## Without gateway routing

- Flash the module on the bench: power, ground and the tester on the module's CAN bus.
- Connect the tester directly to the A-CAN bus in the car.
