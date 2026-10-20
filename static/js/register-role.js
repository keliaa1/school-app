/*
 * Signup form: show only the fields that belong to the chosen role.
 * Without JavaScript every section stays visible; the server decides which
 * fields are required for each role either way.
 */
(function () {
  "use strict";

  var form = document.getElementById("register-form");
  if (!form) return;

  var radios = form.querySelectorAll("input[name=role]");
  var sections = form.querySelectorAll("[data-role-section]");

  function update() {
    var checked = form.querySelector("input[name=role]:checked");
    var role = checked ? checked.value : "";
    sections.forEach(function (section) {
      section.hidden = role !== "" && section.dataset.roleSection !== role;
    });
  }

  radios.forEach(function (r) { r.addEventListener("change", update); });
  update();
})();
