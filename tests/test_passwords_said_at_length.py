"""Passwords a longer sentence gives: A185 of the audit. Invented data only."""

import pytest

from polanon import Anonymizer, default_guards

ANONYMIZER = Anonymizer(default_guards(with_ner=False))


def masked(text):
    result = ANONYMIZER.anonymize_sync(text)
    assert Anonymizer.restore(result.anonymized, result.mapping) == text
    return result.anonymized


@pytest.mark.parametrize(
    "before",
    [
        "Hasło tymczasowe do konta brzmi: ",
        "Hasło tymczasowe do konta brzmi ",
        "Hasło tymczasowe do konta brzmi następująco: ",
        "Nowe hasło do konta klienta w panelu brzmi: ",
        "Hasłem tymczasowym jest ",
        "Hasło startowe to ",
        "hasło tymczasowe ",
        "Hasło (tymczasowe): ",
        "Hasło do konta (tymczasowe): ",
        "Hasło tymczasowe do nowego konta: ",
        "Hasło do konta zostało zmienione na ",
        "Password for the account is: ",
        "Temporary password for your account: ",
        "Your password was changed to ",
    ],
)
@pytest.mark.parametrize("password", ["Zima2026!", "Zima#Lato"])
def test_a185_a_password_said_at_length_is_masked(before, password):
    assert masked(f"{before}{password}, zmień je.") == f"{before}<SEKRET_1>, zmień je."


@pytest.mark.parametrize(
    "text",
    [
        "Hasło należy zmienić na stronie: https://x.example/reset1",
        "Hasło ważne w systemie do dnia: 2026-05-31",
        "Hasło i numer zamówienia: ZAM/2026/15",
        "Hasło użytkownika tego konta jest 90-dniowe.",
        "Hasło użytkownika tego konta jest wymagane.",
        "Hasło tego roku naszej kampanii brzmi: Odwagi!",
        "Hasło (min. 8 znaków) wpisz niżej.",
        "hasło (tymczasowe) wygasa",
        "password for the app: process.env.DB_PASSWORD",
    ],
)
def test_a185_a_longer_sentence_about_a_password_stays(text):
    assert masked(text) == text


def test_a185_whom_to_ask_about_a_password_is_an_address():
    assert masked("Hasło wyślemy na adres: biuro1@x.example") == "Hasło wyślemy na adres: <EMAIL_1>"


# --- A289: "następująco" before the password was taken for it ---


@pytest.mark.parametrize(
    "before",
    [
        "Hasło brzmi następująco: ",
        "Hasło do konta klienta brzmi następująco: ",
        "Hasło do konta jest następujące: ",
    ],
)
def test_a289_the_word_before_the_password_is_not_it(before):
    assert masked(f"{before}Zima2026!") == f"{before}<SEKRET_1>"


# --- A198: a password of one word, without a digit or a symbol ---


@pytest.mark.parametrize(
    "before",
    [
        "Hasło tymczasowe do konta brzmi: ",
        "Hasło do panelu brzmi ",
        "Hasło do konta klienta brzmi następująco: ",
        "Twoje nowe hasło do poczty brzmi: ",
        "Twoje hasło brzmi: ",
        "Hasłem tymczasowym jest ",
        "Hasłem do konta jest: ",
        "Hasło administratora: ",
        "Nowe hasło do sieci Wi-Fi: ",
        "Hasło (tymczasowe) do systemu to: ",
        "Dzień dobry, hasło do konta:\n",
        "Temporary password for your account: ",
        "Your temporary password for the portal is: ",
    ],
)
@pytest.mark.parametrize("after", ["", ".", ", zmień je.", "\nPozdrawiam"])
def test_a198_a_password_of_one_word_is_masked(before, after):
    assert masked(f"{before}zimowysen{after}") == f"{before}<SEKRET_1>{after}"


def test_a198_a_short_word_is_a_password_only_after_the_word_that_quotes_it():
    assert masked("Hasło do konta brzmi: kotek") == "Hasło do konta brzmi: <SEKRET_1>"
    assert masked("Hasło użytkownika systemu: kotek") == "Hasło użytkownika systemu: kotek"
    assert masked("Hasło użytkownika systemu: kotary") == "Hasło użytkownika systemu: <SEKRET_1>"


@pytest.mark.parametrize(
    "text",
    [
        "hasło do herbaty brzmi: zielona herbata",
        "Hasło do herbaty brzmi: zielona",
        "To nasze hasło przewodnie",
        "To nasze hasło przewodnie: solidarność",
        "Hasło naszej kampanii brzmi: Odwaga",
        "Nasze hasło brzmi: wolność",
        "Hasło do konta jest wymagane.",
        "Hasło do konta jest zimowe",
        "Hasło do konta: wymagane",
        "Hasło użytkownika: nieprawidłowe.",
        "Hasło do systemu firmy: zmienić",
        "Hasło do poczty to podstawa",
        "Hasło do konta brzmi znajomo",
        "Hasło do konta brzmi: podaj je dopiero po zalogowaniu",
        "Zmień hasło do konta klienta: instrukcja",
        "Jak odzyskać hasło do poczty służbowej: poradnik",
        "Hasło do panelu klienta:\nUstawienia",
        "Hasło do systemu firmy: nazwisko",
        "Password for the account: required",
        "Password for the account is required",
        "Password for your account: unchanged",
        "Hasło i login do konta: administrator",
        "Hasło klienta: jakość",
        "Hasło do systemu firmy: powyżej",
        "Hasło administratora: brak",
    ],
)
def test_a198_a_word_about_a_password_stays(text):
    assert masked(text) == text
