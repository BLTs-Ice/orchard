# Apple Pencil

How the Apple Pencil reaches iOS, read from iOS 17.7.11 (21H461) for the
iPad 6 (J71b, iPad7,5), and what Orchard's kernel does with it. The Pencil
has two halves: its tip is sensed by the touchscreen, and its force,
pairing and setup go over Bluetooth (and USB while it is plugged into the
Lightning port).

## Tip: the touch controller

Boards with the float contact format (J71b, J172, J171a, J417 and the K1
iPad Pros) send Pencil contacts in their own report, beside the fingers.

- MultitouchSupport `mt_ProcessMultitouchFrame` switches on byte 0 of a
  report: 0x75, 0x76 and 0x77 go to `MTParse_V4PrecisePathAndImage`.
  0x76 holds finger contacts (up to 32, 48-byte records); **0x77 holds
  Pencil ("Firefly") contacts**, up to 2, 60-byte records, parsed by the
  same `MTParse_PrecisePathPayload` with its Firefly flag set, which ORs
  0x1000 into the contact flags. MultitouchHID's `isStylusContact` tests
  only that bit.
- Frame header (V4, as `apple_z2` already reads for 0x76): byte 2 header
  length, byte 3 version 4, u16 at 12 bit 1 = float format, byte 14 extra
  block length, u16 at 16 contact bytes, byte 22 contact count. Contacts
  start at header length + byte 14; record size = bytes / count.
- Contact record:

  | Offset | Type | Meaning |
  |---|---|---|
  | 0x00 | u8 | path id |
  | 0x01 | u8 | state: 1 start in range, 2 hover, 3 make touch, 4 touching, 5 break, 6 linger, 7 out of range |
  | 0x02 | u8 | identity, below |
  | 0x03 | s8 | hand id |
  | 0x04, 0x08 | f32 | X, Y in micrometres |
  | 0x0c, 0x10 | f32 | X, Y velocity |
  | 0x14, 0x18 | f32 | major, minor radius, micrometres |
  | 0x1c | f32 | angle; iOS uses it as the Pencil's azimuth |
  | 0x20 | f32 | total signal; the Pencil is in range while it is above 0 |
  | 0x24 | f32 | density |
  | 0x2c | u16 | flags: 0x1000 Pencil, 0x2000 Pencil estimated |
  | 0x2e | u16 | half float, the Pencil event's z |
  | 0x30 | u32 | Pencil only, meaning unknown |
  | 0x34, 0x38 | f32 | Pencil only: offset of the ring electrode from the tip; `MTParse_GenerateRingCentroids` places a second contact there. Very likely the source of tilt (inferred) |

- In a 0x77 record, identity 7 marks a contact whose timestamp is synced
  with Bluetooth (the ADT's `mt-bt-timestamp-sync` GPIO, shared with the
  touch node's `function-timestamp_sync`).
- The controller reports no tip force: iOS sends a fixed tip pressure of
  120 while the state is 3 or 4.
- The Pencil calibration (ADT `firefly-calibration`, syscfg `FfCl`) is one
  of the blobs uploaded at boot ([touch-calibration.md](touch-calibration.md));
  `apple_z2` already sends it. Nothing else in MultitouchSupport turns
  Pencil reports on.

## Palms

Byte 2 of every contact is its identity (MultitouchHID `MTParserPath`
predicates): 0 unidentified, 1-5 fingers (1 is the thumb), 6-11 palm
(6 and 7 palm heel), 12-14 edge (13 edge typing, 14 thumb along the edge).
`createDigitizerPathChildEvents` turns only fingers and the Pencil into
touch events; a finger that becomes a palm gets a cancel.

## Bluetooth and Lightning: ApplePencilDriver.kext

| Pencil | Bluetooth (vendor 0x004c) | Wired (vendor 0x05ac) |
|---|---|---|
| 1st generation | 0x0222 | 0x0312 |
| 2nd generation | 0x014c | |
| USB-C ("2.5") | 0x01e2 | 0x0421 |
| Pro | 0x0452 | |

- Device management: usage page 0xff00, usage 0x0b, wired and wireless.
- Force (`AppleEmbeddedBluetoothForce`): usage page 0xff00, usage 0x11,
  over Bluetooth.
- The driver reads a "FireflyDescriptor" from the Pencil and sends it
  "FireflyMessage"s (state, host ready, stim mode, sync mode, stim config,
  scan plan). The userspace relay, the HID plugin `fireflyManager`, is on
  the root file system and has not been read. Whether the Pencil drives its
  tip signal without this setup is unknown.
- Plugged into Lightning, the Pencil is a USB device, so pairing through
  the port needs it in host mode; Orchard runs it as a gadget for serial
  and SSH.

## In Orchard's kernel

OrchardLinux/linux#467 (`apple_z2`): report 0x77 becomes a pen device
("<touchscreen name> Pen": position, hover, tip contact, no pressure)
beside the touchscreen, on every board with the float format; palm and
edge identities are reported as `MT_TOOL_PALM`, which libinput ignores.
The first 0x77 report logs the interface it came on.

## Open, needs a Pencil

1. That 0x77 frames arrive, on which interface, and their record size.
2. Whether Bluetooth pairing alone is enough, or the stim and scan-plan
   setup is needed first.
3. The identities the J71b firmware sends for the Pencil and a resting palm.
4. Tilt from the ring offset (0x34, 0x38), and the meaning of 0x30 and 0x2e.
5. Force: the format of the vendor reports on usage 0x11.
