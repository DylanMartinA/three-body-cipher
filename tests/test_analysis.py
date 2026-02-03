import hashlib
import json
import math
from dataclasses import replace

import numpy as np
import pytest
from numpy.typing import NDArray

from threebody.analysis import (
    EVALUATION_NONCE,
    autocorrelation,
    bit_difference,
    byte_chi_square,
    byte_histogram,
    config_distance,
    energy_drift,
    environment,
    flip_bit,
    markdown_table,
    matching_prefix,
    monobit,
    quick_configs,
    recover_with_reused_nonce,
    results_json,
    runs,
    stat_battery,
    stream_bits,
    summarize,
    window_keystreams,
)
from threebody.cipher import encrypt
from threebody.config_files import DEFAULT_PARAMS
from threebody.keystream import DEFAULT_KEYSTREAM, capacity, keystream, sampling_window
from threebody.presets import pythagorean
from threebody.seeding import DEFAULT_SEEDING, derive_bodies, internal_energy
from threebody.simulation import Body, Trajectory, run


def test_byte_histogram_counts_every_value() -> None:
    counts = byte_histogram(bytes([0, 7, 0, 255]))
    assert counts.shape == (256,)
    assert (counts[0], counts[7], counts[255]) == (2, 1, 1)
    assert counts.sum() == 4


def test_byte_histogram_of_an_empty_stream_is_all_zeros() -> None:
    np.testing.assert_array_equal(byte_histogram(b''), np.zeros(256))


def test_chi_square_of_a_perfectly_even_stream_is_zero() -> None:
    result = byte_chi_square(bytes(range(256)) * 4)
    assert result.statistic == 0.0
    assert result.p_value == 1.0


def test_chi_square_statistic_by_hand() -> None:
    # 512 bytes, so 2 of each value expected; 0 comes up 3 times and 1 once, (1 + 1) / 2
    stream = bytearray(range(256)) * 2
    stream[1] = 0
    assert byte_chi_square(bytes(stream)).statistic == 1.0


def test_chi_square_uses_255_degrees_of_freedom() -> None:
    # 100 of each value expected, half the values 11 over and half 11 under: 256 * 121 / 100
    stream = bytes(value for value in range(256) for _ in range(111 if value < 128 else 89))
    result = byte_chi_square(stream)
    assert result.statistic == pytest.approx(309.76)
    # the Wilson-Hilferty approximation at 255 degrees of freedom gives 0.0107
    assert result.p_value == pytest.approx(0.0107, abs=2e-4)


def test_chi_square_rejects_a_single_repeated_byte() -> None:
    # all 256 bytes land on one value: (256 - 1)**2 / 1 plus 255 empty values at 1 each
    result = byte_chi_square(bytes(256))
    assert result.statistic == 65280.0
    assert result.p_value < 1e-100


def bits_of(text: str) -> NDArray[np.uint8]:
    return np.array([int(char) for char in text], dtype=np.uint8)


# the worked examples in NIST SP 800-22 rev 1a; the long one is the first 100 bits of pi
NIST_SHORT_MONOBIT = '1011010101'
NIST_SHORT_RUNS = '1001101011'
NIST_PI_100 = (
    '11001001000011111101101010100010001000010110100011'
    '00001000110100110001001100011001100010100010111000'
)


def test_stream_bits_unpacks_most_significant_bit_first() -> None:
    np.testing.assert_array_equal(
        stream_bits(bytes([0b1000_0001, 0x0F])), bits_of('1000000100001111')
    )


def test_monobit_matches_the_nist_short_example() -> None:
    result = monobit(bits_of(NIST_SHORT_MONOBIT))
    assert result.statistic == pytest.approx(0.632455532)
    assert result.p_value == pytest.approx(0.527089, abs=1e-6)


def test_monobit_matches_the_nist_pi_example() -> None:
    result = monobit(bits_of(NIST_PI_100))
    assert result.statistic == pytest.approx(1.6)
    assert result.p_value == pytest.approx(0.109599, abs=1e-6)


