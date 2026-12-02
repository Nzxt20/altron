// Параметрические 3D-модели техники (своя геометрия → без лицензий). Длина модели = 10, нос/бак смотрит в +X.
// Каждая модель возвращает {group, anchors: {имя: Vector3}, spin: [объекты, которые крутятся (винты)], radius: {имя: r}}.
import * as THREE from 'three';

const V = (x, y, z) => new THREE.Vector3(x, y, z);

export function materials(pal) {
  const clay = new THREE.MeshStandardMaterial({ color: pal.clay, roughness: 0.55, metalness: 0.12 });
  const deck = new THREE.MeshStandardMaterial({ color: pal.deck, roughness: 0.75, metalness: 0.05 });
  const dark = new THREE.MeshStandardMaterial({ color: 0x3b4047, roughness: 0.5, metalness: 0.35 });
  const glass = new THREE.MeshStandardMaterial({ color: 0x1b2430, roughness: 0.15, metalness: 0.6 });
  // корпус корабля: по высоте — светлый борт, тёмная полоса ватерлинии, красное днище (текстура по оси v)
  const c = document.createElement('canvas'); c.width = 4; c.height = 256;
  const g = c.getContext('2d');
  const hex = (n) => '#' + n.toString(16).padStart(6, '0');
  g.fillStyle = hex(pal.hullLow); g.fillRect(0, 0, 4, 256);
  g.fillStyle = '#2a2e33'; g.fillRect(0, 0, 4, 128 + 8);
  g.fillStyle = hex(pal.clay); g.fillRect(0, 0, 4, 128 - 4);
  const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace; tex.magFilter = THREE.LinearFilter;
  const hull = new THREE.MeshStandardMaterial({ map: tex, roughness: 0.6, metalness: 0.1 });
  return { clay, deck, dark, glass, hull };
}

function edges(mesh, op = 0.28) {
  const e = new THREE.LineSegments(new THREE.EdgesGeometry(mesh.geometry, 28),
    new THREE.LineBasicMaterial({ color: 0x15181c, transparent: true, opacity: op }));
  mesh.add(e);
  return mesh;
}

function box(w, h, d, mat, x, y, z) {
  const m = edges(new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat));
  m.position.set(x, y, z);
  return m;
}

function cyl(rt, rb, h, mat, seg = 24) {
  return edges(new THREE.Mesh(new THREE.CylinderGeometry(rt, rb, h, seg), mat), 0.12);
}

// ствол вдоль +X из точки (0,0,0)
function barrel(len, r, mat) {
  const g = new THREE.CylinderGeometry(r * 0.8, r, len, 12);
  g.rotateZ(-Math.PI / 2); g.translate(len / 2, 0, 0);
  return new THREE.Mesh(g, mat);
}

