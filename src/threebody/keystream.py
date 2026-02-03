import hashlib
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from threebody.encounters import pair_distances
from threebody.simulation import Body, RunConfig, Trajectory, run, sample_times

INT64_LIMIT = 2.0**63
HASH_DOMAIN = b'threebody keystream sample v1'
STATE_SIZE = 15
HASH_SIZE = 32

Extractor = Literal['raw', 'hashed']


@dataclass(frozen=True)
class KeystreamConfig:
    warmup: float
    duration: float
    sample_interval: float
    fraction_bits: int
    extractor: Extractor
    low_bits: int


DEFAULT_KEYSTREAM = KeystreamConfig(
    warmup=10.0,
    duration=50.0,
    sample_interval=0.1,
    fraction_bits=40,
    extractor='hashed',
    low_bits=8,
)


def sampling_window(config: KeystreamConfig) -> RunConfig:
    return RunConfig(
        duration=config.duration,
        sample_interval=config.sample_interval,
        warmup=config.warmup,
    )


def state_vectors(trajectory: Trajectory) -> NDArray[np.float64]:
    # x1 y1 x2 y2 x3 y3, the velocities in the same order, then distances 12, 13, 23; z is left
    # out while derived orbits stay in the plane
    samples = len(trajectory.times)
    return np.concatenate(
        [
            trajectory.positions[..., :2].reshape(samples, -1),
            trajectory.velocities[..., :2].reshape(samples, -1),
            pair_distances(trajectory),
        ],
        axis=1,
        dtype=np.float64,
    )


def quantize(states: NDArray[np.float64], config: KeystreamConfig) -> NDArray[np.int64]:
    # ldexp and floor have no rounding error in float64, so this is reproducible bit for bit
    scaled = np.floor(np.ldexp(states, config.fraction_bits))
    # raise instead of wrapping or clipping, either of which would quietly change the keystream
    if not np.all(np.abs(scaled) < INT64_LIMIT):
        raise ValueError(f'state value outside int64 at {config.fraction_bits} fraction bits')
    return scaled.astype(np.int64)


def pack(quantized: NDArray[np.int64]) -> list[bytes]:
    little_endian = quantized.astype('<i8')
    return [sample.tobytes() for sample in little_endian]


def extract_raw(quantized: NDArray[np.int64], config: KeystreamConfig) -> bytes:
    # the nudge sweep in chaos.ipynb found that below about 1e-10 (2**-33) the state stops
    # following the dynamics after close passes, so bits under that are numerical error, not chaos
    shifts = np.arange(config.low_bits - 1, -1, -1, dtype=np.int64)
    bits = ((quantized[..., np.newaxis] >> shifts) & 1).astype(np.uint8).reshape(-1)
    # packbits would pad a trailing partial byte with zeros, so drop it instead
    whole_bytes = len(bits) // 8
    return np.packbits(bits[: whole_bytes * 8], bitorder='big').tobytes()


def extract_hashed(quantized: NDArray[np.int64]) -> bytes:
    # no counter, so a repeated state repeats its block and the hash adds no variety of its own
    return b''.join(hashlib.sha256(HASH_DOMAIN + sample).digest() for sample in pack(quantized))


def bits_per_sample(config: KeystreamConfig) -> int:
    return STATE_SIZE * config.low_bits if config.extractor == 'raw' else 8 * HASH_SIZE


def samples_needed(config: KeystreamConfig, n: int) -> int:
    return -(-8 * n // bits_per_sample(config))


def capacity(config: KeystreamConfig) -> int:
    return len(sample_times(sampling_window(config))) * bits_per_sample(config) // 8


def keystream_from_run(trajectory: Trajectory, config: KeystreamConfig) -> bytes:
    quantized = quantize(state_vectors(trajectory), config)
    if config.extractor == 'raw':
        return extract_raw(quantized, config)
    return extract_hashed(quantized)


def keystream(bodies: list[Body], config: KeystreamConfig, n: int) -> bytes:
    # validation only covers the window, so nothing past it can be trusted
    if n > capacity(config):
        raise ValueError(f'{n} bytes is more than the {capacity(config)} the window holds')
    samples = samples_needed(config, n)
    if samples == 0:
        return b''
    # stop at the last sample the n bytes need, on the same grid a longer run would use
    sampling = RunConfig(
        duration=(samples - 1) * config.sample_interval,
        sample_interval=config.sample_interval,
        warmup=config.warmup,
    )
    return keystream_from_run(run(bodies, sampling), config)[:n]