def test_monobit_of_balanced_bits_is_one() -> None:
    assert monobit(bits_of('0110')).p_value == 1.0


def test_runs_matches_the_nist_short_example() -> None:
    result = runs(bits_of(NIST_SHORT_RUNS))
    assert result.statistic == 7
    assert result.p_value == pytest.approx(0.147232, abs=1e-6)


def test_runs_matches_the_nist_pi_example() -> None:
    result = runs(bits_of(NIST_PI_100))
    assert result.statistic == 52
    assert result.p_value == pytest.approx(0.500798, abs=1e-6)


def test_runs_fails_outright_when_the_ones_are_too_far_off_half() -> None:
    # 7 ones in 10 is 0.2 off half, and the cutoff is 2 / sqrt(10), about 0.63, so this one runs
    assert runs(bits_of('1110111010')).p_value > 0.0
    # 90 ones in 100 is 0.4 off half against a cutoff of 0.2
    result = runs(bits_of('1' * 90 + '0' * 10))
    assert result.statistic == 2
    assert result.p_value == 0.0


def test_autocorrelation_by_hand() -> None:
    # pairs 10, 01, 11, 10: 3 of 4 differ, so 2 * (3 - 2) / sqrt(4)
    result = autocorrelation(bits_of('10110'), 1)
    assert result.statistic == 1.0
    assert result.p_value == pytest.approx(0.317311, abs=1e-6)


def test_autocorrelation_matches_the_handbook_example() -> None:
    # Handbook of Applied Cryptography example 5.32: 160 bits, A(8) = 100, X5 = 3.8933
    bits = bits_of('1110001100010001010011101111001001001001' * 4)
    assert autocorrelation(bits, 8).statistic == pytest.approx(3.8933, abs=1e-4)


def test_autocorrelation_sign_follows_agreement() -> None:
    bits = bits_of('1100' * 64)
    # two apart, every pair differs; four apart, every pair agrees
    assert autocorrelation(bits, 2).statistic == pytest.approx(np.sqrt(254))
    assert autocorrelation(bits, 4).statistic == pytest.approx(-np.sqrt(252))
    assert autocorrelation(bits, 2).p_value < 1e-50
    assert autocorrelation(bits, 4).p_value < 1e-50


SMALL_LAGS = list(range(1, 17))
# known-good random input, a fixed draw so the test is deterministic
REFERENCE = hashlib.shake_256(b'threebody stats reference').digest(8192)


def battery_p_values(stream: bytes) -> dict[str, float]:
    return {name: result.p_value for name, result in stat_battery(stream, SMALL_LAGS).items()}


def test_battery_runs_every_test_once() -> None:
    names = list(stat_battery(REFERENCE, [1, 120]))
    assert names == ['chi-square', 'monobit', 'runs', 'autocorrelation 1', 'autocorrelation 120']


def test_battery_matches_the_tests_run_one_by_one() -> None:
    battery = stat_battery(REFERENCE, [3])
    bits = stream_bits(REFERENCE)
    assert battery['chi-square'] == byte_chi_square(REFERENCE)
    assert battery['monobit'] == monobit(bits)
    assert battery['runs'] == runs(bits)
    assert battery['autocorrelation 3'] == autocorrelation(bits, 3)


def test_shake_reference_passes_every_test() -> None:
    p_values = battery_p_values(REFERENCE)
    # a single good stream fails each test at 0.01 about 1 time in 100, and with 19 tests one
    # miss is likely; this draw has lag 12 at 0.0074, so the bar for one stream is 0.001
    assert min(p_values.values()) > 0.001


@pytest.mark.parametrize('constant', [0x00, 0xFF], ids=['zeros', 'ones'])
def test_constant_input_fails_every_test(constant: int) -> None:
    p_values = battery_p_values(bytes([constant]) * 8192)
    assert max(p_values.values()) < 1e-10


def test_alternating_bits_fool_only_monobit() -> None:
    p_values = battery_p_values(b'\x55' * 8192)
    # exactly half ones, so monobit sees a perfect stream
    assert p_values.pop('monobit') == 1.0
    assert max(p_values.values()) < 1e-10


