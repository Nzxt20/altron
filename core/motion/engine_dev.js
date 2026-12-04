// Движок моушн-шортсов: одна непрерывная сцена (3D-модель + плавный облёт камеры) и 2D-слой с типографикой,
// выносками и инфографикой. Python (core/motion.py) вызывает init(DATA), затем frame(t) для каждого кадра и снимает экран.
import * as THREE from 'three';
import { GLTFLoader } from './vendor/loaders/GLTFLoader.js';
import { RoomEnvironment } from './vendor/environments/RoomEnvironment.js';
import * as MODELS from './models.js';

const W = 1080, H = 1920, PADX = 70;
const PALETTES = {
  graphite: { bg0: '#3b4249', bg1: '#0f1113', text: '#f3f4f6', dim: '#8d959e', faint: 'rgba(255,255,255,0.22)',
    accent: '#f2b53a', neg: '#e5484d', clay: 0xd9dde1, deck: 0xbdb6a8, hullLow: 0x7c3a33 },
  navy: { bg0: '#1a3a55', bg1: '#050b13', text: '#f3f6f9', dim: '#7f97ab', faint: 'rgba(160,210,255,0.22)',
    accent: '#ffb547', neg: '#ff5a5f', clay: 0xd3dae0, deck: 0xb3b0a6, hullLow: 0x6e3a36 },
};
const FONT = '"Helvetica Neue", Helvetica, Arial, sans-serif';
const MONO = 'Menlo, Monaco, monospace';

let D, P, renderer, scene3, cam, model = null, ov, ctx, bgc, bgBase, clouds = [];
const anchorsScreen = {};
// «образ» ролика: '' — классика; 'studio' — тёмная студия с зеркальным полом и HUD (самолёты);
// 'deep' — под водой: туман, каустика, дно, разрез отсеков, давление, кислород (подлодки)
let LOOK = '';
const LK = { floor: null, grid: null, seabed: null, floorY: 0, ab: [], missile: null, wing: null, comp: null };

// ---------- утилиты ----------
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
const lerp = (a, b, k) => a + (b - a) * k;
const ease = (x) => { x = clamp(x); return x * x * (3 - 2 * x); };
const eout = (x) => 1 - Math.pow(1 - clamp(x), 3);
const eio = (x) => { x = clamp(x); return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; };
function rnd(i) { const s = Math.sin(i * 127.1 + 311.7) * 43758.5453; return s - Math.floor(s); }
function font(w, s, f = FONT) { ctx.font = `${w} ${s}px ${f}`; }
function alpha(a) { ctx.globalAlpha = clamp(a); }

function wrap(text, maxW) {
  const words = String(text || '').split(/\s+/).filter(Boolean), lines = [];
  let cur = '';
  for (const w of words) {
    const t = cur ? cur + ' ' + w : w;
    if (ctx.measureText(t.replace(/\*/g, '')).width > maxW && cur) { lines.push(cur); cur = w; } else cur = t;
  }
  if (cur) lines.push(cur);
  return lines;
}
// текст с *акцентом*
function rich(line, x, y, color, acc) {
  const parts = line.split('*');
  let cx = x;
  parts.forEach((s, i) => { ctx.fillStyle = i % 2 ? acc : color; ctx.fillText(s, cx, y); cx += ctx.measureText(s).width; });
}
function fitFont(w, size, text, maxW, minSize, lines = 2) {
  let s = size;
  for (; s > minSize; s -= 4) { font(w, s); if (wrap(text, maxW).length <= lines) break; }
  font(w, s);
  return s;
}

// число с подсчётом: «251 m» → 0…251
function parseNum(v) {
  const m = String(v).match(/^([^\d]*?)(\d[\d,. ]*\d|\d)(.*)$/);
  if (!m) return null;
  const raw = m[2], sep = raw.includes(',') && !/,\d{1,2}$/.test(raw) ? ',' : (/\d \d/.test(raw) ? ' ' : '');
  const clean = raw.replace(/[ ,]/g, sep === ',' || sep === ' ' ? '' : ',').replace(',', '.');
  const n = parseFloat(clean.replace(/,/g, ''));
  if (!isFinite(n)) return null;
  const dec = (clean.split('.')[1] || '').length;
  return { pre: m[1], n, suf: m[3], dec: Math.min(dec, 2), sep };
}
function fmtNum(p, k) {
  const v = p.n * k;
  let s = v.toFixed(p.dec);
  if (p.sep) { const [a, b] = s.split('.'); s = a.replace(/\B(?=(\d{3})+(?!\d))/g, p.sep) + (b ? '.' + b : ''); }
  return p.pre + s + p.suf;
}

// ---------- фон ----------
function makeClouds(seed, n, w, h, a) {   // мягкие облака/туман (как небо в разборах техники)
  const c = document.createElement('canvas'); c.width = w; c.height = h;
  const g = c.getContext('2d');
  for (let k = 0; k < n; k++) {
    const x = rnd(seed + k) * w, y = h * (0.1 + 0.8 * rnd(seed + k + 50)), r = 120 + 260 * rnd(seed + k + 99);
    for (const dx of [-w, 0, w]) {   // бесшовно по горизонтали
      const gr = g.createRadialGradient(x + dx, y, 0, x + dx, y, r);
      gr.addColorStop(0, `rgba(200,210,225,${a * (0.5 + 0.5 * rnd(seed + k + 7))})`); gr.addColorStop(1, 'rgba(200,210,225,0)');
      g.fillStyle = gr; g.beginPath(); g.ellipse(x + dx, y, r * 1.8, r * 0.7, 0, 0, 7); g.fill();
    }
  }
  return c;
}
function drawClouds(t) {
  const g = bgc.getContext('2d');
  g.drawImage(bgBase, 0, 0);
  clouds.forEach((c, k) => {
    const x = -((t * c.v) % W);
    g.drawImage(c.img, x, c.y); g.drawImage(c.img, x + W, c.y);
  });
  if (LOOK === 'deep' || LOOK === 'story-deep') {   // лучи света сверху сквозь толщу воды, медленно качаются
    g.save(); g.globalCompositeOperation = 'lighter';
    for (let k = 0; k < 6; k++) {
      const x0 = W * (0.08 + 0.17 * k) + 60 * Math.sin(t * 0.21 + k * 1.7), w0 = 40 + 50 * rnd(k + 5), sk = 260 + 180 * rnd(k + 9);
      const gr = g.createLinearGradient(0, 0, 0, H * 0.78);
      const a = 0.05 + 0.05 * (0.5 + 0.5 * Math.sin(t * 0.33 + k * 2.1));
      gr.addColorStop(0, `rgba(150,235,240,${a})`); gr.addColorStop(1, 'rgba(150,235,240,0)');
      g.fillStyle = gr; g.beginPath(); g.moveTo(x0 - w0, -20); g.lineTo(x0 + w0, -20); g.lineTo(x0 + w0 * 3 + sk, H * 0.78); g.lineTo(x0 - w0 * 3 + sk, H * 0.78); g.closePath(); g.fill();
    }
    g.restore();
  }
}
function drawBg() {
  bgBase = document.createElement('canvas'); bgBase.width = W; bgBase.height = H;
  const g = bgBase.getContext('2d');
  if (LOOK === 'studio' || LOOK === 'deep') {
    const st = LOOK === 'studio';
    const lin = g.createLinearGradient(0, 0, 0, H);
    if (st) { lin.addColorStop(0, '#1b1d20'); lin.addColorStop(0.42, '#3a3e43'); lin.addColorStop(0.62, '#24272b'); lin.addColorStop(0.8, '#141518'); lin.addColorStop(1, '#08090a'); }
    else { lin.addColorStop(0, '#174f59'); lin.addColorStop(0.22, '#1a5f6b'); lin.addColorStop(0.6, '#0b3540'); lin.addColorStop(1, '#03161a'); }
    g.fillStyle = lin; g.fillRect(0, 0, W, H);
    const gr = g.createRadialGradient(W / 2, H * (st ? 0.45 : 0.08), 40, W / 2, H * 0.45, H * 0.75);   // световое пятно / виньетка
    gr.addColorStop(0, st ? 'rgba(255,255,255,0.10)' : 'rgba(170,240,245,0.16)'); gr.addColorStop(0.6, 'rgba(0,0,0,0)'); gr.addColorStop(1, 'rgba(0,0,0,0.55)');
    g.fillStyle = gr; g.fillRect(0, 0, W, H);
    const img = g.getImageData(0, 0, W, H), d = img.data;
    for (let i = 0; i < d.length; i += 4) { const n = (rnd(i) - 0.5) * 6; d[i] += n; d[i + 1] += n; d[i + 2] += n; }
    g.putImageData(img, 0, 0);
    clouds = st ? [{ img: makeClouds(13, 9, W, 700, 0.05), y: 900, v: 6 }, { img: makeClouds(41, 8, W, 600, 0.06), y: 1150, v: 11 }]
      : [{ img: makeClouds(17, 12, W, 900, 0.06), y: 300, v: 4 }, { img: makeClouds(53, 10, W, 800, 0.07), y: 1000, v: 8 }];
    drawClouds(0);
    return;
  }
  const gr = g.createRadialGradient(W / 2, H * 0.38, 50, W / 2, H * 0.45, H * 0.85);
  gr.addColorStop(0, P.bg0); gr.addColorStop(1, P.bg1);
  g.fillStyle = gr; g.fillRect(0, 0, W, H);
  const lin = g.createLinearGradient(0, 0, 0, H);
  lin.addColorStop(0, 'rgba(0,0,0,0.25)'); lin.addColorStop(0.35, 'rgba(0,0,0,0)'); lin.addColorStop(1, 'rgba(0,0,0,0.45)');
  g.fillStyle = lin; g.fillRect(0, 0, W, H);
  const img = g.getImageData(0, 0, W, H), d = img.data;   // лёгкое зерно
  for (let i = 0; i < d.length; i += 4) { const n = (rnd(i) - 0.5) * 7; d[i] += n; d[i + 1] += n; d[i + 2] += n; }
  g.putImageData(img, 0, 0);
  clouds = [{ img: makeClouds(11, 14, W, 900, 0.10), y: 120, v: 9 },
            { img: makeClouds(37, 10, W, 1000, 0.13), y: 760, v: 22 },
            { img: makeClouds(71, 7, W, 700, 0.08), y: 1250, v: 40 }];
  drawClouds(0);
}

// ---------- 3D ----------
const VIEWS = {   // az: 0 = борт (нос вправо), 90 = смотрим с носа; el — высота; dist — дальность
  hero: { az: 34, el: 15, dist: 27 }, side: { az: 4, el: 5, dist: 36 }, bow: { az: 58, el: 11, dist: 21, tx: 2.0 },
  stern: { az: -128, el: 13, dist: 21, tx: -2.0 }, top: { az: 12, el: 68, dist: 34 }, low: { az: 24, el: -3, dist: 27 },
  front: { az: 84, el: 8, dist: 22 }, rear: { az: -95, el: 10, dist: 22 }, quarter: { az: -38, el: 19, dist: 29 },
};
function poseFor(i) {
  const s = D.scenes[i], v = { ...(VIEWS[s.view] || VIEWS[['hero', 'quarter', 'side', 'bow', 'low'][i % 5]]) };
  v.tx = v.tx || 0; v.ty = 0.3; v.tz = 0; v.shift = 0; v.drift = (i % 2 ? -1 : 1) * (model && !model.turret ? 9 : 7);
  const focus = s.focus || (s.callouts && s.callouts[0] && s.callouts[0].part);
  const outro = i === D.scenes.length - 1 && ((D.stats && D.stats.length) || D.question);
  if (outro) { Object.assign(v, VIEWS.hero); v.tx = 0; v.ty = 0.3; v.dist *= 1.55; v.shift = 0.025; return v; }   // финал: модель целиком, не под таблицей
  if (model && s.type === 'armor') {   // разрез: строго сбоку, весь танк, лоб чуть ближе к центру
    return { az: 2, el: 5, dist: 32, tx: 0.1 * (model.L || 10), ty: 0.45, tz: 0, shift: 0, drift: 0.5 };
  }
  if (model && s.type === 'hit') {   // попадание: сбоку у лба, точка удара левее центра — снаряд прилетает справа
    const g = plateFor(s), hp = g ? g.mid : new THREE.Vector3(3, 0.5, 0);
    return { az: 8, el: 4, dist: 28, tx: hp.x + 1.9, ty: hp.y + 0.45, tz: 0, shift: 0, drift: 0.35 };
  }
  if (model && s.type === 'inside') return { az: 3, el: 7, dist: 23, tx: 0, ty: 0.5, tz: 0, shift: -0.01, drift: 0.4 };   // разрез отсеков: строго сбоку
  if (model && LOOK === 'studio' && s.fx === 'afterburner') return { az: 72, el: 3, dist: 25, tx: 0.5, ty: 0.5, tz: 0, shift: 0, drift: -15 };   // пролёт мимо камеры на форсаже
  if (model && s.fx === 'missile') return { az: 16, el: 7, dist: 33, tx: 0.18 * (model.L || 10), ty: 0.2, tz: 0, shift: 0, drift: 1.2 };
  if (model && s.fx === 'pair') return { az: 26, el: 11, dist: 40, tx: -1.2, ty: 0.4, tz: -2.2, shift: 0, drift: 1.5 };
  if (model && s.type === 'model' && focus && model.anchors[focus] && s.zoom !== false) {
    const a = model.anchors[focus];
    v.tx = lerp(v.tx, a.x, 0.6); v.ty = lerp(v.ty, a.y, 0.6); v.tz = a.z * 0.5;
    const r = model.radius[focus] || 0.6;   // крупные детали (корпус, гусеницы) и вид сверху — без сильного наезда
    v.dist *= r >= 1 || v.el > 45 ? 0.88 : 0.62 + 0.12 * Math.min(2, r);
  }
  if (s.type === 'number') { v.shift = -0.04; }
  if (['chart', 'grid', 'timeline'].includes(s.type)) { v.shift = -0.075; v.dist *= 1.3; v.az = (i % 2 ? -1 : 1) * 22; v.el = 14; v.tx = 0; v.ty = 0.3; v.tz = 0; }
  if (s.type === 'map') { v.shift = -0.1; v.dist *= 1.8; v.az = 12; v.el = 12; v.tx = 0; v.ty = 0.3; v.tz = 0; }
  if (!model) { v.az = i * 25; }
  return v;
}
function poseAt(i, lt) {
  const v = poseFor(i), s = D.scenes[i], dur = s.e - s.s, special = s.type === 'armor' || s.type === 'hit' || s.type === 'inside' || s.fx === 'missile';
  if (LOOK === 'studio') v.el = Math.max(v.el, 5);   // камера не уходит под зеркальный пол
  if (LOOK === 'outdoor') v.el = v.el > 45 ? 38 : clamp(v.el * 0.55, 2.5, 14);   // низко, у земли (как в референсе)
  // длинная сцена не стоит: в середине камера уходит на другой ракурс (у цельной модели — сильнее)
  const swing = !special && dur > 4.5 && i !== D.scenes.length - 1 && v.el < 45 ?
    (i % 2 ? -1 : 1) * (model && model.turret ? 30 : 48) * eio((lt - dur * 0.35) / (dur * 0.4)) : 0;
  return { ...v, az: v.az + v.drift * (v.el > 45 ? 0.4 : 1) * lt + swing, dist: v.dist * (1.06 - (special ? 0.005 : 0.016) * Math.min(lt, 8)),
    el: v.el + (special ? 0 : Math.sin(lt * 0.55 + i) * 1.6) };
}
const TR = 1.5;
function cameraAt(t) {
  const i = sceneIndex(t), s = D.scenes[i], lt = t - s.s;
  let p = poseAt(i, lt);
  if (i > 0 && lt < TR) {
    const prev = poseAt(i - 1, D.scenes[i - 1].e - D.scenes[i - 1].s), k = eio(lt / TR);
    p = Object.fromEntries(Object.keys(p).map((key) => [key, typeof p[key] === 'number' ? lerp(prev[key] ?? p[key], p[key], k) : p[key]]));
  }
  if (i === 0) p.dist *= 1 + 0.35 * (1 - eout(lt / 2.2));   // въезд в первый кадр
  p.dist *= LOOK === 'studio' ? 0.78 : 0.84;   // модель крупно: ≥60 % ширины кадра, в студии может выходить за края (референс)
  if (model) p.dist = Math.max(p.dist, LOOK === 'studio' ? 14 : 18);
  const az = THREE.MathUtils.degToRad(p.az), el = THREE.MathUtils.degToRad(p.el);
  const tgt = new THREE.Vector3(p.tx, p.ty, p.tz);
  if (s.type === 'hit') { const k = hitShake(lt); tgt.x += k * Math.sin(t * 90); tgt.y += k * Math.cos(t * 77); }
  if (LOOK === 'studio' && model && D.subject.kind === 'plane') tgt.y += model.group.position.y * 0.85;   // камера держит самолёт, когда он набирает высоту
  if (LOOK === 'deep') { const sk = sinkAt(t); tgt.y -= sk.dy * 0.55; const k = blastShake(t); tgt.x += k * Math.sin(t * 83); tgt.y += k * Math.cos(t * 71); }
  CAMP = p;
  const place = () => {
    cam.position.set(tgt.x + p.dist * Math.cos(el) * Math.sin(az), tgt.y + p.dist * Math.sin(el), tgt.z + p.dist * Math.cos(el) * Math.cos(az));
    if (LOOK === 'outdoor') cam.position.y = Math.max(cam.position.y, LK.floorY + 0.6);
    cam.lookAt(tgt);
    cam.setViewOffset(W, H, 0, p.shift * H, W, H);
    cam.updateMatrixWorld();
  };
  place();
  // модель держится в полосе между заголовком и плашкой: вылезает — камера отъезжает (плавно, кадр за кадром)
  if (model && model.samples && (s.type === 'model' || s.type === 'number' || s.type === 'inside') && LOOK !== 'studio') {
    model.group.updateMatrixWorld(true);
    const last = i === D.scenes.length - 1, nst = last && D.stats ? D.stats.length : 0;
    const yb = nst ? 1408 - (62 + nst * 50) - 18 : 1262, yt = last && D.question ? 640 : 545;   // финал: над таблицей, под вопросом
    const cy = H / 2 - p.shift * H, v = new THREE.Vector3();
    for (let it = 0; it < 3; it++) {
      let top = 1e9, bot = -1e9;
      let lx = 1e9, rx = -1e9;
      for (const q of model.samples) { v.copy(q); model.group.localToWorld(v); v.project(cam); const y = (1 - v.y) / 2 * H; if (v.z < 1) { top = Math.min(top, y); bot = Math.max(bot, y); lx = Math.min(lx, (v.x + 1) / 2 * W); rx = Math.max(rx, (v.x + 1) / 2 * W); } }
      let r = Math.max((bot - cy) / Math.max(40, yb - cy), (cy - top) / Math.max(40, cy - yt), 1);
      if (s.type === 'inside') r = Math.max(r, (rx - W / 2) / (W / 2 - 40), (W / 2 - lx) / (W / 2 - 40));   // разрез — вся лодка по ширине
      if (r <= 1.005) break;
      p.dist *= r * 1.02; place();
    }
  }
}

// доли габаритов: [x от центра (−0.5…0.5, нос +), y снизу (0…1), z от центра, радиус кольца]
const GLB_PARTS = {
  ship: { bow: [0.46, 0.45], stern: [-0.46, 0.45], turret_1: [0.32, 0.5], turret_2: [0.25, 0.58], turret_3: [-0.22, 0.58],
    turret_4: [-0.3, 0.5], turrets_fore: [0.29, 0.55, 0, 1.0], turrets_aft: [-0.26, 0.55, 0, 1.0], main_guns: [0.37, 0.52],
    bridge: [0.11, 0.85, 0, 0.7], funnel: [0.0, 0.8, 0, 0.6], mast: [0.07, 0.98, 0, 0.5], secondary: [0.0, 0.55, 0.3, 0.4],
    belt: [0.0, 0.3, 0.5, 0.8], deck: [0.0, 0.48, 0.2, 0.8], hull: [0.0, 0.25, 0.5, 1.2], propellers: [-0.45, 0.08, 0, 0.45],
    rudder: [-0.48, 0.1, 0, 0.35] },
  plane: { nose: [0.48, 0.45], cockpit: [0.36, 0.6], wing: [0.0, 0.45, 0.35, 1.2], engines: [0.05, 0.4, 0.2, 1.0],
    engine_1: [0.05, 0.4, 0.15], engine_2: [0.0, 0.4, 0.3], propellers: [0.1, 0.4, 0.2, 0.8], tail: [-0.45, 0.6, 0, 1.0],
    fin: [-0.44, 0.85, 0, 0.7], intake: [0.2, 0.45, 0.08], fuselage: [0.0, 0.5, 0, 1.2], landing_gear: [0.05, 0.05] },
  tank: { gun: [0.35, 0.72], muzzle: [0.48, 0.72, 0, 0.4], turret: [0.0, 0.8, 0, 1.0], hull: [0.0, 0.4, 0.5, 1.4],
    front_armor: [0.3, 0.5, 0, 0.8], tracks: [0.0, 0.15, 0.5, 1.2], engine: [-0.35, 0.6, 0, 0.8], cupola: [-0.05, 0.98, 0.15, 0.35] },
  submarine: { bow: [0.46, 0.5], torpedo_tubes: [0.48, 0.4], sail: [0.1, 0.85, 0, 0.8], periscope: [0.1, 1.0, 0, 0.35],
    deck_gun: [0.25, 0.65], stern: [-0.42, 0.5], propeller: [-0.49, 0.4, 0, 0.45], hull: [-0.1, 0.4, 0.5, 1.0] },
};

// Чужие модели бывают повёрнуты как угодно: стоят на носу, лежат на боку, вверх дном.
// По разбросу вершин: длина → X, высота → Y (у танка и самолёта высота меньше ширины), тяжёлая часть — внизу.
function orientFix(root, kind) {
  const pts = [], R = new THREE.Matrix4(); let note = '';
  root.updateMatrixWorld(true);
  root.traverse((o) => {
    if (!o.isMesh || !o.geometry || !o.geometry.attributes.position) return;
    const p = o.geometry.attributes.position, step = Math.max(1, Math.floor(p.count / 4000));
    for (let i = 0; i < p.count; i += step) pts.push(new THREE.Vector3().fromBufferAttribute(p, i).applyMatrix4(o.matrixWorld));
  });
  if (pts.length < 50) return { R, note };
  const stat = () => {
    const m = new THREE.Vector3(), lo = new THREE.Vector3(1e9, 1e9, 1e9), hi = new THREE.Vector3(-1e9, -1e9, -1e9);
    const q = pts.map((v) => v.clone().applyMatrix4(R));
    for (const v of q) { m.add(v); lo.min(v); hi.max(v); }
    m.multiplyScalar(1 / q.length);
    const d = new THREE.Vector3();
    for (const v of q) { d.x += (v.x - m.x) ** 2; d.y += (v.y - m.y) ** 2; d.z += (v.z - m.z) ** 2; }
    return { m, mid: lo.clone().add(hi).multiplyScalar(0.5), ext: hi.clone().sub(lo),
      sd: new THREE.Vector3(Math.sqrt(d.x / q.length), Math.sqrt(d.y / q.length), Math.sqrt(d.z / q.length)) };
  };
  const rot = (axis, a) => R.premultiply(new THREE.Matrix4()['makeRotation' + axis](a));
  let st = stat();
  if (st.sd.y > st.sd.x * 1.15 && st.sd.y > st.sd.z * 1.15) { rot('Z', -Math.PI / 2); note += 'стояла на носу, '; st = stat(); }
  if (st.sd.z > st.sd.x) { rot('Y', Math.PI / 2); st = stat(); }           // длинная ось → X
  if ((kind === 'tank' || kind === 'plane') && st.sd.y > st.sd.z * 1.2) { rot('X', Math.PI / 2); note += 'лежала на боку, '; st = stat(); }
  if (note && st.m.y > st.mid.y + st.ext.y * 0.03) { rot('X', Math.PI); note += 'была вверх дном, '; }
  if (kind === 'plane') {   // размах крыла бывает больше длины: фюзеляж — та ось, у концов которой высокие киль/винт, а не тонкие законцовки крыла
    const q = pts.map((v) => v.clone().applyMatrix4(R)), bb = new THREE.Box3().setFromPoints(q);
    const endY = (ax) => {
      const lo = bb.min[ax], hi = bb.max[ax], d = (hi - lo) * 0.08; let a0 = [1e9, -1e9], a1 = [1e9, -1e9];
      for (const v of q) { if (v[ax] < lo + d) a0 = [Math.min(a0[0], v.y), Math.max(a0[1], v.y)]; if (v[ax] > hi - d) a1 = [Math.min(a1[0], v.y), Math.max(a1[1], v.y)]; }
      return Math.max(0, a0[1] - a0[0]) + Math.max(0, a1[1] - a1[0]);
    };
    if (endY('z') > endY('x') * 1.3) { rot('Y', Math.PI / 2); note += 'крыло было вдоль длины, '; }
  }
  return { R, note: note ? note + 'поставлена ровно' : '' };
}

// ---------- материалы: разрез, X-ray, камуфляж (один шейдер-патч на все материалы модели) ----------
const FX = { uXray: { value: 0 }, uSection: { value: 0 }, uCap: { value: new THREE.Color(0x30353c) }, uCaus: { value: 0 }, uTime: { value: 0 },
  uFinCol: { value: new THREE.Color(0x4a5242) }, uFinBox: { value: new THREE.Vector4(0, 1e6, 0, 0) }, uFinDir: { value: -1 } };
// подводная каустика: светлая сетка от волн на всём, что смотрит вверх (дно, палуба)
const CAUS_GLSL = `
float caustic(vec2 p, float t) {
  vec2 q = p; float c = 0.0;
  for (int i = 0; i < 3; i++) {
    q += 0.55 * vec2(sin(q.y * 1.7 + t * 0.9 + float(i) * 2.1), cos(q.x * 1.5 - t * 0.75 + float(i) * 1.3));
    c += abs(sin(q.x * 2.2) * cos(q.y * 2.1));
  }
  return pow(clamp(1.0 - c / 3.0, 0.0, 1.0), 5.0) * 2.2;
}`;
const CLIP = new THREE.Plane(new THREE.Vector3(0, 0, -1), 1e4);   // оставляет z < constant (камера смотрит с +z)
const MATS = new Set();
let fxMode = 'normal';
// исторические окраски — только цвета по стандартам (RAL и т.п.), без чужих текстур: [основа, пятна 1, пятна 2], пороги, размер пятен
const CAMO = {
  de_late: { c: [0x8c7543, 0x37452a, 0x5a2d1c], k: [0.6, 0.61], s: 0.8 },    // Dunkelgelb RAL 7028 + Olivgrün RAL 6003 + Rotbraun RAL 8017 (1943–45)
  de_grey: { c: [0x3a3f44, 0x43484d, 0x303438], k: [0.64, 0.68], s: 0.7 },   // Panzergrau RAL 7021 (1939–42)
  su_green: { c: [0x384022, 0x262c17, 0x4c5331], k: [0.62, 0.66], s: 0.7 },  // советский 4БО
  ru_3tone: { c: [0x4f5934, 0x222319, 0x84775a], k: [0.6, 0.62], s: 0.85 },  // РФ 2000-х: зелёный, чёрный, песок
  us_od: { c: [0x3e4024, 0x35371f, 0x46482b], k: [0.64, 0.68], s: 0.7 },     // Olive Drab (WW2)
  uk_khaki: { c: [0x47452c, 0x393824, 0x504e36], k: [0.64, 0.68], s: 0.7 },  // SCC 15 (WW2)
  nato: { c: [0x40503a, 0x4d3e2e, 0x222523], k: [0.57, 0.6], s: 0.85 },      // НАТО: Bronzegrün RAL 6031, Lederbraun RAL 8027, Teerschwarz RAL 9021
  desert: { c: [0x9c8660, 0x87714e, 0x6e6249], k: [0.62, 0.66], s: 0.8 },
  sinai: { c: [0x777059, 0x6c6550, 0x847c64], k: [0.64, 0.68], s: 0.7 },    // Sinai Grey
};
const CAMO_GLSL = `
uniform vec3 uC0; uniform vec3 uC1; uniform vec3 uC2; uniform vec2 uCk; uniform float uCs; varying vec3 vCamo;
float chash(vec3 p) { p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float cnoise(vec3 x) { vec3 i = floor(x), f = fract(x); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(chash(i), chash(i + vec3(1.,0.,0.)), f.x), mix(chash(i + vec3(0.,1.,0.)), chash(i + vec3(1.,1.,0.)), f.x), f.y),
             mix(mix(chash(i + vec3(0.,0.,1.)), chash(i + vec3(1.,0.,1.)), f.x), mix(chash(i + vec3(0.,1.,1.)), chash(i + vec3(1.,1.,1.)), f.x), f.y), f.z); }
float cfbm(vec3 p) { return 0.56 * cnoise(p) + 0.29 * cnoise(p * 2.07 + 7.3) + 0.15 * cnoise(p * 4.13 + 1.7); }
vec3 camoColor(vec3 p) {
  vec3 q = p * uCs * vec3(0.55, 1.0, 1.0);
  float a = smoothstep(uCk.x - 0.012, uCk.x + 0.012, cfbm(q + vec3(3.1, 0.0, 0.0)));
  float b = smoothstep(uCk.y - 0.012, uCk.y + 0.012, cfbm(q + vec3(-11.7, 5.2, 2.9)));
  vec3 c = mix(mix(uC0, uC2, b), uC1, a);
  float dirt = smoothstep(-2.2, 0.6, p.y);   // низ корпуса — в пыли и грязи
  return c * (0.74 + 0.42 * cfbm(p * 3.3 + 40.0)) * mix(0.72, 1.0, dirt);   // потёртости, выгоревшие места
}`;

