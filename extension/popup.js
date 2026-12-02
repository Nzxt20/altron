const out = document.getElementById("out");
async function go(selOnly) {
  out.textContent = "думаю…";
  try {
    const g = await grabActive();
    if (selOnly && !g.selection) { out.textContent = "Ничего не выделено."; return; }
    out.textContent = await sendToAltron(buildPrompt(g, document.getElementById("t").value.trim(), selOnly));
  } catch (e) { out.textContent = "Не вышло: " + e.message + ". Альтрон запущен?"; }
}
document.getElementById("p").onclick = () => go(false);
document.getElementById("s").onclick = () => go(true);
