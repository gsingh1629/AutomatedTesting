#!/usr/bin/env python3
"""
Capture the system default (or selected) microphone and report when RMS exceeds a threshold.

Threshold guidance: raise ``--threshold`` in a noisy room; lower it if quiet sounds are missed.
Typical float32 RMS for silence is near 0; speech often lands around 0.01–0.05 depending on gain.
"""
from __future__ import annotations

import argparse
import logging
import sys
import time
from dataclasses import dataclass
from typing import Any, Sequence

import numpy as np
import sounddevice as sd
from numpy.typing import NDArray

__version__ = "1.0.0"

LOGGER = logging.getLogger(__name__)

DEFAULT_THRESHOLD = 0.02
DEFAULT_BLOCKSIZE = 1024
DEFAULT_COOLDOWN_S = 0.35

EXIT_OK = 0
EXIT_ERROR = 1


@dataclass(frozen=True)
class ListenSettings:
    """Validated runtime configuration for the microphone listener."""

    threshold: float
    device: int | None
    blocksize: int
    samplerate: int | None
    cooldown_s: float


def configure_logging(level: int) -> None:
    """Configure process-wide logging for CLI use (idempotent if handlers already exist)."""
    root = logging.getLogger()
    if root.handlers:
        root.setLevel(level)
        return
    logging.basicConfig(
        level=level,
        format="%(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )


def rms_level(block: NDArray[Any]) -> float:
    """
    Compute the root-mean-square level of an audio block.

    For multi-channel frames, RMS is taken over all samples (energy in one block).
    """
    if block.size == 0:
        return 0.0
    x = np.asarray(block, dtype=np.float64)
    return float(np.sqrt(np.mean(np.square(x))))


def list_input_devices() -> None:
    """Log all input-capable devices and mark the system default input."""
    devices = sd.query_devices()
    default_in, _ = sd.default.device
    LOGGER.info("Input-capable devices (index: name):")
    for index, dev in enumerate(devices):
        if int(dev["max_input_channels"]) > 0:
            mark = " (default input)" if index == default_in else ""
            LOGGER.info("  %s: %s%s", index, dev["name"], mark)


def _parse_log_level(value: str) -> int:
    level = getattr(logging, value.upper(), None)
    if not isinstance(level, int):
        raise argparse.ArgumentTypeError(
            f"Invalid log level {value!r}; choose DEBUG, INFO, WARNING, or ERROR."
        )
    return level


def _positive_int(name: str, value: int) -> int:
    if value < 1:
        raise argparse.ArgumentTypeError(f"{name} must be >= 1, got {value}.")
    return value


def _non_negative_int(name: str, value: int) -> int:
    if value < 0:
        raise argparse.ArgumentTypeError(f"{name} must be >= 0, got {value}.")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="listen_microphone",
        description=(
            "Open an audio input device and log when captured RMS exceeds a threshold."
        ),
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
        epilog=(
            "Examples:\n"
            "  %(prog)s\n"
            "  %(prog)s --threshold 0.04 --device 1\n"
            "  %(prog)s --list-devices\n"
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "--log-level",
        type=_parse_log_level,
        default=logging.INFO,
        metavar="LEVEL",
        help="Logging level: DEBUG, INFO, WARNING, or ERROR.",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=DEFAULT_THRESHOLD,
        help="RMS level at or above which a block counts as sound.",
    )
    parser.add_argument(
        "--device",
        type=lambda v: _non_negative_int("--device", int(v)),
        default=None,
        metavar="INDEX",
        help="Input device index (omit for system default). Use --list-devices.",
    )
    parser.add_argument(
        "--blocksize",
        type=lambda v: _positive_int("--blocksize", int(v)),
        default=DEFAULT_BLOCKSIZE,
        metavar="N",
        help="Frames per read; smaller reacts faster but uses more CPU.",
    )
    parser.add_argument(
        "--samplerate",
        type=lambda v: _positive_int("--samplerate", int(v)),
        default=None,
        metavar="HZ",
        help="Sample rate in Hz (omit to use the device default).",
    )
    parser.add_argument(
        "--cooldown",
        type=float,
        default=DEFAULT_COOLDOWN_S,
        metavar="SECONDS",
        help="Minimum time between detection log lines (debounce).",
    )
    parser.add_argument(
        "--list-devices",
        action="store_true",
        help="List input devices and exit.",
    )
    return parser


def _open_input_stream(settings: ListenSettings) -> sd.InputStream:
    kwargs: dict[str, Any] = {
        "device": settings.device,
        "channels": 1,
        "dtype": "float32",
        "blocksize": settings.blocksize,
    }
    if settings.samplerate is not None:
        kwargs["samplerate"] = settings.samplerate
    return sd.InputStream(**kwargs)


def listen_loop(settings: ListenSettings) -> None:
    """Block until interrupted; logs each debounced sound detection."""
    last_detection_log_s = 0.0
    overflow_warnings = 0

    LOGGER.info(
        "Listening (Ctrl+C to stop). threshold=%s cooldown=%ss device=%s blocksize=%s",
        settings.threshold,
        settings.cooldown_s,
        settings.device if settings.device is not None else "default",
        settings.blocksize,
    )

    with _open_input_stream(settings) as stream:
        LOGGER.debug("Stream samplerate=%s Hz", int(stream.samplerate))

        while True:
            data, overflowed = stream.read(settings.blocksize)
            if overflowed:
                overflow_warnings += 1
                LOGGER.warning(
                    "Input overflow (samples dropped). count=%s",
                    overflow_warnings,
                )

            level = rms_level(data)
            now = time.monotonic()
            if level >= settings.threshold and (now - last_detection_log_s) >= settings.cooldown_s:
                LOGGER.info(
                    "Sound detected: rms=%.5f threshold=%.5f",
                    level,
                    settings.threshold,
                )
                last_detection_log_s = now
            else:
                LOGGER.debug("rms=%.5f", level)


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    configure_logging(args.log_level)

    if args.list_devices:
        list_input_devices()
        return EXIT_OK

    if args.threshold <= 0:
        parser.error("--threshold must be positive.")
    if args.cooldown < 0:
        parser.error("--cooldown must be non-negative.")

    settings = ListenSettings(
        threshold=float(args.threshold),
        device=int(args.device) if args.device is not None else None,
        blocksize=int(args.blocksize),
        samplerate=int(args.samplerate) if args.samplerate is not None else None,
        cooldown_s=float(args.cooldown),
    )

    try:
        listen_loop(settings)
    except KeyboardInterrupt:
        LOGGER.info("Stopped by user.")
        return EXIT_OK
    except sd.PortAudioError as exc:
        LOGGER.error("Audio backend error: %s", exc)
        LOGGER.error(
            "If PortAudio is missing on macOS, try: brew install portaudio "
            "then reinstall this project's Python dependencies."
        )
        return EXIT_ERROR

    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
