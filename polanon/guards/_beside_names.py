"""Words that fill the cell beside a first name in a table and are nobody's surname there.

"| Szczepan | Żółw |" and "| Szczepan | Radom |" look the same, so the name guard tells a surname
from a town, a department, a trade or a remark by this list and by the endings such words have.
Folded: lowercase, without Polish letters.
"""

#: Polish towns: the seats of counties and the larger of the others.
TOWNS = """
aleksandrow augustow barlinek bartoszyce bedzin belchatow biala bialogard bialystok bielsk bielsko
bielsko-biala bilgoraj bochnia boleslawiec braniewo brodnica brzeg brzesko brzeziny brzozow busko
bydgoszcz bytom bytow chelm chelmno chodziez chojnice choszczno chrzanow ciechanow cieszyn czarnkow
czeladz czestochowa czluchow debica deblin dzialdowo dzierzoniow elblag elk garwolin gdynia gizycko
gliwice glogow glubczyce gniezno goldap goleniow gorlice gorzow gostyn gostynin grajewo grodzisk
grojec grudziadz gryfice gryfino hajnowka hrubieszow ilawa inowroclaw janow jarocin jaroslaw jaslo
jastrzebie jawor jaworzno jelcz kalisz karpacz kartuzy katowice kepno ketrzyn kielce klobuck klodzko
kluczbork knurow kolbuszowa kolno kolo kolobrzeg konin konskie koscian koscierzyna koszalin
kozienice krakow krapkowice krasnik krasnystaw krosno krotoszyn krynica kudowa kutno kwidzyn lancut
lask leba leborek leczna leczyca legionowo legnica lesko leszno lezajsk libiaz lidzbark limanowa
lipno lipsko lodz lomza lowicz lubaczow lubartow lubin lublin lubliniec lubon lukow lwowek makow
malbork miechow miedzychod miedzyrzec miedzyrzecz mielec milicz minsk mlawa mogilno monki mragowo
myslenice myslowice myszkow naklo namyslow nidzica nisko nowogard nysa oborniki olawa olecko
olesnica olesno olkusz olsztyn opatow opoczno opole ostroda ostroleka ostrow ostrzeszow oswiecim
otmuchow otwock pabianice pajeczno parczew piaseczno piekary pila pinczow piotrkow pisz pleszew
plock plonsk poddebice police polkowice poznan proszowice prudnik pruszcz pruszkow przasnysz
przemysl przeworsk przysucha pszczyna puck pulawy pultusk pyrzyce raciborz radlin radom radomsko
radziejow radzyn rawa rawicz ropczyce rumia rybnik ryki rypin rzeszow sandomierz sanok sepolno
siedlce siemiatycze sieradz sierpc skarzysko skawina skierniewice slawno slubice slupca slupsk
sochaczew sokolka sopot sosnowiec srem sroda starachowice stargard staszow strzelce strzelin
strzyzow sulecin suwalki swarzedz swidnica swidnik swidwin swiebodzin swiecie swinoujscie szamotuly
szczecin szczecinek szczyrk szczytno szklarska sztum szydlowiec tarnobrzeg tarnow tczew terespol
tomaszow torun trzebinia trzebnica tuchola turek tychy ustka ustron ustrzyki wabrzezno wadowice
wagrowiec walbrzych walcz warszawa wegorzewo wegrow wejherowo wieliczka wielun wieruszow wisla
wloclawek wlodawa wloszczowa wolomin wolsztyn wroclaw wrzesnia wschowa wyszkow zabki zabrze zagan
zakopane zambrow zamosc zary zawiercie zgierz zgorzelec zlotoryja zlotow znin zory zwolen zyrardow
zywiec
"""