def test_byte_counter_is_caught_only_at_whole_byte_lags() -> None:
    p_values = battery_p_values(bytes(range(256)) * 32)
    # every value equally often and every bit position balanced over the cycle
    assert p_values['chi-square'] == 1.0
    assert p_values['monobit'] == 1.0
    # neighboring bytes differ in a few low bits, so bits 8 and 16 apart mostly agree
    assert p_values.pop('autocorrelation 8') < 1e-10
    assert p_values.pop('autocorrelation 16') < 1e-10
    assert min(p_values.values()) > 0.9


def test_summarize_counts_passes_at_one_percent() -> None:
    summary = summarize([0.009, 0.01, 0.5, 0.0])
    assert (summary.streams, summary.passed) == (4, 2)


def test_summarize_takes_the_nist_minimum_pass_count() -> None:
    # 0.99 - 3 * sqrt(0.99 * 0.01 / 100) is 0.96015, so 96 of 100 is one short
    assert summarize([0.5] * 100).min_passed == 97


def test_summarize_checks_the_p_values_are_spread_evenly() -> None:
    even = [(bin_index + 0.5) / 10 for bin_index in range(10)] * 10
    assert summarize(even).uniformity_p == 1.0
    # all in one bin: (100 - 10)**2 / 10 plus nine empty bins at 10 each, 900 on 9 degrees
    assert summarize([0.55] * 100).uniformity_p < 1e-100


def test_quick_configs_skip_seeds_that_need_more_attempts() -> None:
    # measured: seed 0 of this label is accepted at counter 3, seeds 1 and 2 at 0 and 1
    configs = quick_configs('evaluation', 2, 2)
    seeds = [hashlib.shake_256(f'evaluation {index}'.encode()).digest(32) for index in (1, 2)]
    assert [seed for seed, _ in configs] == seeds
    for seed, bodies in configs:
        assert bodies == derive_bodies(seed, EVALUATION_NONCE, DEFAULT_SEEDING, DEFAULT_KEYSTREAM)


def trajectory_with_energies(energies: list[float]) -> Trajectory:
    samples = len(energies)
    zeros = np.zeros((samples, 3, 2))
    return Trajectory(
        times=np.arange(samples, dtype=np.float64),
        positions=zeros,
        velocities=zeros,
        energies=np.array(energies),
    )


def test_energy_drift_is_the_largest_relative_change() -> None:
    initial = internal_energy(pythagorean())
    trajectory = trajectory_with_energies([initial, 1.5 * initial, 0.9 * initial])
    assert energy_drift(pythagorean(), trajectory) == pytest.approx(0.5)


def test_energy_drift_counts_a_change_before_the_first_sample() -> None:
    # a window that starts after the warm-up, already at twice the starting energy
    initial = internal_energy(pythagorean())
    trajectory = trajectory_with_energies([2 * initial, 2 * initial])
    assert energy_drift(pythagorean(), trajectory) == pytest.approx(1.0)


def test_environment_names_the_versions_the_results_depend_on() -> None:
    assert set(environment()) == {'python', 'numpy', 'rebound', 'platform'}


def test_results_json_puts_each_list_on_one_line() -> None:
    report: dict[str, object] = {'name': 'raw', 'tests': {'runs': {'p_values': [0.5, 0.25]}}}
    text = results_json(report)
    assert '"p_values": [0.5, 0.25]' in text
    assert json.loads(text) == report
    assert text.endswith('}\n')


def test_window_keystreams_are_both_extractors_over_the_whole_window() -> None:
    bodies = derive_bodies(bytes(32), EVALUATION_NONCE, DEFAULT_SEEDING, DEFAULT_KEYSTREAM)
    window = replace(DEFAULT_KEYSTREAM, warmup=2.0, duration=5.0)
    streams = window_keystreams(run(bodies, sampling_window(window)), window)
    assert set(streams) == {'raw', 'hashed'}
    for extractor in ('raw', 'hashed'):
        config = replace(window, extractor=extractor)
        assert streams[extractor] == keystream(bodies, config, capacity(config))


