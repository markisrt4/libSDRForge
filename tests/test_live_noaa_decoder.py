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