#: The other towns with a name of one word, from the full list of Polish towns of January 2026. Left
#: out are those that at least 200 people in Poland bear as a surname, Góra, Kowal or Poręba: a
#: surname sent in the clear costs more than a town masked.
SMALLER_TOWNS = """
annopol babimost barcin belzyce bialobrzegi biecz bierun biezun bircza biskupiec bisztynek
blaszki blazowa blonie bobowa bobrowniki bodzentyn bogatynia bogoria boguchwala boguszow-gorce
brody brok brusy brzeszcze bukowno busko-zdroj bychawa byczyna cedynia checiny chelmek chelmza
chociwel chocz chodecz choroszcz chorzele ciechanowiec ciechocinek cybinka czaplinek czarne
czemierniki czempin czerwionka-leszczyny czlopa czyzew dabie daleszyce debno debrzno dobczyce
dobiegniew dobra dobre dobrodzien dobrzany dobrzyca drawno drezdenko drobin drohiczyn drzewica
dukla duszniki-zdroj dzialoszyce dzialoszyn dzierzgon frampol frombork gabin gasawa gielniow
glinojeck glogowek glowno glucholazy gluszyca gniew golancz golina golub-dobrzyn goniadz gorzno
goscino gozdnica gubin hel ilowa ilza imielin inowlodz iwaniska iwonicz-zdroj izbica jasien
jastrowie jastrzebie-zdroj jedlicze jedlina-zdroj jedwabne jeziorany jutrosin kaczory kalety
kaluszyn karczew kargowa karlino kcynia kedzierzyn-kozle kety kiernozia kietrz kikol kleczew
kleszczele klodawa knyszyn kobylin kobylnica kock kolaczyce kolonowskie koluszki koniecpol
konskowola konstancin-jeziorna koprzywnica kornik korsze kostrzyn koszyce kowary kozieglowy
kozminek krajenka krasnobrod krobia kruszwica krynica-zdroj krynki krzywin kudowa-zdroj labiszyn
ladek- lapy lasin laskarzew latowicz lazy lebork ledziny leknica lesnica lipiany lobez lobzenica
lomianki lopuszno luban lubawa lubawka lubomierz lubowidz lubraniec magnuszew malogoszcz margonin
marki miastko miedzyborz miedzylesie miedzyzdroje miekinia mielno mikolajki mikstat milanowek
milomlyn miloslaw miroslawiec mlynary modliborzyce mogielnica morawica mordy mosina mrocza mrozy
muszyna mysliborz myszyniec narol nekla niemcza niemodlin nieszawa nowe nowogrod nowogrodziec
odrzywol ogrodzieniec oleszyce olsztynek opalenica opatowek opatowiec orneta orzesze orzysz
osieck osieczna osiek ostrorog otyn parzeczew paslek pasym pelczyce pelplin piaski pieniezno
pierzchnica pieszyce pilica pilzno pionki piszczac piwniczna-zdroj ploty pniewy pobiedziska
pogorzela polanica-zdroj polaniec polczyn-zdroj poniatowa poniec prabuty praszka przeclaw
przedborz przedecz przytyk pyzdry rabka-zdroj raciaz radoszyce radymno radzymin rajgrod recz
rejowiec rogozno rozan rozprza ruciane-nida rychtal rychwal rydultowy rydzyna rzepin sanniki
scinawa sejny sepopol serock siedliszcze sieniawa siennica sienno siewierz skalbmierz skarszewy
skaryszew skarzysko-kamienna skepe skoki skorcz skwierzyna slawa slesin slomniki sochocin
sompolno starozreby stawiski stawiszyn stepnica steszew stopnica strumien strzegom strzeleczki
strzelno suchedniow suchowola sulejowek sulmierzyce suprasl suraz swieradow-zdroj swierzawa
szadek szamocin szczawnica szczawno-zdroj szczebrzeszyn szczekociny szczucin szczuczyn szczytna
szlichtyngowa szprotawa szubin tarczyn tarnogrod tluszcz torzym trzcianka trzciel trzcinsko-zdroj
trzemeszno tuczno turobin tuszyn twardogora tyczyn tykocin tyszowce ujazd ujscie wachock warka
wasosz wawolnica wegliniec wegorzyno wiecbork wielbark wielen wiskitki wislica witnica wlen
wodzislaw wolborz wolbrom wolczyn wolin wozniki wronki wysmierzyce wysoka wyszogrod zabno zagorz
zakliczyn zakroczym zaniemysl zarki zawadzkie zawichost zbaszyn zbaszynek zdroj zduny zlocieniec
zloczew zmigrod zuromin zwierzyniec zychlin
"""