def test_flip_bit_counts_from_the_lowest_bit_of_the_first_byte() -> None:
    seed = bytes(4)
    assert flip_bit(seed, 0) == b'\x01\x00\x00\x00'
    assert flip_bit(seed, 7) == b'\x80\x00\x00\x00'
    assert flip_bit(seed, 9) == b'\x00\x02\x00\x00'
    assert flip_bit(flip_bit(seed, 30), 30) == seed


def test_bit_difference_is_the_fraction_of_bits_that_differ() -> None:
    assert bit_difference(b'\x00\x00', b'\x00\x00') == 0.0
    assert bit_difference(b'\x0f\x00', b'\x00\x01') == 5 / 16
    assert bit_difference(b'\x00', b'\xff') == 1.0


def test_matching_prefix_counts_the_identical_leading_bytes() -> None:
    assert matching_prefix(b'abcd', b'abxd') == 2
    assert matching_prefix(b'abcd', b'xbcd') == 0
    assert matching_prefix(b'abcd', b'abcd') == 4


def test_config_distance_covers_every_value() -> None:
    first = [Body(mass=1.0, x=0.0, y=0.0, z=0.0, vx=0.0, vy=0.0, vz=0.0)] * 3
    second = [replace(first[0], x=2.0), replace(first[1], vz=1.0), replace(first[2], mass=5.0)]
    # 2, 1 and 4 apart
    assert config_distance(first, second) == math.sqrt(21.0)


def test_markdown_table_has_a_header_rule_and_one_line_per_row() -> None:
    table = markdown_table(['a', 'b'], [['1', '2'], ['3', '4']])
    assert table == '| a | b |\n| --- | --- |\n| 1 | 2 |\n| 3 | 4 |\n'


# a short window derives in milliseconds, as in the cipher tests
SHORT_PARAMS = replace(
    DEFAULT_PARAMS, keystream=replace(DEFAULT_KEYSTREAM, warmup=1.0, duration=2.0)
)
KNOWN_MESSAGE = b'Invoice 2291: pay 400 to account 77-1043 by Friday.'
SECRET_MESSAGE = b'The meeting moved to the warehouse on Pier 9 at six.'


def test_reused_nonce_gives_up_the_second_plaintext() -> None:
    seed = hashlib.shake_256(b'reuse attack seed').digest(32)
    known = encrypt(seed, EVALUATION_NONCE, KNOWN_MESSAGE, SHORT_PARAMS)
    secret = encrypt(seed, EVALUATION_NONCE, SECRET_MESSAGE, SHORT_PARAMS)
    # no seed and no simulation, only the two ciphertexts and one known plaintext
    recovered = recover_with_reused_nonce(known, KNOWN_MESSAGE, secret)
    assert recovered == SECRET_MESSAGE[: len(KNOWN_MESSAGE)]


def test_reused_nonce_recovers_as_far_as_the_known_plaintext_reaches() -> None:
    seed = hashlib.shake_256(b'reuse attack seed').digest(32)
    known = encrypt(seed, EVALUATION_NONCE, KNOWN_MESSAGE, SHORT_PARAMS)
    secret = encrypt(seed, EVALUATION_NONCE, SECRET_MESSAGE, SHORT_PARAMS)
    assert recover_with_reused_nonce(known, KNOWN_MESSAGE[:10], secret) == SECRET_MESSAGE[:10]


def test_recovery_refuses_ciphertexts_with_different_nonces() -> None:
    seed = hashlib.shake_256(b'reuse attack seed').digest(32)
    other_nonce = bytes(15) + b'\x01'
    known = encrypt(seed, EVALUATION_NONCE, KNOWN_MESSAGE, SHORT_PARAMS)
    secret = encrypt(seed, other_nonce, SECRET_MESSAGE, SHORT_PARAMS)
    with pytest.raises(ValueError, match='the nonces differ'):
        recover_with_reused_nonce(known, KNOWN_MESSAGE, secret)
