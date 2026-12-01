// Shared light/dark switch for the backlog boards. Loaded in <head> so the saved theme applies before paint.
(() => {
  const root = document.documentElement;
  const KEY = "backlog-theme";
  try {
    const saved = localStorage.getItem(KEY);
    if (saved) root.dataset.theme = saved;
  } catch {}
  const current = () => root.dataset.theme
    || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  const label = button => button.setAttribute("aria-checked", current() === "dark");
  document.addEventListener("DOMContentLoaded", () => {
    const button = document.getElementById("theme");
    label(button);
    button.addEventListener("click", () => {
      root.dataset.theme = current() === "dark" ? "light" : "dark";
      try { localStorage.setItem(KEY, root.dataset.theme); } catch {}
      label(button);
    });
  });
})();
