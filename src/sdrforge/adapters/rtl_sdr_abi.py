# SPDX-License-Identifier: MIT
"""! @brief Native librtlsdr ABI declarations."""

from __future__ import annotations

import ctypes
from typing import Any


def configure_library(library: Any) -> None:
    """! @brief Declare the librtlsdr ABI for native libraries.
    @param library Native library or compatible test double.
    """
    functions = (
        "rtlsdr_open",
        "rtlsdr_close",
        "rtlsdr_set_center_freq",
        "rtlsdr_set_sample_rate",
        "rtlsdr_set_tuner_gain_mode",
        "rtlsdr_set_tuner_gain",
        "rtlsdr_reset_buffer",
        "rtlsdr_read_sync",
    )
    for name in functions:
        if not hasattr(library, name):
            raise RuntimeError(f"librtlsdr is missing required symbol {name}")

    if isinstance(library, ctypes.CDLL) and hasattr(library, "rtlsdr_read_async"):
        library.rtlsdr_read_async.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
        ]
        library.rtlsdr_read_async.restype = ctypes.c_int
        library.rtlsdr_cancel_async.argtypes = [ctypes.c_void_p]
        library.rtlsdr_cancel_async.restype = ctypes.c_int

    if isinstance(library, ctypes.CDLL) and hasattr(library, "rtlsdr_set_agc_mode"):
        library.rtlsdr_set_agc_mode.argtypes = [ctypes.c_void_p, ctypes.c_int]
        library.rtlsdr_set_agc_mode.restype = ctypes.c_int

    if isinstance(library, ctypes.CDLL):
        for name in (
            "rtlsdr_get_center_freq",
            "rtlsdr_get_sample_rate",
            "rtlsdr_get_tuner_gain",
        ):
            fn = getattr(library, name, None)
            if fn is not None:
                fn.argtypes = [ctypes.c_void_p]
                fn.restype = ctypes.c_int

    # Test doubles are normal Python callables and do not need ctypes metadata.
    if not isinstance(library, ctypes.CDLL):
        return

    library.rtlsdr_open.argtypes = [
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_uint32,
    ]
    library.rtlsdr_open.restype = ctypes.c_int
    if hasattr(library, "rtlsdr_open_fd"):
        library.rtlsdr_open_fd.argtypes = [
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.c_int,
        ]
        library.rtlsdr_open_fd.restype = ctypes.c_int
    library.rtlsdr_close.argtypes = [ctypes.c_void_p]
    library.rtlsdr_close.restype = ctypes.c_int
    library.rtlsdr_set_center_freq.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    library.rtlsdr_set_center_freq.restype = ctypes.c_int
    library.rtlsdr_set_sample_rate.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    library.rtlsdr_set_sample_rate.restype = ctypes.c_int
    library.rtlsdr_set_tuner_gain_mode.argtypes = [ctypes.c_void_p, ctypes.c_int]
    library.rtlsdr_set_tuner_gain_mode.restype = ctypes.c_int
    library.rtlsdr_set_tuner_gain.argtypes = [ctypes.c_void_p, ctypes.c_int]
    library.rtlsdr_set_tuner_gain.restype = ctypes.c_int
    library.rtlsdr_reset_buffer.argtypes = [ctypes.c_void_p]
    library.rtlsdr_reset_buffer.restype = ctypes.c_int
    library.rtlsdr_read_sync.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.POINTER(ctypes.c_int),
    ]
    library.rtlsdr_read_sync.restype = ctypes.c_int
