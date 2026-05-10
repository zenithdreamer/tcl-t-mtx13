#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from core.decoder import checksum, command_frame1_from_state, decode_packet, encode_frame2, frame2_to_broadlink_packet


CAPTURES_PATH = REPO_ROOT / "captures" / "tcl_t_mtx13_ir.json"


class TestTclMtx13Codec(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.captures = json.loads(CAPTURES_PATH.read_text(encoding="utf-8"))
        cls.by_label = {row["label"]: row for row in cls.captures}

    def test_all_captures_decode_and_checksum(self) -> None:
        for row in self.captures:
            with self.subTest(label=row["label"]):
                dr = decode_packet(row["packet_hex"])
                self.assertEqual(len(dr.frame2), 14)
                self.assertEqual(checksum(dr.frame2), dr.frame2[13])
                self.assertTrue(dr.checksum_ok)

    def test_temperature_formula_matches_captures(self) -> None:
        for temp in range(16, 32):
            label = f"TEMP_{temp}"
            row = self.by_label[label]
            dr = decode_packet(row["packet_hex"])
            self.assertEqual(dr.state["temp_c"], temp)

    def test_mode_formula_matches_captures(self) -> None:
        expected = {
            "MODE_COOL": "COOL",
            "MODE_HEAT": "HEAT",
            "MODE_DRY": "DRY",
            "MODE_FAN": "FAN",
            "MODE_AUTO": "AUTO",
        }
        for label, mode in expected.items():
            dr = decode_packet(self.by_label[label]["packet_hex"])
            self.assertEqual(dr.state["mode"], mode)

    def test_fan_mapping_matches_recaptures(self) -> None:
        expected = {
            "FAN_AUTO": (0x00, False, "AUTO"),
            "FAN_MUTE": (0x02, False, "MUTE_OR_LOW"),
            "FAN_LOW": (0x02, False, "MUTE_OR_LOW"),
            "FAN_MID_LOW": (0x03, False, "MID_LOW_OR_MID"),
            "FAN_MID": (0x03, False, "MID_LOW_OR_MID"),
            "FAN_MID_HIGH": (0x05, False, "MID_HIGH_OR_HIGH"),
            "FAN_HIGH": (0x05, False, "MID_HIGH_OR_HIGH"),
            "FAN_TURBO": (0x05, True, "TURBO"),
        }
        for label, (fan_code, turbo_mode, fan_name) in expected.items():
            with self.subTest(label=label):
                dr = decode_packet(self.by_label[label]["packet_hex"])
                self.assertEqual(dr.state["fan_code"], fan_code)
                self.assertEqual(dr.state["turbo_mode"], turbo_mode)
                self.assertEqual(dr.state["fan"], fan_name)

    def test_encoder_reproduces_core_frame2_bytes(self) -> None:
        core_labels = [
            "POWER_ON",
            "POWER_OFF",
            "MODE_COOL",
            "MODE_HEAT",
            "MODE_DRY",
            "MODE_FAN",
            "MODE_AUTO",
            "TEMP_16",
            "TEMP_24",
            "TEMP_31",
            "ECO_ON",
            "ECO_OFF",
            "LED_DISPLAY_ON",
            "LED_DISPLAY_OFF",
            "I_FEEL_ON",
            "I_FEEL_OFF",
            "TURBO_MODE_ON",
            "TURBO_MODE_OFF",
        ]
        for label in core_labels:
            with self.subTest(label=label):
                captured = decode_packet(self.by_label[label]["packet_hex"])
                state = captured.state
                encoded = encode_frame2(
                    {
                        "mode": state["mode"],
                        "temp_c": state["temp_c"],
                        "fan": state["fan"] if state["fan"] != "UNKNOWN" else "AUTO",
                        "power_on": state["power_on"],
                        "eco": state["eco"],
                        "led_display_on": state["led_display_on"],
                        "i_feel": state["i_feel"],
                        "turbo_mode": state["turbo_mode"],
                    }
                )
                self.assertEqual(encoded, captured.frame2)

    def test_v_swing_commands_decode_from_frame1(self) -> None:
        expected = {
            "V_SWING_1": "1",
            "V_SWING_2": "2",
            "V_SWING_3": "3",
            "V_SWING_4": "4",
            "V_SWING_5": "5",
            "V_SWING_SWING_TOP_ONLY": "SWING_TOP_ONLY",
            "V_SWING_SWING_BOTTOM_ONLY": "SWING_BOTTOM_ONLY",
            "V_SWING_SWING_AUTO": "SWING_AUTO",
        }
        for label, command in expected.items():
            with self.subTest(label=label):
                dr = decode_packet(self.by_label[label]["packet_hex"])
                self.assertEqual(dr.state["v_swing_command"], command)

    def test_v_swing_group_bits_and_fan_bucket(self) -> None:
        specials = [
            "V_SWING_SWING_TOP_ONLY",
            "V_SWING_SWING_BOTTOM_ONLY",
            "V_SWING_SWING_AUTO",
        ]
        normals = ["V_SWING_1", "V_SWING_2", "V_SWING_3", "V_SWING_4", "V_SWING_5"]

        for label in normals:
            with self.subTest(label=label):
                dr = decode_packet(self.by_label[label]["packet_hex"])
                self.assertEqual(dr.state["v_swing_group_bits"], 0x00)
                self.assertEqual(dr.state["fan_bucket_code"], 0x05)

        for label in specials:
            with self.subTest(label=label):
                dr = decode_packet(self.by_label[label]["packet_hex"])
                self.assertEqual(dr.state["v_swing_group_bits"], 0x38)
                self.assertEqual(dr.state["fan_bucket_code"], 0x05)

    def test_h_swing_commands_decode_from_frame1(self) -> None:
        expected = {
            "H_SWING_1": "1",
            "H_SWING_2": "2",
            "H_SWING_3": "3",
            "H_SWING_4": "4",
            "H_SWING_5": "5",
            "H_SWING_LEFT_ONLY": "LEFT_ONLY",
            "H_SWING_MID_ONLY": "MID_ONLY",
            "H_SWING_RIGHT_ONLY": "RIGHT_ONLY",
            "H_SWING_SWING_AUTO": "SWING_AUTO",
            "H_SWING_SWING_INWARD_TO_CENTER": "SWING_INWARD_TO_CENTER",
        }
        for label, command in expected.items():
            with self.subTest(label=label):
                dr = decode_packet(self.by_label[label]["packet_hex"])
                self.assertEqual(dr.state["h_swing_command"], command)

    def test_generator_commands_decode_from_frame1(self) -> None:
        expected = {
            "GENERATOR_OFF": "OFF",
            "GENERATOR_L1": "L1",
            "GENERATOR_L2": "L2",
            "GENERATOR_L3": "L3",
        }
        for label, level in expected.items():
            with self.subTest(label=label):
                dr = decode_packet(self.by_label[label]["packet_hex"])
                self.assertEqual(dr.state["generator_level_command"], level)

    def test_gentle_wind_and_heat8c_commands_decode_from_frame1(self) -> None:
        expected = {
            "GENTLE_WIND_OFF": (False, False),
            "GENTLE_WIND_ON": (True, False),
            "HEAT_8C_OFF": (False, False),
            "HEAT_8C_ON": (False, True),
        }
        for label, (gentle_wind, heat_8c) in expected.items():
            with self.subTest(label=label):
                dr = decode_packet(self.by_label[label]["packet_hex"])
                self.assertEqual(dr.state["gentle_wind_command"], gentle_wind)
                self.assertEqual(dr.state["heat_8c_command"], heat_8c)

    def test_heat8c_on_disambiguates_from_generator_off_baseline(self) -> None:
        off = decode_packet(self.by_label["HEAT_8C_OFF"]["packet_hex"])
        on = decode_packet(self.by_label["HEAT_8C_ON"]["packet_hex"])
        self.assertEqual(off.state["heat_8c_command"], False)
        self.assertEqual(on.state["heat_8c_command"], True)

    def test_chill_hot_wind_commands_decode_from_frame1(self) -> None:
        expected = {
            "CHILL_HOT_WIND_OFF": "OFF",
            "CHILL_HOT_WIND_CHILL_WIND": "CHILL_WIND",
            "CHILL_HOT_WIND_HOT_WIND": "HOT_WIND",
            "EXP_CHW_OFF_COOL_LOW": "OFF",
            "EXP_CHW_CHILL_COOL_LOW": "CHILL_WIND",
            "EXP_CHW_HOT_HEAT_LOW": "HOT_WIND",
        }
        for label, cmd in expected.items():
            if label not in self.by_label:
                continue
            with self.subTest(label=label):
                dr = decode_packet(self.by_label[label]["packet_hex"])
                self.assertEqual(dr.state["chill_hot_wind_command"], cmd)

    def test_synthesized_packet_has_gap_and_broadlink_trailer(self) -> None:
        frame2 = encode_frame2(
            {
                "mode": "COOL",
                "temp_c": 24,
                "fan": "AUTO",
                "power_on": True,
                "eco": False,
                "led_display_on": True,
                "i_feel": False,
                "turbo_mode": False,
            }
        )
        frame1 = command_frame1_from_state({"v_swing": "SWING_AUTO"})
        packet = frame2_to_broadlink_packet(frame2, frame1=frame1)

        self.assertEqual(packet[0], 0x26)
        self.assertEqual(packet[1], 0x00)
        self.assertEqual(packet[-2:], bytes([0x0D, 0x05]))

        payload_len = packet[2] + (packet[3] << 8)
        self.assertEqual(payload_len, len(packet) - 4)
        self.assertEqual(len(packet), 464)

        payload = packet[4:]
        self.assertEqual(payload[228:230], bytes([9, 201]))

    def test_synthesized_packet_shape_matches_capture_shape(self) -> None:
        captured_row = self.by_label["V_SWING_SWING_AUTO"]
        captured_packet = bytes.fromhex(captured_row["packet_hex"])
        captured_decoded = decode_packet(captured_row["packet_hex"])

        state = {
            "mode": captured_decoded.state["mode"],
            "temp_c": captured_decoded.state["temp_c"],
            "fan": "TURBO" if captured_decoded.state["turbo_mode"] else captured_decoded.state["fan"],
            "power_on": captured_decoded.state["power_on"],
            "eco": captured_decoded.state["eco"],
            "led_display_on": captured_decoded.state["led_display_on"],
            "i_feel": captured_decoded.state["i_feel"],
            "turbo_mode": captured_decoded.state["turbo_mode"],
            "v_swing": "SWING_AUTO",
        }
        synthesized = frame2_to_broadlink_packet(encode_frame2(state), frame1=command_frame1_from_state(state))

        self.assertEqual(len(synthesized), len(captured_packet))
        self.assertEqual(synthesized[0:2], captured_packet[0:2])
        self.assertEqual(synthesized[2:4], captured_packet[2:4])
        self.assertEqual(synthesized[-2:], captured_packet[-2:])

    def test_all_captures_match_synthesized_packet_structure(self) -> None:
        for row in self.captures:
            with self.subTest(label=row["label"]):
                captured_packet = bytes.fromhex(row["packet_hex"])
                captured_decoded = decode_packet(row["packet_hex"])

                synthesized_packet = frame2_to_broadlink_packet(captured_decoded.frame2, frame1=captured_decoded.frame1)

                self.assertEqual(synthesized_packet[0:2], captured_packet[0:2])
                self.assertEqual(synthesized_packet[-2:], captured_packet[-2:])

                payload_len = synthesized_packet[2] + (synthesized_packet[3] << 8)
                self.assertEqual(payload_len, len(synthesized_packet) - 4)
                self.assertEqual(len(synthesized_packet), 464)

                payload = synthesized_packet[4:]
                self.assertEqual(payload[228:230], bytes([9, 201]))

    def test_all_captures_round_trip_via_synthesized_packet(self) -> None:
        for row in self.captures:
            with self.subTest(label=row["label"]):
                captured_decoded = decode_packet(row["packet_hex"])
                synthesized_packet = frame2_to_broadlink_packet(captured_decoded.frame2, frame1=captured_decoded.frame1)
                round_trip = decode_packet(synthesized_packet.hex())

                self.assertEqual(round_trip.frame1, captured_decoded.frame1)
                self.assertEqual(round_trip.frame2, captured_decoded.frame2)
                self.assertTrue(round_trip.checksum_ok)


if __name__ == "__main__":
    unittest.main()
