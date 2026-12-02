// общее для страниц Альтрона: меню, запросы, безопасный текст, язык (ru/en/uz), темы, прозрачность, живая перезагрузка
const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const J = (u, o) => fetch(u, o).then(r => r.json());
const POST = (u, b) => J(u, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(b || {})});
const LS = {get: k => { try { return localStorage.getItem(k); } catch (e) { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch (e) {} }};
const LANG = LS.get('altron.lang') || 'ru';
const when = t => t ? new Date(t * 1000).toLocaleString(LANG === 'ru' ? 'ru-RU' : LANG === 'uz' ? 'uz-UZ' : 'en-US') : '—';

// ---- словарь интерфейса (точное совпадение текста узла → перевод). Новые строки добавляйте сюда.
const I18N = {
  en: {'Меню':'Menu','Память':'Memory','Логи':'Logs','Задачи':'Tasks','Агенты':'Agents','Настройки':'Settings','Чат':'Chat','Расход':'Usage','Версии':'Versions',
    'Портфель':'Portfolio','Плагины':'Plugins','Модели':'Models','Граф':'Graph','Холст':'Canvas','Помощь':'Help','Камера':'Camera','Лицо':'Face','Дизайн':'Design','Страницы':'Live pages','Календарь':'Calendar',
    'Альтрон':'Altron','Остановить речь':'Stop speech','Стоп':'Stop','Включить':'Turn on','Выключить':'Turn off','Слух (микрофон)':'Hearing (microphone)','Умный режим':'Smart mode','Клавиатура':'Keyboard',
    'Модель для чата':'Chat model','Тема':'Theme','Язык':'Language','Озвучка':'Voice','тёмная':'dark','красная (HUD)':'red (HUD)','Настройки интерфейса':'Interface settings',
    'работает':'running','не запущен':'stopped','слушает':'listening','выключен':'off','включён':'on','включена':'on','выключена':'off','Назад':'Back','Отправить':'Send','Обновить':'Refresh','Снимок':'Snapshot',
    'Расход токенов':'Token usage','Сегодня по моделям':'Today by model','7 дней':'7 days','Версии и откат':'Versions and rollback','Плагины и MCP':'Plugins and MCP','Мастер настройки моделей':'Model setup wizard',
    'Что умеет Альтрон':'What Altron can do','Рабочий стол':'Desktop','Граф памяти':'Memory graph','Доска':'Board','Доска-холст':'Canvas board','Живые страницы':'Live pages','Расход токенов и запросов':'Tokens and requests'},
  uz: {'Меню':'Menyu','Память':'Xotira','Логи':'Jurnal','Задачи':'Vazifalar','Агенты':'Agentlar','Настройки':'Sozlamalar','Чат':'Chat','Расход':'Sarf','Версии':'Versiyalar',
    'Портфель':'Portfel','Плагины':'Plaginlar','Модели':'Modellar','Граф':'Graf','Холст':'Tuval','Помощь':'Yordam','Камера':'Kamera','Лицо':'Yuz','Дизайн':'Dizayn','Страницы':'Sahifalar','Календарь':'Kalendar',
    'Альтрон':'Altron','Остановить речь':'Nutqni toʻxtatish','Стоп':'Toʻxtat','Включить':'Yoqish','Выключить':'Oʻchirish','Слух (микрофон)':'Eshitish (mikrofon)','Умный режим':'Aqlli rejim','Клавиатура':'Klaviatura',
    'Модель для чата':'Chat modeli','Тема':'Mavzu','Язык':'Til','Озвучка':'Ovoz','тёмная':'qorongʻi','красная (HUD)':'qizil (HUD)','Настройки интерфейса':'Interfeys sozlamalari',
    'работает':'ishlayapti','не запущен':'ishga tushmagan','слушает':'tinglayapti','выключен':'oʻchiq','включён':'yoqilgan','включена':'yoqilgan','выключена':'oʻchiq','Назад':'Orqaga','Отправить':'Yuborish','Обновить':'Yangilash','Снимок':'Surat',
    'Расход токенов':'Token sarfi','Сегодня по моделям':'Bugun modellar boʻyicha','7 дней':'7 kun','Версии и откат':'Versiyalar va qaytarish','Плагины и MCP':'Plaginlar va MCP','Мастер настройки моделей':'Modellarni sozlash ustasi',
    'Что умеет Альтрон':'Altron nimalarga qodir','Рабочий стол':'Ish stoli','Граф памяти':'Xotira grafi','Доска':'Doska','Доска-холст':'Tuval doskasi','Живые страницы':'Jonli sahifalar','Расход токенов и запросов':'Token va soʻrovlar'},
};
function tr(s) { const d = I18N[LANG]; return (d && d[String(s).trim()]) || s; }
function i18nWalk(root) {
  if (LANG === 'ru') return;
  const d = I18N[LANG], w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let n; (n = w.nextNode());) { const k = n.nodeValue.trim(); if (k && d[k]) n.nodeValue = n.nodeValue.replace(k, d[k]); }
  root.querySelectorAll && root.querySelectorAll('[placeholder],[title]').forEach(e => ['placeholder', 'title'].forEach(a => { const k = (e.getAttribute(a) || '').trim(); if (d[k]) e.setAttribute(a, d[k]); }));
}
document.documentElement.lang = LANG;