// ---------------- корабль ----------------
export function ship(p, M) {
  const grp = new THREE.Group(), A = {}, R = {}, spin = [];
  const Lm = p.length_m || 250, Bm = p.beam_m || Lm / 7;
  const B = Math.min(2.2, Math.max(0.9, 10 * Bm / Lm));
  const hD = 0.42, hK = 0.36, N = 72, Mseg = 18;
  const halfB = (u) => {
    if (u < 0.1) return B / 2 * Math.sqrt(0.55 + 0.45 * u / 0.1);
    if (u < 0.6) return B / 2;
    const k = (u - 0.6) / 0.4;
    return Math.max(0.004, B / 2 * Math.pow(Math.max(0, 1 - Math.pow(k, 1.9)), 0.7));
  };
  const deckY = (u) => hD + 0.2 * Math.pow(Math.max(0, (u - 0.62) / 0.38), 2);
  const keelY = (u) => {
    let y = -hK;
    if (u > 0.86) y *= 1 - 0.7 * Math.pow((u - 0.86) / 0.14, 2);
    if (u < 0.08) y *= 0.45 + 0.55 * u / 0.08;
    return y;
  };
  const nOf = (u) => 2.4 + 3.6 * Math.sin(Math.PI * Math.min(1, Math.max(0, (u - 0.02) / 0.9)));
  const X = (u) => (u - 0.5) * 10;
  const vMin = -hK - 0.05, vMax = hD + 0.25;
  const pos = [], uv = [], idx = [];
  for (let i = 0; i <= N; i++) {
    const u = i / N, b = halfB(u), top = deckY(u), bot = keelY(u), n = nOf(u);
    for (let j = 0; j <= Mseg; j++) {
      const ph = Math.PI * j / Mseg, c = Math.cos(ph), s = Math.sin(ph);
      const z = -b * Math.sign(c) * Math.pow(Math.abs(c), 2 / n);
      const y = top - (top - bot) * Math.pow(Math.abs(s), 2 / n);
      pos.push(X(u), y, z);
      uv.push(0.5, 1 - ((y - vMin) / (vMax - vMin)) * 0.5 - 0.0);  // y=0 → v≈0.5 (граница цветов)
    }
  }
  // перекодируем v: ниже ватерлинии → нижняя половина текстуры
  for (let k = 1; k < uv.length; k += 2) {
    const y = pos[(k - 1) / 2 * 3 + 1];
    uv[k] = y < 0 ? 0.5 + Math.min(0.5, -y / (hK * 2)) : 0.5 - Math.min(0.5, y / (hD * 2));
    uv[k] = 1 - uv[k];
  }
  const row = Mseg + 1;
  for (let i = 0; i < N; i++) for (let j = 0; j < Mseg; j++) {
    const a = i * row + j, b2 = a + row;
    idx.push(a, b2, a + 1, a + 1, b2, b2 + 1);
  }
  const hg = new THREE.BufferGeometry();
  hg.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  hg.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  hg.setIndex(idx); hg.computeVertexNormals();
  const hull = new THREE.Mesh(hg, M.hull); hull.material.side = THREE.DoubleSide;
  grp.add(hull);
  // палуба
  const dp = [], di = [];
  for (let i = 0; i <= N; i++) {
    const u = i / N, b = halfB(u), y = deckY(u);
    dp.push(X(u), y, -b, X(u), y, b);
  }
  for (let i = 0; i < N; i++) { const a = i * 2; di.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
  const dg = new THREE.BufferGeometry();
  dg.setAttribute('position', new THREE.Float32BufferAttribute(dp, 3)); dg.setIndex(di); dg.computeVertexNormals();
  const deck = new THREE.Mesh(dg, M.deck); deck.material.side = THREE.DoubleSide; grp.add(deck);
  // транец
  const tp = [X(0), (deckY(0) + keelY(0)) / 2, 0];
  for (let j = 0; j <= Mseg; j++) tp.push(pos[j * 3], pos[j * 3 + 1], pos[j * 3 + 2]);
  const ti = []; for (let j = 1; j <= Mseg; j++) ti.push(0, j + 1, j);
  const tg = new THREE.BufferGeometry(); tg.setAttribute('position', new THREE.Float32BufferAttribute(tp, 3)); tg.setIndex(ti);
  tg.computeVertexNormals(); grp.add(new THREE.Mesh(tg, new THREE.MeshStandardMaterial({ color: M.clay.color, roughness: 0.6, side: THREE.DoubleSide })));

  const dy = (u) => deckY(u);
  // надстройки
  const nf = p.turrets_fore ?? 2, na = p.turrets_aft ?? 2, guns = p.guns_per_turret ?? 2;
  const bw = B * 0.55;
  const fwdU = 0.58, midA = 0.42, midB = 0.585;
  grp.add(box(X(midB) - X(midA), 0.3, B * 0.62, M.clay, (X(midA) + X(midB)) / 2, dy(0.5) + 0.15, 0));
  // мостик-башня
  const tb = dy(fwdU) + 0.3;
  const levels = [[0.95, 0.32, bw], [0.75, 0.3, bw * 0.8], [0.55, 0.28, bw * 0.6], [0.4, 0.26, bw * 0.45]];
  let ty = tb;
  levels.forEach(([l, h, w], k) => { grp.add(box(l, h, w, M.clay, X(fwdU) + 0.05 * k, ty + h / 2, 0)); ty += h; });
  grp.add(box(0.12, 0.08, bw * 1.15, M.dark, X(fwdU) + 0.18, ty + 0.04, 0));   // дальномер
  const mast = cyl(0.025, 0.035, 1.3, M.dark, 8); mast.position.set(X(fwdU) + 0.1, ty + 0.65, 0); grp.add(mast);
  A.bridge = V(X(fwdU) + 0.2, ty - 0.1, 0); R.bridge = 0.7;
  A.mast = V(X(fwdU) + 0.1, ty + 1.1, 0); R.mast = 0.5;
  // кормовая надстройка
  const aU = 0.4, ab = dy(aU) + 0.3;
  grp.add(box(0.8, 0.3, bw * 0.85, M.clay, X(aU), ab + 0.15, 0));
  grp.add(box(0.5, 0.26, bw * 0.55, M.clay, X(aU), ab + 0.43, 0));
  grp.add(box(0.1, 0.07, bw * 0.9, M.dark, X(aU) + 0.1, ab + 0.6, 0));
  const mast2 = cyl(0.02, 0.03, 0.95, M.dark, 8); mast2.position.set(X(aU) - 0.15, ab + 0.95, 0); grp.add(mast2);
  // трубы
  const nfun = Math.max(0, Math.min(4, p.funnels ?? 1));
  for (let k = 0; k < nfun; k++) {
    const u = 0.5 - (k - (nfun - 1) / 2) * 0.06;
    const f = cyl(0.2, 0.25, 0.75, M.clay, 28); f.scale.z = 0.72; f.rotation.z = 0.06;
    f.position.set(X(u), dy(u) + 0.3 + 0.37, 0); grp.add(f);
    const cap = cyl(0.205, 0.205, 0.07, M.dark, 28); cap.scale.z = 0.72; cap.position.set(X(u) - 0.02, dy(u) + 0.3 + 0.76, 0);
    grp.add(cap);
    if (k === 0) { A.funnel = V(X(u), dy(u) + 1.1, 0); R.funnel = 0.55; }
  }
  if (!nfun) { A.funnel = V(0, dy(0.5) + 0.5, 0); R.funnel = 0.5; }
  // главные башни
  const turret = (u, raised, dir) => {
    const g = new THREE.Group();
    const base = cyl(0.3, 0.32, 0.12 + raised, M.clay, 28); base.position.y = (0.12 + raised) / 2; g.add(base);
    const sh = new THREE.Shape();
    sh.moveTo(-0.34, -0.3); sh.lineTo(0.22, -0.3); sh.lineTo(0.4, -0.16); sh.lineTo(0.4, 0.16); sh.lineTo(0.22, 0.3);
    sh.lineTo(-0.34, 0.3); sh.lineTo(-0.34, -0.3);
    const tg2 = new THREE.ExtrudeGeometry(sh, { depth: 0.22, bevelEnabled: true, bevelSize: 0.02, bevelThickness: 0.02, bevelSegments: 1 });
    tg2.rotateX(-Math.PI / 2);
    const house = edges(new THREE.Mesh(tg2, M.clay)); house.position.y = 0.12 + raised; g.add(house);
    for (let k = 0; k < guns; k++) {
      const zz = (k - (guns - 1) / 2) * 0.17;
      const b = barrel(1.25, 0.045, M.dark); b.position.set(0.32, 0.12 + raised + 0.11, zz); b.rotation.z = 0.05; g.add(b);
    }
    g.position.set(X(u), dy(u), 0);
    if (dir < 0) g.rotation.y = Math.PI;
    grp.add(g);
    return V(X(u), dy(u) + raised + 0.3, 0);
  };
  const tur = [];
  for (let k = 0; k < nf; k++) tur.push(turret(0.745 - 0.075 * k, k % 2 ? 0.22 : 0, +1));
  const aft = [];
  for (let k = 0; k < na; k++) aft.push(turret(0.255 + 0.075 * k, k % 2 ? 0.22 : 0, -1));
  [...tur, ...aft.reverse()].forEach((v, k) => { A['turret_' + (k + 1)] = v; R['turret_' + (k + 1)] = 0.6; });
  if (tur.length) { A.turrets_fore = tur.reduce((a, b) => a.clone().add(b)).multiplyScalar(1 / tur.length); R.turrets_fore = 1.0; }
  if (aft.length) { A.turrets_aft = aft.reduce((a, b) => a.clone().add(b)).multiplyScalar(1 / aft.length); R.turrets_aft = 1.0; }
  A.main_guns = tur.length ? tur[0].clone().add(V(0.9, 0.0, 0)) : V(3, 0.8, 0); R.main_guns = 0.7;
  // вспомогательный калибр
  const ns = p.secondary_per_side ?? 3;
  for (let k = 0; k < ns; k++) for (const side of [-1, 1]) {
    const u = 0.43 + 0.15 * k / Math.max(1, ns - 1);
    const g = new THREE.Group();
    const h = cyl(0.13, 0.15, 0.12, M.clay, 16); h.position.y = 0.06; g.add(h);
    for (const zz of [-0.05, 0.05]) { const b = barrel(0.45, 0.018, M.dark); b.position.set(0.08, 0.09, zz); g.add(b); }
    g.position.set(X(u), dy(u) + 0.3, side * B * 0.36);
    g.rotation.y = -side * 0.9 + (k < ns / 2 ? 0.4 : -0.4) * 0;
    grp.add(g);
    if (k === 0 && side === 1) { A.secondary = V(X(u), dy(u) + 0.42, side * B * 0.36); R.secondary = 0.35; }
  }
  // мелкие детали: зенитки, катапульта, краны, шлюпки
  for (const side of [-1, 1]) {
    for (let k = 0; k < 4; k++) {
      const u = 0.4 + k * 0.06;
      grp.add(box(0.12, 0.08, 0.12, M.dark, X(u), dy(u) + 0.66, side * B * 0.2));
      const aa = barrel(0.22, 0.012, M.dark); aa.position.set(X(u), dy(u) + 0.72, side * B * 0.2); aa.rotation.z = 0.6; grp.add(aa);
    }
    const boat = box(0.5, 0.08, 0.16, M.clay, X(0.47), dy(0.47) + 0.36, side * B * 0.32); grp.add(boat);
    const cr = cyl(0.02, 0.025, 0.55, M.dark, 6); cr.position.set(X(0.455), dy(0.455) + 0.55, side * B * 0.26); cr.rotation.x = side * 0.5; grp.add(cr);
  }
  grp.add(box(1.0, 0.05, 0.12, M.dark, X(0.465), dy(0.465) + 0.33, 0));   // катапульта
  // винты и руль
  for (const z of [-0.35, 0, 0.35]) {
    const pr = new THREE.Group();
    for (let k = 0; k < 3; k++) { const bl = box(0.02, 0.22, 0.07, M.dark, 0, 0.11, 0); bl.rotation.x = k * 2.094; const h = new THREE.Group(); h.add(bl); h.rotation.x = k * 2.094; pr.add(h); }
    pr.position.set(X(0.035), -hK * 0.55, z); grp.add(pr); spin.push({ o: pr, axis: 'x', speed: 2.5 });
  }
  grp.add(box(0.22, 0.3, 0.04, M.dark, X(0.012), -hK * 0.45, 0));
  A.bow = V(X(0.97), dy(0.97), 0); R.bow = 0.6;
  A.stern = V(X(0.04), dy(0.04), 0); R.stern = 0.6;
  A.belt = V(X(0.5), 0.12, B / 2); R.belt = 0.8;
  A.armor = A.belt;
  A.deck = V(X(0.5), dy(0.5) + 0.02, B * 0.3); R.deck = 0.8;
  A.hull = V(X(0.5), -0.1, B / 2); R.hull = 1.2;
  A.propellers = V(X(0.035), -hK * 0.55, 0.35); R.propellers = 0.45;
  A.rudder = V(X(0.012), -hK * 0.45, 0); R.rudder = 0.35;
  A.center = V(0, 0.5, 0);
  return { group: grp, anchors: A, radius: R, spin };
}

// ---------------- самолёт ----------------
function wingShape(root, tip, span, sweep) {
  const s = new THREE.Shape();
  const off = Math.tan(sweep) * span;
  s.moveTo(0, 0); s.lineTo(-off, span); s.lineTo(-off - tip, span); s.lineTo(-root, 0); s.lineTo(0, 0);
  return s;
}

export function plane(p, M) {
  const grp = new THREE.Group(), A = {}, R = {}, spin = [];
  const Lm = p.length_m || 20, Sm = p.span_m || Lm;
  const span = Math.min(14, 10 * Sm / Lm) / 2;
  const jet = (p.engine_type || 'jet') === 'jet';
  const sweep = THREE.MathUtils.degToRad(p.sweep_deg ?? (jet ? 35 : 5));
  const rF = 0.42 + (Lm > 30 ? 0.08 : 0);
  // фюзеляж (тело вращения вдоль X)
  const prof = [];
  for (let i = 0; i <= 40; i++) {
    const u = i / 40;
    let r = rF;
    if (u > 0.82) r = rF * Math.sqrt(Math.max(0, 1 - Math.pow((u - 0.82) / 0.18, 2)));
    if (u < 0.3) r = rF * (0.25 + 0.75 * Math.pow(u / 0.3, 0.7));
    prof.push(new THREE.Vector2(Math.max(0.01, r), (u - 0.5) * 10));
  }
  const fg = new THREE.LatheGeometry(prof, 32); fg.rotateZ(-Math.PI / 2);
  const fus = edges(new THREE.Mesh(fg, M.clay), 0.1); grp.add(fus);
  // фонарь кабины
  const cg = new THREE.SphereGeometry(rF * 0.6, 20, 12, 0, Math.PI * 2, 0, Math.PI / 2); cg.scale(2.2, 0.9, 1);
  const can = new THREE.Mesh(cg, M.glass); can.position.set(3.2, rF * 0.7, 0); grp.add(can);
  A.nose = V(4.95, 0, 0); R.nose = 0.5; A.cockpit = V(3.2, rF + 0.2, 0); R.cockpit = 0.6;
  // крылья
  const wy = p.wing === 'high' ? rF * 0.7 : p.wing === 'mid' ? 0 : -rF * 0.6;
  const root = 10 * 0.2, tip = root * 0.35, wx = 0.9;
  for (const side of [-1, 1]) {
    const wg = new THREE.ExtrudeGeometry(wingShape(root, tip, span, sweep), { depth: 0.1, bevelEnabled: false });
    wg.rotateX(Math.PI / 2); wg.translate(wx, wy + 0.05, 0);
    if (side < 0) wg.scale(1, 1, -1);
    const w = edges(new THREE.Mesh(wg, M.clay)); grp.add(w);
  }
  A.wing = V(wx - root / 2 - Math.tan(sweep) * span * 0.6, wy, span * 0.6); R.wing = 1.2;
  // хвост
  const tspan = span * 0.38, tx = -3.9;
  for (const side of [-1, 1]) {
    const hg = new THREE.ExtrudeGeometry(wingShape(1.1, 0.45, tspan, sweep * 1.1), { depth: 0.06, bevelEnabled: false });
    hg.rotateX(Math.PI / 2); hg.translate(tx, 0.15, 0); if (side < 0) hg.scale(1, 1, -1);
    grp.add(edges(new THREE.Mesh(hg, M.clay)));
  }
  const fin = new THREE.ExtrudeGeometry(wingShape(1.5, 0.55, span * 0.33 + 0.6, sweep * 1.3), { depth: 0.07, bevelEnabled: false });
  fin.translate(tx + 0.2, rF * 0.6, -0.035); grp.add(edges(new THREE.Mesh(fin, M.clay)));
  A.tail = V(tx - 0.6, rF, 0); R.tail = 1.0; A.fin = V(tx - 0.6, span * 0.33 + 0.6, 0); R.fin = 0.7;
  // двигатели
  const ne = Math.max(1, Math.min(8, p.engines ?? 2));
  const eng = [];
  if (jet && ne <= 2 && Lm < 30) {   // истребитель: двигатели в фюзеляже, воздухозаборники по бокам
    for (const side of [-1, 1]) {
      const ig = box(1.8, 0.5, 0.35, M.clay, 1.2, -0.05, side * (rF + 0.12)); grp.add(ig);
      const nz = cyl(0.22, 0.26, 0.5, M.dark, 20); nz.rotation.z = Math.PI / 2; nz.position.set(-5.05, 0, side * 0.2); grp.add(nz);
      eng.push(V(-4.9, 0, side * 0.2));
    }
    A.intake = V(2.1, 0, rF + 0.3); R.intake = 0.5;
  } else {
    const per = Math.ceil(ne / 2);
    for (const side of [-1, 1]) for (let k = 0; k < per; k++) {
      const z = side * span * (0.28 + 0.3 * k / Math.max(1, per - 0.5));
      const x = wx - Math.tan(sweep) * Math.abs(z) + 0.4;
      const nac = cyl(0.2, 0.26, 1.9, M.clay, 20); nac.rotation.z = Math.PI / 2; nac.position.set(x - 0.6, wy - 0.12, z); grp.add(nac);
      if (!jet) {   // соосные винты
        for (const [dx, dir] of [[0.45, 1], [0.32, -1]]) {
          const pr = new THREE.Group();
          for (let b = 0; b < 4; b++) {
            const h = new THREE.Group(); const bl = box(0.04, 0.95, 0.12, M.dark, 0, 0.48, 0); h.add(bl); h.rotation.x = b * Math.PI / 2; pr.add(h);
          }
          pr.position.set(x + dx, wy - 0.12, z); grp.add(pr); spin.push({ o: pr, axis: 'x', speed: 9 * dir });
        }
        const sp = new THREE.Mesh(new THREE.ConeGeometry(0.16, 0.4, 16), M.dark); sp.rotation.z = -Math.PI / 2; sp.position.set(x + 0.62, wy - 0.12, z); grp.add(sp);
      }
      eng.push(V(x + 0.3, wy - 0.12, z));
    }
    A.intake = eng[0].clone();
  }
  eng.forEach((v, k) => { A['engine_' + (k + 1)] = v; R['engine_' + (k + 1)] = 0.6; });
  A.engines = eng.reduce((a, b) => a.clone().add(b)).multiplyScalar(1 / eng.length); R.engines = 1.4;
  if (eng.length > 1) { A.engines = eng[eng.length - 1].clone(); }
  A.propellers = A.engines; R.propellers = 1.0;
  A.fuselage = V(0, rF, 0); R.fuselage = 1.2; A.landing_gear = V(0.5, -rF, 0); R.landing_gear = 0.6;
  A.center = V(0, 0, 0);
  R.intake = R.intake || 0.6;
  return { group: grp, anchors: A, radius: R, spin };
}

// ---------------- танк ----------------
export function tank(p, M) {
  const grp = new THREE.Group(), A = {}, R = {}, spin = [];
  const HL = 6.6, W = 3.3;
  const side = new THREE.Shape();
  side.moveTo(-HL / 2, 0.35); side.lineTo(HL / 2 - 0.9, 0.35); side.lineTo(HL / 2, 0.75); side.lineTo(HL / 2 - 1.4, 1.35);
  side.lineTo(-HL / 2 + 0.2, 1.35); side.lineTo(-HL / 2, 1.1); side.lineTo(-HL / 2, 0.35);
  const hg = new THREE.ExtrudeGeometry(side, { depth: W * 0.72, bevelEnabled: false }); hg.translate(0, 0, -W * 0.36);
  grp.add(edges(new THREE.Mesh(hg, M.clay)));
  grp.add(box(HL - 0.4, 0.12, W, M.clay, -0.1, 1.15, 0));   // надгусеничные полки
  const nw = Math.max(5, Math.min(9, p.wheels ?? 7));
  for (const s of [-1, 1]) {
    const tr = new THREE.Shape();
    tr.moveTo(-HL / 2 + 0.2, 0.05); tr.lineTo(HL / 2 - 0.4, 0.05); tr.quadraticCurveTo(HL / 2 + 0.15, 0.05, HL / 2, 0.7);
    tr.lineTo(-HL / 2 - 0.1, 0.75); tr.quadraticCurveTo(-HL / 2 - 0.2, 0.05, -HL / 2 + 0.2, 0.05);
    const tg = new THREE.ExtrudeGeometry(tr, { depth: 0.6, bevelEnabled: false }); tg.translate(0, 0, s > 0 ? W / 2 - 0.6 : -W / 2);
    grp.add(edges(new THREE.Mesh(tg, M.dark), 0.4));
    for (let k = 0; k < nw; k++) {
      const wh = cyl(0.3, 0.3, 0.08, M.clay, 20); wh.rotation.x = Math.PI / 2;
      wh.position.set(-HL / 2 + 0.6 + k * (HL - 1.2) / (nw - 1), 0.38, s * (W / 2 + 0.02)); grp.add(wh);
    }
  }
  // башня
  const ts = new THREE.Shape();
  ts.moveTo(-1.3, -1.0); ts.lineTo(0.6, -1.05); ts.lineTo(1.3, -0.5); ts.lineTo(1.3, 0.5); ts.lineTo(0.6, 1.05); ts.lineTo(-1.3, 1.0); ts.lineTo(-1.3, -1.0);
  const tgeo = new THREE.ExtrudeGeometry(ts, { depth: 0.75, bevelEnabled: true, bevelSize: 0.08, bevelThickness: 0.08, bevelSegments: 2 });
  tgeo.rotateX(-Math.PI / 2);
  const tur = edges(new THREE.Mesh(tgeo, M.clay)); tur.position.set(-0.2, 1.4, 0); grp.add(tur);
  const gl = Math.max(2.5, Math.min(5, (p.gun_len || 5) * 0.75));
  const gun = barrel(gl, 0.1, M.clay); gun.position.set(1.1, 1.8, 0); grp.add(edges(gun, 0.15));
  const mb = cyl(0.15, 0.15, 0.35, M.dark, 16); mb.rotation.z = Math.PI / 2; mb.position.set(1.1 + gl, 1.8, 0); grp.add(mb);
  const cup = cyl(0.28, 0.3, 0.25, M.clay, 20); cup.position.set(-0.7, 2.3, 0.45); grp.add(cup);
  grp.add(box(1.6, 0.06, 2.0, M.dark, -2.4, 1.37, 0));
  grp.position.x = -gl / 2 + 0.5;
  const o = grp.position.x;
  A.gun = V(1.1 + gl * 0.5 + o, 1.8, 0); R.gun = 0.7; A.muzzle = V(1.1 + gl + o, 1.8, 0); R.muzzle = 0.4;
  A.turret = V(-0.2 + o, 2.1, 0); R.turret = 1.0; A.hull = V(o, 1.0, W / 2); R.hull = 1.4;
  A.front_armor = V(HL / 2 - 0.7 + o, 1.05, 0); R.front_armor = 0.8; A.armor = A.front_armor;
  A.tracks = V(o, 0.4, W / 2); R.tracks = 1.2; A.wheels = A.tracks;
  A.engine = V(-2.4 + o, 1.4, 0); R.engine = 0.8; A.cupola = V(-0.7 + o, 2.45, 0.45); R.cupola = 0.35;
  A.center = V(0, 1.2, 0);
  const wrap = new THREE.Group(); wrap.add(grp); wrap.position.y = -1.0;
  for (const k in A) A[k].y -= 1.0;
  return { group: wrap, anchors: A, radius: R, spin };
}

// ---------------- подводная лодка ----------------
export function submarine(p, M) {
  const grp = new THREE.Group(), A = {}, R = {}, spin = [];
  const r0 = 0.5;
  const prof = [];
  for (let i = 0; i <= 50; i++) {
    const u = i / 50;
    let r = r0;
    if (u > 0.85) r = r0 * Math.sqrt(Math.max(0, 1 - Math.pow((u - 0.85) / 0.15, 2)));
    if (u < 0.3) r = r0 * Math.pow(Math.max(0, u / 0.3), 0.6);
    prof.push(new THREE.Vector2(Math.max(0.01, r), (u - 0.5) * 10));
  }
  const g = new THREE.LatheGeometry(prof, 36); g.rotateZ(-Math.PI / 2);
  grp.add(edges(new THREE.Mesh(g, M.clay), 0.08));
  const ss = new THREE.Shape(); ss.moveTo(-0.7, 0); ss.lineTo(0.5, 0); ss.lineTo(0.35, 0.85); ss.lineTo(-0.6, 0.85); ss.lineTo(-0.7, 0);
  const sg = new THREE.ExtrudeGeometry(ss, { depth: 0.32, bevelEnabled: true, bevelSize: 0.05, bevelThickness: 0.05 }); sg.translate(1.2, r0 - 0.08, -0.16);
  grp.add(edges(new THREE.Mesh(sg, M.clay)));
  const per = cyl(0.03, 0.03, 0.7, M.dark, 8); per.position.set(1.3, r0 + 1.15, 0); grp.add(per);
  grp.add(box(0.5, 0.04, 1.6, M.clay, 3.2, 0.1, 0));
  grp.add(box(0.6, 0.04, 2.0, M.clay, -4.3, 0, 0));
  grp.add(box(0.6, 1.6, 0.04, M.clay, -4.3, 0, 0));
  const pr = new THREE.Group();
  for (let b = 0; b < 5; b++) { const h = new THREE.Group(); h.add(box(0.03, 0.4, 0.12, M.dark, 0, 0.2, 0)); h.rotation.x = b * 1.2566; pr.add(h); }
  pr.position.set(-5.05, 0, 0); grp.add(pr); spin.push({ o: pr, axis: 'x', speed: 3 });
  if (p.deck_gun !== false) {
    const dg = new THREE.Group(); const b = barrel(0.9, 0.04, M.dark); b.position.y = 0.2; dg.add(b);
    dg.add(cyl(0.1, 0.14, 0.2, M.clay, 12)); dg.position.set(2.6, r0, 0); grp.add(dg); A.deck_gun = V(2.9, r0 + 0.25, 0); R.deck_gun = 0.5;
  }
  A.bow = V(4.6, 0.2, 0); R.bow = 0.6; A.torpedo_tubes = V(4.8, 0, 0.2); R.torpedo_tubes = 0.45;
  A.sail = V(1.15, r0 + 0.6, 0); R.sail = 0.8; A.periscope = V(1.3, r0 + 1.5, 0); R.periscope = 0.35;
  A.stern = V(-4.2, 0.3, 0); R.stern = 0.7; A.propeller = V(-5.05, 0, 0); R.propeller = 0.45; A.propellers = A.propeller;
  A.hull = V(-1, 0, r0); R.hull = 1.0; A.center = V(0, 0.2, 0);
  if (!A.deck_gun) A.deck_gun = A.sail;
  return { group: grp, anchors: A, radius: R, spin };
}

export function build(kind, p, M) {
  const f = { ship, plane, tank, submarine }[kind];
  return f ? f(p || {}, M) : null;
}
