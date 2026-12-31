"""An error says which guard, which file and which message it is about, and quotes none of them."""

import asyncio
import os
import traceback

import pytest

from polanon import (
    Anonymizer,
    Guard,
    InMemoryMappingStore,
    MaskingUnavailableError,
    Pseudonyms,
    Span,
)
from polanon import __main__ as cli
from polanon.docs import UnsupportedFileError, mask_file, mask_files
from polanon.types import failure_of, noted

SURNAME = "Wichrowski"
TEXT = f"Umowę podpisał {SURNAME}."


class Broken(Guard):
    """Fails as a guard with a bug does: with an error that quotes what it was reading."""

    name = "umowy"

    def detect(self, text, enabled):
        if SURNAME in text:
            raise KeyError(text)
        return []


class BrokenReview(Broken):
    """Fails in the second look a built-in guard takes at what the others found."""

    def detect(self, text, enabled):
        return []

    def _review(self, text, spans, others):
        raise KeyError(text)


class Named(Guard):
    name = "nazwisko"

    def detect(self, text, enabled):
        at = text.find(SURNAME)
        return [Span(at, at + len(SURNAME), "PERSON")] if at >= 0 else []


@pytest.fixture(params=[Broken, BrokenReview])
def broken(request):
    return Anonymizer([Named(), request.param()])


def notes_of(exc):
    return getattr(exc, "__notes__", [])


def test_a_guard_s_own_error_comes_through_with_a_note_of_the_guard(broken):
    with pytest.raises(KeyError) as sync:
        broken.anonymize_sync(TEXT)
    with pytest.raises(KeyError) as awaited:
        asyncio.run(broken.anonymize(TEXT))
    for caught in (sync, awaited):
        assert notes_of(caught.value) == ["raised in the polanon guard 'umowy'"]


def test_a_refusal_names_the_guard_and_the_line_and_not_the_text(broken, tmp_path):
    source = tmp_path / "umowa.txt"
    source.write_text(TEXT, encoding="utf-8")
    stable = Anonymizer(broken.guards, pseudonyms=Pseudonyms(os.urandom(32)))
    for call in (
        lambda: broken.turn().mask(TEXT),
        lambda: broken.mask_chunks([TEXT]),
        lambda: stable.mask_query(TEXT, InMemoryMappingStore()),
        lambda: mask_file(source, tmp_path / "kopia.txt", broken),
    ):
        with pytest.raises(MaskingUnavailableError) as caught:
            call()
        assert "KeyError (test_error_context.py:" in str(caught.value)
        assert "in guard 'umowy'" in str(caught.value)
        assert SURNAME not in "".join(traceback.format_exception(caught.value))


def test_an_error_no_guard_raised_names_none():
    with pytest.raises(KeyError) as caught:
        raise KeyError(TEXT)
    assert failure_of(caught.value).startswith("KeyError (test_error_context.py:")
    assert "guard" not in failure_of(caught.value)
    assert failure_of(KeyError(TEXT)) == "KeyError"


def test_a_note_is_added_once():
    error = KeyError()
    noted(error, "a")
    noted(error, "a")
    noted(error, "b")
    assert notes_of(error) == ["a", "b"]


def test_a_message_that_cannot_be_masked_is_counted():
    good = {"role": "user", "content": "Dzień dobry"}
    image = {"role": "user", "content": [{"type": "image", "source": {"data": SURNAME}}]}
    turn = Anonymizer([Named()]).turn()
    with pytest.raises(MaskingUnavailableError) as refused:
        turn.mask_messages([good, good, image])
    assert notes_of(refused.value) == ["in message 3 of the 3 given"]
    with pytest.raises(TypeError) as mistaken:
        turn.mask_messages([good, SURNAME])
    assert notes_of(mistaken.value) == ["in message 2 of the 2 given"]
    assert SURNAME not in str(mistaken.value)


@pytest.fixture
def case(tmp_path):
    """Two files, both named after a person; a broken guard fails on the second."""
    paths = [tmp_path / f"{SURNAME}-{number}.txt" for number in (1, 2)]
    paths[0].write_text("Dzień dobry", encoding="utf-8")
    paths[1].write_text(TEXT, encoding="utf-8")
    return paths


def test_a_file_that_fails_is_counted_and_named_apart_from_the_message(case, tmp_path):
    with pytest.raises(MaskingUnavailableError) as caught:
        mask_files(case, tmp_path / "out", Anonymizer([Broken()]))
    assert caught.value.filename == str(case[1])
    assert notes_of(caught.value) == ["in file 2 of the 2 to mask"]
    assert SURNAME not in "".join(traceback.format_exception(caught.value))


def test_one_file_is_named_and_not_counted(case, tmp_path):
    with pytest.raises(MaskingUnavailableError) as caught:
        mask_files(case[1:], tmp_path / "out", Anonymizer([Broken()]))
    assert caught.value.filename == str(case[1])
    assert notes_of(caught.value) == []
    assert MaskingUnavailableError("x").filename is None


def test_an_unsupported_file_of_several_is_counted(case, tmp_path):
    odd = tmp_path / f"{SURNAME}.rtf"
    odd.write_text("x", encoding="utf-8")
    with pytest.raises(UnsupportedFileError) as caught:
        mask_files([case[0], odd], tmp_path / "out", Anonymizer([Named()]))
    assert str(caught.value) == caught.value.reason == "unsupported"
    assert caught.value.filename == str(odd)
    assert notes_of(caught.value) == [caught.value.hint, "in file 2 of the 2 to mask"]


def test_files_that_clash_are_counted_and_not_named(case, tmp_path):
    (tmp_path / "b").mkdir()
    twin = tmp_path / "b" / case[0].name
    twin.write_text("x", encoding="utf-8")
    masker = Anonymizer([Named()])
    with pytest.raises(ValueError, match="files 1 and 3 of the list would both be") as same:
        mask_files([*case, twin], tmp_path / "out", masker)
    with pytest.raises(ValueError, match="copy of file 1 of the list") as over:
        mask_files(case, tmp_path, masker)
    assert SURNAME not in str(same.value) + str(over.value)


def test_the_command_line_names_the_file_it_could_not_mask(case, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_anonymizer", lambda args: Anonymizer([Broken()]))
    files = [word for path in case for word in ("--file", str(path))]
    assert cli.main([*files, "--out", str(tmp_path / "out")]) == 2
    told = capsys.readouterr().err
    assert told.startswith(f"polanon: cannot mask {case[1]}: masking the file failed with KeyError")
    assert "in guard 'umowy'" in told