function solidify(m) {   // «прозрачная» броня: у чужих моделей корпус бывает помечен BLEND — делаем непрозрачным (вырезы — через alphaTest)
  if (!m || !m.transparent || /glass|window|canopy|lens|visor|windshield|стекл/i.test(m.name || '')) return;
  m.transparent = false; m.opacity = 1; m.depthWrite = true; m.alphaTest = Math.max(m.alphaTest || 0, 0.5); m.needsUpdate = true;
}
function patchMat(m, camo) {
  if (!m || MATS.has(m)) return;
  solidify(m);
  MATS.add(m);
  m.userData.fx0 = { t: m.transparent, dw: m.depthWrite, b: m.blending, side: m.side };
  m.side = THREE.DoubleSide; m.clippingPlanes = [CLIP];
  const cu = camo ? { uC0: { value: new THREE.Color(camo.c[0]) }, uC1: { value: new THREE.Color(camo.c[1]) },
    uC2: { value: new THREE.Color(camo.c[2]) }, uCk: { value: new THREE.Vector2(...camo.k) }, uCs: { value: camo.s } } : null;
  m.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, FX, cu || {});
    sh.vertexShader = 'varying vec3 vXr; varying vec3 vWp; attribute vec4 aNP; varying vec4 vNP;\n' + (cu ? 'attribute vec3 aCamo; varying vec3 vCamo;\n' : '') +
      sh.vertexShader.replace('#include <project_vertex>', '#include <project_vertex>\n vXr = mvPosition.xyz; vNP = aNP; vWp = (modelMatrix * vec4(transformed, 1.0)).xyz;' + (cu ? ' vCamo = aCamo;' : ''));
    let f = 'uniform float uXray; uniform float uSection; uniform vec3 uCap; uniform float uCaus; uniform float uTime; uniform vec3 uFinCol; uniform vec4 uFinBox; uniform float uFinDir; varying vec3 vXr; varying vec3 vWp; varying vec4 vNP;\n' +
      CAUS_GLSL + '\n' + (cu ? CAMO_GLSL + '\n' : '') + sh.fragmentShader;
    if (cu) f = f.replace('vec4 diffuseColor = vec4( diffuse, opacity );', 'vec4 diffuseColor = vec4( camoColor(vCamo), opacity );');
    f = finWrap(f.replace('#include <map_fragment>', '#include <map_fragment>\n ' + FIN_FRAG));   // киль без эмблем
    f = f.replace('#include <dithering_fragment>', `#include <dithering_fragment>
  if (uSection > 0.5 && !gl_FrontFacing) {   // срез: внутренность корпуса — сплошная штриховка, как на чертеже
    float h = step(0.78, fract((gl_FragCoord.x + gl_FragCoord.y) / 18.0));
    gl_FragColor = vec4(mix(uCap, vec3(0.62, 0.66, 0.72), h * 0.55), 1.0);
  }
  if (uXray > 0.001) {   // X-ray: светятся только контуры (френель)
    vec3 nn = normalize(cross(dFdx(vXr), dFdy(vXr)));
    float fr = pow(1.0 - abs(dot(nn, normalize(-vXr))), 1.7);
    gl_FragColor = vec4(mix(gl_FragColor.rgb, vec3(0.32, 0.72, 1.0) * (0.035 + 0.62 * fr), uXray), 1.0);
  }
  if (uCaus > 0.001 && gl_FrontFacing) {
    vec3 wn = normalize(cross(dFdx(vWp), dFdy(vWp)));
    gl_FragColor.rgb += vec3(0.42, 0.85, 0.88) * caustic(vWp.xz * 0.55, uTime) * max(wn.y, 0.0) * uCaus;
  }`);
    sh.fragmentShader = f;
  };
  m.customProgramCacheKey = () => 'fx' + (camo ? camo.c.join('-') : '');
  m.needsUpdate = true;
}
function setMode(mode) {
  if (mode === fxMode) return;
  fxMode = mode;
  const x = mode === 'xray';
  for (const m of MATS) {
    const o = m.userData.fx0;
    m.transparent = x ? true : o.t; m.depthWrite = x ? false : o.dw; m.blending = x ? THREE.AdditiveBlending : o.b;
    m.needsUpdate = true;
  }
  FX.uXray.value = x ? 1 : 0; FX.uSection.value = mode === 'section' ? 1 : 0;
  if (mode !== 'section') CLIP.constant = 1e4;
}

// связные куски геометрии (по общим вершинам): у цельной модели так отделяются башня, ствол, ходовая
function meshComponents(o) {
  const g = o.geometry, pos = g.attributes.position, n = pos.count, idx = g.index ? g.index.array : null;
  const nt = Math.floor((idx ? idx.length : n) / 3);
  if (nt > 450000) return [];
  g.computeBoundingBox();
  const bb = g.boundingBox, q = 20000 / (Math.max(...bb.getSize(new THREE.Vector3()).toArray()) || 1);
  const key = new Map(), weld = new Int32Array(n);
  for (let i = 0; i < n; i++) {
    const k = Math.round((pos.getX(i) - bb.min.x) * q) + ',' + Math.round((pos.getY(i) - bb.min.y) * q) + ',' + Math.round((pos.getZ(i) - bb.min.z) * q);
    let w = key.get(k); if (w === undefined) { w = i; key.set(k, i); } weld[i] = w;
  }
  const par = new Int32Array(n); for (let i = 0; i < n; i++) par[i] = i;
  const find = (x) => { while (par[x] !== x) { par[x] = par[par[x]]; x = par[x]; } return x; };
  const V = (t, j) => weld[idx ? idx[t * 3 + j] : t * 3 + j];
  for (let t = 0; t < nt; t++) for (let j = 0; j < 2; j++) { const a = find(V(t, j)), b = find(V(t, j + 1)); if (a !== b) par[a] = b; }
  const comps = new Map(), v = new THREE.Vector3();
  for (let t = 0; t < nt; t++) {
    const r = find(V(t, 0));
    let c = comps.get(r);
    if (!c) { c = { mesh: o, tris: [], box: new THREE.Box3(), label: 0 }; comps.set(r, c); }
    c.tris.push(t);
    for (let j = 0; j < 3; j++) { v.fromBufferAttribute(pos, idx ? idx[t * 3 + j] : t * 3 + j).applyMatrix4(o.matrixWorld); c.box.expandByPoint(v); }
  }
  return [...comps.values()];
}
function subsetGeo(geo, tris) {   // только нужные треугольники и их вершины (габариты и лучи — по этой детали)
  const g = new THREE.BufferGeometry();
  const idx = geo.index ? geo.index.array : null, groups = geo.groups || [], by = new Map();
  for (const t of tris) {
    let mi = 0;
    for (const gr of groups) if (t * 3 >= gr.start && t * 3 < gr.start + gr.count) { mi = gr.materialIndex; break; }
    if (!by.has(mi)) by.set(mi, []);
    by.get(mi).push(t);
  }
  const remap = new Map(), out = new Uint32Array(tris.length * 3);
  let p = 0;
  for (const [mi, ts] of by) {
    const st = p;
    for (const t of ts) for (let j = 0; j < 3; j++) {
      const v = idx ? idx[t * 3 + j] : t * 3 + j;
      let w = remap.get(v); if (w === undefined) { w = remap.size; remap.set(v, w); }
      out[p++] = w;
    }
    if (groups.length) g.addGroup(st, p - st, mi);
  }
  const olds = [...remap.keys()];
  for (const [k, a] of Object.entries(geo.attributes)) {
    const n = a.itemSize, arr = new Float32Array(olds.length * n);
    olds.forEach((v, i) => { for (let c = 0; c < n; c++) arr[i * n + c] = a.getComponent(v, c); });
    g.setAttribute(k, new THREE.BufferAttribute(arr, n));
  }
  g.setIndex(new THREE.BufferAttribute(out, 1));
  g.computeBoundingBox(); g.computeBoundingSphere();
  return g;
}
const SZ = (b) => b.getSize(new THREE.Vector3()), CT = (b) => b.getCenter(new THREE.Vector3());

// Ствол слит с башней в один кусок: по «толщине» башни вдоль длины — тонкий конец это ствол.
// Возвращает {dir: ±1 или 0, cx: центр самой башни без ствола}.
function barrelSide(pts) {
  if (pts.length < 30) return { dir: 0 };
  let lo = Infinity, hi = -Infinity;
  for (const p of pts) { lo = Math.min(lo, p.x); hi = Math.max(hi, p.x); }
  const N = 30, zl = new Array(N).fill(Infinity), zh = new Array(N).fill(-Infinity);
  for (const p of pts) { const b = Math.min(N - 1, Math.floor((p.x - lo) / (hi - lo + 1e-9) * N)); zl[b] = Math.min(zl[b], p.z); zh[b] = Math.max(zh[b], p.z); }
  const sp = zl.map((v, b) => (zh[b] > v ? zh[b] - v : 0)), mx = Math.max(...sp);
  const body = sp.map((v, b) => (v > 0.45 * mx ? b : -1)).filter((b) => b >= 0);
  const b0 = Math.min(...body), b1 = Math.max(...body), front = N - 1 - b1, back = b0;
  const dir = Math.max(front, back) >= 3 ? (front >= back ? 1 : -1) : 0;
  return { dir, cx: lo + (b0 + b1 + 1) / 2 / N * (hi - lo) };
}
function meshPts(o, tris, max = 6000) {
  const pos = o.geometry.attributes.position, idx = o.geometry.index ? o.geometry.index.array : null, out = [];
  const list = tris || null, n = list ? list.length : Math.floor((idx ? idx.length : pos.count) / 3), st = Math.max(1, Math.floor(n / max));
  for (let k = 0; k < n; k += st) { const t = list ? list[k] : k; out.push(new THREE.Vector3().fromBufferAttribute(pos, idx ? idx[t * 3] : t * 3).applyMatrix4(o.matrixWorld)); }
  return out;
}

// Танк: найти башню (по именам узлов, иначе по геометрии) и ствол, вынести их в отдельные группы с точкой вращения.
// Ходовую (катки, гусеницы) отметить меткой low — её красим темнее.
function carveTank(base, meshes, wantLow, wheels = false) {
  base.updateMatrixWorld(true);
  const all = new THREE.Box3().setFromObject(base), S = SZ(all), res = { how: '', gunDir: 1 };
  const nameOf = (o) => { let s = ''; for (let p = o; p && p !== base; p = p.parent) s += ' ' + (p.name || ''); return s.toLowerCase(); };
  const tMesh = meshes.filter((o) => /turret|tower|turm|башн/.test(nameOf(o)));
  const gMesh = meshes.filter((o) => /\bgun\b|barrel|cannon|_gun|gun_/.test(nameOf(o)) && !/machine|mg\b/.test(nameOf(o)) && !tMesh.includes(o));
  let tBox = null, gBox = null;
  const labels = new Map();   // меш → метка всего меша или массив меток треугольников
  if (tMesh.length) {
    const b = new THREE.Box3(); tMesh.forEach((o) => b.expandByObject(o));
    if (b.min.y > all.min.y + 0.3 * S.y && SZ(b).x < 0.85 * S.x) {
      tBox = b; res.how = 'по именам'; res.tPts = tMesh.flatMap((o) => meshPts(o));
      tMesh.forEach((o) => labels.set(o, 1)); gMesh.forEach((o) => labels.set(o, 2));
      if (gMesh.length) { gBox = new THREE.Box3(); gMesh.forEach((o) => gBox.expandByObject(o)); }
    }
  }
  let comps = [];
  if (!tBox || wantLow || wheels) for (const o of meshes) if (!labels.has(o)) comps.push(...meshComponents(o));
  if (!tBox) {
    let T = null;
    const vol = (b) => { const s = SZ(b); return s.x * s.y * s.z; };
    for (const c of comps) {
      const b = c.box, s = SZ(b);
      if (b.min.y < all.min.y + 0.36 * S.y || s.x > 0.75 * S.x || s.z < 0.3 * S.z || s.y < 0.1 * S.y) continue;
      if (Math.abs(CT(b).x - CT(all).x) > 0.35 * S.x) continue;
      if (!T || vol(b) > vol(T.box)) T = c;
    }
    if (T) {
      tBox = T.box.clone(); res.how = 'по геометрии'; res.tPts = meshPts(T.mesh, T.tris);
      const m = 0.05 * S.x, y0 = tBox.min.y - 0.04 * S.y;
      const cand = [];   // ствол: длинная тонкая деталь в коридоре башни, выходит за её габарит
      for (const c of comps) {
        const b = c.box, s = SZ(b), p = CT(b);
        if (b.min.y < y0) continue;
        if (s.x > 3 * Math.max(s.y, s.z) && s.x > 0.08 * S.x && p.z > tBox.min.z && p.z < tBox.max.z && p.y > tBox.min.y && p.y < tBox.max.y &&
            (b.max.x > tBox.max.x + m || b.min.x < tBox.min.x - m)) cand.push(c);
      }
      if (cand.length) {   // только с той стороны, где самый длинный кусок (иначе поручни на корме крутятся как «второй ствол»)
        const main = cand.reduce((a, c) => (SZ(c.box).x > SZ(a.box).x ? c : a)), side = Math.sign(CT(main.box).x - CT(tBox).x) || 1;
        for (const c of cand) if (Math.sign(CT(c.box).x - CT(tBox).x) === side) { c.label = 2; (gBox = gBox || new THREE.Box3()).union(c.box); }
      }
      if (gBox) {   // дульный тормоз и кольца ствола — всё, что в его коридоре
        const r = Math.max(SZ(gBox).y, SZ(gBox).z) * 0.9;
        for (const c of comps) {
          if (c.label) continue;
          const b = c.box, p = CT(b);
          if (b.min.y >= y0 && Math.abs(p.y - CT(gBox).y) < r && Math.abs(p.z - CT(gBox).z) < r && (p.x > tBox.max.x || p.x < tBox.min.x) &&
              p.x > gBox.min.x - r && p.x < gBox.max.x + r) { c.label = 2; gBox.union(b); }
        }
      }
      for (const c of comps) {   // всё, что стоит на крыше башни и в её следе
        if (c.label) continue;
        const b = c.box, p = CT(b);
        const inFoot = p.x > tBox.min.x - m && p.x < tBox.max.x + m && p.z > tBox.min.z - m && p.z < tBox.max.z + m;
        // кормовая ниша, люки, поручни башни: центр выше погона и в её следе (низ может свисать ниже погона)
        const ts = SZ(tBox), mx = 0.15 * ts.x, mz = 0.15 * ts.z;
        const inside = b.min.x > tBox.min.x - mx && b.max.x < tBox.max.x + mx && b.min.z > tBox.min.z - mz && b.max.z < tBox.max.z + mz;
        if (inFoot && inside && (b.min.y >= y0 || (p.y >= tBox.min.y + 0.12 * ts.y && b.min.y >= tBox.min.y - 0.25 * ts.y))) c.label = 1;   // длинные детали палубы — не башня
        else {   // мелочь у верха башни, чуть за её краем: открытые крышки люков, антенны, пулемёт
          const near = p.x > tBox.min.x - 0.35 * ts.x && p.x < tBox.max.x + 0.35 * ts.x && p.z > tBox.min.z - 0.35 * ts.z && p.z < tBox.max.z + 0.35 * ts.z;
          const sz2 = SZ(b);
          if (near && p.y > tBox.min.y + 0.6 * ts.y && Math.max(sz2.x, sz2.z) < 0.4 * Math.max(ts.x, ts.z)) c.label = 1;
        }
      }
    }
  }
  if (wantLow) for (const c of comps) {
    const b = c.box;
    if (!c.label && b.max.y < all.min.y + 0.42 * S.y && SZ(b).y < 0.45 * S.y) c.label = 3;
  }
  res.wheels = [];
  if (wheels) for (const c of comps) {   // катки и колёса: круглые плоские куски внизу — каждый крутится сам
    const b = c.box, s = SZ(b), d = Math.max(s.x, s.y);
    if (c.label && c.label !== 3) continue;
    if (b.max.y > all.min.y + 0.5 * S.y || Math.abs(s.x - s.y) > 0.22 * d || s.z > 0.9 * d || d < 0.03 * S.x || d > 0.2 * S.x) continue;
    c.label = 4;
    const o = c.mesh; o.updateMatrixWorld(true);
    const sm = new THREE.Mesh(subsetGeo(o.geometry, c.tris), o.material); sm.frustumCulled = false; sm.name = o.name + '_wheel';
    o.matrixWorld.decompose(sm.position, sm.quaternion, sm.scale);
    const piv = new THREE.Group(); piv.position.copy(CT(b)); base.add(piv); piv.updateMatrixWorld(true); piv.attach(sm);
    res.wheels.push({ o: piv, r: d / 2 });
  }
  for (const c of comps) if (c.label) {
    let L = labels.get(c.mesh);
    if (!(L instanceof Int8Array)) { L = new Int8Array(Math.floor((c.mesh.geometry.index ? c.mesh.geometry.index.count : c.mesh.geometry.attributes.position.count) / 3)); labels.set(c.mesh, L); }
    for (const t of c.tris) L[t] = c.label;
  }
  let pivX = tBox ? CT(tBox).x : 0;
  if (gBox && tBox) res.gunDir = CT(gBox).x >= CT(tBox).x ? 1 : -1;
  else if (tBox && res.tPts) {   // ствол внутри куска башни: сторона и центр поворота — по форме
    const bs = barrelSide(res.tPts);
    if (bs.dir) { res.gunDir = bs.dir; pivX = bs.cx; res.how += ', ствол в башне'; }
  }
  const pivot = tBox ? new THREE.Group() : null, gun = tBox && gBox ? new THREE.Group() : null;
  if (pivot) {
    pivot.position.set(pivX, tBox.min.y, CT(tBox).z); base.add(pivot); pivot.updateMatrixWorld(true);
    if (gun) {
      const tx = res.gunDir > 0 ? Math.max(gBox.min.x, tBox.max.x - SZ(tBox).x * 0.18) : Math.min(gBox.max.x, tBox.min.x + SZ(tBox).x * 0.18);
      gun.position.set(tx, CT(gBox).y, CT(gBox).z).sub(pivot.position); pivot.add(gun); gun.updateMatrixWorld(true);
    }
  }
  const target = (k) => (k === 1 ? pivot : k === 2 ? (gun || pivot) : base);
  for (const [o, L] of labels) {
    if (!(L instanceof Int8Array)) {   // меш целиком (по именам)
      if (L === 1 || L === 2) target(L).attach(o);
      else o.userData.low = true;
      continue;
    }
    const tris = [[], [], [], [], []];   // 4 — колёса, уже вынесены отдельно
    L.forEach((k, t) => tris[k].push(t));
    const geo = o.geometry;
    o.updateMatrixWorld(true);
    for (let k = 1; k <= 3; k++) {
      if (!tris[k].length || (k < 3 && !pivot)) { if (tris[k].length) tris[0].push(...tris[k]); continue; }
      const sm = new THREE.Mesh(subsetGeo(geo, tris[k]), o.material);
      sm.frustumCulled = false; sm.name = o.name + ['', '_turret', '_gun', '_low'][k];
      o.matrixWorld.decompose(sm.position, sm.quaternion, sm.scale);
      if (k === 3) { sm.userData.low = true; base.add(sm); } else { sm.updateMatrixWorld(true); target(k).attach(sm); }
    }
    if (tris[0].length) o.geometry = subsetGeo(geo, tris[0]); else o.visible = false;
  }
  res.pivot = pivot; res.gun = gun; res.tBox = tBox; res.gBox = gBox;
  return res;
}

// Броня в продольном разрезе (плоскость z = 0): лучи спереди находят профиль лобовых листов.
// Возвращает листы {pts, n (наружные нормали), mid, nmid, angle (от вертикали)} в системе модели.
function armorPlates(meshes, L, Hh, Wd, tBox) {
  const rc = new THREE.Raycaster(), y0 = 0.55 - Hh / 2, P = {};
  const shoot = (y, z) => {
    rc.set(new THREE.Vector3(L, y, z), new THREE.Vector3(-1, 0, 0));
    const h = rc.intersectObjects(meshes, false)[0];
    return h ? h.point.x : null;
  };
  const med = (a) => { const s = a.filter((x) => x != null).sort((p, q) => p - q); return s.length ? s[Math.floor(s.length / 2)] : null; };
  const smooth = (pts) => pts.map((p, j) => { const w = pts.slice(Math.max(0, j - 2), j + 3).map((q) => q.x); return new THREE.Vector3(med(w), p.y, 0); });
  const mk = (pts) => {
    if (pts.length < 3) return null;
    const my = pts.reduce((s, p) => s + p.y, 0) / pts.length, mx = pts.reduce((s, p) => s + p.x, 0) / pts.length;
    let num = 0, den = 0; for (const p of pts) { num += (p.y - my) * (p.x - mx); den += (p.y - my) ** 2; }
    const a = den ? num / den : 0;   // dx/dy: лист заваливается назад → a < 0
    const n = pts.map((p, j) => {
      const p0 = pts[Math.max(0, j - 1)], p1 = pts[Math.min(pts.length - 1, j + 1)];
      const aa = p1.y !== p0.y ? (p1.x - p0.x) / (p1.y - p0.y) : a;
      return new THREE.Vector3(1, -lerp(a, aa, 0.5), 0).normalize();
    });
    const j = Math.floor(pts.length / 2);
    return { pts, n, mid: pts[j].clone(), nmid: new THREE.Vector3(1, -a, 0).normalize(), angle: THREE.MathUtils.radToDeg(Math.atan(Math.abs(a))) };
  };
  // лоб корпуса: от днища до крыши (низ башни)
  const top = tBox ? tBox.min.y - 0.02 * Hh : y0 + 0.55 * Hh, raw = [];
  for (let k = 0; k <= 26; k++) {
    const y = lerp(y0 + 0.06 * Hh, top, k / 26), x = med([0, 0.1 * Wd, -0.1 * Wd].map((z) => shoot(y, z)));
    if (x != null && x > 0) raw.push(new THREE.Vector3(x, y, 0));
  }
  if (raw.length >= 5) {
    const pts = smooth(raw);
    let kn = 0; pts.forEach((p, j) => { if (p.x > pts[kn].x) kn = j; });
    const span = (lo, hi, dir) => {   // идём от «носа» листа, пока профиль не обрывается назад
      const out = [pts[kn]];
      for (let j = kn + dir; j >= lo && j <= hi; j += dir) { if (Math.abs(pts[j].x - out[out.length - 1].x) > 0.06 * L) break; out.push(pts[j]); }
      return dir > 0 ? out : out.reverse();
    };
    const up = span(0, pts.length - 1, 1), low = span(0, pts.length - 1, -1);
    const h = (a) => a[a.length - 1].y - a[0].y;
    if (up.length >= 3 && h(up) > 0.1 * Hh) P.hull_front = mk(up);
    if (low.length >= 3 && h(low) > 0.08 * Hh) P.lower_front = mk(low);
    if (!P.hull_front) P.hull_front = mk(pts);
  }
  // лоб башни: сбоку от ствола, чтобы не попасть в него
  const tb = tBox || new THREE.Box3(new THREE.Vector3(-L * 0.25, y0 + 0.6 * Hh, -Wd * 0.3), new THREE.Vector3(L * 0.25, y0 + 0.97 * Hh, Wd * 0.3));
  const tz = CT(tb).z, dz = SZ(tb).z * 0.3, traw = [];
  for (let k = 0; k <= 12; k++) {
    const y = lerp(tb.min.y + 0.08 * SZ(tb).y, tb.max.y - 0.1 * SZ(tb).y, k / 12);
    const xs = [shoot(y, tz + dz), shoot(y, tz - dz)].filter((x) => x != null && x < tb.max.x + 0.03 * L && x > CT(tb).x);
    if (xs.length) traw.push(new THREE.Vector3(Math.max(...xs), y, 0));
  }
  if (traw.length >= 4) P.turret_front = mk(smooth(traw));
  for (const k of Object.keys(P)) if (!P[k]) delete P[k];
  return P;
}

