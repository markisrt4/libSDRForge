# SPDX-License-Identifier: MIT
"""Regression tests for streaming NOAA audio conversion."""

import numpy as np
import pytest

from sdrforge.weather.auxiliary_iq import NoaaPcmResampler


def test_partitioned_audio_matches_contiguous_audio() -> None:
    pcm = np.sin(np.arange(4801) * 0.1).astype(np.float32)
    expected = NoaaPcmResampler().process(pcm)
    converter = NoaaPcmResampler()
    actual = np.concatenate(
        [converter.process(block) for block in np.array_split(pcm, 37)]
    )
    np.testing.assert_allclose(actual, expected, atol=1e-7)
    assert len(actual) == 1601


def test_new_session_has_no_previous_filter_history() -> None:
    converter = NoaaPcmResampler()
    converter.process(np.ones(100))
    silence = NoaaPcmResampler().process(np.zeros(100))
    assert not np.any(silence)


def test_empty_audio_preserves_phase() -> None:
    converter = NoaaPcmResampler()
    converter.process(np.ones(1))
    assert converter.process(np.empty(0)).size == 0
    assert converter.process(np.ones(2)).size == 0
    assert converter.process(np.ones(1)).size == 1


def test_output_is_normalized() -> None:
    result = NoaaPcmResampler().process(np.full(480, 10.0))
    assert result.dtype == np.float32
    assert np.max(np.abs(result)) <= 1.0


def test_stereo_is_rejected() -> None:
    with pytest.raises(ValueError, match="mono"):
        NoaaPcmResampler().process(np.zeros((48, 2)))
