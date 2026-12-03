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
}
function drawBg() {
  bgBase = document.createElement('canvas'); bgBase.width = W; bgBase.height = H;
  const g = bgBase.getContext('2d');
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
  if (model && s.type === 'model' && focus && model.anchors[focus] && s.zoom !== false) {
    const a = model.anchors[focus];
    v.tx = lerp(v.tx, a.x, 0.6); v.ty = lerp(v.ty, a.y, 0.6); v.tz = a.z * 0.5;
    const r = model.radius[focus] || 0.6;   // крупные детали (корпус, гусеницы) и вид сверху — без сильного наезда
    v.dist *= r >= 1 || v.el > 45 ? 0.88 : 0.62 + 0.12 * Math.min(2, r);
  }
  if (s.type === 'number') { v.shift = -0.04; }
  if (['chart', 'grid', 'timeline'].includes(s.type)) { v.shift = -0.075; v.dist *= 1.75; v.az = (i % 2 ? -1 : 1) * 22; v.el = 14; v.tx = 0; v.ty = 0.3; v.tz = 0; }
  if (s.type === 'map') { v.shift = -0.1; v.dist *= 2.4; v.az = 12; v.el = 12; v.tx = 0; v.ty = 0.3; v.tz = 0; }
  if (!model) { v.az = i * 25; }
  return v;
}
function poseAt(i, lt) {
  const v = poseFor(i), s = D.scenes[i], dur = s.e - s.s, special = s.type === 'armor' || s.type === 'hit';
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
  if (model) p.dist = Math.max(p.dist, 22);   // ближе — модель налезает на плашку и субтитры
  const az = THREE.MathUtils.degToRad(p.az), el = THREE.MathUtils.degToRad(p.el);
  const tgt = new THREE.Vector3(p.tx, p.ty, p.tz);
  if (s.type === 'hit') { const k = hitShake(lt); tgt.x += k * Math.sin(t * 90); tgt.y += k * Math.cos(t * 77); }
  const place = () => {
    cam.position.set(tgt.x + p.dist * Math.cos(el) * Math.sin(az), tgt.y + p.dist * Math.sin(el), tgt.z + p.dist * Math.cos(el) * Math.cos(az));
    cam.lookAt(tgt);
    cam.setViewOffset(W, H, 0, p.shift * H, W, H);
    cam.updateMatrixWorld();
  };
  place();
  // модель держится в полосе между заголовком и плашкой: вылезает — камера отъезжает (плавно, кадр за кадром)
  if (model && model.samples && (s.type === 'model' || s.type === 'number')) {
    model.group.updateMatrixWorld(true);
    const last = i === D.scenes.length - 1, nst = last && D.stats ? D.stats.length : 0;
    const yb = nst ? 1408 - (62 + nst * 50) - 18 : 1262, yt = last && D.question ? 640 : 545;   // финал: над таблицей, под вопросом
    const cy = H / 2 - p.shift * H, v = new THREE.Vector3();
    for (let it = 0; it < 3; it++) {
      let top = 1e9, bot = -1e9;
      for (const q of model.samples) { v.copy(q); model.group.localToWorld(v); v.project(cam); const y = (1 - v.y) / 2 * H; if (v.z < 1) { top = Math.min(top, y); bot = Math.max(bot, y); } }
      const r = Math.max((bot - cy) / Math.max(40, yb - cy), (cy - top) / Math.max(40, cy - yt), 1);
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
  return { R, note: note ? note + 'поставлена ровно' : '' };
}

// ---------- материалы: разрез, X-ray, камуфляж (один шейдер-патч на все материалы модели) ----------
const FX = { uXray: { value: 0 }, uSection: { value: 0 }, uCap: { value: new THREE.Color(0x30353c) } };
const CLIP = new THREE.Plane(new THREE.Vector3(0, 0, -1), 1e4);   // оставляет z < constant (камера смотрит с +z)
const MATS = new Set();
let fxMode = 'normal';
// исторические окраски — только цвета по стандартам (RAL и т.п.), без чужих текстур: [основа, пятна 1, пятна 2], пороги, размер пятен
const CAMO = {
  de_late: { c: [0x8c7543, 0x37452a, 0x5a2d1c], k: [0.6, 0.61], s: 0.8 },    // Dunkelgelb RAL 7028 + Olivgrün RAL 6003 + Rotbraun RAL 8017 (1943–45)
  de_grey: { c: [0x3a3f44, 0x43484d, 0x303438], k: [0.64, 0.68], s: 0.7 },   // Panzergrau RAL 7021 (1939–42)
  su_green: { c: [0x4e5933, 0x434c2b, 0x5d653a], k: [0.62, 0.66], s: 0.7 },  // советский 4БО
  ru_3tone: { c: [0x4f5934, 0x222319, 0x84775a], k: [0.6, 0.62], s: 0.85 },  // РФ 2000-х: зелёный, чёрный, песок
  us_od: { c: [0x535532, 0x47492c, 0x5e603c], k: [0.64, 0.68], s: 0.7 },     // Olive Drab (WW2)
  uk_khaki: { c: [0x5e5c3c, 0x4b4a32, 0x6a684b], k: [0.64, 0.68], s: 0.7 },  // SCC 15 (WW2)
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
  return c * (0.86 + 0.26 * cfbm(p * 3.3 + 40.0));   // грязь и выгоревшие места
}`;

function patchMat(m, camo) {
  if (!m || MATS.has(m)) return;
  MATS.add(m);
  m.userData.fx0 = { t: m.transparent, dw: m.depthWrite, b: m.blending, side: m.side };
  m.side = THREE.DoubleSide; m.clippingPlanes = [CLIP];
  const cu = camo ? { uC0: { value: new THREE.Color(camo.c[0]) }, uC1: { value: new THREE.Color(camo.c[1]) },
    uC2: { value: new THREE.Color(camo.c[2]) }, uCk: { value: new THREE.Vector2(...camo.k) }, uCs: { value: camo.s } } : null;
  m.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, FX, cu || {});
    sh.vertexShader = 'varying vec3 vXr;\n' + (cu ? 'attribute vec3 aCamo; varying vec3 vCamo;\n' : '') +
      sh.vertexShader.replace('#include <project_vertex>', '#include <project_vertex>\n vXr = mvPosition.xyz;' + (cu ? ' vCamo = aCamo;' : ''));
    let f = 'uniform float uXray; uniform float uSection; uniform vec3 uCap; varying vec3 vXr;\n' + (cu ? CAMO_GLSL + '\n' : '') + sh.fragmentShader;
    if (cu) f = f.replace('vec4 diffuseColor = vec4( diffuse, opacity );', 'vec4 diffuseColor = vec4( camoColor(vCamo), opacity );');
    f = f.replace('#include <dithering_fragment>', `#include <dithering_fragment>
  if (uSection > 0.5 && !gl_FrontFacing) {   // срез: внутренность корпуса — сплошная штриховка, как на чертеже
    float h = step(0.78, fract((gl_FragCoord.x + gl_FragCoord.y) / 18.0));
    gl_FragColor = vec4(mix(uCap, vec3(0.62, 0.66, 0.72), h * 0.55), 1.0);
  }
  if (uXray > 0.001) {   // X-ray: светятся только контуры (френель)
    vec3 nn = normalize(cross(dFdx(vXr), dFdy(vXr)));
    float fr = pow(1.0 - abs(dot(nn, normalize(-vXr))), 1.7);
    gl_FragColor = vec4(mix(gl_FragColor.rgb, vec3(0.32, 0.72, 1.0) * (0.035 + 0.62 * fr), uXray), 1.0);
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
function carveTank(base, meshes, wantLow) {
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
  if (!tBox || wantLow) for (const o of meshes) if (!labels.has(o)) comps.push(...meshComponents(o));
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
      for (const c of comps) {   // ствол: длинная деталь в коридоре башни, выходит за её габарит
        const b = c.box, s = SZ(b), p = CT(b);
        if (b.min.y < y0) continue;
        if (s.x > 3 * Math.max(s.y, s.z) && s.x > 0.08 * S.x && p.z > tBox.min.z && p.z < tBox.max.z && p.y > tBox.min.y && p.y < tBox.max.y &&
            (b.max.x > tBox.max.x + m || b.min.x < tBox.min.x - m)) { c.label = 2; (gBox = gBox || new THREE.Box3()).union(b); }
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
        if (b.min.y >= y0 && p.x > tBox.min.x - m && p.x < tBox.max.x + m && p.z > tBox.min.z - m && p.z < tBox.max.z + m) c.label = 1;
      }
    }
  }
  if (wantLow) for (const c of comps) {
    const b = c.box;
    if (!c.label && b.max.y < all.min.y + 0.42 * S.y && SZ(b).y < 0.45 * S.y) c.label = 3;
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
    const tris = [[], [], [], []];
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
          if (m.map || (o.geometry.attributes && o.geometry.attributes.color) || hsl.s > 0.12 || hsl.l < 0.45) colored++;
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
        try { parts = carveTank(base, meshes0, paint); } catch (e) { console.log('carve fail', e); parts = { gunDir: 1 }; }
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
      base.traverse((o) => { if (o.isMesh) [].concat(o.material).forEach((m) => patchMat(m, null)); });
      let box = new THREE.Box3().setFromObject(base), size = SZ(box);
      const spin = new THREE.Group(); spin.add(base);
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
      return { group: outer, anchors: A, radius: R, spin: [], turret: parts.pivot || null, gun: parts.gun || null, gunDir: parts.gunDir || 1,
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
  alpha(a * 0.45); ctx.fillStyle = '#05070a'; ctx.fillRect(PADX, y0, W - 2 * PADX, h);
  alpha(a * 0.45); ctx.strokeStyle = '#fff'; ctx.lineWidth = 1.5; ctx.strokeRect(PADX, y0, W - 2 * PADX, h);
  ctx.fillStyle = '#fff'; alpha(a * 0.25); ctx.fillRect(PADX, y0 + 48, W - 2 * PADX, 1);
  ctx.textBaseline = 'middle';
  const ta = inout(t, since(i, 'tag'), until(i, 'tag'), 0.3, 0.2);
  alpha(a * ta); font(700, 24); ctx.fillStyle = P.text;
  const tg = stats ? (D.statsTitle || 'summary') : (s.tag || D.subject.category || '');
  ctx.fillText(tg.charAt(0).toUpperCase() + tg.slice(1).toLowerCase(), PADX + 18, y0 + 25);
  alpha(a * 0.75); font(400, 24); ctx.fillStyle = P.dim; ctx.textAlign = 'right';
  ctx.fillText(D.subject.name || '', W - PADX - 18, y0 + 25); ctx.textAlign = 'left';
  if (stats) {
    stats.forEach((r, k) => {
      const ra = eout((t - s.s - 0.4 - k * 0.45) / 0.4), y = y0 + 48 + rowH * (k + 0.55);
      alpha(a * ra); font(400, 30); ctx.fillStyle = P.dim; ctx.fillText(r.k, PADX + 18 + (1 - ra) * 14, y);
      font(600, 34); ctx.fillStyle = P.text; ctx.textAlign = 'right'; ctx.fillText(r.v, W - PADX - 18, y); ctx.textAlign = 'left';
      if (k) { alpha(a * ra * 0.15); ctx.fillStyle = '#fff'; ctx.fillRect(PADX + 18, y - rowH / 2, W - 2 * PADX - 36, 1); }
    });
  } else {
    const t0 = since(i, 'note'), na = clamp((until(i, 'note') - t) / 0.2);
    const full = wrap(s.note || '', W - 2 * PADX - 60)[0] || '';
    const n = Math.floor(clamp((t - t0 - 0.35) * 34, 0, full.length));
    alpha(a * na); font(400, 32); ctx.fillStyle = P.text;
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
  if (focus && model.anchors[focus] && s.type === 'model') {
    const p = project(model.anchors[focus]);
    const r = clamp(pixelRadius(model.anchors[focus], model.radius[focus] || 0.6), 50, 330);
    rings(t, p.x, p.y, r, Math.min(eout((lt - 0.2) / 0.6), out));
  }
  list.forEach((c, k) => {
    const st = 0.45 + 0.55 * k, a = Math.min(clamp((lt - st) / 0.35), out);
    if (a <= 0) return;
    const p = project(model.anchors[c.part]);
    if (p.z > 1 || p.x < 40 || p.x > W - 40 || p.y < 380 || p.y > 1280) return;   // деталь за кадром — без выноски
    const dir = p.x < W * 0.55 ? 1 : -1;
    const ex = clamp(p.x + dir * (150 + 30 * k), 140, W - 140), ey = clamp(p.y - 170 - 90 * k, 610, 1240);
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
    alpha(pa); ctx.fillStyle = k === xy.length - 1 ? P.accent : '#fff'; ctx.beginPath(); ctx.arc(x, y, 9, 0, 7); ctx.fill();
    if (k === xy.length - 1) { ctx.strokeStyle = P.accent; ctx.lineWidth = 2; alpha(pa * (1 - ((t * 0.8) % 1))); ctx.beginPath(); ctx.arc(x, y, 12 + 40 * ((t * 0.8) % 1), 0, 7); ctx.stroke(); alpha(pa); }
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
  const s = D.scenes[i], a = Math.min(eout((t - s.s) / 0.6), clamp((s.e - t) / 0.5));
  if (a <= 0) return;
  const c = project(new THREE.Vector3(0, 0.55, 0)), f = project(new THREE.Vector3(1, 0.55, 0));
  let dx = f.x - c.x, dy = f.y - c.y; const dl = Math.hypot(dx, dy);
  if (dl > 4) {   // линии бегут назад вдоль корпуса (если танк не смотрит прямо на нас)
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
    const mode = s.type === 'armor' ? 'section' : s.type === 'hit' ? 'xray' : 'normal';
    setMode(mode);
    if (mode === 'section') CLIP.constant = lerp((model.halfW || 3) + 0.4, 0, eio((lt0 - 0.25) / 1.0));
  }
  cameraAt(t);
  renderer.render(scene3, cam);
  drawClouds(t);
  ctx.clearRect(0, 0, W, H);
  particles(t);
  if (D.subject.kind === 'plane') streaks(t);
  if (!model) noModelDecor(t);
  header(t);
  if (!question(t, i)) titles(t, i);
  if (s.type === 'chart') chart(t, i);
  if (s.type === 'grid') grid(t, i);
  if (s.type === 'map') map(t, i);
  if (s.type === 'timeline') timeline(t, i);
  if (model && s.type === 'armor') armorScene(t, i);
  if (model && s.type === 'hit') hitScene(t, i);
  if (model) { fireFx(t); if (driveScene(s, i)) driveFx(t, i); }
  callouts(t, i);
  passport(t, i);
  if (i > 0 && lt0 < 0.45) {   // переход: быстрая световая полоса по диагонали и короткая вспышка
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
  drawBg();
  renderer = new THREE.WebGLRenderer({ canvas: document.getElementById('gl'), antialias: true, alpha: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(1); renderer.setSize(W, H, false);
  renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.3;
  renderer.outputColorSpace = THREE.SRGBColorSpace; renderer.setClearColor(0x000000, 0);
  scene3 = new THREE.Scene();
  const pm = new THREE.PMREMGenerator(renderer);
  scene3.environment = pm.fromScene(new RoomEnvironment(), 0.04).texture; scene3.environmentIntensity = 0.95;
  const key = new THREE.DirectionalLight(0xffffff, 2.4); key.position.set(6, 10, 8); scene3.add(key);
  const rim = new THREE.DirectionalLight(0x9fc4ff, 1.4); rim.position.set(-8, 4, -10); scene3.add(rim);
  scene3.add(new THREE.HemisphereLight(0xe6edf5, 0x3a4048, 1.15));
  const fill = new THREE.DirectionalLight(0xfff1dc, 1.1); fill.position.set(-5, 3, 9); scene3.add(fill);
  cam = new THREE.PerspectiveCamera(32, W / H, 0.1, 400);
  renderer.localClippingEnabled = true;
  model = await loadModel();
  if (model) scene3.add(model.group);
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
window.frame = frame;
window.engineReady = true;
