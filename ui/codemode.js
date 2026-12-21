/* 04.12 Режим «Код» для чата Альтрона: переключатель Чат|Код, дерево чатов (закреп, недавние, проекты, архив),
   дочерние чаты (сводка родителя → свой агент → итог родителю), план сверху, шаги агента и итог в ответе.
   Подключается после основного скрипта ui/index.html и переопределяет renderProjects/openChat/newChat/send/md. */
(() => {
const CM = window.CM = {mode: localStorage.getItem('altron_cmode') === 'code' ? 'code' : 'chat', meta: null, running: false,
  shutKids: new Set(JSON.parse(localStorage.getItem('altron_shutkids') || '[]')),
  shutSec: new Set(JSON.parse(localStorage.getItem('altron_shutsec') || '["arch"]'))};
window.curMode = () => CM.mode;
const saveSets = () => { localStorage.setItem('altron_shutkids', JSON.stringify([...CM.shutKids])); localStorage.setItem('altron_shutsec', JSON.stringify([...CM.shutSec])); };
const h = (tag, cls, html) => { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; };
const escA = s => esc(String(s ?? '')).replace(/"/g, '&quot;');
const toast = t => { const d = h('div', 'cm-toast'); d.textContent = t; document.body.append(d); setTimeout(() => d.remove(), 2600); };
const meta = (id, body) => api(`/api/chats/${id}/meta`, body);
const ICO = {fork: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="6" cy="5" r="2"/><circle cx="6" cy="19" r="2"/><circle cx="18" cy="12" r="2"/><path d="M6 7v10M6 12h4a6 6 0 0 0 6-0"/></svg>'};

// ---------- верхняя панель: Чат | Код, «Дочерний чат» ----------
const seg = h('div', 'seg', '<button data-m="chat" title="Обычный чат">Чат</button><button data-m="code" title="Режим Код: проект, план, терминал и шаги агента">Код</button>');
$('#ttl').before(seg);
const fork = h('button', 'tbtn', ICO.fork + '<span class="lbl">Дочерний чат</span>'); fork.id = 'forkBtn';
fork.title = 'Открыть дочерний чат: он увидит сводку этого чата, сделает задачу сам и вернёт итог сюда';
$('#termBtn').before(fork);
$$('.top .tbtn').forEach(b => [...b.childNodes].forEach(n => { if (n.nodeType === 3 && n.textContent.trim()){ const s = h('span', 'lbl'); s.textContent = n.textContent; n.replaceWith(s); } }));
function setCMode(m, save){
  CM.mode = m; localStorage.setItem('altron_cmode', m); document.body.classList.toggle('code', m === 'code');
  seg.querySelectorAll('button').forEach(b => b.classList.toggle('on', b.dataset.m === m));
  if (save && chatId) meta(chatId, {mode: m}).then(() => loadChats());
  if (m === 'code' && !term.on && innerWidth > 860 && save) {}   // терминал не навязываем — кнопка рядом
  renderHead();
}
seg.onclick = e => { const m = e.target.dataset.m; if (m && m !== CM.mode) setCMode(m, true); };

// ---------- markdown: чек-лист плана и «Итог:» ----------
const md0 = md;
md = src => md0(src)
  .replace(/<li>\[([ xX✓])\]\s*/g, (_, x) => x === ' ' ? '<li class="task"><span class="ck"></span>' : '<li class="task ok"><span class="ck ok"></span>')
  .replace(/<p>(?:<b>)?Итог(?:<\/b>)?\s*[:：]\s*(?:<\/b>)?([\s\S]*?)<\/p>/g, '<div class="cm-sum"><b>ИТОГ</b>$1</div>');
function planOf(raw){
  const items = []; (raw || '').split('\n').forEach(l => { const m = l.match(/^\s*(?:[-*•]|\d+[.)])\s+\[([ xX✓])\]\s+(.*)/); if (m) items.push({ok: m[1] !== ' ', t: m[2]}); });
  return items;
}
function foldTerms(root){ root.querySelectorAll('pre.term').forEach(p => { if (p.dataset.f) return; p.dataset.f = 1;
  const n = (p.querySelector('code').textContent.match(/^\$ /gm) || []).length; const tb = p.querySelector('.tb');
  if (n) tb.textContent = `● ● ● Терминал · ${n} ${n === 1 ? 'команда' : n < 5 ? 'команды' : 'команд'}`;
  tb.onclick = () => p.classList.toggle('fold'); }); }

// ---------- шапка чата в режиме Код ----------
const head = h('div'); head.id = 'cmHead'; $('#scroll').before(head);
function renderHead(){
  head.innerHTML = '';
  const c = CM.meta; if (!c || $('#scroll').hidden) return;
  const code = CM.mode === 'code', kids = c.children || [], par = c.parent;
  if (par){
    const b = h('div', 'cm-banner', `${ICO.fork.replace('<svg', '<svg width="15" height="15"')}<span class="grow">Дочерний чат из <a data-a="par">«${esc(c.parentTitle || 'родителя')}»</a> — видит его сводку, итог вернёт туда.</span><button class="btn" data-a="rep">Вернуть итог в родителя</button>`);
    b.onclick = async e => { const a = e.target.dataset.a;
      if (a === 'par') openChat(par);
      if (a === 'rep'){ const r = await api(`/api/chats/${c.id}/report`, {}); if (r.error) return toast(r.error); toast('Итог отправлен в родительский чат'); openChat(r.parent); } };
    head.append(b);
  }
  if (code){
    const p = projOf(c.project || curProj), bar = h('div', 'cm-bar');
    const crumbs = folderCrumbs(c.folder || FD.projects[c.project || 'general']).concat(p && p.id !== 'general' ? [p.name] : []);
    bar.innerHTML = `<span class="cm-pill code">&lt;/&gt; Код</span>` + (crumbs.length ? `<span class="cm-pill" title="Где лежит чат">🗂 ${esc(crumbs.join(' / '))}</span>` : '')
      + `<span class="cm-pill" title="${escA(p ? p.path : '')}">📁 ${esc(p && p.id !== 'general' ? p.path.replace(/^\/Users\/[^/]+/, '~') : 'без папки проекта')}</span>`
      + `<span class="cm-pill link" data-a="term">▸ терминал</span>` + (CM.running ? '<span class="cm-pill"><i class="dot run"></i>работает…</span>' : '');
    bar.onclick = e => { if (e.target.dataset.a === 'term') termShow(!term.on); };
    head.append(bar);
    const last = [...c.messages].reverse().find(m => m.role === 'assistant' && planOf(m.content).length);
    const plan = last ? planOf(last.content) : [];
    if (plan.length){
      const ok = plan.filter(x => x.ok).length, d = h('details', 'cm-card'); d.open = localStorage.getItem('altron_planopen') !== '0';
      d.innerHTML = `<summary>План<span class="grow"></span><span class="n">${ok}/${plan.length}</span></summary><div class="cm-prog"><i style="width:${Math.round(ok / plan.length * 100)}%"></i></div><ul class="cm-tasks"></ul>`;
      plan.forEach(x => { const li = h('li', x.ok ? 'ok' : '', `<span class="ck${x.ok ? ' ok' : ''}"></span><span></span>`); li.lastChild.innerHTML = x.t.replace(/`([^`]+)`/g, '<code>$1</code>').replace(/\*\*/g, ''); d.querySelector('ul').append(li); });
      d.ontoggle = () => localStorage.setItem('altron_planopen', d.open ? '1' : '0');
      head.append(d);
    }
  }
  if (kids.length){
    const d = h('details', 'cm-card'); d.open = true;
    d.innerHTML = `<summary>Дочерние чаты<span class="grow"></span><span class="n">${kids.length}</span></summary><div class="cm-kids"></div>`;
    kids.forEach(k => { const st = k.status || 'new', b = h('button', 'cm-kid');
      b.innerHTML = `<i class="dot ${st === 'new' ? '' : st}" style="width:8px;height:8px;border-radius:50%;flex:none;background:${st === 'new' ? '#5d5d63' : ''}"></i><span style="min-width:0"><b></b><small></small></span>`;
      b.querySelector('i').className = 'dot ' + st; b.querySelector('b').textContent = k.title;
      b.querySelector('small').textContent = st === 'new' ? 'Ещё не начал' : (st === 'reported' ? 'Итог в чате: ' : 'Итог: ') + (k.result || '…');
      b.onclick = () => openChat(k.id); d.querySelector('.cm-kids').append(b); });
    head.append(d);
  }
}
const kidDot = document.createElement('style'); kidDot.textContent = '.cm-kid .dot{width:8px;height:8px;border-radius:50%;background:#5d5d63}.cm-kid .dot.done{background:#6ee787;box-shadow:0 0 8px rgba(110,231,135,.7)}.cm-kid .dot.reported{background:#ff6a5e;box-shadow:0 0 8px rgba(255,106,94,.8)}'; document.head.append(kidDot);

async function refreshMeta(id){
  const c = await api('/api/chats/' + id); if (id !== chatId) return;
  if (c.parent){ const p = await api('/api/chats/' + c.parent).catch(() => null); c.parentTitle = p && p.title; }
  CM.meta = c; renderHead();
}

// ---------- открыть / новый чат ----------
openChat = async function(id){
  CM.newFolder = null;
  $('#input').placeholder = 'Напишите Альтрону…'; view('chat'); const c = await api('/api/chats/' + id); chatId = id; exam = null; thread.innerHTML = '';
  showThread(); $('#ttl').textContent = c.title; if (c.project && c.project !== curProj && projects.some(p => p.id === c.project)) setProj(c.project);
  if (c.mode) setCMode(c.mode);
  c.messages.forEach(m => { if (m.role === 'user') return addUser(m.content);
    const a = addAI(m.content); if (m.kind === 'child'){ a.classList.add('cm-report'); if (m.child) a.querySelector('.body').insertAdjacentHTML('beforeend', `<div class="row"><button class="btn" data-k="${escA(m.child)}">Открыть дочерний чат</button></div>`); }
    foldTerms(a); });
  thread.querySelectorAll('[data-k]').forEach(b => b.onclick = () => openChat(b.dataset.k));
  if (c.parent){ const p = await api('/api/chats/' + c.parent).catch(() => null); c.parentTitle = p && p.title; }
  CM.meta = c; renderHead(); fork.disabled = false; toBottom(); revealChat(c); loadChats();
  if (innerWidth < 860) $('#side').classList.add('hide');
};
const newChat0 = newChat;
newChat = function(){ CM.meta = null; CM.newFolder = null; newChat0(); renderHead(); fork.disabled = true; if (innerWidth < 860) $('#side').classList.add('hide'); };
$('#newChat').onclick = () => newChat();

// ---------- отправка: живые шаги агента внутри ответа ----------
const send0 = send;
send = async function(text){
  if (busy) return;
  let next = null, timer = null, box = null;
  const poll = async () => {
    try { const r = await api('/api/agent/steps?since=' + (next ?? 1e12)); if (next === null){ next = r.next; }
      else if (r.steps.length){ next = r.next; const ai = [...thread.querySelectorAll('.a')].pop();
        if (ai && !box){ box = h('details', 'cm-steps', '<summary>Шаги агента</summary><div class="log"></div>'); box.open = true; ai.querySelector('.body').before(box); }
        if (box){ const d = h('div'); d.innerHTML = md(r.steps.join('\n')); box.querySelector('.log').append(d); box.querySelector('.log').scrollTop = 1e9; toBottom(); } } } catch(e){}
    timer = setTimeout(poll, 1200); };
  await poll(); CM.running = true; renderHead();
  const was = chatId;
  try { await send0(text); } finally { clearTimeout(timer); CM.running = false; }
  if (box){ box.open = false; box.querySelector('summary').textContent = 'Шаги агента · готово'; }
  const ai = [...thread.querySelectorAll('.a')].pop(); if (ai) foldTerms(ai);
  if (!was){ CM.newFolder = null; $('#input').placeholder = 'Напишите Альтрону…'; }
  if (chatId){ fork.disabled = false; await refreshMeta(chatId); if (!was) loadChats(); }
};

// ---------- дочерний чат ----------
const dlg = h('div', 'modal', `<div class="dlg"><h3>Дочерний чат</h3>
  <div class="sub">Новый чат внутри этого. Он получит короткую сводку текущего чата, выполнит задачу сам (тот же мозг и терминал-агент), а итог вернёт сюда.</div>
  <textarea id="forkTask" placeholder="Задача, например: «проверь логи сервера и найди ошибки»"></textarea>
  <div class="row" style="justify-content:flex-end"><button class="btn" data-a="no">Отмена</button> <button class="btn" data-a="ok" style="background:var(--text);color:#111">Открыть и начать</button></div></div>`);
dlg.id = 'forkDlg'; dlg.hidden = true; document.body.append(dlg);
async function makeChild(parentId, task){
  const r = await api(`/api/chats/${parentId}/child`, {task}); if (r.error) return toast(r.error);
  await openChat(r.chat.id); setCMode(r.chat.mode || CM.mode); if (task) send(task); else $('#input').focus();
}
function forkAsk(parentId){ if (!parentId) return toast('Сначала напишите что-нибудь в этом чате');
  dlg.hidden = false; dlg.dataset.p = parentId; const t = $('#forkTask'); t.value = ''; setTimeout(() => t.focus(), 30); }
dlg.onclick = e => { const a = e.target.dataset.a; if (e.target === dlg || a === 'no') dlg.hidden = true;
  if (a === 'ok'){ dlg.hidden = true; makeChild(dlg.dataset.p, $('#forkTask').value.trim()); } };
$('#forkTask').addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey){ e.preventDefault(); dlg.querySelector('[data-a=ok]').click(); } if (e.key === 'Escape') dlg.hidden = true; });
fork.onclick = () => forkAsk(chatId);
fork.disabled = true;

// ---------- меню чата ----------
let menu = null;
function closeMenu(){ if (menu){ menu.remove(); menu = null; $$('.dots.open').forEach(d => d.classList.remove('open')); } }
addEventListener('click', e => { if (menu && e.target.isConnected && !menu.contains(e.target) && !e.target.closest('.dots')) closeMenu(); });
addEventListener('keydown', e => { if (e.key === 'Escape') closeMenu(); });
function chatMenu(btn, c){
  closeMenu(); btn.classList.add('open'); menu = h('div'); menu.id = 'cmMenu';
  menu.innerHTML = `<button data-a="pin"><span class="k">📌</span>${c.pinned ? 'Открепить' : 'Закрепить'}</button>
    <button data-a="ren"><span class="k">✎</span>Переименовать</button>
    <button data-a="kid"><span class="k">⑂</span>Дочерний чат</button>
    <button data-a="mv"><span class="k">↦</span>Переместить в…</button>
    <button data-a="mode"><span class="k">&lt;/&gt;</span>${c.mode === 'code' ? 'Сделать обычным чатом' : 'Открыть в режиме Код'}</button>
    <hr><button data-a="arc"><span class="k">🗄</span>${c.archived ? 'Вернуть из архива' : 'В архив'}</button>
    <button data-a="del" class="del"><span class="k">✕</span>Удалить</button>`;
  document.body.append(menu);
  const r = btn.getBoundingClientRect(); menu.style.left = Math.min(r.left, innerWidth - 200) + 'px';
  menu.style.top = (r.bottom + 4 + menu.offsetHeight > innerHeight ? r.top - menu.offsetHeight - 4 : r.bottom + 4) + 'px';
  menu.onclick = async e => { const a = e.target.closest('button')?.dataset.a; if (!a) return; closeMenu();
    if (a === 'pin'){ await meta(c.id, {pinned: !c.pinned}); loadChats(); }
    if (a === 'ren') renameInline(c);
    if (a === 'mv') movePicker(btn, {kind: 'chat', id: c.id});
    if (a === 'kid') forkAsk(c.id);
    if (a === 'mode'){ await meta(c.id, {mode: c.mode === 'code' ? 'chat' : 'code'}); if (c.id === chatId) setCMode(c.mode === 'code' ? 'chat' : 'code'); loadChats(); }
    if (a === 'arc'){ await meta(c.id, {archived: !c.archived}); toast(c.archived ? 'Чат возвращён' : 'Чат в архиве (вместе с дочерними)'); if (c.id === chatId && !c.archived) newChat(); loadChats(); }
    if (a === 'del'){ if (!confirm(`Удалить чат «${c.title}»?${c.kids ? '\nДочерние чаты останутся отдельно.' : ''}`)) return;
      await fetch('/api/chats/' + c.id, {method: 'DELETE'}); if (c.id === chatId) newChat(); loadChats(); } };
}
function renameInline(c){
  const row = document.querySelector(`.citem[data-id="${c.id}"]`); if (!row) return;
  const tt = row.querySelector('.tt'), inp = h('input'); inp.type = 'text'; inp.value = c.title; tt.replaceWith(inp); inp.focus(); inp.select();
  let done = false; const fin = async ok => { if (done) return; done = true; const v = inp.value.trim();
    if (ok && v && v !== c.title){ await meta(c.id, {title: v}); if (c.id === chatId) $('#ttl').textContent = v; }
    loadChats(); if (c.id === chatId) refreshMeta(c.id); };
  inp.onkeydown = e => { e.stopPropagation(); if (e.key === 'Enter') fin(true); if (e.key === 'Escape') fin(false); };
  inp.onclick = e => e.stopPropagation(); inp.onblur = () => fin(true);
}

// ---------- боковая панель как у Claude: закреплённые, недавние, дерево папок любой вложенности, архив ----------
let FD = {folders: [], projects: {}};
CM.openF = new Set(JSON.parse(localStorage.getItem('altron_openf') || '[]'));
const saveOpenF = () => localStorage.setItem('altron_openf', JSON.stringify([...CM.openF]));
const lc0 = loadChats;
loadChats = async function(){ FD = await api('/api/folders').catch(() => FD); return lc0(); };
const SVG = {
  fold: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>',
  foldOpen: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h7a2 2 0 0 1 2 2v1"/><path d="M3 7v10a2 2 0 0 0 2 2h12.5a2 2 0 0 0 1.9-1.4L21.5 12a1.5 1.5 0 0 0-1.4-2H7.4a2 2 0 0 0-1.9 1.4L3 19"/></svg>',
  repo: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M5 4h11l3 3v13H5z"/><path d="M9 9l-2 2.5L9 14M15 9l2 2.5-2 2.5"/></svg>',
  chat: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M4 5h16v11H9l-5 4z"/></svg>',
  plus: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 5v14M5 12h14"/></svg>',
  newf: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="M12 10v6M9 13h6"/></svg>'};
let live = [], liveIds = new Set();
const isRoot = c => !c.parent || !liveIds.has(c.parent);
const folderIds = () => new Set(FD.folders.map(f => f.id));
const chatsInFolder = fid => live.filter(c => isRoot(c) && c.folder === fid);
const projsInFolder = fid => projects.filter(p => p.id !== 'general' && (FD.projects[p.id] || null) === fid);
const subFolders = fid => FD.folders.filter(f => (f.parent || null) === fid).sort((a, b) => a.name.localeCompare(b.name, 'ru'));
function countIn(fid){ return chatsInFolder(fid).length + projsInFolder(fid).reduce((n, p) => n + projChats(p).length, 0) + subFolders(fid).reduce((n, f) => n + countIn(f.id), 0); }
function projChats(p){ const fids = folderIds(); return live.filter(c => isRoot(c) && c.pid === p.id && !(c.folder && fids.has(c.folder))); }

function row(c, all, pid, depth){
  const kids = all.filter(k => k.parent === c.id), d = h('div');
  const it = h('div', 'citem' + (c.id === chatId ? ' on' : '')); it.tabIndex = 0; it.dataset.id = c.id; it.title = (c.updated || '').replace('T', ' ');
  it.innerHTML = (kids.length ? `<span class="tw${CM.shutKids.has(c.id) ? '' : ' open'}" title="Дочерние">›</span>` : '<span class="tw"></span>')
    + `${c.pinned ? '<span class="pin">●</span>' : ''}<span class="tt"></span>${c.mode === 'code' ? '<span class="bd">&lt;/&gt;</span>' : ''}${kids.length ? `<span class="bd" title="Дочерние чаты">↳${kids.length}</span>` : ''}<span class="dots" title="Ещё" role="button" tabindex="0" aria-label="Ещё: закрепить, переименовать, удалить">⋯</span>`;
  it.querySelector('.tt').textContent = c.title;
  it.onclick = e => { if (e.target.classList.contains('dots')) return chatMenu(e.target, c);
    if (e.target.classList.contains('tw') && kids.length){ CM.shutKids.has(c.id) ? CM.shutKids.delete(c.id) : CM.shutKids.add(c.id); saveSets(); return renderProjects(); }
    if (pid && curProj !== pid) setProj(pid); openChat(c.id); };
  it.onkeydown = e => { const dt = e.target.classList && e.target.classList.contains('dots');   // 21.12 #236: меню чата с клавиатуры
    if (dt && (e.key === 'Enter' || e.key === ' ') || e.key === 'ContextMenu' || (e.shiftKey && e.key === 'F10')){ e.preventDefault(); e.stopPropagation(); return chatMenu(it.querySelector('.dots'), c); }
    if (e.key === 'Enter') it.click(); if (e.key === 'F2') renameInline(c); };
  if (!c.archived) drag(it, 'chat', c.id);
  d.append(it);
  if (kids.length){ const box = h('div', 'kids' + (CM.shutKids.has(c.id) ? ' shut' : '')); kids.forEach(k => box.append(row(k, all, pid, depth + 1))); d.append(box); }
  return d;
}
function section(key, title, n, fill){
  const s = h('div', 'sec' + (CM.shutSec.has(key) ? ' shut' : ''));
  const hd = h('button', 'shead', `<span class="arr">›</span>${title}<span class="n">${n || ''}</span>`);
  hd.onclick = () => { CM.shutSec.has(key) ? CM.shutSec.delete(key) : CM.shutSec.add(key); saveSets(); s.classList.toggle('shut'); };
  const rows = h('div', 'rows'); fill(rows); s.append(hd, rows); return s;
}
// --- перетаскивание: чат / проект / папка → в папку, в проект (только чат) или в корень ---
let dragging = null;
function drag(el, kind, id){ el.draggable = true;
  el.addEventListener('dragstart', e => { dragging = {kind, id}; e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', kind + ':' + id); el.classList.add('dragging'); e.stopPropagation(); });
  el.addEventListener('dragend', () => { dragging = null; el.classList.remove('dragging'); $$('.drop-on').forEach(x => x.classList.remove('drop-on')); }); }
function dropZone(el, kind, id){
  const ok = () => dragging && !(dragging.kind === kind && dragging.id === id) && (kind !== 'proj' || dragging.kind === 'chat');
  el.addEventListener('dragover', e => { if (!ok()) return; e.preventDefault(); e.stopPropagation(); el.classList.add('drop-on'); });
  el.addEventListener('dragleave', () => el.classList.remove('drop-on'));
  el.addEventListener('drop', async e => { if (!ok()) return; e.preventDefault(); e.stopPropagation(); el.classList.remove('drop-on');
    const d = dragging; dragging = null; await moveTo(d, kind, id); }); }
async function moveTo(d, kind, id){
  let r = {};
  if (d.kind === 'chat') r = await meta(d.id, kind === 'proj' ? {folder: '', project: id} : {folder: kind === 'fold' ? id : ''});
  if (d.kind === 'proj') r = await api('/api/folder-place', {project: d.id, folder: kind === 'fold' ? id : ''});
  if (d.kind === 'fold') r = await api('/api/folders/' + d.id, {parent: kind === 'fold' ? id : ''});
  if (r && r.error) return toast(r.error);
  if (kind === 'fold'){ CM.openF.add(id); saveOpenF(); }
  if (kind === 'proj'){ openSet.add(id); saveOpen(); }
  loadChats();
}
// --- «Переместить в…» (для телефона, где нет перетаскивания) ---
function movePicker(btn, d){
  closeMenu(); menu = h('div'); menu.id = 'cmMenu';
  const add = (label, depth, kind, id) => { const b = h('button'); b.style.paddingLeft = 10 + depth * 14 + 'px'; b.innerHTML = `<span class="k">${kind === 'fold' ? '📁' : kind === 'proj' ? '⌘' : '⌂'}</span>`; b.append(label);
    b.onclick = () => { closeMenu(); moveTo(d, kind, id); }; menu.append(b); };
  add('Без папки (корень)', 0, 'root', '');
  const walk = (pid, dep) => subFolders(pid).forEach(f => { if (!(d.kind === 'fold' && f.id === d.id)){ add(f.name, dep, 'fold', f.id); walk(f.id, dep + 1); } });
  walk(null, 0);
  if (d.kind === 'chat'){ menu.append(h('hr')); projects.forEach(p => add(p.id === 'general' ? 'Общее' : p.name, 0, 'proj', p.id)); }
  document.body.append(menu); placeMenu(btn);
}
function placeMenu(btn){ const r = btn.getBoundingClientRect(); menu.style.left = Math.max(6, Math.min(r.left, innerWidth - 210)) + 'px';
  menu.style.maxHeight = '60vh'; menu.style.overflowY = 'auto';
  menu.style.top = Math.max(6, r.bottom + 4 + menu.offsetHeight > innerHeight ? r.top - menu.offsetHeight - 4 : r.bottom + 4) + 'px'; }
async function newFolder(parent){ const name = prompt('Название папки', 'Новая папка'); if (!name || !name.trim()) return;
  if (parent){ CM.openF.add(parent); saveOpenF(); } await api('/api/folders', {name, parent: parent || ''}); loadChats(); }
function folderMenu(btn, f){
  closeMenu(); btn.classList.add('open'); menu = h('div'); menu.id = 'cmMenu';
  menu.innerHTML = `<button data-a="chat"><span class="k">＋</span>Новый чат в папке</button><button data-a="sub"><span class="k">📁</span>Новая подпапка</button>
    <button data-a="ren"><span class="k">✎</span>Переименовать</button><button data-a="mv"><span class="k">↦</span>Переместить в…</button><hr>
    <button data-a="del" class="del"><span class="k">✕</span>Удалить папку</button>`;
  document.body.append(menu); placeMenu(btn);
  menu.onclick = async e => { const a = e.target.closest('button')?.dataset.a; if (!a) return; closeMenu();
    if (a === 'chat') newChatIn(f.id);
    if (a === 'sub') newFolder(f.id);
    if (a === 'ren'){ const v = prompt('Новое название', f.name); if (v && v.trim()){ await api('/api/folders/' + f.id, {name: v}); loadChats(); } }
    if (a === 'mv') movePicker(btn, {kind: 'fold', id: f.id});
    if (a === 'del' && confirm(`Удалить папку «${f.name}»?\nЧаты, проекты и подпапки останутся — переедут на уровень выше.`)){ await fetch('/api/folders/' + f.id, {method: 'DELETE'}); loadChats(); } };
}
function newChatIn(fid){ setProj('general'); newChat(); CM.newFolder = fid; const f = FD.folders.find(x => x.id === fid);
  $('#input').placeholder = `Новый чат в папке «${f ? f.name : ''}»…`; CM.openF.add(fid); saveOpenF(); renderProjects(); }
function folderNode(f, depth){
  const open = CM.openF.has(f.id), n = countIn(f.id), d = h('div', 'fold' + (open ? ' open' : ''));
  const t = h('div', 'ftitle'); t.tabIndex = 0; t.title = f.name;
  t.innerHTML = `<span class="arr">›</span><span class="ic">${open ? SVG.foldOpen : SVG.fold}</span><span class="nm"></span><span class="ct">${n || ''}</span><em data-a="new" title="Новый чат в этой папке">${SVG.plus}</em><em data-a="menu" class="dots" title="Ещё">⋯</em>`;
  t.querySelector('.nm').textContent = f.name;
  t.onclick = e => { const a = e.target.closest('[data-a]')?.dataset.a;
    if (a === 'new'){ e.stopPropagation(); return newChatIn(f.id); }
    if (a === 'menu'){ e.stopPropagation(); return folderMenu(e.target.closest('em'), f); }
    open ? CM.openF.delete(f.id) : CM.openF.add(f.id); saveOpenF(); renderProjects(); };
  t.onkeydown = e => { if (e.key === 'Enter') t.click(); };
  drag(t, 'fold', f.id); dropZone(t, 'fold', f.id);
  const body = h('div', 'fbody');
  subFolders(f.id).forEach(sf => body.append(folderNode(sf, depth + 1)));
  projsInFolder(f.id).forEach(p => body.append(projNode(p)));
  chatsInFolder(f.id).sort((a, b) => (b.updated || '').localeCompare(a.updated || '')).forEach(c => body.append(row(c, live, c.pid, 0)));
  if (!body.children.length) body.innerHTML = '<div class="none">Пусто — перетащите сюда чат или нажмите ＋</div>';
  d.append(t, body); return d;
}
function projNode(p){
  const top = projChats(p), d = h('div', 'proj' + (p.id === curProj ? ' cur' : '') + (openSet.has(p.id) ? ' open' : ''));
  d.innerHTML = `<button class="ptitle" title="${escA(p.path)}"><span class="arr">›</span><span class="ic">${p.id === 'general' ? SVG.chat : SVG.repo}</span><span class="nm"></span><span class="ct">${top.length || ''}</span><em data-a="new" title="Новый чат в этом проекте">${SVG.plus}</em>${p.id === 'general' ? '' : '<em data-a="menu" class="dots" title="Ещё">⋯</em>'}</button><div class="pchats"></div>`;
  d.querySelector('.nm').textContent = p.name + (p.exists ? '' : ' (нет папки)');
  const pt = d.querySelector('.ptitle');
  pt.onclick = e => { const a = e.target.closest('[data-a]')?.dataset.a;
    if (a === 'new'){ e.stopPropagation(); setProj(p.id); newChat(); return; }
    if (a === 'menu'){ e.stopPropagation(); return projMenu(e.target.closest('em'), p); }
    if (curProj !== p.id){ setProj(p.id); openSet.add(p.id); } else { openSet.has(p.id) ? openSet.delete(p.id) : openSet.add(p.id); }
    saveOpen(); renderProjects(); };
  if (p.id !== 'general') drag(pt, 'proj', p.id);
  dropZone(pt, 'proj', p.id);
  const list = d.querySelector('.pchats'), lim = allShown.has(p.id) ? 999 : 12;
  if (!top.length) list.innerHTML = '<div class="none">Чатов пока нет — нажмите ＋</div>';
  top.slice(0, lim).forEach(c => list.append(row(c, live, p.id, 0)));
  if (top.length > lim){ const m = h('button', 'more'); m.textContent = `Ещё ${top.length - lim}…`; m.onclick = () => { allShown.add(p.id); renderProjects(); }; list.append(m); }
  return d;
}
function projMenu(btn, p){
  closeMenu(); btn.classList.add('open'); menu = h('div'); menu.id = 'cmMenu';
  menu.innerHTML = `<button data-a="new"><span class="k">＋</span>Новый чат</button><button data-a="mv"><span class="k">↦</span>Переместить в папку…</button><hr>
    <button data-a="close" class="del"><span class="k">✕</span>Убрать из списка</button>`;
  document.body.append(menu); placeMenu(btn);
  menu.onclick = e => { const a = e.target.closest('button')?.dataset.a; if (!a) return; closeMenu();
    if (a === 'new'){ setProj(p.id); newChat(); }
    if (a === 'mv') movePicker(btn, {kind: 'proj', id: p.id});
    if (a === 'close' && confirm(`Убрать «${p.name}» из списка?\nПапка и файлы останутся, чаты переедут в «Общее».`)) fetch('/api/projects/' + p.id, {method: 'DELETE'}).then(() => { if (curProj === p.id) curProj = 'general'; loadChats(); }); };
}
function folderCrumbs(fid){ const out = [], by = Object.fromEntries(FD.folders.map(f => [f.id, f]));
  while (fid && by[fid] && out.length < 20){ out.unshift(by[fid].name); fid = by[fid].parent; } return out; }
function revealChat(c){   // как в Claude: открытый чат виден — его папки и проект раскрыты
  const up = Object.fromEntries(FD.folders.map(f => [f.id, f.parent]));
  let f = c.folder || FD.projects[c.project || 'general'];
  while (f && up[f] !== undefined){ CM.openF.add(f); f = up[f]; }
  saveOpenF(); if (c.project){ openSet.add(c.project); saveOpen(); }
}
const rp0 = renderProjects, PHEAD = document.querySelector('.phead');
PHEAD.firstChild.textContent = 'Папки ';
const nf = h('button', '', SVG.newf); nf.title = 'Новая папка'; nf.onclick = () => newFolder(null);
$('#openFolder').title = 'Добавить проект: папку с диска или репозиторий GitHub'; $('#openFolder').innerHTML = SVG.repo.replace('stroke-width="1.7"', 'stroke-width="1.8"');
const phBtns = h('span', 'phb'); phBtns.append(nf, $('#openFolder')); PHEAD.append(phBtns);
dropZone(PHEAD, 'root', '');
renderProjects = function(){
  const box = $('#chatList'), q = $('#search').value.trim().toLowerCase(); box.innerHTML = '';
  const all = projects.flatMap(p => p.chats.map(c => ({...c, pid: p.id})));
  live = all.filter(c => !c.archived); liveIds = new Set(live.map(c => c.id));
  if (q){   // поиск: плоский список совпадений, включая архив
    const found = all.filter(c => c.title.toLowerCase().includes(q));
    box.append(section('q', 'Найдено', found.length, r => found.forEach(c => r.append(row({...c, parent: null}, [], c.pid, 0)))));
    if (!found.length) box.innerHTML = '<div class="group">Ничего не найдено</div>';
    return;
  }
  const pinned = live.filter(c => c.pinned);
  if (pinned.length) box.append(section('pin', 'Закреплённые', pinned.length, r => pinned.forEach(c => r.append(row(c, [], c.pid, 0)))));
  const recent = live.filter(isRoot).sort((a, b) => (b.updated || '').localeCompare(a.updated || '')).slice(0, 5);
  if (recent.length) box.append(section('rec', 'Недавние', 0, r => recent.forEach(c => r.append(row(c, live, c.pid, 0)))));
  box.append(PHEAD);
  const tree = h('div', 'tree');
  subFolders(null).forEach(f => tree.append(folderNode(f, 0)));
  projsInFolder(null).forEach(p => tree.append(projNode(p)));
  if (projects[0]) tree.append(projNode(projects[0]));
  box.append(tree);
  const arch = all.filter(c => c.archived);
  if (arch.length) box.append(section('arch', 'Архив', arch.length, r => arch.forEach(c => r.append(row({...c, parent: null}, [], c.pid, 0)))));
};
$('#search').removeEventListener('input', rp0);
$('#search').addEventListener('input', () => renderProjects());

// узкий экран: панель поверх чата закрывается тапом мимо неё
$('main').addEventListener('click', e => { if (innerWidth < 860 && !$('#side').classList.contains('hide') && !e.target.closest('#toggle')) $('#side').classList.add('hide'); });
setCMode(CM.mode);
loadChats();   // первый список уже с папками
})();
