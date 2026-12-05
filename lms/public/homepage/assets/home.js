// Mobile menu and the hero stage. No dependencies, works under a strict CSP.
(function () {
  var menu = document.querySelector(".menu");
  var nav = document.getElementById("nav");
  if (menu && nav) {
    var setOpen = function (open) {
      nav.classList.toggle("open", open);
      menu.setAttribute("aria-expanded", String(open));
    };
    menu.addEventListener("click", function () { setOpen(!nav.classList.contains("open")); });
    nav.addEventListener("click", function (e) { if (e.target.tagName === "A") setOpen(false); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") setOpen(false); });
  }

  var stage = document.querySelector("[data-stage]");
  if (!stage) return;
  var slides = stage.querySelectorAll(".slide");
  var dots = stage.querySelectorAll(".dot");
  var pause = stage.querySelector(".pause");
  if (slides.length < 2) return;
  var current = 0;
  var timer = null;
  var paused = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function show(i) {
    current = (i + slides.length) % slides.length;
    slides.forEach(function (s, n) { s.classList.toggle("on", n === current); });
    dots.forEach(function (d, n) { d.classList.toggle("on", n === current); });
  }
  function run() {
    clearInterval(timer);
    if (!paused) timer = setInterval(function () { show(current + 1); }, 6000);
    pause.textContent = paused ? "Play" : "Pause";
  }
  dots.forEach(function (d, n) { d.addEventListener("click", function () { show(n); run(); }); });
  pause.addEventListener("click", function () { paused = !paused; run(); });
  stage.addEventListener("mouseenter", function () { clearInterval(timer); });
  stage.addEventListener("mouseleave", run);
  run();
})();
