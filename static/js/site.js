// Ponašanje stranice (učitava se kao poseban fajl, da CSP ne bi morao da dozvoli inline skripte)
(function () {
  // Koračnik za količinu: dugmad [data-step] menjaju susedno polje
  document.querySelectorAll("[data-stepper]").forEach(function (box) {
    var input = box.querySelector("input");
    box.querySelectorAll("[data-step]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var min = parseInt(input.min || "1", 10), max = parseInt(input.max || "999", 10);
        var v = (parseInt(input.value, 10) || min) + parseInt(btn.dataset.step, 10);
        input.value = Math.max(min, Math.min(max, v));
        input.dispatchEvent(new Event("change", { bubbles: true }));
      });
    });
  });
  // Sortiranje se primenjuje odmah
  document.querySelectorAll("[data-autosubmit]").forEach(function (el) {
    el.addEventListener("change", function () { el.form.submit(); });
  });
  // Poruke: zatvaranje i automatsko sklanjanje
  document.querySelectorAll(".toast").forEach(function (t) {
    var close = function () { t.classList.add("is-hiding"); setTimeout(function () { t.remove(); }, 250); };
    t.querySelector(".toast-close").addEventListener("click", close);
    if (!t.classList.contains("error")) setTimeout(close, 6000);
  });
})();
