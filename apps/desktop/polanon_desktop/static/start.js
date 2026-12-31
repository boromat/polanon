// Exchanges the ticket in the address, which works once, for the token of the run. The token goes to
// the storage of this tab and never into an address, so it is in no history and no list of processes.
(function () {
  "use strict";

  var ticket = location.hash.slice(1);
  history.replaceState(null, "", location.pathname);

  function refuse() { document.getElementById("refused").hidden = false; }

  fetch("/api/enter", {
    method: "POST", body: JSON.stringify({ ticket: ticket }), cache: "no-store", credentials: "omit",
    redirect: "error", referrerPolicy: "no-referrer"
  }).then(function (answer) {
    if (!answer.ok) { refuse(); return null; }
    return answer.json().then(function (given) {
      sessionStorage.setItem("polanon-token", given.token);
      location.replace(given.page);
    });
  }).catch(refuse);
})();
