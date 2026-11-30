# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Hardware-independent raw ADS-B acquisition regression tests."""

from dataclasses import replace

import numpy as np
import pytest

from sdrforge.adsb.acquisition import AdsbIqAcquisition
from sdrforge.models.iq import IqBlock

_FRAME = bytes.fromhex("8D40621D58C382D690C8AC2863A7")


def _iq(frame: bytes) -> bytes:
    samples = np.full((240, 2), 128, dtype=np.uint8)
    for pulse in (0, 2, 7, 9):
        samples[pulse, 0] = 240
    for index, bit in enumerate(np.unpackbits(np.frombuffer(frame, dtype=np.uint8))):
        samples[16 + 2 * index + (0 if bit else 1), 0] = 240
    return samples.tobytes()


def _block(raw: bytes, frequency: int = 1_090_000_000) -> IqBlock:
    return IqBlock(raw, frequency, 2_000_000, 1_000_000_000)


@pytest.mark.parametrize("split", [2, 32, 200, 478, 480])
def test_frame_across_blocks(split: int) -> None:
    acquisition = AdsbIqAcquisition()
    raw = _iq(_FRAME)
    acquisition.feed(_block(raw[:split]))
    acquisition.feed(_block(raw[split:]))
    acquisition.feed(_block(bytes([128, 128]) * 240))
    stats = acquisition.session.statistics(1.0)
    assert stats.frames_valid == 1
    assert stats.frames_seen == 1
    assert stats.aircraft_tracked == 1


def test_corrupt_crc() -> None:
    acquisition = AdsbIqAcquisition()
    corrupt = _FRAME[:-1] + bytes([_FRAME[-1] ^ 1])
    acquisition.feed(_block(_iq(corrupt)))
    assert acquisition.session.statistics(1.0).crc_failures == 1


def test_invalid_configuration_resets_overlap() -> None:
    acquisition = AdsbIqAcquisition()
    raw = _iq(_FRAME)
    acquisition.feed(_block(raw[:200]))
    with pytest.raises(ValueError, match="Invalid ADS-B"):
        acquisition.feed(_block(b"", 100_000_000))
    acquisition.feed(_block(raw[200:]))
    assert acquisition.session.statistics(1.0).frames_seen == 0


@pytest.mark.parametrize("sequence", [2, 3])
def test_sequence_continuity(sequence: int) -> None:
    acquisition = AdsbIqAcquisition()
    raw = _iq(_FRAME)
    acquisition.feed(replace(_block(raw[:200]), sequence=1))
    acquisition.feed(replace(_block(raw[200:]), sequence=sequence))
    stats = acquisition.session.statistics(1.0)
    assert stats.frames_valid == (1 if sequence == 2 else 0)
    assert acquisition.metrics()["discontinuities"] == (0 if sequence == 2 else 1)
    assert acquisition.metrics()["samples_processed"] == 240


def test_metrics_crc_failure() -> None:
    acquisition = AdsbIqAcquisition()
    acquisition.feed(_block(_iq(_FRAME)))
    corrupt = _FRAME[:-1] + bytes([_FRAME[-1] ^ 1])
    acquisition.feed(_block(_iq(corrupt)))
    assert acquisition.metrics()["crc_success_rate"] == 0.5
    assert acquisition.metrics()["signal_seconds"] == pytest.approx(0.00024)
