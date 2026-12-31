"""The short and fond forms of Polish first names: "Janek" is Jan, "Kasia" is Katarzyna.

An answer to "Jan Kowalski" may open with "Panie Janku". Which name a form is of only tells the
output sweep that such an answer names nobody new; nothing is masked or restored by it, since a
form is often short for several names, as "Ola" is for Aleksandra and Olga.
"""

from __future__ import annotations

from collections import defaultdict
from functools import cache

from polanon.guards.names_pl import decline_masculine, fold

_MALE = """
    Adam: Adaś Adamek
    Aleksander: Olek Alek Oluś
    Andrzej: Andrzejek Jędrek
    Antoni: Antek Antoś Tosiek
    Arkadiusz: Arek
    Artur: Arturek
    Bartłomiej: Bartek Bartuś
    Bartosz: Bartek Bartuś
    Bogdan: Bodzio Boguś
    Bogusław: Boguś
    Bolesław: Bolek
    Bronisław: Bronek
    Cezary: Czarek
    Czesław: Czesiek Czesio
    Damian: Damianek
    Daniel: Danielek
    Dariusz: Darek Dareczek
    Dawid: Dawidek
    Edward: Edek Edzio
    Eugeniusz: Gienek Geniek
    Feliks: Felek
    Filip: Filipek
    Franciszek: Franek Franio
    Grzegorz: Grzesiek Grzesio Grześ
    Henryk: Heniek Henio
    Ignacy: Ignaś
    Ireneusz: Irek
    Jacek: Jacuś
    Jakub: Kuba Kubuś
    Jan: Janek Jaś Jasiek Jasio Janeczek
    Janusz: Januszek
    Jarosław: Jarek Jaruś
    Jerzy: Jurek Jureczek
    Józef: Józek Józio
    Julian: Julek
    Juliusz: Julek
    Kacper: Kacperek
    Kamil: Kamilek
    Karol: Karolek
    Kazimierz: Kazek Kazik Kazio
    Konrad: Konradek
    Krzysztof: Krzysiek Krzysio Krzyś
    Leszek: Lesio
    Łukasz: Łukaszek
    Maciej: Maciek Maciuś
    Maksymilian: Maks Maksiu
    Marcin: Marcinek
    Marek: Mareczek
    Marian: Marianek
    Mariusz: Mariuszek
    Mateusz: Mateuszek
    Michał: Michałek Misiek
    Mieczysław: Mietek Miecio
    Mikołaj: Mikołajek
    Mirosław: Mirek
    Paweł: Pawełek
    Piotr: Piotrek Piotruś
    Przemysław: Przemek Przemo
    Radosław: Radek
    Rafał: Rafałek
    Robert: Robercik
    Roman: Romek
    Ryszard: Rysiek Rysio
    Sebastian: Seba
    Sławomir: Sławek
    Stanisław: Staszek Staś Stasiek Stasio
    Stefan: Stefek
    Szymon: Szymek Szymuś
    Tadeusz: Tadek Tadzio
    Tomasz: Tomek Tomuś
    Tymon: Tymek
    Tymoteusz: Tymek
    Wacław: Wacek
    Waldemar: Waldek
    Wiesław: Wiesiek Wiesio
    Wiktor: Wiktorek
    Witold: Witek
    Władysław: Władek Władzio
    Włodzimierz: Włodek
    Wojciech: Wojtek Wojtuś
    Zbigniew: Zbyszek Zbysiek Zbyś
    Zdzisław: Zdzisiek Zdzich
    Zenon: Zenek
    Zygmunt: Zygmuś
"""

_FEMALE = """
    Agata: Agatka
    Agnieszka: Aga Agusia
    Aleksandra: Ola Oleńka Olcia
    Alicja: Ala Alusia
    Amelia: Amelka
    Anastazja: Nastka
    Aneta: Anetka
    Anna: Ania Anka Anusia Anulka
    Antonina: Tosia Antosia
    Barbara: Basia Baśka
    Beata: Beatka
    Bogumiła: Bogusia
    Bogusława: Bogusia
    Bożena: Bożenka
    Czesława: Czesia
    Danuta: Danusia Danka
    Daria: Darusia
    Dorota: Dorotka
    Edyta: Edytka
    Elżbieta: Ela Elżunia Elka
    Emilia: Emilka
    Ewa: Ewka Ewunia
    Ewelina: Ewelinka
    Gabriela: Gabrysia
    Genowefa: Genia
    Grażyna: Grażynka
    Halina: Halinka
    Hanna: Hania Hanka
    Helena: Helenka Hela
    Irena: Irenka Renia
    Iwona: Iwonka
    Izabela: Iza Izka
    Jadwiga: Jadzia
    Janina: Janka Jasia
    Joanna: Asia Joasia Aśka
    Jolanta: Jola Jolka
    Józefa: Józia
    Julia: Julka
    Justyna: Justynka
    Kamila: Kamilka
    Karolina: Karolinka
    Katarzyna: Kasia Kaśka Kasieńka
    Kinga: Kinia
    Klaudia: Klaudynka
    Krystyna: Krysia Kryśka
    Magdalena: Magda Madzia Magdusia
    Maja: Majka
    Małgorzata: Małgosia Gosia Gośka
    Maria: Marysia Maryśka Marysieńka
    Marta: Martusia Martunia
    Marzena: Marzenka
    Michalina: Michasia
    Mirosława: Mirka
    Monika: Monia
    Natalia: Natalka
    Olga: Ola Oleńka
    Oliwia: Oliwka
    Patrycja: Patka
    Paulina: Paulinka
    Renata: Renatka Renia
    Stanisława: Stasia
    Stefania: Stefcia
    Sylwia: Sylwunia
    Teresa: Tereska
    Urszula: Ula Ulka
    Wanda: Wandzia
    Weronika: Weronka Werka
    Wiesława: Wiesia
    Wiktoria: Wika
    Wioletta: Wiola
    Zdzisława: Zdzisia
    Zofia: Zosia Zośka
    Zuzanna: Zuzia Zuzka
"""


@cache
def _short_forms() -> dict[tuple[str, str], tuple[str, ...]]:
    """Return the forms by the gender and the first name, both sides folded."""
    table: dict[tuple[str, str], list[str]] = defaultdict(list)
    for gender, block in (("m", _MALE), ("f", _FEMALE)):
        for line in block.strip().splitlines():
            name, _, forms = line.partition(":")
            table[gender, fold(name.strip())] += forms.split()
    return {key: tuple(forms) for key, forms in table.items()}


@cache
def _declined_short_forms(name: str, gender: str) -> tuple[str, ...]:
    forms = [form.lower() for form in _short_forms().get((gender, name), ())]
    # A form that ends in "-a", "Kasia" as "Kuba", declines as a woman's name in this too.
    return tuple(dict.fromkeys(case for form in forms for case in decline_masculine(form)))


def short_forms(name: str, gender: str) -> tuple[str, ...]:
    """Return every case of the short forms of a first name, in lowercase: "janek", "janku".

    Args:
        name: the first name in the nominative, "Jan".
        gender: "m" or "f".
    """
    return _declined_short_forms(fold(name), gender)