async function loadModel() {
  const sj = D.subject || {};
  const M = MODELS.materials(P);
  if (sj.glb) {
    try {
      const g = await new GLTFLoader().loadAsync(sj.glb);
      const root = g.scene;
      root.traverse((o) => { if (o.isMesh) { o.frustumCulled = false; if (sj.glb_clay) o.material = M.clay; } });
      const note = [];
      // модель без текстур и цвета (белая болванка) → краска по типу техники, ходовая темнее
      let colored = 0, total = 0;
      root.traverse((o) => {
        if (!o.isMesh) return;
        for (const m of [].concat(o.material)) {
          total++; const hsl = {}; (m.color || new THREE.Color(1, 1, 1)).getHSL(hsl);
          if (m.map || (o.geometry.attributes && o.geometry.attributes.color) || hsl.s > 0.12 || hsl.l < 0.06) colored++;   // серая болванка без текстур (любой яркости) — красим
        }
      });
      const paint = total && colored / total < 0.2 && !sj.glb_clay;
      const fix = orientFix(root, sj.kind);
      if (fix.note) note.push(fix.note);
      const up = new THREE.Group(); up.add(root); up.applyMatrix4(fix.R);
      const base = new THREE.Group(); base.add(up); base.updateMatrixWorld(true);
      const meshes0 = []; base.traverse((o) => { if (o.isMesh && o.geometry && o.geometry.attributes.position) meshes0.push(o); });
      const camo = paint && sj.kind !== 'ship' ? CAMO[sj.camo] || (sj.kind === 'tank' ? CAMO.nato : null) : null;
      if (camo) {   // координаты камуфляжа «приклеены» к модели в покое — пятна не плывут, когда башня крутится
        const bb = new THREE.Box3().setFromObject(base), c0 = CT(bb), k = 10 / Math.max(...SZ(bb).toArray()), v = new THREE.Vector3();
        for (const o of meshes0) {
          const pos = o.geometry.attributes.position;
          if (o.geometry.attributes.aCamo) continue;
          const arr = new Float32Array(pos.count * 3);
          for (let i = 0; i < pos.count; i++) { v.fromBufferAttribute(pos, i).applyMatrix4(o.matrixWorld).sub(c0).multiplyScalar(k); arr.set([v.x, v.y, v.z], i * 3); }
          o.geometry.setAttribute('aCamo', new THREE.BufferAttribute(arr, 3));
        }
      }
      let parts = { gunDir: 1 };
      if (sj.kind === 'tank') {
        try { parts = carveTank(base, meshes0, paint, D.look === 'outdoor'); } catch (e) { console.log('carve fail', e); parts = { gunDir: 1 }; }
        note.push(parts.pivot ? `башня найдена ${parts.how}${parts.gun ? ', ствол отдельно' : ''}` : 'башня не отделяется — цельная модель');
      }
      if (paint) {
        const col = sj.glb_paint || { tank: 0x5e5a38, ship: 0x8b949b, submarine: 0x59666d, plane: 0x8a927f }[sj.kind] || 0x7f8588;
        const body = new THREE.MeshStandardMaterial({ color: col, roughness: 0.78, metalness: 0.12 });
        const low = new THREE.MeshStandardMaterial({ color: camo ? new THREE.Color(0x2b2a26) : new THREE.Color(col).multiplyScalar(0.42), roughness: 0.88, metalness: 0.25 });
        base.updateMatrixWorld(true);
        const all = new THREE.Box3().setFromObject(base), hY = all.max.y - all.min.y;
        base.traverse((o) => {
          if (!o.isMesh) return;
          const b = new THREE.Box3().setFromObject(o);   // деталь целиком в нижней трети (катки, гусеницы, винты) — темнее
          o.material = (sj.kind === 'tank' && (o.userData.low || (b.max.y < all.min.y + hY * 0.42 && (b.max.y - b.min.y) < hY * 0.45))) ? low : body;
        });
        patchMat(body, camo); patchMat(low, null);
        note.push(camo ? `без текстур — камуфляж ${sj.camo || 'nato'}` : 'без текстур — покрашена');
      }
      if (sj.kind === 'plane' && nazi(sj.country, sj.year)) { const fm = finMask(base, new THREE.Matrix4(), 'plane'); FX.uFinBox.value.copy(fm.box); FX.uFinDir.value = fm.dir; FX.uFinCol.value.setHex(sj.fin || 0x4a5242); note.push('эмблема на киле закрашена'); }
      base.traverse((o) => { if (o.isMesh) [].concat(o.material).forEach((m) => patchMat(m, null)); });
      let box = new THREE.Box3().setFromObject(base), size = SZ(box);
      const spin = new THREE.Group(); spin.add(base);
      if (!sj.glb_rot && (sj.kind === 'plane' || sj.kind === 'submarine')) {   // нос → +X: у самолёта киль сзади, у лодки рубка ближе к носу
        try {
          base.updateMatrixWorld(true);
          const pts = meshes0.flatMap((o) => meshPts(o, null, Math.max(200, Math.floor(8000 / meshes0.length)))), bb = new THREE.Box3().setFromPoints(pts), top = bb.max.y - (bb.max.y - bb.min.y) * (sj.kind === 'plane' ? 0.12 : 0.2);
          const hi = pts.filter((v) => v.y >= top), cx = CT(bb).x, mx = hi.reduce((a, v) => a + v.x, 0) / Math.max(1, hi.length) - cx;
          if (sj.kind === 'plane' ? tailAtPlusX(pts) : hi.length > 5 && Math.abs(mx) > SZ(bb).x * 0.03 && mx < 0) parts.gunDir = -1;
        } catch (e) { console.log('nose fail', e); }
      }
      if (sj.glb_rot) spin.rotation.y += THREE.MathUtils.degToRad(sj.glb_rot);
      else if (parts.gunDir < 0) { spin.rotation.y += Math.PI; note.push('развёрнута носом вперёд'); }
      spin.updateMatrixWorld(true);
      box = new THREE.Box3().setFromObject(spin); size = SZ(box);
      const c = CT(box);
      const k = 10 / Math.max(size.x, size.z);
      const wrapG = new THREE.Group(); spin.position.sub(c); wrapG.add(spin); wrapG.scale.setScalar(k);
      const lift = new THREE.Group(); lift.add(wrapG); lift.position.y = 0.55;
      const L = size.x * k, Hh = size.y * k, Wd = size.z * k;
      window.MODEL_DIMS = [L, Hh, Wd];
      // примерные точки деталей по габаритам (у чужой модели нет имён частей)
      const F = GLB_PARTS[sj.kind] || {};
      const A = { center: new THREE.Vector3(0, 0, 0) }, R = {};
      for (const [name, [fx, fy, fz, r]] of Object.entries(F)) {
        A[name] = new THREE.Vector3(fx * L, -Hh / 2 + fy * Hh, (fz || 0) * Wd); R[name] = r || 0.6;
      }
      for (const a of Object.values(A)) a.y += 0.55;
      // точки выносок: луч сверху (башни, мостик) или сбоку (пояс, корпус) до первой поверхности модели
      lift.updateMatrixWorld(true);
      const meshes = []; lift.traverse((o) => { if (o.isMesh && o.visible) meshes.push(o); });
      const rc = new THREE.Raycaster();
      for (const [name, [fx, fy, fz]] of Object.entries(F)) {
        const a = A[name]; if (!a) continue;
        const side = (fz || 0) > 0.2;
        const dir = side ? new THREE.Vector3(0, 0, -1) : new THREE.Vector3(0, -1, 0);
        let hit = null;
        if (side) {   // борт: высоты в нижней четверти, самая выступающая точка — корпус (не стволы и не шлюпки)
          for (let k = 0; k < 12; k++) {
            const y = 0.55 - Hh / 2 + Hh * (0.02 + 0.02 * k);
            rc.set(new THREE.Vector3(a.x, y, Wd * 2), dir);
            const h = rc.intersectObjects(meshes, false)[0];
            if (h && (!hit || h.point.z > hit.point.z + 1e-3)) hit = h;
          }
        } else {   // сверху: 5 лучей рядом, берём медиану — тонкий трос заденет только один луч
          const hs = [];
          for (const [dx, dz] of [[0, 0], [0.1, 0.1], [-0.1, 0.1], [0.1, -0.1], [-0.1, -0.1]]) {
            rc.set(new THREE.Vector3(a.x + dx, 0.55 + Hh * 2, a.z + dz), dir);
            const h = rc.intersectObjects(meshes, false)[0];
            if (h) hs.push(h);
          }
          if (hs.length >= 3) { hs.sort((p1, p2) => p1.point.y - p2.point.y); hit = hs[Math.floor(hs.length / 2)]; }
        }
        if (hit) { a.copy(hit.point); if (!side && fy < 0.7) a.y = Math.min(a.y, 0.55 - Hh / 2 + Hh * Math.max(fy, 0.55)); }
      }
      const outer = new THREE.Group(); outer.add(lift);   // внешняя группа качается, точки деталей — в её системе
      outer.updateMatrixWorld(true);
      // башня и ствол: настоящие точки вместо примерных; маркеры едут вместе с башней
      const dyn = [];
      let tBox = null;
      if (parts.pivot) {
        tBox = new THREE.Box3();
        parts.pivot.children.forEach((o) => { if (o.isMesh) tBox.expandByObject(o); });
        if (tBox.isEmpty()) tBox = null;
        if (tBox) {
          A.turret = new THREE.Vector3(CT(tBox).x, tBox.max.y, CT(tBox).z); A.cupola = A.cupola || A.turret.clone();
          R.turret = Math.max(0.6, SZ(tBox).x / 4.5);
        }
        if (parts.gun) {
          const gb = new THREE.Box3().setFromObject(parts.gun);
          const f = CT(gb).x > CT(tBox || gb).x ? 1 : -1;
          A.gun = CT(gb); A.muzzle = new THREE.Vector3(f > 0 ? gb.max.x : gb.min.x, CT(gb).y, CT(gb).z);
        } else if (tBox) {   // ствол внутри меша башни (модель по именам): дуло — самая передняя точка башни
          let best = null; const v = new THREE.Vector3();
          parts.pivot.traverse((o) => {
            if (!o.isMesh) return;
            const pos = o.geometry.attributes.position, st = Math.max(1, Math.floor(pos.count / 20000));
            for (let j = 0; j < pos.count; j += st) { v.fromBufferAttribute(pos, j).applyMatrix4(o.matrixWorld); if (!best || v.x > best.x) best = v.clone(); }
          });
          if (best && best.x > CT(tBox).x + SZ(tBox).x * 0.3) { A.muzzle = best; A.gun = new THREE.Vector3((best.x + CT(tBox).x) / 2, best.y, best.z); }
        }
        for (const [name, par] of [['turret', parts.pivot], ['cupola', parts.pivot], ['gun', parts.gun || parts.pivot], ['muzzle', parts.gun || parts.pivot]]) {
          if (!A[name]) continue;
          const mk = new THREE.Object3D(); par.add(mk); par.updateMatrixWorld(true);
          mk.position.copy(par.worldToLocal(A[name].clone())); dyn.push([name, mk]);
        }
      }
      const samples = [];   // ~700 точек поверхности — по ним камера держит модель в кадре
      for (const o of meshes) {
        const pos = o.geometry.attributes.position, st = Math.max(1, Math.floor(pos.count * meshes.length / 700));
        for (let j = 0; j < pos.count; j += st) samples.push(new THREE.Vector3().fromBufferAttribute(pos, j).applyMatrix4(o.matrixWorld));
      }
      let plates = {};
      if (sj.kind === 'tank') { try { plates = armorPlates(meshes, L, Hh, Wd, tBox); } catch (e) { console.log('plates fail', e); } }
      window.MODEL_NOTE = note.join('; ');
      const lenM = +(sj.params || {}).length_m || 7;
      return { wheels: (parts.wheels || []).map((w) => ({ o: w.o, r: w.r * k })), group: outer, anchors: A, radius: R, spin: [], turret: parts.pivot || null, gun: parts.gun || null, gunDir: parts.gunDir || 1,
        dyn, plates, samples, recoil: parts.gBox ? SZ(parts.gBox).x * 0.07 : 0, gunRest: parts.gun ? parts.gun.position.clone() : null, upm: L / lenM, halfW: Wd / 2, L, Hh, turretHow: parts.how || '' };
    } catch (e) { console.log('glb fail', e); }
  }
  const mdl = MODELS.build(sj.kind, sj.params || {}, M);
  if (mdl) mdl.group.traverse((o) => { if (o.isMesh) [].concat(o.material).forEach((m) => patchMat(m, null)); });
  return mdl;
}

function project(v) {
  const p = v.clone(); model.group.localToWorld(p); p.project(cam);
  return { x: (p.x + 1) / 2 * W, y: (1 - p.y) / 2 * H, z: p.z };
}
function pixelRadius(v, r) {
  const a = project(v), right = new THREE.Vector3().setFromMatrixColumn(cam.matrixWorld, 0).multiplyScalar(r);
  const w = v.clone(); model.group.localToWorld(w); w.add(right);
  const p = w.project(cam);
  return Math.hypot((p.x + 1) / 2 * W - a.x, (1 - p.y) / 2 * H - a.y);
}

// ---------- сцены ----------
function sceneIndex(t) {
  let i = 0;
  while (i < D.scenes.length - 1 && t >= D.scenes[i + 1].s) i++;
  return i;
}
// с какого момента текст держится на экране (одинаковый заголовок подряд — без повторной анимации)
function since(i, key) {
  let j = i;
  while (j > 0 && (D.scenes[j - 1][key] || '') === (D.scenes[i][key] || '')) j--;
  return D.scenes[j].s;
}
function until(i, key) {
  let j = i;
  while (j < D.scenes.length - 1 && (D.scenes[j + 1][key] || '') === (D.scenes[i][key] || '')) j++;
  return D.scenes[j].e;
}
function inout(t, a, b, fin = 0.45, fout = 0.3) {
  return Math.min(eout((t - a) / fin), clamp((b - t) / fout));
}

function header(t) {
  const y = 118;
  alpha(1); ctx.fillStyle = P.faint; ctx.fillRect(PADX, y, W - 2 * PADX, 2);
  ctx.fillStyle = P.text; alpha(0.85); ctx.fillRect(PADX, y - 1, (W - 2 * PADX) * clamp(t / D.T), 4);
  alpha(0.7); font(400, 23, MONO); ctx.fillStyle = P.dim; ctx.textBaseline = 'top';
  ctx.fillText((D.header || '').toUpperCase().slice(0, 70), PADX, y + 16);
  if (D.header2) ctx.fillText(D.header2.toUpperCase().slice(0, 70), PADX, y + 44);
  alpha(1);
}

function titles(t, i) {
  const s = D.scenes[i];
  ctx.textBaseline = 'alphabetic';
  let y = 262;
  if (s.kicker) {
    const a = inout(t, since(i, 'kicker'), until(i, 'kicker'));
    alpha(a); font(400, 38); ctx.fillStyle = P.dim;
    for (const ln of wrap(s.kicker, W - 2 * PADX).slice(0, 2)) { ctx.fillText(ln, PADX + (1 - a) * -20, y); y += 46; }
    y += 8;
  }
  if (s.type === 'number' && s.value) {
    const a0 = since(i, 'value'), a = inout(t, a0, until(i, 'value'), 0.35);
    const pn = parseNum(s.value);
    const year = pn && !pn.pre && !pn.suf.trim() && pn.n >= 1000 && pn.n <= 2100 && pn.dec === 0;
    const txt = pn && !year ? fmtNum(pn, eout((t - a0) / 1.1)) : s.value;
    const full = s.value;
    let size = 230; font(300, size); while (ctx.measureText(full).width > W - 2 * PADX && size > 90) { size -= 8; font(300, size); }
    alpha(a); ctx.fillStyle = s.neg ? P.neg : P.text;
    ctx.fillText(txt, PADX, y + size * 0.78 + (1 - a) * 40);
    y += size * 0.86;
    if (s.label) { font(400, 38); ctx.fillStyle = s.neg ? P.neg : P.accent; ctx.fillText(s.label, PADX, y + 46); }
    alpha(1);
    return;
  }
  if (s.title) {
    const a = inout(t, since(i, 'title'), until(i, 'title'));
    const size = fitFont(300, 112, s.title, W - 2 * PADX, 64);
    alpha(a); y += size * 0.8;
    for (const ln of wrap(s.title, W - 2 * PADX).slice(0, 2)) { rich(ln, PADX, y + (1 - a) * 30, P.text, P.accent); y += size * 1.05; }
    alpha(1);
  }
}

function passport(t, i) {   // плашка внизу: тема | имя, текст печатается (как в разборах техники)
  const s = D.scenes[i], last = i === D.scenes.length - 1, stats = last && D.stats && D.stats.length ? D.stats : null;
  const rowH = 50, h = stats ? 62 + stats.length * rowH : 118;
  const y0 = 1408 - h;   // низ плашки всегда над субтитрами
  const a = Math.min(eout((t - 0.6) / 0.6), 1);
  const st = LOOK === 'studio';
  alpha(a * (st ? 0.22 : 0.45)); ctx.fillStyle = '#05070a'; ctx.fillRect(PADX, y0, W - 2 * PADX, h);
  alpha(a * (st ? 0.55 : 0.45)); ctx.strokeStyle = '#fff'; ctx.lineWidth = st ? 1 : 1.5; ctx.strokeRect(PADX, y0, W - 2 * PADX, h);
  if (st) {   // тонкая техническая рамка: уголки акцентным цветом
    alpha(a); ctx.strokeStyle = P.accent; ctx.lineWidth = 2;
    bracket(PADX - 4, y0 - 4, 1, 1, 16); bracket(W - PADX + 4, y0 - 4, -1, 1, 16); bracket(PADX - 4, y0 + h + 4, 1, -1, 16); bracket(W - PADX + 4, y0 + h + 4, -1, -1, 16);
  }
  ctx.fillStyle = '#fff'; alpha(a * 0.25); ctx.fillRect(PADX, y0 + 48, W - 2 * PADX, 1);
  ctx.textBaseline = 'middle';
  const ta = inout(t, since(i, 'tag'), until(i, 'tag'), 0.3, 0.2);
  alpha(a * ta); font(700, 24); ctx.fillStyle = P.text;
  const tg = stats ? (D.statsTitle || 'summary') : (s.tag || D.subject.category || '');
  if (st) { font(500, 21, MONO); ctx.letterSpacing = '3px'; ctx.fillStyle = P.accent; ctx.fillText(tg.toUpperCase().slice(0, 24), PADX + 18, y0 + 25); ctx.letterSpacing = '0px'; }
  else ctx.fillText(tg.charAt(0).toUpperCase() + tg.slice(1).toLowerCase(), PADX + 18, y0 + 25);
  alpha(a * 0.75); font(400, st ? 21 : 24, st ? MONO : FONT); ctx.fillStyle = P.dim; ctx.textAlign = 'right';
  ctx.fillText(st ? (D.subject.name || '').toUpperCase() : (D.subject.name || ''), W - PADX - 18, y0 + 25); ctx.textAlign = 'left';
  if (stats) {
    stats.forEach((r, k) => {
      const ra = eout((t - s.s - 0.4 - k * 0.45) / 0.4), y = y0 + 48 + rowH * (k + 0.55);
      alpha(a * ra); font(400, 30); ctx.fillStyle = P.dim; ctx.fillText(r.k, PADX + 18 + (1 - ra) * 14, y);
      font(600, 34); ctx.fillStyle = P.text; ctx.textAlign = 'right'; ctx.fillText(r.v, W - PADX - 18, y); ctx.textAlign = 'left';
      if (k) { alpha(a * ra * 0.15); ctx.fillStyle = '#fff'; ctx.fillRect(PADX + 18, y - rowH / 2, W - 2 * PADX - 36, 1); }
    });
  } else if (s.gauge && LOOK === 'deep') {
    gaugeRow(t, i, y0, a * clamp((s.e - t) / 0.25));
  } else {
    const t0 = since(i, 'note'), na = clamp((until(i, 'note') - t) / 0.2);
    if (st) font(400, 27, MONO);
    const full = wrap(st ? (s.spec || s.note || '').toUpperCase() : (s.note || ''), W - 2 * PADX - 60)[0] || '';
    const n = Math.floor(clamp((t - t0 - 0.35) * 34, 0, full.length));
    alpha(a * na); if (st) font(400, 27, MONO); else font(400, 32); ctx.fillStyle = P.text;
    const txt = full.slice(0, n);
    ctx.fillText(txt, PADX + 18, y0 + 84);
    if (n < full.length || Math.floor(t * 2) % 2) {   // курсор печати
      const cx = PADX + 20 + ctx.measureText(txt).width;
      alpha(a * na * 0.8); ctx.fillRect(cx, y0 + 68, 3, 32);
    }
  }
  alpha(1); ctx.textBaseline = 'alphabetic';
}

function question(t, i) {   // финальный вопрос зрителю (для комментариев)
  const s = D.scenes[i];
  if (i !== D.scenes.length - 1 || !D.question) return false;
  const q0 = s.s + Math.max(0.8, (s.e - s.s) * 0.35);
  if (t < q0) return false;
  const a = eout((t - q0) / 0.6);
  alpha(a); font(400, 34); ctx.fillStyle = P.dim; ctx.textBaseline = 'alphabetic';
  ctx.fillText(D.questionKicker || 'What do you think?', PADX, 262);
  const size = fitFont(500, 84, D.question, W - 2 * PADX, 54, 3);
  let y = 262 + 30 + size * 0.85;
  ctx.fillStyle = P.text; font(500, size);
  for (const ln of wrap(D.question, W - 2 * PADX).slice(0, 3)) { ctx.fillText(ln, PADX, y + (1 - a) * 24); y += size * 1.08; }
  ctx.fillStyle = P.text;
  alpha(1);
  return true;
}

function rings(t, x, y, r, a) {
  ctx.save(); ctx.translate(x, y);
  alpha(a * 0.5); ctx.strokeStyle = '#fff'; ctx.lineWidth = 1.2; ctx.setLineDash([3, 7]);
  ctx.beginPath(); ctx.arc(0, 0, r * 1.25, 0, Math.PI * 2); ctx.stroke(); ctx.setLineDash([]);
  alpha(a * 0.35); ctx.beginPath(); ctx.arc(0, 0, r * 1.55, 0, Math.PI * 2 * eout(a)); ctx.stroke();
  alpha(a); ctx.strokeStyle = P.accent; ctx.lineWidth = 7;
  const rot = t * 0.9;
  for (let k = 0; k < 4; k++) { ctx.beginPath(); ctx.arc(0, 0, r * 1.25, rot + k * Math.PI / 2, rot + k * Math.PI / 2 + 0.38); ctx.stroke(); }
  ctx.restore(); alpha(1);
}

function callouts(t, i) {
  const s = D.scenes[i];
  if (!model) return;
  const list = (s.callouts || []).filter((c) => model.anchors[c.part]).slice(0, 3);
  const lt = t - s.s, out = clamp((s.e - t) / 0.3);
  const focus = s.focus || (list[0] && list[0].part);
  if (s.fx === 'pair' || s.type === 'inside') return;   // две машины рядом / разрез отсеков — без выносок, подписи у каждой
  if (focus && model.anchors[focus] && s.type === 'model') {
    const p = project(model.anchors[focus]);
    const r = clamp(pixelRadius(model.anchors[focus], model.radius[focus] || 0.6), 50, 330);
    rings(t, p.x, p.y, r, Math.min(eout((lt - 0.2) / 0.6), out));
  }
  const placed = [];   // подписи выносок не налезают друг на друга
  list.forEach((c, k) => {
    const st = 0.45 + 0.55 * k, a = Math.min(clamp((lt - st) / 0.35), out);
    if (a <= 0) return;
    const p = project(model.anchors[c.part]);
    if (p.z > 1 || p.x < 40 || p.x > W - 40 || p.y < 380 || p.y > 1280) return;   // деталь за кадром — без выноски
    const dir = p.x < W * 0.55 ? 1 : -1;
    const ex = clamp(p.x + dir * (150 + 30 * k), 140, W - 140);
    let ey = clamp(p.y - 170 - 90 * k, 610, 1240);
    for (let it = 0; it < 4 && placed.some((q) => Math.abs(q.y - ey) < 52 && Math.abs(q.x - ex) < 330); it++) ey = Math.min(1240, ey + 60);
    placed.push({ x: ex, y: ey });
    const lx = ex + dir * 230;
    ctx.strokeStyle = '#fff'; ctx.lineWidth = 2; alpha(0.9 * out);
    const k1 = eout(a);
    ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(lerp(p.x, ex, k1), lerp(p.y, ey, k1));
    if (a > 0.5) ctx.lineTo(lerp(ex, lx, eout((a - 0.5) * 2)), ey);
    ctx.stroke();
    ctx.fillStyle = P.accent; ctx.beginPath(); ctx.arc(p.x, p.y, 15, 0, Math.PI * 2); ctx.fill();
    font(700, 20); ctx.fillStyle = '#111'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText(String(k + 1), p.x, p.y + 1);
    ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic';
    ctx.strokeStyle = P.accent; alpha(0.5 * out); ctx.beginPath(); ctx.arc(p.x, p.y, 15 + 4 * Math.sin(t * 4), 0, Math.PI * 2); ctx.stroke();
    ctx.shadowColor = 'rgba(0,0,0,0.85)'; ctx.shadowBlur = 14;
    alpha(clamp((lt - st - 0.3) / 0.3) * out); font(500, 32); ctx.fillStyle = P.text; ctx.textBaseline = 'bottom';
    const tw = ctx.measureText(c.label).width;
    ctx.fillText(c.label, dir > 0 ? ex + 4 : Math.max(20, ex - tw - 4), ey - 8);
    if (c.sub) { font(400, 24); ctx.fillStyle = P.dim; ctx.textBaseline = 'top'; ctx.fillText(c.sub, dir > 0 ? ex + 4 : ex - ctx.measureText(c.sub).width - 4, ey + 8); }
    ctx.textBaseline = 'alphabetic'; alpha(1); ctx.shadowBlur = 0; ctx.shadowColor = 'transparent';
  });
}

function chart(t, i) {
  const s = D.scenes[i], items = (s.items || []).slice(0, 5);
  if (!items.length) return;
  const lt = t - s.s, out = clamp((s.e - t) / 0.3);
  const max = Math.max(...items.map((x) => +x.value || 0)) || 1;
  const top = 560, rowH = Math.min(150, 620 / items.length);
  items.forEach((it, k) => {
    const a = Math.min(eout((lt - 0.25 - 0.18 * k) / 0.5), out);
    const g = eio((lt - 0.35 - 0.18 * k) / 1.0);
    const y = top + k * rowH;
    alpha(a); font(400, 34); ctx.fillStyle = it.hl ? P.text : P.dim; ctx.textBaseline = 'alphabetic';
    ctx.fillText(it.label, PADX, y);
    const pn = parseNum(String(it.value)) || { pre: '', n: +it.value || 0, suf: '', dec: 0, sep: ',' };
    pn.sep = pn.sep || ','; const txt = fmtNum(pn, g) + (s.unit ? ' ' + s.unit : '');
    font(300, 44); ctx.textAlign = 'right'; ctx.fillStyle = it.hl ? P.accent : P.text; ctx.fillText(txt, W - PADX, y + 4); ctx.textAlign = 'left';
    ctx.fillStyle = P.faint; ctx.fillRect(PADX, y + 24, W - 2 * PADX, 3);
    ctx.fillStyle = it.hl ? P.accent : 'rgba(255,255,255,0.75)';
    ctx.fillRect(PADX, y + 20, (W - 2 * PADX) * (+it.value || 0) / max * g, 11);
  });
  alpha(1);
}

// иконки (контуры рисуются в квадрате 100×100)
const ICONS = {
  person(g) { g.beginPath(); g.arc(50, 22, 15, 0, 7); g.fill(); g.beginPath(); g.moveTo(24, 92); g.lineTo(28, 52); g.quadraticCurveTo(50, 36, 72, 52); g.lineTo(76, 92); g.closePath(); g.fill(); },
  ship(g) { g.beginPath(); g.moveTo(4, 60); g.lineTo(96, 60); g.lineTo(84, 76); g.lineTo(14, 76); g.closePath(); g.fill(); g.fillRect(36, 44, 30, 16); g.fillRect(46, 30, 10, 14); g.fillRect(14, 52, 14, 8); g.fillRect(72, 52, 14, 8); },
  plane(g) { g.beginPath(); g.moveTo(50, 6); g.lineTo(56, 40); g.lineTo(94, 58); g.lineTo(94, 64); g.lineTo(56, 56); g.lineTo(54, 82); g.lineTo(66, 92); g.lineTo(34, 92); g.lineTo(46, 82); g.lineTo(44, 56); g.lineTo(6, 64); g.lineTo(6, 58); g.lineTo(44, 40); g.closePath(); g.fill(); },
  tank(g) { g.beginPath(); g.roundRect(8, 58, 84, 22, 11); g.fill(); g.fillRect(16, 46, 66, 12); g.fillRect(32, 32, 34, 14); g.fillRect(66, 36, 30, 5); },
  shell(g) { g.beginPath(); g.moveTo(38, 92); g.lineTo(38, 34); g.quadraticCurveTo(50, 2, 62, 34); g.lineTo(62, 92); g.closePath(); g.fill(); },
  torpedo(g) { g.beginPath(); g.roundRect(6, 42, 80, 16, 8); g.fill(); g.fillRect(84, 38, 8, 24); },
  bomb(g) { g.beginPath(); g.ellipse(46, 50, 34, 16, 0, 0, 7); g.fill(); g.fillRect(76, 40, 16, 20); },
  dot(g) { g.beginPath(); g.arc(50, 50, 30, 0, 7); g.fill(); },
};
function grid(t, i) {
  const s = D.scenes[i], lt = t - s.s, out = clamp((s.e - t) / 0.3);
  const count = Math.max(1, +s.count || 1);
  let per = 1; while (count / per > 40) per *= 10;
  const n = Math.max(1, Math.round(count / per)), hl = s.highlight ? Math.max(1, Math.round(+s.highlight / per)) : 0;
  const cols = n <= 8 ? 4 : n <= 18 ? 6 : 8, size = (W - 2 * PADX) / cols, rows = Math.ceil(n / cols);
  const top = 560, ic = ICONS[s.icon] || ICONS.dot, sc = size / 100 * 0.78;
  for (let k = 0; k < n; k++) {
    const a = Math.min(eout((lt - 0.3 - 1.3 * k / n) / 0.3), out);
    if (a <= 0) continue;
    const x = PADX + (k % cols) * size, y = top + Math.floor(k / cols) * size * 0.82;
    const isHl = hl && k >= n - hl;
    ctx.save(); ctx.translate(x + size / 2, y + size / 2); ctx.scale(sc * (0.6 + 0.4 * a), sc * (0.6 + 0.4 * a)); ctx.translate(-50, -50);
    alpha(a * (isHl ? 1 : (hl ? 0.45 : 0.9))); ctx.fillStyle = isHl ? P.accent : '#e9ecef'; ic(ctx); ctx.restore();
  }
  const by = top + rows * size * 0.82 + 30;
  alpha(Math.min(clamp((lt - 1.2) / 0.4), out)); font(400, 28); ctx.fillStyle = P.dim; ctx.textBaseline = 'top';
  const cap = (per > 1 ? `1 icon = ${per.toLocaleString('en-US')}` : '') + (s.caption ? (per > 1 ? '  ·  ' : '') : '');
  ctx.fillText(cap, PADX, by);
  if (s.caption) { ctx.fillStyle = hl ? P.accent : P.dim; ctx.fillText(s.caption, PADX + ctx.measureText(cap).width, by); }
  ctx.textBaseline = 'alphabetic'; alpha(1);
}

