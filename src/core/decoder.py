#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core.models import DecodeResult
from core.protocol_maps import (
    CHILL_HOT_WIND_CODE,
    FAN_BUCKET_NAME,
    FAN_CODE,
    FRAME_BITS,
    GENERATOR_CODE,
    GENERATOR_CODE_INV,
    H_SWING_CODE,
    MODE_CODE,
    V_SWING_CODE,
    V_SWING_SPECIAL_GROUP,
)

def _raw_timings_from_broadlink(packet_hex: str) -> list[int]:
    b = bytes.fromhex(packet_hex)
    n = b[2] + (b[3] << 8)
    return list(b[4 : 4 + n])


def _extract_frames_bits(packet_hex: str) -> list[list[int]]:
    raw = _raw_timings_from_broadlink(packet_hex)
    leaders = [i for i in range(len(raw) - 1) if raw[i] >= 80 and raw[i + 1] >= 30]
    frames: list[list[int]] = []
    for start in leaders:
        bits: list[int] = []
        i = start + 2
        while i + 1 < len(raw):
            mark, space = raw[i], raw[i + 1]
            if mark >= 80 and space >= 30:
                break
            if mark == 0 or space == 0:
                break
            bits.append(1 if space >= 22 else 0)
            i += 2
        if len(bits) >= FRAME_BITS:
            frames.append(bits[:FRAME_BITS])
    return frames


def _bits_to_bytes_lsb(bits: list[int]) -> list[int]:
    out: list[int] = []
    for i in range(0, FRAME_BITS, 8):
        chunk = bits[i : i + 8]
        value = 0
        for bit_index, bit in enumerate(chunk):
            value |= (bit & 1) << bit_index
        out.append(value)
    return out


def bytes_to_bits_lsb(data: list[int]) -> list[int]:
    out: list[int] = []
    for value in data:
        for bit_index in range(8):
            out.append((value >> bit_index) & 1)
    return out


def checksum(data_14: list[int]) -> int:
    return sum(data_14[:13]) & 0xFF


def decode_packet(packet_hex: str) -> DecodeResult:
    frames = _extract_frames_bits(packet_hex)
    if not frames:
        raise ValueError("No decodable IR frame found")
    if len(frames) == 1:
        frame1_bits = frames[0]
        frame2_bits = frames[0]
    else:
        frame1_bits = frames[0]
        frame2_bits = frames[-1]

    frame1 = _bits_to_bytes_lsb(frame1_bits)
    frame2 = _bits_to_bytes_lsb(frame2_bits)

    f1 = frame1
    f2 = frame2
    f = f2
    state: dict[str, Any] = {
        "power_on": bool(f[5] & 0x04),
        "mode_code": f[6] & 0x0F,
        "temp_c": 31 - f[7],
        "fan_code_raw": f[8],
        "fan_code": f[8] & 0x07,
        "fan_bucket_code": f[8] & 0x07,
        "v_swing_group_bits": f[8] & 0x38,
        "eco": bool(f[5] & 0x80),
        "led_display_on": not bool(f[5] & 0x40),
        "i_feel": bool(f[6] & 0x80),
        "turbo_mode": bool(f[6] & 0x40),
        "byte5": f[5],
        "byte6": f[6],
        "byte7": f[7],
        "byte8": f[8],
        "byte11": f[11],
        "byte12": f[12],
    }

    state["mode"] = next((k for k, v in MODE_CODE.items() if v == state["mode_code"]), "UNKNOWN")
    if state["turbo_mode"]:
        state["fan"] = "TURBO"
    else:
        state["fan"] = FAN_BUCKET_NAME.get(state["fan_bucket_code"], "UNKNOWN")

    command_raw = None
    is_command_frame = len(f1) == 14 and f1[3] == 0x02 and f1[5] == 0x40
    if is_command_frame:
        command_raw = f1[7]

    state["frame1_byte6"] = f1[6]
    state["frame1_byte7"] = f1[7]
    state["frame1_byte8"] = f1[8]
    state["command_code"] = command_raw
    state["v_swing_command"] = next((k for k, v in V_SWING_CODE.items() if v == command_raw), None)
    state["h_swing_command"] = next((k for k, v in H_SWING_CODE.items() if v == command_raw), None)
    generator_sig = f1[8] if is_command_frame and f1[7] == 0 and (f1[6] & 0x20) else None
    state["generator_signature_code"] = generator_sig
    state["generator_level_command"] = GENERATOR_CODE_INV.get(generator_sig)
    state["generator_level_ambiguous"] = generator_sig == 0x83
    state["chill_hot_wind_command"] = CHILL_HOT_WIND_CODE.get(f1[8]) if is_command_frame and f1[7] == 0 else None
    state["gentle_wind_command"] = bool(f1[6] & 0x10) if is_command_frame else False
    state["heat_8c_command"] = bool(f1[6] & 0x01) if is_command_frame else False
    state["gentle_wind_active"] = state["gentle_wind_command"]
    state["heat_8c_active"] = state["heat_8c_command"]

    return DecodeResult(
        frame1=frame1,
        frame2=frame2,
        checksum_ok=(checksum(frame2) == frame2[13]),
        state=state,
    )


