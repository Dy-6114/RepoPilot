from sample_pkg.text_utils import parse_csv_ints


def test_parse_csv_ints_normal():
    assert parse_csv_ints("1, 2, 3") == [1, 2, 3]


def test_parse_csv_ints_empty_input():
    assert parse_csv_ints("") == []
    assert parse_csv_ints("   ") == []
