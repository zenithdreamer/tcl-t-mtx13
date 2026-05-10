from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class DecodeResult:
    frame1: list[int]
    frame2: list[int]
    checksum_ok: bool
    state: dict[str, Any]
