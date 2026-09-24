import hashlib
import struct
import subprocess
import sys
from dataclasses import replace

import numpy as np
import pytest

from threebody.chaos import perturb
from threebody.keystream import (
    DEFAULT_KEYSTREAM,
    HASH_DOMAIN,
    Extractor,
    KeystreamConfig,
    capacity,
    extract_hashed,
    extract_raw,
    keystream,
    keystream_from_run,
    pack,
    quantize,
    samples_needed,
    sampling_window,
    state_vectors,
)
from threebody.presets import pythagorean
from threebody.seeding import DEFAULT_SEEDING, NONCE_SIZE, derive_bodies
from threebody.simulation import RunConfig, Trajectory, run

GOLDEN_SEED = hashlib.sha256(bytes([34])).digest()
GOLDEN_NONCE = bytes(NONCE_SIZE)
# recorded on macOS arm64 with Python 3.14.10, NumPy 2.5.4 and REBOUND 5.2.2. This only pins
# this machine; whether other machines agree is for the evaluation to find out
GOLDEN_FIRST_32 = {
    'hashed': 'e9f8a9d4b4e1100fd4d15060d5d634052c56e7441b37a235863867cf18127a38',
    'raw': '8ceb2837b596b90e3f7bf867b5bafef98d016cbe9e087ddc0afc645a1d173906',
}
SEEDED_RUN = """
import hashlib
from dataclasses import replace
from threebody.keystream import DEFAULT_KEYSTREAM, keystream
from threebody.seeding import DEFAULT_SEEDING, derive_bodies
seed = hashlib.sha256(bytes([34])).digest()
bodies = derive_bodies(seed, bytes(16), DEFAULT_SEEDING, DEFAULT_KEYSTREAM)
for extractor in ('hashed', 'raw'):
    config = replace(DEFAULT_KEYSTREAM, extractor=extractor)
    print(keystream(bodies, config, 256).hex())
"""


def config(
    fraction_bits: int = 40, extractor: Extractor = 'raw', low_bits: int = 8
) -> KeystreamConfig:
    return KeystreamConfig(
        warmup=1.0,
        duration=10.0,
        sample_interval=0.1,
        fraction_bits=fraction_bits,
        extractor=extractor,
        low_bits=low_bits,
    )


def test_state_vector_order_is_positions_then_velocities_then_distances() -> None:
    trajectory = Trajectory(
        times=np.array([0.0]),
        positions=np.array([[(0.0, 0.0, 0.0), (3.0, 4.0, 0.0), (0.0, 1.0, 2.0)]]),
        velocities=np.array([[(1.0, 2.0, 3.0), (4.0, 5.0, 6.0), (7.0, 8.0, 9.0)]]),
        energies=np.array([0.0]),
    )
    positions = [0, 0, 0, 3, 4, 0, 0, 1, 2]
    velocities = [1, 2, 3, 4, 5, 6, 7, 8, 9]
    distances = [5, np.sqrt(5.0), np.sqrt(22.0)]
    np.testing.assert_array_equal(state_vectors(trajectory), [positions + velocities + distances])


def test_state_vectors_have_one_row_of_twenty_one_per_sample() -> None:
    trajectory = run(pythagorean(), RunConfig(duration=1.0, sample_interval=0.1, warmup=1.0))
    states = state_vectors(trajectory)
    assert states.shape == (11, 21)
    assert states.dtype == np.float64


def test_quantize_floors_onto_the_fixed_point_grid() -> None:
    states = np.array([[1.5, -0.25, 0.1, -0.1]])
    quantized = quantize(states, config(fraction_bits=4))
    np.testing.assert_array_equal(quantized, [[24, -4, 1, -2]])
    assert quantized.dtype == np.int64


def test_quantize_is_exact_at_full_double_precision() -> None:
    states = np.array([[1.0 + 2.0**-52, -(1.0 + 2.0**-52)]])
    quantized = quantize(states, config(fraction_bits=52))
    np.testing.assert_array_equal(quantized, [[2**52 + 1, -(2**52 + 1)]])


def test_quantize_keeps_values_just_inside_int64() -> None:
    largest = (2.0**63 - 1024) / 2.0**10
    quantized = quantize(np.array([[largest, -largest]]), config(fraction_bits=10))
    np.testing.assert_array_equal(quantized, [[2**63 - 1024, -(2**63 - 1024)]])


