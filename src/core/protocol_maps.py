from __future__ import annotations

FRAME_BITS = 112

MODE_CODE = {
    "COOL": 0x03,
    "HEAT": 0x01,
    "DRY": 0x02,
    "FAN": 0x07,
    "AUTO": 0x08,
}

FAN_CODE = {
    "AUTO": 0x00,
    "MUTE": 0x02,
    "LOW": 0x02,
    "MID_LOW": 0x03,
    "MID": 0x03,
    "MID_HIGH": 0x05,
    "HIGH": 0x05,
    "TURBO": 0x05,
}

FAN_BUCKET_NAME = {
    0x00: "AUTO",
    0x02: "MUTE_OR_LOW",
    0x03: "MID_LOW_OR_MID",
    0x05: "MID_HIGH_OR_HIGH",
}

V_SWING_SPECIAL_GROUP = {
    "SWING_BOTTOM_ONLY",
    "SWING_TOP_ONLY",
    "SWING_AUTO",
}

V_SWING_CODE = {
    "1": 0x01,
    "2": 0x02,
    "3": 0x03,
    "4": 0x04,
    "5": 0x05,
    "SWING_TOP_ONLY": 0x06,
    "SWING_BOTTOM_ONLY": 0x07,
    "SWING_AUTO": 0x08,
}

H_SWING_CODE = {
    "1": 0x10,
    "2": 0x20,
    "3": 0x30,
    "4": 0x40,
    "5": 0x50,
    "LEFT_ONLY": 0x60,
    "MID_ONLY": 0x70,
    "RIGHT_ONLY": 0x80,
    "SWING_AUTO": 0x90,
    "SWING_INWARD_TO_CENTER": 0xA0,
}

GENERATOR_CODE = {
    "OFF": 0x83,
    "L1": 0x93,
    "L2": 0xA3,
    "L3": 0xB3,
}

GENERATOR_CODE_INV = {value: key for key, value in GENERATOR_CODE.items()}

CHILL_HOT_WIND_CODE = {
    0x83: "OFF",
    0x87: "CHILL_WIND",
    0x8B: "HOT_WIND",
}
