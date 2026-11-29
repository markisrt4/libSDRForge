# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Hardware-free tests for the leased ADS-B receiver."""

from unittest.mock import Mock

import pytest

from sdrforge.adsb.live_receiver import LiveAdsbReceiver
from sdrforge.interfaces.sdr_source_if import SdrSourceIf
from sdrforge.models.iq import IqBlock


def _source() -> Mock:
    source = Mock(spec=SdrSourceIf)
    source.hardware_released = True
    source.is_connected.return_value = False
    source.read_iq.return_value = IqBlock(
        bytes([128, 128]) * 240, 1_090_000_000, 2_000_000, 0
    )
    return source


def test_live_lifecycle() -> None:
    source = _source()
    receiver = LiveAdsbReceiver(source, gain_db=40.0)
    receiver.start()
    source.open.assert_called_once()
    source.set_sample_rate.assert_called_once_with(2_000_000)
    source.set_center_frequency.assert_called_once_with(1_090_000_000)
    source.set_gain.assert_called_once_with(40.0)
    source.start.assert_called_once()
    assert receiver.running
    assert not receiver.hardware_released
    assert receiver.read_once() == 0
    receiver.close()
    receiver.close()
    source.close.assert_called_once()
    assert receiver.hardware_released
    assert not receiver.running


def test_start_failure_releases_source() -> None:
    source = _source()
    source.start.side_effect = OSError("startup failed")
    receiver = LiveAdsbReceiver(source)
    with pytest.raises(OSError, match="startup failed"):
        receiver.start()
    source.close.assert_called_once()
    assert receiver.hardware_released
    assert not receiver.running


def test_disconnect_releases_source() -> None:
    source = _source()
    receiver = LiveAdsbReceiver(source)
    receiver.start()
    source.read_iq.side_effect = OSError("USB disconnected")
    with pytest.raises(OSError, match="USB disconnected"):
        receiver.read_once()
    assert not receiver.running
    assert receiver.hardware_released
    source.close.assert_called_once()


@pytest.mark.parametrize("close_raises", [True, False])
def test_unconfirmed_release_blocks_restart(close_raises: bool) -> None:
    source = _source()
    receiver = LiveAdsbReceiver(source)
    receiver.start()
    source.hardware_released = False
    if close_raises:
        source.close.side_effect = OSError("close failed")
        with pytest.raises(OSError, match="close failed"):
            receiver.close()
    else:
        receiver.close()
    assert not receiver.hardware_released
    assert not receiver.running
    with pytest.raises(RuntimeError, match="release is unconfirmed"):
        receiver.start()
    source.open.assert_called_once()
