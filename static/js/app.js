(function () {
  "use strict";

  if (window.lucide) window.lucide.createIcons();

  // Show / hide password buttons.
  document.querySelectorAll("[data-toggle-for]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var input = document.getElementById(btn.dataset.toggleFor);
      var show = input.type === "password";
      input.type = show ? "text" : "password";
      btn.setAttribute("aria-label", show ? "Hide password" : "Show password");
      btn.innerHTML = '<i data-lucide="' + (show ? "eye-off" : "eye") + '"></i>';
      if (window.lucide) window.lucide.createIcons();
    });
  });

  // Mobile sidebar.
  var sidebar = document.getElementById("sidebar");
  var backdrop = document.getElementById("sidebar-backdrop");
  function setSidebar(open) {
    if (!sidebar) return;
    sidebar.classList.toggle("is-open", open);
    if (backdrop) backdrop.hidden = !open;
  }
  document.querySelectorAll("[data-sidebar-toggle]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      setSidebar(!sidebar.classList.contains("is-open"));
    });
  });
  if (backdrop) backdrop.addEventListener("click", function () { setSidebar(false); });

  // Profile menu.
  var menuBtn = document.getElementById("profile-button");
  var menu = document.getElementById("profile-menu");
  if (menuBtn && menu) {
    menuBtn.addEventListener("click", function (e) {
      e.stopPropagation();
      var open = menu.hidden;
      menu.hidden = !open;
      menuBtn.setAttribute("aria-expanded", String(open));
    });
    document.addEventListener("click", function (e) {
      if (!menu.contains(e.target)) {
        menu.hidden = true;
        menuBtn.setAttribute("aria-expanded", "false");
      }
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") {
        menu.hidden = true;
        setSidebar(false);
      }
    });
  }

  // Class filter applies as soon as it changes.
  document.querySelectorAll("[data-autosubmit]").forEach(function (el) {
    el.addEventListener("change", function () { el.form.submit(); });
  });
})();