// ---- темы: набор переменных поверх pages.css
const THEMES = {
  dark: {}, red: {'--bg': '#120506', '--panel': '#1c0a0c', '--red': '#ff3b3b'},
  light: {'--bg': '#f4f4f6', '--panel': '#ffffff', '--line': 'rgba(0,0,0,.1)', '--line2': 'rgba(0,0,0,.18)', '--tx': '#17171a', '--mut': '#6a6a72', '--red': '#d62d33'},
  blue: {'--bg': '#06101c', '--panel': '#0d1b2c', '--red': '#3b9bff'}, green: {'--bg': '#06130c', '--panel': '#0d2016', '--red': '#35c978'},
};
(function () {
  const th = LS.get('altron.theme') || 'dark', v = Object.assign({}, THEMES[th] || {});
  const ac = LS.get('altron.accent'); if (ac && /^#[0-9a-f]{6}$/i.test(ac)) v['--red'] = ac;
  const st = document.documentElement.style; Object.keys(v).forEach(k => st.setProperty(k, v[k]));
  if (th === 'light') st.colorScheme = 'light';
  const css = LS.get('altron.css'); if (css) { const s = document.createElement('style'); s.textContent = css.slice(0, 8000); document.head.appendChild(s); }
  const op = parseFloat(LS.get('altron.opacity') || '1'); if (op > 0.3 && op < 1) st.opacity = op;
  const sz = parseFloat(LS.get('altron.scale') || '1'); if (sz > 0.7 && sz < 1.6) st.zoom = sz;
})();

// ---- осведомлённость: выключена → страницы с историей (логи, память, задачи) скрывают содержимое
const AWARE = LS.get('altron.aware') !== '0';
const HIST = ['logs.html', 'memory.html', 'tasks.html', 'graph.html'];

(function () {
  const pages = [['hub.html','Меню'],['memory.html','Память'],['graph.html','Граф'],['logs.html','Логи'],['tasks.html','Задачи'],['agents.html','Агенты'],['usage.html','Расход'],['mission.html','Календарь'],['help.html','Помощь'],['settings.html','Настройки']];
  const cur = location.pathname.split('/').pop() || 'hub.html';
  const brand = LS.get('altron.name') || '';
  const n = document.createElement('nav'); n.className = 'top';
  n.innerHTML = (brand ? `<b style="margin-right:6px">${esc(brand)}</b>` : '') + pages.map(([h, x]) => `<a href="${h}" class="${h === cur ? 'on' : ''}">${x}</a>`).join('') + `<a href="http://${location.hostname}:7777/" style="margin-left:auto">Чат</a>`;
  const go = () => {
    const w = document.querySelector('.wrap'); if (w) w.prepend(n);
    if (!AWARE && HIST.includes(cur) && w) { [...w.children].forEach(c => { if (c !== n && c.tagName !== 'H1') c.style.display = 'none'; });
      const m = document.createElement('div'); m.className = 'card mut'; m.textContent = 'История скрыта: осведомлённость выключена (Настройки → «Осведомлённость»).'; w.appendChild(m); }
    if (brand) document.title = document.title.replace(/Альтрон/g, brand);
    i18nWalk(document.body);
    if (LANG !== 'ru') new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(x => x.nodeType === 1 && i18nWalk(x)))).observe(document.body, {childList: true, subtree: true});
  };
  document.readyState === 'loading' ? document.addEventListener('DOMContentLoaded', go) : go();
})();

// ---- живая перезагрузка: WebSocket /ws на ui_pages (7778) — файл в ui/ изменился → страница обновляется
(function () {
  if (location.port !== '7778' || LS.get('altron.livereload') === '0') return;
  let ws; const open = () => { try { ws = new WebSocket(`ws://${location.host}/ws`); ws.onmessage = e => { if (e.data === 'reload') location.reload(); }; ws.onclose = () => setTimeout(open, 4000); } catch (e) {} };
  open();
})();

// ---- спросить Альтрона из любой страницы (поток /api/send): onDelta(полный текст) → итоговый текст
async function askAltron(text, onDelta, opts) {
  opts = opts || {}; let raw = '';
  const r = await fetch('/api/send', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({text, chat_id: opts.chat_id || null, speak: false, model: opts.model || LS.get('altron.model') || 'auto'})});
  const rd = r.body.getReader(), dec = new TextDecoder(); let buf = '';
  for (;;) { const {value, done} = await rd.read(); if (done) break; buf += dec.decode(value, {stream: true}); let i;
    while ((i = buf.indexOf('\n\n')) >= 0) { const line = buf.slice(0, i); buf = buf.slice(i + 2);
      if (!line.startsWith('data: ')) continue; let ev; try { ev = JSON.parse(line.slice(6)); } catch (e) { continue; }
      if (ev.delta) { raw += ev.delta; onDelta && onDelta(raw); } if (ev.chat_id && opts.onChat) opts.onChat(ev.chat_id); } }
  return raw;
}
