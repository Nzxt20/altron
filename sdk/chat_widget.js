/* Встраиваемый чат-виджет Альтрона (текст + голос браузера). Одна строка на сайте:
 *   <script src="chat_widget.js" data-endpoint="https://ВАШ-ТУННЕЛЬ" data-token="САЙТОВЫЙ_КЛЮЧ" data-title="Помощник"></script>
 * Говорит с OpenAI-совместимым шлюзом core/gateway.py: POST {endpoint}/v1/chat/completions (Bearer-ключ, X-Session-Id).
 * ВАЖНО: ключ в публичной странице виден всем. Не кладите сюда главный config/gateway.key — нужен отдельный ограниченный
 * «сайтовый» ключ + CORS + лимит запросов на стороне шлюза (gateway.py сейчас этого не умеет, см. отчёт). Голос: Web Speech API
 * (Chrome/Safari), без внешних сервисов. Код свой, зависимостей нет. */
(function () {
  var s = document.currentScript || {};
  var d = (s.dataset || {});
  var endpoint = (d.endpoint || "").replace(/\/$/, "");
  var token = d.token || "";
  var title = d.title || "Помощник";
  var sid = "w" + Math.random().toString(36).slice(2, 10);
  var hist = [];
  var voice = false;

  function el(tag, css, text) {
    var e = document.createElement(tag);
    if (css) e.style.cssText = css;
    if (text) e.textContent = text;
    return e;
  }
  var box = el("div", "position:fixed;right:16px;bottom:16px;width:320px;max-width:calc(100vw - 32px);z-index:99999;font:14px system-ui,sans-serif;");
  var head = el("button", "width:100%;padding:10px 14px;border:0;border-radius:12px;background:#1f6feb;color:#fff;cursor:pointer;text-align:left;", "💬 " + title);
  var panel = el("div", "display:none;margin-bottom:8px;background:#fff;color:#111;border:1px solid #ddd;border-radius:12px;box-shadow:0 6px 24px rgba(0,0,0,.18);overflow:hidden;");
  var log = el("div", "height:260px;overflow:auto;padding:10px;");
  var row = el("div", "display:flex;gap:6px;padding:8px;border-top:1px solid #eee;");
  var inp = el("input", "flex:1;padding:8px;border:1px solid #ccc;border-radius:8px;font:inherit;");
  inp.placeholder = "Напишите вопрос";
  var mic = el("button", "padding:8px;border:0;border-radius:8px;background:#eee;cursor:pointer;", "🎤");
  var send = el("button", "padding:8px 12px;border:0;border-radius:8px;background:#1f6feb;color:#fff;cursor:pointer;", "OK");
  row.append(inp, mic, send);
  panel.append(log, row);
  box.append(panel, head);

  function add(who, text) {
    var m = el("div", "margin:6px 0;white-space:pre-wrap;" + (who === "me" ? "text-align:right;color:#1f6feb;" : ""));
    m.textContent = text;
    log.append(m);
    log.scrollTop = log.scrollHeight;
  }
  function say(text) {
    if (!voice || !window.speechSynthesis) return;
    var u = new SpeechSynthesisUtterance(text);
    u.lang = "ru-RU";
    speechSynthesis.speak(u);
  }
  function ask() {
    var text = inp.value.trim();
    if (!text || !endpoint) { if (!endpoint) add("bot", "Виджет не настроен: нет data-endpoint."); return; }
    inp.value = "";
    add("me", text);
    hist.push({ role: "user", content: text });
    fetch(endpoint + "/v1/chat/completions", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Authorization": "Bearer " + token, "X-Session-Id": sid },
      body: JSON.stringify({ messages: hist.slice(-12), stream: false, user: sid })
    }).then(function (r) {
      if (!r.ok) throw new Error(r.status);
      return r.json();
    }).then(function (j) {
      var a = (j.choices && j.choices[0] && j.choices[0].message && j.choices[0].message.content) || "…";
      hist.push({ role: "assistant", content: a });
      add("bot", a);
      say(a);
    }).catch(function () { add("bot", "Сервис сейчас недоступен."); });
  }
  mic.onclick = function () {
    var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) { add("bot", "Голосовой ввод не поддерживается этим браузером."); return; }
    var r = new SR();
    r.lang = "ru-RU";
    voice = true;
    r.onresult = function (e) { inp.value = e.results[0][0].transcript; ask(); };
    r.start();
  };
  send.onclick = ask;
  inp.onkeydown = function (e) { if (e.key === "Enter") ask(); };
  head.onclick = function () { panel.style.display = panel.style.display === "none" ? "block" : "none"; };
  document.body.append(box);
})();
