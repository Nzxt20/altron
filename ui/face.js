// Лицо-виджет Альтрона: канвас с выражениями и lip-sync по громкости голоса (/api/vox).
// AltronFace.mount(canvas, {auto:true}) -> {set(expr)}; выражения: neutral, happy, think, listen, surprised, sad.
// Подключение: <script src="/ui/face.js"></script> (отдаёт основной сервер на 7777) или через ui_pages (7778).
(function(){
  const EX = {neutral:{b:0,m:.15,e:1,s:0}, happy:{b:-.2,m:.5,e:.9,s:1}, think:{b:.4,m:.0,e:.7,s:0}, listen:{b:-.1,m:.1,e:1.15,s:0}, surprised:{b:-.5,m:.35,e:1.4,s:0}, sad:{b:.5,m:-.4,e:.8,s:-1}};
  function mount(cv, o){
    o = o || {}; const g = cv.getContext('2d'); let ex = 'neutral', cur = {...EX.neutral}, lv = 0, blink = 0, nextBlink = performance.now() + 3000, live = 0;
    async function poll(){ if(!o.auto) return; try{ const v = await (await fetch('/api/vox')).json(); lv = (v.now - v.t < 0.6) ? v.lv : 0; live = lv > 0.02;
        if(live) ex = 'happy'; else if(ex === 'happy') ex = 'neutral'; }catch(e){ lv = 0; } setTimeout(poll, 100); }
    poll();
    function frame(t){
      const W = cv.width, H = cv.height, tg = EX[ex] || EX.neutral;
      for(const k in cur) cur[k] += (tg[k] - cur[k]) * .15;
      if(t > nextBlink){ blink = 1; nextBlink = t + 2500 + Math.random() * 3000; } blink = Math.max(0, blink - .12);
      const mouth = Math.min(1, lv * 4) * .9 + (live ? .1 * Math.abs(Math.sin(t / 70)) : 0);   // губы по амплитуде
      g.clearRect(0, 0, W, H); const cx = W / 2, cy = H / 2, R = Math.min(W, H) * .42;
      const grad = g.createRadialGradient(cx, cy, R * .2, cx, cy, R * 1.1); grad.addColorStop(0, '#2a0a0c'); grad.addColorStop(1, '#0b0405');
      g.fillStyle = grad; g.strokeStyle = '#e5484d'; g.lineWidth = 3; g.beginPath(); g.arc(cx, cy, R, 0, 7); g.fill(); g.stroke();
      g.fillStyle = '#ffefe9'; const ey = cy - R * .2, ew = R * .16 * cur.e, eh = R * .16 * cur.e * (1 - blink * .9);
      [-1, 1].forEach(s => { g.beginPath(); g.ellipse(cx + s * R * .38, ey, ew, Math.max(eh, 2), 0, 0, 7); g.fill();
        g.strokeStyle = '#e5484d'; g.lineWidth = 4; g.beginPath(); g.moveTo(cx + s * R * .38 - ew, ey - R * .3 + s * cur.b * 6 * -1); g.lineTo(cx + s * R * .38 + ew, ey - R * .3 + s * cur.b * 6); g.stroke(); });
      g.strokeStyle = '#ffefe9'; g.fillStyle = '#1a0507'; g.lineWidth = 4; const my = cy + R * .38, mw = R * .42, mh = R * (.03 + mouth * .28);
      g.beginPath(); if(mouth > .08){ g.ellipse(cx, my, mw * (.8 + mouth * .2), mh, 0, 0, 7); g.fill(); g.stroke(); }
      else { g.moveTo(cx - mw, my); g.quadraticCurveTo(cx, my + R * cur.m * (cur.s >= 0 ? 1 : -1) * .6, cx + mw, my); g.stroke(); }
      requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
    return {set: e => { ex = EX[e] ? e : 'neutral'; }, level: v => { lv = v; live = v > 0.02; }};
  }
  window.AltronFace = {mount, expressions: Object.keys(EX)};
})();
