"""R61: values of ``meta`` the coverage of the Haystack components left out."""

import datetime
import decimal

import pytest

pytest.importorskip("haystack")

from haystack import Document

from polanon import InMemoryMappingStore
from polanon.integrations.haystack import PolanonDocumentMasker

PESEL = "50810112354"


@pytest.fixture
def masker(monkeypatch):
    monkeypatch.setenv("POLANON_KEY", bytes(range(32)).hex())
    return PolanonDocumentMasker(store=InMemoryMappingStore())


def _meta(masker, meta):
    return masker.run(documents=[Document(content="Umowa.", meta=meta)])["documents"][0].meta


@pytest.mark.parametrize("field", ["first_name", "imie", "vorname"])
def test_a_first_name_alone_is_masked_under_a_field_for_one(masker, field):
    assert _meta(masker, {field: "Bartosz"})[field].startswith("<OSOBA_")


def test_bytes_that_hold_text_are_masked_and_a_picture_s_are_kept(masker):
    picture = b"\x89PNG\r\n\x1a\n\x00\x81"
    meta = _meta(
        masker,
        {
            "utf8": f"Żółw, PESEL {PESEL}".encode(),
            "cp1250": f"Żółw, PESEL {PESEL}".encode("cp1250"),
            "obraz": picture,
        },
    )
    assert PESEL not in repr(meta)
    assert "<PESEL_" in repr(meta["utf8"])
    assert "<PESEL_" in repr(meta["cp1250"])
    assert meta["obraz"] == picture


def test_numbers_that_are_none_and_values_of_another_kind_are_kept(masker):
    meta = {
        "pesel": decimal.Decimal("NaN"),
        "telefon": float("inf"),
        "pora": datetime.time(12, 30),
        "zespolona": complex(1, 2),
    }
    kept = _meta(masker, meta)
    assert kept["pesel"].is_nan()
    assert (kept["telefon"], kept["pora"], kept["zespolona"]) == (
        meta["telefon"],
        meta["pora"],
        meta["zespolona"],
    )


def test_a_birth_date_with_an_hour_keeps_no_part_of_the_date(masker):
    held = _meta(masker, {"data_urodzenia": datetime.datetime(1985, 3, 12, 14, 30)})
    assert "1985" not in repr(held)
