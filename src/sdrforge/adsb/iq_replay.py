"""Replay recorded unsigned-byte interleaved ADS-B IQ."""

import argparse
import json
import time
from dataclasses import asdict
from typing import BinaryIO

from sdrforge.adsb.acquisition import AdsbIqAcquisition
from sdrforge.models.iq import IqBlock


def replay(
    stream: BinaryIO, *, sample_rate_hz: int = 2_000_000, block_bytes: int = 262_144
) -> dict[str, int | float]:
    """!
    @brief Replay contiguous IQ with timestamps derived from sample offsets.
    @param stream Binary IQ input.
    @param sample_rate_hz Recorded sample rate.
    @param block_bytes Read size in bytes.
    @return Receiver statistics and processing metrics.
    """
    if block_bytes <= 0 or block_bytes % 2:
        raise ValueError("block_bytes must be positive and even")
    acquisition = AdsbIqAcquisition(sample_rate_hz)
    samples = 0
    elapsed = 0.0
    while raw := stream.read(block_bytes):
        if len(raw) % 2:
            raise ValueError("Incomplete IQ pair in recording")
        timestamp = samples * 1_000_000_000 // sample_rate_hz
        start = time.perf_counter()
        acquisition.feed(IqBlock(raw, 1_090_000_000, sample_rate_hz, timestamp))
        elapsed += time.perf_counter() - start
        samples += len(raw) // 2
    duration = samples / sample_rate_hz
    stats = acquisition.session.statistics(duration)
    result: dict[str, int | float] = asdict(stats)
    result.update(
        samples=samples,
        signal_seconds=duration,
        processing_seconds=elapsed,
        samples_per_second=samples / elapsed if elapsed else 0.0,
        utilization=elapsed / duration if duration else 0.0,
        crc_success_rate=(
            (stats.frames_seen - stats.crc_failures) / stats.frames_seen
            if stats.frames_seen
            else 0.0
        ),
    )
    return result


def main(argv: list[str] | None = None) -> int:
    """!
    @brief Run file replay and print JSON statistics.
    @param argv Optional command-line arguments.
    @return Process exit status.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path")
    parser.add_argument("--sample-rate", type=int, default=2_000_000)
    parser.add_argument("--block-bytes", type=int, default=262_144)
    args = parser.parse_args(argv)
    with open(args.path, "rb") as stream:
        result = replay(
            stream, sample_rate_hz=args.sample_rate, block_bytes=args.block_bytes
        )
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
