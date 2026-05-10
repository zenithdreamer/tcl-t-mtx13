#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import broadlink

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.decoder import (
    command_frame1_from_state,
    decode_packet,
    encode_frame2,
    encode_from_capture_label,
    frame2_to_broadlink_packet,
    load_capture_index,
)


def parse_mac(mac: str | None) -> bytes:
    if not mac:
        return bytes(6)
    return bytes(int(x, 16) for x in mac.split(":"))


def connect(host: str, mac: bytes, devtype: int):
    d = broadlink.gendevice(devtype, (host, 80), mac)
    d.auth()
    return d


def main() -> int:
    p = argparse.ArgumentParser(description="Encode/send TCL T-MTX13 IR")
    p.add_argument("--captures", default="captures/tcl_t_mtx13_ir.json")
    p.add_argument("--label", default=None, help="Send exact captured label")
    p.add_argument("--mode", default="COOL")
    p.add_argument("--temp", type=int, default=24)
    p.add_argument("--fan", default="AUTO")
    p.add_argument("--power", choices=["on", "off"], default="on")
    p.add_argument("--eco", action="store_true")
    p.add_argument("--led-off", action="store_true")
    p.add_argument("--ifeel", action="store_true")
    p.add_argument("--turbo", action="store_true")
    p.add_argument("--v-swing", default=None)
    p.add_argument("--h-swing", default=None)
    p.add_argument("--generator", default=None, choices=["off", "l1", "l2", "l3"])
    p.add_argument("--gentle-wind", default=None, choices=["on", "off"])
    p.add_argument("--heat-8c", default=None, choices=["on", "off"])
    p.add_argument("--host", default=None)
    p.add_argument("--mac", default=None)
    p.add_argument("--devtype", type=lambda x: int(x, 0), default=0x5F36)
    args = p.parse_args()

    if args.label:
        packet = encode_from_capture_label(args.captures, args.label)
        print(f"Using exact capture label: {args.label}")
    else:
        state = {
            "mode": args.mode,
            "temp_c": args.temp,
            "fan": args.fan,
            "power_on": args.power == "on",
            "eco": args.eco,
            "led_display_on": not args.led_off,
            "i_feel": args.ifeel,
            "turbo_mode": args.turbo,
            "v_swing": args.v_swing,
            "h_swing": args.h_swing,
            "generator": args.generator,
            "gentle_wind": None if args.gentle_wind is None else (args.gentle_wind == "on"),
            "heat_8c": None if args.heat_8c is None else (args.heat_8c == "on"),
        }
        frame2 = encode_frame2(state)
        frame1 = command_frame1_from_state(state)
        packet = frame2_to_broadlink_packet(frame2, frame1=frame1)
        print("Encoded frame2:", frame2)
        if frame1 is not None:
            print("Encoded frame1 command:", frame1)

    dr = decode_packet(packet.hex())
    print("Decoded preview:", dr.state)
    print("Checksum OK:", dr.checksum_ok)

    if args.host:
        dev = connect(args.host, parse_mac(args.mac), args.devtype)
        dev.send_data(packet)
        print(f"Sent packet to {args.host}")
    else:
        out = Path("last_encoded_packet.hex")
        out.write_text(packet.hex() + "\n", encoding="utf-8")
        print(f"Wrote packet to {out}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
