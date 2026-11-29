# SPDX-License-Identifier: MIT
"""Production receiver NOAA lifecycle regression tests."""

from unittest.mock import Mock, patch

import numpy as np
import pytest

from sdrforge.live_transport_server import LiveRadioControl


@pytest.mark.parametrize(
    ("mode", "frequency", "enabled", "expected"),
    [
        ("NFM", 162_550_000, True, True),
        ("NFM", 162_400_000, True, True),
        ("WFM", 162_550_000, True, False),
        ("NFM", 162_600_000, True, False),
        ("NFM", 162_550_000, False, False),
    ],
)
def test_live_noaa_activation(
    mode: str, frequency: int, enabled: bool, expected: bool
) -> None:
    control = LiveRadioControl(
        Mock(),
        simulate=True,
        noaa_recognizer=Mock() if enabled else None,
        noaa_forecasts=Mock(),
    )
    session = Mock()
    session._demodulation = mode
    session.frequency_hz = frequency
    session._discontinuities = 0
    control._session = session

    def read() -> Mock:
        control._stop.set()
        return Mock(audio=np.zeros(480, dtype=np.float32))

    session.read.side_effect = read
    with (
        patch("sdrforge.live_transport_server.ManagedNoaaDecoder") as factory,
        patch.object(control, "audio"),
    ):
        control._run()
    assert factory.called is expected
    if expected:
        decoder = factory.return_value
        decoder.start.assert_called_once()
        decoder.feed.assert_called_once()
        assert decoder.feed.call_args.args[0].shape == (160,)
        decoder.stop.assert_called_once()
    session.stop.assert_called_once()


@pytest.mark.parametrize("change", ["retune", "discontinuity"])
def test_live_noaa_session_replaced_on_stream_change(change: str) -> None:
    control = LiveRadioControl(
        Mock(), simulate=True, noaa_recognizer=Mock(), noaa_forecasts=Mock()
    )
    session = Mock()
    session._demodulation = "NFM"
    session.frequency_hz = 162_550_000
    session._discontinuities = 0
    control._session = session
    first = Mock()
    second = Mock()
    calls = 0

    def read() -> Mock:
        nonlocal calls
        calls += 1
        if calls == 1 and change == "retune":
            control._pending_frequency = 162_400_000
        if calls == 2:
            if change == "discontinuity":
                session._discontinuities += 1
            control._stop.set()
        return Mock(audio=np.zeros(480, dtype=np.float32))

    session.read.side_effect = read
    with (
        patch(
            "sdrforge.live_transport_server.ManagedNoaaDecoder",
            side_effect=[first, second],
        ) as factory,
        patch.object(control, "audio"),
    ):
        control._run()
    assert factory.call_count == 2
    for decoder in (first, second):
        decoder.start.assert_called_once()
        decoder.feed.assert_called_once()
        decoder.stop.assert_called_once()
    session.stop.assert_called_once()
