"""Surnames without an ending that tells one, read as a surname beside a first name that is a word.

"Maja" is a month and "Róża" a flower, so a capital on the word after them says too little: "Róża
Wiatrów", "Pola Formularza". A surname of this list does say enough: "Maja Żółw". They are animals,
trades, things and peoples that many people in Poland are called after; the ones the guard's rules
read by themselves, Zając, Nowak or Wiśniewska, are not repeated. The list is put together by hand,
and a surname missing from it goes out in the clear only next to such a first name, without the
language model. Nominatives, folded: lowercase, without Polish letters.
"""

SURNAMES = """
    adamiec adamus baca bajer bajor balcer balcerz banach banas bednarz bem berger biel bielec bien
    bigaj bilski bocian bogacz bogusz boruta bryl bryla brzezina brzoza budzisz burda burza byk
    cebula chmiel chmura chrobot chrusciel cichon ciesla cieslar cislo cygan czaja czapla czech
    czyz dab dec deptula derda dobosz dolata drapala drozd drozdz duma dusza dyba dzieciol dziuba
    falkus figura filar flis frac fracz fudala furman gaca gaj gajos galazka garbacz garbarz gasior
    gawel gawron glab glowacz golab gomulka gora goral goryl grabarz grabiec grela groch gruca
    grucha gryc gurgul guz hetman jagla janas janus jarosz jarzab jastrzab jelen jez joniec jop
    kaczka kaleta kaluza kamien kapela kapusta karas karcz karp kawa kempa kielb kielbasa kmiec
    kmita knap kobus kocur kogut kokoszka kolasa komar kopec koper kopera korzen kos kosa kosiarz
    kosior kosmala kostka kostrzewa koza kozera koziara koziel koziol krawiec kret krok krzemien
    krzyz kubica kubis kuc kucharz kuchta kujawa kukla kuna kurcz kuropatwa kurzawa kus kusmierz
    kuzma labedz lach lasota latos lipa litwin lorenc los lyko lyson maciag madej majcher makuch
    malarz malec malysz marchewka matusz mech michalec michna mikula mis misiura mlynarz moskal
    motyka motyl musial mysliwiec niedzwiedz niemiec okon olech oles orzel osa owca ozog paluch
    papuga partyka pas pawlus pazera pelc perz piechota piekarz pietras pietrucha pilch pisarz
    piskorz plaza plonka pokora popiel porada poreba prus przepiorka przybyla przybysz puchala
    puzio pytel rak rataj reszka rogacz rogala rosa rosol rusin ryba rybarz rys rzepa rzepka sadlo
    sarna sek serafin siuda siwiec skoczylas skora skowron sledz sliwa sliwka sloma slon slusarz
    smiech smola smolen socha sojka sokol solarz soltys sroka stachura stec stelmach stolarz stopa
    strzelec surma suwala swider swierszcz szafran szafraniec szczerba szczur szczygiel szelag
    szewc szot szuba szwed szydlo szymala talar tatar tkacz tokarz tomala topola trela trojan
    trzaska tur tyrala urban urbaniec was waz wcislo wegiel wegrzyn wielgosz wierzba winiarz wisnia
    wloch wlodarz woda wojtas wolan wos wrzos zaba zareba zaremba zaruba zawada zawisza zdun zdyb
    ziemba zima zimny ziolko znoj zolnierz zolw zuraw zych zyla
"""

#: Forms of first names that a sentence far more often opens with as an ordinary word, folded: "Ale
#: Żółw uciekł", "Dane Pisarz", "MARKA KOZŁA". Beside them a surname of the list settles nothing.
SELDOM_A_NAME = """
    age ago ale alone ani antonim any czeska czesku dane danie dano dany donate ide idzie inne inny
    lesie line linie lino liny lubie luki marka marzenie maxima mie mile milo nadziei nadzieje nice
    nine pole polo raise very wierze wita witka zoo zycie
"""

#: Plants that are first names, and plants of the list: "Malina Lipa" is a tea, not a person. The
#: feminine "Inna" and "Dana" are adjectives of any feminine noun, "Inna Kawa".
PLANT_NAMES = "dalia jagoda kalina lilia malina melisa oliwka roza"
PLANTS = """
    brzoza cebula chmiel gruszka jarzab kapusta lipa marchewka pasternak rosa rzepa rzepka sliwa
    sliwka szafran topola wierzba wisnia wrzos
"""
ADJECTIVES = "dana inna"
