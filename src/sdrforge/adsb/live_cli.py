# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""!
@brief Standalone ADS-B diagnostic receiver; requires exclusive hardware access.
"""

import argparse
import json
import time
from dataclasses import asdict

from sdrforge.adapters.rtl_sdr import RtlSdrSource
from sdrforge.adsb.live_receiver import LiveAdsbReceiver


def main(argv: list[str] | None = None) -> int:
    """!
    @brief Run live reception and emit periodic JSON statistics.
    @param argv Optional command-line arguments.
    @return Process exit status.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    identity = parser.add_mutually_exclusive_group(required=True)
    identity.add_argument("--serial")
    identity.add_argument("--usb-fd", type=int)
    parser.add_argument("--sample-rate", type=int, default=2_000_000)
    parser.add_argument("--gain", type=float)
    parser.add_argument("--blocks", type=int, default=0)
    args = parser.parse_args(argv)
    if args.blocks < 0:
        parser.error("--blocks must be non-negative")
    source = RtlSdrSource(
        device_serial=args.serial,
        usb_fd=args.usb_fd,
        acquisition_mode="sync",
    )
    receiver = LiveAdsbReceiver(
        source, sample_rate_hz=args.sample_rate, gain_db=args.gain
    )

    def report(now: float) -> str:
        result = asdict(receiver.acquisition.session.statistics(now))
        result.update(receiver.acquisition.metrics())
        return json.dumps(result)

    count = 0
    deadline = time.monotonic() + 1.0
    try:
        receiver.start()
        while not args.blocks or count < args.blocks:
            receiver.read_once()
            count += 1
            now = time.monotonic()
            if now >= deadline:
                print(report(now), flush=True)
                deadline = now + 1.0
    except KeyboardInterrupt:
        pass
    finally:
        receiver.close()
    if not receiver.hardware_released:
        raise RuntimeError("ADS-B hardware release unconfirmed")
    print(report(time.monotonic()), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
