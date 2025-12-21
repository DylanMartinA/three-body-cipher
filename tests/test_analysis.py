import numpy as np
import pytest

from threebody.analysis import byte_chi_square, byte_histogram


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