#: Towns the two lists above leave out, as their name has more words, ends as towns do or is a
#: surname too. Beside a first name none of them is read; after "Miasto" alone on its line they are.
#: Written from memory, not from the register: a town missing here stays in the clear there. A comma
#: apart.
TOWNS_AFTER_THEIR_LABEL = """
alwernia, andrychow, baranow sandomierski, bardo, barwice, biala piska, biala rawska, blachownia,
bojanowo, bolimow, bolkow, borek wielkopolski, brzesc kujawski, buk, bystrzyca klodzka, chmielnik,
chojna, chojnow, chorzow, ciezkowice, czarna bialostocka, czarna woda, czechowice-dziedzice,
czerwiensk, dabrowa bialostocka, dabrowa gornicza, dabrowa tarnowska, dobre miasto, dobrzyn nad
wisla, dolsk, dynow, glogow malopolski, gora kalwaria, gorowo ilaweckie, gorzow slaski, gryfow
slaski, halinow, jablonowo pomorskie, janikowo, janow lubelski, janowiec wielkopolski, jaworzyna
slaska, jedrzejow, jelcz-laskowice, jelenia gora, jordanow, jozefow, kalisz pomorski, kalwaria
zebrzydowska, kamien krajenski, kamien pomorski, kamienna gora, kamiensk, kanczuga, kazimierz
dolny, kazimierza wielka, klecko, klimontow, kobylka, konstantynow lodzki, kostrzyn nad odra,
kowal, kowalewo pomorskie, kozuchow, krosno odrzanskie, krzanowice, krzepice, krzeszowice, krzyz
wielkopolski, ladek-zdroj, lagow, lesna, lewin brzeski, lubniewice, lubsko, lutomiersk, lwowek,
lwowek slaski, miasteczko krajenskie, miasteczko slaskie, miejska gorka, mieroszow, minsk
mazowiecki, mirsk, moryn, mszana dolna, murowana goslina, niepolomice, nowa deba, nowa ruda, nowa
sarzyna, nowa slupia, nowa sol, nowe brzesko, nowe miasteczko, nowe miasto lubawskie, nowe miasto
nad pilica, nowe skalmierzyce, nowe warpno, nowogrod bobrzanski, nowy dwor gdanski, nowy dwor
mazowiecki, nowy korczyn, nowy sacz, nowy staw, nowy targ, nowy tomysl, nowy wisnicz, olszyna,
ozarow mazowiecki, ozorkow, paczkow, piechowice, piensk, podkowa lesna, prochowice, prusice,
przemkow, radkow, radlow, radomysl wielki, radzionkow, raszkow, resko, ruda slaska, rudnik nad
sanem, rzgow, sedziszow malopolski, sianow, siemianowice slaskie, skala, slawkow, sobotka, sokolow
malopolski, sokolow podlaski, solec kujawski, stalowa wola, stary sacz, stoczek lukowski, stronie
slaskie, strykow, sucha beskidzka, sulkowice, swiatniki gorne, swietochlowice, tarnowskie gory,
tolkmicko, toszek, trzebiatow, tuchow, tuliszkow, tychowo, uniejow, warta, wojcieszow, wojkowice,
wojnicz, wolow, wysokie mazowieckie, zabkowice slaskie, zagorow, zarow, zator, zawidow, zdunska
wola, zdzieszowice, zelow, zerkow, ziebice, zielona gora, zielonka, zloty stok, zukowo
"""

#: Capitals and countries.
ABROAD = """
amsterdam anglia ateny austria belgia berlin bialorus bruksela budapeszt chiny czechy dania drezno
dublin estonia finlandia francja grecja hamburg hiszpania holandia irlandia japonia kanada kijow
kopenhaga lipsk litwa lizbona londyn lotwa luksemburg lwow madryt mediolan monachium moskwa niemcy
norwegia oslo paryz polska portugalia praga rosja rumunia rzym slowacja slowenia sztokholm
szwajcaria szwecja turcja ukraina usa wegry wieden wilno wlochy zurych
"""

#: Departments of a company.
DEPARTMENTS = """
analiza analizy audyt bhp biuro centrala dostawy dyrekcja eksport export finanse gastronomia handel
import instalacje inwestycje jakosc kadry kasa kuchnia logistyka magazyn marketing nadzor obsluga
ochrona oddzial personel place prawny prawo produkcja projekty przetargi recepcja reklama rozwoj
sekretariat serwis sklep sprzedaz szkolenia techniczny transport utrzymanie warsztat zakupy
zaopatrzenie zarzad
"""

#: Trades and posts.
TRADES = """
admin analityk architekt asystent asystentka brygadzista developer doradca handlowiec informatyk
inzynier junior kasjer kasjerka konsultant kucharka lekarz magazynier majster manager menedzer
monter nauczyciel nauczycielka operator opiekun pielegniarka praktykant programista projektant
przedstawiciel recepcjonistka sekretarka senior specjalista spedytor sprzedawca stazysta tester
tokarz trener wlasciciel
"""