// карта: дуга маршрута
const mapCache = {};
function mapView(pts) {
  let la0 = Math.min(...pts.map((p) => p.lat)), la1 = Math.max(...pts.map((p) => p.lat));
  let lo0 = Math.min(...pts.map((p) => p.lon)), lo1 = Math.max(...pts.map((p) => p.lon));
  const cl = Math.cos(THREE.MathUtils.degToRad((la0 + la1) / 2));
  const bw = W, bh = 720;
  let spanX = Math.max(8, (lo1 - lo0) * 1.5) * cl, spanY = Math.max(6, (la1 - la0) * 1.5);
  if (spanX / spanY > bw / bh) spanY = spanX * bh / bw; else spanX = spanY * bw / bh;
  const cx = (lo0 + lo1) / 2, cy = (la0 + la1) / 2;
  return { cx, cy, cl, sx: bw / spanX, top: 470, bh, f: (lon, lat) => [W / 2 + (lon - cx) * cl * (bw / spanX), 470 + bh / 2 - (lat - cy) * (bw / spanX)] };
}
function mapImage(key, mv) {
  if (mapCache[key]) return mapCache[key];
  const c = document.createElement('canvas'); c.width = W; c.height = mv.bh + 40;
  const g = c.getContext('2d'); g.translate(0, -mv.top + 20);
  g.strokeStyle = 'rgba(255,255,255,0.06)'; g.lineWidth = 1;
  for (let lo = -180; lo <= 180; lo += 10) { g.beginPath(); const [x] = mv.f(lo, 0); g.moveTo(x, 0); g.lineTo(x, H); g.stroke(); }
  for (let la = -80; la <= 80; la += 10) { g.beginPath(); const [, y] = mv.f(0, la); g.moveTo(0, y); g.lineTo(W, y); g.stroke(); }
  g.fillStyle = 'rgba(160,170,180,0.16)'; g.strokeStyle = 'rgba(255,255,255,0.35)'; g.lineWidth = 1.2;
  for (const poly of window.LAND || []) {
    g.beginPath(); poly.forEach(([lo, la], k) => { const [x, y] = mv.f(lo, la); k ? g.lineTo(x, y) : g.moveTo(x, y); }); g.closePath(); g.fill(); g.stroke();
  }
  const m = document.createElement('canvas'); m.width = W; m.height = c.height;   // мягкие края
  const mg = m.getContext('2d'); mg.drawImage(c, 0, 0); mg.globalCompositeOperation = 'destination-in';
  const gr = mg.createLinearGradient(0, 0, 0, c.height); gr.addColorStop(0, 'rgba(0,0,0,0)'); gr.addColorStop(0.12, '#000'); gr.addColorStop(0.88, '#000'); gr.addColorStop(1, 'rgba(0,0,0,0)');
  mg.fillStyle = gr; mg.fillRect(0, 0, W, c.height);
  return (mapCache[key] = m);
}
function map(t, i) {
  const s = D.scenes[i], pts = (s.points || []).filter((p) => isFinite(p.lat) && isFinite(p.lon)).slice(0, 5);
  if (pts.length < 1) return;
  const lt = t - s.s, out = clamp((s.e - t) / 0.3), a = Math.min(eout(lt / 0.5), out);
  const key = JSON.stringify(pts), mv = mapView(pts), img = mapImage(key, mv);
  alpha(a); ctx.drawImage(img, 0, mv.top - 20);
  const xy = pts.map((p) => mv.f(p.lon, p.lat));
  const seg = Math.max(1, xy.length - 1), prog = eio((lt - 0.4) / Math.min(2.4, (s.e - s.s) * 0.6)) * seg;
  ctx.strokeStyle = P.accent; ctx.lineWidth = 4; ctx.setLineDash([14, 10]); ctx.lineDashOffset = -t * 30;
  for (let k = 0; k < xy.length - 1; k++) {
    const f = clamp(prog - k); if (f <= 0) break;
    const [x0, y0] = xy[k], [x1, y1] = xy[k + 1], mx = (x0 + x1) / 2 - (y1 - y0) * 0.25, my = (y0 + y1) / 2 + (x1 - x0) * 0.25 - Math.hypot(x1 - x0, y1 - y0) * 0.15;
    ctx.beginPath(); ctx.moveTo(x0, y0);
    const N = 40; for (let j = 1; j <= N * f; j++) { const u = j / N; ctx.lineTo((1 - u) ** 2 * x0 + 2 * u * (1 - u) * mx + u * u * x1, (1 - u) ** 2 * y0 + 2 * u * (1 - u) * my + u * u * y1); }
    ctx.stroke();
  }
  ctx.setLineDash([]);
  xy.forEach(([x, y], k) => {
    const pa = Math.min(eout((prog - k + 0.3) / 0.3), out) * (k === 0 ? a : 1);
    if (pa <= 0) return;
    const endC = LOOK === 'deep' ? '#ff3b30' : P.accent;
    alpha(pa); ctx.fillStyle = k === xy.length - 1 ? endC : '#fff'; ctx.beginPath(); ctx.arc(x, y, LOOK === 'deep' && k === xy.length - 1 ? 13 : 9, 0, 7); ctx.fill();
    if (k === xy.length - 1) { ctx.strokeStyle = endC; ctx.lineWidth = 2; alpha(pa * (1 - ((t * 0.8) % 1))); ctx.beginPath(); ctx.arc(x, y, 12 + 40 * ((t * 0.8) % 1), 0, 7); ctx.stroke(); alpha(pa); }
    font(500, 30); ctx.fillStyle = P.text; const tw = ctx.measureText(pts[k].name || '').width;
    const near = xy.some(([x2, y2], j) => j < k && Math.hypot(x2 - x, y2 - y) < 220), dy = near ? 52 : 0;
    const lx = clamp(near ? x - tw - 18 : x + 18, 20, W - tw - 20);
    ctx.fillText(pts[k].name || '', lx, y - 18 + dy);
    if (pts[k].label) { font(400, 24); ctx.fillStyle = k === xy.length - 1 ? P.accent : P.dim; const lw = ctx.measureText(pts[k].label).width; ctx.fillText(pts[k].label, clamp(near ? x - lw - 18 : x + 18, 20, W - lw - 20), y + 34 + dy); }
  });
  alpha(1);
}

function timeline(t, i) {
  const s = D.scenes[i], lt = t - s.s, out = clamp((s.e - t) / 0.3);
  const y0 = +s.from, y1 = +s.to;
  if (!(y1 > y0)) return;
  const a = Math.min(eout((lt - 0.2) / 0.5), out), y = 720, x0 = PADX + 10, x1 = W - PADX - 10;
  const X = (yr) => lerp(x0, x1, (yr - y0) / (y1 - y0));
  alpha(a); ctx.fillStyle = '#fff'; ctx.fillRect(x0, y, (x1 - x0) * eout((lt - 0.2) / 0.8), 2);
  const step = (y1 - y0) > 40 ? 10 : (y1 - y0) > 12 ? 2 : 1;
  for (let yr = Math.ceil(y0 / step) * step; yr <= y1; yr += step) { ctx.fillRect(X(yr), y - 8, 2, 16); }
  font(400, 28); ctx.fillStyle = P.dim; ctx.fillText(String(y0), x0, y + 50);
  ctx.textAlign = 'right'; ctx.fillText(String(y1), x1, y + 50); ctx.textAlign = 'left';
  (s.marks || []).slice(0, 4).forEach((m, k) => {
    const ma = Math.min(eout((lt - 0.6 - 0.35 * k) / 0.35), out); if (ma <= 0) return;
    alpha(ma); const x = X(+m.year); ctx.fillStyle = '#fff'; ctx.fillRect(x - 1, y - 30 - 60 * (k % 2), 2, 30 + 60 * (k % 2));
    font(500, 28); ctx.fillStyle = P.text; const tw = ctx.measureText(m.label || '').width;
    const lx = clamp(x - tw / 2, 20, W - tw - 20);
    ctx.fillText(m.label || '', lx, y - 42 - 60 * (k % 2)); font(400, 24); ctx.fillStyle = P.dim; ctx.fillText(String(Math.floor(+m.year)), clamp(x - 25, 20, W - 80), y - 74 - 60 * (k % 2));
  });
  if (s.at) {
    const ma = Math.min(eout((lt - 0.5) / 0.4), out), x = lerp(x0, X(+s.at), eio((lt - 0.5) / 1.4));
    alpha(ma); ctx.fillStyle = P.accent; ctx.beginPath(); ctx.moveTo(x - 14, y - 26); ctx.lineTo(x + 14, y - 26); ctx.lineTo(x, y - 4); ctx.closePath(); ctx.fill();
    font(300, 64); ctx.fillText(String(Math.round(lerp(y0, +s.at, eio((lt - 0.5) / 1.4)))), clamp(x - 70, 20, W - 180), y + 120);
  }
  alpha(1);
}

function streaks(t) {   // тонкие линии скорости — для самолётов
  ctx.strokeStyle = '#fff'; ctx.lineWidth = 1.2;
  for (let k = 0; k < 9; k++) {
    const len = 160 + 220 * rnd(k + 40), sp = 900 + 700 * rnd(k + 41);
    const x = W + 200 - ((t * sp + rnd(k + 42) * 3000) % (W + 600)), y = 200 + rnd(k + 43) * (H - 400);
    alpha(0.10 + 0.12 * rnd(k + 44)); ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + len, y - len * 0.18); ctx.stroke();
  }
  alpha(1);
}
function particles(t) {
  ctx.fillStyle = '#fff';
  for (let k = 0; k < 70; k++) {
    const x = (rnd(k) * W + t * (8 + rnd(k + 9) * 22)) % W, y = (rnd(k + 3) * H + t * (rnd(k + 5) - 0.5) * 12 + H) % H;
    alpha(0.05 + 0.12 * rnd(k + 7)); ctx.beginPath(); ctx.arc(x, y, 1 + 1.6 * rnd(k + 11), 0, 7); ctx.fill();
  }
  alpha(1);
}

function noModelDecor(t) {
  const x = W / 2, y = 900;
  ctx.strokeStyle = '#fff';
  for (let k = 0; k < 4; k++) {
    alpha(0.12 + 0.05 * k); ctx.lineWidth = 1.5; ctx.setLineDash(k % 2 ? [4, 10] : []);
    ctx.beginPath(); ctx.arc(x, y, 140 + 70 * k, t * 0.2 * (k % 2 ? -1 : 1), t * 0.2 * (k % 2 ? -1 : 1) + Math.PI * (1.2 + 0.2 * k)); ctx.stroke();
  }
  ctx.setLineDash([]); alpha(1);
}

// ---------- башня: поворачивается редко и по делу (хозяин 03.12: «направо-налево весь ролик — тупо») ----------
// Начало: башня один раз наводится вперёд. Сцена про пушку/башню: медленно доворачивает на зрителя и замирает.
// Броня и попадание: лбом вперёд. В остальное время стоит неподвижно.
let TK = [], FIRE = [];
const DRIVE = /\b(speed|km\/h|kph|mph|engine|horse ?power|hp|diesel|drive|drivetrain|mobility|motor|moves?|moving|transmission|tracks?|terrain|road)\b/i;
function driveScene(s, i) {
  return model && model.L && !['armor', 'hit', 'map'].includes(s.type) && i !== D.scenes.length - 1 &&
    DRIVE.test([s.kicker, s.title, s.label, s.value, s.unit, s.tag, s.note].join(' '));
}
const GUNWORDS = /\b(gun|cannon|barrel|turret|firepower|fire|shell|calib|mm gun|autoloader|loader|rounds?)\b/i;
function turretKeys() {
  const K = [];
  let cur = 0, last = 0;
  const go = (t0, dur, y, e) => { if (Math.abs(y - cur) < 1 && !e) return; K.push({ t0, t1: t0 + dur, y, e }); cur = y; last = t0; };
  K.push({ t0: 0, t1: 0, y: 28, e: 0 }); cur = 28;   // старт: башня чуть в сторону…
  go(0.6, 2.6, 0, 2);                                 // …и наводится вперёд
  D.scenes.forEach((s, i) => {
    if (i === 0) return;
    const special = s.type === 'armor' || s.type === 'hit';
    const gunScene = s.type === 'model' && ((s.callouts || []).some((c) => ['gun', 'muzzle', 'turret'].includes(c.part)) || GUNWORDS.test(`${s.title} ${s.kicker}`));
    if (special) go(s.s + 0.1, 0.9, 0, 0);
    else if (gunScene && s.s - last > 22) {   // не чаще раза в ~20 с                  // наводится на зрителя (камера с +z → поворот в минус)
      // ствол встаёт поперёк взгляда камеры (чуть к зрителю) — видно и ствол, и откат, и вспышку
      const az = ((poseAt(i, Math.min(3.8, (s.e - s.s) * 0.5)).az % 360) + 540) % 360 - 180;
      let y0 = az; if (y0 > 90) y0 -= 180; if (y0 < -90) y0 += 180;   // поперёк взгляда, но не кормой вперёд
      const toCam = (y) => Math.sin(THREE.MathUtils.degToRad(az - y));
      let y = toCam(y0 - 22) > 0 ? y0 - 22 : y0 + 22;
      y = Math.max(-75, Math.min(75, y)); if (Math.abs(y) < 12) y = 12 * Math.sign(y || 1);
      go(s.s + 0.5, 2.8, y, 4);
      if (s.s + 3.8 < s.e - 1.0) FIRE.push(s.s + 3.8);   // навёлся — выстрел (откат, вспышка, дым)
    }
  });
  return K;
}
function turretAt(t) {
  let y = 0, e = 0;
  for (const k of TK) {
    if (t >= k.t1) { y = k.y; e = k.e; continue; }
    if (t > k.t0) { const q = eio((t - k.t0) / (k.t1 - k.t0)); y = lerp(y, k.y, q); e = lerp(e, k.e, q); }
    break;
  }
  return { y: THREE.MathUtils.degToRad(y), e: THREE.MathUtils.degToRad(e) };
}

// выстрел: вспышка у дула по направлению ствола + клубы дыма
function fireFx(t) {
  const A = model.anchors;
  if (!A.muzzle || !A.gun) return;
  for (const f of FIRE) {
    const u = t - f;
    if (u < 0 || u > 2.6) continue;
    const m = project(A.muzzle), g = project(A.gun);
    let dx = m.x - g.x, dy = m.y - g.y; const dl = Math.hypot(dx, dy) || 1; dx /= dl; dy /= dl;
    if (u < 0.18) {   // вспышка
      const k = 1 - u / 0.18, R = 70 + 200 * eout(u / 0.18);
      ctx.save(); ctx.translate(m.x + dx * R * 0.5, m.y + dy * R * 0.5); ctx.rotate(Math.atan2(dy, dx)); ctx.scale(1.9, 0.75);
      const gr = ctx.createRadialGradient(0, 0, 0, 0, 0, R);
      gr.addColorStop(0, 'rgba(255,255,235,1)'); gr.addColorStop(0.3, 'rgba(255,200,90,0.95)'); gr.addColorStop(1, 'rgba(255,110,30,0)');
      alpha(k); ctx.fillStyle = gr; ctx.beginPath(); ctx.arc(0, 0, R, 0, 7); ctx.fill(); ctx.restore(); alpha(1);
    }
    for (let j = 0; j < 9; j++) {   // дым вылетает вперёд, тормозит и расходится
      const d = (40 + 260 * rnd(j + 5)) * (1 - Math.exp(-u * 3)), sp = (rnd(j + 9) - 0.5) * 120 * u;
      const x = m.x + dx * d - dy * sp, y = m.y + dy * d + dx * sp - 18 * u * u, r = 20 + 70 * u * (0.6 + rnd(j));
      const a = 0.32 * Math.min(1, u / 0.08) * (1 - u / 2.6);
      const gr = ctx.createRadialGradient(x, y, 0, x, y, r);
      gr.addColorStop(0, 'rgba(205,200,190,1)'); gr.addColorStop(1, 'rgba(205,200,190,0)');
      alpha(a); ctx.fillStyle = gr; ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.fill();
    }
    alpha(1);
  }
}
// ход: линии скорости вдоль корпуса и пыль из-под гусениц
function driveFx(t, i) {
  const s = D.scenes[i], a = LOOK === 'outdoor' ? 1 : Math.min(eout((t - s.s) / 0.6), clamp((s.e - t) / 0.5));
  if (a <= 0) return;
  const c = project(new THREE.Vector3(0, 0.55, 0)), f = project(new THREE.Vector3(1, 0.55, 0));
  let dx = f.x - c.x, dy = f.y - c.y; const dl = Math.hypot(dx, dy);
  if (dl > 4 && LOOK !== 'outdoor') {   // линии бегут назад вдоль корпуса (на местности скорость видна по земле)
    dx /= dl; dy /= dl;
    ctx.strokeStyle = '#fff'; ctx.lineWidth = 1.4;
    for (let k = 0; k < 16; k++) {
      const len = 160 + 260 * rnd(k + 70), sp = 1300 + 900 * rnd(k + 71), span = W + H;
      const u = ((t * sp + rnd(k + 72) * span) % span) - span / 2, off = (rnd(k + 73) - 0.5) * H * 0.9;
      const x = W / 2 - dx * u - dy * off, y = 960 - dy * u + dx * off;
      alpha(a * (0.07 + 0.1 * rnd(k + 74))); ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + dx * len, y + dy * len); ctx.stroke();
    }
  }
  const y0 = 0.55 - model.Hh / 2, hw = model.halfW;
  for (const side of [-1, 1]) for (let j = 0; j < 12; j++) {   // пыль у кормы
    const age = ((t + j * 0.13 + (side > 0 ? 0.06 : 0)) % 1.6), q = new THREE.Vector3(-model.L * 0.45 - age * 2.4, y0 + 0.12 + age * 0.7, side * hw * 0.85 + (rnd(j) - 0.5) * age);
    const p = project(q), r = Math.max(6, pixelRadius(q, 0.25 + age * 0.9));
    const gr = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, r);
    gr.addColorStop(0, 'rgba(190,170,140,1)'); gr.addColorStop(1, 'rgba(190,170,140,0)');
    alpha(a * 0.26 * (1 - age / 1.6) * Math.min(1, age / 0.15)); ctx.fillStyle = gr; ctx.beginPath(); ctx.arc(p.x, p.y, r, 0, 7); ctx.fill();
  }
  alpha(1);
}

// ---------- броня: разрез и попадание ----------
const PLATE_NAMES = { turret_front: 'turret front', hull_front: 'upper hull front', lower_front: 'lower hull front',
  hull_side: 'hull side', turret_side: 'turret side', hull_rear: 'rear', roof: 'roof' };
function plateFor(s) {
  const P0 = (model && model.plates) || {};
  return P0[s.plate] || P0.hull_front || P0.turret_front || null;
}
function platePath(g, th, grow) {
  const o = g.pts.map((p) => project(p));
  const inn = g.pts.map((p, j) => project(p.clone().addScaledVector(g.n[j], -th * grow)));
  ctx.beginPath(); o.forEach((p, j) => (j ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
  for (let j = inn.length - 1; j >= 0; j--) ctx.lineTo(inn[j].x, inn[j].y);
  ctx.closePath();
}
function drawPlate(g, th, grow, a) {
  ctx.save(); alpha(a); ctx.shadowColor = P.accent; ctx.shadowBlur = 26; ctx.fillStyle = P.accent;
  platePath(g, th, grow); ctx.fill(); ctx.restore();
  alpha(a * 0.9); ctx.strokeStyle = '#fff'; ctx.lineWidth = 2; platePath(g, th, grow); ctx.stroke(); alpha(1);
}
function shadowText(on) { ctx.shadowColor = on ? 'rgba(0,0,0,0.9)' : 'transparent'; ctx.shadowBlur = on ? 14 : 0; }
// подпись листа: «240 mm» крупно + что это мелко, с линией-выноской
function plateLabel(px, py, ex, ey, big, small, a) {
  alpha(a * 0.9); ctx.strokeStyle = '#fff'; ctx.lineWidth = 2;
  ctx.beginPath(); ctx.moveTo(px, py); ctx.lineTo(ex, ey); ctx.stroke();
  ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.arc(px, py, 6, 0, 7); ctx.fill();
  font(600, 54); const bw = ctx.measureText(big).width; font(400, 28); const sw = ctx.measureText(small).width;
  const x = clamp(ex - (bw + 14 + sw) / 2, PADX, W - PADX - bw - 14 - sw);
  shadowText(true); alpha(a); ctx.textBaseline = 'middle';
  font(600, 54); ctx.fillStyle = P.text; ctx.fillText(big, x, ey + (ey < py ? -30 : 30));
  font(400, 28); ctx.fillStyle = P.accent; ctx.fillText(small, x + bw + 14, ey + (ey < py ? -26 : 34));
  shadowText(false); ctx.textBaseline = 'alphabetic'; alpha(1);
}
function armorScene(t, i) {
  const s = D.scenes[i], lt = t - s.s, out = clamp((s.e - t) / 0.3), list = s.plates || [];
  const c = project(new THREE.Vector3(0, 0.55, 0));
  let nUp = 0, nDown = 0;
  const geo = list.filter((pl) => model.plates && model.plates[pl.part]);
  const ys = geo.map((pl) => project(model.plates[pl.part].mid).y);
  list.forEach((pl, k) => {
    const g = model.plates && model.plates[pl.part];
    const st = 1.0 + 0.6 * k, a = Math.min(clamp((lt - st) / 0.4), out);
    if (a <= 0) return;
    const big = `${pl.mm} mm`, small = (pl.label || PLATE_NAMES[pl.part] || pl.part) + (pl.angle != null ? ` · ${Math.round(pl.angle)}°` : '');
    if (g) {
      drawPlate(g, pl.mm / 1000 * model.upm, eout((lt - st) / 0.7), a);
      const m = project(g.mid), up = m.y < c.y - 20 && m.y <= Math.min(...ys);
      const ey = up ? Math.min(m.y - 150, 760) - 120 * nUp++ : Math.max(m.y + 170, 1150) + 105 * nDown++;
      plateLabel(m.x, m.y, clamp(m.x - 120, PADX + 160, W - PADX - 160), clamp(ey, 560, 1262), big, small, a);
    } else {   // борт в продольном разрезе не виден — цифра строкой под танком
      const ey = clamp(Math.max(c.y + 300, 1150) + 105 * nDown++, 560, 1262);
      alpha(a); shadowText(true); ctx.textBaseline = 'middle';
      font(600, 54); ctx.fillStyle = P.text; ctx.fillText(big, PADX, ey);
      const bw = ctx.measureText(big).width; font(400, 28); ctx.fillStyle = P.accent; ctx.fillText(small, PADX + bw + 14, ey + 4);
      shadowText(false); ctx.textBaseline = 'alphabetic'; alpha(1);
    }
  });
  // плашка «CUTAWAY» у среза
  const ca = Math.min(clamp((lt - 0.6) / 0.4), out);
  if (ca > 0) {
    alpha(ca * 0.9); font(700, 24, MONO); ctx.fillStyle = P.accent; ctx.textBaseline = 'top';
    ctx.fillText('◢ CUTAWAY · ARMOR TO SCALE', PADX, 520); ctx.textBaseline = 'alphabetic'; alpha(1);
  }
}

const HIT = { T0: 0.8, PER: 3.4, FL: 0.55, SPD: 24 };
function shotStarts(s) {
  const dur = s.e - s.s, out = [HIT.T0];
  for (let k = 1; k < 3; k++) { const ts = HIT.T0 + k * HIT.PER; if (ts + HIT.FL + 1.1 < dur) out.push(ts); }
  return out;
}
function hitShake(lt) {
  const s = D.scenes.find((x) => x.type === 'hit' && x.s <= D.T);   // одинаковые константы для всех сцен
  let k = 0;
  for (const ts of [HIT.T0, HIT.T0 + HIT.PER, HIT.T0 + 2 * HIT.PER]) { const u = lt - ts - HIT.FL; if (u >= 0 && u < 0.3) k = 0.07 * (1 - u / 0.3); }
  return s ? k : 0;
}
function streak(a3, b3, wHead, col, a) {
  const p = project(a3), q = project(b3);
  const gr = ctx.createLinearGradient(p.x, p.y, q.x, q.y);
  gr.addColorStop(0, 'rgba(255,200,120,0)'); gr.addColorStop(1, col);
  alpha(a); ctx.strokeStyle = gr; ctx.lineWidth = wHead; ctx.lineCap = 'round';
  ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(q.x, q.y); ctx.stroke(); ctx.lineCap = 'butt';
  ctx.save(); ctx.shadowColor = P.accent; ctx.shadowBlur = 30; ctx.fillStyle = '#fff8e0';
  ctx.beginPath(); ctx.arc(q.x, q.y, wHead * 0.9, 0, 7); ctx.fill(); ctx.restore(); alpha(1);
}
function hitScene(t, i) {
  const s = D.scenes[i], lt = t - s.s, out = clamp((s.e - t) / 0.3), g = plateFor(s);
  if (!g) return;
  const th = s.mm / 1000 * model.upm, ang = s.angle != null ? s.angle : g.angle;
  const a0 = Math.min(eout((lt - 0.2) / 0.5), out);
  drawPlate(g, th, 1, a0);
  const hp = g.mid.clone(), n = g.nmid.clone();
  const din = new THREE.Vector3(-1, -0.05, 0).normalize();
  const r = din.clone().addScaledVector(n, -2 * din.dot(n)); r.y = Math.max(r.y, 0.3); r.normalize();
  // траектория пунктиром — видно, откуда летит
  const pa = Math.min(clamp((lt - 0.3) / 0.4), out) * 0.55, from = project(hp.clone().addScaledVector(din, -16)), hpp = project(hp);
  alpha(pa); ctx.strokeStyle = P.accent; ctx.lineWidth = 2; ctx.setLineDash([10, 12]); ctx.lineDashOffset = -t * 60;
  ctx.beginPath(); ctx.moveTo(from.x, from.y); ctx.lineTo(hpp.x, hpp.y); ctx.stroke(); ctx.setLineDash([]); alpha(1);
  const starts = shotStarts(s);
  ctx.save(); ctx.beginPath(); ctx.rect(0, 545, W, H - 545); ctx.clip();
  starts.forEach((ts, k) => {
    const u = lt - ts;
    if (u < 0 || u > HIT.FL + 1.3) return;
    if (u < HIT.FL) {   // полёт к броне
      const head = hp.clone().addScaledVector(din, -HIT.SPD * (HIT.FL - u));
      streak(head.clone().addScaledVector(din, -Math.min(3.2, HIT.SPD * u)), head, 9, 'rgba(255,214,140,1)', out);
      return;
    }
    const v = u - HIT.FL;
    if (v < 0.45) {   // вспышка удара
      const R = 40 + 260 * eout(v / 0.45);
      const gr = ctx.createRadialGradient(hpp.x, hpp.y, 0, hpp.x, hpp.y, R);
      gr.addColorStop(0, 'rgba(255,250,230,1)'); gr.addColorStop(0.25, 'rgba(255,190,90,0.85)'); gr.addColorStop(1, 'rgba(255,120,40,0)');
      alpha((1 - v / 0.45) * out); ctx.fillStyle = gr; ctx.beginPath(); ctx.arc(hpp.x, hpp.y, R, 0, 7); ctx.fill(); alpha(1);
    }
    if (v < 0.9) {   // искры: веером вдоль отскока и по листу
      for (let j = 0; j < 26; j++) {
        const sp = 3 + 7 * rnd(j + 31 * k), aj = (rnd(j + 7 + 31 * k) - 0.5) * 2.2;
        const d = r.clone().applyAxisAngle(new THREE.Vector3(0, 0, 1), aj).add(new THREE.Vector3(0, 0, (rnd(j + 3) - 0.5) * 0.8));
        const p1 = hp.clone().addScaledVector(d, sp * v); p1.y -= 4.5 * v * v;
        const p0 = hp.clone().addScaledVector(d, sp * Math.max(0, v - 0.06)); p0.y -= 4.5 * Math.max(0, v - 0.06) ** 2;
        const q0 = project(p0), q1 = project(p1);
        alpha((1 - v / 0.9) * out); ctx.strokeStyle = j % 3 ? '#ffd27a' : '#fff'; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.moveTo(q0.x, q0.y); ctx.lineTo(q1.x, q1.y); ctx.stroke();
      }
      alpha(1);
    }
    if (v < 1.3) {   // рикошет: снаряд уходит вверх
      const d = HIT.SPD * 0.7 * v, head = hp.clone().addScaledVector(r, d);
      streak(hp.clone().addScaledVector(r, Math.max(0, d - 3.2)), head, 8, 'rgba(255,214,140,1)', (1 - v / 1.3) * out);
    }
    if (k === 0 && v > 0.12) {   // надпись RICOCHET
      const ta = Math.min(clamp((v - 0.12) / 0.2), clamp((lt - (HIT.T0 + HIT.FL + 2.4)) * -2), out);
      const q = project(hp.clone().addScaledVector(r, 2.2));
      if (ta > 0) {
        ctx.save(); ctx.translate(clamp(q.x + 40, PADX, W - 380), clamp(q.y, 640, 820)); ctx.rotate(-0.08);
        const sc = 1 + 0.25 * (1 - eout((v - 0.12) / 0.25)); ctx.scale(sc, sc);
        alpha(ta); shadowText(true); font(800, 64); ctx.fillStyle = P.accent; ctx.fillText('RICOCHET!', 0, 0); shadowText(false);
        ctx.restore(); alpha(1);
      }
    }
  });
  ctx.restore();
  // после первого удара: угол листа и толщина на пути снаряда
  const la = Math.min(clamp((lt - (HIT.T0 + HIT.FL + 0.35)) / 0.4), out);
  if (la > 0) {
    const tg = new THREE.Vector3(-n.y, n.x, 0); if (tg.y < 0) tg.negate();   // вдоль листа вверх
    const vt = project(hp.clone().add(new THREE.Vector3(0, 1.7, 0))), pt = project(hp.clone().addScaledVector(tg, 1.7));
    alpha(la * 0.85); ctx.strokeStyle = '#fff'; ctx.lineWidth = 2; ctx.setLineDash([6, 8]);
    ctx.beginPath(); ctx.moveTo(hpp.x, hpp.y); ctx.lineTo(vt.x, vt.y); ctx.stroke(); ctx.setLineDash([]);
    const a1 = Math.atan2(vt.y - hpp.y, vt.x - hpp.x), a2 = Math.atan2(pt.y - hpp.y, pt.x - hpp.x), R = Math.hypot(vt.x - hpp.x, vt.y - hpp.y) * 0.62;
    ctx.strokeStyle = P.accent; ctx.lineWidth = 4; ctx.beginPath(); ctx.arc(hpp.x, hpp.y, R, Math.min(a1, a2), Math.max(a1, a2)); ctx.stroke();
    const am = (a1 + a2) / 2;
    alpha(la); shadowText(true); font(700, 50); ctx.fillStyle = P.accent; ctx.textBaseline = 'middle';
    ctx.fillText(`${Math.round(ang)}°`, hpp.x + Math.cos(am) * (R + 18) - 10, hpp.y + Math.sin(am) * (R + 30));
    // толщина на пути снаряда (по горизонтали через лист)
    const los = Math.round(s.mm / Math.cos(THREE.MathUtils.degToRad(Math.min(ang, 80))));
    const e1 = project(hp.clone().addScaledVector(din, th / Math.cos(THREE.MathUtils.degToRad(Math.min(ang, 80)))));
    ctx.strokeStyle = '#fff'; ctx.lineWidth = 3; ctx.beginPath(); ctx.moveTo(hpp.x, hpp.y); ctx.lineTo(e1.x, e1.y); ctx.stroke();
    // сводка справа сверху
    const x = W - PADX, y = 1196;
    ctx.textAlign = 'right';
    font(600, 58); ctx.fillStyle = P.text; ctx.fillText(`${s.mm} mm at ${Math.round(ang)}°`, x, y);
    font(500, 34); ctx.fillStyle = P.accent; ctx.fillText(`≈ ${los} mm in the shell's path`, x, y + 52);
    if (s.shell) { font(400, 26); ctx.fillStyle = P.dim; ctx.fillText(s.shell, x, y - 62); }
    ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic'; shadowText(false); alpha(1);
  }
  alpha(Math.min(clamp((lt - 0.4) / 0.4), out) * 0.9); font(700, 24, MONO); ctx.fillStyle = '#7fc4ff'; ctx.textBaseline = 'top';
  ctx.fillText('◢ X-RAY · FRONT ARMOR', PADX, 520); ctx.textBaseline = 'alphabetic'; alpha(1);
}

// ---------- кадр ----------
// ======================= ОБРАЗЫ: «студия» (самолёты) и «глубина» (подлодки) =======================
// Киль немецкого самолёта 1933–45: эмблему на руле закрашиваем цветом корпуса (метка вершин aFin, без чужих текстур)
// хвост самолёта — тот конец, у которого (не у самого края, а в 4–16 % длины) широкое горизонтальное оперение; у носа — узкий капот
function tailAtPlusX(pts) {
  const bb = new THREE.Box3().setFromPoints(pts), L = bb.max.x - bb.min.x;
  const zext = (a, b) => { let lo = 1e9, hi = -1e9; for (const v of pts) if (v.x >= a && v.x <= b) { lo = Math.min(lo, v.z); hi = Math.max(hi, v.z); } return hi > lo ? hi - lo : 0; };
  return zext(bb.max.x - 0.16 * L, bb.max.x - 0.04 * L) > zext(bb.min.x + 0.04 * L, bb.min.x + 0.16 * L);
}
function finMask(root, M, kind, rear = 0) {   // атрибут aNP = точка в системе модели (w = 2) + зона киля; закраска — точно по пикселям
  const pts = ptsUnder(root, M, 9000), bb = new THREE.Box3().setFromPoints(pts), sz = SZ(bb), L = Math.max(sz.x, sz.z);
  const rearMin = rear ? rear < 0 : !tailAtPlusX(pts);
  const x0 = rearMin ? bb.min.x + 0.17 * L : bb.max.x - 0.17 * L, y0 = bb.min.y + (bb.max.y - bb.min.y) * 0.3, zw = 0.07 * L, zc = CT(bb).z;
  root.updateMatrixWorld(true);
  const cols = [];
  root.traverse((o) => {
    if (!o.isMesh || !o.geometry.attributes.position) return;
    const pos = o.geometry.attributes.position, a = new Float32Array(pos.count * 4), v = new THREE.Vector3(), mw = new THREE.Matrix4().multiplyMatrices(M, o.matrixWorld);
    let n = 0;
    for (let j = 0; j < pos.count; j++) { v.fromBufferAttribute(pos, j).applyMatrix4(mw); a.set([v.x, v.y, v.z, 2], j * 4); if ((rearMin ? v.x < x0 : v.x > x0) && v.y > y0 && Math.abs(v.z - zc) < zw) n++; }
    o.geometry.setAttribute('aNP', new THREE.BufferAttribute(a, 4));   // все детали: наклейка бывает отдельным куском
    [].concat(o.material).forEach((m) => { if (m.transparent) m.defines = { ...(m.defines || {}), FIN_DECAL: '' }; cols.push(m); });   // прозрачная наклейка в зоне киля — не рисуем
  });
  return { cols, box: new THREE.Vector4(x0, y0, zw, zc), dir: rearMin ? -1 : 1 };
}
const FIN_FRAG = 'bool finZone = vNP.w > 1.5 && vNP.y > uFinBox.y && abs(vNP.z - uFinBox.w) < uFinBox.z && (uFinDir < 0.0 ? vNP.x < uFinBox.x : vNP.x > uFinBox.x);\n if (finZone) diffuseColor.rgb = uFinCol;\n#ifdef FIN_DECAL\n if (finZone) discard;\n#endif';
// эмблема бывает и в карте затенения/нормалей/свечения — в зоне киля их выключаем
const finWrap = (f) => f.replace('#include <normal_fragment_maps>', 'if (!finZone) {\n#include <normal_fragment_maps>\n}')
  .replace('#include <emissivemap_fragment>', 'if (!finZone) {\n#include <emissivemap_fragment>\n}')
  .replace('#include <aomap_fragment>', 'if (!finZone) {\n#include <aomap_fragment>\n}')
  .replace('#include <metalnessmap_fragment>', '#include <metalnessmap_fragment>\n if (finZone) { roughnessFactor = 0.75; metalnessFactor = 0.0; }')
  .replace('#include <dithering_fragment>', '#include <dithering_fragment>\n if (finZone) gl_FragColor.rgb = pow(uFinCol, vec3(1.0 / 2.2)) * 0.95;');   // киль ровного цвета: рельеф эмблемы не проступает
function finPatch(m, col, fm) {   // для моделей 3D-истории (у них свой материал без patchMat)
  if (m.userData.finP) return; m.userData.finP = true;
  const u = { uFinCol: { value: new THREE.Color(col) }, uFinBox: { value: fm.box }, uFinDir: { value: fm.dir } };
  m.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, u);
    sh.vertexShader = 'attribute vec4 aNP; varying vec4 vNP;\n' + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n vNP = aNP;');
    sh.fragmentShader = finWrap('uniform vec3 uFinCol; uniform vec4 uFinBox; uniform float uFinDir; varying vec4 vNP;\n' + sh.fragmentShader.replace('#include <map_fragment>', '#include <map_fragment>\n ' + FIN_FRAG));
  };
  m.customProgramCacheKey = () => 'fin'; m.needsUpdate = true;
}
const nazi = (country, year) => /germ|deutsch|reich|luftwaffe/i.test(String(country || '')) && (+year || 1940) >= 1933 && (+year || 1940) <= 1945;
function radialTex(stops, color = true) {
  const c = document.createElement('canvas'); c.width = c.height = 256;
  const g = c.getContext('2d'), gr = g.createRadialGradient(128, 128, 0, 128, 128, 128);
  stops.forEach(([o, col]) => gr.addColorStop(o, col)); g.fillStyle = gr; g.fillRect(0, 0, 256, 256);
  const tx = new THREE.CanvasTexture(c); if (color) tx.colorSpace = THREE.SRGBColorSpace;
  return tx;
}
function addSprite(parent, map, x, y, z, sc) {
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map, blending: THREE.AdditiveBlending, depthWrite: false, transparent: true, fog: false }));
  sp.position.set(x, y, z); sp.scale.setScalar(sc); sp.userData.s0 = sc; parent.add(sp);
  return sp;
}
function densePts(max = 24000) {   // точки поверхности модели в её системе координат (группа в покое)
  model.group.updateMatrixWorld(true);
  const ms = []; model.group.traverse((o) => { if (o.isMesh && o.geometry && o.geometry.attributes.position && !o.userData.fxProp) ms.push(o); });
  const inv = new THREE.Matrix4().copy(model.group.matrixWorld).invert(), out = [];
  for (const o of ms) {
    const pos = o.geometry.attributes.position, st = Math.max(1, Math.floor(pos.count * ms.length / max));
    const m = new THREE.Matrix4().multiplyMatrices(inv, o.matrixWorld);
    for (let j = 0; j < pos.count; j += st) out.push(new THREE.Vector3().fromBufferAttribute(pos, j).applyMatrix4(m));
  }
  return out;
}
const shortName = (n) => { const m = String(n || '').match(/\b[A-Za-z]{1,4}[- ]?\d{1,3}[A-Za-z]{0,2}\b/); return m ? m[0].replace(' ', '-') : String(n || '').split(/\s+/)[0]; };
function sceneLabel(i) {   // модификация держится, пока другая сцена её не сменит
  for (let j = i; j >= 0; j--) if (D.scenes[j].variant) return D.scenes[j].variant;
  return D.subject.label || shortName(D.subject.name);
}

