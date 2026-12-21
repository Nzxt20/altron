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
  // 21.12: две маленькие программы для видеокарты — линии (цвет на вершину) и круглые точки (мягкие — для свечения)
  function glInit(canvas){
    try {
      const gl = canvas.getContext('webgl', {antialias: true, alpha: true, premultipliedAlpha: true});
      if (!gl) return null;
      const prog = (vs, fs) => { const p = gl.createProgram();
        for (const [t, s] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]){ const sh = gl.createShader(t); gl.shaderSource(sh, s); gl.compileShader(sh);
          if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(sh)); gl.attachShader(p, sh); }
        gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p)); return p; };
      const RED = 'vec3(196.,84.,50.)/255.';
      const lpP = prog(`attribute vec2 pos; attribute vec4 col; uniform vec2 res; varying vec4 c;
        void main(){ c = vec4(col.rgb/255., col.a); gl_Position = vec4(pos/res*2.-1., 0., 1.); gl_Position.y *= -1.; }`,
        `precision mediump float; varying vec4 c; uniform float light;
        void main(){ gl_FragColor = light > .5 ? vec4(${RED}, min(1., c.a*2.2)) : c; }`);
      const ppP = prog(`attribute vec3 pos; attribute vec3 col; uniform vec2 res; varying vec4 c; varying float soft;
        void main(){ float k = col.x; float r = floor(k/65536.); float g = floor((k - r*65536.)/256.); float b = k - r*65536. - g*256.;
          c = vec4(vec3(r, g, b)/255., col.y); soft = col.z; gl_PointSize = max(1., pos.z);
          gl_Position = vec4(pos.xy/res*2.-1., 0., 1.); gl_Position.y *= -1.; }`,
        `precision mediump float; varying vec4 c; varying float soft; uniform float light;
        void main(){ float d = length(gl_PointCoord - .5)*2.; if (d > 1.) discard;
          float a = soft > .5 ? (1. - d)*(1. - d) : 1. - smoothstep(.6, 1., d);
          if (light > .5){ if (soft > .5) discard; gl_FragColor = vec4(${RED}, min(1., c.a*a*1.8)); } else gl_FragColor = vec4(c.rgb, c.a*a); }`);
      const loc = p => ({p, pos: gl.getAttribLocation(p, 'pos'), col: gl.getAttribLocation(p, 'col'), res: gl.getUniformLocation(p, 'res'), light: gl.getUniformLocation(p, 'light')});
      return {gl, lp: loc(lpP), pp: loc(ppP), buf: gl.createBuffer()};
    } catch(e){ console.warn('neural: WebGL недоступен, рисую холстом', e); return null; }
  }

  function neural(canvas, get, o = {}){
    // 21.12: o.gl — рисовать видеокартой (WebGL): тысячи линий почти бесплатно. Нет WebGL — обычный холст.
    const GL = o.gl ? glInit(canvas) : null;
    const ctx = GL ? null : canvas.getContext('2d'), W = canvas.width, H = canvas.height, cx = W*(o.cx ?? .5), cy = H*(o.cy ?? .5);
    const S = Math.min(W, H)*(o.r || .3), small = S < 40, u = W/800, MAX = o.max || 2200;
    // V3: o.copper — палитра ТЗ (медь #FF754C → янтарь #FFAB74); без опции — прежние цвета (чёлка, мини)
    const CU = !!o.copper, CG = (a, b, f) => CU ? 117 + f*54 | 0 : a + f*b | 0, CB = (a, b, f) => CU ? 76 + f*40 | 0 : a + f*b | 0;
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
    // V3: «нейрон → голосовая волна». Те же узлы: правая часть сферы (постоянный набор, по x) вытягивается вправо
    // в треугольную ленту. Форма ленты — настоящая громкость (история уровня бежит от сферы вправо), не случайный эквалайзер.
    // o.wave = {x0, x1} — где лента (доли ширины холста). get() → {wave: 0..1 (цель раскрытия), dim: 0..1}.
    const WV = o.wave ? (() => {
      const hs = i => { const v = Math.sin(i*12.9898 + 4.1)*43758.5453; return v - Math.floor(v); };   // постоянный «жребий» узла
      const sc = i => N[i].x + .9*hs(i);                       // правее — охотнее в волну, но вперемешку: силуэт сферы цел
      const idx = N.map((a, i) => i).filter(i => N[i].layer > 0).sort((a, b) => sc(b) - sc(a));
      const sel = idx.slice(0, Math.round(N.length*(o.wave.frac || .3))).sort((a, b) => sc(a) - sc(b));
      const u = new Map(), lane = new Map(), dep = new Map();
      sel.forEach((i, k) => { u.set(i, sel.length > 1 ? k/(sel.length - 1) : 0); lane.set(i, Math.max(-1, Math.min(1, N[i].y/.75))); dep.set(i, (N[i].z + 1)/2); });
      const ord = [...sel].sort((a, b) => u.get(a) - u.get(b)), WE = [];
      for (let k = 0; k < ord.length; k++) for (const s of [1, 2]) if (k + s < ord.length) WE.push([ord[k], ord[k + s]]);
      const bridge = new Set(ord.slice(0, Math.max(3, ord.length*.06 | 0)));            // начало ленты держится за сферу
      return {u, lane, dep, WE, bridge, ord, hist: new Float32Array(64), acc: 0, e: 0};
    })() : null;
    const P = [], QQ = [], DIM = [.45, .7, 1];
    let rot = 0, last = 0, L = 0, now = 0;
    const B = 8, buckets = Array.from({length: B}, () => []), nodeB = Array.from({length: 48}, () => []);
    const draw = t => {
      now = t;
      const st = get(), mode = st.mode || 'idle';
      const dt = Math.min(.05, last ? t - last : 0); last = t; L += ((st.level || 0) - L)*.15;
      rot += dt*(({idle:.08, listen:.14, think:.3, speak:.16}[mode] ?? .1) + L*.25)*(reduce ? .15 : 1);   // V3: «Уменьшить движение» — сфера почти стоит
      if (!small){
        const rate = ({idle:5, listen:12, think:34, speak:16}[mode] ?? 6) + L*30;
        if (Math.random() < rate*dt*2) P.push({e: E[Math.random()*E.length|0], p: 0, v: .6 + Math.random()*1.6, back: Math.random() < .5});
        if (P.length > 180) P.splice(0, P.length - 180);
      }
      const sc = reduce ? S : S*(1 + .012*Math.sin(t*1.1));
      const c = Math.cos(rot), s = Math.sin(rot), tx = .28, ct = Math.cos(tx), stt = Math.sin(tx);
      // 22.12 лаги: точки кадра больше не создаются заново (8000 новых объектов 24–60 раз/с → паузы сборщика мусора) — один массив, правится на месте
      while (QQ.length < N.length) QQ.push({X: 0, Y: 0, f: 0, layer: 0, ph: 0, g: 0, un: false, fresh: 0});
      const Q = QQ; if (Q.length > N.length) Q.length = N.length;
      for (let i = 0; i < N.length; i++){
        const a = N[i], q = Q[i];
        const x1 = a.x*c - a.z*s, z1 = a.x*s + a.z*c;
        const y1 = a.y*ct - z1*stt, z2 = a.y*stt + z1*ct, p = 1/(2.3 - z2*.55);
        const age = a.b < 0 ? 9 : t - a.b;   // 0→1 врастание
        q.X = cx + x1*sc*p*2.2; q.Y = cy + y1*sc*p*2.2; q.f = (z2 + 1)/2; q.layer = a.layer; q.ph = a.ph;
        q.g = Math.max(0, Math.min(1, age/1.6)); q.un = age < 0; q.fresh = age >= 0 && age < 3 ? 1 - age/3 : 0;
      }
      const dimA = 1 - .62*Math.max(0, Math.min(1, st.dim || 0));
      let wk = null;                                                     // насколько раскрыт каждый узел ленты (0 — в сфере)
      if (WV){
        const tgt = reduce ? (st.wave > .5 ? 1 : 0) : Math.max(0, Math.min(1, st.wave || 0));
        WV.e += (tgt - WV.e)*Math.min(1, dt*(tgt > WV.e ? 5.5 : 4.2));   // раскрытие ~0,5 с, сбор ~0,6 с
        WV.acc += dt;
        while (WV.acc > .03){ WV.acc -= .03; WV.hist.copyWithin(1, 0); WV.hist[0] = Math.min(1, L); }   // 64×30 мс ≈ 2 с звука на ленте
        if (WV.e > .002){
          wk = new Map();
          const X0 = W*o.wave.x0, X1 = W*o.wave.x1, amp = H*(o.wave.amp || .3), band = H*(o.wave.band || .07);
          for (const [i, u] of WV.u){
            const k0 = Math.max(0, Math.min(1, WV.e*1.5 - u*.5)), k = k0*k0*(3 - 2*k0);   // дальние узлы выходят позже
            if (k <= 0) continue;
            wk.set(i, k);
            const h = WV.hist[Math.min(63, u*63 | 0)], env = Math.min(1, .25 + u*5)*Math.pow(1 - u*.96, .6);   // толще у сферы, к концу — остриё
            const a = amp*env*Math.min(1, .07 + h*1.25), q = Q[i], ln = WV.lane.get(i);
            const wy = cy + a*Math.sin(u*Math.PI*4.4 - t*(mode === 'speak' ? 5.2 : 3.6) + ln*.5) + ln*band*(.45 + h*1.4)*env;
            q.X += (X0 + u*(X1 - X0) - q.X)*k; q.Y += (wy - q.Y)*k;
            q.f += (.35 + .65*WV.dep.get(i) - q.f)*k;
          }
        }
      }
      if (GL) return glDraw(Q, t, dt, dimA, wk);
      ctx.clearRect(0, 0, W, H);
      ctx.globalCompositeOperation = 'lighter';
      buckets.forEach(b => b.length = 0);
      const freshE = [], fadeE = [];
      ctx.globalAlpha = dimA;
      for (const e of E){
        const a = Q[e[0]], b = Q[e[1]];
        if (a.un || b.un) continue;
        if (wk && (wk.has(e[0]) || wk.has(e[1]))){                     // старая связь узла, ушедшего в волну
          const ka = wk.get(e[0]) || 0, kb = wk.get(e[1]) || 0;
          fadeE.push([e, 1 - Math.max(ka, kb)]); continue;
        }
        if (a.fresh || b.fresh){ freshE.push(e); continue; }
        const f = (a.f + b.f)/2*(a.layer && b.layer ? 1 : .6);
        buckets[Math.min(B - 1, f*B|0)].push(e);
      }
      ctx.lineWidth = small ? .6 : .9*u;
      buckets.forEach((list, k) => {
        if (!list.length) return;
        const f = (k + .5)/B;
        ctx.strokeStyle = `rgba(255,${CG(90, 110, f)},${CB(80, 90, f)},${.05 + f*.36 + L*.1})`;
        ctx.beginPath();
        for (const [i, j] of list){ ctx.moveTo(Q[i].X, Q[i].Y); ctx.lineTo(Q[j].X, Q[j].Y); }
        ctx.stroke();
      });
      for (const [[i, j], w] of fadeE){                                 // растворяются, пока узел уходит в волну
        if (w < .02) continue;
        const f = (Q[i].f + Q[j].f)/2;
        ctx.strokeStyle = `rgba(255,${CG(90, 110, f)},${CB(80, 90, f)},${(.05 + f*.36 + L*.1)*w*w*w})`;
        ctx.beginPath(); ctx.moveTo(Q[i].X, Q[i].Y); ctx.lineTo(Q[j].X, Q[j].Y); ctx.stroke();
      }
      if (wk){                                                          // перемычка: правый край сферы → начало ленты
        const edge = [];
        for (let i = 0; i < Q.length; i++) if (!WV.u.has(i) && N[i].layer > 0){ edge.push(i); if (edge.length > 3){ edge.sort((a, b) => Q[b].X - Q[a].X); edge.pop(); } }
        edge.forEach((i, m) => { const j = WV.ord[m], k = wk.get(j) || 0; if (k < .02) return;
          ctx.strokeStyle = `rgba(255,${CG(120, 100, Q[i].f)},${CB(90, 70, Q[i].f)},${(.12 + Q[i].f*.4)*k})`;
          ctx.beginPath(); ctx.moveTo(Q[i].X, Q[i].Y); ctx.lineTo(Q[j].X, Q[j].Y); ctx.stroke(); });
      }
      if (wk) for (const [i, j] of WV.WE){                              // треугольная лента волны: те же медные линии
        const k = Math.min(wk.get(i) || 0, wk.get(j) || 0);
        if (k < .02) continue;
        const f = (Q[i].f + Q[j].f)/2;
        ctx.strokeStyle = `rgba(255,${CG(100, 110, f)},${CB(80, 80, f)},${(.10 + f*.42 + L*.12)*k})`;
        ctx.beginPath(); ctx.moveTo(Q[i].X, Q[i].Y); ctx.lineTo(Q[j].X, Q[j].Y); ctx.stroke();
      }
      // новые связи: прорастают от старого нейрона к новому и светятся
      for (const [i, j] of freshE){
        const a = Q[i], b = Q[j], nw = a.fresh >= b.fresh ? a : b, old = nw === a ? b : a, g = nw.g;
        ctx.strokeStyle = `rgba(255,220,200,${.25 + nw.fresh*.6})`; ctx.lineWidth = (1 + nw.fresh*1.2)*u;
        ctx.beginPath(); ctx.moveTo(old.X, old.Y); ctx.lineTo(old.X + (nw.X - old.X)*g, old.Y + (nw.Y - old.Y)*g); ctx.stroke();
      }
      // 21.12 оптимизация: точки одного цвета и яркости — одним путём (было 2200 отдельных fill с новым цветом каждый)
      const NB = 8, NA = 6;
      for (const b of nodeB) b.length = 0;
      for (const q of Q){
        if (q.un) continue;
        const tw = .7 + .3*Math.sin(t*2 + q.ph), dim = DIM[q.layer];
        const a = (.18 + q.f*.75 + L*.2)*dim*tw*q.g, r = (small ? .7 : 1.05*u)*(.45 + q.f*1.05 + L*.4)*(1 + q.fresh*2.2);
        if (q.fresh){                                                    // новые нейроны редки — рисуем отдельно
          ctx.fillStyle = `rgba(255,235,220,${Math.min(1, a + q.fresh)})`;
          ctx.beginPath(); ctx.arc(q.X, q.Y, r, 0, 7); ctx.fill();
          if (q.fresh > .2 && !small){ ctx.fillStyle = `rgba(255,60,40,${q.fresh*.35})`; ctx.beginPath(); ctx.arc(q.X, q.Y, r*6, 0, 7); ctx.fill(); }
          continue;
        }
        nodeB[Math.min(NB - 1, q.f*NB | 0)*NA + Math.min(NA - 1, Math.max(0, a)*NA | 0)].push(q.X, q.Y, r);
      }
      nodeB.forEach((list, k) => {
        if (!list.length) return;
        const f = ((k/NA | 0) + .5)/NB, a = ((k % NA) + .5)/NA;
        ctx.fillStyle = `rgba(255,${CG(110, 130, f)},${CB(95, 110, f)},${a})`;
        ctx.beginPath();
        for (let m = 0; m < list.length; m += 3){ ctx.moveTo(list[m] + list[m+2], list[m+1]); ctx.arc(list[m], list[m+1], list[m+2], 0, 6.2832); }
        ctx.fill();
      });
      // импульсы: без градиента на каждый (createLinearGradient ×180 в кадре) — хвост одним путём, яркая голова поверх
      ctx.lineWidth = 1.6*u; ctx.strokeStyle = 'rgba(255,120,90,.35)';
      ctx.beginPath();
      const heads = [];
      for (let k = P.length - 1; k >= 0; k--){
        const m = P[k]; m.p += dt*m.v*(1 + L*1.5); if (m.p >= 1){ P.splice(k, 1); continue; }
        const [i, j] = m.back ? [m.e[1], m.e[0]] : m.e, a = Q[i], b = Q[j];
        if (a.un || b.un) continue;
        if (wk && Math.max(wk.get(i) || 0, wk.get(j) || 0) > .05) continue;   // аудит: импульс по старой связи узла, ушедшего в волну, — длинная лишняя прямая
        const p0 = Math.max(0, m.p - .3), x0 = a.X + (b.X - a.X)*p0, y0 = a.Y + (b.Y - a.Y)*p0;
        const x = a.X + (b.X - a.X)*m.p, y = a.Y + (b.Y - a.Y)*m.p;
        ctx.moveTo(x0, y0); ctx.lineTo(x, y);
        heads.push(x, y, Math.sin(m.p*Math.PI));
      }
      ctx.stroke();
      for (const lo of [0, 1]){                                         // головы: тусклые и яркие — два пути
        ctx.fillStyle = lo ? 'rgba(255,230,210,.95)' : 'rgba(255,230,210,.45)';
        ctx.beginPath();
        for (let m = 0; m < heads.length; m += 3) if ((heads[m+2] > .6) === !!lo){ const r = 1.8*u; ctx.moveTo(heads[m] + r, heads[m+1]); ctx.arc(heads[m], heads[m+1], r, 0, 6.2832); }
        ctx.fill();
      }
      ctx.globalCompositeOperation = 'source-over';
      ctx.globalAlpha = 1;
      // светлая тема (мини-окошко и большой чат): свечение на белом стекле выходит бледно-розовым с тёмными ядрами —
      // уплотняем нарисованное и красим одним красным (холст выведен из-под переворота цветов в mini.html и index.html)
      const de = document.documentElement;
      if (de.classList.contains('light')){
        const d = Math.max(.6, u*1.1);
        if (W < 500){ ctx.drawImage(canvas, d, 0); ctx.drawImage(canvas, 0, d); ctx.drawImage(canvas, 0, 0); ctx.drawImage(canvas, 0, 0); }
        else ctx.drawImage(canvas, 0, 0);   // большому холсту с 2200 связями хватает одного уплотнения
        ctx.globalCompositeOperation = 'source-in'; ctx.fillStyle = CU ? 'rgb(196,84,50)' : 'rgb(226,44,40)'; ctx.fillRect(0, 0, W, H);
        ctx.globalCompositeOperation = 'source-over';
      }
    };
    // WebGL-кадр: те же цвета и формулы, что у холста; связи — GL_LINES, нейроны — круглые GL_POINTS, всё за 3 вызова
    let lv = new Float32Array(0), pv = new Float32Array(0);
    function glDraw(Q, t, dt, dimA, wk){
      const {gl, lp, pp, buf, dpr} = GL, light = document.documentElement.classList.contains('light');
      const need = (E.length + P.length + 8)*12, needP = (Q.length*2 + P.length + 8)*7;
      if (lv.length < need) lv = new Float32Array(need*1.5 | 0);
      if (pv.length < needP) pv = new Float32Array(needP*1.5 | 0);
      let n = 0, m = 0;
      const ln = (x0, y0, x1, y1, r, g, b, a0, a1) => { lv[n++] = x0; lv[n++] = y0; lv[n++] = r; lv[n++] = g; lv[n++] = b; lv[n++] = a0;
                                                        lv[n++] = x1; lv[n++] = y1; lv[n++] = r; lv[n++] = g; lv[n++] = b; lv[n++] = a1; };
      const pt = (x, y, s, r, g, b, a, soft) => { pv[m++] = x; pv[m++] = y; pv[m++] = s; pv[m++] = r*65536 + g*256 + b; pv[m++] = a; pv[m++] = soft; pv[m++] = 0; };
      for (const e of E){
        const a = Q[e[0]], b = Q[e[1]];
        if (a.un || b.un) continue;
        if (a.fresh || b.fresh){                                         // новая связь прорастает и светится
          const nw = a.fresh >= b.fresh ? a : b, old = nw === a ? b : a, al = (.25 + nw.fresh*.6)*dimA;
          ln(old.X, old.Y, old.X + (nw.X - old.X)*nw.g, old.Y + (nw.Y - old.Y)*nw.g, 255, 220, 200, al, al); continue;
        }
        const f = (a.f + b.f)/2*(a.layer && b.layer ? 1 : .6), al = (.05 + f*.36 + L*.1)*dimA;
        ln(a.X, a.Y, b.X, b.Y, 255, CG(90, 110, f), CB(80, 90, f), al, al);
      }
      for (let k = P.length - 1; k >= 0; k--){                          // импульсы: хвост-градиент даёт сама видеокарта
        const q = P[k]; q.p += dt*q.v*(1 + L*1.5); if (q.p >= 1){ P.splice(k, 1); continue; }
        const i = q.e[q.back ? 1 : 0], j = q.e[q.back ? 0 : 1], a = Q[i], b = Q[j];
        if (a.un || b.un) continue;
        const p0 = Math.max(0, q.p - .3), al = Math.sin(q.p*Math.PI), x = a.X + (b.X - a.X)*q.p, y = a.Y + (b.Y - a.Y)*q.p;
        ln(a.X + (b.X - a.X)*p0, a.Y + (b.Y - a.Y)*p0, x, y, 255, 190, 160, 0, .85*al);
        pt(x, y, 3.6*u, 255, 230, 210, al, 0);
      }
      for (const q of Q){
        if (q.un) continue;
        const tw = .7 + .3*Math.sin(t*2 + q.ph), dim = DIM[q.layer];
        const a = (.18 + q.f*.75 + L*.2)*dim*tw*q.g, r = (small ? .7 : 1.05*u)*(.45 + q.f*1.05 + L*.4)*(1 + q.fresh*2.2);
        if (q.fresh) pt(q.X, q.Y, r*2, 255, 235, 220, Math.min(1, a + q.fresh), 0);
        else pt(q.X, q.Y, r*2, 255, CG(110, 130, q.f), CB(95, 110, q.f), a, 0);
        if (q.fresh > .2 && !small) pt(q.X, q.Y, r*12, 255, 60, 40, q.fresh*.35, 1);
      }
      gl.viewport(0, 0, W, H); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
      gl.enable(gl.BLEND);
      if (light) gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA);   // светлая тема: плотный красный, без свечения
      else gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE, gl.ONE, gl.ONE);   // = 'lighter'
      gl.bindBuffer(gl.ARRAY_BUFFER, buf);
      gl.useProgram(lp.p); gl.uniform2f(lp.res, W, H); gl.uniform1f(lp.light, light ? 1 : 0);
      gl.bufferData(gl.ARRAY_BUFFER, lv.subarray(0, n), gl.STREAM_DRAW);
      gl.enableVertexAttribArray(lp.pos); gl.vertexAttribPointer(lp.pos, 2, gl.FLOAT, false, 24, 0);
      gl.enableVertexAttribArray(lp.col); gl.vertexAttribPointer(lp.col, 4, gl.FLOAT, false, 24, 8);
      gl.drawArrays(gl.LINES, 0, n/6);
      gl.disableVertexAttribArray(lp.col);
      gl.useProgram(pp.p); gl.uniform2f(pp.res, W, H); gl.uniform1f(pp.light, light ? 1 : 0);
      gl.bufferData(gl.ARRAY_BUFFER, pv.subarray(0, m), gl.STREAM_DRAW);
      gl.enableVertexAttribArray(pp.pos); gl.vertexAttribPointer(pp.pos, 3, gl.FLOAT, false, 28, 0);
      gl.enableVertexAttribArray(pp.col); gl.vertexAttribPointer(pp.col, 3, gl.FLOAT, false, 28, 12);
      gl.drawArrays(gl.POINTS, 0, m/7);
      gl.disableVertexAttribArray(pp.col);
    }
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
