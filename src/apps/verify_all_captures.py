#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

from core.decoder import decode_packet, frame2_to_broadlink_packet


CAPTURES_PATH = REPO_ROOT / "captures" / "tcl_t_mtx13_ir.json"


def _hex(data: bytes) -> str:
    return data.hex()


def main() -> None:
    captures = json.loads(CAPTURES_PATH.read_text(encoding="utf-8"))
    total = len(captures)

    print("=== TCL T-MTX13 Capture Verification ===")
    print(f"repo_root={REPO_ROOT}")
    print(f"captures_path={CAPTURES_PATH}")
    print(f"total_captures={total}")
    print()

    passed = 0
    failed = 0

    for i, row in enumerate(captures, 1):
        label = row["label"]
        packet_hex = row["packet_hex"]
        captured_packet = bytes.fromhex(packet_hex)

        print(f"[{i:03d}/{total:03d}] label={label}")
        print(f"  capture.len={len(captured_packet)}")
        print(f"  capture.hdr={_hex(captured_packet[:4])}")
        print(f"  capture.tail={_hex(captured_packet[-8:])}")

        try:
            decoded = decode_packet(packet_hex)
            synthesized = frame2_to_broadlink_packet(decoded.frame2, frame1=decoded.frame1)
            round_trip = decode_packet(synthesized.hex())

            synth_payload_len = synthesized[2] + (synthesized[3] << 8)
            synth_payload = synthesized[4:]

            checks: list[tuple[str, bool, str]] = [
                ("prefix_2600", synthesized[0:2] == bytes([0x26, 0x00]), _hex(synthesized[0:2])),
                ("trailer_0d05", synthesized[-2:] == bytes([0x0D, 0x05]), _hex(synthesized[-2:])),
                ("payload_len_consistent", synth_payload_len == len(synthesized) - 4, f"declared={synth_payload_len},actual={len(synthesized)-4}"),
                ("packet_len_464", len(synthesized) == 464, str(len(synthesized))),
                ("inter_frame_gap_09c9", synth_payload[228:230] == bytes([9, 201]), _hex(synth_payload[228:230])),
                ("rt_frame1", round_trip.frame1 == decoded.frame1, "ok" if round_trip.frame1 == decoded.frame1 else "mismatch"),
                ("rt_frame2", round_trip.frame2 == decoded.frame2, "ok" if round_trip.frame2 == decoded.frame2 else "mismatch"),
                ("rt_checksum_ok", bool(round_trip.checksum_ok), str(round_trip.checksum_ok)),
            ]

            all_ok = all(ok for _, ok, _ in checks)
            print(f"  synth.len={len(synthesized)}")
            print(f"  synth.hdr={_hex(synthesized[:4])}")
            print(f"  synth.tail={_hex(synthesized[-8:])}")
            print(f"  frame1={decoded.frame1}")
            print(f"  frame2={decoded.frame2}")
            print("  checks:")
            for name, ok, detail in checks:
                status = "PASS" if ok else "FAIL"
                print(f"    - {name}: {status} ({detail})")

            if all_ok:
                passed += 1
                print("  result=PASS")
            else:
                failed += 1
                print("  result=FAIL")
            print()
        except Exception as exc:
            failed += 1
            print(f"  exception={exc}")
            print("  result=FAIL")
            print()

    print("=== Verification Summary ===")
    print(f"passed={passed}")
    print(f"failed={failed}")
    print(f"total={total}")

    if failed:
        raise SystemExit(1)

    print("all_capture_checks=PASS")


if __name__ == "__main__":
    main()