#: Statuses, remarks and kinship.
REMARKS = """
aktywna aktywny anulowano brak chora choroba chory cito delegacja gosc gotowe inne jutro klient
kobieta mama maz mezczyzna nie nieaktywny nieobecna nieobecny niski nowa nowy obecna obecny odmowa
ojciec oplacone partner pilne potwierdzone rano razem siostra stala staly suma syn tak tata umowa
urlop wieczorem wolne wyslane wysoki zalegle zaliczone zatwierdzone zdalnie zlecenie zona
"""

#: The calendar. Marzec, Maj and Sobota are surnames too, which a column of surnames settles.
CALENDAR = """
czerwiec czwartek grudzien kwiecien lipiec listopad luty maj marzec niedziela pazdziernik piatek
poniedzialek sierpien sobota sroda styczen wrzesien wtorek
"""

#: What a list hands out or books next to a name, and what people do or are there. As above, no word
#: that at least 100 people bear as a surname, "sala", "kawa" or "szczotka", stands here.
THINGS = """
agregat aparat auto autobus bateria biurko butelka ciagnik ciezarowka czajnik czytnik dalmierz
dostawczak drukarka dyktafon ekran ekspres fartuch filtr fotel frezarka furgon gasnica glosnik
gogle grzejnik hulajnoga kabel kamera kamizelka kanapa kasetka klawiatura klucze kombi komputer
koparka kopiarka kosiarka krzeslo kurtka ladowarka latarka lodowka lornetka mebel meble
mikrofalowka mikrofon monitor motocykl mysz naczepa naczynia narzedzia niszczarka nosze notebook
notes obuwie odkurzacz odziez okulary parasol pendrive plecak podkladka projektor przedluzacz
przyczepa regal rekawiczki router samolot sejf skaner skrzynia skuter sluchawki smartfon spawarka
spodnie sprzet stol stolik szafa szafka szlifierka tablet telewizor terminal tir tokarka token
traktor tramwaj uniform van wiertarka wiertlo wkretarka wozek zasilacz zestaw zszywacz
"""
PLACES = """
archiwum basen biblioteka brama bufet cela dyzurka gabinet garaz hol hotel kantyna kontener
korytarz laboratorium lazienka lobby ogrod parter poddasze podworko prosektorium przedszkole
przychodnia schody skrytka strych studio swietlica szpital teren toaleta wejscie winda wyjscie
zaklad zlobek
"""
PAPERS = """
aneks angaz ankieta arkusz badania cennik certyfikat czesne diagnoza dyplom formularz harmonogram
kalendarz karnet koperta korekta kosztorys kredyt kwestionariusz limit nadgodziny nadplata
nagroda nota opinia paragon pensja plakietka podwyzka premia prowizja przelew przepustka raport
regulamin ryczalt staz stypendium uprawnienia weksel wizytowka wymiar zapomoga zasilek zwrot
"""
MORE_REMARKS = """
absolwent absolwentka alergia audytor awans awaria babcia babysitter barman betoniarz bezrobotny
brat bratowa brukarz chrzest chrzestna chrzestny ciaza corka deser dializa dieta dojazd dostawca
dyspozytor dyzur dyzurny egzamin ekspedientka elektromonter emeryt emerytka emerytura etatowy
ferie glazurnik glosne gluten goniec grypa herbata hostessa instruktor instruktorka inwalida
kadrowa kanapka kanapki kelnerka kierowniczka kontrola kontroler koordynatorka kurier kuzyn
kuzynka kwarantanna lakiernik laktoza lektor liderka lunch mieso motorniczy murarz nadzorca
narada narzeczona narzeczony niania noc nocka nocleg obiad oboz ochroniarz odbior odwyk oferta
operatorka opiekunka orzechy owoce pakowacz parafia pierogi pizza pobyt podroz poludnie
popoludnie poranek porazka porod portier posadzkarz powrot pracownica prezent prezenter prezeska
probny projektantka przeglad przeprowadzka przyjazd referent referentka rekruter remont renta
rodzic rowniez ryby sanatorium sanitariusz sasiad sasiadka serwisant sesja siostrzeniec slub
sluzba sortowacz spacer spawacz sport sprzataczka sprzedawczyni studentka studia swieto szatniarz
szef szefowa szwagier szwagierka tapicer tesc tesciowa tlumacz tynkarz uczen uczennica
uczestniczka vege weekend wegan weganin weganka wege wegetarianin wesele wiecej wieprzowina
wizyta wnuczka wolontariat wolontariusz wolowina wtorki wycieczka wyjazd wykladowca wyniki zabieg
zaopatrzeniowiec zastepca zbrojarz zmiana
"""
