// The PolAnon tool: this file draws it and its results. Masking is done by an engine behind one seam,
// the interface of a Web Worker: postMessage(job, transfer), onmessage, onerror and terminate().
//
// On a website the engine is a real Worker, worker.js beside this file, which runs PolAnon in the
// browser. An app defines window.PolAnonEngine before this file runs:
//
//   create()      returns the engine
//   maxFiles      files at once, 10 by default
//   maxFileBytes  bytes in one file, 25 MB by default
//   maxText       characters in the text field, no limit by default
//   typingPause   milliseconds without a key before the text is masked, 120 by default
//   strings       { pl: {...}, en: {...} }, texts that replace the ones below
//   compact       true leaves the working parts alone: no numbers of steps, no examples and their
//                 mock answer, no hints. Labels, warnings and errors stay. False by default
//
// The engine sends { type: "ready", version, features }, and features is optional: "keep" shows
// "Don't hide this", "ner" says whether the language model is on, "ocr" that scans are read,
// "clear" that the job "clear" starts a new case. Then "Clear" empties everything: the text, the
// files, the words and the labels. A mask result may say "settle": the text gave away a value that
// a file may hold, and the job "settle" returns the files masked again.
//
// Copy and Download give out only what belongs to what is on the page: while a job that can change it
// is under way they are off, and the result of a job that a later one replaced is not shown.
//
// The text and the files go to the engine and nowhere else: this file sends nothing, stores nothing
// and sets no cookies.
(function () {
  "use strict";

  var root = document.getElementById("tool");
  if (!root) return;
  var me = document.currentScript;
  var EN = (document.documentElement.lang || "").toLowerCase().indexOf("en") === 0;

  var own = window.PolAnonEngine || null;
  var MAX_FILES = (own && own.maxFiles) || 10;
  var MAX_FILE_BYTES = (own && own.maxFileBytes) || 25 * 1024 * 1024;
  var MAX_TEXT = (own && own.maxText) || Infinity;
  var TYPING_PAUSE = (own && own.typingPause) || 120;
  var COMPACT = !!(own && own.compact);
  var ACCEPT = ".docx,.xlsx,.xlsm,.pdf,.csv,.tsv,.txt,.md,.json";
  var ACCEPT_OCR = ",.png,.jpg,.jpeg,.webp,.tif,.tiff,.bmp";

  var T = EN ? {
    loading: "Loading PolAnon into your browser…",
    starting: "Starting PolAnon…",
    ready: "PolAnon {v} is running in your browser",
    failed: "The tool could not start in this browser. Try a current Chrome, Edge, Firefox or Safari.",
    closed: "PolAnon has been closed. Its files and labels are gone, so this page no longer works.",
    working: "Masking…",
    workingFor: "Masking… {n} s",
    textTooLong: "This text is too long to mask here: {n} characters, and the limit is {max}. Split it, or add it as a file.",
    changed: "This file changed after you downloaded it. Download it again.",
    tooManyTerms: "Not hidden: {list}. You can hide up to 200 words. Remove one to add another.",
    replaced: "PolAnon was opened in another window, and works there. Close this one.",
    nerOn: "The language model is on: places and unusual names are recognised too.",
    nerOff: "Only the rules are working, because the language model is not installed. Places and unusual names may stay, so read the result carefully.",
    maskFailed: "This text could not be masked. Do not send it to an AI.",
    paused: "Data saver is on, so the tool waits for you.",
    start: "Start the tool (about 10 MB)",
    private: "Runs on this device · connections to other servers: {n}",
    step1: "Your text and files",
    examples: "Examples",
    exampleNames: { invoice: "Invoice", complaint: "Complaint", recruitment: "Recruitment", contract: "Contract" },
    clear: "Clear",
    inputHint: "Type or paste your own text. The result changes as you type.",
    drop: "Drop files here or choose them from your disk",
    dropHint: "Word, Excel, PDF with text, CSV, TXT, JSON · up to 10 files, 25 MB each",
    dropHintOcr: "",
    filesLabel: "Add files",
    fileList: "Your files",
    masking: "masking…",
    fileDone: "masked: {n}",
    fileNone: "no personal data found",
    asText: "saved as text: {name}",
    download: "Download",
    downloadOf: "Download the masked {name}",
    remove: "Remove",
    removeOf: "Remove {name}",
    errors: {
      unsupported: "This kind of file is not read here. Save it as Word, Excel, PDF, CSV or TXT.",
      ocr_unavailable: "This is a scan or a photo. The browser tool reads only files with text.",
      unreadable: "The file is damaged or protected with a password. Save it again without a password.",
      unpacks_too_large: "The file is too large once unpacked. Split it into smaller files.",
      image_too_large: "This is a picture. The browser tool reads only files with text.",
      failed: "This file could not be masked.",
      too_much_text: "This file has too much text: the limit is a million characters, about 400 pages. Split it.",
      too_big: "The file is larger than 25 MB.",
      too_many: "Up to 10 files at once. Remove one to add another."
    },
    step2: "Paste this into your AI chat",
    waiting: "The result appears once PolAnon has loaded.",
    none: "No personal data found in this text.",
    count: "Masked: {n}",
    copy: "Copy",
    copyWhat: " the text for the AI",
    copied: "Copied",
    copiedAll: "Copied the text for the AI.",
    copyFailed: "Couldn’t copy. The text is selected, press Ctrl+C.",
    preview: "{name}: what the AI gets",
    previewCut: "The beginning of the file. The downloaded file is whole.",
    hideTitle: "Something left? Hide it yourself",
    hideLabel: "Word or phrase to hide",
    hidePlaceholder: "e.g. a surname the tool missed",
    hide: "Hide this too",
    hideHint: "Select a piece of the text above or type it here. Each grammatical form is hidden separately.",
    hidden: "Hidden by you",
    unhide: "Stop hiding {term}",
    keepTitle: "Hidden by mistake? Uncover it",
    keepPlaceholder: "e.g. the name of a product taken for a company",
    keep: "Don’t hide this",
    keepOf: "Don’t hide {term}",
    keepColumn: "Uncover",
    keepHint: "Works for names of places, companies and things. Numbers, addresses and people recognised by the rules always stay hidden.",
    kept: "Not hidden, by your choice",
    unkeep: "Hide {term} again",
    refused: {
      invalid: "Type a whole word from the text, not a label or a single letter.",
      yours: "“{term}” is on your own list of hidden words. Remove it from that list first.",
      identifier: "“{term}” stays hidden: it is, or is part of, a number, an address, an e-mail or another identifier. PolAnon never uncovers those.",
      person: "“{term}” stays hidden: the rules recognised a person, for example by a first name or a form of address. PolAnon never uncovers people it is sure of.",
      part: "“{term}” is only a part of a longer hidden name. Use the whole name, as the table of labels shows it.",
      not_hidden: "“{term}” is not hidden in this text or these files.",
      too_many: "“{term}” stays hidden: you can uncover up to 200 words. Remove one to add another.",
      still_hidden: "“{term}” stays hidden: PolAnon’s rules recognised it in this text."
    },
    keepFailed: "This could not be checked. Everything stays hidden.",
    tableTitle: "Table of labels",
    tableWhere: "· stays in your browser and is gone when you close the tab",
    token: "Label",
    value: "Real value",
    step3: "Paste the AI’s answer and get your data back",
    answerPlaceholder: "Paste the answer from your AI chat here.",
    answerMock: "This is a mock answer, because the tool connects to no AI. Copy the text from step 2 into your AI chat and paste its answer here: the labels turn back into the real data.",
    answerHint: "Paste the answer from your AI chat. Labels from the table turn back into the real data, and <OSOBA_1:celownik> comes back declined.",
    youSee: "You see",
    copyRestored: " the answer with the real data",
    rest: "Other data: {list}."
  } : {
    loading: "Ładowanie PolAnon w przeglądarce…",
    starting: "Uruchamianie PolAnon…",
    ready: "PolAnon {v} działa w Twojej przeglądarce",
    failed: "Narzędzie nie uruchomiło się w tej przeglądarce. Spróbuj w aktualnym Chrome, Edge, Firefox albo Safari.",
    closed: "PolAnon został zamknięty. Pliki i etykiety są usunięte, więc ta strona już nie działa.",
    working: "Maskuję…",
    workingFor: "Maskuję… {n} s",
    textTooLong: "Ten tekst jest za długi: ma {n} znaków, a limit to {max}. Podziel go albo dodaj jako plik.",
    changed: "Plik zmienił się po pobraniu, pobierz ponownie.",
    tooManyTerms: "Nie ukryto: {list}. Możesz ukryć najwyżej 200 słów. Usuń któreś, żeby dodać następne.",
    replaced: "PolAnon otwarto w innym oknie i działa teraz tam. To okno możesz zamknąć.",
    nerOn: "Model językowy działa: rozpoznawane są też miejscowości i nietypowe nazwy.",
    nerOff: "Działają same reguły, bo model językowy nie jest zainstalowany. Miejscowości i nietypowe nazwy mogą zostać, więc uważnie przeczytaj wynik.",
    maskFailed: "Tego tekstu nie udało się zamaskować. Nie wysyłaj go do AI.",
    paused: "Masz włączone oszczędzanie danych, więc narzędzie czeka na Ciebie.",
    start: "Uruchom narzędzie (ok. 10 MB)",
    private: "Działa na tym urządzeniu · połączenia z innymi serwerami: {n}",
    step1: "Twój tekst i pliki",
    examples: "Przykłady",
    exampleNames: { faktura: "Faktura", reklamacja: "Reklamacja", rekrutacja: "Rekrutacja", umowa: "Umowa" },
    clear: "Wyczyść",
    inputHint: "Wpisz albo wklej własny tekst. Wynik zmienia się na bieżąco.",
    drop: "Upuść tu pliki albo wybierz je z dysku",
    dropHint: "Word, Excel, PDF z tekstem, CSV, TXT, JSON · do 10 plików po 25 MB",
    dropHintOcr: "",
    filesLabel: "Dodaj pliki",
    fileList: "Twoje pliki",
    masking: "maskuję…",
    fileDone: "zamaskowano: {n}",
    fileNone: "nie znaleziono danych osobowych",
    asText: "zapisany jako tekst: {name}",
    download: "Pobierz",
    downloadOf: "Pobierz zamaskowany plik {name}",
    remove: "Usuń",
    removeOf: "Usuń plik {name}",
    errors: {
      unsupported: "Tego rodzaju pliku narzędzie nie czyta. Zapisz go jako Word, Excel, PDF, CSV albo TXT.",
      ocr_unavailable: "To skan albo zdjęcie. Narzędzie w przeglądarce czyta tylko pliki z tekstem.",
      unreadable: "Plik jest uszkodzony albo chroniony hasłem. Zapisz go ponownie bez hasła.",
      unpacks_too_large: "Po rozpakowaniu plik jest za duży. Podziel go na mniejsze.",
      image_too_large: "To obraz. Narzędzie w przeglądarce czyta tylko pliki z tekstem.",
      failed: "Tego pliku nie udało się zamaskować.",
      too_much_text: "W tym pliku jest za dużo tekstu: limit to milion znaków, około 400 stron. Podziel go.",
      too_big: "Plik ma więcej niż 25 MB.",
      too_many: "Najwyżej 10 plików naraz. Usuń któryś, żeby dodać następny."
    },
    step2: "To wklejasz do czatu z AI",
    waiting: "Wynik pojawi się, gdy PolAnon się załaduje.",
    none: "W tym tekście nie ma danych osobowych.",
    count: "Zamaskowano: {n}",
    copy: "Kopiuj",
    copyWhat: " tekst dla AI",
    copied: "Skopiowano",
    copiedAll: "Skopiowano tekst dla AI.",
    copyFailed: "Nie udało się skopiować. Tekst jest zaznaczony, naciśnij Ctrl+C.",
    preview: "{name}: co dostanie AI",
    previewCut: "Początek pliku. Pobrany plik jest cały.",
    hideTitle: "Coś zostało? Ukryj to sam",
    hideLabel: "Słowo albo fragment do ukrycia",
    hidePlaceholder: "np. nazwisko, którego narzędzie nie złapało",
    hide: "Ukryj też to",
    hideHint: "Zaznacz fragment w tekście powyżej albo wpisz go tutaj. Każdą odmianę słowa ukrywa się osobno.",
    hidden: "Ukryte przez Ciebie",
    unhide: "Przestań ukrywać: {term}",
    keepTitle: "Ukryte przez pomyłkę? Odkryj to",
    keepPlaceholder: "np. nazwa produktu wzięta za firmę",
    keep: "Nie ukrywaj tego",
    keepOf: "Nie ukrywaj: {term}",
    keepColumn: "Odkryj",
    keepHint: "Działa dla nazw miejsc, firm i rzeczy. Numery, adresy i osoby rozpoznane przez reguły zawsze zostają ukryte.",
    kept: "Nieukrywane na Twoje życzenie",
    unkeep: "Ukrywaj znowu: {term}",
    refused: {
      invalid: "Wpisz całe słowo z tekstu, a nie etykietę ani jedną literę.",
      yours: "„{term}” jest na Twojej liście ukrytych słów. Najpierw usuń je z tej listy.",
      identifier: "„{term}” zostaje ukryte: to numer, adres, e-mail albo inny identyfikator lub jego część. Takich danych PolAnon nigdy nie odkrywa.",
      person: "„{term}” zostaje ukryte: reguły rozpoznały osobę, na przykład po imieniu albo po słowie „pan” lub „pani”. Takich osób PolAnon nigdy nie odkrywa.",
      part: "„{term}” to tylko część dłuższej ukrytej nazwy. Podaj całą nazwę, tak jak w tabeli etykiet.",
      not_hidden: "„{term}” nie jest ukryte w tym tekście ani w plikach.",
      too_many: "„{term}” zostaje ukryte: możesz odkryć najwyżej 200 słów. Usuń któreś, żeby dodać następne.",
      still_hidden: "„{term}” zostaje ukryte: rozpoznały je w tym tekście reguły PolAnon."
    },
    keepFailed: "Nie udało się tego sprawdzić. Wszystko zostaje ukryte.",
    tableTitle: "Tabela etykiet",
    tableWhere: "· zostaje w Twojej przeglądarce i znika po zamknięciu karty",
    token: "Etykieta",
    value: "Prawdziwa wartość",
    step3: "Wklej odpowiedź AI i odzyskaj dane",
    answerPlaceholder: "Wklej tutaj odpowiedź ze swojego czatu z AI.",
    answerMock: "To udawana odpowiedź, bo narzędzie nie łączy się z żadnym AI. Skopiuj tekst z kroku 2 do swojego czatu z AI i wklej tu jego odpowiedź: etykiety wrócą jako prawdziwe dane.",
    answerHint: "Wklej odpowiedź ze swojego czatu z AI. Etykiety z tabeli wrócą jako prawdziwe dane, a <OSOBA_1:celownik> wróci odmienione.",
    youSee: "Ty widzisz",
    copyRestored: " odpowiedź z prawdziwymi danymi",
    rest: "Pozostałe dane: {list}."
  };

  var ownStrings = (own && own.strings && own.strings[EN ? "en" : "pl"]) || {};
  Object.keys(ownStrings).forEach(function (key) {
    if (typeof ownStrings[key] === "string") T[key] = ownStrings[key];
    else Object.keys(ownStrings[key]).forEach(function (part) { T[key][part] = ownStrings[key][part]; });
  });

  // The examples: invented data, with numbers whose checksums are right.
  var EXAMPLES = EN ? {
    invoice: "Please correct the invoice for Jan Kowalski, PESEL 50810112354, account PL61 1090 1014 0000 0712 1981 2874. Send the confirmation to jan.kowalski@example.com.",
    complaint: "Please draft a reply to this complaint. Customer: Jan Kowalski, PESEL 50810112354, phone 123 456 789, email jan.kowalski@example.com. Refund to account PL61 1090 1014 0000 0712 1981 2874. Seller: Przykład Handel Sp. z o.o.",
    recruitment: "Candidate Anna Nowak (anna.nowak@example.com, phone 600 700 800) lives at ul. Zwycięstwa 12, 44-100 Gliwice. Please review her CV and book an interview with Piotr Wiśniewski.",
    contract: "The contract is signed by Przykład Handel Sp. z o.o., NIP 526-000-12-46, REGON 123456785, KRS 0000123456, represented by its CEO Tomasz Zieliński, ID card ABA 300000."
  } : {
    faktura: "Proszę o korektę faktury dla Jana Kowalskiego, PESEL 50810112354, konto PL61 1090 1014 0000 0712 1981 2874. Potwierdzenie proszę wysłać na jan.kowalski@example.com.",
    reklamacja: "Proszę przygotować odpowiedź na reklamację. Klient: Jan Kowalski, PESEL 50810112354, tel. 123 456 789, e-mail jan.kowalski@example.com. Zwrot na konto PL61 1090 1014 0000 0712 1981 2874. Sprzedawca: Przykład Handel Sp. z o.o.",
    rekrutacja: "Kandydatka Anna Nowak (anna.nowak@example.com, tel. 600 700 800) mieszka przy ul. Zwycięstwa 12, 44-100 Gliwice. Proszę ocenić jej CV i umówić rozmowę z Piotrem Wiśniewskim.",
    umowa: "Umowę zawiera Przykład Handel Sp. z o.o., NIP 526-000-12-46, REGON 123456785, KRS 0000123456, reprezentowana przez prezesa Tomasza Zielińskiego, nr dowodu ABA 300000."
  };

  // A mock answer to the examples, made of the labels that really came out of the masking.
  // {t:celownik} is a label with a grammatical case: PolAnon gives the name back declined.
  var ANSWER = EN ? [
    ["OSOBA", 1, "The reply to {t} is ready."],
    ["FIRMA", 1, "I will send the invoice for {t} today."],
    ["PESEL", 1, "PESEL {t} has a valid checksum."],
    ["NIP", 1, "Tax ID {t} is valid."],
    ["IBAN", 1, "The refund goes to account {t}."],
    ["EMAIL", 1, "I will send the confirmation to {t}."],
    ["TELEFON", 1, "If anything is unclear, I will call {t}."],
    ["ADRES", 1, "The parcel goes to {t}."],
    ["OSOBA", 2, "A copy goes to {t}."]
  ] : [
    ["OSOBA", 1, "Odpowiedź dla {t:dopełniacz} jest gotowa."],
    ["FIRMA", 1, "Fakturę dla {t} wyślę jeszcze dziś."],
    ["PESEL", 1, "PESEL {t} ma poprawną sumę kontrolną."],
    ["NIP", 1, "NIP {t} jest poprawny."],
    ["IBAN", 1, "Zwrot trafi na konto {t}."],
    ["EMAIL", 1, "Potwierdzenie wyślę na adres {t}."],
    ["TELEFON", 1, "W razie pytań zadzwonię pod numer {t}."],
    ["ADRES", 1, "Przesyłkę nadam na adres {t}."],
    ["OSOBA", 2, "Kopię przekażę {t:celownik}."]
  ];

  // What stands in for a placeholder, as it is: in a plain string, "$&" of a file's name would be
  // read as an instruction to replace().
  function literal(value) {
    return function () { return String(value); };
  }

  // ---------- Building the tool (always through textContent: no text ever becomes HTML) ----------
  function h(tag, attrs, children) {
    var el = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (key) {
      if (key === "text") el.textContent = attrs[key];
      else if (key === "hidden") el.hidden = !!attrs[key];
      else el.setAttribute(key, attrs[key]);
    });
    (children || []).forEach(function (child) {
      el.appendChild(typeof child === "string" ? document.createTextNode(child) : child);
    });
    return el;
  }

  function sr(text) { return h("span", { "class": "sr-only", text: text }); }

  function title(number, content) {
    var step = h("span", { "class": "n", "aria-hidden": "true", text: String(number) });
    return h("h2", { "class": "panel-title" }, COMPACT ? [content] : [step, content]);
  }

  // A line that explains a field. In the compact form nothing explains, so nothing is described either.
  function hint(id, text) { return h("p", { "class": "panel-note", id: id, text: text }); }
  function full(parts) { return COMPACT ? [] : parts; }
  function described(el, id) { if (!COMPACT) el.setAttribute("aria-describedby", id); return el; }

  var firstExample = Object.keys(EXAMPLES)[0];
  var state = h("p", { "class": "try-state", id: "try-state", role: "status", "data-state": "loading" }, [
    h("span", { "class": "dot", "aria-hidden": "true" }), h("span", { id: "try-state-text", text: T.loading })
  ]);
  var stateText = state.lastChild;
  var startBtn = h("button", { "class": "btn btn-small", id: "try-start", type: "button", hidden: true, text: T.start });
  var privateNote = h("p", { "class": "try-private", id: "try-private", text: T.private.replace("{n}", literal("0")) });
  var modeNote = h("p", { "class": "tool-mode", id: "try-mode", role: "status", hidden: true });

  var input = described(h("textarea", { "class": "try-input", id: "try-input", rows: "4", spellcheck: "false", autocomplete: "off" }), "try-input-hint");
  input.value = COMPACT ? "" : EXAMPLES[firstExample];
  var chips = Object.keys(EXAMPLES).map(function (key) {
    return h("button", { type: "button", "data-example": key, "aria-pressed": key === firstExample ? "true" : "false", text: T.exampleNames[key] });
  });
  var clearBtn = h("button", { type: "button", "class": "copy", id: "try-clear", text: T.clear });
  var fileInput = h("input", { type: "file", id: "try-files", "class": "sr-only", multiple: "", accept: ACCEPT, "aria-describedby": "try-drop-hint" });
  var drop = h("label", { "class": "tool-drop", id: "try-drop", "for": "try-files" }, [
    h("strong", { text: T.drop }), h("span", { id: "try-drop-hint", text: T.dropHint })
  ]);
  var dropHint = drop.lastChild;
  var fileList = h("ul", { "class": "tool-files", id: "try-file-list", "aria-label": T.fileList, hidden: true });
  var fileNote = h("p", { "class": "panel-note tool-error", id: "try-file-note", role: "alert", hidden: true });

  var count = h("span", { "class": "count", id: "try-count" });
  var copyBtn = h("button", { type: "button", "class": "copy", id: "try-copy" }, [T.copy, sr(T.copyWhat)]);
  var maskedOut = h("div", { "class": "try-text", id: "try-masked", text: T.waiting });
  var noneNote = h("p", { "class": "panel-note", id: "try-none", hidden: true, text: T.none });
  var previews = h("div", { "class": "tool-previews", id: "try-previews" });
  var outputs = h("div", { id: "try-outputs" }, [maskedOut, noneNote, previews]);
  var termInput = described(h("input", { type: "text", "class": "tool-term", id: "try-term", autocomplete: "off", spellcheck: "false", maxlength: "200", placeholder: T.hidePlaceholder }), "try-hide-hint");
  var hideBtn = h("button", { type: "submit", "class": "btn btn-small", id: "try-hide", text: T.hide });
  var hideNote = h("p", { "class": "panel-note tool-error", id: "try-hide-note", role: "alert", hidden: true });
  var hideForm = h("form", { "class": "tool-hide", id: "try-hide-form" }, [
    h("label", { "class": "try-subtitle", "for": "try-term", text: T.hideTitle }),
    h("div", { "class": "tool-hide-row" }, [termInput, hideBtn]),
    hideNote
  ].concat(full([hint("try-hide-hint", T.hideHint)])));
  var termsTitle = h("h3", { "class": "try-subtitle", id: "try-terms-title", hidden: true, text: T.hidden });
  var termList = h("ul", { "class": "tool-terms", id: "try-terms", "aria-labelledby": "try-terms-title", hidden: true });
  var keepInput = described(h("input", { type: "text", "class": "tool-term", id: "try-keep", autocomplete: "off", spellcheck: "false", maxlength: "200", placeholder: T.keepPlaceholder }), "try-keep-hint");
  var keepBtn = h("button", { type: "submit", "class": "btn btn-small", id: "try-keep-btn", text: T.keep });
  var keepNote = h("p", { "class": "panel-note tool-error", id: "try-keep-note", role: "alert", hidden: true });
  var keepForm = h("form", { "class": "tool-hide", id: "try-keep-form", hidden: true }, [
    h("label", { "class": "try-subtitle", "for": "try-keep", text: T.keepTitle }),
    h("div", { "class": "tool-hide-row" }, [keepInput, keepBtn]),
    keepNote
  ].concat(full([hint("try-keep-hint", T.keepHint)])));
  var keptTitle = h("h3", { "class": "try-subtitle", id: "try-kept-title", hidden: true, text: T.kept });
  var keptList = h("ul", { "class": "tool-terms", id: "try-kept", "aria-labelledby": "try-kept-title", hidden: true });
  var tableTitle = h("h3", { "class": "try-subtitle", id: "try-table-title", hidden: true }, [T.tableTitle].concat(full([" ", h("span", { text: T.tableWhere })])));
  var tbody = h("tbody");
  var table = h("table", { "class": "tokens", id: "try-table", "aria-labelledby": "try-table-title", hidden: true }, [
    h("thead", {}, [h("tr", {}, [h("th", { scope: "col", text: T.token }), h("th", { scope: "col", text: T.value })])]), tbody
  ]);

  var answer = described(h("textarea", { "class": "try-input", id: "try-answer", rows: "3", spellcheck: "false", autocomplete: "off", placeholder: T.answerPlaceholder }), "try-answer-hint");
  var answerHint = hint("try-answer-hint", T.answerMock);
  var restoredOut = h("div", { "class": "try-text", id: "try-restored" });
  var copyRestoredBtn = h("button", { type: "button", "class": "copy", id: "try-copy-restored", disabled: "" }, [T.copy, sr(T.copyRestored)]);
  var live = h("p", { "class": "sr-only", id: "try-live", "aria-live": "polite" });

  root.textContent = "";
  [
    h("div", { "class": "try-top" }, [state, startBtn])
  ].concat(full([privateNote]), [
    modeNote,
    h("div", { "class": "panel" }, [
      h("div", { "class": "panel-head" }, [
        title(1, h("label", { "for": "try-input", text: T.step1 }))
      ].concat(full([h("div", { "class": "chips", role: "group", "aria-label": T.examples }, chips)]), [clearBtn])),
      input
    ].concat(full([hint("try-input-hint", T.inputHint)]), [fileInput, drop, fileNote, fileList])),
    h("div", { "class": "panel" }, [
      h("div", { "class": "panel-head" }, [title(2, T.step2), count, copyBtn]),
      outputs, hideForm, termsTitle, termList, tableTitle, table, keepForm, keptTitle, keptList
    ]),
    h("div", { "class": "panel" }, [
      h("div", { "class": "panel-head" }, [title(3, h("label", { "for": "try-answer", text: T.step3 }))]),
      answer
    ].concat(full([answerHint]), [
      h("div", { "class": "panel-head tool-subhead" }, [h("h3", { "class": "try-subtitle", text: T.youSee }), copyRestoredBtn]),
      restoredOut
    ])),
    live
  ]).forEach(function (el) { root.appendChild(el); });

  // ---------- State ----------
  var worker = null, isReady = false, features = {}, jobId = 0, lastMask = 0, lastRestore = 0, lastFiles = 0;
  var mapping = {}, maskedText = "", restoredText = "", exampleMode = !COMPACT, answerTouched = false;
  var files = [];        // { id, name, pending, error, out, count, preview, cut }
  var downloads = {};    // a job's id -> the name to save its file under
  // The jobs whose results the page waits for. Until they are here, what it shows may be old.
  var typing = false, textJob = 0, answerWaits = false, restoreJob = 0, filesJob = 0, wordsJob = 0;
  var busySince = 0, busyTimer = null, ended = false;
  var workerForeign = 0, fileSeq = 0;
  var maskTimer = null, restoreTimer = null, announceTimer = null;

  function setState(name, text) {
    state.setAttribute("data-state", name);
    stateText.textContent = text;
  }

  function say(text) {
    clearTimeout(announceTimer);
    announceTimer = setTimeout(function () { live.textContent = text; }, 700);
  }

  // How many times the page and the engine connected to a server other than this one. A measurement
  // taken by the browser, not a promise: the page's CSP blocks such connections, so it stays zero.
  function drawPrivate() {
    var foreign = 0;
    try {
      foreign = performance.getEntriesByType("resource").filter(function (entry) {
        return new URL(entry.name, location.href).origin !== location.origin;
      }).length;
    } catch (e) { foreign = 0; }
    privateNote.textContent = T.private.replace("{n}", literal(String(foreign + workerForeign)));
    privateNote.setAttribute("data-foreign", String(foreign + workerForeign));
  }

  // ---------- What may be taken off the page ----------
  function filesBusy() { return filesJob > 0; }
  function textBusy() { return typing || textJob > 0 || filesBusy(); }
  function answerBusy() { return textBusy() || answerWaits || restoreJob > 0; }

  // Copy and Download work only on results that belong to what the page holds now.
  function drawBusy() {
    var text = textBusy(), restoring = answerBusy();
    copyBtn.disabled = ended || text || !maskedText;
    copyRestoredBtn.disabled = ended || restoring || !restoredText;
    Array.prototype.forEach.call(fileList.querySelectorAll("button[data-download]"), function (b) { b.disabled = ended || text; });
    outputs.setAttribute("aria-busy", String(isReady && text));
    restoredOut.setAttribute("aria-busy", String(isReady && restoring));
    if (isReady && text) {
      if (!busyTimer) {
        busySince = Date.now();
        busyTimer = setInterval(drawCount, 1000);
      }
    } else {
      clearInterval(busyTimer);
      busyTimer = null;
    }
    drawCount();
  }

  // The number of labels, or that they are being worked out, and for how long when it takes long.
  function drawCount() {
    var tokens = Object.keys(mapping).length;
    if (busyTimer) {
      var seconds = Math.floor((Date.now() - busySince) / 1000);
      count.textContent = seconds < 2 ? T.working : T.workingFor.replace("{n}", literal(seconds));
    } else {
      count.textContent = tokens ? T.count.replace("{n}", literal(tokens)) : "";
    }
  }

  // The program behind the page is gone: nothing here can be brought up to date any more.
  function switchOff() {
    ended = true;
    Array.prototype.forEach.call(root.querySelectorAll("button, input, textarea"), function (el) { el.disabled = true; });
    root.setAttribute("data-ended", "");
  }

  // ---------- Drawing ----------
  // A label in the masked text: <OSOBA_1>, and <OSOBA_1:dopełniacz> for a name in another case.
  // The table knows the label alone, without the case.
  var TOKEN = /(<[A-Z_]+_\d+)(?::[a-ząćęłńóśźż]+){0,2}>/g;

  // The kinds of values that can be uncovered: names. Numbers and addresses get no button.
  var UNCOVERABLE = /^<(?:OSOBA|FIRMA|MIEJSCE|INNE)_\d+>$/;

  function drawTokens(el, text) {
    el.textContent = "";
    var last = 0, m;
    TOKEN.lastIndex = 0;
    while ((m = TOKEN.exec(text))) {
      if (!Object.prototype.hasOwnProperty.call(mapping, m[1] + ">")) continue;
      el.appendChild(document.createTextNode(text.slice(last, m.index)));
      el.appendChild(h("code", { "class": "tok", text: m[0] }));
      last = m.index + m[0].length;
    }
    el.appendChild(document.createTextNode(text.slice(last)));
  }

  function drawMasked() {
    drawTokens(maskedOut, maskedText);
    var tokens = Object.keys(mapping);
    tbody.textContent = "";
    tokens.forEach(function (token) {
      tbody.appendChild(h("tr", {}, [
        h("td", {}, [h("code", { "class": "tok", text: token })]),
        h("td", {}, [mapping[token]].concat(features.keep && UNCOVERABLE.test(token) ? [
          " ", h("button", { type: "button", "class": "copy tool-keep", "data-keep": mapping[token], "aria-label": T.keepOf.replace("{term}", literal(mapping[token])), text: T.keepColumn })
        ] : []))
      ]));
    });
    table.hidden = tokens.length === 0;
    tableTitle.hidden = tokens.length === 0;
    noneNote.hidden = tokens.length > 0 || !input.value.trim();
    drawBusy();
    drawPreviews();
  }

  function drawPreviews() {
    var open = {};
    Array.prototype.forEach.call(previews.children, function (el) { open[el.getAttribute("data-file")] = el.open; });
    previews.textContent = "";
    files.forEach(function (file) {
      if (file.pending || file.error || !file.preview) return;
      var text = h("div", { "class": "try-text" });
      drawTokens(text, file.preview);
      var details = h("details", { "class": "tool-preview", "data-file": file.id }, [
        h("summary", { text: T.preview.replace("{name}", literal(file.out)) }), text
      ]);
      if (file.cut) details.appendChild(h("p", { "class": "panel-note", text: T.previewCut }));
      details.open = !!open[file.id];
      previews.appendChild(details);
    });
  }

  function drawFiles() {
    fileList.textContent = "";
    files.forEach(function (file) {
      var status = h("span", { "class": "tool-file-status" });
      var actions = h("span", { "class": "tool-file-actions" });
      if (file.pending) {
        status.textContent = T.masking;
      } else if (file.error) {
        status.textContent = T.errors[file.error] || T.errors.failed;
        status.className += " tool-error";
      } else {
        status.textContent = file.count ? T.fileDone.replace("{n}", literal(file.count)) : T.fileNone;
        if (file.out !== file.name) status.textContent += " · " + T.asText.replace("{name}", literal(file.out));
        if (file.changed) status.appendChild(h("span", { "class": "tool-changed", text: " " + T.changed }));
        actions.appendChild(h("button", { type: "button", "class": "copy", "data-download": file.id, "aria-label": T.downloadOf.replace("{name}", literal(file.out)), text: T.download }));
      }
      actions.appendChild(h("button", { type: "button", "class": "copy", "data-remove": file.id, "aria-label": T.removeOf.replace("{name}", literal(file.name)), text: T.remove }));
      fileList.appendChild(h("li", { "data-file": file.id, "data-state": file.pending ? "pending" : file.error ? "error" : "done" }, [
        h("span", { "class": "tool-file-name", text: file.name }), status, actions
      ]));
    });
    fileList.hidden = files.length === 0;
    drawBusy();
  }

  function drawTerms(terms) {
    termList.textContent = "";
    terms.forEach(function (term) {
      termList.appendChild(h("li", {}, [
        h("span", { text: term }),
        h("button", { type: "button", "data-term": term, "aria-label": T.unhide.replace("{term}", literal(term)), text: "×" })
      ]));
    });
    termList.hidden = terms.length === 0;
    termsTitle.hidden = terms.length === 0;
  }

  // The words left uncovered. One that this text hides all the same says so, with the reason.
  function drawKept(words, still) {
    var reasons = {};
    (still || []).forEach(function (s) { reasons[s.word] = refusal(s); });
    keptList.textContent = "";
    words.forEach(function (word) {
      var item = h("li", {}, [
        h("span", { text: word }),
        h("button", { type: "button", "data-kept": word, "aria-label": T.unkeep.replace("{term}", literal(word)), text: "×" })
      ]);
      if (reasons[word]) {
        item.setAttribute("data-still", "");
        item.insertBefore(h("span", { "class": "tool-still", text: reasons[word] }), item.lastChild);
      }
      keptList.appendChild(item);
    });
    keptList.hidden = words.length === 0;
    keptTitle.hidden = words.length === 0;
  }

  function refusal(refused) {
    return (T.refused[refused.reason] || T.refused.still_hidden).replace("{term}", literal(refused.word));
  }

  function drawRestored(segments) {
    restoredOut.textContent = "";
    restoredText = "";
    segments.forEach(function (s) {
      restoredText += s[0];
      if (s[1]) restoredOut.appendChild(h("mark", { title: s[1], text: s[0] }));
      else restoredOut.appendChild(document.createTextNode(s[0]));
    });
    drawBusy();
  }

  function buildAnswer() {
    var used = {}, parts = [];
    ANSWER.forEach(function (row) {
      var token = "<" + row[0] + "_" + row[1] + ">";
      if (!Object.prototype.hasOwnProperty.call(mapping, token)) return;
      used[token] = true;
      parts.push(row[2]
        .replace(/\{t:([^}]+)\}/, function (whole, form) { return "<" + row[0] + "_" + row[1] + ":" + form + ">"; })
        .replace("{t}", literal(token)));
    });
    var rest = Object.keys(mapping).filter(function (t) { return !used[t]; });
    if (rest.length) parts.push(T.rest.replace("{list}", literal(rest.join(", "))));
    return parts.join(" ");
  }

  // ---------- Talking to the engine ----------
  function send(job, transfer) {
    jobId += 1;
    job.id = jobId;
    worker.postMessage(job, transfer || []);
    return jobId;
  }

  function requestMask() {
    clearTimeout(maskTimer);
    typing = false;
    if (!isReady) return;
    if (input.value.length > MAX_TEXT) {
      lastMask = textJob = 0;
      refuseText(T.textTooLong.replace("{n}", literal(input.value.length)).replace("{max}", literal(MAX_TEXT)));
      return;
    }
    lastMask = textJob = send({ type: "mask", text: input.value });
    drawBusy();
  }

  function requestRestore() {
    clearTimeout(restoreTimer);
    answerWaits = false;
    if (!isReady) return;
    lastRestore = restoreJob = send({ type: "restore", text: answer.value });
    drawBusy();
  }

  // In place of a result: the one of an earlier text must not stand there as the result of this one.
  function refuseText(why) {
    maskedText = "";
    mapping = {};
    drawMasked();
    noneNote.hidden = true;
    maskedOut.textContent = why;
  }

  // A job that can change the files.
  function sendForFiles(job, transfer) {
    filesJob = send(job, transfer);
    drawBusy();
    return filesJob;
  }

  function currentTerms() {
    return Array.prototype.map.call(termList.querySelectorAll("button[data-term]"), function (b) { return b.getAttribute("data-term"); });
  }

  function currentKept() {
    return Array.prototype.map.call(keptList.querySelectorAll("button[data-kept]"), function (b) { return b.getAttribute("data-kept"); });
  }

  function applyFiles(data, id) {
    var known = {};
    data.files.forEach(function (entry) { known[entry.id] = entry; });
    files.forEach(function (file) {
      var entry = known[file.id];
      // A later job, sent already, masks this file again.
      if (!entry || file.job > id) return;
      file.pending = false;
      file.error = entry.error;
      file.out = entry.out;
      file.count = entry.count;
      file.preview = entry.preview;
      file.cut = entry.cut;
      file.changed = !!entry.changed;
    });
    drawFiles();
    // The lists of a job sent before the person changed them would take the change back.
    if (id < wordsJob) return;
    drawTerms(data.terms);
    if (data.kept) drawKept(data.kept);
  }

  function save(name, bytes) {
    var url = URL.createObjectURL(new Blob([bytes]));
    var link = h("a", { href: url, download: name });
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 30000);
  }

  function onMessage(event) {
    var msg = event.data || {};
    if (msg.type === "progress") { setState("loading", T.starting); return; }
    if (msg.type === "failed") { fail(msg.reason); return; }
    if (msg.type === "ready") {
      isReady = true;
      setState("ready", T.ready.replace("{v}", literal(msg.version)));
      applyFeatures(msg.features || {});
      drawPrivate();
      if (currentTerms().length) sendForFiles({ type: "terms", terms: currentTerms() });
      files.forEach(sendFile);
      requestMask();
      return;
    }
    if (msg.type !== "result") return;
    workerForeign = msg.foreign || 0;
    drawPrivate();
    if (msg.kind === "addFile" || msg.kind === "removeFile" || msg.kind === "terms" || msg.kind === "keep" || msg.kind === "settle" || msg.kind === "clear") {
      if (msg.id === filesJob) filesJob = 0;
      if (msg.error) {
        files.forEach(function (file) { if (file.job === msg.id) { file.pending = false; file.error = "failed"; } });
        drawFiles();
        if (msg.kind === "keep") showRefusals([T.keepFailed]);
      } else if (msg.id >= lastFiles) {
        lastFiles = msg.id;
        applyFiles(msg.data, msg.id);
        if (msg.kind === "terms") showNote(hideNote, (msg.data.dropped || []).length ? T.tooManyTerms.replace("{list}", literal(msg.data.dropped.join(", "))) : "");
        if (msg.kind === "keep") showRefusals((msg.data.refused || []).map(refusal));
      }
      // While the next text is being typed, it is asked for when the typing pauses.
      if (!typing) requestMask();
      drawBusy();
      return;
    }
    if (msg.kind === "getFile") {
      var wanted = downloads[msg.id];
      delete downloads[msg.id];
      if (!msg.error && wanted) {
        wanted.changed = false;
        save(wanted.out, msg.data.bytes);
        drawFiles();
      }
      return;
    }
    if (msg.error) {
      if (msg.kind === "mask" && msg.id === lastMask) {
        textJob = 0;
        refuseText(T.maskFailed);
      } else if (msg.kind === "restore" && msg.id === lastRestore) {
        restoreJob = 0;
        drawRestored([]);
      }
      return;
    }
    // More was typed since: the result is of a text that is gone.
    if (msg.kind === "mask" && msg.id === lastMask && !typing) {
      textJob = 0;
      maskedText = msg.data.masked;
      mapping = msg.data.mapping;
      drawMasked();
      if (features.keep) drawKept(currentKept(), msg.data.still);
      say(T.count.replace("{n}", literal(Object.keys(mapping).length)));
      if (!answerTouched) {
        answer.value = exampleMode ? buildAnswer() : "";
        answerHint.textContent = exampleMode ? T.answerMock : T.answerHint;
      }
      if (msg.data.settle) sendForFiles({ type: "settle" });
      requestRestore();
    } else if (msg.kind === "restore" && msg.id === lastRestore && !answerWaits) {
      restoreJob = 0;
      drawRestored(msg.data);
    }
  }

  // What the engine can do here. The browser engine sends nothing, and none of this shows.
  function applyFeatures(given) {
    features = given;
    keepForm.hidden = !features.keep;
    modeNote.hidden = features.ner === undefined || (COMPACT && features.ner);
    if (features.ner !== undefined) {
      modeNote.textContent = features.ner ? T.nerOn : T.nerOff;
      modeNote.setAttribute("data-ner", features.ner ? "on" : "off");
    }
    if (features.ocr) {
      fileInput.setAttribute("accept", ACCEPT + ACCEPT_OCR);
      if (T.dropHintOcr) dropHint.textContent = T.dropHintOcr;
    }
  }

  function fail(reason) {
    isReady = false;
    setState("failed", reason === "replaced" ? T.replaced : reason === "closed" ? T.closed : T.failed);
    drawBusy();
    if (own) switchOff();
    if (worker) worker.terminate();
    worker = null;
  }

  function start() {
    startBtn.hidden = true;
    setState("loading", T.loading);
    try {
      worker = own ? own.create() : new Worker(new URL("worker.js", me.src));
    } catch (e) {
      fail();
      return;
    }
    worker.onmessage = onMessage;
    worker.onerror = function (e) { e.preventDefault(); fail(); };
  }

  // ---------- Files ----------
  function sendFile(file) {
    if (!file.bytes) return;
    var bytes = file.bytes;
    file.bytes = null;
    file.job = sendForFiles({ type: "addFile", fid: file.id, name: file.name, bytes: bytes }, [bytes]);
  }

  function addFiles(list) {
    fileNote.hidden = true;
    Array.prototype.slice.call(list).forEach(function (picked) {
      if (files.length >= MAX_FILES) {
        fileNote.textContent = T.errors.too_many;
        fileNote.hidden = false;
        return;
      }
      fileSeq += 1;
      var file = { id: "f" + fileSeq, name: picked.name, pending: true, error: "", out: "", count: 0, preview: "", cut: false, changed: false, bytes: null, job: 0 };
      files.push(file);
      if (picked.size > MAX_FILE_BYTES) {
        file.pending = false;
        file.error = "too_big";
        return;
      }
      picked.arrayBuffer().then(function (bytes) {
        if (files.indexOf(file) === -1) return;
        file.bytes = bytes;
        if (isReady) sendFile(file);
      }, function () {
        file.pending = false;
        file.error = "unreadable";
        drawFiles();
      });
    });
    drawFiles();
  }

  function removeFile(id) {
    var file = files.filter(function (f) { return f.id === id; })[0];
    if (!file) return;
    files.splice(files.indexOf(file), 1);
    drawFiles();
    drawPreviews();
    if (isReady && !file.bytes && file.error !== "too_big") sendForFiles({ type: "removeFile", fid: id });
  }

  fileInput.addEventListener("change", function () {
    addFiles(fileInput.files);
    fileInput.value = "";
  });

  ["dragenter", "dragover"].forEach(function (name) {
    drop.addEventListener(name, function (e) { e.preventDefault(); drop.classList.add("is-over"); });
  });
  ["dragleave", "drop"].forEach(function (name) {
    drop.addEventListener(name, function (e) { e.preventDefault(); drop.classList.remove("is-over"); });
  });
  drop.addEventListener("drop", function (e) {
    if (e.dataTransfer && e.dataTransfer.files) addFiles(e.dataTransfer.files);
  });

  // A file dropped beside the field would open in place of the page, and the case would be gone.
  ["dragover", "drop"].forEach(function (name) {
    window.addEventListener(name, function (e) { e.preventDefault(); });
  });

  fileList.addEventListener("click", function (e) {
    var button = e.target.closest && e.target.closest("button");
    if (!button) return;
    if (button.hasAttribute("data-remove")) {
      removeFile(button.getAttribute("data-remove"));
    } else if (button.hasAttribute("data-download") && isReady && !textBusy()) {
      var id = button.getAttribute("data-download");
      var file = files.filter(function (f) { return f.id === id; })[0];
      if (file) downloads[send({ type: "getFile", fid: id })] = file;
    }
  });

  // ---------- Hiding and uncovering by hand ----------
  // Sends a job that masks every file again. Should it fail, the files it was for say so.
  function sendForAll(job) {
    var id = isReady ? sendForFiles(job) : 0;
    if (id) wordsJob = id;
    files.forEach(function (file) {
      if (file.error || file.bytes) return;
      file.pending = true;
      file.job = id;
    });
    drawFiles();
  }

  function setTerms(terms) {
    drawTerms(terms);
    sendForAll({ type: "terms", terms: terms });
  }

  function setKept(words) {
    if (!isReady) return;
    showRefusals([]);
    sendForAll({ type: "keep", words: words });
  }

  function showNote(note, text) {
    note.textContent = text;
    note.hidden = !text;
  }

  function showRefusals(messages) { showNote(keepNote, messages.join(" ")); }

  function keepWord(word) {
    word = word.replace(/\s+/g, " ").trim();
    if (word) setKept(currentKept().concat([word]));
  }

  keepForm.addEventListener("submit", function (e) {
    e.preventDefault();
    keepWord(keepInput.value);
    keepInput.value = "";
  });

  tbody.addEventListener("click", function (e) {
    var button = e.target.closest && e.target.closest("button[data-keep]");
    if (button) keepWord(button.getAttribute("data-keep"));
  });

  keptList.addEventListener("click", function (e) {
    var button = e.target.closest && e.target.closest("button[data-kept]");
    if (!button) return;
    var gone = button.getAttribute("data-kept");
    setKept(currentKept().filter(function (word) { return word !== gone; }));
  });

  hideForm.addEventListener("submit", function (e) {
    e.preventDefault();
    var term = termInput.value.replace(/\s+/g, " ").trim();
    if (term.length < 2 || /<[A-Z_]+_\d+/.test(term)) return;
    var terms = currentTerms();
    if (terms.indexOf(term) === -1) terms.push(term);
    termInput.value = "";
    setTerms(terms);
  });

  termList.addEventListener("click", function (e) {
    var button = e.target.closest && e.target.closest("button[data-term]");
    if (!button) return;
    var gone = button.getAttribute("data-term");
    setTerms(currentTerms().filter(function (term) { return term !== gone; }));
  });

  // A selection in the masked text or in a file's preview goes into the "Hide this too" field.
  document.addEventListener("selectionchange", function () {
    var sel = window.getSelection();
    if (!sel || sel.isCollapsed || !sel.anchorNode || !outputs.contains(sel.anchorNode) || !outputs.contains(sel.focusNode)) return;
    var text = sel.toString().replace(/\s+/g, " ").trim();
    if (text.length >= 2 && text.length <= 200 && text.indexOf("<") === -1) termInput.value = text;
  });

  // ---------- Text ----------
  input.addEventListener("input", function () {
    chips.forEach(function (c) { c.setAttribute("aria-pressed", "false"); });
    exampleMode = false;
    typing = true;
    drawBusy();
    clearTimeout(maskTimer);
    maskTimer = setTimeout(requestMask, TYPING_PAUSE);
  });

  answer.addEventListener("input", function () {
    answerTouched = true;
    answerHint.textContent = T.answerHint;
    answerWaits = true;
    drawBusy();
    clearTimeout(restoreTimer);
    restoreTimer = setTimeout(requestRestore, 120);
  });

  chips.forEach(function (chip) {
    chip.addEventListener("click", function () {
      input.value = EXAMPLES[chip.getAttribute("data-example")] || "";
      chips.forEach(function (c) { c.setAttribute("aria-pressed", c === chip ? "true" : "false"); });
      exampleMode = true;
      answerTouched = false;
      requestMask();
    });
  });

  clearBtn.addEventListener("click", function () {
    input.value = "";
    chips.forEach(function (c) { c.setAttribute("aria-pressed", "false"); });
    exampleMode = false;
    answerTouched = false;
    if (features.clear) startAgain();
    requestMask();
    input.focus();
  });

  // A new case. An answer to the old one means nothing here: its labels stand for other values now.
  function startAgain() {
    files = [];
    answer.value = "";
    drawTerms([]);
    drawKept([]);
    showRefusals([]);
    showNote(hideNote, "");
    showNote(fileNote, "");
    wordsJob = sendForFiles({ type: "clear" });
    lastFiles = wordsJob;
    drawFiles();
  }

  function copyFrom(button, getText, box) {
    button.addEventListener("click", function () {
      if (button.disabled) return;
      var label = Array.prototype.slice.call(button.childNodes);
      var fallback = function () {
        var range = document.createRange();
        range.selectNodeContents(box);
        var sel = window.getSelection();
        sel.removeAllRanges();
        sel.addRange(range);
        say(T.copyFailed);
      };
      if (!navigator.clipboard || !navigator.clipboard.writeText) { fallback(); return; }
      navigator.clipboard.writeText(getText()).then(function () {
        button.textContent = T.copied;
        say(T.copiedAll);
        setTimeout(function () {
          button.textContent = "";
          label.forEach(function (node) { button.appendChild(node); });
        }, 1600);
      }, fallback);
    });
  }
  copyFrom(copyBtn, function () { return maskedText; }, maskedOut);
  copyFrom(copyRestoredBtn, function () { return restoredText; }, restoredOut);

  startBtn.addEventListener("click", start);

  // ---------- Start ----------
  copyBtn.disabled = true;
  var saveData = navigator.connection && navigator.connection.saveData;
  if (own) {
    start();
  } else if (!window.Worker || typeof WebAssembly !== "object") {
    fail();
  } else if (saveData) {
    setState("paused", T.paused);
    startBtn.hidden = false;
  } else {
    start();
  }

  // Work without a network, on a website: its service worker keeps the tool's files in the browser.
  if (!own && "serviceWorker" in navigator && (location.protocol === "https:" || location.hostname === "localhost" || location.hostname === "127.0.0.1")) {
    navigator.serviceWorker.register(new URL("../sw.js", me.src)).then(function () {
      // Installed on the home screen: the packages for files are fetched at once, to work offline.
      if (!window.matchMedia("(display-mode: standalone)").matches) return;
      navigator.serviceWorker.ready.then(function (registration) {
        if (registration.active) registration.active.postMessage({ type: "warm" });
      });
    }).catch(function () { /* the tool works without it */ });
  }
})();
