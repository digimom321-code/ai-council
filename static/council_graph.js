/* council_graph.js: 좌석끼리의 논의를 두 층(서로 검토, 종합)으로 그리는 3차원 그림.
   실록 대시보드의 지식 그래프와 같은 꼴(밤하늘 바탕, 빛나는 별, 흐르는 빛)이며 바깥 부품 없이 캔버스 하나로 그린다.
   빛은 검토한 좌석에서 검토받은 좌석으로 흐른다. 「움직임 줄이기」 설정이면 멈춘다.
   CG.mount(자리, {seats:[{key,label,sub}], points:[{n,from,to,claim,why,hi,ok,kind,url}], claims:[{n,text,seats:[key],core,disputed,ok,url}]}) */
(function (W) {
  'use strict';
  var H = Math.PI / 2, FL = ['서로 검토', '종합'];
  var GAP = 2.02, RAD = 1.5;
  function el(t, c, x) { var e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; }
  function clamp(v, a, b) { return Math.min(b, Math.max(a, v)); }
  function josa(w, a, b) {                                   // 받침에 맞춘 조사(영어 이름은 읽는 소리로)
    var s = { Claude: 0, ChatGPT: 0, Gemini: 0, Perplexity: 0 }; if (w in s) return b;
    var c = w.charCodeAt(w.length - 1); return c >= 0xAC00 && c <= 0xD7A3 && (c - 0xAC00) % 28 ? a : b;
  }
  // 검토의 방향 세 갈래. 색, 선, 화살촉, 표시를 모두 달리해 색을 못 가려도 구분된다
  var KIND = {
    against: { t: '반박', c: '#FF6B57', d: [], say: '틀렸다고 봄' },
    weak: { t: '근거 부족', c: '#FFBE5C', d: [7, 5], say: '근거가 없거나 모자란다고 봄' },
    support: { t: '지지', c: '#45DDB6', d: [], say: '문제없다고 확인함' }
  }, KS = ['against', 'weak', 'support'], GOLD = '#FFD978', PALE = '#C9D6EA', IVORY = '#F6F1E6', SEAT = ['#FF9EC4', '#6FB8FF', '#A9A2FF', '#7FE0F2', '#D9A6FF', '#9FD0B8'];
  function layout(d) {
    d.points = d.points.slice(); d.points.forEach(function (p) { p.kind = KIND[p.kind] ? p.kind : p.ok ? 'support' : 'weak'; });
    d.points.sort(function (a, b) { return KS.indexOf(a.kind) - KS.indexOf(b.kind) || (b.hi - a.hi) || a.n - b.n; }); d.points.forEach(function (p, i) { p.no = i + 1; }); d.claims.forEach(function (c) { c.no = c.n; });
    var n = d.seats.length, S = {}, nodes = [], arcs = [], dirs = {}, grp = {};
    d.seats.forEach(function (s, i) {
      var a = Math.PI / 4 + i * Math.PI * 2 / n; S[s.key] = { x: Math.cos(a) * RAD, z: Math.sin(a) * RAD, c: SEAT[i % SEAT.length] };
      nodes.push({ id: 's' + s.key, k: 'seat', f: 0, x: S[s.key].x, y: 0, z: S[s.key].z, d: s });
    });
    d.points.forEach(function (p) {
      if (!S[p.from] || !S[p.to]) return; var k = p.from + '>' + p.to;
      (dirs[k] = dirs[k] || { id: 'd' + k, k: 'dir', f: 0, from: p.from, to: p.to, L: [] }).L.push(p); (grp[k + '>' + p.kind] = grp[k + '>' + p.kind] || []).push(p);
    });
    Object.keys(dirs).forEach(function (k) {
      var D = dirs[k], f = S[D.from], t = S[D.to], dx = t.x - f.x, dz = t.z - f.z, len = Math.hypot(dx, dz), far = len > RAD * 1.6, ks = KS.filter(function (x) { return grp[k + '>' + x]; });
      ks.forEach(function (kd, i) {
        // 가는 길과 오는 길은 서로 반대쪽으로 휘고, 갈래마다 높이가 다른 무지개가 된다
        var L = grp[k + '>' + kd], m = i - (ks.length - 1) / 2, b = (far ? .46 : .3) + m * .3, up = (far ? .62 : .44) + m * .26, c = { x: (f.x + t.x) / 2 - dz / len * b, z: (f.z + t.z) / 2 + dx / len * b };
        var at = function (u) { var v = 1 - u; return { x: v * v * f.x + 2 * v * u * c.x + u * u * t.x, y: 4 * u * v * up, z: v * v * f.z + 2 * v * u * c.z + u * u * t.z }; };
        var arc = { id: k + '>' + kd, dir: D, from: D.from, to: D.to, kind: kd, at: at, ph: (arcs.length * .618) % 1, hi: L.some(function (p) { return p.hi; }) }; arcs.push(arc);
        var st = Math.min(.17, .5 / Math.max(1, L.length - 1));
        L.forEach(function (p, j) { var u = .5 + m * .09 + (j - (L.length - 1) / 2) * st, q = at(u); nodes.push({ id: 'p' + p.n, k: 'point', f: 0, x: q.x, y: q.y, z: q.z, u: u, d: p, arc: arc, r: p.hi ? .1 : .078 }); });
      });
    });
    // 종합: 함께 말한 좌석들의 가운데에 놓고, 겹치면 서로 밀어낸다
    var C = d.claims.map(function (c, i) {
      var k = c.seats.filter(function (s) { return S[s]; }), x = 0, z = 0; k.forEach(function (s) { x += S[s].x; z += S[s].z; });
      var m = Math.max(1, k.length), g = i * 2.39996, w = k.length === 1 ? .7 : .86;
      return { id: 'c' + c.n, k: 'claim', f: 1, x: x / m * w + Math.cos(g) * .05, y: GAP, z: z / m * w + Math.sin(g) * .05, d: c, r: c.core ? .105 : .075 };
    });
    for (var it = 0; it < 120; it++) for (var i = 0; i < C.length; i++) for (var j = i + 1; j < C.length; j++) {
      var a = C[i], b = C[j], ex = b.x - a.x, ez = b.z - a.z, q = Math.hypot(ex, ez) || .001, o = (.38 - q) / 2;
      if (o > 0) { a.x -= ex / q * o; a.z -= ez / q * o; b.x += ex / q * o; b.z += ez / q * o; }
    }
    return { S: S, nodes: nodes.concat(C), arcs: arcs, dirs: Object.keys(dirs).map(function (k) { return dirs[k]; }).sort(function (a, b) { return b.L.length - a.L.length; }) };
  }
  // 갈래 표시: ✕ ? ✓ 를 선으로 그린다(글꼴에 기대지 않는다)
  var MARK = { against: 'M-3.4-3.4 3.4 3.4M3.4-3.4-3.4 3.4', weak: 'M-2.6-2.2C-2.4-5.4 2.9-5.2 2.7-2 2.6-.2 0-.2 0 1.7M0 4.4V4.5', support: 'M-4 .2-1.2 3.2 4-3.2' };
  function svg(k, line) {                                    // 범례와 목록에 쓰는 표시. line 이면 선과 화살촉까지
    var n = 'http://www.w3.org/2000/svg', s = document.createElementNS(n, 'svg'), p = function (t, a) { var e = document.createElementNS(n, t); for (var i in a) e.setAttribute(i, a[i]); s.appendChild(e); }, x = line ? 21 : 11;
    s.setAttribute('viewBox', line ? '0 0 52 22' : '0 0 22 22'); s.setAttribute('class', 'cg-i ' + k + (line ? ' ln' : '')); s.setAttribute('aria-hidden', 'true');
    if (line) { p('path', { d: 'M1 11H41', 'class': 's', 'stroke-dasharray': k === 'weak' ? '5 4' : 'none' }); p('path', { d: k === 'support' ? 'M41 5.5 48 11 41 16.5' : 'M40 5.5 50 11 40 16.5Z', 'class': k === 'against' ? 'f' : k === 'weak' ? 'h' : 's' }); }
    if (k === 'against') p('path', { d: 'M' + x + ' 1.2 ' + (x + 9.8) + ' 11 ' + x + ' 20.8 ' + (x - 9.8) + ' 11Z', 'class': 'f' }); else p('circle', { cx: x, cy: 11, r: 9, 'class': 'f' });
    p('path', { d: MARK[k], transform: 'translate(' + x + ' 11)', 'class': 'm' }); return s;
  }
  function rgb(h) { return [1, 3, 5].map(function (i) { return parseInt(h.slice(i, i + 2), 16); }); }
  function rgba(h, a) { return 'rgba(' + rgb(h).join(',') + ',' + a + ')'; }
  function mix(a, b, t) { var x = rgb(a), y = rgb(b); return 'rgb(' + x.map(function (v, i) { return Math.round(v + (y[i] - v) * t); }).join(',') + ')'; }
  var GL = {};                                               // 번지는 빛은 한 번만 그려 두고 찍는다
  function glow(c) { if (GL[c]) return GL[c]; var e = document.createElement('canvas'), x, g; e.width = e.height = 128; x = e.getContext('2d'); g = x.createRadialGradient(64, 64, 0, 64, 64, 64); g.addColorStop(0, rgba(c, 1)); g.addColorStop(.25, rgba(c, .42)); g.addColorStop(.6, rgba(c, .1)); g.addColorStop(1, rgba(c, 0)); x.fillStyle = g; x.fillRect(0, 0, 128, 128); return (GL[c] = e); }
  var SU = [12, 9, 15, 5, 5, 18, 11, 26, 8, 12, 10, 17, 16, 9, 16, 12, 14, 11, 16, 2, 9, 33, 4, 15, 7, 18, 18, 17];      // 천상열차분야지도의 28수 너비. 대시보드 그래프의 판과 같은 눈금
  var DUST = (function () { var r = [], s = 11, f = function () { s = (s * 16807) % 2147483647; return s / 2147483647; }; for (var i = 0; i < 110; i++) r.push([f(), f(), .4 + f() * .8, .12 + f() * .3]); return r; })();
  function mount(root, data) {
    var G = layout(data), name = {}, N = {}; data.seats.forEach(function (s) { name[s.key] = s.label; }); G.nodes.concat(G.dirs).forEach(function (n) { N[n.id] = n; });
    root.classList.add('cg'); root.textContent = '';
    var bar = el('div', 'cg-bar'), seg = el('div', 'seg cg-seg'), sg2 = el('div', 'seg cg-seg cg-see'), stage = el('div', 'cg-stage'), cv = el('canvas'), lay = el('div', 'cg-lay'), tip = el('div', 'cg-tip'), side = el('aside', 'cg-side'), keys = el('div', 'cg-keys');
    seg.setAttribute('role', 'group'); seg.setAttribute('aria-label', '볼 층'); sg2.setAttribute('role', 'group'); sg2.setAttribute('aria-label', '보는 각도'); keys.setAttribute('role', 'group'); keys.setAttribute('aria-label', '검토의 방향. 누르면 그것만 보입니다');
    var fb = [['all', '전체'], ['0', '서로 검토'], ['1', '종합']].map(function (x) { var b = el('button', '', x[1]); b.type = 'button'; b.onclick = function () { focus = x[0]; if (focus === '1') only = null; sel = null; go(x[0] === 'all' ? HOME : [yaw, .95]); ui(); }; b.dataset.f = x[0]; seg.appendChild(b); return b; });
    var vb = [['비스듬히', 0], ['위에서', 1]].map(function (x) { var b = el('button', '', x[0]); b.type = 'button'; b.onclick = function () { if (x[1] && focus === 'all' && data.points.length) { focus = '0'; sel = null; } go([yaw, x[1] ? H - .02 : HOME[1]]); ui(); }; sg2.appendChild(b); return b; });
    bar.appendChild(seg); bar.appendChild(sg2);
    var only = null, kb = KS.map(function (k) {
      var c = data.points.filter(function (p) { return p.kind === k; }).length, b = el('button'); b.type = 'button'; b.title = KIND[k].say; b.disabled = !c; b.appendChild(svg(k, 1)); b.appendChild(el('span', '', KIND[k].t)); b.appendChild(el('b', '', String(c)));
      b.onclick = function () { only = only === k ? null : k; sel = null; if (focus === '1') { focus = '0'; go([yaw, .95]); } ui(); }; keys.appendChild(b); return b;
    });
    cv.setAttribute('aria-hidden', 'true'); tip.hidden = true; side.setAttribute('aria-live', 'polite');
    stage.tabIndex = 0; stage.setAttribute('role', 'group'); stage.setAttribute('aria-label', '모델 간 논의 그림. 화살표 키로 돌립니다.');
    stage.appendChild(cv); stage.appendChild(lay); stage.appendChild(tip); if (data.points.length) stage.appendChild(keys);
    var wrap = el('div', 'cg-wrap'); wrap.appendChild(stage); wrap.appendChild(side); root.appendChild(bar); root.appendChild(wrap);
    var HOME = [-.3, .47], yaw = HOME[0], pit = HOME[1], focus = 'all', sel = null, hov = null, w = 0, h = 0, raf = 0, an = null, ctx = cv.getContext('2d'), P = {};
    var vis = [1, 1], cen = GAP / 2, zoom = 0, quiet = 0, flow = 0, last = 0, seen = true, font = 'sans-serif', calm = W.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
    var flo = FL.map(function (f) { var e = el('div', 'cg-floor'); e.appendChild(el('b', '', f)); lay.appendChild(e); return e; });
    G.nodes.forEach(function (n) {
      var b = el('button', 'cg-n cg-' + n.k); b.type = 'button'; n.b = b;
      if (n.k === 'seat') { b.style.setProperty('--c', G.S[n.d.key].c); b.appendChild(el('b', '', n.d.label)); var got = data.points.filter(function (p) { return p.to === n.d.key && p.kind !== 'support'; }).length; b.appendChild(el('small', '', '받은 지적 ' + got)); }
      b.setAttribute('aria-label', word(n));
      b.addEventListener('click', function (e) { e.stopPropagation(); if (moved) return; pick(sel === n.id ? null : n.id); });
      b.addEventListener('pointerenter', function (e) { if (e.pointerType !== 'touch') { hov = n.id; draw(); } }); b.addEventListener('pointerleave', function () { if (hov === n.id) { hov = null; draw(); } });
      b.addEventListener('focus', function () { if (b.matches(':focus-visible')) { hov = n.id; draw(); } }); b.addEventListener('blur', function () { hov = null; draw(); });
      lay.appendChild(b);
    });
    function said(d) { return name[d.from] + josa(name[d.from], '이', '가') + ' ' + name[d.to] + '의 답을 ' + { against: '반박', weak: '근거가 부족하다고 지적', support: '지지' }[d.kind]; }
    function word(n) { return n.k === 'seat' ? n.d.label + ' 좌석' : n.k === 'point' ? said(n.d) + ': ' + n.d.claim : '주장 ' + n.d.n + ': ' + n.d.text; }
    function proj(p) {
      var cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pit), sp = Math.sin(pit);
      var x = p.x * cy - p.z * sy, z = p.x * sy + p.z * cy, y = p.y - cen, D = 8.2;
      var yy = y * cp - z * sp, zz = y * sp + z * cp, k = D / (D - zz), u = scale();
      return { x: w / 2 + x * k * u, y: (h - 64) / 2 + (w < 500 ? 4 : 10) - yy * k * u, k: k * u, z: zz };
    }
    function scale() { return Math.min(w / (w < 500 ? 4 : 4.3), (h - 64) / ((GAP * (1 - zoom)) * Math.cos(pit) + 2.3 * RAD * Math.sin(pit) + (w < 500 ? .6 : .62))); }
    // 무엇을 또렷하게 둘지: 고른 것과 이어진 것만
    function lit(n) {
      if (focus !== 'all' && n.k !== 'seat' && String(n.f) !== focus) return 0;
      if (only) { if (n.k === 'claim') return 0; if (n.k === 'point' && n.d.kind !== only) return 0; }
      if (!sel) return 1; var s = N[sel]; if (s === n) return 2;
      if (s.k === 'seat') { var k = s.d.key; return n.k === 'point' ? +(n.d.from === k || n.d.to === k) : n.k === 'claim' ? +(n.d.seats.indexOf(k) >= 0) : 0.5; }
      if (s.k === 'dir') return n.k === 'point' ? +(n.arc.dir === s) : n.k === 'seat' ? +(n.d.key === s.from || n.d.key === s.to) : 0;
      if (s.k === 'point') return n.k === 'seat' ? +(n.d.key === s.d.from || n.d.key === s.d.to) : 0;
      return n.k === 'seat' ? +(s.d.seats.indexOf(n.d.key) >= 0) : 0;
    }
    function arcOn(a) { if (only && a.kind !== only) return 0; if (!sel) return 1; var s = N[sel]; return +(s.k === 'seat' ? a.from === s.d.key || a.to === s.d.key : s.k === 'dir' ? a.dir === s : s.k === 'point' ? s.arc === a : 0); }
    function line(a, b, c, lw, al) { ctx.globalAlpha = al; ctx.lineWidth = lw; ctx.strokeStyle = c; ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke(); }
    function lamp(p, r, c, a) { if (a < .01) return; ctx.globalAlpha = a; ctx.drawImage(glow(c), p.x - r, p.y - r, r * 2, r * 2); }
    function star(p, r, c, a) {                              // 빛나는 구슬. 대시보드 그래프의 별과 같은 빛 방향
      var g = ctx.createRadialGradient(p.x - r * .36, p.y - r * .42, r * .05, p.x, p.y, r); g.addColorStop(0, mix(c, '#FFFFFF', .72)); g.addColorStop(.38, c); g.addColorStop(1, mix(c, '#0A0F16', .42));
      ctx.globalAlpha = a; ctx.fillStyle = g; ctx.beginPath(); ctx.arc(p.x, p.y, r, 0, 7); ctx.fill();
    }
    function bead(p, r, k, a) {
      var c = KIND[k].c; ctx.globalAlpha = a; ctx.beginPath();
      if (k === 'against') { var q = r * 1.28; ctx.moveTo(p.x, p.y - q); ctx.lineTo(p.x + q, p.y); ctx.lineTo(p.x, p.y + q); ctx.lineTo(p.x - q, p.y); ctx.closePath(); } else ctx.arc(p.x, p.y, r, 0, 7);
      var g = ctx.createLinearGradient(p.x, p.y - r, p.x, p.y + r); g.addColorStop(0, mix(c, '#FFFFFF', .28)); g.addColorStop(1, c); ctx.fillStyle = g; ctx.fill();
      ctx.save(); ctx.translate(p.x, p.y); ctx.scale(r / 9, r / 9); ctx.lineWidth = 2.3; ctx.lineCap = ctx.lineJoin = 'round'; ctx.strokeStyle = '#0D141C'; ctx.stroke(M2[k]); ctx.restore();
    }
    var M2 = {}; KS.forEach(function (k) { M2[k] = new Path2D(MARK[k]); });
    function floor(i) {                                      // 판 대신 얇은 금빛 눈금. 아래층을 가리지 않는다
      var V = vis[i], R = [RAD * .52, RAD, RAD * 1.24], j, d, a, r, q; if (V < .02) return;
      var c = proj({ x: 0, y: i * GAP, z: 0 }), rr = R[2] * c.k; ctx.save(); ctx.translate(c.x, c.y); ctx.scale(1, Math.max(.05, Math.sin(pit))); var g = ctx.createRadialGradient(0, 0, 0, 0, 0, rr); g.addColorStop(0, i ? 'rgba(255,217,120,.09)' : 'rgba(111,184,255,.11)'); g.addColorStop(1, 'rgba(10,15,22,0)'); ctx.globalAlpha = V; ctx.fillStyle = g; ctx.beginPath(); ctx.arc(0, 0, rr, 0, 7); ctx.fill(); ctx.restore();
      ctx.strokeStyle = '#CDB274'; ctx.lineWidth = 1;
      for (r = 0; r < 3; r++) { ctx.globalAlpha = V * (r === 1 ? .34 : .17); ctx.beginPath(); for (j = 0; j <= 90; j++) { q = proj({ x: Math.cos(j / 45 * Math.PI) * R[r], y: i * GAP, z: Math.sin(j / 45 * Math.PI) * R[r] }); j ? ctx.lineTo(q.x, q.y) : ctx.moveTo(q.x, q.y); } ctx.stroke(); }
      ctx.globalAlpha = V * .11; ctx.beginPath(); for (d = 0, j = 0; j < SU.length; d += SU[j++]) { a = d / 365 * Math.PI * 2; q = proj({ x: Math.cos(a) * R[0], y: i * GAP, z: Math.sin(a) * R[0] }); ctx.moveTo(q.x, q.y); q = proj({ x: Math.cos(a) * R[2], y: i * GAP, z: Math.sin(a) * R[2] }); ctx.lineTo(q.x, q.y); } ctx.stroke(); ctx.globalAlpha = 1;
    }
    function rail(a, on) {                                   // 방향이 있는 빛줄기. 나간 쪽은 옅고 닿는 쪽은 또렷하다
      var K = KIND[a.kind], n = 30, q = [], i, E = .945, al = (on ? (sel || only ? 1 : .82) : .07) * vis[0], lw = (a.hi ? 2.5 : 1.7) * (on && sel ? 1.25 : 1); if (al < .01) return;
      for (i = 0; i <= n; i++) q.push(proj(a.at(.045 + (E - .045) * i / n)));
      var s = q[0], e = q[n], g = ctx.createLinearGradient(s.x, s.y, e.x, e.y); g.addColorStop(0, rgba(K.c, .25)); g.addColorStop(.45, rgba(K.c, .8)); g.addColorStop(1, K.c);
      var go = function (m) { ctx.beginPath(); for (i = 0; i <= m; i++) i ? ctx.lineTo(q[i].x, q[i].y) : ctx.moveTo(q[i].x, q[i].y); };
      ctx.lineCap = 'round'; ctx.lineJoin = 'round'; ctx.globalCompositeOperation = 'lighter'; if (on) { go(n); ctx.globalAlpha = al * .16; ctx.lineWidth = lw * 5; ctx.strokeStyle = g; ctx.stroke(); } ctx.globalCompositeOperation = 'source-over';
      ctx.setLineDash(K.d); go(n - 1); ctx.globalAlpha = al; ctx.lineWidth = lw; ctx.strokeStyle = g; ctx.stroke(); ctx.setLineDash([]);
      // 화살촉: 반박은 꽉 찬 세모, 근거 부족은 속이 빈 세모, 지지는 열린 꺾쇠
      var b = q[n - 2], t = Math.atan2(e.y - b.y, e.x - b.x), z = a.hi ? 13 : 11; ctx.save(); ctx.translate(e.x, e.y); ctx.rotate(t); ctx.beginPath(); ctx.moveTo(-z, -z * .5); ctx.lineTo(0, 0); ctx.lineTo(-z, z * .5); ctx.lineWidth = 2; ctx.strokeStyle = ctx.fillStyle = K.c; ctx.lineJoin = 'round';
      if (a.kind !== 'support') ctx.closePath(); if (a.kind === 'weak') ctx.fillStyle = '#121B26'; if (a.kind !== 'support') ctx.fill(); ctx.stroke(); ctx.restore(); ctx.globalAlpha = 1;
    }
    function spark(a, on) {                                  // 흐르는 빛. 검토한 쪽에서 검토받은 쪽으로
      if (calm || !on || vis[0] < .5) return; var u = (flow * .2 + a.ph) % 1.25, i, p; if (u > 1) return; ctx.globalCompositeOperation = 'lighter';
      for (i = 0; i < 9; i++) { var v = u - i * .014; if (v < .05 || v > .94) continue; p = proj(a.at(v)); lamp(p, (i ? 5 : 9) * (1 - i * .07), i ? KIND[a.kind].c : '#FFF6E0', (1 - i / 9) * .85 * Math.min(1, (v - .05) * 12, (.94 - v) * 12 + .2)); } ctx.globalCompositeOperation = 'source-over'; ctx.globalAlpha = 1;
    }
    function rad(n) { return Math.max(n.r * P[n.id].k, n.k === 'claim' ? (n.d.core ? 11 : 9.5) : n.d.hi ? 11 : 8.5); }
    function draw() { if (!raf) raf = requestAnimationFrame(paint); }
    function beat(t) {                                       // 흐르는 빛만 움직일 때는 1초 30장. 화면 밖, 숨긴 창, 움직임 줄이기에서는 멈춘다
      if (!root.isConnected) return; if (!calm && seen && !document.hidden && w && focus !== '1') { if (t - last > 32) { flow += Math.min(.1, (t - last) / 1000); last = t; paint(); } requestAnimationFrame(beat); } else { beating = false; last = 0; }
    }
    var beating = false, home = false; function wake() { if (!beating && !calm && seen && !document.hidden && focus !== '1') { beating = true; last = performance.now(); requestAnimationFrame(beat); } }
    function paint() {
      raf = 0; if (!w) return; var dpr = Math.min(2, W.devicePixelRatio || 1), i; ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.globalAlpha = 1; ctx.clearRect(0, 0, w, h);
      DUST.forEach(function (d) { ctx.globalAlpha = d[3]; ctx.fillStyle = '#CFD8E6'; ctx.fillRect(d[0] * w, d[1] * h, d[2], d[2]); }); ctx.globalAlpha = 1;
      var top = Math.sin(pit) > .93, cur = sel && N[sel]; G.nodes.forEach(function (n) { P[n.id] = proj(n); });
      floor(0);
      data.seats.forEach(function (s) {                      // 좌석: 아래층의 별, 두 층을 잇는 빛기둥, 위층의 자리
        var q = G.S[s.key], L = lit(N['s' + s.key]), a = P['s' + s.key], b = proj({ x: q.x, y: GAP, z: q.z }), A = L ? (L === .5 ? .45 : 1) : .25;
        ctx.globalCompositeOperation = 'lighter'; lamp(a, 86 * (w < 500 ? .6 : 1), q.c, .34 * A * vis[0]); lamp(b, 60 * (w < 500 ? .6 : 1), q.c, .2 * A * vis[1]);
        if (vis[0] > .02 && vis[1] > .02) { line(a, b, q.c, 7, .07 * A * vis[0] * vis[1]); line(a, b, q.c, 1.3, .5 * A * vis[0] * vis[1]); } ctx.globalCompositeOperation = 'source-over'; ctx.globalAlpha = 1;
      });
      var A = G.arcs.map(function (a) { return arcOn(a); }); G.arcs.forEach(function (a, j) { if (!A[j]) rail(a, 0); }); G.arcs.forEach(function (a, j) { if (A[j]) rail(a, 1); });
      if (vis[0] > .02) data.seats.forEach(function (s) { var L = lit(N['s' + s.key]); star(P['s' + s.key], Math.max(8, .085 * P['s' + s.key].k), G.S[s.key].c, (L ? 1 : .35) * vis[0]); });
      G.arcs.forEach(function (a, j) { spark(a, A[j]); });
      balls(0); floor(1);
      if (vis[1] > .02) {
        ctx.globalCompositeOperation = 'lighter';
        G.nodes.forEach(function (n) {
          if (n.k !== 'claim') return; var L = lit(n); n.d.seats.forEach(function (s) { if (!G.S[s]) return; var me = L && (!sel || cur === n || cur.k === 'seat' && cur.d.key === s); line(proj({ x: G.S[s].x, y: GAP, z: G.S[s].z }), P[n.id], G.S[s].c, me && sel ? 2 : 1, (me ? (sel ? .95 : .42) : .05) * vis[1]); });
        }); ctx.globalCompositeOperation = 'source-over';
        data.seats.forEach(function (s) { var q = G.S[s.key], L = lit(N['s' + s.key]); star(proj({ x: q.x, y: GAP, z: q.z }), 5.5, q.c, (L ? 1 : .35) * vis[1]); });
      }
      balls(1); ctx.globalAlpha = 1;
      var up = GAP * vis[1] * zoom;
      G.nodes.forEach(function (n) {
        var p = P[n.id], L = lit(n), b = n.b, off = !L && n.k !== 'seat'; b.classList.toggle('off', off); b.classList.toggle('on', L === 2); b.classList.toggle('dim', n.k === 'seat' && !L); b.tabIndex = off ? -1 : 0;
        if (n.k === 'seat') { var q = proj({ x: n.x, y: up, z: n.z }), m = proj({ x: 0, y: up, z: 0 }), hw = b.offsetWidth / 2 + 6, below = q.y > m.y; b.style.transform = 'translate(' + clamp(q.x + (q.x - m.x) * (w < 500 ? .1 : .17), hw, w - hw) + 'px,' + clamp(q.y + (below ? 32 : -32), 24, h - 88) + 'px) translate(-50%,-50%)'; }
        else { b.style.transform = 'translate(' + p.x + 'px,' + p.y + 'px) translate(-50%,-50%)'; b.style.zIndex = n.f * 10 + 5; }
      });
      flo.forEach(function (e, i) { e.hidden = focus !== 'all' || top || !i && w < 500; if (e.hidden) return; var c = proj({ x: 0, y: i * GAP, z: 0 }); e.style.transform = w < 500 ? 'translate(12px,' + (c.y - (i ? 58 : 4)) + 'px)' : 'translate(22px,' + c.y + 'px) translate(0,-50%)'; });
      var t = hov && hov !== sel && N[hov]; tip.hidden = !t || t.k === 'seat' || t.k === 'dir' || quiet; if (!tip.hidden) { tip.textContent = ''; if (t.k === 'point') tip.appendChild(el('small', '', said(t.d))); tip.appendChild(document.createTextNode(t.k === 'point' ? t.d.claim : t.d.text)); var tp = P[t.id], tw = Math.min(320, w - 16); tip.style.maxWidth = tw + 'px'; tip.style.left = clamp(tp.x - tip.offsetWidth / 2, 8, w - tip.offsetWidth - 8) + 'px'; var ty = tp.y - tip.offsetHeight - 18; tip.style.top = (ty < 4 ? tp.y + 20 : ty) + 'px'; }
      vb[0].setAttribute('aria-pressed', !top); vb[1].setAttribute('aria-pressed', top);
    }
    function balls(f) {
      if (vis[f] < .02) return;
      G.nodes.filter(function (n) { return n.f === f && n.k !== 'seat'; }).sort(function (a, b) { return P[a.id].z - P[b.id].z; }).forEach(function (n) {
        var p = P[n.id], L = lit(n), a = (L ? 1 : .1) * vis[f], up = L === 2 || hov === n.id, r = rad(n) * (up ? 1.22 : 1), c = n.k === 'point' ? KIND[n.d.kind].c : n.d.core ? GOLD : PALE;
        ctx.globalCompositeOperation = 'lighter'; lamp(p, r * (up ? 4 : n.d.hi || n.d.core ? 3.1 : 2.3), c, a * (up ? .8 : n.d.hi || n.d.core ? .55 : .3)); ctx.globalCompositeOperation = 'source-over';
        if (n.k === 'point') { bead(p, r, n.d.kind, a); if (n.d.hi) { ctx.globalAlpha = a * .9; ctx.lineWidth = 1.5; ctx.strokeStyle = c; ctx.beginPath(); ctx.arc(p.x, p.y, r * 1.7, 0, 7); ctx.stroke(); } }
        else { if (n.d.core) star(p, r, c, a); else { ctx.globalAlpha = a; ctx.beginPath(); ctx.arc(p.x, p.y, r, 0, 7); ctx.fillStyle = '#1A2634'; ctx.fill(); ctx.lineWidth = 1.5; ctx.strokeStyle = c; ctx.stroke(); } ctx.globalAlpha = a; ctx.fillStyle = n.d.core ? '#1C1608' : IVORY; ctx.font = '650 ' + (r < 11 ? 12 : 13) + 'px ' + font; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText(n.d.no, p.x, p.y + .5); }
        if (L === 2) { ctx.globalAlpha = 1; ctx.beginPath(); ctx.arc(p.x, p.y, r * (n.d.hi ? 1.7 : 1) + 5, 0, 7); ctx.lineWidth = 2; ctx.strokeStyle = '#FFF4DC'; ctx.stroke(); }
        ctx.globalAlpha = 1;
      });
    }
    function best() {                                        // 처음 각도: 구슬과 이름표가 가장 덜 겹치는 쪽
      var b = [1e9, HOME[0], HOME[1]], y0 = yaw, p0 = pit, B = G.nodes.filter(function (n) { return n.k !== 'seat'; }), T = G.nodes.filter(function (n) { return n.k === 'seat'; });
      [.46, .54].forEach(function (pt) { for (var j = 0; j < 72; j++) {
        yaw = -Math.PI + j / 36 * Math.PI; pit = pt; var s = 0, i, k, q, m = proj({ x: 0, y: 0, z: 0 }), Q = B.map(function (n) { P[n.id] = proj(n); var o = P[n.id]; return [o.x, o.y, rad(n) * (n.d.hi ? 1.6 : 1), n.f]; });
        for (i = 0; i < Q.length; i++) for (k = i + 1; k < Q.length; k++) { q = Q[i][2] + Q[k][2] + 5 - Math.hypot(Q[i][0] - Q[k][0], Q[i][1] - Q[k][1]); if (q > 0) s += q * q * (Q[i][3] && Q[k][3] ? .5 : 1); }
        T.forEach(function (t) { var o = proj(t), lx = o.x + (o.x - m.x) * .17, ly = o.y + (o.y > m.y ? 32 : -32); Q.forEach(function (c) { var ox = 46 + c[2] - Math.abs(c[0] - lx), oy = 20 + c[2] - Math.abs(c[1] - ly); if (ox > 0 && oy > 0) s += Math.min(ox, oy) * 14; q = c[2] + 14 - Math.hypot(c[0] - o.x, c[1] - o.y); if (q > 0) s += q * q; }); });
        if (s < b[0]) b = [s, yaw, pt];
      } });
      yaw = y0; pit = p0; return [b[1], b[2]];
    }
    function settle() {                                      // 처음 각도에서 아직 겹친 표시는 제 선을 따라 비켜 놓는다
      var y0 = yaw, p0 = pit; yaw = HOME[0]; pit = HOME[1];
      var B = G.nodes.filter(function (n) { return n.k === 'point'; }), big = function (n) { return rad(n) * (n.d.hi ? 1.7 : 1); }, m = proj({ x: 0, y: 0, z: 0 });
      var X = G.nodes.filter(function (n) { return n.k !== 'point'; }).map(function (n) { var o = P[n.id] = proj(n); return n.k === 'seat' ? { x: o.x + (o.x - m.x) * (w < 500 ? .1 : .17), y: o.y + (o.y > m.y ? 32 : -32), a: 40, b: 16, sx: o.x, sy: o.y } : { x: o.x, y: o.y, r: rad(n) }; });
      B.forEach(function (n) { n.u0 = n.u; P[n.id] = proj(n); });
      var cost = function (n, u) {
        var o = P[n.id] = proj(n.arc.at(u)), r = big(n), c = Math.abs(u - n.u0) * 12, q;
        B.forEach(function (k) { if (k === n) return; var e = P[k.id]; q = r + big(k) + 3 - Math.hypot(e.x - o.x, e.y - o.y); if (q > 0) c += q * q; });
        X.forEach(function (k) { if (k.r) { q = r + k.r + 2 - Math.hypot(k.x - o.x, k.y - o.y); if (q > 0) c += q * q; return; } var ex = k.a + r - Math.abs(k.x - o.x), ey = k.b + r - Math.abs(k.y - o.y); if (ex > 0 && ey > 0) c += Math.min(ex, ey) * 14; q = r + 12 - Math.hypot(k.sx - o.x, k.sy - o.y); if (q > 0) c += q * q; });
        return c;
      };
      for (var t = 0; t < 12; t++) B.forEach(function (n) { var bu = n.u, bc = cost(n, bu); for (var u = .16; u < .85; u += .02) { var c = cost(n, u); if (c < bc - .01) { bc = c; bu = u; } } n.u = bu; P[n.id] = proj(n.arc.at(bu)); });
      B.forEach(function (n) { var q = n.arc.at(n.u); n.x = q.x; n.y = q.y; n.z = q.z; }); yaw = y0; pit = p0;
    }
    function go(to) {
      var a = [yaw, pit, vis[0], vis[1], cen, zoom], g = [focus !== '1' ? 1 : 0, focus !== '0' ? 1 : 0, focus === 'all' ? GAP / 2 : +focus * GAP, focus === 'all' ? 0 : 1], t0 = performance.now(), D = calm ? 0 : 460; cancelAnimationFrame(an);
      var dy = ((to[0] - a[0] + Math.PI) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) - Math.PI;
      (function f(t) { var u = D ? clamp((t - t0) / D, 0, 1) : 1, e = 1 - Math.pow(1 - u, 3); yaw = a[0] + dy * e; pit = a[1] + (to[1] - a[1]) * e; vis = [a[2] + (g[0] - a[2]) * e, a[3] + (g[1] - a[3]) * e]; cen = a[4] + (g[2] - a[4]) * e; zoom = u === 1 ? g[3] : a[5] + (g[3] - a[5]) * e; paint(); if (u < 1) an = requestAnimationFrame(f); })(t0);
    }
    function pick(id) { sel = id; hov = null; quiet = 0; if (id && focus !== 'all' && N[id].k !== 'seat' && focus !== String(N[id].f)) { focus = String(N[id].f); go([yaw, pit]); } if (id && only && !(N[id].k === 'point' && N[id].d.kind === only)) only = null; ui(); }
    function ui() { fb.forEach(function (b) { b.setAttribute('aria-pressed', b.dataset.f === focus); }); kb.forEach(function (b, i) { b.setAttribute('aria-pressed', only === KS[i]); }); keys.classList.toggle('has', !!only); panel(); draw(); wake(); }
    function link(u) { var a = el('a', 'src', (u.match(/^https?:\/\/(?:www\.)?([^\/]+)/) || [0, u])[1]); a.href = /^https?:/.test(u) ? u : '#'; a.target = '_blank'; a.rel = 'noopener'; return a; }
    function bd(c, t) { return el('span', 'bd ' + c, t); }
    function row(n, who) {
      var b = el('button', 'cg-row'), t = el('span'); b.type = 'button'; if (n.k === 'point') b.appendChild(svg(n.d.kind)); else b.appendChild(el('i', 'cg-k ' + (n.d.core ? 'k-gold' : 'k-non'), n.d.no));
      if (who) t.appendChild(el('small', '', who)); t.appendChild(document.createTextNode(n.k === 'point' ? n.d.claim : n.d.text)); b.appendChild(t); b.onclick = function () { pick(n.id); }; over(b, n.id); return b;
    }
    function over(b, id) { b.onmouseenter = b.onfocus = function () { hov = id; quiet = 1; draw(); }; b.onmouseleave = b.onblur = function () { hov = null; quiet = 0; draw(); }; }
    function tally(D) { var s = el('span', 'cg-tl'); KS.forEach(function (k) { var c = D.L.filter(function (p) { return p.kind === k; }).length; if (!c) return; var x = el('span'); x.appendChild(svg(k)); x.appendChild(el('b', '', String(c))); x.title = KIND[k].t + ' ' + c + '건'; s.appendChild(x); }); return s; }
    function way(D) { var b = el('button', 'cg-way'), t = el('span', 'cg-ft'); b.type = 'button'; t.appendChild(el('span', '', name[D.from])); t.appendChild(el('i', 'cg-to')); t.appendChild(el('span', '', name[D.to])); b.appendChild(t); b.appendChild(tally(D)); b.setAttribute('aria-label', name[D.from] + '의 ' + name[D.to] + ' 검토. ' + KS.map(function (k) { return KIND[k].t + ' ' + D.L.filter(function (p) { return p.kind === k; }).length; }).join(', ')); b.onclick = function () { pick(D.id); }; return b; }
    function most() {                                        // 그림을 한 문장으로
      var c = {}, m = 0, w = []; data.points.forEach(function (p) { if (p.kind !== 'support') c[p.to] = (c[p.to] || 0) + 1; }); Object.keys(c).forEach(function (k) { if (c[k] > m) { m = c[k]; w = [k]; } else if (c[k] === m) w.push(k); });
      return !data.points.length ? '종합에 오른 주장' : !m ? '서로의 답에서 짚은 문제가 없습니다' : w.length === 1 ? name[w[0]] + '의 답이 지적을 가장 많이 받았습니다' : w.length < 3 ? w.map(function (k) { return name[k]; }).join(', ') + '의 답이 지적을 ' + m + '건씩 받았습니다' : '지적이 여러 좌석에 고르게 갔습니다';
    }
    function panel() {
      side.textContent = ''; var body = el('div', 'cg-body'), n = sel && N[sel], add = function (e) { body.appendChild(e); return e; }, set, ls, nc = data.claims.filter(function (c) { return c.core; }).length;
      var pts = G.nodes.filter(function (m) { return m.k === 'point'; }), cls = G.nodes.filter(function (m) { return m.k === 'claim'; }), no = function (a, b) { return a.d.no - b.d.no; };
      if (!n && only) {
        add(el('h3', '', KIND[only].t + ' ' + kb[KS.indexOf(only)].lastChild.textContent + '건')); add(el('p', 'cg-h', KIND[only].say + '.')); ls = add(el('div', 'cg-list')); pts.filter(function (m) { return m.d.kind === only; }).sort(no).forEach(function (m) { ls.appendChild(row(m, name[m.d.from] + josa(name[m.d.from], '이', '가') + ' ' + name[m.d.to] + '의 답을 보고')); });
      } else if (!n && focus === '1') {
        add(el('h3', '', '종합에 오른 주장 ' + cls.length + '건')); add(el('p', 'cg-h', '금색 ' + nc + '건이 결론의 근거입니다. 가운데에 가까울수록 여러 좌석이 함께 말했습니다.')); ls = add(el('div', 'cg-list')); cls.sort(no).forEach(function (m) { ls.appendChild(row(m)); });
      } else if (!n) {
        add(el('h3', '', most())); add(el('p', 'cg-h', '빛은 검토한 좌석에서 검토받은 좌석으로 흐릅니다.')); if (G.dirs.length) { ls = add(el('div', 'cg-ways')); G.dirs.forEach(function (D) { ls.appendChild(way(D)); }); }
        if (focus === 'all' && cls.length) { var u = add(el('ul', 'cg-leg')); [['k-gold', '결론의 근거가 된 주장', nc], ['k-non', '그 밖의 주장', cls.length - nc]].forEach(function (x) { var l = el('li'); l.appendChild(el('i', 'cg-k ' + x[0])); l.appendChild(el('span', '', x[1])); l.appendChild(el('b', '', String(x[2]))); u.appendChild(l); }); }
      } else if (n.k === 'dir') {
        add(el('h3', '', name[n.from] + josa(name[n.from], '이', '가') + ' ' + name[n.to] + '의 답을 본 것')); add(tally(n)).classList.add('big'); ls = add(el('div', 'cg-list')); pts.filter(function (m) { return m.arc.dir === n; }).sort(no).forEach(function (m) { ls.appendChild(row(m)); });
      } else if (n.k === 'seat') {
        var k = n.d.key, out = pts.filter(function (m) { return m.d.from === k; }).sort(no), inn = pts.filter(function (m) { return m.d.to === k; }).sort(no), cl = cls.filter(function (m) { return m.d.seats.indexOf(k) >= 0; }).sort(no);
        add(el('h3', '', n.d.label)); if (n.d.sub) add(el('p', 'cg-h', n.d.sub));
        [['받은 검토', inn], ['남을 검토', out], ['종합에 오른 주장', cl]].forEach(function (x) { var d = el('details'), s = el('summary', '', x[0] + ' ' + x[1].length + '건'); d.appendChild(s); x[1].forEach(function (m) { d.appendChild(row(m, m.k === 'point' ? (x[1] === inn ? name[m.d.from] : name[m.d.to] + '의 답') : '')); }); if (x[1].length) add(d); else add(el('p', 'cg-h', x[0] + '이 없습니다.'.replace('이', /토$/.test(x[0]) ? '가' : '이'))); });
        var f = body.querySelector('details'); if (f) f.open = true;
      } else if (n.k === 'point') {
        var m = add(el('p', 'mt cg-kd')); m.appendChild(svg(n.d.kind)); m.appendChild(el('b', '', KIND[n.d.kind].t)); if (n.d.hi) m.appendChild(bd('acc', '중요')); var fl = add(el('p', 'cg-who cg-ft')); fl.appendChild(el('span', '', name[n.d.from])); fl.appendChild(el('i', 'cg-to')); fl.appendChild(el('span', '', name[n.d.to] + '의 답'));
        add(el('h3', '', n.d.claim)); if (n.d.why) add(el('p', '', n.d.why)); if (n.d.url) add(el('p')).appendChild(link(n.d.url)); set = pts.filter(function (x) { return !only || x.d.kind === only; }).sort(no);
      } else {
        var mm = add(el('p', 'mt')); if (n.d.core) mm.appendChild(bd('mid', '결론의 근거')); if (n.d.disputed) mm.appendChild(bd('acc', '다툼 있음')); if (n.d.ok) mm.appendChild(bd('ok', 'DOI 확인'));
        add(el('p', 'cg-who', '주장 ' + n.d.n + ', ' + n.d.seats.map(function (s) { return name[s]; }).join(', '))); add(el('h3', '', n.d.text)); if (n.d.url) add(el('p')).appendChild(link(n.d.url)); set = cls.sort(no);
      }
      side.appendChild(body);
      var nav = el('div', 'cg-nav'), mk = function (t, f) { var b = el('button', 'tb', t); b.type = 'button'; b.onclick = f; nav.appendChild(b); };
      if (n && set) { var ix = set.indexOf(n); mk('이전', function () { pick(set[(ix + set.length - 1) % set.length].id); }); nav.appendChild(el('span', '', (ix + 1) + ' / ' + set.length)); mk('다음', function () { pick(set[(ix + 1) % set.length].id); }); mk('닫기', function () { pick(null); }); }
      else if (n) mk('닫기', function () { pick(null); });
      else { if (pts.length || cls.length) mk('하나씩 보기', function () { var a = (focus === '1' || !pts.length ? cls : pts).filter(function (x) { return !only || x.d.kind === only; }).sort(no); pick(a[0].id); }); if (only) mk('모두 보기', function () { only = null; ui(); }); }
      side.appendChild(nav);
    }
    var dn = null, moved = false;
    stage.addEventListener('pointerdown', function (e) { if (e.button) return; dn = { x: e.clientX, y: e.clientY, a: yaw, b: pit, t: e.pointerType === 'touch', id: e.pointerId }; moved = false; cancelAnimationFrame(an); });
    W.addEventListener('pointermove', function (e) { if (!dn || e.pointerId !== dn.id) return; var dx = e.clientX - dn.x, dy = e.clientY - dn.y; if (!moved && Math.hypot(dx, dy) < 5) return; moved = true; yaw = dn.a - dx * .0075; if (!dn.t) pit = clamp(dn.b + dy * .006, .14, H - .02); stage.classList.add('drag'); draw(); });
    function up() { if (dn) { dn = null; stage.classList.remove('drag'); setTimeout(function () { moved = false; }, 0); } } W.addEventListener('pointerup', up); W.addEventListener('pointercancel', up);
    stage.addEventListener('click', function () { if (!moved && sel) pick(null); });
    stage.addEventListener('keydown', function (e) { var k = { ArrowLeft: [.16, 0], ArrowRight: [-.16, 0], ArrowUp: [0, .12], ArrowDown: [0, -.12] }[e.key]; if (k) { e.preventDefault(); yaw += k[0]; pit = clamp(pit + k[1], .14, H - .02); draw(); } else if (e.key === 'Escape' && sel) { e.stopPropagation(); pick(null); } });
    function fit() { var r = stage.getBoundingClientRect(); if (!r.width) return; w = r.width; h = r.height; var d = Math.min(2, W.devicePixelRatio || 1); cv.width = Math.round(w * d); cv.height = Math.round(h * d); font = getComputedStyle(root).fontFamily; if (!home) { home = true; HOME = best(); settle(); yaw = HOME[0]; pit = HOME[1]; } draw(); wake(); }
    new ResizeObserver(fit).observe(stage); if (W.IntersectionObserver) new IntersectionObserver(function (e) { seen = e[e.length - 1].isIntersecting; wake(); }).observe(stage);
    document.addEventListener('visibilitychange', wake);
    ui(); fit(); return { pick: pick, go: go, focus: function (f) { fb.forEach(function (b) { if (b.dataset.f === f) b.click(); }); } };
  }
  W.CG = { mount: mount };
})(window);
