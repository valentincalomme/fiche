from price_list import price_list
from shop import supplier


def test_a_book_without_a_price_is_left_out() -> None:
    assert price_list(supplier.at("tests/data")) == {"Frankenstein": 8.5}
