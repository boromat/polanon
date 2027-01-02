// The engine of an app: PolAnon behind a server on this computer, spoken to with fetch.
//
// It has the interface tool.js expects, a Web Worker's: the same jobs come in through postMessage
// and the same messages go out through onmessage. Jobs run one after another, as in a worker.
//
// The secret of the run comes in the fragment of the address, which a browser never sends anywhere, or
// from the page that let the default browser in. It is taken off the address at once, so that no history
// keeps it, and stays in the storage of this tab, so that the page can be loaded again. It goes with
// every call in a header, so no other page or program can use the server.
(function () {
  "use strict";

  var MB = 1024 * 1024;

  function takeToken() {
    var given = location.hash.slice(1);
    if (!given) return sessionStorage.getItem("polanon-token") || "";
    sessionStorage.setItem("polanon-token", given);
    history.replaceState(null, "", location.pathname);
    return given;
  }

  function HttpEngine() {
    var self = this;
    var token = takeToken();
    var caseId = "";
    var foreign = 0;
    var over = false;
    var newest = {};
    this.onmessage = null;
    this.onerror = null;

    function emit(message) {
      if (!over && self.onmessage) self.onmessage({ data: message });
    }

    function stop(reason) {
      emit({ type: "failed", reason: reason });
      over = true;
    }

    // Resolves to the answer, or to null once the server is gone or has turned to another page.
    async function call(method, path, body, headers) {
      var all = Object.assign({ "X-PolAnon-Token": token }, headers || {});
      if (caseId) all["X-PolAnon-Case"] = caseId;
      var answer;
      try {
        answer = await fetch(path, {
          method: method, body: body, headers: all, cache: "no-store", credentials: "omit",
          redirect: "error", referrerPolicy: "no-referrer"
        });
      } catch (error) {
        // Before the first answer the program did not start; after it, somebody closed it.
        stop(caseId ? "closed" : "failed");
        return null;
      }
      // What the program itself counted; the page adds the requests of the browser.
      foreign = Number(answer.headers.get("X-PolAnon-Connections")) || 0;
      if (answer.status === 503 && (await answer.clone().json()).error === "closed") {
        stop("closed");
        return null;
      }
      if (answer.status === 409 && (await answer.clone().json()).error === "replaced") {
        stop("replaced");
        return null;
      }
      return answer;
    }

    function post(type, fields) {
      return call("POST", "/api/" + type, JSON.stringify(fields), { "Content-Type": "application/json" });
    }

    async function open() {
      var status;
      do {
        var answer = await call("GET", "/api/status");
        if (!answer) return;
        if (!answer.ok) { stop("refused"); return; }
        status = await answer.json();
      } while (status.state === "loading" && !over);
      if (status.state !== "ready") { stop("failed"); return; }
      var opened = await post("open", {});
      if (!opened) return;
      if (!opened.ok) { stop("failed"); return; }
      caseId = (await opened.json()).case;
      emit({ type: "ready", version: status.version, features: status.features });
    }

    async function run(job) {
      if (over) return;
      // Every key pressed asks for the whole text again. Of those still waiting, the last one counts.
      if ((job.type === "mask" || job.type === "restore") && newest[job.type] !== job.id) return;
      var answer;
      if (job.type === "mask" || job.type === "restore") {
        answer = await post(job.type, { text: String(job.text || "") });
      } else if (job.type === "terms") {
        answer = await post("terms", { terms: job.terms || [] });
      } else if (job.type === "keep") {
        answer = await post("keep", { words: job.words || [] });
      } else if (job.type === "settle" || job.type === "clear") {
        answer = await post(job.type, {});
      } else if (job.type === "removeFile" || job.type === "getFile") {
        answer = await post(job.type, { fid: String(job.fid) });
      } else if (job.type === "addFile") {
        // The file goes as it is, not as text inside JSON.
        answer = await call("POST", "/api/addFile", new Blob([job.bytes]), {
          "X-PolAnon-File": String(job.fid),
          "X-PolAnon-Name": encodeName(job.name)
        });
      }
      if (over) return;
      var message = { type: "result", id: job.id, kind: job.type, foreign: foreign };
      if (!answer || !answer.ok) {
        message.error = true;
      } else {
        message.data = job.type === "getFile" ? { bytes: await answer.arrayBuffer() } : await answer.json();
      }
      emit(message);
    }

    // A header holds plain characters only. Half of an emoji, which a file name can hold, has no code.
    function encodeName(name) {
      try {
        return encodeURIComponent(String(name));
      } catch (error) {
        return encodeURIComponent(String(name).replace(/[\ud800-\udfff]/g, "_"));
      }
    }

    var queue = open().catch(function () { stop("failed"); });

    this.postMessage = function (job) {
      newest[job.type] = job.id;
      queue = queue.then(function () { return run(job); }).catch(function () {
        emit({ type: "result", id: job.id, kind: job.type, error: true, foreign: foreign });
      });
    };
    this.terminate = function () { over = true; };
  }

  window.PolAnonEngine = {
    create: function () { return new HttpEngine(); },
    maxFiles: 50,
    maxFileBytes: 100 * MB,
    maxText: 200000,  // MAX_TEXT_CHARS of session.py
    typingPause: 350,
    compact: true,
    strings: {
      pl: {
        clear: "Wyczyść wszystko",
        loading: "Uruchamianie PolAnon na tym komputerze…",
        ready: "PolAnon {v} działa na tym komputerze",
        failed: "PolAnon przestał działać. Zamknij to okno i uruchom program jeszcze raz.",
        private: "Działa na tym komputerze i niczego nie wysyła · zablokowane próby połączenia poza Twoim AI: {n}",
        dropHint: "Word, Excel, PDF z tekstem, CSV, TXT, JSON · do 50 plików po 100 MB",
        dropHintOcr: "Word, Excel, PDF, CSV, TXT, JSON, skany i zdjęcia · do 50 plików po 100 MB",
        asText: "do pobrania jako „{name}”",
        waiting: "Wynik pojawi się, gdy PolAnon się uruchomi.",
        tableWhere: "· zostaje na tym komputerze i znika po zamknięciu programu",
        errors: {
          ocr_unavailable: "To skan albo zdjęcie. Żeby PolAnon je czytał, zainstaluj program Tesseract z językiem polskim.",
          image_too_large: "Obraz ma za dużo pikseli. Zeskanuj go w niższej rozdzielczości.",
          too_big: "Plik ma więcej niż 100 MB.",
          too_many: "Najwyżej 50 plików naraz. Usuń któryś, żeby dodać następny."
        }
      },
      en: {
        clear: "Clear everything",
        loading: "Starting PolAnon on this computer…",
        ready: "PolAnon {v} is running on this computer",
        failed: "PolAnon has stopped. Close this window and start the program again.",
        private: "Runs on this computer and sends nothing · blocked attempts to reach anything but your AI: {n}",
        dropHint: "Word, Excel, PDF with text, CSV, TXT, JSON · up to 50 files, 100 MB each",
        dropHintOcr: "Word, Excel, PDF, CSV, TXT, JSON, scans and photos · up to 50 files, 100 MB each",
        asText: "downloads as “{name}”",
        waiting: "The result appears once PolAnon has started.",
        tableWhere: "· stays on this computer and is gone when you close the program",
        errors: {
          ocr_unavailable: "This is a scan or a photo. To have PolAnon read it, install the Tesseract program with Polish.",
          image_too_large: "The picture has too many pixels. Scan it at a lower resolution.",
          too_big: "The file is larger than 100 MB.",
          too_many: "Up to 50 files at once. Remove one to add another."
        }
      }
    }
  };
})();
