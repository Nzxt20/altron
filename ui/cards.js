// Altron cards: рендер богатых ответов. Подключение одной строкой: <script src="/ui/cards.js"></script>
// Формат: JSON-блок в тексте ответа вида  ```altron {"type":"card","title":"…","text":"…"} ```  (или массив таких).
//  {type:"card", title, text, items:[{k,v}], link}   {type:"buttons", items:[{label, say}]}   {type:"chart", kind:"bar"|"line", title, data:[{x,y}]}
// API: AltronCards.render(spec) -> HTMLElement;  AltronCards.extract(text) -> {text, specs};  AltronCards.mount(el, text) — убрать блоки и дорисовать карточки.
// Кнопки вызывают AltronCards.onSay(say) (по умолчанию — fetch /api/send с этим текстом, ответ не показывается; переопределите под чат).
(function(){
  const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const css = 'border:1px solid rgba(255,255,255,.12);background:#141416;border-radius:14px;padding:12px 14px;margin:8px 0;color:#ececec';
  function chart(s){
    const d = (s.data || []).map(p => ({x: String(p.x), y: +p.y || 0})); if (!d.length) return '';
    const W = 360, H = 150, P = 22, mx = Math.max(...d.map(p => p.y), 1), bw = (W - 2*P) / d.length;
    let g = '';
    if (s.kind === 'line') {
      const pts = d.map((p, i) => `${P + i*(W-2*P)/Math.max(d.length-1,1)},${H-P-(p.y/mx)*(H-2*P)}`).join(' ');
      g = `<polyline points="${pts}" fill="none" stroke="#e5484d" stroke-width="2"/>` + pts.split(' ').map(q => `<circle cx="${q.split(',')[0]}" cy="${q.split(',')[1]}" r="3" fill="#e5484d"/>`).join('');
    } else g = d.map((p, i) => { const h = (p.y/mx)*(H-2*P); return `<rect x="${P+i*bw+2}" y="${H-P-h}" width="${bw-4}" height="${h}" rx="3" fill="#e5484d"><title>${esc(p.x)}: ${p.y}</title></rect>`; }).join('');
    const lab = d.map((p, i) => `<text x="${P+i*bw+bw/2}" y="${H-6}" font-size="9" fill="#8b8b91" text-anchor="middle">${esc(p.x.slice(0,8))}</text>`).join('');
    return `<svg viewBox="0 0 ${W} ${H}" width="100%">${g}${lab}</svg>`;
  }
  function render(s){
    const el = document.createElement('div'); el.style.cssText = css; el.className = 'altron-card';
    if (s.type === 'buttons') {
      el.innerHTML = (s.items || []).map((b, i) => `<button data-i="${i}" style="margin:3px;padding:7px 12px;border-radius:9px;border:1px solid rgba(255,255,255,.2);background:#1b1b1e;color:#ececec;cursor:pointer;font:inherit">${esc(b.label)}</button>`).join('');
      el.querySelectorAll('button').forEach(b => b.onclick = () => AltronCards.onSay(s.items[b.dataset.i].say || s.items[b.dataset.i].label));
    } else if (s.type === 'chart') {
      el.innerHTML = (s.title ? `<b>${esc(s.title)}</b>` : '') + chart(s);
    } else {
      el.innerHTML = (s.title ? `<b>${esc(s.title)}</b>` : '') + (s.text ? `<div style="color:#b9b9bf;margin-top:4px">${esc(s.text)}</div>` : '') +
        (s.items || []).map(i => `<div style="display:flex;justify-content:space-between;gap:10px;padding:3px 0;border-top:1px solid rgba(255,255,255,.06)"><span style="color:#8b8b91">${esc(i.k)}</span><span>${esc(i.v)}</span></div>`).join('') +
        (s.link && /^https?:\/\//.test(s.link) ? `<a href="${esc(s.link)}" target="_blank" rel="noopener" style="color:#ff6b6b">Открыть</a>` : '');
    }
    return el;
  }
  function extract(text){
    const specs = [];
    const out = String(text).replace(/```altron\s*([\s\S]*?)```/g, (_, j) => { try { const v = JSON.parse(j); (Array.isArray(v) ? v : [v]).forEach(x => specs.push(x)); } catch (e) {} return ''; });
    return {text: out.trim(), specs};
  }
  function mount(el, text){ const r = extract(text); r.specs.forEach(s => el.appendChild(render(s))); return r.text; }
  window.AltronCards = {render, extract, mount, onSay: say => fetch('/api/send', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({text: say})})};
})();
