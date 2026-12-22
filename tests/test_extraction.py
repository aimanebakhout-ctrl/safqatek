import json

import pytest

from app import extraction, verification
from app.ingestion import Page

PAGE = "Le concurrent doit justifier de 1,6 MDH. Il ne doit pas sous-traiter le lot principal."


def test_quote_numbers_are_exact():
    assert verification.verify_quote("justifier de 1,6 MDH", PAGE)
    assert not verification.verify_quote("justifier de 1,5 MDH", PAGE)


def test_quote_cannot_drop_a_negation():
    assert not verification.verify_quote("Il doit sous-traiter le lot principal", PAGE)


@pytest.mark.parametrize("raw,value", [
    ("1,5 MDH", 1_500_000), ("1 500 000,00 DH", 1_500_000), ("1.500.000 DH", 1_500_000),
    ("au moins deux", 2), ("5 dernières années", 5), ("2 millions de dirhams", 2_000_000),
])
def test_parse_value(raw, value):
    assert verification.parse_value(raw) == value


def test_wrong_llm_value_is_rejected():
    params = {"min_amount_mad": {"brut": "1,6 MDH", "valeur": 1_500_000}}
    assert verification.verify_params(params, "un montant de 1,6 MDH") == ({}, ["min_amount_mad"])


def test_windows_overlap_by_one_page():
    pages = [Page(i, "", "natif") for i in range(1, 12)]
    assert [[p.num for p in w] for w in extraction.windows(pages, 5)] == [
        [1, 2, 3, 4, 5], [5, 6, 7, 8, 9], [9, 10, 11]]


def test_invalid_llm_output_is_rejected_after_one_retry():
    class Broken:
        calls = 0

        def extract(self, _pages):
            self.calls += 1
            return json.dumps({"unexpected": True})

    provider = Broken()
    with pytest.raises(ValueError):
        extraction.extract_window(provider, [Page(1, "x", "natif")])
    assert provider.calls == 2


def test_amount_split_across_lines_is_verified():
    assert verification.verify_quote("un montant de 500 000 DH", "un montant de 500\n000 DH exigé")
