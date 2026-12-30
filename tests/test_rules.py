from datetime import datetime

from app.rules import odometer_gap, overlaps


def at(hour):
    return datetime(2025, 1, 1, hour)


def test_touching_intervals_do_not_overlap():
    assert not overlaps(at(9), at(17), at(17), at(19))


def test_nested_and_partial_intervals_overlap():
    assert overlaps(at(9), at(18), at(10), at(11))
    assert overlaps(at(13), at(15), at(9), at(14))


def test_open_interval():
    assert overlaps(at(9), None, at(20), at(21))
    assert overlaps(at(20), at(21), at(9), None)
    assert not overlaps(at(18), None, at(9), at(12))


def test_odometer_tolerance():
    assert not odometer_gap(1100, 1100)
    assert not odometer_gap(1100, 1105)
    assert odometer_gap(1100, 1106)
    assert odometer_gap(1100, 1099)