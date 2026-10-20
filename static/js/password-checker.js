/*
 * Live password-strength feedback for the registration form.
 *
 * This file does NOT score passwords. It sends the password to Django's
 * /api/password-strength/ endpoint, which calls the passwordkelia package,
 * and displays the result. The server re-checks everything on submit.
 */
(function () {
  "use strict";

  var form = document.getElementById("register-form");
  if (!form) return;

  var DEBOUNCE_MS = 300;
  var url = form.dataset.strengthUrl;
  var csrf = form.querySelector("[name=csrfmiddlewaretoken]").value;
  var pw1 = form.querySelector("[name=password1]");
  var pw2 = form.querySelector("[name=password2]");
  var submit = document.getElementById("register-submit");
  var hint = document.getElementById("submit-hint");
  var meter = document.getElementById("strength");
  var label = meter.querySelector(".strength-label");
  var scoreEl = meter.querySelector(".strength-score");
  var matchEl = document.getElementById("match-status");

  var acceptable = false;
  var timer = null;
  var requestId = 0;

  function setMeter(level, score, text, scoreText) {
    meter.hidden = false;
    meter.dataset.level = level;
    meter.dataset.score = score;
    label.textContent = text;
    scoreEl.textContent = scoreText || "";
  }

  function updateSubmit() {
    var matches = pw2.value !== "" && pw1.value === pw2.value;
    var ready = acceptable && matches;
    submit.disabled = !ready;
    if (ready) {
      hint.hidden = true;
    } else {
      hint.hidden = false;
      hint.textContent = !acceptable
        ? "Choose a stronger password to continue."
        : "Confirm your password to continue.";
    }
  }

  function updateMatch() {
    if (!pw2.value) {
      matchEl.textContent = "";
      matchEl.className = "match-status";
    } else if (pw1.value === pw2.value) {
      matchEl.textContent = "Passwords match";
      matchEl.className = "match-status match-status--ok";
    } else {
      matchEl.textContent = "Passwords do not match yet";
      matchEl.className = "match-status match-status--bad";
    }
    updateSubmit();
  }

  function check() {
    var value = pw1.value;
    var id = ++requestId;
    if (!value) {
      acceptable = false;
      meter.hidden = true;
      updateSubmit();
      return;
    }
    var body = new URLSearchParams();
    body.append("password", value);

    fetch(url, {
      method: "POST",
      headers: { "X-CSRFToken": csrf, "Content-Type": "application/x-www-form-urlencoded" },
      body: body,
      credentials: "same-origin",
      cache: "no-store",
    })
      .then(function (res) {
        return res.json().then(function (data) { return { ok: res.ok, data: data }; });
      })
      .then(function (r) {
        if (id !== requestId) return; // a newer keystroke has already been sent
        if (!r.ok) {
          acceptable = false;
          setMeter("error", 0, r.data.error || "Couldn't check password strength.");
        } else {
          var d = r.data;
          acceptable = d.acceptable;
          var status = d.acceptable ? " — meets the requirement" : " — needs " + d.min_score + "/" + d.max_score;
          // Keep the package's rating text, but don't show green until the
          // password actually satisfies the policy (e.g. 4/5 "Strong" < 5/5).
          var color = !d.acceptable && d.level === "strong" ? "moderate" : d.level;
          setMeter(color, d.score, d.rating, d.score + "/" + d.max_score + status);
        }
        updateSubmit();
      })
      .catch(function () {
        if (id !== requestId) return;
        acceptable = false;
        setMeter("error", 0, "Couldn't reach the server. Check your connection.");
        updateSubmit();
      });
  }

  pw1.addEventListener("input", function () {
    acceptable = false;
    updateSubmit();
    clearTimeout(timer);
    timer = setTimeout(check, DEBOUNCE_MS);
    if (pw2.value) updateMatch();
  });
  pw2.addEventListener("input", updateMatch);

  updateSubmit();
})();
