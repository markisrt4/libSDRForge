"""Hardware-independent tests for the live ADS-B diagnostic CLI."""

import json
from unittest.mock import Mock

import pytest

from sdrforge.adsb import live_cli
from sdrforge.adsb.receiver_session import ReceiverStatistics


@pytest.fixture
def receiver(monkeypatch: pytest.MonkeyPatch) -> Mock:
    source_factory = Mock()
    receiver_factory = Mock()
    instance = receiver_factory.return_value
    instance.hardware_released = True
    instance.acquisition.metrics.return_value = {"samples_processed": 240}
    instance.acquisition.session.statistics.return_value = ReceiverStatistics(
        1, 1, 0, 0, 1, 0
    )
    monkeypatch.setattr(live_cli, "RtlSdrSource", source_factory)
    monkeypatch.setattr(live_cli, "LiveAdsbReceiver", receiver_factory)
    return instance


@pytest.mark.parametrize(
    ("identity", "serial", "fd"),
    [(["--serial", "00000001"], "00000001", None), (["--usb-fd", "7"], None, 7)],
)
def test_bounded_reception(
    receiver: Mock,
    capsys: pytest.CaptureFixture[str],
    identity: list[str],
    serial: str | None,
    fd: int | None,
) -> None:
    assert live_cli.main([*identity, "--blocks", "2", "--gain", "40"]) == 0
    live_cli.RtlSdrSource.assert_called_once_with(
        device_serial=serial, usb_fd=fd, acquisition_mode="sync"
    )
    receiver.start.assert_called_once()
    assert receiver.read_once.call_count == 2
    receiver.close.assert_called_once()
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["frames_valid"] == 1


def test_interrupt_closes_receiver(receiver: Mock) -> None:
    receiver.read_once.side_effect = KeyboardInterrupt
    assert live_cli.main(["--serial", "test"]) == 0
    receiver.close.assert_called_once()


def test_read_failure_closes_receiver(receiver: Mock) -> None:
    receiver.read_once.side_effect = OSError("device lost")
    with pytest.raises(OSError, match="device lost"):
        live_cli.main(["--serial", "test"])
    receiver.close.assert_called_once()


def test_unconfirmed_release_fails(receiver: Mock) -> None:
    receiver.hardware_released = False
    with pytest.raises(RuntimeError, match="release unconfirmed"):
        live_cli.main(["--serial", "test", "--blocks", "1"])


@pytest.mark.parametrize(
    "args",
    [[], ["--serial", "test", "--usb-fd", "7"], ["--serial", "test", "--blocks", "-1"]],
)
def test_invalid_arguments(receiver: Mock, args: list[str]) -> None:
    with pytest.raises(SystemExit) as error:
        live_cli.main(args)
    assert error.value.code == 2
    receiver.start.assert_not_called()
