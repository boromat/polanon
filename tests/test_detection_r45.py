"""Surnames in SQL, HTML and tables that no reader of theirs read (A215), and what stays."""

import time

import pytest

from polanon import Anonymizer, default_guards

ANONYMIZER = Anonymizer(default_guards(with_ner=False))


def _masked(text: str) -> str:
    return ANONYMIZER.anonymize_sync(text).anonymized


@pytest.mark.parametrize(
    "text",
    [
        "INSERT INTO k (nazwisko) SELECT 'Żółw'",
        "INSERT INTO k (id, nazwisko) SELECT 7, N'Żółw' FROM dual",
        "INSERT INTO k (id, nazwisko, dzial) SELECT 7 AS id, 'Żółw'::text AS n, 'Kadry'",
        "insert into k (id, nazwisko) select distinct 7, 'Żółw' from t where id = 3",
        "INSERT INTO k (id, nazwisko) SELECT 1, 'Lis' UNION ALL SELECT 2, 'Żółw'",
        "INSERT INTO k (kod, nazwisko) SELECT upper('a,b'), 'Żółw'",
        "WHERE nazwisko = ANY(ARRAY['Żółw'])",
        "WHERE k.nazwisko = ANY (ARRAY['Lis', 'Żółw']::text[])",
        "WHERE nazwisko <> ALL(ARRAY['Żółw'])",
        "WHERE nazwisko = ANY('{Lis,Żółw}')",
        "WHERE nazwisko = ANY('{\"Żółw\"}'::text[])",
        "WHERE 'Żółw' = nazwisko",
        "WHERE 'Żółw' = k.nazwisko AND id = 3",
        "WHERE dzial = 'Kadry' AND 'Żółw' <> \"nazwisko\"",
        "if ('Żółw' === nazwisko) {",
    ],
)
def test_a215_a_surname_in_a_query_is_masked(text: str) -> None:
    assert "Żółw" not in _masked(text)


@pytest.mark.parametrize(
    "text",
    [
        "<div>Nazwisko</div><div>Żółw</div>",
        "<div>Nazwisko</div>\n  <div><b>Żółw</b></div>",
        "<div><b>Nazwisko</b></div><div>Żółw</div>",
        "<div class='row'><span>Nazwisko</span><span>Żółw</span></div>",
        "<p>Nazwisko</p><p>Żółw</p>",
        "&lt;div&gt;Nazwisko&lt;/div&gt;&lt;div&gt;Żółw&lt;/div&gt;",
    ],
)
def test_a215_a_surname_beside_its_label_in_html_is_masked(text: str) -> None:
    assert "Żółw" not in _masked(text)


@pytest.mark.parametrize(
    "text",
    [
        "| **Szczepan** | **Żółw** |",
        "| __Szczepan__ | *Żółw* |",
        "| `Szczepan` | `Żółw` |",
        "| dr Szczepan | Żółw |",
        "| **dr inż. Szczepan** | Żółw |",
        "| Szczepan | dr Żółw |",
        "- Szczepan;Żółw",
        "* Szczepan;Żółw",
        "• Szczepan;Żółw",
        "1. Szczepan;Żółw",
        "2) Szczepan | Żółw",
    ],
)
def test_a215_a_surname_in_a_dressed_cell_is_masked(text: str) -> None:
    assert "Żółw" not in _masked(text)


def test_a215_what_dresses_a_cell_stays() -> None:
    assert _masked("| **dr Szczepan** | **Żółw** |") == "| **dr <OSOBA_1>** | **<OSOBA_2>** |"


@pytest.mark.parametrize(
    "text",
    [
        # a query that names no person
        "INSERT INTO k (dzial) SELECT 'Kadry'",
        "INSERT INTO k (nazwisko, dzial) SELECT nazwisko, 'Kadry' FROM t",
        "INSERT INTO k (nazwisko) SELECT nazwisko FROM t WHERE dzial = 'Kadry'",
        "INSERT INTO k (id, nazwisko) SELECT id, nazwisko FROM t, 'Kadry'",
        "WHERE dzial = ANY(ARRAY['Kadry', 'Flota'])",
        "WHERE dzial = ANY('{Kadry,Flota}')",
        "WHERE 'Kadry' = dzial",
        "WHERE 'Kadry' = nazwisko(dzial)",
        "WHERE nazwisko = ANY(ARRAY[]::text[])",
        # the page's own words
        "<div>Nazwisko</div><div>Imię</div><div>Telefon</div>",
        "<div>Nazwisko</div><div>Podaj nazwisko z dowodu</div>",
        "<div>Nazwisko</div><div>Wymagane</div>",
        "<div>Nazwisko</div><p>Regulamin</p>",
        "<div>Nazwisko</div><div><input name='q'></div><div>Regulamin</div>",
        "<p>Podaj swoje <b>nazwisko</b></p><p>Regulamin</p>",
        "<div>Nazwisko</div><h2>Regulamin</h2>",
        "<div>Kontakt</div><div>Regulamin</div>",
        "<div>Hasło</div><div>Zaloguj</div>",
        # code in its colours
        '<span class="n">password</span> <span class="o">&gt;&gt;&gt;</span>',
        '<span class="n">surname</span> <span class="o">==</span> <span class="n">other</span>',
        "<li>Nazwisko</li><li>Zatrudnienie</li>",
        # cells beside no first name, and other data beside one
        "| **Kadry** | **Radom** |",
        "- Kadry;Radom",
        "1. Umowa;Aneks",
        "| **Lipiec** | **Raport** |",
    ],
)
def test_a215_what_names_nobody_stays(text: str) -> None:
    assert _masked(text) == text


@pytest.mark.parametrize("cell", ["Kadry", "Radom", "Zaliczka"])
def test_a215_a_department_beside_a_dressed_first_name_stays(cell: str) -> None:
    assert cell in _masked(f"| **Szczepan** | **{cell}** |")


@pytest.mark.parametrize(
    "piece",
    [
        "INSERT INTO k (nazwisko) SELECT ",
        "nazwisko = ANY(ARRAY[",
        "nazwisko = ANY('{",
        "'x' = ",
        "'",
        "<div>Nazwisko</div>",
        "| **dr dr dr ",
        "1. - * ",
        "SELECT 'a', ",
    ],
)
def test_a215_reading_stays_linear(piece: str) -> None:
    def seconds(size: int) -> float:
        text = piece * (size // len(piece))
        started = time.perf_counter()
        _masked(text)
        return time.perf_counter() - started

    seconds(1_000)
    short, long = min(seconds(5_000) for _ in range(3)), seconds(40_000)
    assert long < 0.5 or long < 24 * short  # 8 times the text; a square would be 64