@pytest.mark.parametrize('value', [2.0**53, -(2.0**53), np.inf, np.nan])
def test_quantize_rejects_values_outside_int64(value: float) -> None:
    with pytest.raises(ValueError, match='outside int64 at 10 fraction bits'):
        quantize(np.array([[0.0, value]]), config(fraction_bits=10))


def test_pack_writes_each_sample_as_little_endian_int64() -> None:
    packed = pack(np.array([[1, -2], [256, 0]], dtype=np.int64))
    assert packed == [
        b'\x01' + b'\x00' * 7 + b'\xfe' + b'\xff' * 7,
        b'\x00\x01' + b'\x00' * 6 + b'\x00' * 8,
    ]
    assert packed == [struct.pack('<2q', 1, -2), struct.pack('<2q', 256, 0)]


def test_pack_ignores_the_byte_order_of_its_input() -> None:
    values = [[1, -2, 2**40 + 3]]
    big_endian = np.array(values, dtype='>i8')
    assert pack(big_endian) == pack(np.array(values, dtype='<i8'))


def test_extract_raw_takes_low_bits_most_significant_first() -> None:
    quantized = np.array([[0b1011_0110, -1]], dtype=np.int64)
    assert extract_raw(quantized, config(low_bits=4)) == bytes([0b0110_1111])


def test_extract_raw_with_eight_low_bits_is_the_first_packed_byte_of_each_value() -> None:
    quantized = np.array([[1, -2, 2**40 + 0xAB], [-(2**33) - 1, 255, 256]], dtype=np.int64)
    expected = bytes(packed[offset] for packed in pack(quantized) for offset in range(0, 24, 8))
    assert extract_raw(quantized, config(low_bits=8)) == expected


def test_extract_raw_drops_a_trailing_partial_byte() -> None:
    quantized = np.array([[0b111, 0b000, 0b101]], dtype=np.int64)
    assert extract_raw(quantized, config(low_bits=3)) == bytes([0b1110_0010])


def test_extract_hashed_is_sha256_of_the_domain_and_each_packed_sample() -> None:
    quantized = np.array([[1, -2], [3, 4]], dtype=np.int64)
    first, second = pack(quantized)
    expected = (
        hashlib.sha256(HASH_DOMAIN + first).digest() + hashlib.sha256(HASH_DOMAIN + second).digest()
    )
    assert extract_hashed(quantized) == expected


def test_extract_hashed_repeats_the_block_for_a_repeated_state() -> None:
    blocks = extract_hashed(np.array([[5, 6], [7, 8], [5, 6]], dtype=np.int64))
    assert len(blocks) == 3 * 32
    assert blocks[:32] == blocks[64:]
    assert blocks[:32] != blocks[32:64]


@pytest.mark.parametrize(
    ('extractor', 'low_bits', 'n', 'samples'),
    [
        ('raw', 8, 0, 0),
        ('raw', 8, 21, 1),
        ('raw', 8, 22, 2),
        ('raw', 3, 63, 8),
        ('hashed', 8, 32, 1),
        ('hashed', 8, 33, 2),
    ],
)
def test_samples_needed_covers_n_bytes(
    extractor: Extractor, low_bits: int, n: int, samples: int
) -> None:
    assert samples_needed(config(extractor=extractor, low_bits=low_bits), n) == samples


@pytest.mark.parametrize('extractor', ['raw', 'hashed'])
def test_keystream_is_deterministic(extractor: Extractor) -> None:
    first = keystream(pythagorean(), config(extractor=extractor), 100)
    assert keystream(pythagorean(), config(extractor=extractor), 100) == first


@pytest.mark.parametrize('extractor', ['raw', 'hashed'])
@pytest.mark.parametrize('n', [0, 1, 15, 16, 31, 32, 33, 100])
def test_keystream_returns_exactly_n_bytes(extractor: Extractor, n: int) -> None:
    assert len(keystream(pythagorean(), config(extractor=extractor), n)) == n


@pytest.mark.parametrize('extractor', ['raw', 'hashed'])
def test_shorter_keystream_is_a_prefix_of_a_longer_one(extractor: Extractor) -> None:
    longer = keystream(pythagorean(), config(extractor=extractor), 100)
    assert keystream(pythagorean(), config(extractor=extractor), 40) == longer[:40]


