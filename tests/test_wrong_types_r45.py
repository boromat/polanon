"""A36: an argument of a wrong type is refused where it is given, and its values stay unsaid."""

from types import MappingProxyType

import pytest

from polanon import (
    Allowlist,
    Anonymizer,
    DenylistGuard,
    MaskedTurn,
    StreamRestorer,
    anonymize,
    default_guards,
    leaked_tokens,
    mask_known_values,
    sweep,
)

ANONYMIZER = Anonymizer(default_guards(with_ner=False))
VALUE = "Wichrowski"

TAKING_NONE = {
    "anonymize_sync": lambda mapping: ANONYMIZER.anonymize_sync("tekst", mapping),
    "mask_chunks": lambda mapping: ANONYMIZER.mask_chunks(["tekst"], mapping),
    "turn": lambda mapping: ANONYMIZER.turn(mapping=mapping),
    "MaskedTurn": lambda mapping: MaskedTurn(ANONYMIZER, mapping=mapping),
}
NEEDING_ONE = {
    "restore": lambda mapping: ANONYMIZER.restore("<OSOBA_1>", mapping),
    "stream_restorer": lambda mapping: ANONYMIZER.stream_restorer(mapping),
    "StreamRestorer": lambda mapping: StreamRestorer(mapping),
    "sweep": lambda mapping: ANONYMIZER.sweep("tekst", mapping),
    "leaked_tokens": lambda mapping: leaked_tokens("tekst", mapping),
    "mask_known_values": lambda mapping: mask_known_values("tekst", mapping),
}
WRONG = {
    "a number for a value": ({"<OSOBA_1>": VALUE, "<PESEL_1>": 50810112354}, "a value of type int"),
    "None for a value": ({"<OSOBA_1>": VALUE, "<PESEL_1>": None}, "a value of type NoneType"),
    "bytes for a value": ({"<OSOBA_1>": VALUE.encode()}, "a value of type bytes"),
    "a number for a token": ({1: VALUE}, "a token of type int"),
    "in a proxy": (MappingProxyType({"<OSOBA_1>": None}), "a value of type NoneType"),
    "pairs": ([("<OSOBA_1>", VALUE)], "not list"),
    "bytes": (VALUE.encode(), "not bytes"),
    "a number": (5, "not int"),
    "a text": (VALUE, "not a str"),
}


@pytest.mark.parametrize("wrong", WRONG)
@pytest.mark.parametrize("call", [*TAKING_NONE, *NEEDING_ONE])
def test_a36_a_mapping_of_a_wrong_type_is_refused(call, wrong):
    mapping, says = WRONG[wrong]
    with pytest.raises(TypeError, match=says) as error:
        (TAKING_NONE | NEEDING_ONE)[call](mapping)
    assert VALUE not in str(error.value)
    assert "50810112354" not in str(error.value)


@pytest.mark.parametrize("call", NEEDING_ONE)
def test_a36_none_is_no_mapping_to_restore_from(call):
    with pytest.raises(TypeError, match=r"pass \{\} for none"):
        NEEDING_ONE[call](None)
    NEEDING_ONE[call]({})


@pytest.mark.parametrize("call", TAKING_NONE)
def test_a36_none_starts_a_conversation(call):
    TAKING_NONE[call](None)


async def test_a36_the_functions_behind_the_methods_refuse_it_too():
    with pytest.raises(TypeError, match="a value of type int"):
        await ANONYMIZER.anonymize("tekst", {"<OSOBA_1>": 5})
    with pytest.raises(TypeError, match="a value of type int"):
        await anonymize(
            "tekst", enabled=set(), guards=[], judge=None, existing_mapping={"<OSOBA_1>": 5}
        )
    with pytest.raises(TypeError, match="a value of type int"):
        sweep("tekst", {"<OSOBA_1>": 5}, [], set())


@pytest.mark.parametrize(
    ("given", "says"),
    [
        ([VALUE, None], "that are str, not NoneType"),
        ([5], "that are str, not int"),
        ([VALUE.encode()], "that are str, not bytes"),
        (VALUE.encode(), "not bytes"),
        (VALUE, "not a single string"),
        (5, "not int"),
        (None, "not None: leave it out"),
    ],
)
def test_a36_a_list_of_values_holds_texts(given, says):
    calls = [
        lambda: ANONYMIZER.turn(known=given),
        lambda: default_guards(denylist=given, with_ner=False),
        lambda: DenylistGuard(given),
    ]
    for call in calls:
        with pytest.raises(TypeError, match=says) as error:
            call()
        assert VALUE not in str(error.value)


def test_a36_an_allowlist_holds_texts_and_may_be_a_list():
    assert Anonymizer(default_guards(with_ner=False), allowlist=["Wichura"]).allowlist
    for wrong in ([None], [5], [VALUE.encode()]):
        with pytest.raises(TypeError, match="names that are str"):
            Allowlist(wrong)
        with pytest.raises(TypeError, match="names that are str"):
            Anonymizer(default_guards(with_ner=False), allowlist=wrong)


def test_a36_values_may_still_come_from_a_generator():
    turn = ANONYMIZER.turn(known=(name for name in ["Projekt Atlas", " "]))
    assert "Atlas" not in turn.mask("Projekt Atlas rusza.")


def test_a36_a_mapping_that_fetches_its_values_is_not_read_through():
    from collections.abc import Mapping

    class Stored(Mapping):
        asked = 0

        def __getitem__(self, token):
            type(self).asked += 1
            return VALUE

        def __iter__(self):
            return iter(["<OSOBA_1>"] * 100)

        def __len__(self):
            return 100

    StreamRestorer(Stored())
    assert Stored.asked == 0
