"""Values a formula's code puts together by a function or inside a word: A201 and A217."""

import time

import pytest

pytest.importorskip("openpyxl")

from polanon import Anonymizer, default_guards
from polanon.docs import mask_file

ANONYMIZER = Anonymizer(default_guards(with_ner=False))


def _masked(tmp_path, *formulas):
    from openpyxl import Workbook, load_workbook

    book = Workbook()
    for row, formula in enumerate(formulas, 1):
        book.active.cell(row, 1, formula)
    book.save(tmp_path / "a.xlsx")
    mask_file(tmp_path / "a.xlsx", tmp_path / "b.xlsx", ANONYMIZER)
    copy = load_workbook(tmp_path / "b.xlsx").active
    return [copy.cell(row, 1).value for row in range(1, len(formulas) + 1)]


@pytest.mark.parametrize(
    ("formula", "masked"),
    [
        ('=SUBSTITUTE("508-101-12354","-","")', '="<PESEL_1>"'),
        ('=SUBSTITUTE("508x101x12354","x","")', '="<PESEL_1>"'),
        ('=SUBSTITUTE(SUBSTITUTE("508-101 12354","-","")," ","")', '="<PESEL_1>"'),
        ('=SUBSTITUTE("508"&"x101x"&"12354","x","")', '="<PESEL_1>"'),
        ('=SUBSTITUTE(CONCATENATE("508x","101","12354"),"x","")', '="<PESEL_1>"'),
        ('=IF(B1=1,SUBSTITUTE("508x101x12354","x",""),"")', '=IF(B1=1,"<PESEL_1>","")'),
        ('=SUBSTITUTE("5081011235x","x","4",1)', '="<PESEL_1>"'),
        (
            '="508"&CHAR(32)&"101"&CHAR(32)&"12354"',
            '="<PESEL_1>"&CHAR(32)&""&CHAR(32)&""',
        ),
        ('="508 101"&" "&"12354"', '="<PESEL_1>"&" "&""'),
        ('=T("508")&T("101")&T("12354")', '="<PESEL_1>"&""&""'),
        ('="50810112"&CHAR(51)&CHAR(53)&CHAR(52)', '="<PESEL_1>"&""&""&""'),
        ('="ABC"&"412345"', '="<DOWOD_1>"&""'),
        ('="AB"&"C4"&"12345"', '="<DOWOD_1>"&""&""'),
        ('="Jan Kowal"&"ski"', '="<OSOBA_1>"&""'),
        ('="Jan"&" "&"Kowal"&"ski"', '="<OSOBA_1>"&""&""&""'),
        ('="JAN KOWAL"&"SKI"', '="<OSOBA_1>"&""'),
        ('="Jan Nowak"&"owski"', '="<OSOBA_1>"&""'),
        ('=PROPER("jan kowalski")', '="<OSOBA_1>"'),
        ('=UPPER("Jan Kowal")&"SKI"', '="<OSOBA_1>"&""'),
    ],
)
def test_a201_a217_what_the_code_comes_to_is_masked(tmp_path, formula, masked):
    assert _masked(tmp_path, formula) == [masked]


@pytest.mark.parametrize(
    ("code", "together"),
    [('="Jan"&"Ina"', []), ('="Jan"&"ina"', ["Janina"]), ('="JAN"&"INA"', ["JANINA"])],
)
def test_a201_two_names_with_capitals_are_read_apart(code, together):
    from polanon.docs._formulas import joined_texts
    from polanon.docs._xlsx import _read_together

    read = [part for run in joined_texts(code) for part in _read_together(run)]
    assert ["".join(piece.text for piece in part) for part in read] == together


def test_a217_a_call_that_adds_nothing_counts_once(tmp_path):
    from openpyxl import Workbook

    book = Workbook()
    book.active["A1"] = '=T("50810112354")'
    book.save(tmp_path / "a.xlsx")
    result = mask_file(tmp_path / "a.xlsx", tmp_path / "b.xlsx", ANONYMIZER)
    assert result.entity_counts == {"PESEL": 1}


def test_a201_a_surname_cut_in_two_is_masked_once_the_person_is_known(tmp_path):
    first, second = _masked(tmp_path, "Jan Kowalski", '="Kowal"&"ski"')
    assert first == "<OSOBA_1>"
    assert "Kowal" not in second
    assert "ski" not in second


