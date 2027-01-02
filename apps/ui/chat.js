// The chat of PolAnon Desktop: conversations, settings, and the way to the older tool.
//
// Everything is asked of the server on this computer, at /api/chat/…; the page itself connects to
// nothing else. It never holds a saved key, and shows the real data only because the server, which
// keeps the table of labels, put it there. Whatever comes from a model, a file or a title goes in
// through textContent.
(function () {
  "use strict";

  var LANGUAGE = (document.documentElement.lang || "pl").slice(0, 2) === "en" ? "en" : "pl";
  var T = window.PolAnonChatText[LANGUAGE];
  var MAX_FILE_BYTES = 100 * 1024 * 1024;
  var TOKEN = /(<[\p{Lu}]+(?:_[\p{Lu}]+)*_\d+(?::[^<>\s]{1,20})?>)/u;
  var KEY_PAGES = {
    openai: "https://platform.openai.com/api-keys",
    anthropic: "https://platform.claude.com/keys/api-keys",
    openrouter: "https://openrouter.ai/keys"
  };

  // ---------- Small things ----------

  function fill(text, values) {
    return text.replace(/\{(\w+)\}/g, function (all, name) {
      return values && name in values ? String(values[name]) : all;
    });
  }

  // An element with its attributes, listeners and children. Strings become text, never HTML.
  function h(name, given) {
    var node = document.createElement(name);
    Object.keys(given || {}).forEach(function (key) {
      var value = given[key];
      if (key === "class") node.className = value;
      else if (key === "text") node.textContent = value;
      else if (key === "on") Object.keys(value).forEach(function (event) { node.addEventListener(event, value[event]); });
      else if (key in node && typeof value !== "string") node[key] = value;
      else node.setAttribute(key, value);
    });
    for (var i = 2; i < arguments.length; i += 1) add(node, arguments[i]);
    return node;
  }
  function add(node, child) {
    if (Array.isArray(child)) child.forEach(function (one) { add(node, one); });
    else if (child) node.appendChild(typeof child === "string" ? document.createTextNode(child) : child);
  }
  function button(text, className, onClick, more) {
    return h("button", Object.assign({ type: "button", class: className, text: text, on: { click: onClick } }, more));
  }
  function byId(id) { return document.getElementById(id); }

  var ICONS = {
    plus: "M12 5v14M5 12h14", menu: "M4 7h16M4 12h16M4 17h16", send: "M12 19V5M6 11l6-6 6 6",
    stop: "M7 7h10v10H7z", clip: "M20 11l-8.5 8.5a5 5 0 0 1-7-7L13 4a3.5 3.5 0 0 1 5 5l-8.500 8.500a2 2 0 0 1-3-3L14 7",
    plug: "M9 4v5M15 4v5M6.500 9h11v3a5.500 5.500 0 0 1-11 0zM12 17.500V21",
    gear: "M4 7h9M17 7h3M4 17h3M11 17h9M15 4.500v5M9 14.500v5", swap: "M8 4L4 8l4 4M4 8h12M16 12l4 4-4 4M20 16H8",
    more: "M6 12h.01M12 12h.01M18 12h.01", eye: "M3 12s3.500-6 9-6 9 6 9 6-3.500 6-9 6-9-6-9-6zM12 9.500v5M9.500 12h5"
  };
  function icon(name) {
    var space = "http://www.w3.org/2000/svg";
    var svg = document.createElementNS(space, "svg"), path = document.createElementNS(space, "path");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("class", "icon");
    path.setAttribute("d", ICONS[name]);
    svg.appendChild(path);
    return svg;
  }

  function when(seconds) {
    var date = new Date(seconds * 1000), now = new Date(), day = new Date(now);
    day.setDate(now.getDate() - 1);
    if (date.toDateString() === now.toDateString()) return date.toLocaleTimeString(LANGUAGE, { hour: "2-digit", minute: "2-digit" });
    if (date.toDateString() === day.toDateString()) return T.yesterday;
    return date.toLocaleDateString(LANGUAGE, { day: "numeric", month: "short", year: date.getFullYear() === now.getFullYear() ? undefined : "numeric" });
  }

  function problem(error) {
    var text = T.errors[error && error.word] || T.errors.other;
    return error && error.said ? text + " " + fill(T.says, { said: error.said }) : text;
  }

  // ---------- The server ----------

  // The secret of this run comes in the fragment of the address; engine-http.js explains it.
  var given = location.hash.slice(1);
  if (given) {
    sessionStorage.setItem("polanon-token", given);
    history.replaceState(null, "", location.pathname);
  }
  var token = given || sessionStorage.getItem("polanon-token") || "";
  var ended = false, blocked = 0;

  function end(text) {
    if (ended) return;
    ended = true;
    document.body.classList.add("is-ended");
    byId("status").textContent = text;
    byId("status").setAttribute("data-state", "failed");
    byId("ended").textContent = text;
    byId("ended").hidden = false;
    refreshComposer();
  }

  async function ask(path, body, headers) {
    var answer;
    try {
      answer = await fetch(path, {
        method: body === undefined ? "GET" : "POST", body: body, cache: "no-store", credentials: "omit",
        headers: Object.assign({ "X-PolAnon-Token": token }, headers || {}), redirect: "error", referrerPolicy: "no-referrer"
      });
    } catch (error) {
      end(T.closed);
      throw { word: "closed" };
    }
    var count = Number(answer.headers.get("X-PolAnon-Connections")) || 0;
    if (count !== blocked) { blocked = count; refreshFooter(); }
    if (!answer.ok) {
      var said = { error: "other" };
      try { said = await answer.json(); } catch (error) { /* the word stays "other" */ }
      if (said.error === "closed") end(T.closed);
      throw { word: said.error, said: said.said || "" };
    }
    return answer;
  }
  async function job(name, fields) {
    return (await ask("/api/chat/" + name, JSON.stringify(fields || {}), { "Content-Type": "application/json" })).json();
  }

  var engine = { ready: false, ner: true };
  var engineReady = (async function () {
    var status;
    do { status = await (await ask("/api/status")).json(); } while (status.state === "loading");
    if (status.state !== "ready") { end(T.failed); throw { word: "failed" }; }
    engine = { ready: true, ner: status.features.ner };
    showEngine();
  })();
  engineReady.catch(function () { if (!ended) end(T.failed); });

  // ---------- What is shown ----------

  var state = { ai: { providers: [], active: "" }, chats: [], review: true, history: true, history_state: "ready" };
  var current = blank();
  var live = {};  // the conversations an answer is being written in, by id
  var wanted = "";

  function blank() {
    return { still: [], id: "", title: "", messages: [], attached: [], pending: [], wrong: [], hidden: [], kept: [], table: [], choice: {}, draft: "", busy: "", answer: null, error: null };
  }
  function connected() { return state.ai.providers.filter(function (one) { return one.connected; }); }

  function choice(chat) {
    var options = connected();
    function has(name, model) {
      return options.some(function (one) { return one.id === name && one.models.some(function (m) { return m.id === model; }); });
    }
    if (has(chat.choice.provider, chat.choice.model)) return chat.choice;
    var active = options.filter(function (one) { return one.id === state.ai.active; })[0] || options[0];
    return active ? { provider: active.id, model: active.model } : null;
  }
  function destination() {
    var chosen = choice(current);
    return chosen && connected().filter(function (one) { return one.id === chosen.provider; })[0];
  }

  // ---------- The page ----------

  var stage = byId("stage"), side = byId("side"), chatView = byId("chat"), settingsView = byId("settings"), toolView = byId("tool-page"), gatewayView = byId("tools");
  var messages, list, input, sendButton, picker, chips, notes, footer, title, wordsButton, search;

  function buildSide() {
    search = h("input", { type: "search", id: "search", class: "field", placeholder: T.search, "aria-label": T.search, on: { input: searchSoon } });
    list = h("ul", { id: "chats", class: "chats", "aria-label": T.chats });
    add(side, [
      h("div", { class: "side-head" }, h("img", { src: "icon.svg", alt: "" }), h("strong", { text: "PolAnon" })),
      h("button", { type: "button", id: "new-chat", class: "side-button side-new", on: { click: newChat } }, icon("plus"), T.newChat),
      search, h("nav", { class: "side-list", "aria-label": T.chats }, list),
      h("button", { type: "button", id: "open-tool", class: "side-button", on: { click: function () { show("tool"); } } }, icon("swap"), T.noAi),
      h("button", { type: "button", id: "open-gateway", class: "side-button", on: { click: function () { show("gateway"); } } }, icon("plug"), T.tools),
      h("button", { type: "button", id: "open-settings", class: "side-button", on: { click: function () { show("settings"); } } }, icon("gear"), T.settings)
    ]);
    byId("tool-menu").addEventListener("click", function () { document.body.classList.toggle("side-open"); });
    byId("scrim").addEventListener("click", function () { document.body.classList.remove("side-open"); });
  }

  function menuButton() {
    return h("button", { type: "button", class: "round menu-button", "aria-label": T.menu, on: { click: function () { document.body.classList.toggle("side-open"); } } }, icon("menu"));
  }

  function buildChat() {
    title = h("h1", { class: "chat-title" });
    picker = h("select", { id: "model", class: "field", "aria-label": T.model, on: { change: pickModel } });
    wordsButton = h("button", { type: "button", id: "words", class: "copy", on: { click: openWords } });
    messages = h("div", { id: "messages", class: "messages", tabIndex: 0 });
    chips = h("ul", { id: "attached", class: "attached" });
    notes = h("p", { id: "note", class: "note", role: "alert", hidden: true });
    var files = h("input", { type: "file", id: "files", class: "sr-only", multiple: true, tabIndex: -1, "aria-label": T.attach, on: { change: function () { attach(files.files); files.value = ""; } } });
    input = h("textarea", { id: "input", rows: 1, placeholder: T.placeholder, "aria-label": T.message, on: { input: onType, keydown: onKey } });
    sendButton = h("button", { type: "button", id: "send", class: "round send", on: { click: sendOrStop } });
    footer = h("p", { id: "footer", class: "footer" });
    add(chatView, [
      h("header", { class: "bar" }, menuButton(), title, wordsButton, picker),
      h("p", { id: "status", class: "status", role: "status", "data-state": "loading", text: T.loading }),
      h("p", { id: "history-note", class: "status", "data-state": "warn", hidden: true }),
      messages,
      h("div", { class: "composer" }, notes, chips,
        h("div", { class: "composer-row" }, files,
          h("button", { type: "button", id: "attach", class: "round", title: T.attach, "aria-label": T.attach, on: { click: function () { files.click(); } } }, icon("clip")),
          input, sendButton),
        footer),
      h("div", { class: "drop-hint", "aria-hidden": "true", text: T.dropHere })
    ]);
    var depth = 0;
    function over(on) { chatView.classList.toggle("is-over", on); }
    chatView.addEventListener("dragenter", function () { depth += 1; over(true); });
    chatView.addEventListener("dragleave", function () { depth -= 1; if (depth <= 0) { depth = 0; over(false); } });
    chatView.addEventListener("drop", function (event) { depth = 0; over(false); attach(event.dataTransfer.files); });
    // A file dropped beside would take the place of the page.
    ["dragover", "drop"].forEach(function (name) { window.addEventListener(name, function (event) { event.preventDefault(); }); });
  }

  var toolLoaded = false;
  function show(view) {
    document.body.classList.remove("side-open");
    chatView.hidden = view !== "chat";
    settingsView.hidden = view !== "settings" && view !== "connect";
    toolView.hidden = view !== "tool";
    gatewayView.hidden = view !== "gateway";
    if (view === "gateway") openGateway();
    byId("open-gateway").setAttribute("aria-current", String(view === "gateway"));
    byId("open-tool").setAttribute("aria-current", String(view === "tool"));
    byId("open-settings").setAttribute("aria-current", String(view === "settings"));
    if (view === "settings" || view === "connect") drawSettings(view === "connect");
    if (view === "tool" && !toolLoaded) {
      toolLoaded = true;
      // The older tool starts a case of its own on the server, so only when it is asked for.
      ["engine-http.js", "tool.js"].forEach(function (name) {
        document.body.appendChild(h("script", { src: name, async: false }));
      });
    }
    if (view === "chat") input.focus();
    stage.scrollTop = 0;
    drawList();
  }

  function showEngine() {
    var line = byId("status");
    line.textContent = engine.ner ? T.nerOn : T.nerOff;
    line.setAttribute("data-state", engine.ner ? "ready" : "warn");
    refreshComposer();
  }

  // ---------- The list of conversations ----------

  var searchTimer = 0;
  function searchSoon() {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(function () { wanted = search.value.trim(); loadList(); }, 250);
  }
  var listing = 0;
  async function loadList() {
    var mine = listing += 1;
    var found = (await job("list", { wanted: wanted })).chats;
    if (mine !== listing) return;
    state.chats = found;
    drawList();
  }

  function drawList() {
    list.replaceChildren();
    state.chats.forEach(function (entry) {
      var shown = !chatView.hidden && entry.id === current.id;
      var more = h("button", { type: "button", class: "round small", "aria-label": fill(T.more, { title: entry.title }), "aria-haspopup": "menu", on: { click: function () { openMenu(more, entry); } } }, icon("more"));
      list.appendChild(h("li", { class: shown ? "is-current" : "" },
        h("button", { type: "button", class: "chat-row", "aria-current": String(shown), title: entry.title, on: { click: function () { openChat(entry.id); } } },
          h("span", { class: "chat-name", text: entry.title }),
          h("span", { class: "chat-date", text: when(entry.updated) + (entry.kept ? "" : " · " + T.unsaved) })),
        more));
    });
    if (!state.chats.length) list.appendChild(h("li", { class: "chats-none", text: wanted ? T.nothingFound : T.noChats }));
  }

  var menu = null;
  function closeMenu() { if (menu) { menu.remove(); menu = null; } }
  function openMenu(anchor, entry) {
    var open = menu && menu.anchor === anchor;
    closeMenu();
    if (open) return;
    function item(text, action) {
      return button(text, "menu-item", function () { closeMenu(); action(); }, { role: "menuitem" });
    }
    menu = h("div", { class: "menu", role: "menu" },
      item(T.rename, function () { rename(entry); }),
      item(T.exportReal, function () { save(entry, false); }),
      item(T.exportMasked, function () { save(entry, true); }),
      item(T.remove, function () { remove(entry); }));
    menu.anchor = anchor;
    anchor.parentNode.appendChild(menu);
    if (menu.getBoundingClientRect().bottom > window.innerHeight) menu.classList.add("is-up");
    menu.firstChild.focus();
  }
  document.addEventListener("click", function (event) { if (menu && !menu.contains(event.target) && !menu.anchor.contains(event.target)) closeMenu(); });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && menu) { var anchor = menu.anchor; closeMenu(); anchor.focus(); }
  });

  async function rename(entry) {
    var field = h("input", { type: "text", class: "field", id: "rename", maxLength: 120, value: entry.title, "aria-label": T.renameLabel });
    field.value = entry.title;
    if (!await dialog(T.rename, [field], T.save)) return;
    await tried(async function () {
      await job("rename", { id: entry.id, title: field.value });
      if (current.id === entry.id) { current.title = (await job("open", { id: entry.id })).title; drawHead(); }
      await loadList();
    });
  }
  async function remove(entry) {
    if (!await dialog(T.removeTitle, [h("p", { text: fill(T.removeText, { title: entry.title }) })], T.remove, true)) return;
    await tried(async function () {
      await job("delete", { id: entry.id });
      delete live[entry.id];
      await loadList();
      if (current.id === entry.id) newChat();
    });
  }
  async function save(entry, masked) {
    await tried(async function () {
      var text = (await job("export", { id: entry.id, masked: masked })).text;
      var address = URL.createObjectURL(new Blob([text], { type: "text/markdown;charset=utf-8" }));
      // No title in the name: it may hold a person's.
      var link = h("a", { href: address, download: "polanon-" + (masked ? "ai-" : "") + new Date(entry.updated * 1000).toISOString().slice(0, 10) + ".md" });
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(function () { URL.revokeObjectURL(address); }, 60000);
    });
  }

  async function tried(action) {
    try { await action(); return true; } catch (error) { tell(error); return false; }
  }

  function newChat() {
    current.draft = input.value;
    current = blank();
    show(connected().length ? "chat" : "connect");
    drawChat();
  }

  async function openChat(id) {
    current.draft = input.value;
    var chat = live[id];
    if (!chat) {
      chat = Object.assign(blank(), { id: id, title: (state.chats.filter(function (c) { return c.id === id; })[0] || {}).title || "", busy: "opening" });
      current = chat;
      show("chat");
      drawChat();
      try {
        await engineReady;
        take(chat, await job("open", { id: id }));
        chat.busy = "";
      } catch (error) {
        chat.busy = "broken";
        chat.error = error;
      }
      if (current !== chat) return;
    } else {
      current = chat;
      show("chat");
    }
    drawChat();
    if (chat.elsewhere) waitFor(chat);
  }

  // After the page was loaded again, the server may still be writing the answer to its last one.
  async function waitFor(chat) {
    while (chat.elsewhere && current === chat && !ended) {
      await new Promise(function (go) { setTimeout(go, 700); });
      try { take(chat, await job("open", { id: chat.id })); } catch (error) { return; }
    }
    if (current === chat) drawChat();
  }

  function take(chat, view) {
    ["id", "title", "messages", "choice"].forEach(function (name) { if (name in view) chat[name] = view[name]; });
    if ("busy" in view) chat.elsewhere = view.busy;
    working(chat, view);
  }
  function working(chat, view) {
    ["attached", "hidden", "kept", "still", "table"].forEach(function (name) { chat[name] = view[name]; });
  }

  // ---------- One conversation ----------

  function drawChat() {
    input.value = current.draft;
    drawHead();
    drawMessages();
    drawAttached();
    tell(current.error);
    refreshComposer();
    grow();
    messages.scrollTop = messages.scrollHeight;
    drawList();
  }

  function drawHead() {
    title.textContent = current.title || T.newChat;
    wordsButton.textContent = T.words + (current.table.length ? " · " + current.table.length : "");
    var chosen = choice(current);
    picker.replaceChildren();
    connected().forEach(function (one) {
      var group = h("optgroup", { label: T.providers[one.id][0] });
      one.models.forEach(function (model) {
        var option = h("option", { value: JSON.stringify([one.id, model.id]), text: model.name });
        option.selected = chosen.provider === one.id && chosen.model === model.id;
        group.appendChild(option);
      });
      picker.appendChild(group);
    });
    picker.hidden = !chosen;
    refreshFooter();
  }

  function refreshFooter() {
    if (!footer) return;
    var to = destination(), lines = [];
    if (to) {
      lines.push(fill(to.here ? T.onlyHere : T.onlyTo, { host: to.origin }));
      if (to.id === "ollama" && /cloud$/.test(choice(current).model)) lines.push(T.cloudModel);
    }
    if (blocked) lines.push(fill(T.attempts, { n: blocked }));
    footer.textContent = lines.join(" ");
  }

  async function pickModel() {
    var picked = JSON.parse(picker.value);
    current.choice = { provider: picked[0], model: picked[1] };
    refreshFooter();
    await tried(async function () { Object.assign(state, await job("use", current.choice)); });
  }

  function drawMessages() {
    messages.replaceChildren();
    var replaced = current.answer && current.answer.again;
    current.messages.forEach(function (message, number) {
      var last = number === current.messages.length - 1;
      if (last && replaced && message.role !== "user") return;
      messages.appendChild(drawMessage(message, last && !current.busy));
    });
    if (current.answer) messages.appendChild(drawLive(current));
    if (current.elsewhere) messages.appendChild(h("p", { class: "writing", text: T.elsewhere }));
    if (!current.messages.length && !current.answer && !current.busy) {
      messages.appendChild(h("div", { class: "empty" },
        h("h2", { text: T.emptyTitle }), h("p", { text: T.emptyText }), h("p", { class: "fine", text: T.pseudonym })));
    }
  }

  // The AI knows a file as "plik 1.txt" alone. In an answer it stands under its real name again, marked
  // as the restored values are.
  function withNames(chat, segments) {
    var real = {};
    chat.messages.forEach(function (message) {
      message.files.forEach(function (file) { if (file.label) real[file.label.toLowerCase()] = file.name; });
    });
    var told = Object.keys(real);
    if (!told.length) return segments;
    var pattern = new RegExp("(?<![\\p{L}\\p{N}_])(" + told.map(function (name) { return name.replace(/\./g, "\\."); }).join("|") + ")(?![\\p{L}\\p{N}_])", "iu");
    var named = [];
    segments.forEach(function (piece) {
      if (piece[1] !== null) { named.push(piece); return; }
      piece[0].split(pattern).forEach(function (part, number) {
        if (part) named.push(number % 2 ? [real[part.toLowerCase()], part] : [part, null]);
      });
    });
    return named;
  }

  function textOf(message) {
    return message.role === "user" ? message.text : withNames(current, message.segments).map(function (piece) { return piece[0]; }).join("");
  }

  function draw(into, segments) {
    window.PolAnonMarkdown.draw(into, withNames(current, segments), { onLink: openLink, copyButton: copyButton });
  }

  function copyButton(text) {
    var label = h("span", { text: T.copy });
    return h("button", { type: "button", class: "copy", on: { click: async function () {
      try {
        await navigator.clipboard.writeText(text);
        label.textContent = T.copied;
      } catch (error) {
        label.textContent = T.copyFailed;
      }
      setTimeout(function () { label.textContent = T.copy; }, 1800);
    } } }, label);
  }

  function drawMessage(message, last) {
    var mine = message.role === "user";
    var body = h("div", { class: "msg-body" });
    if (mine) body.textContent = message.text; else draw(body, message.segments);
    var seen = h("div", { class: "seen", hidden: true });
    var toggle = button(T.seen, "copy", async function () {
      if (!seen.hidden) { seen.hidden = true; toggle.setAttribute("aria-expanded", "false"); return; }
      await tried(async function () {
        var found = await job("seen", { id: current.id, message: message.id });
        seen.replaceChildren(h("p", { text: mine ? T.seenSent : T.seenAnswer }), labelled(found.sent));
        if (found.again) add(seen, [h("p", { text: T.seenAgain }), labelled(found.again)]);
        if (mine) add(seen, h("p", { class: "fine", text: found.instructions ? T.seenAlongTold : T.seenAlong }));
        if (found.instructions) add(seen, h("pre", { class: "labelled", "data-instructions": "", tabIndex: 0, text: found.instructions }));
        seen.hidden = false;
        toggle.setAttribute("aria-expanded", "true");
      });
    }, { "aria-expanded": "false" });
    var files = message.files.map(function (file) {
      return h("li", {}, h("span", { class: "file-name", text: file.name }), h("span", { class: "fine", text: fill(T.fileCount, { n: file.count }) + " · " + fill(T.fileTold, { name: file.label }) }));
    });
    var actions = h("div", { class: "msg-actions" }, toggle, copyButton(textOf(message)));
    if (last) actions.appendChild(button(mine ? T.retry : T.again, "copy", function () { stream(current, "again", {}); }, { id: "again" }));
    return h("article", { class: "msg " + (mine ? "is-mine" : "is-ai"), "data-id": String(message.id) },
      h("h2", { class: "msg-who" }, mine ? T.you : T.ai,
        h("span", { class: "fine", text: (mine ? "" : message.model + " · ") + when(message.at) + (mine && message.count ? " · " + fill(T.masked, { n: message.count }) : "") })),
      files.length ? h("ul", { class: "attached" }, files) : null,
      body,
      !mine && T.ends[message.end] ? h("p", { class: "fine msg-end", text: T.ends[message.end] }) : null,
      actions, seen);
  }

  // A masked text, with its labels standing out.
  function labelled(text) {
    var box = h("pre", { class: "labelled", tabIndex: 0 });
    text.split(TOKEN).forEach(function (part, number) {
      if (part) box.appendChild(number % 2 ? h("code", { class: "tok", text: part }) : document.createTextNode(part));
    });
    return box;
  }

  // ---------- An answer as it is written ----------

  function drawLive(chat) {
    var answer = chat.answer;
    answer.body = h("div", { class: "msg-body" });
    answer.line = h("p", { class: "writing", role: "status", text: answer.thinking ? T.thinking : T.writing });
    if (answer.segments.length) draw(answer.body, answer.segments);
    return h("article", { class: "msg is-ai is-live" }, h("h2", { class: "msg-who", text: T.ai }), answer.body, answer.line);
  }

  function atBottom() { return messages.scrollHeight - messages.scrollTop - messages.clientHeight < 90; }

  function drawSoon(chat) {
    var answer = chat.answer;
    if (answer.timer) return;
    // A long answer takes longer to draw, so it is drawn less often.
    answer.timer = setTimeout(function () {
      answer.timer = 0;
      if (chat !== current || chat.answer !== answer || !answer.body) return;
      var follow = atBottom(), began = performance.now();
      draw(answer.body, answer.segments);
      if (follow) messages.scrollTop = messages.scrollHeight;
      answer.cost = performance.now() - began;
    }, Math.max(40, (answer.cost || 0) * 5));
  }

  async function stream(chat, name, fields) {
    var chosen = choice(chat);
    if (!chosen || chat.busy) return;
    chat.busy = "writing";
    chat.error = null;
    chat.answer = { segments: [], thinking: false, again: name === "again" };
    live[chat.id] = chat;
    if (chat === current) drawChat();
    try {
      var body = JSON.stringify(Object.assign({ id: chat.id }, chosen, fields));
      var answer = await ask("/api/chat/" + name, body, { "Content-Type": "application/json" });
      var reader = answer.body.getReader(), decoder = new TextDecoder(), rest = "";
      for (;;) {
        var piece = await reader.read();
        rest += decoder.decode(piece.value || new Uint8Array(), { stream: !piece.done });
        var lines = rest.split("\n");
        rest = lines.pop();
        lines.forEach(function (line) { if (line) happened(chat, JSON.parse(line)); });
        if (piece.done) break;
      }
    } catch (error) {
      chat.error = error && error.word ? error : { word: "cut" };
    }
    chat.busy = "";
    chat.answer = null;
    delete live[chat.id];
    var follow = chat === current && atBottom(), at = messages.scrollTop;
    try {
      // The server has the last word on what the conversation is now.
      var draft = chat === current ? input.value : chat.draft;
      take(chat, await job("open", { id: chat.id }));
      chat.draft = draft;
    } catch (error) { /* it was deleted meanwhile, or the program closed */ }
    if (chat === current) {
      drawChat();
      if (!follow) messages.scrollTop = at;
      byId("said").textContent = chat.error ? "" : T.done;
    }
    if (!ended) await tried(loadList);
  }

  function happened(chat, event) {
    if (event.type === "start") chat.begun = true;
    if (event.type === "start" && event.message) {
      chat.messages.push(event.message);
      if (chat === current) { drawMessages(); messages.scrollTop = messages.scrollHeight; }
      loadList().catch(function () {});
    } else if (event.type === "thinking") {
      chat.answer.thinking = true;
      if (chat.answer.line) chat.answer.line.textContent = T.thinking;
    } else if (event.type === "text") {
      if (chat.answer.thinking && chat.answer.line) chat.answer.line.textContent = T.writing;
      chat.answer.thinking = false;
      var held = chat.answer.segments;
      event.segments.forEach(function (piece) {
        var before = held[held.length - 1];
        if (before && before[1] === null && piece[1] === null) before[0] += piece[0];
        else held.push(piece);
      });
      if (chat === current) drawSoon(chat);
    } else if (event.type === "error") {
      // An answer that broke off says so itself.
      if (!(event.word === "cut" && chat.answer.segments.length)) chat.error = { word: event.word, said: event.said };
    }
  }

  // ---------- Writing and sending ----------

  function tell(error) {
    notes.hidden = !error;
    notes.textContent = error ? problem(error) : "";
  }

  function grow() {
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight + 2, window.innerHeight * 0.4) + "px";
  }
  function onType() { current.draft = input.value; grow(); refreshComposer(); }
  function onKey(event) {
    if (event.key !== "Enter" || event.shiftKey || event.isComposing || event.keyCode === 229) return;
    event.preventDefault();
    if (!current.busy) send();
  }

  function refreshComposer() {
    if (!sendButton) return;
    var writing = current.busy === "writing" || current.elsewhere;
    sendButton.replaceChildren(icon(writing ? "stop" : "send"));
    sendButton.title = writing ? T.stop : T.send;
    sendButton.setAttribute("aria-label", sendButton.title);
    var something = input.value.trim() || current.attached.some(function (file) { return !file.error; });
    sendButton.disabled = ended || (!writing && (!something || !!current.busy || !engine.ready || current.pending.length > 0));
    byId("attach").disabled = ended || !!current.busy;
    input.disabled = ended;
    messages.setAttribute("aria-busy", String(!!current.busy));
    if (current.busy === "preparing") { footer.textContent = T.preparing; } else { refreshFooter(); }
    var why = state.history && state.history_state !== "ready" ? T.historyStates[state.history_state] : "";
    byId("history-note").hidden = !why;
    byId("history-note").textContent = why;
  }

  function sendOrStop() {
    if (current.busy === "writing" || current.elsewhere) job("stop", { id: current.id }).catch(tell);
    else send();
  }

  // The conversation is made on the server with the first thing that belongs to it.
  function made(chat) {
    if (chat.id) return Promise.resolve();
    if (!chat.making) {
      chat.making = engineReady.then(function () { return job("new"); }).then(function (view) { chat.id = view.id; });
      chat.making.catch(function () { chat.making = null; });
    }
    return chat.making;
  }

  async function send() {
    var chat = current, chosen = choice(chat), text = input.value;
    if (sendButton.disabled || chat.busy) return;
    if (!chosen) { show("connect"); return; }
    chat.busy = "preparing";
    chat.error = null;
    tell(null);
    refreshComposer();
    var ready = null;
    try {
      await made(chat);
      ready = await prepare(chat, text);
      if (ready.review && !await review(chat, text, ready)) ready = null;
      else if (ready.review) ready = chat.reviewed;
    } catch (error) {
      ready = null;
      chat.error = error;
    }
    chat.busy = "";
    if (!ready) {
      if (chat === current) { tell(chat.error); drawHead(); drawAttached(); refreshComposer(); input.focus(); }
      return;
    }
    chat.draft = "";
    chat.attached = [];
    chat.wrong = [];
    if (chat === current) input.value = "";
    chat.begun = false;
    await stream(chat, "send", { prepared: ready.prepared });
    if (chat.begun) return;
    // It was refused, so what the person wrote is theirs to change or to send again.
    if (chat === current) chat.draft = input.value;
    chat.draft = chat.draft ? text + "\n" + chat.draft : text;
    if (chat === current) { input.value = chat.draft; grow(); refreshComposer(); }
  }

  async function prepare(chat, text) {
    var ready = await job("prepare", Object.assign({ id: chat.id, text: text }, choice(chat)));
    working(chat, ready);
    if (chat === current) { drawHead(); drawAttached(); }
    return ready;
  }

  // ---------- Files ----------

  async function attach(files) {
    var chat = current;
    if (!files || !files.length || chat.busy || ended) return;
    var given = Array.prototype.slice.call(files);
    chat.wrong = [];
    chat.pending = chat.pending.concat(given.map(function (file) { return { name: file.name }; }));
    drawAttached();
    refreshComposer();
    for (var i = 0; i < given.length; i += 1) {
      var file = given[i], word = "";
      if (file.size > MAX_FILE_BYTES) {
        word = "too_big";
      } else {
        try {
          await made(chat);
          var answer = await ask("/api/chat/attach", file.size ? file : new Blob([]), { "X-PolAnon-Chat": chat.id, "X-PolAnon-Name": plain(file.name) });
          working(chat, await answer.json());
        } catch (error) {
          word = error && error.word || "other";
        }
      }
      if (word) chat.wrong.push({ name: file.name, error: word });
      chat.pending.shift();
      if (chat === current) { drawAttached(); drawHead(); refreshComposer(); }
    }
  }

  // A header holds plain characters only, and half of an emoji has no code.
  function plain(name) {
    try { return encodeURIComponent(name); } catch (error) { return encodeURIComponent(name.replace(/[\ud800-\udfff]/g, "_")); }
  }

  function drawAttached() {
    chips.replaceChildren();
    var chat = current;
    function chip(name, note, bad, onRemove) {
      chips.appendChild(h("li", { "data-state": bad ? "error" : note === T.fileReading ? "pending" : "done" },
        h("span", { class: "file-name", text: name }), h("span", { class: "fine", text: note }),
        onRemove ? button("×", "round small", onRemove, { "aria-label": fill(T.fileRemove, { name: name }) }) : null));
    }
    chat.attached.forEach(function (file) {
      chip(file.name, file.error ? T.fileErrors[file.error] || T.fileErrors.other : fill(T.fileCount, { n: file.count }) + " · " + fill(T.fileTold, { name: file.label }), file.error, function () {
        tried(async function () {
          working(chat, await job("detach", { id: chat.id, file: file.id }));
          if (chat === current) { drawAttached(); drawHead(); refreshComposer(); }
        });
      });
    });
    chat.wrong.forEach(function (file) {
      chip(file.name, T.fileErrors[file.error] || T.errors[file.error] || T.fileErrors.other, true, function () {
        chat.wrong.splice(chat.wrong.indexOf(file), 1);
        drawAttached();
      });
    });
    chat.pending.forEach(function (file) { chip(file.name, T.fileReading, false, null); });
  }

  // ---------- Dialogs ----------

  // Shows a question and resolves to whether the person agreed.
  function dialog(heading, children, agree, danger, wide) {
    return new Promise(function (resolve) {
      var box = h("dialog", { class: wide ? "is-wide" : "", "aria-label": heading });
      function done(answer) { box.close(answer ? "yes" : ""); }
      var yes = agree ? button(agree, "btn btn-small" + (danger ? " is-danger" : ""), function () { done(true); }, { "data-yes": "" }) : null;
      // The focus starts on the heading: a second Enter must not agree to what nobody read.
      var top = h("h2", { text: heading, tabIndex: -1, autofocus: true });
      add(box, [top, children,
        h("div", { class: "dialog-actions" }, button(agree ? T.cancel : T.close, "copy", function () { done(false); }, { "data-no": "" }), yes)]);
      box.addEventListener("close", function () { box.remove(); resolve(box.returnValue === "yes"); });
      box.addEventListener("keydown", function (event) {
        if (event.key === "Enter" && event.target.id === "rename") { event.preventDefault(); done(true); }
      });
      document.body.appendChild(box);
      box.showModal();
      (box.querySelector("#rename") || top).focus();
    });
  }

  async function openLink(url) {
    if (await dialog(T.linkTitle, [h("p", { text: T.linkText }), h("p", { class: "address", text: url })], T.linkOpen)) {
      await tried(function () { return job("link", { url: url }); });
    }
  }

  function selected() {
    var text = document.activeElement === input ? input.value.slice(input.selectionStart, input.selectionEnd) : String(window.getSelection());
    text = text.trim();
    return text.length <= 100 && text.indexOf("\n") < 0 ? text : "";
  }

  // The words to hide and to leave, and the labels. `changed` runs after each change.
  function wordsEditor(chat, first, changed) {
    var field = h("input", { type: "text", id: "hide-term", class: "field", maxLength: 200, placeholder: T.hidePlaceholder, "aria-label": T.hideLabel, autocomplete: "off" });
    field.value = first;
    var said = h("p", { class: "note", role: "alert", hidden: true }), lists = h("div");
    var box = h("div", { class: "words" },
      h("h3", { text: T.hideLabel }),
      h("div", { class: "words-row" }, field, button(T.hide, "btn btn-small", hide, { id: "hide-button" })), said, lists);
    field.addEventListener("keydown", function (event) { if (event.key === "Enter") { event.preventDefault(); hide(); } });
    function hide() {
      var term = field.value.trim();
      if (term) change(chat.hidden.concat([term]), chat.kept.filter(function (word) { return word !== term; }), term);
    }
    async function change(hidden, kept, term) {
      try {
        await made(chat);
        var answer = await job("words", { id: chat.id, hidden: hidden, kept: kept });
        working(chat, answer);
        var why = answer.refused.map(function (one) { return fill(T.refused[one.reason] || T.refused.still_hidden, { term: one.word }); });
        if (answer.dropped.length) why.push(T.dropped);
        if (term && answer.hidden.length < hidden.length && !why.length) why.push(T.refused.invalid);
        else if (term) field.value = "";
        said.hidden = !why.length;
        said.textContent = why.join(" ");
        draw();
        if (chat === current) { drawHead(); drawAttached(); }
        await changed();
        draw();
      } catch (error) {
        said.hidden = false;
        said.textContent = problem(error);
      }
    }
    function pills(heading, words, label, without) {
      if (!words.length) return null;
      return [h("h3", { text: heading }), h("ul", { class: "pills" }, words.map(function (word) {
        return h("li", {}, h("span", { text: word }), button("×", "round small", function () { without(words.filter(function (w) { return w !== word; })); }, { "aria-label": fill(label, { term: word }) }));
      }))];
    }
    function draw() {
      lists.replaceChildren();
      add(lists, pills(T.hidden, chat.hidden, T.unhide, function (rest) { change(rest, chat.kept); }) || []);
      add(lists, pills(T.kept, chat.kept, T.unkeep, function (rest) { change(chat.hidden, rest); }) || []);
      chat.still.forEach(function (word) { add(lists, h("p", { class: "note", "data-still": "", text: fill(T.stillHidden, { term: word }) })); });
      add(lists, h("h3", { text: T.table }));
      if (!chat.table.length) { add(lists, h("p", { class: "fine", text: T.tableEmpty })); return; }
      add(lists, h("table", { class: "labels" },
        h("tr", {}, h("th", { text: T.label }), h("th", { text: T.value }), h("th", {}, h("span", { class: "sr-only", text: T.uncover }))),
        chat.table.map(function (row) {
          return h("tr", {}, h("td", {}, h("code", { class: "tok", text: row.token })), h("td", { text: row.value }),
            h("td", {}, button(T.uncover, "copy", function () { change(chat.hidden, chat.kept.concat([row.value])); }, { "aria-label": fill(T.uncoverLabel, { term: row.value }) })));
        })));
    }
    draw();
    return box;
  }

  function openWords() {
    var chat = current;
    dialog(T.words, [h("p", { text: T.wordsIntro }), wordsEditor(chat, selected(), async function () {})], "", false, true);
  }

  // Shows exactly what would be sent. Hiding a word in here masks the message again.
  async function review(chat, text, ready) {
    chat.reviewed = ready;
    var preview = h("div", { class: "preview" }), count = h("p", { class: "review-count" });
    function draw() {
      count.textContent = chat.reviewed.count ? fill(T.reviewCount, { n: chat.reviewed.count }) : T.reviewNone;
      preview.replaceChildren(labelled(chat.reviewed.sent));
    }
    var off = h("input", { type: "checkbox", id: "review-off" });
    draw();
    var agreed = await dialog(T.reviewTitle, [
      h("p", { class: "review-to", text: fill(T.reviewTo, { host: ready.to }) }), count, h("p", { text: T.reviewText }), preview,
      wordsEditor(chat, "", async function () { chat.reviewed = await prepare(chat, text); draw(); }),
      h("label", { class: "check" }, off, T.reviewOff)
    ], T.send, false, true);
    if (agreed && off.checked) Object.assign(state, await job("set", { review: false }));
    return agreed;
  }

  // ---------- Settings ----------

  var openCard = "";
  function drawSettings(first) {
    settingsView.replaceChildren();
    add(settingsView, h("header", { class: "bar" }, menuButton(), h("h1", { class: "chat-title", text: first ? T.connectTitle : T.settings })));
    var page = h("div", { class: "page" });
    add(page, h("section", { class: "panel", id: "connect" },
      h("h2", { text: T.connectTitle }), h("p", { text: T.connectText }),
      h("p", { class: "callout", id: "subscription", text: T.subscription }),
      h("div", { class: "cards" }, state.ai.providers.map(card)),
      h("p", { class: "fine", text: T.skip }), h("p", { class: "fine", text: T.pseudonym })));
    if (!first) {
      add(page, [reviewPanel(), historyPanel(), languagePanel(), aboutPanel()]);
    }
    add(settingsView, [page]);
  }

  function setting(name, text, hint) {
    var box = h("input", { type: "checkbox", id: "set-" + name });
    box.checked = state[name];
    box.addEventListener("change", async function () {
      var fields = {};
      fields[name] = box.checked;
      await saved(function () { return job("set", fields); });
    });
    return [h("label", { class: "check" }, box, text), h("p", { class: "fine", text: hint })];
  }
  async function saved(action) {
    try {
      Object.assign(state, await action());
      drawSettings(false);
      drawList();
      refreshComposer();
      return true;
    } catch (error) {
      drawSettings(false);
      settingsView.querySelector(".page").prepend(h("p", { class: "note", role: "alert", text: problem(error) }));
      stage.scrollTop = 0;
      return false;
    }
  }

  function reviewPanel() { return h("section", { class: "panel" }, setting("review", T.reviewSetting, T.reviewSettingText)); }

  function historyPanel() {
    var why = state.history_state !== "ready" ? T.historyStates[state.history_state] : state.history ? "" : T.historyOff;
    return h("section", { class: "panel" }, h("h2", { text: T.historyTitle }), setting("history", T.historySetting, T.historyText),
      why ? h("p", { class: "callout", id: "history-state", text: why }) : null,
      h("p", { class: "fine", text: fill(T.historyFolder, { folder: state.folder }) }),
      button(T.clearAll, "copy is-danger", async function () {
        if (await dialog(T.clearAll, [h("p", { text: T.clearAllText })], T.remove, true)) { if (await saved(function () { return job("clear"); })) { live = {}; current = blank(); } }
      }, { id: "clear-all" }));
  }

  function languagePanel() {
    return h("section", { class: "panel" }, h("h2", { text: T.language }), h("div", { class: "chips" },
      [["pl", "Polski"], ["en", "English"]].map(function (one) {
        return button(one[1], "", async function () {
          if (one[0] !== LANGUAGE && await tried(function () { return job("set", { language: one[0] }); })) location.reload();
        }, { "aria-pressed": String(one[0] === LANGUAGE), lang: one[0] });
      })));
  }

  function aboutPanel() {
    return h("section", { class: "panel" }, h("h2", { text: T.about }), h("p", { text: T.aboutText }), h("p", { text: T.pseudonym }),
      button(T.forgetAll, "copy is-danger", async function () {
        if (!await dialog(T.forgetAll, [h("p", { text: T.forgetAllText })], T.remove, true)) return;
        if (!await saved(function () { return job("forgetEverything"); })) return;
        live = {};
        current = blank();
        show("connect");
      }, { id: "forget-all" }));
  }

  // One provider: what it is, and when it is opened, how to connect it.
  function card(one) {
    var names = T.providers[one.id], open = openCard === one.id;
    var status = !one.connected ? "" : one.problem ? T.errors[one.problem] || T.errors.other
      : !one.has_key ? T.connected : one.key_end ? fill(T.connectedKey, { end: one.key_end }) : T.connectedKeyHidden;
    if (one.connected && state.ai.active === one.id) status += " · " + T.inUse;
    var body = h("div", { class: "card-body", hidden: !open });
    var head = h("button", { type: "button", class: "card-head", "aria-expanded": String(open), on: { click: function () {
      openCard = body.hidden ? one.id : "";
      settingsView.querySelectorAll(".card").forEach(function (other) {
        other.querySelector(".card-body").replaceChildren();
        other.querySelector(".card-body").hidden = true;
        other.querySelector(".card-head").setAttribute("aria-expanded", "false");
      });
      if (!openCard) return;
      body.hidden = false;
      head.setAttribute("aria-expanded", "true");
      cardBody(one, body);
    } } }, h("strong", { text: names[0] }), h("span", { text: names[1] }), status ? h("span", { class: "card-status", text: status }) : null);
    if (open) cardBody(one, body);
    return h("div", { class: "card", "data-provider": one.id }, head, body);
  }

  function cardBody(one, body) {
    var name = T.providers[one.id][0];
    var said = h("p", { class: "card-said", role: "status" }), found = h("div");
    var key = h("input", { type: "password", id: "key", class: "field", autocomplete: "off", spellcheck: "false", "aria-label": one.needs_key ? T.key : T.keyOptional, placeholder: one.has_key ? one.key_end ? fill(T.keyKept, { end: one.key_end }) : T.keyKeptHidden : "" });
    var base = h("input", { type: "url", id: "base", class: "field", autocomplete: "off", spellcheck: "false", "aria-label": T.base, placeholder: "https://" });
    base.value = one.id === "custom" ? one.base : "";
    var check = button(T.check, "btn btn-small", look, { id: "check" });
    function fields(more) { return Object.assign({ provider: one.id, key: one.local ? "" : key.value, base: base.value }, more); }
    function wrong(error) { said.textContent = problem(error); said.setAttribute("data-state", "error"); }
    [key, base].forEach(function (field) {
      field.addEventListener("keydown", function (event) { if (event.key === "Enter") look(); });
      field.addEventListener("input", function () { found.replaceChildren(); });
    });

    async function look() {
      if (check.disabled) return;
      check.disabled = true;
      found.replaceChildren();
      said.removeAttribute("data-state");
      said.textContent = T.checking;
      try {
        if (one.local && !(await job("detect", { provider: one.id })).running) {
          said.textContent = fill(T.notRunning, { name: name });
          said.setAttribute("data-state", "error");
          return;
        }
        var models = (await job("check", fields())).models;
        said.textContent = fill(T.checkOk, { n: models.length });
        said.setAttribute("data-state", "ok");
        offer(models);
      } catch (error) {
        wrong(error);
      } finally {
        check.disabled = false;
      }
    }

    function offer(models) {
      var pick = h("select", { id: "default-model", class: "field", "aria-label": T.defaultModel });
      if (models.length > 1) pick.appendChild(h("option", { value: "", text: T.pickModel }));
      models.forEach(function (model) {
        var option = h("option", { value: model.id, text: model.name });
        option.selected = model.id === one.model;
        pick.appendChild(option);
      });
      var go = button(T.saveConnection, "btn btn-small", async function () {
        go.disabled = true;
        try {
          Object.assign(state, await job("save", fields({ model: pick.value })));
          key.value = "";
          openCard = "";
          current.choice = {};
          show("chat");
          drawChat();
        } catch (error) {
          wrong(error);
          go.disabled = !pick.value;
        }
      }, { id: "save-connection", disabled: !pick.value });
      pick.addEventListener("change", function () { go.disabled = !pick.value; });
      found.replaceChildren(h("label", { class: "label", for: "default-model", text: T.defaultModel }), h("div", { class: "words-row" }, pick, go));
    }

    var page = KEY_PAGES[one.id];
    body.replaceChildren();
    add(body, [
      one.id === "custom" ? [h("label", { class: "label", for: "base", text: T.base }), base, h("p", { class: "fine", text: T.baseHint })] : null,
      page ? h("button", { type: "button", class: "md-link", id: "key-page", text: fill(T.getKey, { url: page }), on: { click: function () { openLink(page); } } }) : null,
      one.local ? null : [h("label", { class: "label", for: "key", text: one.needs_key ? T.key : T.keyOptional }), key, h("p", { class: "fine", text: state.ai.keeps_keys ? T.keyStore : T.keyMemory })],
      h("div", { class: "words-row" }, check, one.connected ? button(T.disconnect, "copy is-danger", function () {
        openCard = "";
        saved(function () { return job("forget", { provider: one.id }); });
      }, { id: "disconnect" }) : null),
      said, found
    ]);
    if (one.local) { said.textContent = T.detecting; look(); }
  }

  // ---------- The gateway for other tools ----------

  var gateway = null, gatewayTimer = 0;
  var G = T.gateway;

  async function openGateway() {
    gatewayView.replaceChildren();
    try {
      await engineReady;
      gateway = await job("gateway");
      drawGateway();
    } catch (error) {
      if (!ended) drawGateway(error);
    }
  }

  async function changeGateway(name, fields) {
    try {
      gateway = await job(name, fields);
      drawGateway();
    } catch (error) {
      try { gateway = await job("gateway"); } catch (again) { /* the first error is the one to tell */ }
      drawGateway(error);
    }
  }

  // The count goes on while the screen is open. Only that line is drawn again: a selection stays.
  function watchGateway() {
    clearTimeout(gatewayTimer);
    if (gatewayView.hidden || ended || !gateway || !gateway.on) return;
    gatewayTimer = setTimeout(async function () {
      try {
        var before = gateway, now = await job("gateway");
        if (gateway !== before || gatewayView.hidden) return;
        gateway = now;
        if (now.on !== before.on) { drawGateway(); return; }
        byId("gateway-count").textContent = countLine();
      } catch (error) { return; }
      watchGateway();
    }, 2000);
  }
  function countLine() { return fill(G.count, { n: gateway.answered, bad: gateway.failed }); }

  // Something to copy: one value, or several lines.
  function snippet(heading, text, id) {
    return h("div", { class: "snippet", id: id },
      h("div", { class: "snippet-head" }, h("h3", { text: heading }), named(copyButton(text), heading)),
      h("pre", { tabIndex: 0, "aria-label": heading }, h("code", { text: text })));
  }
  function values(heading, address, key, id) {
    return h("div", { class: "snippet", id: id }, h("div", { class: "snippet-head" }, h("h3", { text: heading })),
      h("dl", {}, [[G.address, address], [G.key, key]].map(function (one) {
        return h("div", {}, h("dt", { text: one[0] }), h("dd", {}, h("code", { text: one[1] })), named(copyButton(one[1]), heading + ", " + one[0]));
      })));
  }
  function named(copy, what) {
    copy.appendChild(h("span", { class: "sr-only", text: ": " + what }));
    return copy;
  }

  function drawGateway(error) {
    gatewayView.replaceChildren();
    var page = h("div", { class: "page" });
    add(gatewayView, [h("header", { class: "bar" }, menuButton(), h("h1", { class: "chat-title", text: G.title })), page]);
    if (error) add(page, h("p", { class: "note", role: "alert", text: problem(error) }));
    if (gateway) add(page, [switchPanel(), gateway.on ? [claudePanel(), othersPanel()] : null]);
    add(page, h("section", { class: "panel" }, h("h2", { text: G.limits }),
      h("ul", { class: "points" }, G.points.map(function (point) { return h("li", { text: point }); })),
      h("p", { class: "fine", text: T.pseudonym })));
    watchGateway();
  }

  function switchPanel() {
    var panel = h("section", { class: "panel" }, h("h2", { text: G.name }), h("p", { text: G.text }));
    var options = connected();
    if (!options.length) {
      add(panel, [h("p", { class: "callout", text: G.none }), button(G.connect, "btn btn-small", function () { show("connect"); }, { id: "gateway-connect" })]);
      return panel;
    }
    var pick = h("select", { id: "gateway-to", class: "field" }, options.map(function (one) {
      return h("option", { value: one.id, text: T.providers[one.id][0] + " (" + one.origin + ")" });
    }));
    var known = options.some(function (one) { return one.id === gateway.provider; });
    pick.value = known ? gateway.provider : state.ai.active;
    var status = h("p", { id: "gateway-state", class: "gateway-state", role: "status", "data-state": gateway.on ? "ready" : "off", text: gateway.on ? fill(G.on, { port: gateway.port }) : G.off });
    var turn = h("input", { type: "checkbox", role: "switch", id: "gateway-on" });
    turn.checked = gateway.on;
    function change() {
      turn.disabled = pick.disabled = true;
      if (!turn.checked) { changeGateway("gatewayStop"); return; }
      status.textContent = G.starting;
      changeGateway("gatewayStart", { provider: pick.value });
    }
    turn.addEventListener("change", change);
    pick.addEventListener("change", function () { if (turn.checked) change(); });
    add(panel, [
      h("label", { class: "label", for: "gateway-to", text: G.to }), pick,
      h("label", { class: "check gateway-turn" }, turn, G.turn), status,
      gateway.on ? h("p", { id: "gateway-count", class: "fine", text: countLine() }) : null,
      gateway.moved ? h("p", { id: "gateway-moved", class: "callout", text: fill(G.moved, { port: gateway.moved }) }) : null,
      gateway.on ? [
        values(G.any, origin() + "/v1", gateway.key, "gateway-any"),
        h("p", { class: "fine", text: G.keyText + (gateway.keeps_key ? "" : " " + G.keyMemory) }),
        button(G.newKey, "copy", async function () {
          if (await dialog(G.newKey, [h("p", { text: G.newKeyText })], G.newKey, true)) changeGateway("gatewayKey");
        }, { id: "gateway-key" })
      ] : h("p", { class: "fine", id: "gateway-waiting", text: G.waiting }),
      h("p", { class: "fine gateway-closes", text: G.closes })
    ]);
    return panel;
  }
  function origin() { return "http://127.0.0.1:" + gateway.port; }

  function claudePanel() {
    var panel = h("section", { class: "panel", id: "gateway-claude" }, h("h2", { text: G.claude }));
    if (gateway.provider !== "anthropic") {
      add(panel, h("p", { class: "callout", text: G.claudeNeeds }));
    } else {
      var env = { ANTHROPIC_BASE_URL: origin(), ANTHROPIC_AUTH_TOKEN: gateway.key };
      var lines = function (before, equals) {
        return Object.keys(env).map(function (name) { return before + name + equals + '"' + env[name] + '"'; }).concat("claude").join("\n");
      };
      add(panel, [
        snippet(G.powershell, lines("$env:", " = "), "claude-powershell"),
        snippet(G.shell, lines("export ", "="), "claude-shell"),
        snippet(G.settings, JSON.stringify({ env: env }, null, 2), "claude-settings"),
        h("p", { class: "fine", text: G.settingsText }), h("p", { class: "fine", text: G.check })
      ]);
    }
    add(panel, h("p", { class: "callout", id: "gateway-subscription", text: G.subscription }));
    return panel;
  }

  function othersPanel() {
    var panel = h("section", { class: "panel", id: "gateway-others" }, h("h2", { text: G.others }));
    if (gateway.provider === "anthropic") { add(panel, h("p", { class: "callout", text: G.othersNeed })); return panel; }
    var address = origin() + "/v1", key = gateway.key;
    var mine = connected().filter(function (one) { return one.id === gateway.provider; })[0];
    // JSON strings are YAML strings as well.
    var yaml = ["endpoints:", "  custom:", '    - name: "PolAnon"', "      apiKey: " + JSON.stringify(key), "      baseURL: " + JSON.stringify(address),
      "      models:", "        default: [" + JSON.stringify(mine ? mine.model : "") + "]", "        fetch: true"].join("\n");
    add(panel, [
      values(G.n8n, address, key, "gateway-n8n"), values(G.webui, address, key, "gateway-webui"),
      snippet(G.libre, yaml, "gateway-libre"),
      snippet(G.docker, "http://host.docker.internal:" + gateway.port + "/v1", "gateway-docker")
    ]);
    return panel;
  }

  // ---------- Start ----------

  buildSide();
  buildChat();
  drawChat();
  refreshComposer();
  job("state").then(function (found) {
    Object.assign(state, found);
    show(connected().length ? "chat" : "connect");
    drawChat();
    document.body.setAttribute("data-started", "");
  }).catch(function (error) { if (!ended) { show("chat"); tell(error); } });
})();