function buildMissile(len) {
  const g = new THREE.Group(), r = len * 0.042;
  const mat = new THREE.MeshStandardMaterial({ color: 0xe4e7ea, roughness: 0.35, metalness: 0.25 });
  const dark = new THREE.MeshStandardMaterial({ color: 0x2c3035, roughness: 0.5, metalness: 0.3 });
  const body = new THREE.Mesh(new THREE.CylinderGeometry(r, r, len * 0.8, 18), mat); body.rotation.z = Math.PI / 2; g.add(body);
  const nose = new THREE.Mesh(new THREE.ConeGeometry(r, len * 0.2, 18), mat); nose.rotation.z = -Math.PI / 2; nose.position.x = len * 0.5; g.add(nose);
  const band = new THREE.Mesh(new THREE.CylinderGeometry(r * 1.03, r * 1.03, len * 0.035, 18), dark); band.rotation.z = Math.PI / 2; band.position.x = len * 0.3; g.add(band);
  for (const [fx, fl, fh] of [[-0.33, 0.16, 0.1], [0.08, 0.12, 0.075]]) {
    for (let k = 0; k < 4; k++) {
      const f = new THREE.Mesh(new THREE.BoxGeometry(len * fl, len * fh, len * 0.006), mat);
      const piv = new THREE.Group(); piv.rotation.x = k * Math.PI / 2 + Math.PI / 4; f.position.set(0, r + len * fh / 2, 0);
      piv.add(f); piv.position.x = len * fx; g.add(piv);
    }
  }
  g.traverse((o) => { o.userData.fxProp = true; });
  return g;
}

function setupLook() {
  if (LOOK.startsWith('story')) return;
  if (!model || !model.samples) LOOK = '';
  if (!LOOK) return;
  const sj = D.subject, pr = sj.params || {}, L = model.L || 10, Hh = model.Hh || 2;
  const pts = densePts();
  let minX = Infinity, maxX = -Infinity; for (const v of pts) { minX = Math.min(minX, v.x); maxX = Math.max(maxX, v.x); }
  LK.pts = pts; LK.minX = minX; LK.maxX = maxX;
  if (LOOK === 'studio') {
    LK.floorY = 0.55 - Hh / 2 - Math.max(0.7, Hh * 0.3);
    const am = radialTex([[0, '#fff'], [0.3, '#ccc'], [0.7, '#333'], [1, '#000']], false);
    const fm = new THREE.MeshBasicMaterial({ map: radialTex([[0, '#34383d'], [0.25, '#1c1e21'], [1, '#0b0c0d']]), transparent: true, opacity: 0.86, alphaMap: am });   // тёмный пол без бликов, отражение сквозь него
    LK.floor = new THREE.Mesh(new THREE.PlaneGeometry(110, 110), fm); LK.floor.rotation.x = -Math.PI / 2; LK.floor.position.y = LK.floorY;
    scene3.add(LK.floor);
    LK.grid = new THREE.GridHelper(110, 110, 0x7a828b, 0x454b52);
    [].concat(LK.grid.material).forEach((m) => { m.transparent = true; m.opacity = 0.16; m.depthWrite = false; });
    LK.grid.position.y = LK.floorY + 0.01; scene3.add(LK.grid);
    scene3.fog = new THREE.Fog(0x1c1e21, 30, 80);
    for (const m of MATS) {   // глянец: меньше шероховатость, сильнее отражения студии
      if (m.roughness !== undefined) { m.roughness = Math.min(1, (m.roughness ?? 1) * 0.5); m.envMapIntensity = 1.7; m.metalness = Math.max(m.metalness || 0, 0.12); m.needsUpdate = true; }
    }
    // форсаж: реактивный самолёт после 1950 — пламя с «бриллиантами» из сопел
    const y = +sj.year || 0, jet = /jet/i.test(String(pr.engine_type || '')) || (y >= 1950 && !/prop/i.test(String(pr.engine_type || '')));
    if (sj.kind === 'plane' && jet && y >= 1950) {
      // сопла: самый задний ПЛОТНЫЙ срез у оси (кольца сопел — много вершин); конец хвостовой балки и киль — редкие точки
      const SL = 0.02 * L, slices = [];
      for (let k = 0; k < 18; k++) {
        const x0 = minX + k * SL, sl = pts.filter((v) => v.x >= x0 && v.x < x0 + SL && Math.abs(v.z) < 0.09 * L && v.y < 0.55 + 0.15 * Hh);
        slices.push({ x0, sl });
      }
      const maxN = Math.max(...slices.map((q) => q.sl.length));
      const dense = slices.find((q) => q.sl.length > 0.3 * maxN && q.sl.length > 20);
      const rear = dense ? dense.sl : [];
      if (rear.length > 8) {
        const nx = dense.x0, ring = rear;
        const ys = ring.map((v) => v.y).sort((a, b) => a - b), ny = (ys[Math.floor(ys.length * 0.1)] + ys[Math.floor(ys.length * 0.9)]) / 2;
        const zs = ring.map((v) => v.z), zw = Math.max(...zs) - Math.min(...zs);
        const twin = (+pr.engines || 1) >= 2 && zw > 0.04 * L, off = twin ? zw * 0.25 : 0, nzc = (Math.max(...zs) + Math.min(...zs)) / 2;
        const ov = sj.nozzle;   // ручная поправка из models.json: [x, y, z-смещение] в долях длины
        const N = ov ? new THREE.Vector3(ov[0] * L, 0.55 + ov[1] * L, 0) : new THREE.Vector3(nx, ny, nzc);
        const zo = ov ? ov[2] * L : off;
        const glow = radialTex([[0, 'rgba(255,255,255,1)'], [0.18, 'rgba(255,214,140,0.95)'], [0.45, 'rgba(255,120,40,0.4)'], [1, 'rgba(255,70,0,0)']]);
        const blue = radialTex([[0, 'rgba(235,245,255,1)'], [0.3, 'rgba(140,180,255,0.65)'], [1, 'rgba(70,100,255,0)']]);
        const rN = Math.max(0.16, Math.min(0.42, Hh * 0.1));
        for (const dz of twin ? [-zo, zo] : [0]) {
          const g = new THREE.Group(); g.position.set(N.x, N.y, N.z + dz); g.userData.fxProp = true;
          addSprite(g, glow, -0.05, 0, 0, rN * 4.2);
          addSprite(g, blue, -0.1, 0, 0, rN * 2.2);
          for (let k = 1; k <= 6; k++) addSprite(g, k % 2 ? blue : glow, -k * rN * 1.25, 0, 0, rN * (3.2 - 0.36 * k));
          model.group.add(g); LK.ab.push(g);
        }
      }
    }
    if (D.scenes.some((s) => s.fx === 'pair')) {   // ведомый: копия той же модели (без ракеты)
      LK.wing = model.group.clone(true); LK.wing.visible = false; scene3.add(LK.wing);
    }
    if (D.scenes.some((s) => s.fx === 'missile')) {
      const len = L * 0.19, mx = buildMissile(len);
      const mid = pts.filter((v) => Math.abs(v.x - 0.02 * L) < 0.08 * L && v.z > 0.12 * model.halfW * 2 && v.z < 0.45 * model.halfW * 2);
      const my = mid.length ? Math.min(...mid.map((v) => v.y)) : 0.55 - Hh * 0.3;
      mx.position.set(0.02 * L, my - len * 0.07, Math.min(model.halfW * 0.5, L * 0.18));
      LK.missile = { g: mx, home: mx.position.clone(), len, flame: addSprite(mx, radialTex([[0, 'rgba(255,255,240,1)'], [0.25, 'rgba(255,200,90,0.9)'], [1, 'rgba(255,90,0,0)']]), -len * 0.52, 0, 0, len * 0.38) };
      LK.missile.flame.visible = false;
      model.group.add(mx);
    }
  }
  if (LOOK === 'outdoor') {   // техника на местности: поле, деревья, небо, солнце с тенями; танк едет, мир бежит назад
    LK.floorY = 0.55 - Hh / 2;
    const set = storySet('field'); set.visible = true; set.position.y = LK.floorY; LK.world = set;
    const k = SKY.field; scene3.fog = new THREE.Fog(k.fog, 140, 650);
    STY.sun.color.setHex(k.sun); STY.sun.intensity = k.sunI; STY.hemi.color.setHex(k.hemiS); STY.hemi.groundColor.setHex(k.hemiG); STY.hemi.intensity = k.hemiI + 0.2;
    bgBase.getContext('2d').drawImage(storyBg('field'), 0, 0); clouds = [];
    model.group.traverse((o) => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
    LK.v = (+D.subject.speed || 2.6);   // м/с в «метрах» сцены (модель ≈ 10 м)
    const blob = new THREE.Mesh(new THREE.PlaneGeometry((model.L || 10) * 1.15, (model.halfW || 2) * 2 * 1.7),   // контактная тень: танк стоит на земле
      new THREE.MeshBasicMaterial({ map: radialTex([[0, 'rgba(0,0,0,0.75)'], [0.55, 'rgba(0,0,0,0.45)'], [1, 'rgba(0,0,0,0)']]), transparent: true, depthWrite: false }));
    blob.rotation.x = -Math.PI / 2; blob.position.y = LK.floorY + 0.03; scene3.add(blob);
  }
  if (LOOK === 'deep') {
    LK.floorY = 0.55 - Hh / 2 - 4.2;
    scene3.fog = new THREE.FogExp2(0x0e4652, 0.021);
    // дно: холмы и камни (своя процедурная геометрия), каустика сверху
    const G = new THREE.PlaneGeometry(240, 240, 150, 150); G.rotateX(-Math.PI / 2);
    const pos = G.attributes.position, col = new Float32Array(pos.count * 3), c0 = new THREE.Color(0x4f5a47), c1 = new THREE.Color(0x1c2624);
    const n2 = (x, z) => { const ix = Math.floor(x), iz = Math.floor(z), fx = x - ix, fz = z - iz, h = (a, b) => rnd(a * 57 + b * 131 + 7);
      const u = fx * fx * (3 - 2 * fx), w = fz * fz * (3 - 2 * fz);
      return lerp(lerp(h(ix, iz), h(ix + 1, iz), u), lerp(h(ix, iz + 1), h(ix + 1, iz + 1), u), w); };
    for (let k = 0; k < pos.count; k++) {
      const x = pos.getX(k), z = pos.getZ(k);
      const h = 1.6 * n2(x * 0.06 + 50, z * 0.06 + 50) + 0.6 * n2(x * 0.22, z * 0.22) + 0.18 * n2(x * 0.9, z * 0.9);
      pos.setY(k, h - 1.2);
      const c = c1.clone().lerp(c0, clamp((h - 0.5) / 1.6)); col.set([c.r, c.g, c.b], k * 3);
    }
    G.setAttribute('color', new THREE.BufferAttribute(col, 3)); G.computeVertexNormals();
    const sm = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 1, metalness: 0, flatShading: true });
    patchCaus(sm);
    LK.seabed = new THREE.Mesh(G, sm); LK.seabed.position.y = LK.floorY; scene3.add(LK.seabed);
    const rm = new THREE.MeshStandardMaterial({ color: 0x3b4842, roughness: 1, flatShading: true }); patchCaus(rm);
    for (let k = 0; k < 34; k++) {
      const r = 0.4 + 1.6 * rnd(k + 300) ** 2, g = new THREE.IcosahedronGeometry(r, 1), p = g.attributes.position;
      for (let j = 0; j < p.count; j++) p.setXYZ(j, p.getX(j) * (0.8 + 0.4 * rnd(j + k * 50)), p.getY(j) * (0.55 + 0.3 * rnd(j + k * 70)), p.getZ(j) * (0.8 + 0.4 * rnd(j + k * 90)));
      g.computeVertexNormals();
      const m = new THREE.Mesh(g, rm); m.position.set(-45 + 90 * rnd(k + 400), LK.floorY - 0.4 + r * 0.3, -40 + 46 * rnd(k + 500)); m.rotation.y = rnd(k + 600) * 6;
      scene3.add(m);
    }
    FX.uCaus.value = 0.5;
    // профиль корпуса по длине: радиус и ось (рубку отсекаем — берём ширину, а не высоту)
    const NB = 40, rr = new Array(NB).fill(0), lo = new Array(NB).fill(Infinity);
    for (const v of pts) { const b = Math.min(NB - 1, Math.floor((v.x - minX) / (maxX - minX + 1e-9) * NB)); rr[b] = Math.max(rr[b], Math.abs(v.z)); lo[b] = Math.min(lo[b], v.y); }
    LK.hull = { NB, rr, lo, at(x) { const b = clamp(Math.floor((x - minX) / (maxX - minX + 1e-9) * NB), 0, NB - 1); return { r: rr[b], y: lo[b] + rr[b] }; } };
  }
}
function patchCaus(m) {
  m.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, { uCaus: FX.uCaus, uTime: FX.uTime });
    sh.vertexShader = 'varying vec3 vWp;\n' + sh.vertexShader.replace('#include <project_vertex>', '#include <project_vertex>\n vWp = (modelMatrix * vec4(transformed, 1.0)).xyz;');
    sh.fragmentShader = 'uniform float uCaus; uniform float uTime; varying vec3 vWp;\n' + CAUS_GLSL + '\n' +
      sh.fragmentShader.replace('#include <dithering_fragment>', '#include <dithering_fragment>\n gl_FragColor.rgb += vec3(0.4, 0.85, 0.85) * caustic(vWp.xz * 0.5, uTime) * 0.38 * uCaus * (1.0 - clamp(length(vWp.xz) / 70.0, 0.0, 1.0));');
  };
  m.customProgramCacheKey = () => 'caus';
}

// --- отсеки подлодки в разрезе ---
function buildComp(s) {
  if (LK.comp && LK.comp.userData.key === s.s) return LK.comp;
  if (LK.comp) { model.group.remove(LK.comp); }
  const names = (s.compartments || []).slice(0, 7), n = names.length;
  const g = new THREE.Group(); g.userData.key = s.s; g.userData.fxProp = true;
  if (n < 2 || !LK.hull) { LK.comp = g; return g; }
  const rmax = Math.max(...LK.hull.rr), body = [];
  for (let b = 0; b < LK.hull.NB; b++) if (LK.hull.rr[b] > 0.55 * rmax) body.push(b);
  const span = LK.maxX - LK.minX, xb = LK.minX + (Math.max(...body) + 0.6) / LK.hull.NB * span, xa = LK.minX + (Math.min(...body) + 0.4) / LK.hull.NB * span;
  const seg = (xb - xa) / n, list = [];
  const bulk = new THREE.MeshStandardMaterial({ color: 0xa9b4ba, roughness: 0.6, metalness: 0.3, side: THREE.DoubleSide, clippingPlanes: [CLIP] });
  for (let k = 0; k < n; k++) {
    const x1 = xb - k * seg, x0 = x1 - seg, xc = (x0 + x1) / 2, h = LK.hull.at(xc), r = h.r * 0.9;
    const hot = s.hit && names[k].toLowerCase() === String(s.hit).toLowerCase();
    const fill = new THREE.MeshBasicMaterial({ color: hot ? 0xff4a3a : (k % 2 ? 0x3f9aa8 : 0x58b7c2), transparent: true, opacity: hot ? 0.6 : 0.45,
      side: THREE.BackSide, depthWrite: false, clippingPlanes: [CLIP], fog: false });
    const cyl = new THREE.Mesh(new THREE.CylinderGeometry(r, r, seg - 0.1, 40, 1, false), fill); cyl.rotation.z = Math.PI / 2; cyl.position.set(xc, h.y, 0);
    g.add(cyl);
    if (k) { const d = new THREE.Mesh(new THREE.CylinderGeometry(r * 1.05, r * 1.05, 0.07, 40), bulk); d.rotation.z = Math.PI / 2; d.position.set(x1, h.y, 0); g.add(d); }
    let water = null;
    if (hot && /flood|water/.test(s.fx || '')) {
      const wp = new THREE.Plane(new THREE.Vector3(0, -1, 0), 0);
      const wm = new THREE.MeshStandardMaterial({ color: 0x46c3ff, transparent: true, opacity: 0.85, roughness: 0.15, metalness: 0.1, side: THREE.DoubleSide, clippingPlanes: [CLIP, wp], emissive: 0x0b4a66 });
      water = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.98, r * 0.98, seg - 0.14, 40), wm); water.rotation.z = Math.PI / 2; water.position.set(xc, h.y, 0);
      water.userData.plane = wp; water.userData.y0 = h.y - r; water.userData.y1 = h.y + r * 0.85; g.add(water);
    }
    list.push({ name: names[k], x: xc, y: h.y, r, hot, cyl, water });
  }
  g.userData.list = list;
  model.group.add(g); LK.comp = g;
  return g;
}

// --- погружение / гибель лодки: крен носом вниз и спуск ко дну (остаётся на дне до конца) ---
function fxT0(s) { return s.s + Math.min(2.2, (s.e - s.s) * 0.45); }
function sinkAt(t) {
  let dy = 0, pitch = 0;
  for (const s of D.scenes) {
    if (!/sink|implode/.test(s.fx || '') || t < s.s) continue;
    const t0 = s.fx === 'implode' ? fxT0(s) - 0.6 : s.s + 0.3, k0 = eio((t - t0) / Math.max(1.5, s.e - t0 + 1.2));
    const tail = D.scenes.indexOf(s) >= D.scenes.length - 2, k = tail ? k0 : k0 * (1 - eio((t - s.e) / 1.3));   // не в конце — следующая сцена снова «реконструкция»
    dy = Math.max(dy, 3.0 * k); pitch = Math.min(pitch, -0.26 * k);
  }
  return { dy, pitch };
}
function blastShake(t) {
  let k = 0;
  for (const s of D.scenes) if (/blast|implode/.test(s.fx || '')) { const u = t - fxT0(s); if (u >= 0 && u < 0.7) k = Math.max(k, 0.16 * (1 - u / 0.7)); }
  return k;
}
function missileAt(s, t) {   // позиция ракеты в системе модели и время с пуска
  const M = LK.missile, u = t - (s.s + Math.min(1.4, (s.e - s.s) * 0.3)), p = M.home.clone();
  if (u <= 0) return { p, u };
  if (u < 0.32) { p.y -= 0.5 * 12 * u * u; return { p, u }; }
  const v = u - 0.32; p.y -= 0.61 + 0.18 * v; p.x += 2.5 * v + 0.5 * 46 * v * v;
  return { p, u };
}

