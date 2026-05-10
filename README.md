# TCL T-MTX13 IR Reverse Engineering

This repo captures, decodes, and re-encodes TCL T-MTX13 A/C IR packets using a Broadlink blaster.

## Packet Structure

Broadlink learned packet (`0x26 0x00 ...`) wraps a timing stream.

| Section  | Meaning                             |
| -------- | ----------------------------------- |
| byte0    | `0x26` IR packet type               |
| byte1    | `0x00`                              |
| byte2..3 | little-endian timing payload length |
| byte4..  | timing bytes                        |

Timing stream contains two IR frames (leader + 112 bits each).

- Leader is approximately `98,52` timing units.
- Bit decode rule used by decoder: space `>= 22` => `1`, otherwise `0`.
- Bit order inside a byte is LSB-first.

## Two-Frame Model

Each packet decodes into two 14-byte frames:

- `frame1`: command/context layer (button intent + several feature context bits)
- `frame2`: core steady-state HVAC layer (mode/temp/fan/power and main flags)

This is important: several features are primarily represented in `frame1`, not as dedicated `frame2` fields.

## Frame2 (Core State) Mapping

| Byte  | Meaning               | Notes                                        |
| ----- | --------------------- | -------------------------------------------- |
| 0..2  | headers               | usually `0x23 0xCB 0x26`                     |
| 3     | variant               | usually `0x01` for state frame               |
| 4     | reserved              | usually `0x00`                               |
| 5     | power/eco/led bits    | power `0x04`, eco `0x80`, led-off `0x40`     |
| 6     | mode + turbo + i_feel | low nibble mode, turbo `0x40`, i_feel `0x80` |
| 7     | temperature code      | `temp_c = 31 - byte7`                        |
| 8     | bitfield              | fan bucket + V-swing group bits              |
| 9..10 | reserved              | usually `0x00`                               |
| 11    | feature field         | used by i_feel captures                      |
| 12    | group field           | grouped-state behavior                       |
| 13    | checksum              | `sum(byte0..byte12) & 0xFF`                  |

### Mode codes (`frame2[6] & 0x0F`)

- COOL=`0x03`, HEAT=`0x01`, DRY=`0x02`, FAN=`0x07`, AUTO=`0x08`

### Byte8 bitfield

- `fan_bucket_code = byte8 & 0x07`
- `v_swing_group_bits = byte8 & 0x38`

Fan bucket values:

- `0x00` AUTO
- `0x02` MUTE/LOW
- `0x03` MID_LOW/MID
- `0x05` MID_HIGH/HIGH/TURBO-bucket

Turbo is distinguished by `frame2[6]` turbo bit (`0x40`), not by unique bucket value.

Composite examples:

- AUTO + V-swing special-group => `0x38`
- LOW + V-swing special-group => `0x3A`
- MID + V-swing special-group => `0x3B`
- HIGH + V-swing special-group => `0x3D`

## Frame1 (Command/Context) Mapping

Command-like frame pattern:

- `frame1[3] == 0x02`
- `frame1[5] == 0x40`

### Swing command codes (`frame1[7]`)

V swing:

- `1..5` => `0x01..0x05`
- `SWING_TOP_ONLY` => `0x06`
- `SWING_BOTTOM_ONLY` => `0x07`
- `SWING_AUTO` => `0x08`

H swing:

- `1..5` => `0x10,0x20,0x30,0x40,0x50`
- `LEFT_ONLY` => `0x60`
- `MID_ONLY` => `0x70`
- `RIGHT_ONLY` => `0x80`
- `SWING_AUTO` => `0x90`
- `SWING_INWARD_TO_CENTER` => `0xA0`

### Generator signature (`frame1[8]`, with `frame1[7]==0x00`)

- OFF=`0x83`, L1=`0x93`, L2=`0xA3`, L3=`0xB3`

Note: OFF signature can overlap with baseline OFF command contexts; non-OFF levels are strongly distinctive.

### Gentle wind status (`frame1[6]`)

- bit `0x10` clear => OFF
- bit `0x10` set => ON

### Heat 8C status (`frame1[6]`)

- bit `0x01` clear => OFF
- bit `0x01` set => ON

### CHILL/HOT wind signature (`frame1[8]`, with `frame1[7]==0x00`)

- OFF=`0x83`
- CHILL_WIND=`0x87`
- HOT_WIND=`0x8B`

## Protocol Notes

### CHILL/HOT button

Single physical button on the remote. The A/C interprets the same IR code
differently based on current operating mode:

| A/C mode when pressed | Effect                                                       |
| --------------------- | ------------------------------------------------------------ |
| COOL                  | Sends CHILL_WIND (`frame1[8]=0x87`); A/C accepts and uses it |
| HEAT                  | Sends HOT_WIND (`frame1[8]=0x8B`); A/C accepts and uses it   |
| DRY / FAN / AUTO      | A/C ignores; no state change                                 |

The button only functions meaningfully in COOL and HEAT modes.

### Feature persistence

GENERATOR, GENTLE_WIND, and HEAT_8C are carried **exclusively in frame1**
as command-context signals. None of them have dedicated persistent markers
in frame2.

### Fan label disambiguation

Frame2 fan buckets group MUTE/LOW, MID_LOW/MID, MID_HIGH/HIGH together.
When a frame1 command frame is present, the exact fan label can be
recovered from frame1 command context bytes (frame1[5]/frame1[6]).
Without a command frame, only the bucket name is available.
