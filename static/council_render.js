/* 회차 5K — 합의부 결과 그리기 부품(전역 이름 하나: CR).
   앱 화면의 읽기 보기 · 지난 기록 뷰어 · 독립 화면 /view/<run> · 실록 대시보드가 같은 함수로 그린다.
   의존(같은 서버 /static/vendor — 외부 CDN 0): marked 12.0.2 · DOMPurify 3.5.1 · highlight.js 11.12.0.
   ★좌석 답·종합 글은 마크다운 → HTML 뒤 DOMPurify 로 거른다(스크립트·이벤트 속성 실행 0). 거르개가 없으면 글자 그대로(태그 0). */
(function () {
  'use strict';
  if (window.CR) return;
  var H = function (s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  };
  var LS = {
    get: function (k, d) { try { var v = localStorage.getItem(k); return v == null ? d : v; } catch (e) { return d; } },
    set: function (k, v) { try { localStorage.setItem(k, v); } catch (e) { /* 저장 불가 — 화면은 그대로 */ } }
  };

  function md(t) {
    var src = String(t == null ? '' : t);
    if (!window.DOMPurify) return '<pre style="white-space:pre-wrap">' + H(src) + '</pre>';
    var h;
    try { h = window.marked ? window.marked.parse(src) : '<pre style="white-space:pre-wrap">' + H(src) + '</pre>'; }
    catch (e) { h = '<pre style="white-space:pre-wrap">' + H(src) + '</pre>'; }
    return window.DOMPurify.sanitize(h, { ADD_ATTR: ['target'], FORBID_TAGS: ['style', 'form', 'input', 'button'] });
  }

  var NUM_RE = /^[\s+\-−±~≈]*[\d][\d,.]*\s*(%|원|만원|억|건|초|분|자|명|회|일|개|점|배|쪽|면|조|항|호|년|월|bytes)?\s*$/;

  function copyText(t, btn) {
    var done = function () { if (btn) { var o = btn.textContent; btn.textContent = '복사됨'; setTimeout(function () { btn.textContent = o; }, 1200); } };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(t).then(done, function () { fallback(); });
    } else fallback();
    function fallback() {
      var ta = document.createElement('textarea'); ta.value = t; ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select();
      try { document.execCommand('copy'); done(); } catch (e) { /* 복사 불가 — 손으로 고르게 둔다 */ }
      document.body.removeChild(ta);
    }
  }

  function host(u) { try { return new URL(u).hostname.replace(/^www\./, ''); } catch (e) { return ''; } }

  /* 표·코드·링크·제목 손질(이미 거른 DOM 위에서만) */
  function enhance(root, ctx) {
    ctx = ctx || {};
    root.querySelectorAll('table').forEach(function (tb) {
      if (tb.parentNode && tb.parentNode.classList && tb.parentNode.classList.contains('cr-tw')) return;
      var w = document.createElement('div'); w.className = 'cr-tw';
      tb.parentNode.insertBefore(w, tb); w.appendChild(tb);
      var rows = Array.prototype.slice.call(tb.querySelectorAll('tbody tr'));
      var ncol = 0; rows.forEach(function (r) { ncol = Math.max(ncol, r.children.length); });
      for (var c = 0; c < ncol; c++) {
        var tot = 0, num = 0;
        rows.forEach(function (r) { var td = r.children[c]; if (!td) return; var s = td.textContent.trim(); if (!s || s === '—' || s === '-') return; tot++; if (NUM_RE.test(s)) num++; });
        if (tot && num / tot >= 0.6) {
          rows.forEach(function (r) { if (r.children[c]) r.children[c].classList.add('cr-num'); });
          var th = tb.querySelectorAll('thead th')[c]; if (th) th.classList.add('cr-num');
        }
      }
      if (rows.length > 20) {
        rows.slice(20).forEach(function (r) { r.classList.add('cr-hide'); });
        var b = document.createElement('button'); b.type = 'button'; b.className = 'cr-btn cr-more';
        b.textContent = '더 보기 (' + (rows.length - 20) + '행)';
        b.onclick = function () { rows.forEach(function (r) { r.classList.remove('cr-hide'); }); b.remove(); };
        w.parentNode.insertBefore(b, w.nextSibling);
      }
    });
    root.querySelectorAll('pre > code').forEach(function (code) {
      var pre = code.parentNode;
      if (pre.parentNode && pre.parentNode.classList && pre.parentNode.classList.contains('cr-code')) return;
      var m = /language-([\w+#-]+)/.exec(code.className || ''); var lang = m ? m[1] : '';
      if (window.hljs) { try { if (lang && window.hljs.getLanguage(lang)) window.hljs.highlightElement(code); else if (!lang) { var r = window.hljs.highlightAuto(code.textContent); code.innerHTML = r.value; code.classList.add('hljs'); lang = r.language || ''; } } catch (e) { /* 강조 실패 — 글자 그대로 */ } }
      var box = document.createElement('div'); box.className = 'cr-code';
      var hd = document.createElement('div'); hd.className = 'cr-codeh';
      var lg = document.createElement('span'); lg.textContent = lang || '코드';
      var cp = document.createElement('button'); cp.type = 'button'; cp.className = 'cr-btn cr-copy'; cp.textContent = '복사';
      cp.onclick = function () { copyText(code.textContent, cp); };
      hd.appendChild(lg); hd.appendChild(cp);
      pre.parentNode.insertBefore(box, pre); box.appendChild(hd); box.appendChild(pre);
    });
    root.querySelectorAll('a[href]').forEach(function (a) {
      var href = a.getAttribute('href') || '';
      if (/^work\//.test(href) && ctx.runId) { a.setAttribute('href', '/api/work/' + encodeURIComponent(ctx.runId) + '/' + href.slice(5).split('/').map(encodeURIComponent).join('/')); return; }
      if (!/^https?:\/\//i.test(href)) return;
      a.setAttribute('target', '_blank'); a.setAttribute('rel', 'noopener noreferrer');
      if (a.nextSibling && a.nextSibling.classList && a.nextSibling.classList.contains('cr-dom')) return;
      var chip = document.createElement('span'); chip.className = 'cr-dom';
      var dec = href; try { dec = decodeURI(href); } catch (e) { }
      var U = ctx.urls || {}, st = U[href] || U[dec] || U[href.replace(/[).,]+$/, '')] || U[dec.replace(/[).,]+$/, '')] || '';   // 5K — 한글 주소는 인코딩된 채 오고 검증 쪽 열쇠는 닫는 괄호 앞에서 끊긴다
      var mark = '';
      if (st) { var g = String(st).split('|')[0]; if (g === 'PASS' || g === '확인' || g === 'ok') { mark = '✓ '; chip.classList.add('cr-ok'); } else { mark = '⚠ '; chip.classList.add('cr-bad'); } chip.title = '기계 대조: ' + st + ' — 누르면 검증 행으로'; chip.onclick = function () { if (ctx.onVerify) ctx.onVerify(href); }; }
      chip.textContent = mark + (host(href) || '링크');
      a.parentNode.insertBefore(chip, a.nextSibling);
    });
  }

  function slug(i) { return 'cr-h-' + i; }

  function buildToc(main, wrap, topBox) {
    var hs = Array.prototype.slice.call(main.querySelectorAll('h2, h3'));
    if (hs.length < 4) return null;
    var nav = document.createElement('nav'); nav.className = 'cr-toc'; nav.setAttribute('aria-label', '목차');
    var lst = document.createElement('div'); lst.className = 'cr-tocl';
    hs.forEach(function (h, i) {
      if (!h.id) h.id = slug(i);
      [nav, lst].forEach(function (box) {
        var a = document.createElement('a'); a.href = '#' + h.id; a.textContent = h.textContent.replace(/^[▸▾]\s*/, '');
        if (h.tagName === 'H3') a.className = 'cr-h3';
        a.onclick = function (e) { e.preventDefault(); h.scrollIntoView({ behavior: 'smooth', block: 'start' }); };
        box.appendChild(a);
      });
    });
    wrap.appendChild(nav);
    var det = document.createElement('details'); det.className = 'cr-sec';
    det.innerHTML = '<summary>목차 (' + hs.length + ')</summary>';
    var inn = document.createElement('div'); inn.className = 'cr-in'; inn.appendChild(lst); det.appendChild(inn);
    topBox.appendChild(det);
    if ('IntersectionObserver' in window) {
      var links = nav.querySelectorAll('a');
      var io = new IntersectionObserver(function (es) {
        es.forEach(function (e) {
          if (e.isIntersecting) { var i = hs.indexOf(e.target); links.forEach(function (l, j) { l.classList.toggle('cr-on', j === i); }); }
        });
      }, { rootMargin: '0px 0px -70% 0px' });
      hs.forEach(function (h) { io.observe(h); });
    }
    return nav;
  }

  function secDetails(title, n, open) {
    var d = document.createElement('details'); d.className = 'cr-sec'; if (open) d.open = true;
    var s = document.createElement('summary'); s.textContent = title + ' (' + n + ')'; d.appendChild(s);
    var inn = document.createElement('div'); inn.className = 'cr-in'; d.appendChild(inn);
    return { box: d, inner: inn };
  }

  function stClass(v) { v = String(v || ''); return /PASS/.test(v) ? 'PASS' : /FAIL/.test(v) ? 'FAIL' : /WARN/.test(v) ? 'WARN' : 'PENDING'; }

  function headCard(v, opts) {
    var hs = v.head || {}; var a = hs.agree || {};
    var narrow = (opts.narrow != null) ? opts.narrow : (window.innerWidth || 1280) <= 480;   /* 5O(6-2 ③) — 좁은 폭: 머리 5칸을 첫 화면에 */
    var lim = narrow ? 1 : 3;
    var el = document.createElement('section'); el.className = 'cr-head'; el.setAttribute('aria-label', '결과 머리');
    var h = '';
    h += '<div class="cr-verdict"><span class="cr-pill ' + stClass(hs.verdict) + '">' + H(hs.verdict || '') + '</span><span>' + H((hs.verdict_line || '').replace(/^판정 \S+ · /, '')) + '</span></div>';
    h += '<h3 id="cr-sum">결론</h3><ul class="cr-concl">' + ((hs.conclusion || []).map(function (x, i) { return '<li' + (narrow && i >= 2 ? ' class="cr-hide"' : '') + ' data-ci="' + i + '"><span class="cr-clamp" title="누르면 펼침">' + H(x) + '</span></li>'; }).join('') || '<li>(종합 결론 없음)</li>') + '</ul>';
    if (hs.conclusion_src === 'first' && (hs.conclusion || []).length) h += '<div class="cr-agree" style="color:var(--cr-sub)">ⓘ 종합에 결론 절이 없어 첫 문단을 옮김</div>';
    h += '<h3>좌석 합의도</h3><div class="cr-agree">';
    if (a.kind === '토의') h += '쟁점 ' + H(a.issues) + ' · 합의 ' + H(a.agree) + ' · 갈림 ' + H(a.split) + (a.left ? ' · 남음 ' + H(a.left) : '');
    else if (a.kind === '반박') h += '좌석 간 이견 ' + H(a.issues) + ' · 검증으로 가려짐 ' + H(a.agree) + ' · 남은 갈림 ' + H(a.split) + (a.left ? ' · 근거 부족 ' + H(a.left) : '') + ' <span style="color:var(--cr-sub)">(검증 행 ' + H((a.counts || {}).verify_rows || 0) + '건은 따로)</span>';
    else h += '좌석 간 이견 ' + H(a.issues) + ' <span style="color:var(--cr-sub)">(옛 기록 — 종류 칸 없음)</span>';
    h += '</div>' + (narrow && (a.rows || []).length ? '<details class="cr-seatsd"><summary>좌석 한 줄 입장 (' + a.rows.length + ')</summary>' : '') + '<div class="cr-seats">' + (a.rows || []).map(function (r) {
      return '<div class="cr-seat"><b>' + H(r.label) + ' <span class="cr-pill ' + stClass(r.status) + '" style="font-size:11px">' + H(r.status) + '</span></b><span class="cr-clamp" title="누르면 펼침">' + H(r.line || '—') + '</span></div>';
    }).join('') + '</div>' + (narrow && (a.rows || []).length ? '</details>' : '');
    h += '<div class="cr-dw"><div>';
    h += '<h3>지금 정해야 할 것</h3>';
    h += (hs.decide || []).length ? '<ul class="cr-decide">' + hs.decide.map(function (x, i) { return '<li' + (i >= lim ? ' class="cr-hide"' : '') + '><span class="cr-clamp" title="누르면 펼침"><b>' + H(x.issue) + '</b>' + (x.positions ? ' — ' + H(x.positions) : '') + (x.state ? ' <span class="cr-chip">' + H(x.state) + '</span>' : '') + '</span></li>'; }).join('') + '</ul>' : '<div class="cr-agree">없음</div>';
    h += '</div><div>';
    h += '<h3>경고</h3>' + ((hs.warns || []).length ? '<ul class="cr-warns">' + hs.warns.map(function (w, i) { return '<li' + (i >= lim ? ' class="cr-hide"' : '') + '><span class="cr-clamp" title="누르면 펼침">' + H(w) + '</span></li>'; }).join('') + '</ul>' : '<div class="cr-agree">없음</div>');
    h += '</div></div>';
    h += '<button type="button" class="cr-btn cr-unclamp" title="말줄임(…)으로 줄인 머리 줄을 모두 펼친다">머리 전부 펼치기</button>';
    el.innerHTML = h;
    el.querySelectorAll('.cr-clamp').forEach(function (c) { c.addEventListener('click', function () { c.classList.toggle('cr-open'); }); });
    var ub = el.querySelector('.cr-unclamp');
    if (ub) ub.onclick = function () {
      var on = ub.textContent.indexOf('펼치기') >= 0;
      el.querySelectorAll('.cr-clamp').forEach(function (c) { c.classList.toggle('cr-open', on); });
      el.querySelectorAll('li.cr-hide').forEach(function (li) { if (on) li.classList.remove('cr-hide'); });
      el.querySelectorAll('.cr-morel').forEach(function (b) { if (on) b.remove(); });
      ub.textContent = on ? '머리 줄이기' : '머리 전부 펼치기';
    };
    el.querySelectorAll('ul').forEach(function (ul) {
      var hid = ul.querySelectorAll('li.cr-hide'); if (!hid.length) return;
      var b = document.createElement('button'); b.type = 'button'; b.className = 'cr-btn cr-morel'; b.textContent = '+' + hid.length + ' 더 보기';
      b.onclick = function () { hid.forEach(function (li) { li.classList.remove('cr-hide'); }); b.remove(); };
      ul.parentNode.insertBefore(b, ul.nextSibling);
    });
    if ((v.late || []).length && !(v.resynth || {}).run_id && opts.onResynth) {
      var sg = document.createElement('div'); sg.className = 'cr-agree cr-late'; sg.textContent = '↻ 제안 — 늦게 온 좌석 답 ' + v.late.length + '개가 종합에 빠져 있다. 다시 종합하면 반영된다(자동 실행은 값 칸 late_resynth · 기본 끔).';
      el.appendChild(sg);
      var b = document.createElement('button'); b.type = 'button'; b.className = 'cr-btn cr-pri cr-late';
      b.textContent = '늦은 답 반영해 다시 종합 (' + v.late.join(', ') + ')';
      b.onclick = function () { b.disabled = true; b.textContent = '다시 종합 시작 중…'; opts.onResynth(v.run_id, b); };
      el.appendChild(b);
    }
    return el;
  }

  function issueCard(s, v, opts) {
    var c = document.createElement('div'); c.className = 'cr-icard';
    var stt = (s.status && s.status !== '제기') ? s.status : (s.settled || '미정');
    c.innerHTML = '<div class="cr-chips"><span class="cr-chip">#' + H(s.n) + '</span><span class="cr-chip">' + H(s.seat) + ' 제기</span><span class="cr-chip">' + H(s.type) + ' · ' + H(s.severity) + '</span><span class="cr-chip cr-st">' + H(stt) + '</span></div>'
      + '<div>' + H(s.claim) + '</div>'
      + (s.settled_by && s.settled_by.length ? '<div style="font-size:13px;color:var(--cr-sub)">검증 결과: ' + H(s.settled_by.join(', ')) + '</div>' : '')
      + (s.why ? '<div style="font-size:13px;color:var(--cr-sub)">이유: ' + H(s.why) + '</div>' : '');
    if (opts.onResolve) {
      var r = document.createElement('div'); r.className = 'cr-res';
      var b = document.createElement('button'); b.type = 'button'; b.className = 'cr-btn'; b.textContent = '내 결정';
      b.onclick = function () {
        b.remove();
        var sel = document.createElement('select'); ['채택', '기각', '보류'].forEach(function (x) { var o = document.createElement('option'); o.textContent = x; sel.appendChild(o); });
        var why = document.createElement('input'); why.placeholder = '이유 (120자 이내)'; why.maxLength = 120;
        var ok = document.createElement('button'); ok.type = 'button'; ok.className = 'cr-btn cr-pri'; ok.textContent = '적기';
        ok.onclick = function () {
          ok.disabled = true;
          opts.onResolve(v.run_id, s.n, sel.value, why.value || '화면 판정', function (res) {
            if (res && !res.error) { c.querySelector('.cr-st').textContent = sel.value; r.innerHTML = '<span style="font-size:13px;color:var(--cr-ok)">적음 — ' + H(sel.value) + '</span>'; }
            else { ok.disabled = false; r.appendChild(document.createTextNode(' 실패: ' + ((res && res.error) || '알 수 없음'))); }
          });
        };
        r.appendChild(sel); r.appendChild(why); r.appendChild(ok);
      };
      r.appendChild(b); c.appendChild(r);
    }
    return c;
  }

  function apiResolve(rid, n, status, why, cb) {
    fetch('/api/resolve', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ run_id: rid, issues: [n], status: status, why: why, caller: { via: 'screen', window: '읽기 화면' } }) })
      .then(function (r) { return r.json(); }).then(cb, function () { cb({ error: '통신 실패' }); });
  }
  function apiResynth(rid, btn) {
    fetch('/api/resynth/' + encodeURIComponent(rid), { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' })
      .then(function (r) { return r.json(); }).then(function (d) {
        if (btn) btn.textContent = d.job ? '다시 종합 중 — 새 run ' + d.job + ' (지난 기록에서 열기)' : '실패: ' + (d.error || '');
      }, function () { if (btn) btn.textContent = '통신 실패'; });
  }

  /* 5O(6-2 ①) — 결론 줄마다 근거 바로가기: 줄에 적힌 좌석 이름 → 그 좌석 답 · V<n> → 검증대장 그 행 · 둘 다 없으면 검증대장에서 같은 낱말 행 */
  var SEATRE = [['Claude', /Claude|클로드/i], ['ChatGPT', /ChatGPT|Codex|GPT/i], ['Gemini', /Gemini|제미니/i], ['Perplexity', /Perplexity|퍼플렉시티/i]];
  function linkConcl(main, seatSec, vsec) {
    var lis = main.querySelectorAll('.cr-head .cr-concl li[data-ci]');
    lis.forEach(function (li) {
      var t = li.textContent || ''; var refs = [];
      SEATRE.forEach(function (s) { if (s[1].test(t)) refs.push(['seat', s[0]]); });
      (t.match(/V\d{1,3}/g) || []).slice(0, 3).forEach(function (x) { refs.push(['v', x]); });
      if (!refs.length) refs.push(['find', t]);
      var box = document.createElement('span'); box.className = 'cr-ev';
      refs.slice(0, 4).forEach(function (r) {
        var a = document.createElement('a'); a.href = '#'; a.className = 'cr-evl';
        a.textContent = r[0] === 'seat' ? r[1] + ' 답' : r[0] === 'v' ? '검증 ' + r[1] : '근거 찾기';
        a.title = r[0] === 'find' ? '검증대장·좌석 답에서 이 줄의 낱말이 가장 많이 겹치는 곳으로' : '근거 원문으로 이동';
        a.onclick = function (e) { e.preventDefault(); jumpEv(r, seatSec, vsec); };
        box.appendChild(a);
      });
      li.appendChild(box);
    });
  }
  function words(t) { return (String(t).match(/[가-힣A-Za-z0-9]{2,}/g) || []).filter(function (w) { return !/^(있다|한다|이다|없다|것이|수가|그리고|또는|에서|으로)$/.test(w); }); }
  function flash(n) { if (!n) return; n.scrollIntoView({ behavior: 'smooth', block: 'center' }); n.style.outline = '2px solid var(--cr-acc)'; setTimeout(function () { n.style.outline = ''; }, 2500); }
  function jumpEv(r, seatSec, vsec) {
    if (r[0] === 'seat') {
      seatSec.box.open = true; var hit = null;
      seatSec.inner.querySelectorAll('details.cr-seatd').forEach(function (d) { if (!hit && (d.querySelector('summary') || {}).textContent.indexOf(r[1]) === 0) hit = d; });
      if (hit) { hit.open = true; flash(hit); } else flash(seatSec.box);
      return;
    }
    vsec.box.open = true;
    var rows = vsec.inner.querySelectorAll('tr'); var best = null, bs = 0;
    if (r[0] === 'v') rows.forEach(function (tr) { if (!best && new RegExp('(^|\\s|\\|)' + r[1] + '(\\s|\\||$)').test(tr.textContent)) best = tr; });
    else { var ws = words(r[1]); rows.forEach(function (tr) { var s = 0, tx = tr.textContent; ws.forEach(function (w) { if (tx.indexOf(w) >= 0) s++; }); if (s > bs) { bs = s; best = tr; } }); if (bs < 2) best = null; }
    if (!best && r[0] === 'find') { seatSec.box.open = true; var ws2 = words(r[1]), bd = null, b2 = 0; seatSec.inner.querySelectorAll('details.cr-seatd').forEach(function (d) { var s = 0, tx = d.textContent; ws2.forEach(function (w) { if (tx.indexOf(w) >= 0) s++; }); if (s > b2) { b2 = s; bd = d; } }); if (bd) { bd.open = true; flash(bd); return; } }
    flash(best || vsec.box);
  }
  /* 5O(6-2 ②) — 이어 묻기: 같은 run 맥락(앞 질문·결론 요지)으로 새 run · 새 run 머리에 앞 run 링크 */
  function followBox(v, opts) {
    var d = document.createElement('details'); d.className = 'cr-sec cr-followbox';
    d.innerHTML = '<summary>이어 묻기 (새 run · 앞 run 링크)</summary>';
    var inn = document.createElement('div'); inn.className = 'cr-in';
    var ta = document.createElement('textarea'); ta.rows = 3; ta.style.width = '100%'; ta.placeholder = '이 결과에 이어 물을 것 — 앞 질문·결론 요지가 함께 간다';
    var b = document.createElement('button'); b.type = 'button'; b.className = 'cr-btn cr-pri'; b.textContent = '보내기';
    var st = document.createElement('span'); st.style.marginLeft = '8px'; st.style.fontSize = '13px';
    b.onclick = function () {
      if (!ta.value.trim()) { st.textContent = '물을 것을 적어 주세요'; return; }
      b.disabled = true; st.textContent = '보내는 중…';
      (opts.onFollow || apiFollow)(v.run_id, ta.value.trim(), function (res) {
        if (res && res.job) { st.innerHTML = '새 run <a href="/view/' + encodeURIComponent(res.job) + '">' + H(res.job) + '</a> 시작 — 끝나면 열림'; }
        else { b.disabled = false; st.textContent = '실패: ' + ((res && res.error) || '알 수 없음'); }
      });
    };
    inn.appendChild(ta); inn.appendChild(b); inn.appendChild(st); d.appendChild(inn);
    return d;
  }
  function apiFollow(rid, q, cb) {
    fetch('/api/followup/' + encodeURIComponent(rid), { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: q, caller: { via: 'screen', window: '읽기 화면' } }) })
      .then(function (r) { return r.json(); }).then(cb, function () { cb({ error: '통신 실패' }); });
  }

  function render(el, v, opts) {
    opts = opts || {};
    if (opts.onResolve === undefined) opts.onResolve = apiResolve;
    if (opts.onResynth === undefined) opts.onResynth = apiResynth;
    el.innerHTML = ''; el.classList.add('cr');
    var theme = LS.get('cr_theme', 'system'); if (theme !== 'system') el.setAttribute('data-theme', theme); else el.removeAttribute('data-theme');
    var fs = parseInt(LS.get('cr_fs', '16'), 10) || 16; el.style.setProperty('--cr-fs', fs + 'px');
    var rid = v.run_id;
    var bar = document.createElement('div'); bar.className = 'cr-bar';
    var mk = function (label, fn, title) { var b = document.createElement('button'); b.type = 'button'; b.className = 'cr-btn'; b.textContent = label; if (title) b.title = title; b.onclick = fn; bar.appendChild(b); return b; };
    var cpb = mk('복사(마크다운)', function () { fetch('/api/export/' + encodeURIComponent(rid) + '?fmt=md').then(function (r) { return r.text(); }).then(function (t) { copyText(t, cpb); }); }, '결과 머리 + 종합 전문 + 이견 + 부록');
    var lk = function (label, fmt) { var a = document.createElement('a'); a.className = 'cr-btn'; a.textContent = label; a.href = '/api/export/' + encodeURIComponent(rid) + '?fmt=' + fmt; a.setAttribute('download', ''); bar.appendChild(a); };
    lk('내보내기 .md', 'md'); lk('.txt', 'txt');
    mk('인쇄·PDF', function () { el.querySelectorAll('details').forEach(function (d) { d.open = true; }); window.print(); });
    var sp = document.createElement('span'); sp.className = 'cr-sp'; bar.appendChild(sp);
    mk('A−', function () { fs = Math.max(14, fs - 1); el.style.setProperty('--cr-fs', fs + 'px'); LS.set('cr_fs', String(fs)); }, '글자 작게');
    mk('A+', function () { fs = Math.min(22, fs + 1); el.style.setProperty('--cr-fs', fs + 'px'); LS.set('cr_fs', String(fs)); }, '글자 크게');
    var tb = mk(theme === 'dark' ? '어둡게' : theme === 'light' ? '밝게' : '시스템', function () {
      theme = theme === 'system' ? 'light' : theme === 'light' ? 'dark' : 'system'; LS.set('cr_theme', theme);
      if (theme === 'system') el.removeAttribute('data-theme'); else el.setAttribute('data-theme', theme);
      tb.textContent = theme === 'dark' ? '어둡게' : theme === 'light' ? '밝게' : '시스템';
    }, '밝은·어두운 화면(시스템 따라감 → 밝게 → 어둡게)');
    if (opts.extraButtons) opts.extraButtons(bar);
    el.appendChild(bar);
    if (v.review && window.CouncilReview) {
      window.CouncilReview.render(el, v.review);
      return;
    }

    var wrap = document.createElement('div'); wrap.className = 'cr-wrap';
    var main = document.createElement('div'); main.className = 'cr-main';
    var tocTop = document.createElement('div'); tocTop.className = 'cr-toc-top';
    var narrowNow = (window.innerWidth || 1280) <= 480;
    if (!narrowNow) main.appendChild(tocTop);
    if (v.follow_of) { var fo = document.createElement('div'); fo.className = 'cr-agree cr-follow'; fo.innerHTML = '↳ 이어 물은 질의 — 앞 run <a href="/view/' + encodeURIComponent(v.follow_of) + '">' + H(v.follow_of) + '</a>'; main.appendChild(fo); }
    main.appendChild(headCard(v, opts));
    if (narrowNow) main.appendChild(tocTop);                 /* 5O(6-2 ③) — 좁은 폭은 목차를 머리 뒤로(머리 5칸이 첫 화면에) */
    if (opts.onFollow !== false) main.appendChild(followBox(v, opts));
    var art = document.createElement('article'); art.className = 'cr-body';
    art.innerHTML = md(v.body_md || '(종합보고서 없음 — 생략·중지·M1)');
    main.appendChild(art);

    var ctx = { runId: rid, urls: v.url_states || {} };
    var vsec = null;
    ctx.onVerify = function (href) {
      if (!vsec) return; vsec.box.open = true;
      var hit = null; vsec.inner.querySelectorAll('tr').forEach(function (tr) { if (!hit && tr.textContent.indexOf(href.slice(0, 60)) >= 0) hit = tr; });
      (hit || vsec.box).scrollIntoView({ behavior: 'smooth', block: 'center' });
      if (hit) { hit.style.outline = '2px solid var(--cr-acc)'; setTimeout(function () { hit.style.outline = ''; }, 2500); }
    };

    var seats = v.seats || [];
    var s1 = secDetails('좌석별 답', seats.length);
    seats.forEach(function (s) {
      var d = document.createElement('details'); d.className = 'cr-seatd';
      d.innerHTML = '<summary>' + H(s.label) + ' <span class="cr-pill ' + stClass(s.status) + '" style="font-size:11px">' + H(s.status || '') + '</span> <span style="color:var(--cr-sub);font-weight:400">' + H(Math.round(s.sec || 0)) + '초</span></summary>';
      var b = document.createElement('div'); b.innerHTML = md(s.md || ''); d.appendChild(b);
      d.addEventListener('toggle', function () { if (d.open && !b.dataset.e) { b.dataset.e = '1'; enhance(b, ctx); } });
      s1.inner.appendChild(d);
    });
    main.appendChild(s1.box);

    var vrows = (v.verify_md || '').split('\n').filter(function (l) { return /^\|\s*V\d+/.test(l); }).length;
    vsec = secDetails('검증대장', vrows);
    vsec.inner.innerHTML = md(v.verify_md || '(없음)');
    main.appendChild(vsec.box);

    var ds = v.disputes || []; var vr = v.verify_rows || [];
    var s3 = secDetails('이견', ds.length);
    var dc = v.dispute_counts;
    if (dc) { var p = document.createElement('div'); p.style.fontSize = '13px'; p.style.color = 'var(--cr-sub)'; p.textContent = '좌석 간 이견 ' + dc.n + ' — 검증으로 가려짐 ' + dc['가려짐'] + ' · 근거 부족 ' + dc['근거부족'] + ' · 채택 ' + dc['채택'] + ' · 기각 ' + dc['기각'] + ' · 미정 ' + dc['미정']; s3.inner.appendChild(p); }
    var dn = (v.head || {}).decide || [];
    if (dn.length) { var dh = document.createElement('h4'); dh.textContent = '지금 정해야 할 것'; s3.inner.appendChild(dh); var ul = document.createElement('ul'); dn.forEach(function (x) { var li = document.createElement('li'); li.textContent = x.issue + (x.positions ? ' — ' + x.positions : ''); ul.appendChild(li); }); s3.inner.appendChild(ul); }
    var h4 = document.createElement('h4'); h4.textContent = '좌석 간 이견 (' + ds.length + ')'; s3.inner.appendChild(h4);
    if (!ds.length) s3.inner.appendChild(document.createTextNode('없음'));
    ds.forEach(function (s) { s3.inner.appendChild(issueCard(s, v, opts)); });
    var h5 = document.createElement('h4'); h5.textContent = '검증대장 행 (' + vr.length + ') — 좌석 간 이견이 아니라 검증 결과'; s3.inner.appendChild(h5);
    if (vr.length) {
      var t = '| # | 출처 | 판정 | 내용 |\n|---|---|---|---|\n' + vr.map(function (s) { return '| ' + s.n + ' | ' + s.seat + ' | ' + s.verdict + ' | ' + String(s.claim || '').replace(/\|/g, '/').replace(/\n/g, ' ') + ' |'; }).join('\n');
      var tw = document.createElement('div'); tw.innerHTML = md(t); s3.inner.appendChild(tw);
    } else s3.inner.appendChild(document.createTextNode('없음'));
    main.appendChild(s3.box);

    var wf = v.work || [];
    var s4 = secDetails('작업 파일', wf.length);
    s4.inner.innerHTML = wf.length ? '<ul>' + wf.map(function (f) { return '<li>' + (f.rel ? '<a href="' + H(f.rel) + '">' + H(f.name) + '</a>' : H(f.name)) + ' <span style="color:var(--cr-sub)">(' + H((f.size || 0).toLocaleString()) + ' bytes' + (f.note ? ' · ' + H(f.note) : '') + ')</span></li>'; }).join('') + '</ul>' : '없음';
    main.appendChild(s4.box);

    wrap.appendChild(main);
    el.appendChild(wrap);
    enhance(art, ctx); enhance(vsec.inner, ctx); enhance(s3.inner, ctx); enhance(s4.inner, ctx);
    linkConcl(main, s1, vsec);                                /* 5O(6-2 ①) — 결론 줄 → 근거(좌석 답 · 검증대장 행) */
    buildToc(main, wrap, tocTop);
    if (!el.dataset.crPrint) {
      el.dataset.crPrint = '1';
      window.addEventListener('beforeprint', function () { el.querySelectorAll('details').forEach(function (d) { d.open = true; }); el.querySelectorAll('.cr-seatd > div').forEach(function (b) { if (!b.dataset.e) { b.dataset.e = '1'; enhance(b, ctx); } }); });
    }
    return el;
  }

  function load(el, rid, opts) {
    el.textContent = '불러오는 중…';
    return fetch('/api/view/' + encodeURIComponent(rid)).then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (x) { if (!x.ok) { el.textContent = '읽지 못함 — ' + (x.d.error || ''); return null; } render(el, x.d, opts); return x.d; },
        function () { el.textContent = '통신 실패'; return null; });
  }

  /* 진행 띠 — 좌석 답 → 검증대장 → 반박·토의 → 종합(단계별 초는 이 화면이 본 시각 · 좌석 상태 칩) */
  var STG = [['answer', '좌석 답'], ['verify', '검증대장'], ['rebut', '반박·토의'], ['report', '종합']];
  var PH = { answer: 0, collect: 0, extract: 0, verify: 1, rebut: 2, moderator: 2, debate: 2, report: 3, done: 4 };
  function progress(el, j, labels) {
    if (!el || !j) return;
    var t = el._crT || (el._crT = { id: j.id, at: {} });
    if (t.id !== j.id) { t = el._crT = { id: j.id, at: {} }; }
    var idx = PH[j.phase] != null ? PH[j.phase] : 0; if (j.done) idx = 4;
    var now = Date.now() / 1000;
    for (var i = 0; i <= Math.min(idx, 4); i++) if (t.at[i] == null) t.at[i] = now;
    var h = '';
    STG.forEach(function (s, i) {
      var cls = i < idx ? 'cr-done' : i === idx ? 'cr-now' : '';
      var sec = '';
      if (t.at[i] != null) { var end = t.at[i + 1] != null ? t.at[i + 1] : now; sec = ' ' + Math.max(0, Math.round(end - t.at[i])) + '초'; }
      h += (i ? '<span class="cr-arrow">→</span>' : '') + '<span class="cr-stg ' + cls + '">' + H(s[1]) + H(i <= idx ? sec : '') + '</span>';
    });
    var res = j.results || {};
    h += '<div class="cr-seatst">' + Object.keys(res).map(function (k) {
      var r = res[k] || {}; var nm = (labels && labels[k]) || k;
      var st = r.status === 'running' ? '진행' : r.status === 'done' ? '끝' : r.status === 'partial' ? '부분' : r.status === 'error' ? '실패' : (r.status || '');
      return '<span class="cr-chip">' + H(nm) + ' ' + H(st) + (r.sec ? ' · ' + H(Math.round(r.sec)) + '초' : '') + '</span>';
    }).join('') + '</div>';
    el.classList.add('cr'); el.innerHTML = '<div class="cr-prog" role="status" aria-label="진행">' + h + '</div>';
  }

  window.CR = { md: md, render: render, load: load, enhance: enhance, progress: progress, esc: H, copy: copyText, version: '5O-1' };
})();