function flightAt(t, i) {
  const s = D.scenes[i], lt = t - s.s, dur = s.e - s.s;
  const calm = ['chart', 'grid', 'map', 'timeline'].includes(s.type) || (s.callouts && s.callouts.length) ? 0.45 : 1;   // с выносками — спокойнее
  let roll = calm * (0.42 * Math.sin(t * 0.55) + 0.12 * Math.sin(t * 1.3 + 1));
  let pitch = calm * 0.07 * Math.sin(t * 0.37 + 0.6), yaw = -0.35 * roll * 0.5, alt = 0.35 * Math.sin(t * 0.42);
  if (/afterburner/.test(s.fx || '') || (s.type === 'number' && driveScene(s, i))) {   // форсаж: нос вверх, набор
    const k = Math.min(eio((lt - 0.3) / 1.4), clamp((dur - lt) / 1.0)); pitch += 0.32 * k; alt += 0.9 * k; roll *= 1 - 0.7 * k;
  }
  if (i === 0 || s.fx === 'roll') {   // бочка: полный оборот вокруг продольной оси
    const r0 = (i === 0 ? 1.2 : 0.8), q = eio(clamp((lt - r0) / 1.7));
    roll += q * Math.PI * 2;
  }
  return { roll, pitch, yaw, alt };
}
function lookFrame(t, i) {
  FX.uTime.value = t;
  if (!model || !LOOK) return;
  const s = D.scenes[i], lt = t - s.s, dur = s.e - s.s;
  if (LOOK === 'studio' && D.subject.kind === 'plane') {   // самолёт летит: виражи с креном, набор на форсаже, бочка в первой сцене
    const fl = flightAt(t, i);
    model.group.rotation.set(fl.roll, fl.yaw, model.group.rotation.z + fl.pitch);
    model.group.position.y += fl.alt;
    if (LK.grid) LK.grid.position.x = -((t * 9) % 1);   // пол «бежит» назад — скорость
  }
  if (LOOK === 'studio') {
    const hot = /afterburner|missile|pair/.test(s.fx || '') || driveScene(s, i), p0 = hot ? 1 : 0.5;
    LK.ab.forEach((g, gi) => g.children.forEach((sp, k) => {
      const f = 0.9 + 0.1 * Math.sin(t * 41 + k * 2.3 + gi) + 0.06 * Math.sin(t * 97 + k);
      const len = k < 2 ? 1 : p0;   // ядро горит всегда, «бриллианты» — по мощности
      sp.scale.setScalar(sp.userData.s0 * f * (k < 2 ? 0.75 + 0.25 * p0 : len)); sp.material.opacity = k < 2 ? 0.9 : 0.85 * p0;
      sp.visible = k < 2 || p0 > 0.6;
    }));
    if (LK.missile) {
      const M = LK.missile, ms = s.fx === 'missile' ? missileAt(s, t) : null;
      const shown = D.scenes.findIndex((x) => x.fx === 'missile');   // до пуска висит под крылом, после — нет
      M.g.visible = !!ms && ms.p.x < 70;   // ракета — только в сцене пуска
      if (ms) { M.g.position.copy(ms.p); M.flame.visible = ms.u > 0.32; M.flame.scale.setScalar(M.len * (0.36 + 0.06 * Math.sin(t * 60))); }
      else { M.g.position.copy(M.home); M.flame.visible = false; }
    }
    if (LK.wing) {
      const on = s.fx === 'pair';
      LK.wing.visible = on;
      if (on) {
        const k = eout((lt - 0.05) / 1.6), out = Math.max(0, lt - (dur - 0.7));
        LK.wing.position.set(lerp(-38, -0.22 * model.L, k) + out * out * 90, 0.45 + Math.sin(t * 0.7 + 1) * 0.08, -model.halfW * 2 - 2.6);
        const fw = flightAt(t + 0.4, i); LK.wing.rotation.set(fw.roll * 0.9, fw.yaw, (1 - k) * 0.05 + fw.pitch);
      }
    }
  }
  if (LOOK === 'outdoor') {
    const d = LK.v * t;   // пройденный путь
    if (LK.world) LK.world.position.x = 120 - d;
    for (const w of model.wheels || []) w.o.rotation.z = -d / Math.max(0.05, w.r);
    let rock = 0;
    for (const f of FIRE) { const u = t - f; if (u >= 0 && u < 1.6) rock = Math.max(rock, 0.045 * Math.exp(-u * 3.2) * Math.sin(Math.min(1, u * 6) * Math.PI / 2)); }
    model.group.rotation.z += rock + 0.006 * Math.sin(t * 2.1) + 0.004 * Math.sin(t * 5.3);   // откат при выстреле и покачивание на ходу
    model.group.position.y = 0.025 * Math.sin(t * 9) + 0.02 * Math.sin(t * 3.7);
    STY.sun.position.set(30, 55, 25); STY.sun.target.position.set(0, 0.5, 0); STY.sun.target.updateMatrixWorld();
    const sc = STY.sun.shadow.camera; sc.left = -22; sc.right = 22; sc.top = 22; sc.bottom = -22; sc.updateProjectionMatrix();
  }
  if (LOOK === 'deep') {
    const sk = sinkAt(t);
    model.group.position.y -= sk.dy; model.group.rotation.z += sk.pitch;
    let dens = 0.021;
    for (const x of D.scenes) if (x.fx === 'implode') { const u = t - fxT0(x); if (u > 0) dens += 0.014 * clamp(u / 1.2) * (1 - 0.75 * clamp((t - x.e) / 1.5)); }
    scene3.fog.density = dens;
    const comp = s.type === 'inside' ? buildComp(s) : null;
    if (LK.comp) LK.comp.visible = !!comp;
    if (comp) for (const c of comp.userData.list || []) {
      if (c.hot) c.cyl.material.opacity = 0.35 + 0.25 * (0.5 + 0.5 * Math.sin(t * 7));
      if (c.water) { model.group.updateMatrixWorld(true); const yl = lerp(c.water.userData.y0, c.water.userData.y1, eio((lt - 0.9) / Math.max(1.5, dur - 1.6)));
        const w = new THREE.Vector3(0, yl, 0); model.group.localToWorld(w); c.water.userData.plane.constant = w.y; }
    }
  }
}

function renderLook() {
  if (LOOK !== 'studio' || !LK.floor) { renderer.render(scene3, cam); return; }
  // зеркальный пол: сцена отражается относительно пола, сверху — полупрозрачный тёмный пол
  renderer.autoClear = false; renderer.clear();
  const fy = LK.floorY;
  scene3.position.y = 2 * fy; scene3.scale.y = -1; LK.floor.visible = false; LK.grid.visible = false;
  scene3.updateMatrixWorld(true); renderer.render(scene3, cam);
  scene3.position.y = 0; scene3.scale.y = 1; LK.floor.visible = true; LK.grid.visible = true;
  scene3.updateMatrixWorld(true); renderer.clearDepth(); renderer.render(scene3, cam);
  renderer.autoClear = true;
}

// --- 2D поверх: HUD студии ---
function pixelR(wv, r) { const a = projW(wv), right = new THREE.Vector3().setFromMatrixColumn(cam.matrixWorld, 0).multiplyScalar(r), b2 = projW(wv.clone().add(right)); return Math.max(2, Math.hypot(b2.x - a.x, b2.y - a.y)); }
function projW(v) { const p = v.clone().project(cam); return { x: (p.x + 1) / 2 * W, y: (1 - p.y) / 2 * H, z: p.z }; }
function modelBox(step = 3) {
  let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
  model.group.updateMatrixWorld(true);
  const v = new THREE.Vector3();
  for (let k = 0; k < model.samples.length; k += step) {
    v.copy(model.samples[k]); model.group.localToWorld(v); v.project(cam);
    if (v.z > 1) continue;
    const x = (v.x + 1) / 2 * W, y = (1 - v.y) / 2 * H;
    x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
  }
  return { x0, y0, x1, y1 };
}
function bracket(x, y, dx, dy, len) { ctx.beginPath(); ctx.moveTo(x + dx * len, y); ctx.lineTo(x, y); ctx.lineTo(x, y + dy * len); ctx.stroke(); }
let CAMP = null;
function studioHud(t, i) {
  const s = D.scenes[i];
  if (!model) return;
  ctx.save();
  // дымка у пола
  if (clouds[1]) { alpha(0.35); const x = -((t * 14) % W); ctx.drawImage(clouds[1].img, x, 1020); ctx.drawImage(clouds[1].img, x + W, 1020); }
  const special = ['chart', 'grid', 'map', 'timeline'].includes(s.type) || s.fx === 'pair';
  if (!special) {   // рамка захвата вокруг модели
    const b = modelBox(), pad = 22, a = 0.55 * inout(t, s.s + 0.2, s.e, 0.5, 0.25);
    if (b.x1 > b.x0) {
      const x0 = clamp(b.x0 - pad, 24, W - 24), x1 = clamp(b.x1 + pad, 24, W - 24), y0 = Math.max(b.y0 - pad, 560), y1 = Math.min(b.y1 + pad, 1270);
      alpha(a); ctx.strokeStyle = '#e9edf0'; ctx.lineWidth = 1.6;
      bracket(x0, y0, 1, 1, 30); bracket(x1, y0, -1, 1, 30); bracket(x0, y1, 1, -1, 30); bracket(x1, y1, -1, -1, 30);
      font(400, 20, MONO); ctx.fillStyle = '#e9edf0'; ctx.textBaseline = 'bottom';
      ctx.fillText(`TRK · ${sceneLabel(i).toUpperCase()}`, x0 + 2, y0 - 8);
      if (CAMP) { ctx.textBaseline = 'top'; ctx.textAlign = 'right'; ctx.fillText(`AZ ${String(Math.round(((CAMP.az % 360) + 360) % 360)).padStart(3, '0')}°  EL ${String(Math.round(CAMP.el)).padStart(2, '0')}°`, x1 - 2, y1 + 8); ctx.textAlign = 'left'; }
      ctx.textBaseline = 'alphabetic';
    }
  }
  // лента-шкала справа
  alpha(0.28); ctx.fillStyle = '#e9edf0';
  const off = (t * 36) % 24;
  for (let y = 600 - off; y < 1200; y += 24) { const k = Math.round((y + off - 600) / 24); ctx.fillRect(W - 44, y, k % 5 ? 10 : 22, 1.5); }
  alpha(0.5); ctx.beginPath(); ctx.moveTo(W - 50, 900); ctx.lineTo(W - 62, 892); ctx.lineTo(W - 62, 908); ctx.closePath(); ctx.fill();
  ctx.restore(); alpha(1);
  if (s.fx === 'missile' && LK.missile) missileTrail(t, s);
  if (s.fx === 'pair' && LK.wing) pairLabels(t, i);
}
function missileTrail(t, s) {
  const M = LK.missile, cur = missileAt(s, t);
  if (cur.u <= 0.32) return;
  ctx.save();
  model.group.updateMatrixWorld(true);
  const tail = new THREE.Vector3(-M.len * 0.5, 0, 0);
  for (let w = 0.34; w < cur.u; w += 0.03) {
    const ps = missileAt(s, t - (cur.u - w)).p.add(tail), age = cur.u - w;
    const q = project(ps); if (q.z > 1) continue;
    const r = 2.5 + age * 9, a = 0.3 * (1 - age / 2.6);
    if (a <= 0) continue;
    const gr = ctx.createRadialGradient(q.x, q.y, 0, q.x, q.y, r);
    gr.addColorStop(0, `rgba(235,238,240,${a})`); gr.addColorStop(1, 'rgba(235,238,240,0)');
    ctx.fillStyle = gr; ctx.beginPath(); ctx.arc(q.x, q.y, r, 0, 7); ctx.fill();
  }
  ctx.strokeStyle = 'rgba(255,110,90,0.85)'; ctx.lineWidth = 3; ctx.beginPath();   // тонкий красный след двигателя
  for (let w = 0.34, f = true; w < cur.u; w += 0.03) { const q = project(missileAt(s, t - (cur.u - w)).p.add(tail)); if (q.z > 1) continue; if (f) { ctx.moveTo(q.x, q.y); f = false; } else ctx.lineTo(q.x, q.y); }
  ctx.stroke();
  if (cur.u < 0.55) {   // вспышка запуска
    const q = project(cur.p.clone().add(tail)), k = (cur.u - 0.32) / 0.23, r = 40 + 160 * k;
    const gr = ctx.createRadialGradient(q.x, q.y, 0, q.x, q.y, r);
    gr.addColorStop(0, `rgba(255,236,190,${0.8 * (1 - k)})`); gr.addColorStop(1, 'rgba(255,150,60,0)');
    ctx.fillStyle = gr; ctx.beginPath(); ctx.arc(q.x, q.y, r, 0, 7); ctx.fill();
  }
  ctx.restore();
}
function pairLabels(t, i) {
  const s = D.scenes[i], pr = s.pair || [], lt = t - s.s, out = clamp((s.e - t) / 0.4);
  const top = (grp) => { grp.updateMatrixWorld(true); const v = new THREE.Vector3(0.05 * model.L, 0.55 + model.Hh * 0.55, 0); return projW(grp.localToWorld(v)); };
  let main = pr[0] || { label: sceneLabel(i) }, other = pr[1];
  if (other && other.label === sceneLabel(i)) [main, other] = [other, main];   // ведущий — та модификация, о которой сцена
  const placed = [];
  [[model.group, main, 0.6], [LK.wing, other, 1.5]].forEach(([g, it, st]) => {
    if (!it || !it.label) return;
    const a = Math.min(clamp((lt - st) / 0.4), out); if (a <= 0) return;
    const p = top(g); let ly = clamp(p.y - 120, 600, 1200);
    for (const q of placed) if (Math.abs(q - ly) < 120) ly = q - 130;   // подписи не налезают друг на друга
    placed.push(ly);
    alpha(a * 0.8); ctx.strokeStyle = '#e9edf0'; ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.moveTo(p.x, p.y - 6); ctx.lineTo(p.x, ly + 10); ctx.stroke();
    ctx.beginPath(); ctx.arc(p.x, p.y - 6, 5, 0, 7); ctx.fillStyle = P.accent; ctx.fill();
    alpha(a); font(300, 58); ctx.fillStyle = P.text; ctx.textAlign = 'center'; ctx.fillText(it.label, clamp(p.x, 160, W - 160), ly - 34);
    if (it.spec) { font(400, 22, MONO); ctx.fillStyle = P.dim; ctx.fillText(String(it.spec).toUpperCase(), clamp(p.x, 160, W - 160), ly); }
    ctx.textAlign = 'left';
  });
  alpha(1);
}
function titlesStudio(t, i) {
  const s = D.scenes[i], lt = t - s.s;
  ctx.textBaseline = 'alphabetic';
  let y = 236;
  if (s.kicker) {
    const a = inout(t, since(i, 'kicker'), until(i, 'kicker'));
    alpha(a * 0.85); font(400, 25, MONO); ctx.fillStyle = P.dim; ctx.letterSpacing = '3px';
    ctx.fillText(s.kicker.toUpperCase().slice(0, 44), PADX + (1 - a) * -20, y); ctx.letterSpacing = '0px';
  }
  y += 26;
  if (s.type === 'number' && s.value) {
    const a0 = since(i, 'value'), a = inout(t, a0, until(i, 'value'), 0.35), pn = parseNum(s.value);
    const year = pn && !pn.pre && !pn.suf.trim() && pn.n >= 1000 && pn.n <= 2100 && pn.dec === 0;
    const txt = pn && !year ? fmtNum(pn, eout((t - a0) / 1.1)) : s.value;
    let size = 210; font(200, size); while (ctx.measureText(s.value).width > W - 2 * PADX && size > 90) { size -= 8; font(200, size); }
    alpha(a); ctx.fillStyle = P.text; ctx.fillText(txt, PADX, y + size * 0.76 + (1 - a) * 30);
    y += size * 0.8;
    if (s.label) { font(400, 26, MONO); ctx.fillStyle = P.accent; ctx.letterSpacing = '2px'; ctx.fillText(s.label.toUpperCase(), PADX + 4, y + 40); ctx.letterSpacing = '0px'; }
    alpha(1); return;
  }
  if (['chart', 'grid', 'map', 'timeline'].includes(s.type)) {   // у инфографики — обычный заголовок, без большого имени
    if (s.title) { const a = inout(t, since(i, 'title'), until(i, 'title')); const sz = fitFont(300, 84, s.title, W - 2 * PADX, 56); alpha(a);
      for (const ln of wrap(s.title, W - 2 * PADX).slice(0, 2)) { y += sz * 0.95; rich(ln, PADX, y, P.text, P.accent); } }
    alpha(1); return;
  }
  // большое обозначение машины; смена модификации (F-4 → F-4E) — со «сканом»
  const lab = sceneLabel(i), prev = i > 0 ? sceneLabel(i - 1) : lab, sw = lab !== prev && lt < 0.8;
  const plain = (j) => !(D.scenes[j].type === 'number' && D.scenes[j].value) && !['chart', 'grid', 'map', 'timeline'].includes(D.scenes[j].type);
  let j0 = i; while (j0 > 0 && plain(j0 - 1)) j0--;   // крупное имя появляется плавно после цифр/инфографики
  let j1 = i; while (j1 < D.scenes.length - 1 && plain(j1 + 1)) j1++;
  const a = Math.min(eout((t - D.scenes[j0].s - 0.1) / 0.5), clamp((D.scenes[j1].e - t) / 0.3), clamp((D.T - t) / 0.4));
  let size = 196; font(200, size); while (ctx.measureText(lab).width > W - 2 * PADX && size > 96) { size -= 8; font(200, size); }
  const by = y + size * 0.74;
  ctx.fillStyle = P.text;
  if (sw) {
    const k = eout(lt / 0.55);
    alpha(1 - k); ctx.fillText(prev, PADX, by - 40 * k);
    const w = ctx.measureText(lab).width;
    ctx.save(); ctx.beginPath(); ctx.rect(PADX - 4, by - size, (w + 10) * k, size * 1.2); ctx.clip(); alpha(1); ctx.fillText(lab, PADX, by); ctx.restore();
    alpha(1 - k * 0.6); ctx.fillStyle = P.accent; ctx.fillRect(PADX + (w + 10) * k - 4, by - size * 0.78, 4, size * 0.86);
    if (lt < 0.25) { alpha(0.35); ctx.fillStyle = '#fff'; for (let r = 0; r < 5; r++) ctx.fillRect(PADX + 40 * rnd(r + Math.floor(t * 30)), by - size * rnd(r + 9), w * 0.6, 3); }
  } else { alpha(a); ctx.fillText(lab, PADX, by); }
  y = by + 18;
  if (s.title && s.title !== lab) {
    const ta = inout(t, since(i, 'title'), until(i, 'title')), sz = fitFont(300, 58, s.title, W - 2 * PADX, 40, 1);
    alpha(ta); rich(wrap(s.title, W - 2 * PADX)[0] || '', PADX, y + sz * 0.95 + (1 - ta) * 20, P.text, P.accent);
  }
  alpha(1);
}

// --- 2D поверх: «глубина» ---
function marineSnow(t) {
  ctx.fillStyle = '#d6f3f5';
  for (let k = 0; k < 130; k++) {
    const x = (rnd(k) * W + Math.sin(t * 0.4 + k) * 18 + t * 6) % W, y = (rnd(k + 3) * H + t * (10 + 18 * rnd(k + 5))) % H;
    alpha(0.06 + 0.2 * rnd(k + 7)); ctx.beginPath(); ctx.arc(x, y, 0.8 + 2.2 * rnd(k + 11), 0, 7); ctx.fill();
  }
  alpha(1);
}
function bubbles(t, x, y, t0, n, spread, dur = 3.2) {
  ctx.strokeStyle = '#e8fbff'; ctx.lineWidth = 1.5;
  for (let k = 0; k < n; k++) {
    const st = t0 + rnd(k + 70) * 1.2, u = t - st; if (u < 0 || u > dur) continue;
    const r = 3 + 8 * rnd(k + 80), bx = x + (rnd(k + 90) - 0.5) * spread + Math.sin(u * 5 + k) * 8, by = y - u * (120 + 160 * rnd(k + 95)) - u * u * 30;
    alpha(0.55 * (1 - u / dur)); ctx.beginPath(); ctx.arc(bx, by, r, 0, 7); ctx.stroke();
    alpha(0.12 * (1 - u / dur)); ctx.fillStyle = '#e8fbff'; ctx.fill();
  }
  alpha(1);
}
function depthMeters(v) { const p = parseNum(v); if (!p) return null; return /ft|feet/i.test(p.suf) ? p.n * 0.3048 : /m\b|metre|meter/i.test(p.suf) ? p.n : null; }
function deepHud(t, i) {
  const s = D.scenes[i], lt = t - s.s, out = clamp((s.e - t) / 0.3);
  if (!model) return;
  // дата/время события
  const dt = s.date || D.subject.date;
  if (dt) {
    const y = D.header2 ? 196 : 168; alpha(0.9); font(500, 24, MONO); ctx.textAlign = 'right'; ctx.textBaseline = 'top';
    ctx.fillStyle = P.text; ctx.fillText(String(dt).toUpperCase(), W - PADX, y);
    const tw = ctx.measureText(String(dt).toUpperCase()).width; ctx.fillStyle = P.neg; alpha(Math.floor(t * 1.6) % 2 ? 0.25 : 1);
    ctx.beginPath(); ctx.arc(W - PADX - tw - 18, y + 12, 7, 0, 7); ctx.fill();
    ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic'; alpha(1);
  }
  const b = modelBox();
  // отсеки в разрезе: номера и подписи
  if (s.type === 'inside' && LK.comp && LK.comp.userData.list) {
    LK.comp.userData.list.forEach((c, k) => {
      const a = Math.min(clamp((lt - 1.0 - 0.25 * k) / 0.35), out); if (a <= 0) return;
      const p = project(new THREE.Vector3(c.x, c.y, 0)), up = k % 2 === 0, ly = up ? Math.max(b.y0 - 70, 600) - 30 * (k % 4 === 0 ? 0 : 1) : Math.min(b.y1 + 70, 1240) + 30 * (k % 4 === 1 ? 0 : 1);
      alpha(a * 0.8); ctx.strokeStyle = c.hot ? P.neg : '#dff6f8'; ctx.lineWidth = 1.5;
      ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(p.x, ly + (up ? 8 : -26)); ctx.stroke();
      alpha(a); ctx.fillStyle = c.hot ? P.neg : P.accent; ctx.beginPath(); ctx.arc(p.x, p.y, 13, 0, 7); ctx.fill();
      font(700, 17); ctx.fillStyle = '#111'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText(String(k + 1), p.x, p.y + 1);
      font(500, 22, MONO); ctx.fillStyle = c.hot ? '#ff8c80' : P.text; ctx.textBaseline = 'alphabetic';
      const txt = c.name.toUpperCase().slice(0, 18), tw = ctx.measureText(txt).width;
      ctx.textAlign = 'left'; ctx.fillText(txt, clamp(p.x - tw / 2, 24, W - tw - 24), ly);
      if (c.hot) { alpha(a * (0.5 + 0.5 * Math.sin(t * 7))); ctx.strokeStyle = P.neg; ctx.lineWidth = 3; ctx.beginPath(); ctx.arc(p.x, p.y, 22 + 6 * Math.sin(t * 7), 0, 7); ctx.stroke(); }
    });
    alpha(1);
  }
  // давление: стрелки сжимают корпус со всех сторон + шкала глубины справа
  const dm = depthMeters(s.depth);
  if (s.depth && b.x1 > b.x0) {
    const a = Math.min(clamp((lt - 0.4) / 0.4), out), cx = (b.x0 + b.x1) / 2, cy = (b.y0 + b.y1) / 2;
    ctx.strokeStyle = '#c4f3ff'; ctx.fillStyle = '#c4f3ff'; ctx.lineWidth = 4;
    const arrow = (x, y, dx, dy, k) => {
      const d = 90 - 60 * k, ax = x - dx * d, ay = y - dy * d, L2 = 44;
      alpha(a * Math.sin(Math.PI * k));
      ctx.beginPath(); ctx.moveTo(ax - dx * L2, ay - dy * L2); ctx.lineTo(ax, ay); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(ax + dx * 10, ay + dy * 10); ctx.lineTo(ax - dy * 9, ay + dx * 9); ctx.lineTo(ax + dy * 9, ay - dx * 9); ctx.closePath(); ctx.fill();
    };
    const nx = 6;
    for (let k = 0; k < nx; k++) {
      const x = lerp(b.x0 + 40, b.x1 - 40, (k + 0.5) / nx), ph = ((t * 0.9 + k * 0.17) % 1);
      arrow(x, Math.max(b.y0, 580), 0, 1, ph); arrow(x, Math.min(b.y1, 1250), 0, -1, ((t * 0.9 + k * 0.17 + 0.5) % 1));
    }
    arrow(Math.max(b.x0, 60), cy, 1, 0, (t * 0.9) % 1); arrow(Math.min(b.x1, W - 60), cy, -1, 0, (t * 0.9 + 0.5) % 1);
    alpha(1);
    // шкала глубины
    const gx = W - 64, g0 = 600, g1 = 1160, max = depthMeters(s.depth_max || s.crush) ? Math.max(dm || 0, depthMeters(s.depth_max || s.crush)) * 1.25 : (dm || 100) * 1.35;
    const cur = (dm || 0) * eout((lt - 0.3) / 1.8), Y = (m) => lerp(g0, g1, clamp(m / max));
    alpha(a * 0.5); ctx.fillStyle = '#dff6f8'; ctx.fillRect(gx, g0, 2, g1 - g0);
    for (let k = 0; k <= 10; k++) ctx.fillRect(gx - (k % 5 ? 8 : 16), lerp(g0, g1, k / 10), k % 5 ? 8 : 16, 1.5);
    const cm = depthMeters(s.crush);
    if (cm) { alpha(a * 0.35); ctx.fillStyle = P.neg; ctx.fillRect(gx - 16, Y(cm), 18, g1 - Y(cm)); alpha(a); font(500, 18, MONO); ctx.textAlign = 'right'; ctx.fillText('CRUSH', gx - 22, Y(cm) + 18); ctx.textAlign = 'left'; }
    alpha(a); ctx.fillStyle = P.accent; const yy = Y(cur);
    ctx.beginPath(); ctx.moveTo(gx + 4, yy); ctx.lineTo(gx + 20, yy - 9); ctx.lineTo(gx + 20, yy + 9); ctx.closePath(); ctx.fill();
    font(300, 64); ctx.fillStyle = P.text; ctx.textAlign = 'right';   // цифра — над шкалой, не на корпусе
    const pn = parseNum(s.depth); ctx.fillText(pn ? fmtNum(pn, eout((lt - 0.3) / 1.8)) : s.depth, W - PADX + 20, g0 - 52);
    font(500, 22, MONO); ctx.fillStyle = '#a8ecff';
    ctx.fillText(dm ? `DEPTH · ≈ ${Math.round(1 + dm / 10.06)} ATM` : 'DEPTH', W - PADX + 20, g0 - 18);
    ctx.textAlign = 'left'; alpha(1);
  }
  // взрыв / схлопывание корпуса / погружение — пузыри и вспышки
  if (/blast|implode|sink|flood/.test(s.fx || '') && b.x1 > b.x0) {
    const t0 = fxT0(s), cx = (b.x0 + b.x1) / 2, cy = (b.y0 + b.y1) / 2;
    let px = cx, py = cy;
    if (s.at && model.anchors[s.at]) { const q = project(model.anchors[s.at]); px = q.x; py = q.y; }
    else if (s.fx === 'blast') { const q = project(new THREE.Vector3((LK.maxX || 5) * 0.8, 0.55, 0)); px = q.x; py = q.y; }
    if (s.fx === 'blast' || s.fx === 'implode') {
      const u = t - t0;
      if (u > 0 && u < 1.2) {
        const k = u / 1.2, r = (s.fx === 'implode' ? 900 : 320) * eout(k);
        const gr = ctx.createRadialGradient(px, py, 0, px, py, Math.max(10, r));
        gr.addColorStop(0, s.fx === 'implode' ? `rgba(255,255,255,${0.9 * (1 - k)})` : `rgba(255,220,150,${0.95 * (1 - k)})`);
        gr.addColorStop(0.4, s.fx === 'implode' ? `rgba(160,230,255,${0.4 * (1 - k)})` : `rgba(255,110,40,${0.6 * (1 - k)})`);
        gr.addColorStop(1, 'rgba(255,80,0,0)');
        ctx.fillStyle = gr; ctx.beginPath(); ctx.arc(px, py, Math.max(10, r), 0, 7); ctx.fill();
        alpha(0.7 * (1 - k)); ctx.strokeStyle = '#ffffff'; ctx.lineWidth = 4 * (1 - k) + 1; ctx.beginPath(); ctx.arc(px, py, 60 + 700 * eout(k), 0, 7); ctx.stroke();
        alpha(0.35 * clamp(1 - u / 0.25)); ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, W, H); alpha(1);
      }
      bubbles(t, px, py, t0, 46, 260, 3.6);
    } else bubbles(t, cx, b.y0 + 20, s.s + 0.5, 30, Math.max(120, (b.x1 - b.x0) * 0.8), 3.4);
  }
}
function gaugeRow(t, i, y0, a) {   // кислород и т. п.: полоса внутри плашки, значение тает
  const s = D.scenes[i], g = s.gauge, lt = t - s.s;
  const k = eio((lt - 0.4) / Math.max(1.5, (s.e - s.s) - 1.2)), v = lerp(+g.from, +g.to, k);
  const x0 = PADX + 18, x1 = W - PADX - 18;
  font(500, 24, MONO); ctx.fillStyle = P.text; alpha(a); ctx.textBaseline = 'middle';
  const lab = String(g.label || 'OXYGEN').toUpperCase().slice(0, 14); ctx.fillText(lab, x0, y0 + 84);
  const bx = x0 + ctx.measureText(lab).width + 24, bw = x1 - bx - 150;
  alpha(a * 0.25); ctx.fillStyle = '#fff'; ctx.fillRect(bx, y0 + 74, bw, 20);
  const f = clamp(v / Math.max(+g.from, +g.to, 1)), low = f < 0.35;
  alpha(a); ctx.fillStyle = low ? P.neg : '#6fe0d2'; ctx.fillRect(bx, y0 + 74, bw * f, 20);
  if (low) { alpha(a * (0.4 + 0.4 * Math.sin(t * 9))); ctx.strokeStyle = P.neg; ctx.lineWidth = 2; ctx.strokeRect(bx - 3, y0 + 71, bw + 6, 26); }
  alpha(a); font(300, 44); ctx.fillStyle = low ? '#ff8c80' : P.text; ctx.textAlign = 'right';
  ctx.fillText(`${Math.round(v)}${g.unit || '%'}`, x1, y0 + 86); ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic'; alpha(1);
}

