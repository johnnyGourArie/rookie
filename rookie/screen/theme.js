// Light or dark, before anything is drawn. It follows the computer until someone presses the button.
"use strict";
{
  const dark = matchMedia("(prefers-color-scheme: dark)");
  const saved = () => { try { return localStorage.getItem("theme"); } catch { return null; } };
  const apply = () => { document.documentElement.dataset.theme = saved() || (dark.matches ? "dark" : "light"); };
  dark.addEventListener("change", apply);
  apply();
}
