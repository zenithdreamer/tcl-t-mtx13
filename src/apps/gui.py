#!/usr/bin/env python3
from __future__ import annotations

import tkinter as tk
import time
import sys
from pathlib import Path
from tkinter import messagebox, ttk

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


CAPTURES_PATH = "captures/tcl_t_mtx13_ir.json"


def parse_mac(mac: str | None) -> bytes:
    if not mac:
        return bytes(6)
    return bytes(int(x, 16) for x in mac.split(":"))


class App:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title("TCL T-MTX13 Mock Remote")
        root.geometry("620x520")

        self.host = tk.StringVar(value="192.168.0.3")
        self.mac = tk.StringVar(value="")
        self.devtype = tk.StringVar(value="0x5f36")

        self.mode = tk.StringVar(value="COOL")
        self.temp = tk.IntVar(value=24)
        self.fan = tk.StringVar(value="AUTO")
        self.power_on = tk.BooleanVar(value=True)
        self.eco = tk.BooleanVar(value=False)
        self.led_on = tk.BooleanVar(value=True)
        self.i_feel = tk.BooleanVar(value=False)
        self.turbo = tk.BooleanVar(value=False)
        self.v_swing = tk.StringVar(value="NONE")
        self.h_swing = tk.StringVar(value="NONE")
        self.generator = tk.StringVar(value="NONE")
        self.gentle_wind = tk.BooleanVar(value=False)
        self.heat_8c = tk.BooleanVar(value=False)
        self.label = tk.StringVar(value="POWER_ON")

        self.device = None
        self.capture_labels = sorted(load_capture_index(CAPTURES_PATH).keys())

        self._build()

    def _build(self) -> None:
        f = ttk.Frame(self.root, padding=10)
        f.pack(fill="both", expand=True)

        row = 0
        ttk.Label(f, text="Broadlink Host").grid(row=row, column=0, sticky="w")
        ttk.Entry(f, textvariable=self.host, width=18).grid(row=row, column=1, sticky="w")
        ttk.Label(f, text="MAC (optional)").grid(row=row, column=2, sticky="w")
        ttk.Entry(f, textvariable=self.mac, width=18).grid(row=row, column=3, sticky="w")
        row += 1
        ttk.Label(f, text="Devtype").grid(row=row, column=0, sticky="w")
        ttk.Entry(f, textvariable=self.devtype, width=10).grid(row=row, column=1, sticky="w")
        ttk.Button(f, text="Connect", command=self.connect).grid(row=row, column=3, sticky="e")

        row += 1
        ttk.Separator(f, orient="horizontal").grid(row=row, column=0, columnspan=4, sticky="ew", pady=8)

        row += 1
        ttk.Label(f, text="Mode").grid(row=row, column=0, sticky="w")
        ttk.Combobox(f, textvariable=self.mode, values=["AUTO", "COOL", "DRY", "FAN", "HEAT"], width=12).grid(row=row, column=1, sticky="w")
        ttk.Label(f, text="Temp").grid(row=row, column=2, sticky="w")
        ttk.Spinbox(f, from_=16, to=31, textvariable=self.temp, width=8).grid(row=row, column=3, sticky="w")

        row += 1
        ttk.Label(f, text="Fan").grid(row=row, column=0, sticky="w")
        ttk.Combobox(
            f,
            textvariable=self.fan,
            values=["AUTO", "MUTE", "LOW", "MID_LOW", "MID", "MID_HIGH", "HIGH", "TURBO"],
            width=16,
        ).grid(row=row, column=1, sticky="w")
        ttk.Checkbutton(f, text="Power ON", variable=self.power_on).grid(row=row, column=2, sticky="w")

        row += 1
        ttk.Checkbutton(f, text="ECO", variable=self.eco).grid(row=row, column=0, sticky="w")
        ttk.Checkbutton(f, text="LED ON", variable=self.led_on).grid(row=row, column=1, sticky="w")
        ttk.Checkbutton(f, text="I FEEL", variable=self.i_feel).grid(row=row, column=2, sticky="w")
        ttk.Checkbutton(f, text="TURBO", variable=self.turbo).grid(row=row, column=3, sticky="w")

        row += 1
        ttk.Label(f, text="V Swing Cmd").grid(row=row, column=0, sticky="w")
        ttk.Combobox(
            f,
            textvariable=self.v_swing,
            values=["NONE", "1", "2", "3", "4", "5", "SWING_TOP_ONLY", "SWING_BOTTOM_ONLY", "SWING_AUTO"],
            width=18,
        ).grid(row=row, column=1, sticky="w")
        ttk.Label(f, text="H Swing Cmd").grid(row=row, column=2, sticky="w")
        ttk.Combobox(
            f,
            textvariable=self.h_swing,
            values=["NONE", "1", "2", "3", "4", "5", "LEFT_ONLY", "MID_ONLY", "RIGHT_ONLY", "SWING_AUTO", "SWING_INWARD_TO_CENTER"],
            width=22,
        ).grid(row=row, column=3, sticky="w")

        row += 1
        ttk.Label(f, text="Generator").grid(row=row, column=0, sticky="w")
        ttk.Combobox(f, textvariable=self.generator, values=["NONE", "OFF", "L1", "L2", "L3"], width=12).grid(row=row, column=1, sticky="w")
        ttk.Checkbutton(f, text="Gentle Wind", variable=self.gentle_wind).grid(row=row, column=2, sticky="w")
        ttk.Checkbutton(f, text="Heat 8C", variable=self.heat_8c).grid(row=row, column=3, sticky="w")

        row += 1
        ttk.Button(f, text="Send Synthesized", command=self.send_synth).grid(row=row, column=0, columnspan=2, sticky="ew", pady=10)
        ttk.Button(f, text="Learn + Decode", command=self.learn_and_decode).grid(row=row, column=2, columnspan=2, sticky="ew", pady=10)

        row += 1
        ttk.Label(f, text="Exact Capture Label").grid(row=row, column=0, sticky="w")
        ttk.Combobox(f, textvariable=self.label, values=self.capture_labels, width=40).grid(row=row, column=1, columnspan=2, sticky="w")
        ttk.Button(f, text="Send Exact", command=self.send_exact).grid(row=row, column=3, sticky="e")

        row += 1
        self.status = tk.Text(f, height=14, width=72)
        self.status.grid(row=row, column=0, columnspan=4, sticky="nsew")
        f.rowconfigure(row, weight=1)

    def log(self, msg: str) -> None:
        self.status.insert("end", msg + "\n")
        self.status.see("end")

    def connect(self) -> None:
        try:
            devtype = int(self.devtype.get(), 0)
            self.device = broadlink.gendevice(devtype, (self.host.get().strip(), 80), parse_mac(self.mac.get().strip() or None))
            self.device.auth()
            self.log(f"Connected to {self.host.get().strip()}")
        except Exception as exc:
            self.log(f"Connect failed: {exc}")

    def _send(self, payload: bytes) -> None:
        if self.device is None:
            self.connect()
        if self.device is None:
            self.log("No device connected")
            return
        try:
            self.device.send_data(payload)
            self.log(f"Sent {len(payload)} bytes")
        except Exception as exc:
            self.log(f"Send failed: {exc}")

    def send_synth(self) -> None:
        state = {
            "mode": self.mode.get(),
            "temp_c": self.temp.get(),
            "fan": self.fan.get(),
            "power_on": self.power_on.get(),
            "eco": self.eco.get(),
            "led_display_on": self.led_on.get(),
            "i_feel": self.i_feel.get(),
            "turbo_mode": self.turbo.get(),
        }
        v_swing = self.v_swing.get().strip().upper()
        h_swing = self.h_swing.get().strip().upper()
        generator = self.generator.get().strip().upper()
        if v_swing and v_swing != "NONE":
            state["v_swing"] = v_swing
        if h_swing and h_swing != "NONE":
            state["h_swing"] = h_swing
        if generator and generator != "NONE":
            state["generator"] = generator
        if self.gentle_wind.get():
            state["gentle_wind"] = True
        if self.heat_8c.get():
            state["heat_8c"] = True

        frame2 = encode_frame2(state)
        frame1 = command_frame1_from_state(state)
        payload = frame2_to_broadlink_packet(frame2, frame1=frame1)
        self.log(f"Synth frame2: {frame2}")
        if frame1 is not None:
            self.log(f"Synth frame1: {frame1}")
        self._send(payload)

    def send_exact(self) -> None:
        label = self.label.get().strip()
        try:
            payload = encode_from_capture_label(CAPTURES_PATH, label)
        except Exception as exc:
            self.log(f"Label error: {exc}")
            return
        self.log(f"Exact label: {label}")
        self._send(payload)

    def learn_and_decode(self) -> None:
        if self.device is None:
            self.connect()
        if self.device is None:
            self.log("No device connected")
            return

        self.log("Entering learning mode... press remote button now")
        try:
            self.device.enter_learning()
        except Exception as exc:
            self.log(f"Learning mode failed: {exc}")
            return

        packet = None
        deadline = time.time() + 20.0
        while time.time() < deadline:
            try:
                packet = self.device.check_data()
            except Exception:
                packet = None
            if packet:
                break
            self.root.update_idletasks()
            self.root.update()
            time.sleep(0.15)

        if not packet:
            self.log("No IR packet received within 20s")
            return

        raw = bytes(packet)
        self.log(f"Captured {len(raw)} bytes")
        try:
            dr = decode_packet(raw.hex())
        except Exception as exc:
            self.log(f"Decode failed: {exc}")
            messagebox.showerror("Learn + Decode", f"Decode failed:\n{exc}")
            return

        summary = [
            f"Checksum OK: {dr.checksum_ok}",
            "",
            "State:",
            f"  power_on: {dr.state.get('power_on')}",
            f"  mode: {dr.state.get('mode')}",
            f"  temp_c: {dr.state.get('temp_c')}",
            f"  fan: {dr.state.get('fan')}",
            f"  fan_code: 0x{int(dr.state.get('fan_code', 0)):02X}",
            f"  eco: {dr.state.get('eco')}",
            f"  led_display_on: {dr.state.get('led_display_on')}",
            f"  i_feel: {dr.state.get('i_feel')}",
            f"  turbo_mode: {dr.state.get('turbo_mode')}",
            f"  v_swing_command: {dr.state.get('v_swing_command')}",
            f"  h_swing_command: {dr.state.get('h_swing_command')}",
            f"  command_code: {dr.state.get('command_code')}",
            f"  generator_level_command: {dr.state.get('generator_level_command')}",
            f"  generator_signature_code: {dr.state.get('generator_signature_code')}",
            f"  generator_level_ambiguous: {dr.state.get('generator_level_ambiguous')}",
            f"  chill_hot_wind_command: {dr.state.get('chill_hot_wind_command')}",
            f"  gentle_wind_active: {dr.state.get('gentle_wind_active')}",
            f"  heat_8c_active: {dr.state.get('heat_8c_active')}",
            f"  gentle_wind_command: {dr.state.get('gentle_wind_command')}",
            f"  heat_8c_command: {dr.state.get('heat_8c_command')}",
            f"  fan_code_raw: 0x{int(dr.state.get('fan_code_raw', 0)):02X}",
            f"  fan_bucket_code: 0x{int(dr.state.get('fan_bucket_code', 0)):02X}",
            f"  v_swing_group_bits: 0x{int(dr.state.get('v_swing_group_bits', 0)):02X}",
            "",
            f"Frame1: {dr.frame1}",
            f"Frame2: {dr.frame2}",
        ]
        message = "\n".join(summary)
        messagebox.showinfo("Learn + Decode", message)
        self.log("Learn + Decode complete (see message box)")


def main() -> None:
    root = tk.Tk()
    app = App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
