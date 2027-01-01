// Draws the Markdown of an answer as elements of the page.
//
// It takes the pieces of a restored answer, [text, label or null], and nothing in them becomes
// HTML: every text goes in through textContent, tags an AI wrote are shown as they are, and a
// picture becomes a link, for loading it would tell its server about the reader. A restored value
// takes no part in the Markdown: stars in a name make nothing bold.
//
// An address keeps its labels, so a link an AI wrote around a label carries no real data away. What
// happens on a click is for the page to say: links call onLink with the whole address.
(function () {
  "use strict";

  // A restored value travels through the text as one of these around its number.
  var OPEN = "\ue000", CLOSE = "\ue001";
  var VALUE = /\ue000(\d+)\ue001/g;
  var MAX_DEPTH = 8;

  function el(name, className) {
    var node = document.createElement(name);
    if (className) node.className = className;
    return node;
  }

  function Renderer(segments, options) {
    this.values = [];
    this.options = options;
    var self = this;
    this.source = segments.map(function (segment) {
      if (segment[1] === null) return String(segment[0]).replace(/[\ue000-\ue002]/g, "");
      self.values.push(segment);
      return OPEN + (self.values.length - 1) + CLOSE;
    }).join("").replace(/\r\n?/g, "\n");
  }

  // The text as a person reads it, and as it stands in an address.
  Renderer.prototype.real = function (text) {
    var values = this.values;
    return text.replace(VALUE, function (all, number) { return values[number][0]; });
  };
  Renderer.prototype.labelled = function (text) {
    var values = this.values;
    return text.replace(VALUE, function (all, number) { return values[number][1]; });
  };

  // Plain text into a node, with the restored values marked.
  Renderer.prototype.text = function (into, text) {
    var last = 0, found;
    VALUE.lastIndex = 0;
    while ((found = VALUE.exec(text))) {
      if (found.index > last) into.appendChild(document.createTextNode(text.slice(last, found.index)));
      var mark = el("mark");
      mark.textContent = this.values[found[1]][0];
      mark.title = this.values[found[1]][1];
      into.appendChild(mark);
      last = found.index + found[0].length;
    }
    if (last < text.length) into.appendChild(document.createTextNode(text.slice(last)));
  };

  function webAddress(text) {
    try {
      var url = new URL(text);
      if ((url.protocol !== "https:" && url.protocol !== "http:") || !url.hostname) return "";
      return url.href.replace(/'/g, "%27").replace(/`/g, "%60");
    } catch (error) {
      return "";
    }
  }

  Renderer.prototype.link = function (into, label, address, depth) {
    var url = webAddress(this.labelled(address));
    if (!url) { this.inline(into, label, depth + 1); return; }
    var link = el("button", "md-link");
    link.type = "button";
    link.title = url;
    this.inline(link, label, MAX_DEPTH);
    if (!link.textContent.trim()) link.textContent = url;
    var onLink = this.options.onLink;
    link.addEventListener("click", function () { onLink(url); });
    into.appendChild(link);
  };

  // What a mark opens: the longest first, so that ** is not read as two of *.
  var PAIRS = [["**", "strong"], ["__", "strong"], ["~~", "del"], ["*", "em"], ["_", "em"]];
  var SPECIAL = /[\\`!\[*_~h]/g;

  // Without the characters of `marks` at its end. A pattern such as /x+$/ would try every run of them
  // again from each of its characters, and an answer may hold very long runs.
  function withoutEnd(text, marks) {
    var end = text.length;
    while (end && marks.indexOf(text[end - 1]) >= 0) end -= 1;
    return text.slice(0, end);
  }

  function isWord(c) { return !!c && /[\p{L}\p{N}]/u.test(c); }

  // Bold, italic, code and links in one stretch of text. Each mark that finds no partner is text.
  Renderer.prototype.inline = function (into, text, depth) {
    var plain = "", at = 0, self = this;
    // A mark without a partner ahead has none further on either: it is looked for once.
    var alone = {};
    function flush() { if (plain) { self.text(into, plain); plain = ""; } }
    if (depth > MAX_DEPTH) { this.text(into, text); return; }
    while (at < text.length) {
      SPECIAL.lastIndex = at;
      var next = SPECIAL.exec(text);
      if (!next) { plain += text.slice(at); break; }
      plain += text.slice(at, next.index);
      at = next.index;
      var c = text[at], end, node;

      if (c === "\\" && /[!-/:-@\[-`{-~]/.test(text[at + 1] || "")) {
        plain += text[at + 1]; at += 2; continue;
      }
      if (c === "`") {
        var ticks = /^`+/.exec(text.slice(at, at + 16))[0];
        end = alone[ticks] ? -1 : text.indexOf(ticks, at + ticks.length);
        if (end > 0) {
          flush();
          node = el("code");
          this.text(node, text.slice(at + ticks.length, end));
          into.appendChild(node);
          at = end + ticks.length; continue;
        }
        alone[ticks] = true;
        plain += ticks; at += ticks.length; continue;
      }
      if (c === "[" || (c === "!" && text[at + 1] === "[")) {
        var link = /^!?\[([^\[\]\n]{0,500})\]\(\s*<?([^\s()<>]{1,2000}(?:\([^\s()<>]{0,200}\)[^\s()<>]{0,500})?)>?(?:\s+"[^"\n]{0,200}")?\s*\)/.exec(text.slice(at, at + 3400));
        if (link && depth < MAX_DEPTH) {
          flush();
          this.link(into, link[1], link[2], depth);
          at += link[0].length; continue;
        }
        plain += c; at += 1; continue;
      }
      if (c === "h") {
        var bare = isWord(text[at - 1]) || depth >= MAX_DEPTH ? null : /^https?:\/\/[^\s<>"`\[\]*]{1,2000}/.exec(text.slice(at, at + 2010));
        if (bare) {
          var address = withoutEnd(bare[0], ".,;:!?'_~");
          if (address.indexOf("(") < 0) address = withoutEnd(address, ").,;:!?");
          flush();
          this.link(into, address, address, MAX_DEPTH - 1);
          at += address.length; continue;
        }
        plain += c; at += 1; continue;
      }
      var pair = PAIRS.filter(function (p) { return text.startsWith(p[0], at); })[0];
      if (pair && !alone[pair[0]] && opens(text, at, pair[0])) {
        end = closing(text, at + pair[0].length, pair[0]);
        if (end > 0) {
          flush();
          node = el(pair[1]);
          this.inline(node, text.slice(at + pair[0].length, end), depth + 1);
          into.appendChild(node);
          at = end + pair[0].length; continue;
        }
        alone[pair[0]] = true;
      }
      var width = pair ? pair[0].length : 1;
      plain += text.slice(at, at + width); at += width;
    }
    flush();
  };

  function opens(text, at, mark) {
    var after = text[at + mark.length];
    return !!after && !/\s/.test(after) && !(mark[0] === "_" && isWord(text[at - 1]));
  }

  function closing(text, from, mark) {
    for (var at = text.indexOf(mark, from + 1); at > 0; at = text.indexOf(mark, at + 1)) {
      if (/\s/.test(text[at - 1]) || text[at - 1] === "\\") continue;
      // One star inside of two belongs to the pair.
      if (mark.length === 1 && (text[at + 1] === mark || text[at - 1] === mark)) { at += 1; continue; }
      // Of three stars the last two close the pair, and the first what is inside of it.
      if (mark.length === 2 && text[at + 2] === mark[0]) at += 1;
      if (mark[0] === "_" && isWord(text[at + mark.length])) continue;
      return at;
    }
    return -1;
  }

  // Lines of a paragraph, with the breaks the AI made.
  Renderer.prototype.lines = function (into, lines) {
    this.inline(into, lines.map(function (line) { return line.trim(); }).join("\n"), 0);
  };

  var FENCE = /^ {0,3}(```+|~~~+)\s*([^`\s]*)/;
  var ITEM = /^(\s*)([-*+]|\d{1,9}[.)])(?:\s+(.*)|)$/;
  var RULE = /^ {0,3}([-*_])(?:\s*\1){2,}\s*$/;
  var HEADING = /^ {0,3}(#{1,6})\s+(.*)$/;

  // Whether a line stands between the head of a table and its rows: |---|:-:|
  function isRowRule(line) {
    line = line.trim();
    if (!/^[|:\-\s]+$/.test(line)) return false;
    if (line[0] === "|") line = line.slice(1);
    if (line[line.length - 1] === "|") line = line.slice(0, -1);
    return line.split("|").every(function (cell) { return /^:?-+:?$/.test(cell.trim()); });
  }

  function cells(line) {
    return line.trim().replace(/\\\|/g, "\ue002").replace(/^\|/, "").replace(/\|$/, "").split("|")
      .map(function (cell) { return cell.trim().replace(/\ue002/g, "|"); });
  }

  Renderer.prototype.code = function (into, lines, language) {
    var box = el("div", "md-code"), head = el("div", "md-code-head"), name = el("span");
    this.text(name, language || "");
    head.appendChild(name);
    var text = lines.join("\n"), pre = el("pre"), code = el("code");
    this.text(code, text);
    if (this.options.copyButton) head.appendChild(this.options.copyButton(this.real(text)));
    pre.appendChild(code);
    pre.tabIndex = 0;
    box.appendChild(head);
    box.appendChild(pre);
    into.appendChild(box);
  };

  Renderer.prototype.table = function (into, lines) {
    var self = this, scroll = el("div", "md-table"), table = el("table");
    lines.forEach(function (line, number) {
      if (number === 1) return;
      var row = el("tr");
      cells(line).forEach(function (cell) {
        var node = el(number ? "td" : "th");
        self.inline(node, cell, 0);
        row.appendChild(node);
      });
      table.appendChild(row);
    });
    scroll.appendChild(table);
    into.appendChild(scroll);
  };

  Renderer.prototype.list = function (into, lines, start, depth) {
    var first = ITEM.exec(lines[start]), indent = first[1].length, ordered = /\d/.test(first[2]);
    var list = el(ordered ? "ol" : "ul"), at = start;
    if (ordered) list.start = parseInt(first[2], 10);
    while (at < lines.length) {
      var item = ITEM.exec(lines[at]);
      if (!item || item[1].length < indent || /\d/.test(item[2]) !== ordered || RULE.test(lines[at])) break;
      var width = item[1].length + item[2].length + 1, inside = [item[3] || ""];
      at += 1;
      while (at < lines.length) {
        var line = lines[at];
        if (!line.trim()) {
          // A blank line ends the list, unless what follows still belongs to it.
          var ahead = lines[at + 1] || "";
          if (!/^\s/.test(ahead) || !ahead.trim()) break;
          inside.push("");
        } else {
          var deep = /^\s*/.exec(line)[0].length, other = ITEM.exec(line);
          if (deep <= indent && (other || lines[at - 1].trim() === "" || starts(line))) break;
          inside.push(line.slice(Math.min(deep, width)));
        }
        at += 1;
      }
      var node = el("li");
      this.blocks(node, inside, depth + 1, true);
      list.appendChild(node);
      if (at + 1 < lines.length && !lines[at].trim() && ITEM.test(lines[at + 1])) at += 1;
    }
    into.appendChild(list);
    return at;
  };

  // Whether a line begins something that is no paragraph.
  function starts(line) {
    return FENCE.test(line) || HEADING.test(line) || RULE.test(line) || /^ {0,3}>/.test(line);
  }

  Renderer.prototype.blocks = function (into, lines, depth, tight) {
    var at = 0, held;
    // An item of a list with no blank line in it is not set apart as a paragraph is.
    var close = tight && lines.every(function (line) { return line.trim(); });
    if (depth > MAX_DEPTH) { this.text(into, lines.join("\n")); return; }
    while (at < lines.length) {
      var line = lines[at], found;
      if (!line.trim()) { at += 1; continue; }
      if ((found = FENCE.exec(line))) {
        held = [];
        for (at += 1; at < lines.length; at += 1) {
          var end = lines[at].trim();
          if (end.startsWith(found[1]) && !end.replace(/[`~]/g, "")) break;
          held.push(lines[at]);
        }
        at += 1;
        this.code(into, held, found[2]);
        continue;
      }
      if ((found = HEADING.exec(line))) {
        // The page has headings of its own above these.
        var heading = el("h" + Math.min(6, found[1].length + 2));
        // "## Title ##" ends in marks as well, and "C#" does not.
        var heard = found[2].trim(), cut = withoutEnd(heard, "#");
        this.inline(heading, !cut || /\s/.test(cut[cut.length - 1]) ? cut.trim() : heard, 0);
        into.appendChild(heading);
        at += 1; continue;
      }
      if (RULE.test(line)) { into.appendChild(el("hr")); at += 1; continue; }
      if (/^ {0,3}>/.test(line)) {
        held = [];
        for (; at < lines.length && /^ {0,3}>/.test(lines[at]); at += 1) held.push(lines[at].replace(/^ {0,3}> ?/, ""));
        var quote = el("blockquote");
        this.blocks(quote, held, depth + 1);
        into.appendChild(quote);
        continue;
      }
      if (ITEM.test(line)) { at = this.list(into, lines, at, depth); continue; }
      if (line.indexOf("|") >= 0 && (lines[at + 1] || "").indexOf("|") >= 0 && isRowRule(lines[at + 1])) {
        held = [];
        for (; at < lines.length && lines[at].indexOf("|") >= 0; at += 1) held.push(lines[at]);
        this.table(into, held);
        continue;
      }
      held = [line];
      for (at += 1; at < lines.length && lines[at].trim() && !starts(lines[at]) && !ITEM.test(lines[at]); at += 1) held.push(lines[at]);
      var paragraph = el(close ? "span" : "p");
      this.lines(paragraph, held);
      into.appendChild(paragraph);
    }
  };

  window.PolAnonMarkdown = {
    // Puts the answer into `into`, in place of what was there.
    draw: function (into, segments, options) {
      var renderer = new Renderer(segments, options);
      var fresh = document.createDocumentFragment();
      renderer.blocks(fresh, renderer.source.split("\n"), 0);
      into.replaceChildren(fresh);
    }
  };
})();
