// Альтрон — общие анимации. Подключать: <script src="/ui/altron-motion.js"></script>
(function(){
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const ease = t => 1 - Math.pow(1 - t, 3);
  const fmt = n => Math.round(n).toLocaleString('ru-RU');

  // бегущая цифра: countUp(el, 1752000, {ms:1800, prefix:'+', from:0})
  function countUp(el, to, o = {}){
    if(!el) return;
    const ms = reduce ? 0 : (o.ms ?? 1600), from = o.from ?? 0, pre = o.prefix || '', suf = o.suffix || '';
    const f = o.format || fmt;
    if(!ms || to == null || isNaN(to)){ el.textContent = to == null ? '—' : pre + f(to) + suf; return; }
    const t0 = performance.now() + (o.delay || 0);
    el.classList.add('counting');
    (function step(now){
      const t = Math.min(1, Math.max(0, (now - t0) / ms));
      el.textContent = pre + f(from + (to - from) * ease(t)) + suf;
      if(t < 1) requestAnimationFrame(step); else el.classList.remove('counting');
    })(performance.now());
  }

  // появление детей по очереди: stagger(container или список, 40, 0)
  function stagger(list, gap = 40, delay = 0){
    const els = list instanceof Element ? [...list.children] : [...list];
    els.forEach(e => e.classList.add('a-in'));
    if(reduce){ els.forEach(e => e.classList.add('show')); return; }
    requestAnimationFrame(() => els.forEach((e, i) => setTimeout(() => e.classList.add('show'), delay + i * gap)));
  }

  // фокус на одном элементе, остальные (others) — в тень. Повторный вызов с null снимает.
  function focus(el, others){
    document.querySelectorAll('.a-focus').forEach(e => e.classList.remove('a-focus'));
    document.querySelectorAll('.a-dimmed').forEach(e => e.classList.remove('a-dimmed'));
    if(!el) return;
    (others || []).forEach(e => e !== el && !e.contains(el) && e.classList.add('a-dimmed'));
    el.classList.add('a-focus');
  }

  // фон: вставляет живые пятна, если их нет
  function bg(){
    if(document.querySelector('.a-bg')) return;
    const d = document.createElement('div'); d.className = 'a-bg'; d.innerHTML = '<i></i><i></i><i></i>';
    document.body.prepend(d);
  }

  // Орб как у Siri: переливающиеся цветные пятна внутри шара.
  // get() → {mode:'idle'|'listen'|'think'|'speak', level:0..1}. Возвращает draw(t) — звать каждый кадр.
  const PAL = {
    idle:   [[40,152,220],[123,92,255],[63,214,200],[70,50,180]],
    listen: [[63,214,200],[168,255,77],[40,152,220],[120,240,220]],
    think:  [[171,143,250],[255,79,154],[91,63,214],[63,214,200]],
    speak:  [[63,214,200],[171,143,250],[255,79,154],[40,152,220]],
  };
  const SPEED = {idle:.22, listen:.6, think:1.5, speak:.75};
  function orb(canvas, get, o = {}){
    const ctx = canvas.getContext('2d'), W = canvas.width, cx = W/2, R0 = W*(o.r || .3);
    let cols = PAL.idle.map(c => c.slice()), ph = Math.random()*9, last = 0;
    return t => {
      const {mode = 'idle', level: L = 0} = get(), pal = PAL[mode] || PAL.idle;
      const dt = Math.min(.05, last ? t - last : 0); last = t;
      ph += dt*((SPEED[mode] ?? .3) + L*1.4);
      cols.forEach((c, i) => c.forEach((v, j) => c[j] = v + (pal[i][j] - v)*.05));
      const R = R0*(1 + .025*Math.sin(t*1.6) + L*.14);
      const rgba = (c, a) => `rgba(${c[0]|0},${c[1]|0},${c[2]|0},${a})`;
      ctx.clearRect(0, 0, W, W);
      // свечение вокруг
      const g = ctx.createRadialGradient(cx, cx, R*.7, cx, cx, R*1.9);
      g.addColorStop(0, rgba(cols[0], .32 + L*.4)); g.addColorStop(.5, rgba(cols[1], .1 + L*.15)); g.addColorStop(1, rgba(cols[1], 0));
      ctx.fillStyle = g; ctx.fillRect(0, 0, W, W);
      // шар
      ctx.save(); ctx.beginPath(); ctx.arc(cx, cx, R, 0, 7); ctx.clip();
      ctx.fillStyle = '#060a14'; ctx.fillRect(cx - R, cx - R, 2*R, 2*R);
      ctx.globalCompositeOperation = 'lighter';
      cols.forEach((c, i) => {
        const a = ph*(.7 + i*.23) + i*1.57, d = R*(.36 + .14*Math.sin(ph*.9 + i));
        const x = cx + Math.cos(a)*d, y = cx + Math.sin(a*1.13)*d, r = R*(.72 + .16*Math.sin(ph + i*2) + L*.25);
        const b = ctx.createRadialGradient(x, y, 0, x, y, r);
        b.addColorStop(0, rgba(c, .85)); b.addColorStop(1, rgba(c, 0));
        ctx.fillStyle = b; ctx.fillRect(cx - R, cx - R, 2*R, 2*R);
      });
      ctx.globalCompositeOperation = 'source-over';
      const s = ctx.createRadialGradient(cx + R*.2, cx + R*.25, R*.3, cx, cx, R);   // объём: тень к краю
      s.addColorStop(0, 'rgba(0,0,0,0)'); s.addColorStop(1, 'rgba(0,0,0,.38)');
      ctx.fillStyle = s; ctx.fillRect(cx - R, cx - R, 2*R, 2*R);
      const h = ctx.createRadialGradient(cx - R*.35, cx - R*.42, 0, cx - R*.35, cx - R*.42, R*.55); // блик
      h.addColorStop(0, 'rgba(255,255,255,.32)'); h.addColorStop(1, 'rgba(255,255,255,0)');
      ctx.fillStyle = h; ctx.fillRect(cx - R, cx - R, 2*R, 2*R);
      ctx.restore();
      ctx.beginPath(); ctx.arc(cx, cx, R, 0, 7);
      ctx.lineWidth = Math.max(1, W*.004); ctx.strokeStyle = `rgba(255,255,255,${.16 + L*.3})`; ctx.stroke();
    };
  }

  // Нейро-мозг Альтрона v4: только нейросеть (узлы в форме мозга, связи, импульсы).
  // Растёт вместе с памятью: draw.grow(k, flash) добавляет k новых нейронов — они вспыхивают и врастают в сеть.
  // get() → {mode, level}. Возвращает draw(t) (+ draw.grow, draw.count()).
  function neural(canvas, get, o = {}){
    const ctx = canvas.getContext('2d'), W = canvas.width, H = canvas.height, cx = W/2, cy = H/2;
    const S = Math.min(W, H)*(o.r || .3), small = S < 40, u = W/800, MAX = o.max || 2200;
    let seed = 11; const rnd = () => (seed = (seed*16807) % 2147483647) / 2147483647;
    const N = [], E = [], seen = new Set();
    let born = 0;   // время для анимации рождения
    function node(){
      const layer = small ? 2 : rnd() < .18 ? 0 : rnd() < .3 ? 1 : 2;          // 0 глубина, 1 середина, 2 кора
      const th = rnd()*Math.PI*2, ph = Math.acos(2*rnd() - 1);
      let r = [.2 + .35*rnd(), .55 + .25*rnd(), .84 + .16*Math.sqrt(rnd())][layer];
      r *= 1 + .08*Math.sin(7*th)*Math.sin(5*ph) + .05*Math.sin(13*th + 3*ph) + .03*Math.sin(23*th - 7*ph);
      let x = Math.sin(ph)*Math.cos(th), y = Math.cos(ph), z = Math.sin(ph)*Math.sin(th);
      x = Math.sign(x || 1)*(.11 + Math.abs(x)*.89);                                 // два полушария
      if (y < -.55 && Math.abs(z) < .45 && layer === 2) y *= 1.15;                    // ствол
      return {x: x*1.22*r, y: y*.88*r, z: z*1.04*r, layer, ph: rnd()*6.3, b: -1};
    }
    function link(i){     // k ближайших без полной сортировки
      const a = N[i], k = small ? 2 : a.layer === 2 ? 4 : 3, best = [];
      for (let j = 0; j < N.length; j++){ if (j === i) continue; const b = N[j], d = (a.x-b.x)**2 + (a.y-b.y)**2 + (a.z-b.z)**2;
        if (best.length < k || d < best[best.length-1][1]){ best.push([j, d]); best.sort((p, q) => p[1] - q[1]); if (best.length > k) best.pop(); } }
      for (const [j] of best){ const key = i < j ? i*1e5 + j : j*1e5 + i; if (!seen.has(key)){ seen.add(key); E.push([i, j]); } }
    }
    for (let i = 0; i < (o.n || 260); i++) N.push(node());
    N.forEach((_, i) => link(i));
    const P = [];
    let rot = 0, last = 0, L = 0, now = 0;
    const B = 8, buckets = Array.from({length: B}, () => []);
    const draw = t => {
      now = t;
      const st = get(), mode = st.mode || 'idle';
      const dt = Math.min(.05, last ? t - last : 0); last = t; L += ((st.level || 0) - L)*.15;
      rot += dt*(({idle:.08, listen:.14, think:.3, speak:.16}[mode] ?? .1) + L*.25);
      if (!small){
        const rate = ({idle:5, listen:12, think:34, speak:16}[mode] ?? 6) + L*30;
        if (Math.random() < rate*dt*2) P.push({e: E[Math.random()*E.length|0], p: 0, v: .6 + Math.random()*1.6, back: Math.random() < .5});
        if (P.length > 180) P.splice(0, P.length - 180);
      }
      const sc = S*(1 + .012*Math.sin(t*1.1));
      const c = Math.cos(rot), s = Math.sin(rot), tx = .28, ct = Math.cos(tx), stt = Math.sin(tx);
      const Q = N.map(a => {
        const x1 = a.x*c - a.z*s, z1 = a.x*s + a.z*c;
        const y1 = a.y*ct - z1*stt, z2 = a.y*stt + z1*ct, p = 1/(2.3 - z2*.55);
        const age = a.b < 0 ? 9 : t - a.b, g = Math.max(0, Math.min(1, age/1.6));   // 0→1 врастание
        return {X: cx + x1*sc*p*2.2, Y: cy + y1*sc*p*2.2, f: (z2 + 1)/2, layer: a.layer, ph: a.ph, g, un: age < 0, fresh: age >= 0 && age < 3 ? 1 - age/3 : 0};
      });
      ctx.clearRect(0, 0, W, H);
      ctx.globalCompositeOperation = 'lighter';
      buckets.forEach(b => b.length = 0);
      const freshE = [];
      for (const e of E){
        const a = Q[e[0]], b = Q[e[1]];
        if (a.un || b.un) continue;
        if (a.fresh || b.fresh){ freshE.push(e); continue; }
        const f = (a.f + b.f)/2*(a.layer && b.layer ? 1 : .6);
        buckets[Math.min(B - 1, f*B|0)].push(e);
      }
      ctx.lineWidth = small ? .6 : .9*u;
      buckets.forEach((list, k) => {
        if (!list.length) return;
        const f = (k + .5)/B;
        ctx.strokeStyle = `rgba(255,${90 + f*110|0},${80 + f*90|0},${.05 + f*.36 + L*.1})`;
        ctx.beginPath();
        for (const [i, j] of list){ ctx.moveTo(Q[i].X, Q[i].Y); ctx.lineTo(Q[j].X, Q[j].Y); }
        ctx.stroke();
      });
      // новые связи: прорастают от старого нейрона к новому и светятся
      for (const [i, j] of freshE){
        const a = Q[i], b = Q[j], nw = a.fresh >= b.fresh ? a : b, old = nw === a ? b : a, g = nw.g;
        ctx.strokeStyle = `rgba(255,220,200,${.25 + nw.fresh*.6})`; ctx.lineWidth = (1 + nw.fresh*1.2)*u;
        ctx.beginPath(); ctx.moveTo(old.X, old.Y); ctx.lineTo(old.X + (nw.X - old.X)*g, old.Y + (nw.Y - old.Y)*g); ctx.stroke();
      }
      for (const q of Q){
        if (q.un) continue;
        const tw = .7 + .3*Math.sin(t*2 + q.ph), dim = [.45, .7, 1][q.layer];
        const a = (.18 + q.f*.75 + L*.2)*dim*tw*q.g, r = (small ? .7 : 1.05*u)*(.45 + q.f*1.05 + L*.4)*(1 + q.fresh*2.2);
        ctx.fillStyle = q.fresh ? `rgba(255,235,220,${Math.min(1, a + q.fresh)})` : `rgba(255,${110 + q.f*130|0},${95 + q.f*110|0},${a})`;
        ctx.beginPath(); ctx.arc(q.X, q.Y, r, 0, 7); ctx.fill();
        if (q.fresh > .2 && !small){ ctx.fillStyle = `rgba(255,60,40,${q.fresh*.35})`; ctx.beginPath(); ctx.arc(q.X, q.Y, r*6, 0, 7); ctx.fill(); }
      }
      for (let k = P.length - 1; k >= 0; k--){
        const m = P[k]; m.p += dt*m.v*(1 + L*1.5); if (m.p >= 1){ P.splice(k, 1); continue; }
        const [i, j] = m.back ? [m.e[1], m.e[0]] : m.e, a = Q[i], b = Q[j];
        if (a.un || b.un) continue;
        const p0 = Math.max(0, m.p - .3), x0 = a.X + (b.X - a.X)*p0, y0 = a.Y + (b.Y - a.Y)*p0;
        const x = a.X + (b.X - a.X)*m.p, y = a.Y + (b.Y - a.Y)*m.p, al = Math.sin(m.p*Math.PI);
        const tg = ctx.createLinearGradient(x0, y0, x, y);
        tg.addColorStop(0, 'rgba(255,60,40,0)'); tg.addColorStop(1, `rgba(255,190,160,${.85*al})`);
        ctx.strokeStyle = tg; ctx.lineWidth = 1.6*u;
        ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x, y); ctx.stroke();
        ctx.fillStyle = `rgba(255,230,210,${al})`; ctx.beginPath(); ctx.arc(x, y, 1.8*u, 0, 7); ctx.fill();
      }
      ctx.globalCompositeOperation = 'source-over';
    };
    // вырасти на k нейронов (flash — со вспышкой и прорастанием связей; иначе тихо, при запуске)
    draw.grow = (k, flash = true) => {
      k = Math.max(0, Math.min(k, MAX - N.length));
      for (let m = 0; m < k; m++){
        const nd = node(); nd.b = flash ? now + m*Math.min(.08, 2.5/k) : -1; N.push(nd); link(N.length - 1);
        if (flash) for (let q = 0; q < 2; q++){ const e = E[E.length - 1 - q]; if (e) P.push({e, p: 0, v: 1.2, back: e[1] !== N.length - 1}); }
      }
      return k;
    };
    draw.count = () => N.length;
    return draw;
  }

  window.AM = { countUp, stagger, focus, bg, fmt, reduce, orb, neural };
})();
