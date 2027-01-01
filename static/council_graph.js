/* council_graph.js: 좌석끼리의 논의를 두 층(서로 검토, 종합)으로 그리는 3차원 그림.
   바깥 부품 없이 캔버스 하나로 그린다. 저절로 움직이지 않고, 사람이 돌리거나 눌렀을 때만 움직인다.
   CG.mount(자리, {seats:[{key,label,sub}], points:[{n,from,to,claim,why,hi,ok,url}], claims:[{n,text,seats:[key],core,disputed,ok,url}]}) */
(function (W) {
  'use strict';
  var H = Math.PI / 2, FL = ['서로 검토', '종합'];
  var GAP = 1.74, RAD = 1.5;
  function el(t, c, x) { var e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; }
  function clamp(v, a, b) { return Math.min(b, Math.max(a, v)); }
  function josa(w, a, b) {                                   // 받침에 맞춘 조사(영어 이름은 읽는 소리로)
    var s = { Claude: 0, ChatGPT: 0, Gemini: 0, Perplexity: 0 }; if (w in s) return b;
    var c = w.charCodeAt(w.length - 1); return c >= 0xAC00 && c <= 0xD7A3 && (c - 0xAC00) % 28 ? a : b;
  }
  function layout(d) {
    var no = 0; d.points = d.points.slice().sort(function (a, b) { return (a.ok - b.ok) || (b.hi - a.hi) || a.n - b.n; }); d.points.forEach(function (p) { p.no = ++no; }); d.claims.forEach(function (c) { c.no = c.n; });
    var n = d.seats.length, S = {}, nodes = [], arcs = [], pair = {};
    d.seats.forEach(function (s, i) {
      var a = Math.PI / 4 + i * Math.PI * 2 / n; S[s.key] = { x: Math.cos(a) * RAD, z: Math.sin(a) * RAD };
      nodes.push({ id: 's' + s.key, k: 'seat', f: 0, x: S[s.key].x, y: 0, z: S[s.key].z, d: s });
    });
    d.points.forEach(function (p) { if (S[p.from] && S[p.to]) (pair[p.from + '>' + p.to] = pair[p.from + '>' + p.to] || []).push(p); });
    Object.keys(pair).forEach(function (k) {
      var f = S[k.split('>')[0]], t = S[k.split('>')[1]], L = pair[k], dx = t.x - f.x, dz = t.z - f.z, len = Math.hypot(dx, dz);
      // 가는 길과 오는 길이 겹치지 않게 진행 방향의 오른쪽으로 휜다
      var b = len > RAD * 1.6 ? .42 : .3, c = { x: (f.x + t.x) / 2 - dz / len * b, z: (f.z + t.z) / 2 + dx / len * b };
      var at = function (u) { var v = 1 - u; return { x: v * v * f.x + 2 * v * u * c.x + u * u * t.x, y: 0, z: v * v * f.z + 2 * v * u * c.z + u * u * t.z }; };
      var arc = { id: k, from: k.split('>')[0], to: k.split('>')[1], at: at, n: L.length }; arcs.push(arc);
      var st = Math.min(.145, .62 / Math.max(1, L.length - 1));
      L.forEach(function (p, i) { var q = at(.5 + (i - (L.length - 1) / 2) * st); nodes.push({ id: 'p' + p.n, k: 'point', f: 0, x: q.x, y: q.y, z: q.z, d: p, arc: arc, r: p.hi ? .135 : .1 }); });
    });
    // 종합: 함께 말한 좌석들의 가운데에 놓고, 겹치면 서로 밀어낸다
    var C = d.claims.map(function (c, i) {
      var k = c.seats.filter(function (s) { return S[s]; }), x = 0, z = 0; k.forEach(function (s) { x += S[s].x; z += S[s].z; });
      var m = Math.max(1, k.length), g = i * 2.39996, w = k.length === 1 ? .7 : .86;
      return { id: 'c' + c.n, k: 'claim', f: 1, x: x / m * w + Math.cos(g) * .05, y: GAP, z: z / m * w + Math.sin(g) * .05, d: c, r: c.core ? .13 : .11 };
    });
    for (var it = 0; it < 120; it++) for (var i = 0; i < C.length; i++) for (var j = i + 1; j < C.length; j++) {
      var a = C[i], b = C[j], ex = b.x - a.x, ez = b.z - a.z, q = Math.hypot(ex, ez) || .001, o = (.36 - q) / 2;
      if (o > 0) { a.x -= ex / q * o; a.z -= ez / q * o; b.x += ex / q * o; b.z += ez / q * o; }
    }
    return { S: S, nodes: nodes.concat(C), arcs: arcs };
  }
  function mount(root, data) {
    var G = layout(data), name = {}, N = {}; data.seats.forEach(function (s) { name[s.key] = s.label; }); G.nodes.forEach(function (n) { N[n.id] = n; });
    root.classList.add('cg'); root.textContent = '';
    var bar = el('div', 'cg-bar'), seg = el('div', 'seg cg-seg'), sg2 = el('div', 'seg cg-seg cg-see'), stage = el('div', 'cg-stage'), cv = el('canvas'), lay = el('div', 'cg-lay'), tip = el('div', 'cg-tip'), side = el('aside', 'cg-side');
    seg.setAttribute('role', 'group'); seg.setAttribute('aria-label', '볼 층'); sg2.setAttribute('role', 'group'); sg2.setAttribute('aria-label', '보는 각도');
    var fb = [['all', '전체'], ['0', '서로 검토'], ['1', '종합']].map(function (x) { var b = el('button', '', x[1]); b.type = 'button'; b.onclick = function () { setF(x[0]); sel = null; go(x[0] === 'all' ? HOME : [yaw, 1.05]); ui(); }; b.dataset.f = x[0]; seg.appendChild(b); return b; });
    var vb = [['비스듬히', 0], ['위에서', 1]].map(function (x) { var b = el('button', '', x[0]); b.type = 'button'; b.onclick = function () { go([yaw, x[1] ? H - .02 : HOME[1]]); }; sg2.appendChild(b); return b; });
    bar.appendChild(seg); bar.appendChild(sg2);
    cv.setAttribute('aria-hidden', 'true'); tip.hidden = true; side.setAttribute('aria-live', 'polite');
    stage.tabIndex = 0; stage.setAttribute('role', 'group'); stage.setAttribute('aria-label', '모델 간 논의 그림. 화살표 키로 돌립니다.');
    stage.appendChild(cv); stage.appendChild(lay); stage.appendChild(tip);
    var wrap = el('div', 'cg-wrap'); wrap.appendChild(stage); wrap.appendChild(side); root.appendChild(bar); root.appendChild(wrap);
    var HOME = [-.3, .54], yaw = HOME[0], pit = HOME[1], focus = 'all', sel = null, hov = null, w = 0, h = 0, raf = 0, an = null, ctx = cv.getContext('2d'), P = {}, col;
    var vis = [1, 1], cen = GAP / 2, zoom = 0, quiet = 0, font = 'sans-serif', calm = W.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
    function setF(f) { focus = f; }
    var flo = FL.map(function (f, i) { var e = el('div', 'cg-floor'); e.appendChild(el('b', '', f)); lay.appendChild(e); return e; });
    var btn = G.nodes.map(function (n) {
      var b = el('button', 'cg-n cg-' + n.k); b.type = 'button'; n.b = b;
      if (n.k === 'seat') { b.appendChild(el('b', '', n.d.label)); } 
      b.setAttribute('aria-label', word(n));
      b.addEventListener('click', function (e) { e.stopPropagation(); if (moved) return; pick(sel === n.id ? null : n.id); });
      b.addEventListener('pointerenter', function (e) { if (e.pointerType !== 'touch') { hov = n.id; draw(); } }); b.addEventListener('pointerleave', function () { if (hov === n.id) { hov = null; draw(); } });
      b.addEventListener('focus', function () { if (b.matches(':focus-visible')) { hov = n.id; draw(); } }); b.addEventListener('blur', function () { hov = null; draw(); });
      lay.appendChild(b); return b;
    });
    function word(n) {
      if (n.k === 'seat') return n.d.label + ' 좌석';
      if (n.k === 'point') return name[n.d.from] + josa(name[n.d.from], '이', '가') + ' ' + name[n.d.to] + '의 답을 ' + (n.d.ok ? '확인' : '지적') + ': ' + n.d.claim;
      return '주장 ' + n.d.n + ': ' + n.d.text;
    }
    function colors() { var c = getComputedStyle(root), g = function (k) { return c.getPropertyValue(k).trim(); }; col = { red: g('--cg-red'), ok: g('--cg-ok'), gold: g('--cg-gold'), ink: g('--ink'), sub: g('--sub'), line: g('--line'), plate: g('--cg-plate'), edge: g('--cg-edge'), bg: g('--cg-bg'), stone: g('--cg-stone'), sh: g('--cg-sh') }; font = c.fontFamily; }
    function proj(p) {
      var cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pit), sp = Math.sin(pit);
      var x = p.x * cy - p.z * sy, z = p.x * sy + p.z * cy, y = p.y - cen, D = 8.2;
      var yy = y * cp - z * sp, zz = y * sp + z * cp, k = D / (D - zz), u = scale();
      return { x: w / 2 + x * k * u, y: h / 2 - h * .035 * (1 - .2 * zoom) - yy * k * u, k: k * u, z: zz };
    }
    function scale() { return Math.min(w / 4.3, h / ((GAP * (1 - zoom)) * Math.cos(pit) + 2.5 * RAD * Math.sin(pit) + .75)); }
    // 무엇을 또렷하게 둘지: 고른 것과 이어진 것만
    function lit(n) {
      if (focus !== 'all' && n.k !== 'seat' && String(n.f) !== focus) return 0;
      if (!sel) return 1; var s = N[sel]; if (s === n) return 2;
      if (s.k === 'seat') { var k = s.d.key; return n.k === 'point' ? +(n.d.from === k || n.d.to === k) : n.k === 'claim' ? +(n.d.seats.indexOf(k) >= 0) : 0.5; }
      if (s.k === 'point') return n.k === 'seat' ? +(n.d.key === s.d.from || n.d.key === s.d.to) : 0;
      return n.k === 'seat' ? +(s.d.seats.indexOf(n.d.key) >= 0) : 0;
    }
    function path(a, b, c) { ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.strokeStyle = c; ctx.stroke(); }
    function ball(p, r, c, a, ring) {
      ctx.globalAlpha = a;
      if (ring) { ctx.beginPath(); ctx.arc(p.x, p.y, r, 0, 7); ctx.fillStyle = col.plate; ctx.fill(); ctx.lineWidth = Math.max(2.2, r * .2); ctx.strokeStyle = c; ctx.beginPath(); ctx.arc(p.x, p.y, r - ctx.lineWidth / 2, 0, 7); ctx.stroke(); }
      else { var g = ctx.createRadialGradient(p.x - r * .38, p.y - r * .45, r * .08, p.x, p.y, r * 1.05); g.addColorStop(0, mix(c, '#FFFFFF', .5)); g.addColorStop(.42, c); g.addColorStop(1, mix(c, '#000000', .28)); ctx.fillStyle = g; ctx.beginPath(); ctx.arc(p.x, p.y, r, 0, 7); ctx.fill(); }
      ctx.globalAlpha = 1;
    }
    function mix(a, b, t) { var f = function (s) { return [1, 3, 5].map(function (i) { return parseInt(s.slice(i, i + 2), 16); }); }, x = f(a), y = f(b); return 'rgb(' + x.map(function (v, i) { return Math.round(v + (y[i] - v) * t); }).join(',') + ')'; }
    function plate(i) {
      var V = vis[i], pts = [], R = RAD * 1.2, j, p;
      for (j = 0; j < 72; j++) { p = proj({ x: Math.cos(j / 36 * Math.PI) * R, y: i * GAP, z: Math.sin(j / 36 * Math.PI) * R }); pts.push(p); }
      var draw = function (dy) { ctx.beginPath(); pts.forEach(function (q, n) { n ? ctx.lineTo(q.x, q.y + dy) : ctx.moveTo(q.x, q.y + dy); }); ctx.closePath(); };
      var c = proj({ x: 0, y: i * GAP, z: 0 }), th = 5 * Math.cos(pit), A = V;
      ctx.save(); ctx.globalAlpha = A; ctx.shadowColor = col.sh; ctx.shadowBlur = 26; ctx.shadowOffsetY = 14 * (devicePixelRatio > 1 ? 2 : 1); draw(th); ctx.fillStyle = col.edge; ctx.globalAlpha = A * (i && !zoom ? .45 : .9); ctx.fill(); ctx.restore();
      var g = ctx.createRadialGradient(c.x, c.y - 20, 10, c.x, c.y, R * c.k); g.addColorStop(0, col.plate); g.addColorStop(1, col.edge);
      draw(0); ctx.globalAlpha = A * (i && !zoom ? .7 : 1); ctx.fillStyle = g; ctx.fill(); ctx.globalAlpha = A; ctx.lineWidth = 1; ctx.strokeStyle = col.line; ctx.stroke(); ctx.globalAlpha = 1;
    }
    function rad(n) { return Math.max(n.r * P[n.id].k, n.k === 'claim' || n.d.hi ? 10.5 : 9); }
    function draw() { if (!raf) raf = requestAnimationFrame(paint); }
    function paint() {
      raf = 0; if (!w) return; var dpr = Math.min(3, W.devicePixelRatio || 1); ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, w, h);
      var top = Math.sin(pit) > .93; G.nodes.forEach(function (n) { P[n.id] = proj(n); });
      var cur = sel && N[sel], i;
      for (i = 0; i < 2; i++) {
        if (vis[i] < .02) continue; plate(i);
        // 두 층을 잇는 기둥: 같은 좌석이 아래에서 검토하고 위에서 주장에 힘을 보탠다
        data.seats.forEach(function (s) {
          var q = G.S[s.key], a = proj({ x: q.x, y: i * GAP, z: q.z }), L = lit(N['s' + s.key]);
          if (!i && vis[1] > .02) { var b = proj({ x: q.x, y: GAP, z: q.z }); ctx.globalAlpha = (L ? (L === .5 ? .35 : 1) : .25) * vis[1]; ctx.lineWidth = L >= 1 && sel ? 3.5 : 2.2; ctx.lineCap = 'round'; path(a, b, col.stone); }
          ctx.globalAlpha = (L ? 1 : .35) * vis[i]; ctx.beginPath(); ctx.ellipse(a.x, a.y, 7, 7 * Math.max(.45, Math.sin(pit)), 0, 0, 7); ctx.fillStyle = col.stone; ctx.fill(); ctx.globalAlpha = 1;
        });
        if (!i) G.arcs.forEach(function (a) {
          var on = !sel || cur.k === 'seat' && (a.from === cur.d.key || a.to === cur.d.key) || cur.k === 'point' && cur.arc === a, q, u; ctx.globalAlpha = (on ? (sel ? .95 : .6) : .1) * vis[0]; ctx.lineWidth = on && sel ? 2.2 : 1.6; ctx.strokeStyle = col.sub; ctx.beginPath();
          for (u = .05; u <= .931; u += .044) { q = proj(a.at(u)); u < .06 ? ctx.moveTo(q.x, q.y) : ctx.lineTo(q.x, q.y); } ctx.stroke();
          var e = proj(a.at(.95)), f = proj(a.at(.9)), t = Math.atan2(e.y - f.y, e.x - f.x); ctx.beginPath(); ctx.moveTo(e.x, e.y); ctx.lineTo(e.x - 10 * Math.cos(t - .42), e.y - 10 * Math.sin(t - .42)); ctx.lineTo(e.x - 10 * Math.cos(t + .42), e.y - 10 * Math.sin(t + .42)); ctx.fillStyle = col.sub; ctx.fill(); ctx.globalAlpha = 1;
        });
        else G.nodes.forEach(function (n) {
          if (n.k !== 'claim') return; var on = !sel || lit(n) && (cur.k === 'seat' || cur === n);
          n.d.seats.forEach(function (s) { if (!G.S[s]) return; var me = !sel || cur === n || cur.k === 'seat' && cur.d.key === s; ctx.globalAlpha = (on && me ? (sel ? .9 : .28) : .05) * vis[1]; ctx.lineWidth = sel && on && me ? 2 : 1; path(P[n.id], proj({ x: G.S[s].x, y: GAP, z: G.S[s].z }), sel && on && me ? col.gold : col.sub); }); ctx.globalAlpha = 1;
        });
        G.nodes.filter(function (n) { return n.f === i && n.k !== 'seat'; }).sort(function (a, b) { return P[a.id].z - P[b.id].z; }).forEach(function (n) {
          var p = P[n.id], L = lit(n), a = (L ? 1 : .15) * vis[i], r = rad(n) * (L === 2 || hov === n.id ? 1.2 : 1);
          ctx.globalAlpha = .15 * a; ctx.beginPath(); ctx.ellipse(p.x, p.y + r * .9, r * .95, r * .4, 0, 0, 7); ctx.fillStyle = '#000'; ctx.fill();
          if (n.k === 'point') ball(p, r, n.d.ok ? col.ok : col.red, a, n.d.ok);
          else if (n.d.core) ball(p, r, col.gold, a); else { ctx.globalAlpha = a; ctx.beginPath(); ctx.arc(p.x, p.y, r, 0, 7); ctx.fillStyle = col.plate; ctx.fill(); ctx.lineWidth = 1.5; ctx.strokeStyle = col.sub; ctx.stroke(); ctx.globalAlpha = 1; }
          { ctx.globalAlpha = a; ctx.fillStyle = n.k === 'point' && !n.d.ok ? '#FFFFFF' : n.d.core ? '#1F2422' : col.ink; ctx.font = '650 ' + (r < 11 ? 12 : 13) + 'px ' + font; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText(n.d.no, p.x, p.y + .5); ctx.globalAlpha = 1; }
          if (L === 2) { ctx.beginPath(); ctx.arc(p.x, p.y, r + 4, 0, 7); ctx.lineWidth = 2; ctx.strokeStyle = col.ink; ctx.stroke(); }
        });
      }
      G.nodes.forEach(function (n) {
        var p = P[n.id], L = lit(n), b = n.b, off = !L && n.k !== 'seat'; b.classList.toggle('off', off); b.classList.toggle('on', L === 2); b.classList.toggle('dim', n.k === 'seat' && !L);
        if (n.k === 'seat') { var q = proj({ x: n.x * 1.17, y: GAP * vis[1] * zoom, z: n.z * 1.17 }), hw = b.offsetWidth / 2 + 4; n.at = [clamp(q.x, hw, w - hw), clamp(q.y + 6, 20, h - 20), hw]; b.style.transform = 'translate(' + n.at[0] + 'px,' + n.at[1] + 'px) translate(-50%,-50%)'; }
        else { b.style.transform = 'translate(' + p.x + 'px,' + p.y + 'px) translate(-50%,-50%)'; b.style.zIndex = n.f * 10 + 5; }
      });
      flo.forEach(function (e, i) { var lo = null, j, q; for (j = 0; j < 36; j++) { q = proj({ x: Math.cos(j / 18 * Math.PI) * RAD * 1.24, y: i * GAP, z: Math.sin(j / 18 * Math.PI) * RAD * 1.24 }); if (!lo || q.x < lo.x) lo = q; } e.hidden = focus !== 'all' || top; if (w < 500) { q = proj({ x: 0, y: i * GAP, z: 0 }); e.style.transform = 'translate(' + w / 2 + 'px,' + (i ? q.y - RAD * 1.2 * q.k * Math.sin(pit) - 14 : q.y + RAD * 1.2 * q.k * Math.sin(pit) + 30) + 'px) translate(-50%,-50%)'; } else e.style.transform = 'translate(' + Math.max(e.offsetWidth + 8, lo.x - 8) + 'px,' + (lo.y - 20) + 'px) translate(-100%,-50%)'; });
      var t = hov && hov !== sel && N[hov]; tip.hidden = !t || t.k === 'seat' || quiet; if (!tip.hidden) { tip.textContent = t.k === 'point' ? (t.d.ok ? '확인: ' : '지적: ') + t.d.claim : t.d.text; var tp = P[t.id], tw = Math.min(300, w - 16); tip.style.maxWidth = tw + 'px'; tip.style.left = clamp(tp.x - tip.offsetWidth / 2, 8, w - tip.offsetWidth - 8) + 'px'; var ty = tp.y - tip.offsetHeight - 18; tip.style.top = (ty < 4 ? tp.y + 20 : ty) + 'px'; }
      vb[0].setAttribute('aria-pressed', !top); vb[1].setAttribute('aria-pressed', top);
    }
    function go(to) {
      var a = [yaw, pit, vis[0], vis[1], cen, zoom], g = [focus !== '1' ? 1 : 0, focus !== '0' ? 1 : 0, focus === 'all' ? GAP / 2 : +focus * GAP, focus === 'all' ? 0 : 1], t0 = performance.now(), D = calm ? 0 : 460; cancelAnimationFrame(an);
      var dy = ((to[0] - a[0] + Math.PI) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) - Math.PI;
      (function f(t) { var u = D ? clamp((t - t0) / D, 0, 1) : 1, e = 1 - Math.pow(1 - u, 3); yaw = a[0] + dy * e; pit = a[1] + (to[1] - a[1]) * e; vis = [a[2] + (g[0] - a[2]) * e, a[3] + (g[1] - a[3]) * e]; cen = a[4] + (g[2] - a[4]) * e; zoom = u === 1 ? g[3] : a[5] + (g[3] - a[5]) * e; paint(); if (u < 1) an = requestAnimationFrame(f); })(t0);
    }
    function pick(id) { sel = id; hov = null; quiet = 0; if (id && focus !== 'all' && N[id].k !== 'seat' && focus !== String(N[id].f)) { setF(String(N[id].f)); go([yaw, pit]); } ui(); }
    function ui() { fb.forEach(function (b) { b.setAttribute('aria-pressed', b.dataset.f === focus); }); panel(); draw(); }
    function link(u) { var a = el('a', 'src', (u.match(/^https?:\/\/(?:www\.)?([^\/]+)/) || [0, u])[1]); a.href = /^https?:/.test(u) ? u : '#'; a.target = '_blank'; a.rel = 'noopener'; return a; }
    function bd(c, t) { return el('span', 'bd ' + c, t); }
    function row(n, who) { var b = el('button', 'cg-row'); b.type = 'button'; var i = el('i', 'cg-k ' + kind(n)); b.appendChild(i); i.textContent = n.d.no; b.appendChild(el('span', '', n.k === 'point' ? n.d.claim : n.d.text)); if (who) b.lastChild.insertBefore(el('small', '', who), b.lastChild.firstChild); b.onclick = function () { pick(n.id); }; b.onmouseenter = b.onfocus = function () { hov = n.id; quiet = 1; draw(); }; b.onmouseleave = b.onblur = function () { hov = null; quiet = 0; draw(); }; return b; }
    function kind(n) { return n.k === 'point' ? (n.d.ok ? 'k-ok' : 'k-red') : n.d.core ? 'k-gold' : 'k-non'; }
    function legend(f) {
      var u = el('ul', 'cg-leg'), c = function (k, f) { return G.nodes.filter(function (n) { return n.k === k && f(n.d); }).length; };
      [['k-red', '지적', c('point', function (d) { return !d.ok; })], ['k-ok', '문제없다는 확인', c('point', function (d) { return d.ok; })], ['k-gold', '결론의 근거가 된 주장', c('claim', function (d) { return d.core; })], ['k-non', '그 밖의 주장', c('claim', function (d) { return !d.core; })]].slice(f === 'all' ? 0 : f * 2, f === 'all' ? 4 : f * 2 + 2).forEach(function (x) { var l = el('li'); l.appendChild(el('i', 'cg-k ' + x[0])); l.appendChild(el('span', '', x[1])); l.appendChild(el('b', '', String(x[2]))); u.appendChild(l); }); return u;
    }
    function panel() {
      side.textContent = ''; var body = el('div', 'cg-body'), n = sel && N[sel], add = function (e) { body.appendChild(e); return e; }, set;
      if (!n) {
        add(el('h3', '', focus === '0' ? '서로 검토' : focus === '1' ? '종합' : '논의 한눈에 보기'));
        add(el('p', '', focus === '0' ? '화살표는 누가 누구의 답을 짚었는지입니다. 큰 구슬은 중요한 지적입니다.' : focus === '1' ? '가운데에 가까울수록 여러 좌석이 함께 말한 주장입니다. 가장자리는 한 좌석만 말했습니다.' : '아래층은 좌석끼리 서로의 답을 검토한 모습이고, 위층은 종합 답변에 오른 주장입니다. 기둥 하나가 좌석 하나입니다.'));
        add(legend(focus)); if (focus === 'all') add(el('p', 'cg-h', '끌면 돌아가고, 구슬이나 이름을 누르면 내용이 나옵니다.')); else { var ls = add(el('div', 'cg-list')); G.nodes.filter(function (m) { return m.k !== 'seat' && String(m.f) === focus; }).sort(function (a, b) { return a.d.no - b.d.no; }).forEach(function (m) { ls.appendChild(row(m)); }); }
      } else if (n.k === 'seat') {
        var k = n.d.key, out = G.nodes.filter(function (m) { return m.k === 'point' && m.d.from === k; }), inn = G.nodes.filter(function (m) { return m.k === 'point' && m.d.to === k; }), cl = G.nodes.filter(function (m) { return m.k === 'claim' && m.d.seats.indexOf(k) >= 0; });
        add(el('h3', '', n.d.label)); if (n.d.sub) add(el('p', 'cg-h', n.d.sub));
        [['받은 검토', inn], ['남을 검토', out], ['종합에 오른 주장', cl]].forEach(function (x) { var d = el('details'), s = el('summary', '', x[0] + ' ' + x[1].length + '건'); d.appendChild(s); x[1].forEach(function (m) { d.appendChild(row(m, m.k === 'point' ? (x[1] === inn ? name[m.d.from] : name[m.d.to] + '의 답') : '')); }); if (x[1].length) add(d); else add(el('p', 'cg-h', x[0] + '이 없습니다.'.replace('이', /토$/.test(x[0]) ? '가' : '이'))); });
        var f = body.querySelector('details'); if (f) f.open = true;
      } else if (n.k === 'point') {
        var m = add(el('p', 'mt')); m.appendChild(bd(n.d.ok ? 'ok' : 'acc', n.d.ok ? '확인' : '지적')); if (n.d.hi) m.appendChild(bd('', '중요'));
        add(el('p', 'cg-who', name[n.d.from] + josa(name[n.d.from], '이', '가') + ' ' + name[n.d.to] + '의 답을 보고')); add(el('h3', '', n.d.claim)); if (n.d.why) add(el('p', '', n.d.why)); if (n.d.url) add(el('p')).appendChild(link(n.d.url));
      } else {
        var mm = add(el('p', 'mt')); if (n.d.core) mm.appendChild(bd('mid', '결론의 근거')); if (n.d.disputed) mm.appendChild(bd('acc', '다툼 있음')); if (n.d.ok) mm.appendChild(bd('ok', 'DOI 확인'));
        add(el('p', 'cg-who', '주장 ' + n.d.n + ', ' + n.d.seats.map(function (s) { return name[s]; }).join(', '))); add(el('h3', '', n.d.text)); if (n.d.url) add(el('p')).appendChild(link(n.d.url));
      }
      side.appendChild(body);
      if (n && n.k !== 'seat') { set = G.nodes.filter(function (m) { return m.k === n.k; }).sort(function (a, b) { return a.d.no - b.d.no; }); }
      var nav = el('div', 'cg-nav'), mk = function (t, f) { var b = el('button', 'tb', t); b.type = 'button'; b.onclick = f; nav.appendChild(b); };
      if (n && set) { var ix = set.indexOf(n); mk('이전', function () { pick(set[(ix + set.length - 1) % set.length].id); }); nav.appendChild(el('span', '', (ix + 1) + ' / ' + set.length)); mk('다음', function () { pick(set[(ix + 1) % set.length].id); }); mk('닫기', function () { pick(null); }); }
      else if (n) mk('닫기', function () { pick(null); });
      else if (data.points.length || data.claims.length) mk('하나씩 보기', function () { var a = G.nodes.filter(function (m) { return m.k === (focus === '1' || !data.points.length ? 'claim' : 'point'); }).sort(function (a, b) { return a.d.no - b.d.no; }); pick(a[0].id); });
      side.appendChild(nav);
    }
    var dn = null, moved = false;
    stage.addEventListener('pointerdown', function (e) { if (e.button) return; dn = { x: e.clientX, y: e.clientY, a: yaw, b: pit, t: e.pointerType === 'touch', id: e.pointerId }; moved = false; cancelAnimationFrame(an); });
    W.addEventListener('pointermove', function (e) { if (!dn || e.pointerId !== dn.id) return; var dx = e.clientX - dn.x, dy = e.clientY - dn.y; if (!moved && Math.hypot(dx, dy) < 5) return; moved = true; yaw = dn.a - dx * .0075; if (!dn.t) pit = clamp(dn.b + dy * .006, .14, H - .02); stage.classList.add('drag'); draw(); });
    function up() { if (dn) { dn = null; stage.classList.remove('drag'); setTimeout(function () { moved = false; }, 0); } } W.addEventListener('pointerup', up); W.addEventListener('pointercancel', up);
    stage.addEventListener('click', function () { if (!moved && sel) pick(null); });
    stage.addEventListener('keydown', function (e) { var k = { ArrowLeft: [.16, 0], ArrowRight: [-.16, 0], ArrowUp: [0, .12], ArrowDown: [0, -.12] }[e.key]; if (k) { e.preventDefault(); yaw += k[0]; pit = clamp(pit + k[1], .14, H - .02); draw(); } else if (e.key === 'Escape' && sel) { e.stopPropagation(); pick(null); } });
    function fit() { var r = stage.getBoundingClientRect(); if (!r.width) return; w = r.width; h = r.height; var d = Math.min(3, W.devicePixelRatio || 1); cv.width = Math.round(w * d); cv.height = Math.round(h * d); colors(); draw(); }
    new ResizeObserver(fit).observe(stage); new MutationObserver(function () { colors(); draw(); }).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
    if (W.matchMedia) matchMedia('(prefers-color-scheme: dark)').addEventListener('change', function () { colors(); draw(); });
    ui(); fit(); return { pick: pick, go: go, focus: function (f) { fb.forEach(function (b) { if (b.dataset.f === f) b.click(); }); } };
  }
  W.CG = { mount: mount };
})(window);
