import pytest

from plan_logic import (exercise_total, format_exercise, parse_amount, parse_distance,
                        plan_total, section_total, serialize_plan)


def ex(amount='4x', distance='100m', description='Freestyle', rest='20s'):
    return {'amount': amount, 'distance': distance, 'description': description, 'rest_time': rest}


@pytest.mark.parametrize('text, expected', [('200m', 200), ('200', 200), (' 50 m ', 50), ('1500M'.lower(), 1500)])
def test_parse_distance(text, expected):
    assert parse_distance(text) == expected


@pytest.mark.parametrize('text', ['', 'abc', 'm', '2.5m'])
def test_parse_distance_invalid(text):
    with pytest.raises(ValueError):
        parse_distance(text)


@pytest.mark.parametrize('text, expected', [('4', 4), ('4x', 4), ('4 x', 4), (' 12x ', 12)])
def test_parse_amount(text, expected):
    assert parse_amount(text) == expected


@pytest.mark.parametrize('text', ['', 'x4', 'four'])
def test_parse_amount_invalid(text):
    with pytest.raises(ValueError):
        parse_amount(text)


def test_exercise_total():
    assert exercise_total(ex('4x', '100m')) == 400
    assert exercise_total(ex('1', '1500m')) == 1500


def test_exercise_total_invalid_returns_none():
    assert exercise_total(ex(amount='lots')) is None
    assert exercise_total(ex(distance='far')) is None
    assert exercise_total({'amount': '4'}) is None          # missing key
    assert exercise_total({'amount': None, 'distance': '100m'}) is None


def test_section_and_plan_totals_skip_invalid_lines():
    section_a = [ex('4x', '100m'), ex('bad', '100m'), ex('2x', '50m')]
    section_b = [ex('1', '400m')]
    assert section_total(section_a) == 500
    assert section_total([]) == 0
    assert plan_total([section_a, section_b, []]) == 900


def test_serialize_plan_drops_empty_sections_invalid_lines_and_extra_keys():
    good = dict(ex('4x', '100m'), frame='<tk widget>')
    data, total = serialize_plan([[good, ex('bad', '1m')], [], [ex('1', '400m', 'Kick')]])
    assert total == 800
    assert data == [
        {'exercises': [ex('4x', '100m')], 'total': 400},
        {'exercises': [ex('1', '400m', 'Kick')], 'total': 400},
    ]


def test_serialize_plan_empty():
    assert serialize_plan([]) == ([], 0)
    assert serialize_plan([[ex('x', 'y')]]) == ([], 0)


def test_format_exercise():
    assert format_exercise(ex('4x', '100m', 'Kick', '15s')) == '4x x 100m Kick (Rest: 15s)'