@pytest.mark.parametrize('extractor', ['raw', 'hashed'])
def test_tiny_nudge_changes_the_keystream(extractor: Extractor) -> None:
    # measured at 40 fraction bits: nudges of 1e-15 or less leave the first 150 bytes alone,
    # since they are still under the 2**-40 grid step that early
    nudged = perturb(pythagorean(), 0, 'x', 1e-10)
    original = keystream(pythagorean(), config(extractor=extractor), 64)
    assert keystream(nudged, config(extractor=extractor), 64) != original


def test_raw_keystream_is_the_low_bits_of_the_quantized_states() -> None:
    raw = config(extractor='raw', low_bits=8)
    sampling = RunConfig(duration=0.9, sample_interval=0.1, warmup=1.0)
    quantized = quantize(state_vectors(run(pythagorean(), sampling)), raw)
    low_bytes = bytes(int(value) & 0xFF for value in quantized.reshape(-1))
    assert keystream(pythagorean(), raw, 210) == low_bytes


def test_hashed_keystream_starts_with_sha256_of_the_first_sample() -> None:
    hashed = config(extractor='hashed')
    first_sample = run(pythagorean(), RunConfig(duration=0.0, sample_interval=0.1, warmup=1.0))
    values = quantize(state_vectors(first_sample), hashed)[0]
    by_hand = hashlib.sha256(HASH_DOMAIN + struct.pack('<21q', *map(int, values))).digest()
    assert keystream(pythagorean(), hashed, 32) == by_hand


@pytest.mark.parametrize('extractor', ['raw', 'hashed'])
def test_keystream_from_a_window_run_matches_the_keystream(extractor: Extractor) -> None:
    short = replace(config(extractor=extractor), duration=2.0)
    from_run = keystream_from_run(run(pythagorean(), sampling_window(short)), short)
    assert len(from_run) == capacity(short)
    assert from_run == keystream(pythagorean(), short, capacity(short))


def test_capacity_is_the_whole_bytes_in_the_window() -> None:
    # 101 samples from t = 1 to 11
    assert capacity(config(extractor='raw', low_bits=8)) == 101 * 21
    assert capacity(config(extractor='raw', low_bits=3)) == 101 * 63 // 8
    assert capacity(config(extractor='hashed')) == 101 * 32


@pytest.mark.parametrize('extractor', ['raw', 'hashed'])
def test_keystream_fills_the_window_and_refuses_more(extractor: Extractor) -> None:
    short = replace(config(extractor=extractor), duration=1.0)
    assert len(keystream(pythagorean(), short, capacity(short))) == capacity(short)
    with pytest.raises(ValueError, match='more than the'):
        keystream(pythagorean(), short, capacity(short) + 1)


def seeded_keystreams(n: int) -> list[bytes]:
    bodies = derive_bodies(GOLDEN_SEED, GOLDEN_NONCE, DEFAULT_SEEDING, DEFAULT_KEYSTREAM)
    return [
        keystream(bodies, replace(DEFAULT_KEYSTREAM, extractor=extractor), n)
        for extractor in ('hashed', 'raw')
    ]


def test_seeded_keystream_matches_across_runs_in_one_process() -> None:
    assert seeded_keystreams(256) == seeded_keystreams(256)


def test_seeded_keystream_matches_in_a_fresh_interpreter() -> None:
    fresh = subprocess.run(
        [sys.executable, '-c', SEEDED_RUN], capture_output=True, text=True, check=True
    )
    assert fresh.stdout.split() == [stream.hex() for stream in seeded_keystreams(256)]


def test_seeded_keystream_matches_the_golden_bytes() -> None:
    hashed, raw = seeded_keystreams(32)
    assert hashed.hex() == GOLDEN_FIRST_32['hashed']
    assert raw.hex() == GOLDEN_FIRST_32['raw']


def test_recording_steps_leaves_the_golden_bytes_and_the_whole_keystream_as_they_were() -> None:
    bodies = derive_bodies(GOLDEN_SEED, GOLDEN_NONCE, DEFAULT_SEEDING, DEFAULT_KEYSTREAM)
    recorded = run(bodies, sampling_window(DEFAULT_KEYSTREAM), record_steps=True)
    assert len(recorded.steps.times) > len(recorded.times)
    for extractor in ('hashed', 'raw'):
        config = replace(DEFAULT_KEYSTREAM, extractor=extractor)
        stream = keystream_from_run(recorded, config)
        assert stream[:32].hex() == GOLDEN_FIRST_32[extractor]
        assert stream == keystream(bodies, config, capacity(config))
