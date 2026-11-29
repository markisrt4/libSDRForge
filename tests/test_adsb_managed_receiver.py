"""Hardware-independent managed ADS-B lifecycle regression tests."""

from threading import Event
from unittest.mock import Mock

import pytest

from sdrforge.adsb.live_receiver import LiveAdsbReceiver
from sdrforge.adsb.managed_receiver import ManagedAdsbReceiver
from sdrforge.adsb.snapshot_store import snapshot_payload
from sdrforge.interfaces.sdr_source_if import SdrSourceIf
from sdrforge.models.iq import IqBlock


def _receiver() -> LiveAdsbReceiver:
    source = Mock(spec=SdrSourceIf)
    source.hardware_released = True
    source.is_connected.return_value = False
    source.read_iq.return_value = IqBlock(
        bytes([128, 128]) * 240, 1_090_000_000, 2_000_000, 2_000_000_000
    )
    return LiveAdsbReceiver(source)


def test_snapshot_restart() -> None:
    receiver = _receiver()
    assert receiver.snapshots.latest() is None
    receiver.start()
    first = receiver.snapshots.latest()
    assert first is not None
    assert first.running
    receiver.read_once()
    receiver.close()
    stopped = receiver.snapshots.latest()
    assert stopped is not None
    assert not stopped.running
    assert stopped.aircraft == ()
    assert stopped.sequence > first.sequence
    receiver.snapshots.publish(first)
    assert receiver.snapshots.latest() == stopped
    receiver.start()
    restarted = receiver.snapshots.latest()
    assert restarted is not None
    assert restarted.publisher_id != first.publisher_id
    assert restarted.sequence == 1
    assert snapshot_payload(restarted)["schema_version"] == 1
    receiver.close()


def test_managed_worker_shutdown() -> None:
    receiver = Mock(spec=LiveAdsbReceiver)
    receiver.hardware_released = True
    entered = Event()
    release = Event()

    def read() -> int:
        entered.set()
        release.wait(timeout=2)
        return 0

    receiver.read_once.side_effect = read
    control = ManagedAdsbReceiver(receiver)
    control.start()
    try:
        assert entered.wait(timeout=2)
        assert control.worker_alive
        assert control.get_release_status()["hardware_released"] is False
    finally:
        release.set()
        control.stop()
    receiver.close.assert_called_once()
    assert not control.worker_alive
    assert control.get_release_status()["hardware_released"] is True


def test_fixed_receiver_configuration() -> None:
    control = ManagedAdsbReceiver(_receiver())
    assert control.get_frequency() == 1_090_000_000
    assert control.get_mode() == ("ADSB", 2_000_000)
    assert control.get_muted()
    with pytest.raises(ValueError, match="1090"):
        control.set_frequency(104_300_000)
    with pytest.raises(ValueError, match="ADSB"):
        control.set_mode("WFM", 0)
    with pytest.raises(ValueError, match="audio"):
        control.set_muted(False)


def test_unconfirmed_release_blocks_managed_start() -> None:
    receiver = _receiver()
    receiver.hardware_released = False
    control = ManagedAdsbReceiver(receiver)
    with pytest.raises(RuntimeError, match="release is unconfirmed"):
        control.start()
    with pytest.raises(RuntimeError, match="release is unconfirmed"):
        control.stop()
