// Доп. возможности мини-окна: прозрачность и размер (ползунки), вложения (/api/upload), режимы чата (простой / по заметке / по коллекции),
// карточки ```altron``` (ui/cards.js). Подключается одной строкой в mini.html; без него мини-чат работает как раньше.
(function(){
  const LSg = k => { try { return localStorage.getItem(k); } catch (e) { return null; } }, LSs = (k, v) => { try { localStorage.setItem(k, v); } catch (e) {} };
  const f = document.getElementById('f'), log = document.getElementById('log'); if (!f || !log) return;
  const bar = document.createElement('div');
  bar.style.cssText = 'display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding:0 14px 6px;font-size:11.5px;color:#8b8b91';
  bar.innerHTML = '<button type="button" id="xa" title="Прикрепить файл или фото" style="font-size:15px;padding:0 6px">📎</button><input type="file" id="xf" multiple hidden>' +
    '<select id="xm" title="Режим чата" style="background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.09);border-radius:14px;color:#8b8b91;padding:2px 8px;font:inherit"><option value="s">простой</option><option value="n">по заметке</option><option value="c">по коллекции</option></select>' +
    '<input id="xn" placeholder="название" hidden style="width:110px;background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.09);border-radius:14px;color:#ececec;padding:2px 8px;font:inherit">' +
    '<label title="Прозрачность окна">◐ <input type="range" id="xo" min="40" max="100" style="width:64px;vertical-align:middle"></label>' +
    '<label title="Размер интерфейса">A <input type="range" id="xs" min="80" max="140" style="width:64px;vertical-align:middle"></label>';
  f.parentNode.insertBefore(bar, f);
  const $ = id => document.getElementById(id), root = document.documentElement;
  const apply = () => { const o = (+LSg('altron.mini.opacity') || 100) / 100, s = (+LSg('altron.mini.scale') || 100) / 100; root.style.opacity = o; root.style.zoom = s; $('xo').value = o * 100; $('xs').value = s * 100; };
  $('xo').oninput = e => { LSs('altron.mini.opacity', e.target.value); apply(); }; $('xs').onchange = e => { LSs('altron.mini.scale', e.target.value); apply(); }; apply();
  $('xm').value = LSg('altron.mini.mode') || 's'; $('xn').value = LSg('altron.mini.name') || '';
  const showName = () => { $('xn').hidden = $('xm').value === 's'; LSs('altron.mini.mode', $('xm').value); }; $('xm').onchange = showName; showName();
  $('xn').onchange = () => LSs('altron.mini.name', $('xn').value);
  $('xa').onclick = () => $('xf').click();
  $('xf').onchange = async () => {
    for (const file of $('xf').files) {
      const d = document.createElement('div'); d.className = 'u'; d.textContent = '📎 ' + file.name; log.append(d);
      const a = document.createElement('div'); a.className = 'a'; a.textContent = 'изучаю…'; log.append(a); log.scrollTop = log.scrollHeight;
      try { const fd = new FormData(); fd.append('file', file, file.name); const r = await (await fetch('/api/upload', {method: 'POST', body: fd})).json(); a.textContent = r.reply || r.text || 'готово'; }
      catch (e) { a.textContent = 'не получилось загрузить'; a.classList.add('err'); }
    }
    $('xf').value = '';
  };
  // карточки
  const cs = document.createElement('script'); cs.src = '/ui/cards.js'; document.head.append(cs);
  const orig = window.ask;
  if (typeof orig === 'function') window.ask = async function (text) {
    const m = $('xm').value, nm = $('xn').value.trim(); let t = text;
    if (m !== 's' && nm && !/^(очисти|почисти)/i.test(text) && !/^по (заметке|коллекции) «/i.test(text)) t = (m === 'n' ? 'по заметке «' : 'по коллекции «') + nm + '»: ' + text;
    const n0 = log.querySelectorAll('.a').length; const r = await orig(t);
    const last = [...log.querySelectorAll('.a')].pop();
    if (last && log.querySelectorAll('.a').length > n0 && /```altron/.test(last.textContent) && window.AltronCards) { window.AltronCards.onSay = s => window.ask(s);   // nb #133: сначала текст, потом карточки (mount+textContent стирал карточки)
      const mdl = last.querySelector('.mdl'); if (mdl) mdl.remove(); const cr = window.AltronCards.extract(last.textContent);
      last.textContent = cr.text; cr.specs.forEach(sp => last.appendChild(window.AltronCards.render(sp))); if (mdl) last.append(mdl); }
    return r;
  };
})();
