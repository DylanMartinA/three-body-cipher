import hashlib

import numpy as np
import pytest
from numpy.typing import NDArray

from threebody.analysis import (
    autocorrelation,
    byte_chi_square,
    byte_histogram,
    monobit,
    runs,
    stat_battery,
    stream_bits,
)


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