@pytest.mark.parametrize(
    ("formula", "masked"),
    [
        # Put together, neither would be found.
        ('="Jan Kowalski"&"50810112354"', '="<OSOBA_1>"&"<PESEL_1>"'),
        ('="Jan Kowalski"&"Anna Nowak"', '="<OSOBA_1>"&"<OSOBA_2>"'),
        ('="Jan Kowalski"&"jest"', '="<OSOBA_1>"&"jest"'),
        # What a call hides is still read inside it.
        (
            '=SUBSTITUTE("Jan Kowalski","Jan Kowalski","x")',
            '=SUBSTITUTE("<OSOBA_1>","<OSOBA_1>","x")',
        ),
        ('=SUBSTITUTE(B1,"50810112354","x")', '=SUBSTITUTE(B1,"<PESEL_1>","x")'),
        ('=T("50810112354")', '="<PESEL_1>"'),
        # Nothing of a person.
        ('=SUBSTITUTE("Razem-2024","-"," ")', '=SUBSTITUTE("Razem-2024","-"," ")'),
        ('="ABC"&"412346"', '="ABC"&"412346"'),
        ('="Raz"&"em"', '="Raz"&"em"'),
        ('="Wiersz"&CHAR(10)&"drugi"', '="Wiersz"&CHAR(10)&"drugi"'),
        ('="508"&CHAR(32)&"102"&CHAR(32)&"12354"', '="508"&CHAR(32)&"102"&CHAR(32)&"12354"'),
    ],
)
def test_a201_a217_the_rest_is_read_as_before(tmp_path, formula, masked):
    assert _masked(tmp_path, formula) == [masked]


@pytest.mark.parametrize(
    ("code", "says"),
    [
        ('=SUBSTITUTE("a-b-c","-","+",2)', ["a-b+c"]),
        ('=SUBSTITUTE("a-b","-","+",5)', ["a-b"]),
        ('=SUBSTITUTE("a-b","-","+",2)', ["a-b"]),
        ('=SUBSTITUTE("a-b","","+")', ["a-b"]),
        ('=SUBSTITUTE(T("a-b"),"-","+")', ["a+b"]),
        ("=T()", []),
        ('=T("a"&)', []),
        ('=SUBSTITUTE("a-b","-","+",0)', []),
        ('=SUBSTITUTE("a-b","-")', []),
        ('=SUBSTITUTE(A1,"-","+")', []),
        ('=SUBSTITUTE("a"+1,"-","+")', []),
        ('=SUBSTITUTE("a" "b","-","+")', []),
        ('=SUBSTITUTE("a"&,"-","+")', []),
        ('=TRIM("  a   b ")&LOWER("C")&UPPER(("d"))&PROPER("e f")', ["a b", "c", "D", "E F"]),
        ("=CHAR(65)&_xlfn.UNICHAR(322)&CHAR(179)", ["A", "ł", "ł"]),
        ("=CHAR(0)&CHAR(55296)&CHAR(1,2)", []),
        ('=CHAR("' + "9" * 5000 + '")&SUBSTITUTE("a","a","b","' + "9" * 5000 + '")', []),
        ('=T("a","b")', []),
        ('=T("a', []),
        ('="a")', []),
    ],
)
def test_a217_a_call_is_worked_out_as_excel_does(code, says):
    from polanon.docs._formulas import computed_calls

    assert [call.text for _, call in sorted(computed_calls(code).items())] == says


def test_a217_a_formula_asks_for_no_more_than_a_text(tmp_path):
    from polanon.docs._formulas import computed_calls

    code = '"' + "a" * 100 + '"'
    for _ in range(20):
        code = f'SUBSTITUTE({code},"a","aaaaaaaaaa")'
    assert all(len(call.text) <= 10_000 for call in computed_calls("=" + code).values())


@pytest.mark.parametrize(("depth", "found"), [(60, ["a"]), (100_000, [])])
def test_a217_calls_are_read_as_deep_as_excel_lets_them_stand(depth, found):
    from polanon.docs._formulas import joined_texts

    code = "=" + "T(" * depth + '"a"' + ")" * depth
    assert [call.text for run in joined_texts(code) for call in run] == found


def test_a217_many_calls_side_by_side_are_read_in_one_pass():
    from polanon.docs._formulas import computed_calls

    started = time.perf_counter()
    assert len(computed_calls("=" + "&".join(['T("a")'] * 100_000))) == 100_000
    assert time.perf_counter() - started < 10