// ======================= 3D-ИСТОРИЯ: несколько моделей, действие, камера за героем =======================
// Данные: D.assets {key: {glb, size, kind, dim, rot}}, сцены type 'story': setting, cam, cast [{asset, n, act, by, crew, mark, label}].
const STY = { tpl: {}, worlds: {}, sun: null, hemi: null, sets: {}, bgs: {}, cur: -1 };
const ACT_V = { walk: 1.5, march: 1.7, run: 4.0, drive: 5.5, fly: 20, swim: 3.2, carry: 1.3, crawl: 0.6, crouch: 1.2 };
const SKY = {
  field: { top: '#3d78b0', mid: '#86b0d2', hor: '#c9d9e0', fog: 0xb4c7d1, sun: 0xfff0d6, sunI: 3.6, hemiS: 0xb9d4ee, hemiG: 0x3b4a2c, hemiI: 0.55 },
  night: { top: '#07101f', mid: '#142640', hor: '#2a4262', fog: 0x1d3150, sun: 0xb6cbff, sunI: 2.6, hemiS: 0x5a77b0, hemiG: 0x1a2a20, hemiI: 1.25 },
  sea: { top: '#4f86b8', mid: '#9fc0d8', hor: '#d6e2e8', fog: 0xbfd0da, sun: 0xfff1dc, sunI: 3.0, hemiS: 0xcfe3f5, hemiG: 0x1c3b52, hemiI: 1.1 },
  sky: { top: '#3f78b3', mid: '#8fb7d6', hor: '#e2ebef', fog: 0xd6e2ea, sun: 0xffffff, sunI: 3.0, hemiS: 0xdbe9f7, hemiG: 0x8ea3b5, hemiI: 1.2 },
  ruins: { top: '#3c4148', mid: '#7d7a72', hor: '#b8a88c', fog: 0x9d9384, sun: 0xffdcae, sunI: 2.9, hemiS: 0xa6abb2, hemiG: 0x3d3a33, hemiI: 0.8 },
  underwater: { top: '#174f59', mid: '#1a5f6b', hor: '#0b3540', fog: 0x0e4652, sun: 0xbff6ff, sunI: 2.4, hemiS: 0x8fdbe2, hemiG: 0x0b1d20, hemiI: 1.0 },
};
function storyBg(set) {
  if (STY.bgs[set]) return STY.bgs[set];
  const c = document.createElement('canvas'); c.width = W; c.height = H;
  const g = c.getContext('2d'), k = SKY[set] || SKY.field, lin = g.createLinearGradient(0, 0, 0, H);
  lin.addColorStop(0, k.top); lin.addColorStop(0.38, k.mid); lin.addColorStop(0.6, k.hor); lin.addColorStop(1, k.hor);
  g.fillStyle = lin; g.fillRect(0, 0, W, H);
  if (set !== 'underwater' && set !== 'night') {   // мягкое солнце и облака (над руинами — дымка)
    const sg = g.createRadialGradient(W * 0.78, H * 0.16, 10, W * 0.78, H * 0.16, 420);
    sg.addColorStop(0, 'rgba(255,250,230,0.75)'); sg.addColorStop(1, 'rgba(255,250,230,0)'); g.fillStyle = sg; g.fillRect(0, 0, W, H);
    g.drawImage(makeClouds(91, 12, W, 700, 0.22), 0, 120); g.drawImage(makeClouds(23, 9, W, 500, 0.16), 0, 620);
  }
  if (set === 'night') { g.fillStyle = '#fff'; for (let j = 0; j < 160; j++) { g.globalAlpha = 0.2 + 0.6 * rnd(j + 5); g.fillRect(rnd(j) * W, rnd(j + 9) * H * 0.55, 2, 2); } g.globalAlpha = 1; }
  return (STY.bgs[set] = c);
}
const n2 = (x, z) => { const ix = Math.floor(x), iz = Math.floor(z), fx = x - ix, fz = z - iz, h = (a, b) => rnd(a * 57 + b * 131 + 7);
  const u = fx * fx * (3 - 2 * fx), w = fz * fz * (3 - 2 * fz);
  return lerp(lerp(h(ix, iz), h(ix + 1, iz), u), lerp(h(ix, iz + 1), h(ix + 1, iz + 1), u), w); };
function grassTex(night) {   // мелкая трава: пятна и штрихи, повтор по полю
  const c = document.createElement('canvas'); c.width = c.height = 256; const g = c.getContext('2d');
  g.fillStyle = '#ffffff'; g.fillRect(0, 0, 256, 256);
  for (let k = 0; k < 2600; k++) { const v = 150 + 105 * rnd(k + 3); g.fillStyle = `rgb(${v},${v},${v})`; g.fillRect(rnd(k) * 256, rnd(k + 1) * 256, 1.5, 3 + 4 * rnd(k + 2)); }
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(260, 260); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
  return t;
}
function storySet(set) {   // земля/вода/дно — один раз на тип места, потом только включаем
  if (STY.sets[set]) return STY.sets[set];
  const g = new THREE.Group(); g.visible = false;
  if (set === 'field' || set === 'night' || set === 'ruins') {
    const G = new THREE.PlaneGeometry(1400, 1400, 200, 200); G.rotateX(-Math.PI / 2);
    const pos = G.attributes.position, col = new Float32Array(pos.count * 3);
    const R_ = set === 'ruins', cA = new THREE.Color(set === 'night' ? 0x1d2a1f : R_ ? 0x5a5249 : 0x3e5a25), cB = new THREE.Color(set === 'night' ? 0x141d17 : R_ ? 0x6f665a : 0x5f6a2e), cC = new THREE.Color(set === 'night' ? 0x232a22 : R_ ? 0x3f3a35 : 0x6b5b3a);
    for (let k = 0; k < pos.count; k++) {
      const x = pos.getX(k), z = pos.getZ(k), r = Math.hypot(x, z);
      pos.setY(k, (n2(x * 0.01, z * 0.01) - 0.5) * 14 * clamp((r - 90) / 200) - 0.02);
      const v = n2(x * 0.05 + 9, z * 0.05 + 3), w = n2(x * 0.2, z * 0.2), c = cA.clone().lerp(cB, v).lerp(cC, w * 0.35);
      col.set([c.r, c.g, c.b], k * 3);
    }
    G.setAttribute('color', new THREE.BufferAttribute(col, 3)); G.computeVertexNormals();
    const gt = grassTex(set === 'night');
    const ground = new THREE.Mesh(G, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 1, metalness: 0, map: gt }));
    ground.receiveShadow = true; g.add(ground);
    const bush = new THREE.IcosahedronGeometry(1, 1), bp = bush.attributes.position;   // кусты и камни рядом с местом действия
    for (let j = 0; j < bp.count; j++) bp.setXYZ(j, bp.getX(j) * (0.85 + 0.3 * rnd(j)), bp.getY(j) * (0.7 + 0.3 * rnd(j + 40)), bp.getZ(j) * (0.85 + 0.3 * rnd(j + 80)));
    bush.computeVertexNormals();
    const bm = new THREE.MeshStandardMaterial({ color: set === 'night' ? 0x1b2a1c : set === 'ruins' ? 0x6a625a : 0x34491f, roughness: 1, flatShading: true });   // в руинах «кусты» — груды кирпича
    const rm2 = new THREE.MeshStandardMaterial({ color: set === 'night' ? 0x2a2c2a : 0x77746a, roughness: 1, flatShading: true });
    const NB = 160, ib = new THREE.InstancedMesh(bush, bm, NB), ir = new THREE.InstancedMesh(bush, rm2, 60), mm = new THREE.Matrix4(), q = new THREE.Quaternion();
    for (let j = 0; j < NB + 60; j++) {
      const a = rnd(j + 1200) * Math.PI * 2, r = 20 + 80 * rnd(j + 1300) ** 0.8, sc = j < NB ? 0.35 + 0.7 * rnd(j + 1400) : 0.2 + 0.5 * rnd(j + 1400);
      if (Math.sin(a) * r > -8 && Math.sin(a) * r < 34) { mm.makeScale(0, 0, 0); (j < NB ? ib : ir).setMatrixAt(j < NB ? j : j - NB, mm); continue; }   // коридор пути и сторона камеры — пусто
      q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), rnd(j + 1500) * 6);
      mm.compose(new THREE.Vector3(Math.cos(a) * r, sc * (j < NB ? 0.45 : 0.2), Math.sin(a) * r), q, new THREE.Vector3(sc, sc * (j < NB ? 0.9 : 0.6), sc));
      (j < NB ? ib : ir).setMatrixAt(j < NB ? j : j - NB, mm);
    }
    ib.castShadow = ir.castShadow = true; ib.receiveShadow = ir.receiveShadow = true; g.add(ib, ir);
    if (set === 'ruins') {   // улица среди развалин: дома позади дороги, дальше — ещё ряд
      const kinds = ['ruins', 'ruin_building', 'rubble'].filter((q) => STY.tpl[q]);
      for (let k = 0; k < 40 && kinds.length; k++) {
        const key = kinds[k % kinds.length], o = STY.tpl[key].make(), far = k >= 22;
        const x = -220 + (far ? 30 : 0) + (k % 22) * 21 + rnd(k + 60) * 6, z = far ? -70 - 30 * rnd(k + 61) : -24 - 10 * rnd(k + 62);
        o.position.set(x, 0, z); o.rotation.y = rnd(k + 63) * 6; o.scale.setScalar(key === 'rubble' ? 1.2 : 0.8 + 0.4 * rnd(k + 64));
        g.add(o);
      }
    }
    const tr = set === 'ruins' ? null : STY.tpl.trees;
    if (tr) for (let k = 0; k < 90; k++) {   // деревья кольцом вокруг места действия
      const a = rnd(k + 700) * Math.PI * 2, r = 70 + 260 * rnd(k + 800) ** 0.7, o = tr.make();
      const tz = Math.sin(a) * r - 40; if (tz > -18) continue;   // деревья только за дорогой — сквозь них не едем и камера не упирается
      o.position.set(Math.cos(a) * r * 1.6, 0, tz); o.rotation.y = rnd(k + 900) * 6; o.scale.setScalar(0.8 + 0.6 * rnd(k + 950));
      g.add(o);
    }
  }
  if (set === 'sea') {
    const G = new THREE.PlaneGeometry(1600, 1600, 220, 220); G.rotateX(-Math.PI / 2);
    const m = new THREE.MeshStandardMaterial({ color: 0x1f5873, roughness: 0.22, metalness: 0.15 });
    m.onBeforeCompile = (sh) => {
      sh.uniforms.uTime = FX.uTime;
      sh.vertexShader = 'uniform float uTime;\n' + sh.vertexShader
        .replace('#include <beginnormal_vertex>', `#include <beginnormal_vertex>
          float dx = cos(position.x * 0.06 + uTime * 1.1) * 0.033 + cos((position.x - position.y) * 0.21 + uTime * 1.9) * 0.032;
          float dz = cos(-position.y * 0.09 + uTime * 0.8) * 0.036 + cos((position.x - position.y) * 0.21 + uTime * 1.9) * 0.032;
          objectNormal = normalize(vec3(-dx, 1.0, -dz));`)
        .replace('#include <begin_vertex>', `#include <begin_vertex>
          transformed.y += sin(position.x * 0.06 + uTime * 1.1) * 0.55 + sin(position.z * 0.09 + uTime * 0.8) * 0.4 + sin((position.x + position.z) * 0.21 + uTime * 1.9) * 0.15;`);
    };
    m.customProgramCacheKey = () => 'sea';
    const sea = new THREE.Mesh(G, m); sea.receiveShadow = true; g.add(sea);
  }
  if (set === 'underwater') {
    const G = new THREE.PlaneGeometry(500, 500, 150, 150); G.rotateX(-Math.PI / 2);
    const pos = G.attributes.position, col = new Float32Array(pos.count * 3), c0 = new THREE.Color(0x4f5a47), c1 = new THREE.Color(0x1c2624);
    for (let k = 0; k < pos.count; k++) {
      const x = pos.getX(k), z = pos.getZ(k), h = 2.4 * n2(x * 0.04 + 50, z * 0.04 + 50) + 0.8 * n2(x * 0.15, z * 0.15);
      pos.setY(k, h - 1.6); const c = c1.clone().lerp(c0, clamp((h - 0.5) / 2.2)); col.set([c.r, c.g, c.b], k * 3);
    }
    G.setAttribute('color', new THREE.BufferAttribute(col, 3)); G.computeVertexNormals();
    const sm = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 1, flatShading: true }); patchCaus(sm);
    const bed = new THREE.Mesh(G, sm); bed.position.y = -14; bed.receiveShadow = true; g.add(bed);
  }
  scene3.add(g);
  return (STY.sets[set] = g);
}
function ptsUnder(root, M, max = 6000) {
  root.updateMatrixWorld(true);
  const ms = []; root.traverse((o) => { if (o.isMesh && o.geometry && o.geometry.attributes.position) ms.push(o); });
  return ms.flatMap((o) => {
    if (!o.isSkinnedMesh) return meshPts(o, null, Math.max(100, Math.floor(max / ms.length))).map((v) => v.applyMatrix4(M));
    o.skeleton.update();   // со скелетом: вершины в позе костей, а не в «сыром» виде
    const pos = o.geometry.attributes.position, st = Math.max(1, Math.floor(pos.count * ms.length / max)), out = [];
    for (let j = 0; j < pos.count; j += st) out.push(o.getVertexPosition(j, new THREE.Vector3()).applyMatrix4(o.matrixWorld).applyMatrix4(M));
    return out;
  });
}
async function storyLoad() {
  const fl = new THREE.FileLoader(); fl.setResponseType('arraybuffer');
  for (const [key, a] of Object.entries(D.assets || {})) {
    try {
      const buf = await fl.loadAsync(a.glb), g0 = await new GLTFLoader().parseAsync(buf.slice(0), '');
      let skinned = false, mapped = 0, mats = 0; g0.scene.traverse((o) => { if (o.isSkinnedMesh) skinned = true; if (o.isMesh) [].concat(o.material).forEach((m) => { mats++; if (m.map) mapped++; }); });
      if (mats && !mapped) {   // модель без текстур — краска по типу (или своя: a.paint), чтобы не была белой
        const col = a.paint || { tank: 0x3d4528, vehicle: 0x4a4b3a, plane: 0x7f8588, ship: 0x6d757c }[a.kind] || 0x6a6a62;
        g0.scene.traverse((o) => { if (o.isMesh) [].concat(o.material).forEach((m) => { if (m.color) m.color.setHex(col); m.metalness = 0.25; m.roughness = 0.72; }); });
      }
      // нормировка: длина → X, нос/лицо → +X, размер в метрах, низ на y = 0, центр над нулём
      const kind = a.kind || 'prop', living = kind === 'person' || kind === 'animal';
      const R = living || kind === 'prop' ? new THREE.Matrix4().makeRotationY(living ? Math.PI / 2 : 0)
        : orientFix(g0.scene, kind === 'plane' ? 'plane' : kind === 'ship' ? 'ship' : 'tank').R.clone();
      if (!living && kind !== 'prop' && !a.rot) {
        const pts = ptsUnder(g0.scene, R), bb = new THREE.Box3().setFromPoints(pts);
        let flip = false;
        if (kind === 'plane') flip = tailAtPlusX(pts);
        if (kind === 'tank') { const up = pts.filter((v) => v.y > bb.min.y + (bb.max.y - bb.min.y) * 0.55); flip = barrelSide(up).dir < 0; }
        if (flip) R.premultiply(new THREE.Matrix4().makeRotationY(Math.PI));
      }
      if (a.rot) R.premultiply(new THREE.Matrix4().makeRotationY(THREE.MathUtils.degToRad(a.rot)));
      const bb = new THREE.Box3().setFromPoints(ptsUnder(g0.scene, R)), sz = SZ(bb), c = CT(bb);
      const cur = (a.dim || (living || kind === 'prop' ? 'height' : 'len')) === 'height' ? sz.y : Math.max(sz.x, sz.z);
      const k = (+a.size || (living ? 1.8 : 6)) / Math.max(1e-6, cur);
      const N = new THREE.Matrix4().makeScale(k, k, k).multiply(new THREE.Matrix4().makeTranslation(-c.x, -bb.min.y, -c.z)).multiply(R);
      if (a.nazi && kind === 'plane') { const fm = finMask(g0.scene, R, kind, -1); fm.cols.forEach((m) => finPatch(m, a.fin || 0x4a5242, fm)); }
      STY.tpl[key] = { a, kind, skinned, buf, anims: g0.animations || [], size: [sz.x * k, sz.y * k, sz.z * k],
        make: (root) => {
          const o = new THREE.Group(), holder = new THREE.Group(); holder.matrixAutoUpdate = false; holder.matrix.copy(N);
          holder.add(root || g0.scene.clone(true)); o.add(holder); o.userData.holder = holder;
          o.traverse((m) => { if (m.isMesh) { m.castShadow = true; m.receiveShadow = true; m.frustumCulled = false; [].concat(m.material).forEach(solidify); } });
          return o;
        } };
    } catch (e) { console.log('asset fail', key, e); }
  }
}
async function storyInst(key) {   // у моделей со скелетом — свой разбор файла (свои кости и анимация)
  const T = STY.tpl[key]; if (!T) return null;
  if (T.skinned) {
    const g = await new GLTFLoader().parseAsync(T.buf.slice(0), '');
    return { o: T.make(g.scene), anim: { mixer: new THREE.AnimationMixer(g.scene), clips: g.animations }, T };
  }
  const o = T.make();
  return { o, anim: T.anims.length ? { mixer: new THREE.AnimationMixer(o.userData.holder.children[0]), clips: T.anims } : null, T };
}
function clipFor(anim, act) {
  if (!anim || !anim.clips.length) return null;
  const want = { walk: /walkf|walk/i, march: /walkf|walk/i, carry: /walkf|walk/i, run: /runf|run|sprint|gallop/i, fly: /fly|flap/i, swim: /swim/i,
    aim: /stand_aim|aim/i, fire: /fire_ri|fire/i, crawl: /crawl_forward|crawl/i, throw: /throw/i, crouch: /crouch_movef|crouch/i }[act] || /idle|stand|breath/i;
  return anim.clips.find((c) => want.test(c.name)) || anim.clips.find((c) => /idle/i.test(c.name)) || anim.clips[0];
}
async function storyWorld(i) {
  const s = D.scenes[i], set = SKY[s.setting] ? s.setting : 'field', grp = new THREE.Group(); grp.visible = false;
  const actors = [], items = (s.cast || []).filter((c) => STY.tpl[c.asset]).slice(0, 4);
  let zRow = 0;
  for (let ci = 0; ci < items.length; ci++) {
    const it = items[ci], T = STY.tpl[it.asset], n = clamp(Math.round(+it.n || 1), 1, it.act === 'rows' ? 16 : 10);
    const [lx, ly, lz] = T.size, cols = it.act === 'rows' ? Math.ceil(Math.sqrt(n * 2)) : Math.min(n, 4);
    const sx = Math.max(lx, 0.6) * (it.act === 'rows' ? 1.9 : 1.5), sz = Math.max(lz, 0.6) * (it.act === 'rows' ? 2.6 : 1.6);
    const air = it.act === 'fly' ? 26 + ly * 2 : 0, depth = set === 'underwater' ? 4 + ci * 2.5 : 0;
    const duel = ci > 0 && (it.act === 'burn' || it.act === 'explode') && items.some((q) => q.act === 'fire');   // дуэль: цель напротив стрелка
    if (duel) { it.face = -1; }
    const M0 = STY.tpl[items[0].asset].size, front = it.act !== 'fly' && ci > 0 && !duel;
    const z0 = ci === 0 ? 0 : duel ? -5 : front ? M0[2] / 2 + 2.5 + (zRow += Math.max(lz, 1) * 1.2) : 0;
    const x0 = duel ? 16 + M0[0] : front ? -M0[0] * 0.55 : 0;
    const group = { it, T, list: [], crew: null };
    for (let k = 0; k < n; k++) {
      const inst = await storyInst(it.asset); if (!inst) continue;
      const cx = (k % cols) - (cols - 1) / 2, cz = Math.floor(k / cols);
      inst.home = new THREE.Vector3(x0 - cx * sx + (rnd(k + ci * 31) - 0.5) * sx * 0.15, air + depth, z0 + (front ? cz * sz : -cz * sz) + (rnd(k + ci * 17) - 0.5) * sz * 0.1);
      inst.phase = rnd(k * 7 + ci) * 2;
      grp.add(inst.o); group.list.push(inst);
    }
    if (it.act === 'carry' && STY.tpl[it.by]) {   // несущие — по бокам главного предмета
      const crew = clamp(Math.round(+it.crew || 4), 2, 8), C = STY.tpl[it.by], per = Math.ceil(crew / 2);
      group.crew = [];
      for (let k = 0; k < crew; k++) {
        const inst = await storyInst(it.by); if (!inst) continue;
        const side = k % 2 ? 1 : -1, along = per > 1 ? Math.floor(k / 2) / (per - 1) - 0.5 : 0;
        inst.home = new THREE.Vector3(along * lx * 0.78, 0, side * (lz / 2 + C.size[2] * 0.35));
        inst.phase = k * 0.37; grp.add(inst.o); group.crew.push(inst);
      }
    }
    actors.push(group);
  }
  scene3.add(grp);
  return { set, grp, actors };
}
function storyActorsAt(W0, lt, dur) {   // поза каждого участника в момент lt
  for (const g of W0.actors) {
    const act = g.it.act || 'idle', v = ACT_V[act] || 0, dx = v * (lt - dur * 0.5);
    for (const inst of g.list.concat(g.crew || [])) {
      const crew = !!(g.crew && g.crew.includes(inst)), o = inst.o;
      const face = g.it.face < 0 ? -1 : 1;
      o.position.copy(inst.home); o.rotation.set(0, face < 0 ? Math.PI : 0, 0); o.scale.setScalar(1); o.visible = true;
      if (v) o.position.x += dx * face;
      if (act === 'fire' && !crew) { const u = lt - dur * 0.35; if (u > 0) o.rotation.z += 0.05 * Math.exp(-u * 3.5) * Math.min(1, u * 12); }   // откат корпуса при выстреле
      if (act === 'fly') { o.rotation.x = 0.14 * Math.sin(lt * 0.9 + inst.phase); o.position.y += Math.sin(lt * 0.7 + inst.phase) * 1.2; }
      if (act === 'swim') { o.position.z += Math.sin(lt * 1.3 + inst.phase) * 0.6; o.rotation.y = 0.15 * Math.cos(lt * 1.3 + inst.phase); }
      if (act === 'drive') { o.position.y += 0.02 * Math.sin(lt * 40 + inst.phase); o.rotation.x = 0.006 * Math.sin(lt * 7); }
      if (act === 'carry' && !crew) { o.position.y += 1.05 + 0.06 * Math.sin(lt * 6); o.rotation.x = 0.02 * Math.sin(lt * 3); }
      if ((act === 'inflate' || act === 'deflate') && !crew) {
        const q = act === 'inflate' ? eio(clamp((lt - 0.4) / Math.max(2.5, dur * 0.8))) : 1 - eio(clamp((lt - 0.6) / Math.max(2.5, dur * 0.75)));
        const wob = act === 'inflate' ? 0.5 * Math.sin(lt * 7) * (1 - q) * q + 0.06 * Math.sin(lt * 11) * q * (1 - clamp((lt - dur * 0.85) / 1)) : 0;
        o.scale.set(1 + 0.05 * (1 - q), Math.max(0.05, q + wob), 1 + 0.05 * (1 - q));
      }
      if (act === 'sink' && !crew) { const q = eio(clamp((lt - 0.5) / Math.max(1.5, dur - 1))); o.position.y -= q * g.T.size[1] * 1.3; o.rotation.z = -0.3 * q; o.rotation.x = 0.08 * q; }
      if (act === 'explode' && !crew && lt > dur * 0.45) o.visible = false;
      if (g.T.kind === 'ship' && W0.set === 'sea') { o.position.y += Math.sin(lt * 0.8 + inst.phase) * 0.25; o.rotation.x += 0.02 * Math.sin(lt * 0.7 + inst.phase); }
      if (inst.anim) {
        const c = clipFor(inst.anim, crew ? 'carry' : act);
        if (c) { const a = inst.anim.mixer.clipAction(c); if (!a.isRunning()) { inst.anim.mixer.stopAllAction(); a.play(); } inst.anim.mixer.setTime(lt + inst.phase); }
      }
    }
  }
}
function storyFocus(W0, all = false) {   // центр и размер «героя» (первая группа + несущие); all — вся наземная сцена
  const g = W0.actors[0]; if (!g) return { c: new THREE.Vector3(0, 1, 0), r: 5 };
  const b = new THREE.Box3();
  for (const gg of all ? W0.actors.filter((x) => x.it.act !== 'fly') : [g]) for (const inst of gg.list.concat(gg.crew || [])) if (inst.o.visible) b.expandByObject(inst.o);
  if (b.isEmpty()) { const p = g.list[0] ? g.list[0].o.position.clone() : new THREE.Vector3(); return { c: p.add(new THREE.Vector3(0, g.T.size[1] / 2, 0)), r: Math.max(...g.T.size) / 2 }; }
  const sz = SZ(b); return { c: CT(b), r: Math.max(sz.x, sz.y, sz.z) / 2, b };
}
function storyWorldIndex(i) {   // для инфографики — мир ближайшей предыдущей сцены-истории
  for (let j = i; j >= 0; j--) if (STY.worlds[j]) return j;
  for (let j = i; j < D.scenes.length; j++) if (STY.worlds[j]) return j;
  return -1;
}
let STORY_CAM = null;
function storyFrame(t, i) {
  const wi = storyWorldIndex(i); if (wi < 0) return false;
  const W0 = STY.worlds[wi], s = D.scenes[i], ws = D.scenes[wi];
  if (STY.cur !== wi) {   // смена мира: место, свет, туман, фон
    for (const w of Object.values(STY.worlds)) w.grp.visible = false;
    for (const g of Object.values(STY.sets)) g.visible = false;
    W0.grp.visible = true; storySet(W0.set).visible = true;
    const k = SKY[W0.set];
    scene3.fog = W0.set === 'underwater' ? new THREE.FogExp2(k.fog, 0.03) : new THREE.Fog(k.fog, W0.set === 'sky' ? 200 : 140, W0.set === 'sky' ? 900 : 650);
    STY.sun.color.setHex(k.sun); STY.sun.intensity = k.sunI; STY.hemi.color.setHex(k.hemiS); STY.hemi.groundColor.setHex(k.hemiG); STY.hemi.intensity = k.hemiI;
    FX.uCaus.value = W0.set === 'underwater' ? 0.6 : 0;
    bgBase.getContext('2d').drawImage(storyBg(W0.set), 0, 0); clouds = [];
    LOOK = W0.set === 'underwater' ? 'story-deep' : 'story';
    STY.cur = wi;
  }
  const dur = ws.e - ws.s, lt = Math.min(t - ws.s, dur + 1.5);   // после своей сцены (цифры, карта) — участники не уезжают за край мира
  storyActorsAt(W0, lt, dur);
  W0.grp.updateMatrixWorld(true);
  const mode = s.type === 'story' ? (s.cam || 'follow') : s.type === 'number' ? 'low' : 'wide', k = clamp((t - s.s) / Math.max(1, s.e - s.s));
  let f = storyFocus(W0, W0.actors.some((g) => g.it.act === 'fire') && W0.actors.some((g) => g.it.act === 'burn' || g.it.act === 'explode') );   // дуэль: в кадре оба
  if (mode === 'aerial' && W0.actors[0] && W0.actors[0].it.act === 'fly' && W0.actors.length > 1) f = storyFocus(W0, true);   // сверху смотрим на землю, самолёт пролетает
  const R = Math.max(2.5, f.r);
  let [az, el, dist] = { follow: [28 + 44 * k, 11, R * 2.2 + 3], wide: [20 + 34 * k, 17, R * 3.0 + 8], low: [40 + 40 * k, 4.5, R * 2.0 + 2.5],
    aerial: [8 + 34 * k, 55, R * 2.6 + 22] }[mode] || [30 + 40 * k, 12, R * 2.2 + 3];
  dist *= 1.18 - 0.3 * eio(k);   // плавный наезд всю сцену
  if (i === 0) dist *= 1 + 0.4 * (1 - eout((t - s.s) / 2.4));   // въезд в первый кадр
  const ground = W0.set !== 'sky' && W0.set !== 'underwater';
  const tgt = f.c.clone(); if (ground) tgt.y = Math.max(tgt.y * 0.8, Math.min(R * 0.4, 3));
  const ra = THREE.MathUtils.degToRad(az), re = THREE.MathUtils.degToRad(el), info = ['chart', 'grid', 'map', 'timeline'].includes(s.type);
  const place = () => {
    cam.position.set(tgt.x + dist * Math.cos(re) * Math.sin(ra), tgt.y + dist * Math.sin(re), tgt.z + dist * Math.cos(re) * Math.cos(ra));
    if (ground) cam.position.y = Math.max(cam.position.y, 1.2);
    cam.lookAt(tgt); cam.setViewOffset(W, H, 0, (info ? -0.09 : -0.03) * H, W, H); cam.updateMatrixWorld();
  };
  place();
  const fa = f;
  if (fa.b && mode !== 'aerial') {   // вся группа героя — между заголовком и плашкой: не влезает → камера отъезжает
    const yt = info ? 1000 : 600, yb = info ? 1380 : 1250, v = new THREE.Vector3();
    for (let it = 0; it < 3; it++) {
      let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
      for (let c = 0; c < 8; c++) { v.set(c & 1 ? fa.b.max.x : fa.b.min.x, c & 2 ? fa.b.max.y : fa.b.min.y, c & 4 ? fa.b.max.z : fa.b.min.z).project(cam);
        const px = (v.x + 1) / 2 * W, py = (1 - v.y) / 2 * H; x0 = Math.min(x0, px); x1 = Math.max(x1, px); y0 = Math.min(y0, py); y1 = Math.max(y1, py); }
      const fill = Math.max((x1 - x0) / (W - 100), (y1 - y0) / (yb - yt)), want = info ? 0.85 : 0.62;   // герой — около 60 % полосы кадра
      const r = fill > 0.98 ? fill / 0.95 : fill < want * 0.8 ? Math.max(0.55, fill / want) : 1;
      if (Math.abs(r - 1) < 0.02) break;
      dist *= r; place();
    }
  }
  STORY_CAM = { tgt, W0, lt, dur, mode };
  STY.sun.position.copy(tgt).add(new THREE.Vector3(30, 55, 25)); STY.sun.target.position.copy(tgt); STY.sun.target.updateMatrixWorld();
  const sc = STY.sun.shadow.camera, ext = Math.max(25, R * 4); sc.left = -ext; sc.right = ext; sc.top = ext; sc.bottom = -ext; sc.updateProjectionMatrix();
  return true;
}
function storyScrim(info = false) {   // затемнение сверху: заголовок (и графика) читаются на светлом небе
  const g = ctx.createLinearGradient(0, 0, 0, info ? 1000 : 640);
  g.addColorStop(0, 'rgba(6,10,16,0.72)'); g.addColorStop(0.65, 'rgba(6,10,16,0.35)'); g.addColorStop(1, 'rgba(6,10,16,0)');
  ctx.fillStyle = g; ctx.fillRect(0, 0, W, info ? 1000 : 640);
  const b = ctx.createLinearGradient(0, 1250, 0, H); b.addColorStop(0, 'rgba(6,10,16,0)'); b.addColorStop(1, 'rgba(6,10,16,0.55)');
  ctx.fillStyle = b; ctx.fillRect(0, 1250, W, H - 1250);
}
function storyHud(t, i) {
  const s = D.scenes[i]; if (!STORY_CAM || s.type !== 'story') return;
  const { W0, lt, dur } = STORY_CAM;
  if (W0.set === 'night') for (const g of W0.actors) if (g.it.act === 'drive') for (const inst of g.list.slice(0, 2)) {   // фары: два луча вперёд
    const o = inst.o.position, L2 = g.T.size[0], H2 = g.T.size[1];
    for (const dz of [-0.35, 0.35]) {
      const a0 = projW(new THREE.Vector3(o.x + L2 * 0.5, o.y + H2 * 0.35, o.z + dz * g.T.size[2])), a1 = projW(new THREE.Vector3(o.x + L2 * 0.5 + 14, o.y + 0.2, o.z + dz * g.T.size[2] * 3));
      const gr = ctx.createLinearGradient(a0.x, a0.y, a1.x, a1.y); gr.addColorStop(0, 'rgba(255,240,200,0.55)'); gr.addColorStop(1, 'rgba(255,240,200,0)');
      const nx = -(a1.y - a0.y), ny = a1.x - a0.x, nl = Math.hypot(nx, ny) || 1, w0 = 6, w1 = 70;
      ctx.fillStyle = gr; ctx.beginPath(); ctx.moveTo(a0.x + nx / nl * w0, a0.y + ny / nl * w0); ctx.lineTo(a1.x + nx / nl * w1, a1.y + ny / nl * w1);
      ctx.lineTo(a1.x - nx / nl * w1, a1.y - ny / nl * w1); ctx.lineTo(a0.x - nx / nl * w0, a0.y - ny / nl * w0); ctx.closePath(); ctx.fill();
      const gl = ctx.createRadialGradient(a0.x, a0.y, 0, a0.x, a0.y, 40); gl.addColorStop(0, 'rgba(255,250,225,0.95)'); gl.addColorStop(1, 'rgba(255,250,225,0)');
      ctx.fillStyle = gl; ctx.beginPath(); ctx.arc(a0.x, a0.y, 40, 0, 7); ctx.fill();
    }
  }
  for (const g of W0.actors) if (g.it.fx === 'sound' || /sound|speaker|loudspeaker|noise/i.test((g.it.label || '') + ' ' + (s.title || '') + ' ' + (s.kicker || ''))) for (const inst of g.list.slice(0, 2)) {   // звуковые волны
    const p = projW(inst.o.position.clone().add(new THREE.Vector3(0, g.T.size[1] * 0.8, 0)));
    ctx.strokeStyle = '#ffd27a'; ctx.lineWidth = 5;
    for (let j = 0; j < 4; j++) { const u = ((lt * 0.8 + j / 4) % 1), r = 40 + 330 * u; alpha((1 - u) * 0.8);
      ctx.beginPath(); ctx.arc(p.x, p.y, r, -Math.PI * 0.85, -Math.PI * 0.15); ctx.stroke(); }
    alpha(1);
  }
  if (W0.set === 'ruins') for (const [sx, sz] of [[-70, -90], [35, -110], [120, -75]]) for (let k = 0; k < 16; k++) {   // дым пожаров над городом
    const age = (t * 0.07 + k / 16) % 1, wp = new THREE.Vector3(sx + age * 12 - (W0.grp.position.x || 0), age * 55, sz), p = projW(wp);
    if (p.z > 1) continue;
    const r = pixelR(wp, 3 + age * 14), gr = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, r);
    gr.addColorStop(0, `rgba(55,52,50,${0.42 * (1 - age)})`); gr.addColorStop(1, 'rgba(55,52,50,0)');
    ctx.fillStyle = gr; ctx.beginPath(); ctx.arc(p.x, p.y, r, 0, 7); ctx.fill();
  }
  const shooter = W0.actors.find((g) => g.it.act === 'fire'), target = W0.actors.find((g) => g.it.act === 'burn' || g.it.act === 'explode');
  if (shooter && shooter.list[0]) {   // выстрел: вспышка у дула, дым, трассер к цели
    const o = shooter.list[0].o, S2 = shooter.T.size, u = lt - dur * 0.35;
    const mz = o.localToWorld(new THREE.Vector3(S2[0] * 0.5 + 0.3, S2[1] * 0.62, 0)), m = projW(mz);
    if (u > 0 && u < 0.2) { const R = 80 + 220 * eout(u / 0.2), gr = ctx.createRadialGradient(m.x, m.y, 0, m.x, m.y, R);
      gr.addColorStop(0, 'rgba(255,255,235,1)'); gr.addColorStop(0.3, 'rgba(255,200,90,0.95)'); gr.addColorStop(1, 'rgba(255,110,30,0)');
      alpha(1 - u / 0.2); ctx.fillStyle = gr; ctx.beginPath(); ctx.arc(m.x, m.y, R, 0, 7); ctx.fill(); alpha(1); }
    for (let j = 0; j < 8 && u > 0 && u < 2.8; j++) { const d = 30 + 160 * rnd(j + 5) * (1 - Math.exp(-u * 3)), r = 18 + 60 * u * (0.6 + rnd(j));
      const x = m.x + d * (o.rotation.y ? -1 : 1), y = m.y - 20 * u - (rnd(j + 7) - 0.5) * 60 * u, gr = ctx.createRadialGradient(x, y, 0, x, y, r);
      gr.addColorStop(0, `rgba(200,196,188,${0.35 * (1 - u / 2.8)})`); gr.addColorStop(1, 'rgba(200,196,188,0)'); ctx.fillStyle = gr; ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.fill(); }
    if (target && target.list[0] && u > 0 && u < 0.14) {
      const tc = projW(target.list[0].o.position.clone().add(new THREE.Vector3(0, target.T.size[1] * 0.5, 0))), k = u / 0.14;
      ctx.strokeStyle = 'rgba(255,230,160,0.95)'; ctx.lineWidth = 5; ctx.beginPath();
      ctx.moveTo(lerp(m.x, tc.x, Math.max(0, k - 0.35)), lerp(m.y, tc.y, Math.max(0, k - 0.35))); ctx.lineTo(lerp(m.x, tc.x, k), lerp(m.y, tc.y, k)); ctx.stroke();
    }
  }
  if (target && target.it.act === 'burn') for (const inst of target.list.slice(0, 2)) {   // подбит: вспышка, огонь и чёрный дым столбом
    const u = lt - dur * 0.45; if (u < 0) continue;
    const base = inst.o.position.clone().add(new THREE.Vector3(0, target.T.size[1] * 0.8, 0)), p = projW(base);
    if (u < 0.6) { const R = 90 + 380 * eout(u / 0.6), gr = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, R);
      gr.addColorStop(0, `rgba(255,240,200,${1 - u / 0.6})`); gr.addColorStop(0.35, `rgba(255,140,40,${0.8 * (1 - u / 0.6)})`); gr.addColorStop(1, 'rgba(80,50,30,0)');
      ctx.fillStyle = gr; ctx.beginPath(); ctx.arc(p.x, p.y, R, 0, 7); ctx.fill(); }
    for (let k = 0; k < 14; k++) { const age = ((u * 0.35 + k / 14) % 1), wp = base.clone().add(new THREE.Vector3(-age * 3, age * 14, 0)), q = projW(wp), r = pixelR(wp, 0.8 + age * 4.5);
      const gr = ctx.createRadialGradient(q.x, q.y, 0, q.x, q.y, r); gr.addColorStop(0, `rgba(30,28,26,${0.55 * (1 - age) * Math.min(1, u / 0.5)})`); gr.addColorStop(1, 'rgba(30,28,26,0)');
      ctx.fillStyle = gr; ctx.beginPath(); ctx.arc(q.x, q.y, r, 0, 7); ctx.fill(); }
    for (let k = 0; k < 6; k++) { const fl = 0.6 + 0.4 * Math.sin(t * 17 + k * 2), r = 30 * fl + 14 * k * 0.3, x = p.x + (rnd(k) - 0.5) * 60, y = p.y - k * 10;
      const gr = ctx.createRadialGradient(x, y, 0, x, y, r); gr.addColorStop(0, `rgba(255,200,80,${0.8 * Math.min(1, u / 0.4)})`); gr.addColorStop(1, 'rgba(255,90,20,0)');
      ctx.fillStyle = gr; ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.fill(); }
  }
  for (const g of W0.actors) if (g.it.act === 'explode') {   // взрыв: вспышка, огненный шар, обломки
    const u = lt - dur * 0.45; if (u < 0 || u > 3) continue;
    for (const inst of g.list.slice(0, 3)) {
      const p = projW(inst.o.position.clone().add(new THREE.Vector3(0, g.T.size[1] * 0.5, 0)));
      const r = 60 + 420 * eout(u / 1.2), a = 1 - u / 3;
      const gr = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, r);
      gr.addColorStop(0, `rgba(255,245,200,${a})`); gr.addColorStop(0.3, `rgba(255,150,40,${0.85 * a})`); gr.addColorStop(0.7, `rgba(90,60,50,${0.5 * a})`); gr.addColorStop(1, 'rgba(40,40,40,0)');
      ctx.fillStyle = gr; ctx.beginPath(); ctx.arc(p.x, p.y, r, 0, 7); ctx.fill();
      for (let j = 0; j < 18; j++) { const ang = rnd(j + 3) * 6.28, d = 30 + 520 * eout(u / 1.6) * rnd(j + 5); alpha(a); ctx.fillStyle = j % 3 ? '#ffb347' : '#3a3a3a';
        ctx.beginPath(); ctx.arc(p.x + Math.cos(ang) * d, p.y + Math.sin(ang) * d - 120 * u + 160 * u * u * rnd(j), 4 + 6 * rnd(j + 8), 0, 7); ctx.fill(); }
      if (u < 0.2) { alpha(0.5 * (1 - u / 0.2)); ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, W, H); }
      alpha(1);
    }
  }
  if (W0.set === 'underwater') for (const g of W0.actors) if (g.it.act === 'swim') for (const inst of g.list.slice(0, 2)) {   // след пузырей
    const p = projW(inst.o.position.clone().add(new THREE.Vector3(-g.T.size[0] * 0.5, g.T.size[1] * 0.5, 0)));
    bubbles(t, p.x, p.y, s.s, 26, 90, 2.6);
  }
  if (STORY_CAM.mode === 'aerial') {   // вид «с разведчика»: видоискатель, перекрестие, подпись
    ctx.save(); ctx.strokeStyle = 'rgba(255,255,255,0.75)'; ctx.lineWidth = 2;
    const cx = W / 2, cy = 930;
    ctx.beginPath(); ctx.arc(cx, cy, 170, 0, 7); ctx.stroke();
    for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) { ctx.beginPath(); ctx.moveTo(cx + dx * 120, cy + dy * 120); ctx.lineTo(cx + dx * 230, cy + dy * 230); ctx.stroke(); }
    bracket(90, 640, 1, 1, 60); bracket(W - 90, 640, -1, 1, 60); bracket(90, 1230, 1, -1, 60); bracket(W - 90, 1230, -1, -1, 60);
    font(500, 24, MONO); ctx.fillStyle = '#fff'; alpha(0.85); ctx.fillText('RECON CAMERA', 100, 680);
    if (Math.floor(t * 2) % 2) { ctx.fillStyle = '#ff4d4d'; ctx.beginPath(); ctx.arc(W - 120, 672, 9, 0, 7); ctx.fill(); }
    ctx.restore(); alpha(1);
  }
  const m = (s.cast || [])[0] || {};   // ✓ / ✗ и подпись над героем
  if (!m.mark && !m.label) return;
  const fb = storyFocus(W0), top = projW(new THREE.Vector3(fb.c.x, (fb.b ? fb.b.max.y : fb.c.y) + 0.4, fb.c.z));
  const st = Math.min(1.2, dur * 0.3), q = clamp((lt - st) / 0.35), out = clamp((s.e - t) / 0.3);
  if (q <= 0) return;
  const sc = q < 1 ? 1 + 0.35 * Math.sin(q * Math.PI) : 1, x = clamp(top.x, 160, W - 160), y = clamp(top.y - 110, 620, 1100), R2 = 70 * sc;
  alpha(out); ctx.save(); ctx.shadowColor = 'rgba(0,0,0,0.45)'; ctx.shadowBlur = 24;
  if (m.mark) {
    ctx.fillStyle = m.mark === 'check' ? '#2fbf71' : '#e5484d'; ctx.beginPath(); ctx.arc(x, y, R2, 0, 7); ctx.fill();
    ctx.shadowBlur = 0; ctx.strokeStyle = '#fff'; ctx.lineWidth = 16 * sc; ctx.lineCap = 'round'; ctx.beginPath();
    if (m.mark === 'check') { ctx.moveTo(x - R2 * 0.42, y + R2 * 0.02); ctx.lineTo(x - R2 * 0.1, y + R2 * 0.34); ctx.lineTo(x + R2 * 0.45, y - R2 * 0.32); }
    else { ctx.moveTo(x - R2 * 0.36, y - R2 * 0.36); ctx.lineTo(x + R2 * 0.36, y + R2 * 0.36); ctx.moveTo(x + R2 * 0.36, y - R2 * 0.36); ctx.lineTo(x - R2 * 0.36, y + R2 * 0.36); }
    ctx.stroke();
  }
  if (m.label) {
    font(800, 52); const txt = m.label.toUpperCase(), tw = ctx.measureText(txt).width, ly = y + (m.mark ? R2 + 64 : 0);
    ctx.shadowBlur = 0; alpha(out * 0.85); ctx.fillStyle = 'rgba(10,12,14,0.75)'; ctx.fillRect(x - tw / 2 - 22, ly - 50, tw + 44, 68);
    alpha(out); ctx.fillStyle = m.mark === 'check' ? '#7ef0ae' : m.mark === 'cross' ? '#ff8a8d' : '#ffffff'; ctx.textAlign = 'center';
    ctx.fillText(txt, x, ly + 2); ctx.textAlign = 'left';
  }
  ctx.restore(); alpha(1);
}