def encode_frame2(state: dict[str, Any]) -> list[int]:
    frame = [35, 203, 38, 1, 0, 36, 3, 7, 0, 0, 0, 0, 128, 0]

    mode = str(state.get("mode", "COOL")).upper()
    if mode in MODE_CODE:
        frame[6] = (frame[6] & 0xF0) | MODE_CODE[mode]

    temp_c = int(state.get("temp_c", 24))
    temp_c = min(31, max(16, temp_c))
    frame[7] = 31 - temp_c

    fan = str(state.get("fan", "AUTO")).upper()
    frame[8] = FAN_CODE.get(fan, 0x00)

    if mode == "DRY":
        frame[8] = 0x02

    v_swing = state.get("v_swing")
    if v_swing is not None and str(v_swing).upper() in V_SWING_SPECIAL_GROUP:
        frame[8] |= 0x38

    power_on = bool(state.get("power_on", True))
    if power_on:
        frame[5] |= 0x04
    else:
        frame[5] &= ~0x04

    eco = bool(state.get("eco", False))
    if eco:
        frame[5] |= 0x80
    else:
        frame[5] &= ~0x80

    led_on = bool(state.get("led_display_on", True))
    if led_on:
        frame[5] &= ~0x40
    else:
        frame[5] |= 0x40

    i_feel = bool(state.get("i_feel", False))
    if i_feel:
        frame[6] |= 0x80
        frame[11] = 30
    else:
        frame[6] &= ~0x80
        frame[11] = 0

    turbo = bool(state.get("turbo_mode", False)) or fan == "TURBO"
    if turbo:
        frame[6] |= 0x40
        frame[8] = 0x05
    else:
        frame[6] &= ~0x40

    frame[13] = checksum(frame)
    return frame


def frame2_to_broadlink_packet(frame2: list[int], frame1: list[int] | None = None) -> bytes:
    if frame1 is None:
        frame1 = frame2
    bits1 = bytes_to_bits_lsb(frame1)
    bits2 = bytes_to_bits_lsb(frame2)

    def bitstream(bits: list[int]) -> list[int]:
        out = [98, 52]
        for bit in bits:
            out.append(15)
            out.append(35 if bit else 11)
        out.extend([15, 0])
        return out

    # Broadlink captures for this remote include a long inter-frame gap and
    # a final packet trailer (0x0D, 0x05). Without these, the indoor unit may
    # ignore synthesized commands even if frame bytes are otherwise valid.
    inter_frame_gap = [9, 201]
    payload = bitstream(bits1) + inter_frame_gap + bitstream(bits2) + [13, 5]
    prefix = bytes([0x26, 0x00, len(payload) & 0xFF, (len(payload) >> 8) & 0xFF])
    return prefix + bytes(payload)


def encode_command_frame1(command_code: int) -> list[int]:
    frame1 = [35, 203, 38, 2, 0, 64, 192, command_code & 0xFF, 131, 0, 0, 0, 0, 0]
    frame1[13] = checksum(frame1)
    return frame1


def command_frame1_from_state(state: dict[str, Any]) -> list[int] | None:
    v_swing = state.get("v_swing")
    if v_swing is not None:
        key = str(v_swing).upper()
        if key in V_SWING_CODE:
            return encode_command_frame1(V_SWING_CODE[key])

    h_swing = state.get("h_swing")
    if h_swing is not None:
        key = str(h_swing).upper()
        if key in H_SWING_CODE:
            return encode_command_frame1(H_SWING_CODE[key])

    generator = state.get("generator")
    gentle_wind = state.get("gentle_wind")
    heat_8c = state.get("heat_8c")
    if generator is not None or gentle_wind is not None or heat_8c is not None:
        frame1 = [35, 203, 38, 2, 0, 64, 32, 0, 131, 0, 0, 0, 0, 0]
        if generator is not None:
            g = str(generator).upper()
            frame1[8] = GENERATOR_CODE.get(g, frame1[8])
        if gentle_wind is not None and bool(gentle_wind):
            frame1[6] |= 0x10
        if heat_8c is not None and bool(heat_8c):
            frame1[6] |= 0x01
        frame1[13] = checksum(frame1)
        return frame1

    return None


def load_capture_index(path: str | Path) -> dict[str, dict[str, Any]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {row["label"]: row for row in data}


def encode_from_capture_label(path: str | Path, label: str) -> bytes:
    row = load_capture_index(path)[label]
    return bytes.fromhex(row["packet_hex"])
