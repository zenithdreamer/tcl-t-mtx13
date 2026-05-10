#!/usr/bin/env python3
"""
Capture IR packets from a Broadlink IR blaster (RM4/RM mini/RM pro family).

Reverse-engineering an A/C remote protocol:
put the device in learning mode, press a remote button, and save the raw
captured packets to disk for later decoding and analysis.
"""

from __future__ import annotations

import argparse
import base64
import json
import socket
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import broadlink


@dataclass
class CaptureResult:
    label: str
    state_key: str
    state_value: str
    packet_hex: str
    packet_base64: str
    packet_len: int
    timestamp_utc: str
    note: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Capture IR codes from a Broadlink device and store them as JSON."
    )
    parser.add_argument(
        "--host",
        default="192.168.0.3",
        help="Broadlink device IP address (default: 192.168.0.3)",
    )
    parser.add_argument(
        "--mac",
        default=None,
        help="Optional MAC address as AA:BB:CC:DD:EE:FF (recommended for reliability)",
    )
    parser.add_argument(
        "--devtype",
        type=lambda x: int(x, 0),
        default=0x5F36,
        help="Broadlink device type as int/hex (default: 0x5F36 for RM4 mini)",
    )
    parser.add_argument(
        "--output",
        default="captures/tcl_t_mtx13_ir.json",
        help="Output JSON file (default: captures/tcl_t_mtx13_ir.json)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="Seconds to wait for each learned packet (default: 30)",
    )
    parser.add_argument(
        "--poll-interval",
        type=float,
        default=1.0,
        help="Seconds between checks while waiting for learned code (default: 1.0)",
    )
    parser.add_argument(
        "--mode",
        choices=["auto"],
        default="auto",
        help=argparse.SUPPRESS,
    )
    return parser.parse_args()


def parse_mac(mac_str: str | None) -> bytes:
    if not mac_str:
        return bytes(6)

    parts = mac_str.split(":")
    if len(parts) != 6:
        raise ValueError("MAC must be in format AA:BB:CC:DD:EE:FF")
    return bytes(int(part, 16) for part in parts)


def connect_device(host: str, mac: bytes, devtype: int) -> Any:
    device = broadlink.gendevice(devtype, (host, 80), mac)
    device.auth()
    return device


def wait_for_packet(device: Any, timeout: float, poll_interval: float) -> bytes:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            packet = device.check_data()
        except Exception:
            packet = None

        if packet:
            return bytes(packet)

        time.sleep(poll_interval)

    raise TimeoutError("No IR packet received before timeout")