function frame(t) {
  const i = sceneIndex(t), s = D.scenes[i];
  const lt0 = t - s.s;
  if (model) {
    for (const sp of model.spin) sp.o.rotation[sp.axis] = t * sp.speed;
    model.group.position.set(0, Math.sin(t * 0.6) * 0.06, 0);
    if (model.turret) { const tr = turretAt(t); model.turret.rotation.y = tr.y; if (model.gun) model.gun.rotation.z = tr.e * model.gunDir; }
    if (model.gun && model.gunRest && model.recoil) {   // откат ствола: резко назад, плавно вперёд
      let k = 0;
      for (const f of FIRE) { const u = t - f; if (u >= 0 && u < 1.0) k = u < 0.05 ? u / 0.05 : 1 - eout((u - 0.05) / 0.9); }
      model.gun.position.copy(model.gunRest); model.gun.position.x -= model.gunDir * model.recoil * k;
    }
    model.group.rotation.z = 0;
    if (driveScene(s, i)) {   // едет: дрожь корпуса и покачивание
      const a = Math.min(eout((t - s.s) / 0.6), clamp((s.e - t) / 0.5));
      model.group.position.y += a * (0.018 * Math.sin(t * 43) + 0.03 * Math.sin(t * 5.3));
      model.group.rotation.z = a * 0.006 * Math.sin(t * 3.1);
    }
    let shake = 0;
    for (const f of FIRE) { const u = t - f; if (u >= 0 && u < 0.35) shake = 0.05 * (1 - u / 0.35); }
    if (shake) { model.group.position.x += shake * Math.sin(t * 95); model.group.position.y += shake * Math.cos(t * 81); }
    if (model.dyn && model.dyn.length) {   // выноски на башню и ствол едут вместе с ними
      model.group.updateMatrixWorld(true);
      for (const [name, mk] of model.dyn) model.group.worldToLocal(mk.getWorldPosition(model.anchors[name]));
    }
    const mode = s.type === 'armor' || s.type === 'inside' ? 'section' : s.type === 'hit' ? 'xray' : 'normal';
    setMode(mode);
    if (mode === 'section') CLIP.constant = lerp((model.halfW || 3) + 0.4, 0, eio((lt0 - 0.25) / 1.0));
  }
  lookFrame(t, i);
  const story = LOOK.startsWith('story') && storyFrame(t, i);
  if (!story) cameraAt(t);
  renderLook();
  drawClouds(t);
  ctx.clearRect(0, 0, W, H);
  if (LOOK === 'deep' || LOOK === 'story-deep') marineSnow(t); else if (!story) particles(t);
  if (D.subject.kind === 'plane') streaks(t);
  if (!model && !story) noModelDecor(t);
  if ((story && LOOK === 'story') || LOOK === 'outdoor') storyScrim(['chart', 'grid', 'map', 'timeline'].includes(s.type));
  if (LOOK === 'studio') studioHud(t, i);
  header(t);
  if (!question(t, i)) (LOOK === 'studio' ? titlesStudio : titles)(t, i);
  if (s.type === 'chart') chart(t, i);
  if (s.type === 'grid') grid(t, i);
  if (s.type === 'map') map(t, i);
  if (s.type === 'timeline') timeline(t, i);
  if (model && s.type === 'armor') armorScene(t, i);
  if (model && s.type === 'hit') hitScene(t, i);
  if (model) { fireFx(t); if (driveScene(s, i) || LOOK === 'outdoor') driveFx(t, i); }
  callouts(t, i);
  if (LOOK === 'deep') deepHud(t, i);
  if (story) storyHud(t, i);
  passport(t, i);
  if (false && i > 0 && lt0 < 0.45) {   // переход: быстрая световая полоса по диагонали и короткая вспышка (в студии — чистая смена кадра, как в референсе)
    const k = lt0 / 0.45, x = -400 + (W + 800) * eout(k);
    ctx.save(); alpha(0.16 * (1 - k)); ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, W, H);
    alpha(0.4 * (1 - k)); ctx.translate(x, 0); ctx.transform(1, 0, -0.35, 1, 0, 0);
    const gsw = ctx.createLinearGradient(-150, 0, 150, 0);
    gsw.addColorStop(0, 'rgba(255,255,255,0)'); gsw.addColorStop(0.5, P.accent); gsw.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = gsw; ctx.fillRect(-150, -200, 300, H + 400); ctx.restore(); alpha(1);
  }
  const fade = 1 - Math.min(1, t / 0.3, (D.T - t) / 0.4);   // мягкое начало/конец — из чёрного и в чёрный
  if (fade > 0) { alpha(fade); ctx.fillStyle = '#000'; ctx.fillRect(0, 0, W, H); alpha(1); }
  return true;
}

async function init(data) {
  D = data; P = PALETTES[D.palette] || PALETTES.graphite;
  D.subject = D.subject || {};
  bgc = document.getElementById('bg'); ov = document.getElementById('ov'); ctx = ov.getContext('2d');
  LOOK = D.look === 'story' ? 'story' : D.subject.glb ? (D.look || '') : '';
  if (LOOK === 'outdoor') P = { ...PALETTES.graphite, accent: '#ffb547' };   // без настоящей модели образ не нужен
  if (LOOK === 'deep') P = { ...PALETTES.navy, accent: '#ffc35a', dim: '#a9c9d2' };
  if (LOOK === 'studio') P = { ...PALETTES.graphite, accent: '#ff9a3c', dim: '#9aa1a8' };
  drawBg();
  renderer = new THREE.WebGLRenderer({ canvas: document.getElementById('gl'), antialias: true, alpha: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(1); renderer.setSize(W, H, false);
  renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = LOOK === 'deep' ? 1.15 : LOOK === 'studio' ? 1.2 : 1.3;
  renderer.outputColorSpace = THREE.SRGBColorSpace; renderer.setClearColor(0x000000, 0);
  scene3 = new THREE.Scene();
  const pm = new THREE.PMREMGenerator(renderer);
  scene3.environment = pm.fromScene(new RoomEnvironment(), 0.04).texture;
  scene3.environmentIntensity = LOOK === 'deep' ? 0.45 : LOOK === 'studio' ? 1.05 : 0.95;
  if (LOOK === 'deep') {   // свет сверху сквозь воду, бирюзовый
    const key = new THREE.DirectionalLight(0xbff6ff, 2.6); key.position.set(3, 14, 5); scene3.add(key);
    const rim = new THREE.DirectionalLight(0x5fc8d8, 1.0); rim.position.set(-8, 3, -10); scene3.add(rim);
    scene3.add(new THREE.HemisphereLight(0x8fdbe2, 0x0b1d20, 1.0));
  } else if (LOOK === 'studio') {   // студийный: верхний софтбокс + контровой по краям
    const key = new THREE.DirectionalLight(0xffffff, 2.6); key.position.set(4, 12, 7); scene3.add(key);
    const rim = new THREE.DirectionalLight(0xdfe9ff, 2.2); rim.position.set(-9, 5, -11); scene3.add(rim);
    scene3.add(new THREE.HemisphereLight(0xe8ecf0, 0x202326, 0.9));
    const fill = new THREE.DirectionalLight(0xfff3e4, 0.8); fill.position.set(-5, 2, 9); scene3.add(fill);
  } else {
    const key = new THREE.DirectionalLight(0xffffff, 2.4); key.position.set(6, 10, 8); scene3.add(key);
    const rim = new THREE.DirectionalLight(0x9fc4ff, 1.4); rim.position.set(-8, 4, -10); scene3.add(rim);
    scene3.add(new THREE.HemisphereLight(0xe6edf5, 0x3a4048, 1.15));
    const fill = new THREE.DirectionalLight(0xfff1dc, 1.1); fill.position.set(-5, 3, 9); scene3.add(fill);
  }
  cam = new THREE.PerspectiveCamera(32, W / H, 0.1, 400);
  renderer.localClippingEnabled = true;
  if (LOOK === 'story' || LOOK === 'outdoor') {   // 3D-история / техника на местности: свет с тенями, модели-участники, миры сцен
    renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap; renderer.toneMappingExposure = 1.05;
    scene3.environmentIntensity = 0.3;
    STY.sun = new THREE.DirectionalLight(0xfff1dc, 3.0); STY.sun.castShadow = true; STY.sun.shadow.mapSize.set(2048, 2048);
    STY.sun.shadow.bias = -0.0004; STY.sun.shadow.normalBias = 0.03; STY.sun.shadow.camera.near = 1; STY.sun.shadow.camera.far = 220;
    scene3.add(STY.sun, STY.sun.target); STY.hemi = new THREE.HemisphereLight(0xcfe3f5, 0x4b5a3a, 1.1); scene3.add(STY.hemi);
    scene3.children.filter((o) => o.isLight && o !== STY.sun && o !== STY.hemi).forEach((o) => { o.intensity = 0; });
    await storyLoad();
    if (LOOK === 'story') for (let j = 0; j < D.scenes.length; j++) if (D.scenes[j].type === 'story') { try { STY.worlds[j] = await storyWorld(j); } catch (e) { console.log('world fail', j, e); } }
  }
  model = LOOK === 'story' ? null : await loadModel();
  if (model) scene3.add(model.group);
  try { setupLook(); } catch (e) { console.log('look fail', e); }
  // нет нужной геометрии (лоб не нашёлся) → сцена попадания становится обычной сценой с выноской
  D.scenes.forEach((s) => {
    if (s.type === 'hit' && !(model && plateFor(s))) { s.type = 'model'; s.callouts = [{ part: 'front_armor', label: `${s.mm} mm` }]; }
    if (s.type === 'armor' && !model) s.type = 'model';
  });
  FIRE = []; TK = turretKeys(); window.TURRET_KEYS = TK; window.FIRE = FIRE;
  window.MODEL_INFO = { turret: model && model.turret ? model.turretHow : '', gun: !!(model && model.gun),
    plates: model && model.plates ? Object.fromEntries(Object.entries(model.plates).map(([k, g]) => [k, Math.round(g.angle)])) : {} };
  window.ANCHORS = model ? Object.keys(model.anchors) : [];
  await document.fonts.ready;
  frame(0);
  return { anchors: window.ANCHORS, note: window.MODEL_NOTE || '', dims: window.MODEL_DIMS || null, info: window.MODEL_INFO, fire: window.FIRE || [] };
}

window.init = init;
window.LKdbg = () => LK;
window.STYdbg = () => STY;
window.R3 = () => ({ renderer, scene3, cam });
window.frame = frame;
window.engineReady = true;
