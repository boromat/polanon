"""The note that tells a model what the tokens are: the library's own text, in every language.

It stands apart so the last check can know it too: a word of the note is nobody's name, though a
mapping may hold a person called by it.
"""

from __future__ import annotations

from collections.abc import Mapping

#: What the model is told about the tokens, in the language it is asked to answer in.
NOTES: Mapping[str, str] = {
    "pl": (
        "Dane osobowe w tej rozmowie, także w wynikach narzędzi, są zastąpione tokenami "
        "w nawiasach ostrych, takimi jak <OSOBA_1>, <EMAIL_1> albo <FIRMA_1>. Traktuj token jak "
        "prawdziwą wartość. Gdy przekazujesz go do narzędzia albo cytujesz w odpowiedzi, przepisz "
        "go dokładnie tak, jak jest zapisany: bez odmiany, bez zmiany liter i bez spacji w środku. "
        "Token z przypadkiem po dwukropku, taki jak <OSOBA_1:celownik>, to ta sama osoba co "
        "<OSOBA_1>, wymieniona w tym przypadku. Token z dopiskiem :nazwisko, taki jak "
        "<OSOBA_1:nazwisko> albo <OSOBA_1:nazwisko:celownik>, to samo nazwisko tej osoby, bez "
        "imienia, a <FIRMA_1:nazwa> to sama nazwa tej firmy, bez formy prawnej. "
        "Do tokenu osoby dopisz po dwukropku przypadek, w jakim osoba stoi w Twoim zdaniu, "
        "a imię i nazwisko wrócą odmienione: „Szanowny Panie <OSOBA_1:wołacz>”, „wniosek "
        "<OSOBA_1:dopełniacz>”, „rozmawiałem z <OSOBA_1:narzędnik>”. W argumentach narzędzi, "
        "w polach, na listach i w podpisach pisz <OSOBA_1:mianownik>. "
        "Nie twórz nowych tokenów i nie zgaduj, co się pod nimi kryje."
    ),
    "en": (
        "Personal data in this conversation, tool results included, is replaced by tokens in "
        "angle brackets, such as <OSOBA_1>, <EMAIL_1> or <FIRMA_1>. Treat a token as the real "
        "value. A person's token may carry a Polish grammatical case after a colon: it is the "
        "same person as the token without it. One that carries the word nazwisko after the colon "
        "stands for that person's surname alone, and a company's token with the word nazwa for "
        "that company's name without its legal form. When you pass one to a tool or quote it "
        "in your answer, copy it exactly as written: do not inflect it, change its letters or put "
        "spaces inside. Where a person's name stands alone, as in a tool argument, a field, a "
        "list or a signature, write the token without a case. Do not create new tokens, and "
        "never guess the value behind one."
    ),
}