def ensure_output_file(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text("[]\n", encoding="utf-8")


def load_existing(path: Path) -> list[dict[str, Any]]:
    try:
        content = path.read_text(encoding="utf-8").strip()
        if not content:
            return []
        data = json.loads(content)
        if isinstance(data, list):
            return data
    except Exception:
        pass
    return []


def append_capture(path: Path, item: CaptureResult) -> None:
    existing = load_existing(path)
    existing = [row for row in existing if row.get("label") != item.label]
    existing.append(
        {
            "label": item.label,
            "state_key": item.state_key,
            "state_value": item.state_value,
            "timestamp_utc": item.timestamp_utc,
            "packet_len": item.packet_len,
            "packet_hex": item.packet_hex,
            "packet_base64": item.packet_base64,
            "note": item.note,
        }
    )
    path.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")


def capture_once(
    device: Any,
    state_key: str,
    state_value: str,
    timeout: float,
    poll_interval: float,
    note: str = "",
) -> CaptureResult:
    label = f"{state_key}_{state_value}" if state_value else state_key
    print(f"\n[{label}] Entering learning mode...")
    device.enter_learning()
    print("Point remote at Broadlink and press the button now.")
    packet = wait_for_packet(device, timeout=timeout, poll_interval=poll_interval)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return CaptureResult(
        label=label,
        state_key=state_key,
        state_value=state_value,
        packet_hex=packet.hex(),
        packet_base64=base64.b64encode(packet).decode("ascii"),
        packet_len=len(packet),
        timestamp_utc=now,
        note=note,
    )


def ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    value = input(f"{prompt}{suffix} > ").strip()
    return value if value else default


def ask_yn(prompt: str, default_yes: bool = True) -> bool:
    default = "Y/n" if default_yes else "y/N"
    raw = input(f"{prompt} ({default}) > ").strip().lower()
    if not raw:
        return default_yes
    return raw in {"y", "yes"}


def capture_and_store(
    device: Any,
    output: Path,
    timeout: float,
    poll_interval: float,
    state_key: str,
    state_value: str,
    note: str = "",
) -> bool:
    try:
        result = capture_once(
            device,
            state_key,
            state_value,
            timeout,
            poll_interval,
            note=note,
        )
        append_capture(output, result)
        print(f"Captured '{result.label}' ({result.packet_len} bytes) and saved to {output}")
        return True
    except TimeoutError as exc:
        print(f"Timeout: {exc}")
    except KeyboardInterrupt:
        print("\nInterrupted while waiting for packet.")
    except Exception as exc:
        print(f"Capture failed: {exc}")
    return False


def auto_loop(device: Any, output: Path, timeout: float, poll_interval: float) -> int:
    print("\nAuto capture session started.")
    print("I will guide you step-by-step. Before each capture, set remote state exactly as instructed.")
    print("Tip: keep A/C indoor unit out of range if you do not want to trigger it.")

    baseline_mode = "COOL"
    baseline_temp = "24"
    baseline_fan = "AUTO"
    baseline_v_swing = "OFF"
    baseline_h_swing = "OFF"
    baseline_eco = "OFF"
    baseline_gentle_wind = "OFF"
    baseline_i_feel = "OFF"
    baseline_turbo_mode = "OFF"
    baseline_generator = "OFF"
    baseline_led_display = "ON"
    baseline_chill_hot_wind = "OFF"
    baseline_heat_8c = "OFF"

    print("\nBaseline state used for guided capture:")
    print(
        "MODE=COOL, TEMP=24, FAN=AUTO, V_SWING=OFF, H_SWING=OFF, ECO=OFF, "
        "GENTLE_WIND=OFF, I_FEEL=OFF, TURBO_MODE=OFF, GENERATOR=OFF, "
        "LED_DISPLAY=ON, CHILL_HOT_WIND=OFF, HEAT_8C=OFF"
    )
    if not ask_yn("Set remote to this baseline now and continue", True):
        print("Please set the remote to baseline and run again.")
        return 0

    mode_values = ["COOL", "HEAT", "DRY", "FAN", "AUTO"]
    fan_values = ["AUTO", "MUTE", "LOW", "MID_LOW", "MID", "MID_HIGH", "HIGH", "TURBO"]
    v_swing_values = ["1", "2", "3", "4", "5", "SWING_BOTTOM_ONLY", "SWING_TOP_ONLY", "SWING_AUTO"]
    h_swing_values = ["1", "2", "3", "4", "5", "LEFT_ONLY", "MID_ONLY", "RIGHT_ONLY", "SWING_INWARD_TO_CENTER", "SWING_AUTO"]
    eco_values = ["OFF", "ON"]
    gentle_wind_values = ["OFF", "ON"]
    i_feel_values = ["OFF", "ON"]
    turbo_mode_values = ["OFF", "ON"]
    generator_values = ["OFF", "L1", "L2", "L3"]
    led_display_values = ["ON", "OFF"]
    chill_hot_wind_values = ["OFF", "CHILL_WIND", "HOT_WIND"]
    heat_8c_values = ["OFF", "ON"]
    temp_min = 16
    temp_max = 31

    print("\nCapture set: using full default matrix from script (no per-feature prompts).")

    recapture_suggestions = [
        "CHILL_HOT_WIND_OFF",
        "CHILL_HOT_WIND_CHILL_WIND",
        "CHILL_HOT_WIND_HOT_WIND",
    ]

    recapture_labels: set[str] = set()
    if ask_yn("Do you want recapture mode", False):
        suggestion_str = ",".join(recapture_suggestions)
        print("Recapture labels suggestion (highest priority remaining investigation):")
        print(suggestion_str)
        recapture_raw = ask("Paste labels to recapture (comma-separated)", suggestion_str)
        recapture_labels = {
            item.strip().upper().replace(" ", "_")
            for item in recapture_raw.split(",")
            if item.strip()
        }

    existing_labels = {
        str(row.get("label", "")).upper()
        for row in load_existing(output)
        if isinstance(row, dict)
    }

    steps: list[tuple[str, str, str]] = []
    steps.append(("POWER", "ON", f"Set state to MODE={baseline_mode}, TEMP={baseline_temp}, FAN={baseline_fan}, V_SWING={baseline_v_swing}, H_SWING={baseline_h_swing}, ECO={baseline_eco}, GENTLE_WIND={baseline_gentle_wind}, I_FEEL={baseline_i_feel}, TURBO_MODE={baseline_turbo_mode}, GENERATOR={baseline_generator}, LED_DISPLAY={baseline_led_display}, CHILL_HOT_WIND={baseline_chill_hot_wind}, HEAT_8C={baseline_heat_8c}; then press POWER to turn ON"))
    steps.append(("POWER", "OFF", f"From same state, press POWER to turn OFF"))

    for mode in mode_values:
        steps.append(("MODE", mode, f"Power ON. Set TEMP={baseline_temp}, FAN={baseline_fan}, V_SWING={baseline_v_swing}, H_SWING={baseline_h_swing}, ECO={baseline_eco}, GENTLE_WIND={baseline_gentle_wind}, I_FEEL={baseline_i_feel}, TURBO_MODE={baseline_turbo_mode}, GENERATOR={baseline_generator}, LED_DISPLAY={baseline_led_display}, CHILL_HOT_WIND={baseline_chill_hot_wind}, HEAT_8C={baseline_heat_8c}. Change MODE to {mode}"))
    for temp in range(min(temp_min, temp_max), max(temp_min, temp_max) + 1):
        t = str(temp)
        steps.append(("TEMP", t, f"Power ON. Set MODE={baseline_mode}, FAN={baseline_fan}, V_SWING={baseline_v_swing}, H_SWING={baseline_h_swing}, ECO={baseline_eco}, GENTLE_WIND={baseline_gentle_wind}, I_FEEL={baseline_i_feel}, TURBO_MODE={baseline_turbo_mode}, GENERATOR={baseline_generator}, LED_DISPLAY={baseline_led_display}, CHILL_HOT_WIND={baseline_chill_hot_wind}, HEAT_8C={baseline_heat_8c}. Set TEMP to {t}"))
    for fan in fan_values:
        steps.append(("FAN", fan, f"Power ON. Set MODE={baseline_mode}, TEMP={baseline_temp}, V_SWING={baseline_v_swing}, H_SWING={baseline_h_swing}, ECO={baseline_eco}, GENTLE_WIND={baseline_gentle_wind}, I_FEEL={baseline_i_feel}, TURBO_MODE={baseline_turbo_mode}, GENERATOR={baseline_generator}, LED_DISPLAY={baseline_led_display}, CHILL_HOT_WIND={baseline_chill_hot_wind}, HEAT_8C={baseline_heat_8c}. Set FAN to {fan}"))
    for v_swing in v_swing_values:
        steps.append(("V_SWING", v_swing, f"Power ON. Set MODE={baseline_mode}, TEMP={baseline_temp}, FAN={baseline_fan}, H_SWING={baseline_h_swing}, ECO={baseline_eco}, GENTLE_WIND={baseline_gentle_wind}, I_FEEL={baseline_i_feel}, TURBO_MODE={baseline_turbo_mode}, GENERATOR={baseline_generator}, LED_DISPLAY={baseline_led_display}, CHILL_HOT_WIND={baseline_chill_hot_wind}, HEAT_8C={baseline_heat_8c}. Set V_SWING to {v_swing}"))
    for h_swing in h_swing_values:
        steps.append(("H_SWING", h_swing, f"Power ON. Set MODE={baseline_mode}, TEMP={baseline_temp}, FAN={baseline_fan}, V_SWING={baseline_v_swing}, ECO={baseline_eco}, GENTLE_WIND={baseline_gentle_wind}, I_FEEL={baseline_i_feel}, TURBO_MODE={baseline_turbo_mode}, GENERATOR={baseline_generator}, LED_DISPLAY={baseline_led_display}, CHILL_HOT_WIND={baseline_chill_hot_wind}, HEAT_8C={baseline_heat_8c}. Set H_SWING to {h_swing}"))
    for eco in eco_values:
        steps.append(("ECO", eco, f"Power ON. Set MODE={baseline_mode}, TEMP={baseline_temp}, FAN={baseline_fan}, V_SWING={baseline_v_swing}, H_SWING={baseline_h_swing}, GENTLE_WIND={baseline_gentle_wind}, I_FEEL={baseline_i_feel}, TURBO_MODE={baseline_turbo_mode}, GENERATOR={baseline_generator}, LED_DISPLAY={baseline_led_display}, CHILL_HOT_WIND={baseline_chill_hot_wind}, HEAT_8C={baseline_heat_8c}. Set ECO to {eco}"))
    for gentle_wind in gentle_wind_values:
        steps.append(("GENTLE_WIND", gentle_wind, f"Power ON. Set MODE={baseline_mode}, TEMP={baseline_temp}, FAN={baseline_fan}, V_SWING={baseline_v_swing}, H_SWING={baseline_h_swing}, ECO={baseline_eco}, I_FEEL={baseline_i_feel}, TURBO_MODE={baseline_turbo_mode}, GENERATOR={baseline_generator}, LED_DISPLAY={baseline_led_display}, CHILL_HOT_WIND={baseline_chill_hot_wind}, HEAT_8C={baseline_heat_8c}. Set GENTLE_WIND to {gentle_wind}"))
    for i_feel in i_feel_values:
        steps.append(("I_FEEL", i_feel, f"Power ON. Set MODE={baseline_mode}, TEMP={baseline_temp}, FAN={baseline_fan}, V_SWING={baseline_v_swing}, H_SWING={baseline_h_swing}, ECO={baseline_eco}, GENTLE_WIND={baseline_gentle_wind}, TURBO_MODE={baseline_turbo_mode}, GENERATOR={baseline_generator}, LED_DISPLAY={baseline_led_display}, CHILL_HOT_WIND={baseline_chill_hot_wind}, HEAT_8C={baseline_heat_8c}. Set I_FEEL to {i_feel}"))
    for turbo_mode in turbo_mode_values:
        steps.append(("TURBO_MODE", turbo_mode, f"Power ON. Set MODE={baseline_mode}, TEMP={baseline_temp}, FAN={baseline_fan}, V_SWING={baseline_v_swing}, H_SWING={baseline_h_swing}, ECO={baseline_eco}, GENTLE_WIND={baseline_gentle_wind}, I_FEEL={baseline_i_feel}, GENERATOR={baseline_generator}, LED_DISPLAY={baseline_led_display}, CHILL_HOT_WIND={baseline_chill_hot_wind}, HEAT_8C={baseline_heat_8c}. Set TURBO_MODE to {turbo_mode}"))
    for generator in generator_values:
        steps.append(("GENERATOR", generator, f"Power ON. Set MODE={baseline_mode}, TEMP={baseline_temp}, FAN={baseline_fan}, V_SWING={baseline_v_swing}, H_SWING={baseline_h_swing}, ECO={baseline_eco}, GENTLE_WIND={baseline_gentle_wind}, I_FEEL={baseline_i_feel}, TURBO_MODE={baseline_turbo_mode}, LED_DISPLAY={baseline_led_display}, CHILL_HOT_WIND={baseline_chill_hot_wind}, HEAT_8C={baseline_heat_8c}. Set GENERATOR to {generator}"))
    for led_display in led_display_values:
        steps.append(("LED_DISPLAY", led_display, f"Power ON. Set MODE={baseline_mode}, TEMP={baseline_temp}, FAN={baseline_fan}, V_SWING={baseline_v_swing}, H_SWING={baseline_h_swing}, ECO={baseline_eco}, GENTLE_WIND={baseline_gentle_wind}, I_FEEL={baseline_i_feel}, TURBO_MODE={baseline_turbo_mode}, GENERATOR={baseline_generator}, CHILL_HOT_WIND={baseline_chill_hot_wind}, HEAT_8C={baseline_heat_8c}. Set LED_DISPLAY to {led_display}"))
    for chill_hot_wind in chill_hot_wind_values:
        steps.append(("CHILL_HOT_WIND", chill_hot_wind, f"Power ON. Set MODE={baseline_mode}, TEMP={baseline_temp}, FAN={baseline_fan}, V_SWING={baseline_v_swing}, H_SWING={baseline_h_swing}, ECO={baseline_eco}, GENTLE_WIND={baseline_gentle_wind}, I_FEEL={baseline_i_feel}, TURBO_MODE={baseline_turbo_mode}, GENERATOR={baseline_generator}, LED_DISPLAY={baseline_led_display}, HEAT_8C={baseline_heat_8c}. Set CHILL_HOT_WIND to {chill_hot_wind}"))
    for heat_8c in heat_8c_values:
        steps.append(("HEAT_8C", heat_8c, f"Power ON. Set MODE={baseline_mode}, TEMP={baseline_temp}, FAN={baseline_fan}, V_SWING={baseline_v_swing}, H_SWING={baseline_h_swing}, ECO={baseline_eco}, GENTLE_WIND={baseline_gentle_wind}, I_FEEL={baseline_i_feel}, TURBO_MODE={baseline_turbo_mode}, GENERATOR={baseline_generator}, LED_DISPLAY={baseline_led_display}, CHILL_HOT_WIND={baseline_chill_hot_wind}. Set HEAT_8C to {heat_8c}"))

    print(f"\nPlanned captures: {len(steps)}")
    if not ask_yn("Start guided capture now?", True):
        return 0

    captured = 0
    for idx, (key, default_value, instruction) in enumerate(steps, start=1):
        planned_label = f"{key}_{default_value}" if default_value else key
        if planned_label.upper() in existing_labels and planned_label.upper() not in recapture_labels:
            print(f"\nStep {idx}/{len(steps)}")
            print(f"Skipping {planned_label} (already captured).")
            continue

        print(f"\nStep {idx}/{len(steps)}")
        print(f"Instruction: {instruction}")
        value = ask(f"Confirm value for {key}", default_value).upper().replace(" ", "_")
        input("Press Enter to capture > ")
        if capture_and_store(device, output, timeout, poll_interval, key, value, note=""):
            captured += 1

    return captured


def main() -> int:
    args = parse_args()

    try:
        mac = parse_mac(args.mac)
    except ValueError as exc:
        print(f"Invalid MAC: {exc}", file=sys.stderr)
        return 2

    output = Path(args.output)
    ensure_output_file(output)

    print(
        f"Connecting to Broadlink at {args.host}:80 (devtype={hex(args.devtype)}, "
        f"mac={'auto-zero' if args.mac is None else args.mac})"
    )

    try:
        socket.setdefaulttimeout(8)
        device = connect_device(args.host, mac=mac, devtype=args.devtype)
    except Exception as exc:
        print(f"Failed to connect/authenticate: {exc}", file=sys.stderr)
        print(
            "Tip: provide --mac and correct --devtype if your model differs.",
            file=sys.stderr,
        )
        return 1

    captured = auto_loop(device, output, timeout=args.timeout, poll_interval=args.poll_interval)

    print(f"\nDone. Total captures saved this session: {captured}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
