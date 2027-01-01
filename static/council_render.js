/* 회차 5K — 합의부 결과 그리기 부품(전역 이름 하나: CR).
   앱 화면의 읽기 보기 · 지난 기록 뷰어 · 독립 화면 /view/<run> · 실록 대시보드가 같은 함수로 그린다.
   의존(같은 서버 /static/vendor — 외부 CDN 0): marked 12.0.2 · DOMPurify 3.5.1 · highlight.js 11.12.0.
   화면 = 제목 → 탭(종합 답변 · 논의 그림 · 좌석별 답 · 이견 · 근거 · 검증 기록 · 작업 파일) → 이어 묻기. 밝기·글꼴·크기는 보기 메뉴에서 바꾸고 브라우저에 기억한다.
   ★좌석 답·종합 글은 마크다운 → HTML 뒤 DOMPurify 로 거른다(스크립트·이벤트 속성 실행 0). 거르개가 없으면 글자 그대로(태그 0). */
(function () {
  'use strict';
  if (window.CR) return;
  var BASE = /^\/council(\/|$)/.test(location.pathname) ? '/council' : '';      // 대시보드가 /council/ 아래로 중계할 때의 앞 경로
  var H = function (s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  };
  var LS = {
    get: function (k, d) { try { var v = localStorage.getItem(k); return v == null ? d : v; } catch (e) { return d; } },
    set: function (k, v) { try { localStorage.setItem(k, v); } catch (e) { /* 저장 불가 — 화면은 그대로 */ } }
  };

  /* 글 속 [주소, 쪽·절] 과 [같은 PDF, 쪽·절] 을 출처 링크로 바꾼다. 코드 묶음 안은 그대로 둔다. */
  function cite(src) {
    var last = '', lab = function (t) { return String(t).replace(/[\[\]]/g, '').replace(/([*_`])/g, '\\$1'); };
    return src.split(/(```[\s\S]*?(?:```|$))/).map(function (part, i) {
      if (i % 2) return part;
      return part.replace(/\[(https?:\/\/[^\s,\]()]+),\s*([^\]\n]+)\](?!\()|\[(같은 [^,\]\n]+),\s*([^\]\n]+)\](?!\()/g, function (m, u, loc, same, loc2) {
        if (u) { last = u; return '[' + lab(site(u) + ' ' + loc) + '](' + u + ' "cr:src")'; }
        return last ? '[' + lab(same + ' ' + loc2) + '](' + last + ' "cr:src")' : m;
      });
    }).join('');
  }
  function md(t) {
    var src = String(t == null ? '' : t);
    if (!window.DOMPurify) return '<pre style="white-space:pre-wrap">' + H(src) + '</pre>';
    var h;
    try { h = window.marked ? window.marked.parse(cite(src)) : '<pre style="white-space:pre-wrap">' + H(src) + '</pre>'; }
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


  var SITE = { 'aclanthology.org': 'ACL Anthology', 'doi.org': 'DOI', 'arxiv.org': 'arXiv', 'ar5iv.labs.arxiv.org': 'arXiv', 'api.crossref.org': 'Crossref', 'law.go.kr': '국가법령정보센터', 'glaw.scourt.go.kr': '대법원 종합법률정보', 'casenote.kr': 'CaseNote', 'kci.go.kr': 'KCI', 'riss.kr': 'RISS', 'github.com': 'GitHub' };
  function site(u) { var h = host(u); return SITE[h] || h || '링크'; }
  function safe(u) { return /^https?:\/\//i.test(u || '') ? u : ''; }
  function dur(s) { s = Math.round(+s || 0); var h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60); return (h ? h + '시간 ' : '') + (m ? m + '분 ' : '') + (s % 60 || !(h || m) ? s % 60 + '초' : ''); }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function btn(cls, text, fn) { var b = el('button', cls, text); b.type = 'button'; if (fn) b.onclick = fn; return b; }
  function srcLink(u, t) { return safe(u) ? '<a class="cr-src" target="_blank" rel="noopener noreferrer" href="' + H(u) + '">' + H(t || site(u)) + '</a>' : ''; }

  /* 보기: 답변 글꼴 · 크기 · 밝기. <html> 에 걸어 질문 화면과 결과 화면이 함께 바뀐다. */
  var R = document.documentElement;
  function prefs() {
    var t = LS.get('cr_theme', 'system'), z = parseInt(LS.get('cr_fs', '17'), 10) || 17;
    if (t === 'light' || t === 'dark') R.setAttribute('data-theme', t); else R.removeAttribute('data-theme');
    if (LS.get('cr_face', 'sans') === 'serif') R.setAttribute('data-face', 'serif'); else R.removeAttribute('data-face');
    R.style.setProperty('--fs', Math.max(14, Math.min(24, z)) + 'px');
  }
  prefs();
  var popN = 0;
  function pop(label, box) {
    var w = el('div', 'pop'), b = btn('tb', label), id = 'cr-pop-' + (++popN);
    box.classList.add('box'); box.id = id; box.hidden = true; b.setAttribute('aria-expanded', 'false'); b.setAttribute('aria-controls', id);
    var set = function (on) { box.hidden = !on; b.setAttribute('aria-expanded', String(on)); };
    b.onclick = function () { var on = box.hidden; closePops(); set(on); };
    w._close = function () { set(false); };
    w.appendChild(b); w.appendChild(box); return w;
  }
  function closePops() { document.querySelectorAll('.pop').forEach(function (p) { if (p._close) p._close(); }); }
  document.addEventListener('click', function (e) { if (!(e.target.closest && e.target.closest('.pop'))) closePops(); });
  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Escape') return;
    var b = document.querySelector('.pop>.tb[aria-expanded=true]'); if (b) { closePops(); b.focus(); e.stopPropagation(); }
  }, true);
  function viewMenu() {
    var box = el('div');
    [['답변 글꼴', 'cr_face', 'sans', [['sans', '고딕'], ['serif', '명조']]],
     ['글자 크기', 'cr_fs', '17', [['16', '작게'], ['17', '보통'], ['19', '크게'], ['21', '더 크게']]],
     ['밝기', 'cr_theme', 'system', [['system', '기기'], ['light', '밝게'], ['dark', '어둡게']]]].forEach(function (g) {
      var d = el('div'), s = el('div', 'seg'); d.appendChild(el('p', '', g[0])); s.setAttribute('role', 'group'); s.setAttribute('aria-label', g[0]);
      g[3].forEach(function (o) {
        var b = btn('', o[1], function () { LS.set(g[1], o[0]); prefs(); mark(); }); b._v = o[0]; if (g[3].length > 3) b.style.padding = '0 4px'; s.appendChild(b);
      });
      var mark = function () { var c = LS.get(g[1], g[2]); [].forEach.call(s.children, function (b) { b.setAttribute('aria-pressed', String(b._v === c)); }); };
      mark(); d.appendChild(s); box.appendChild(d);
    });
    return pop('보기', box);
  }

  /* 표·코드·링크 손질(이미 거른 DOM 위에서만) */
  var GRADE = [[/^VERIFIED/, 'ok', '맞음'], [/^PARTIAL/, 'mid', '일부만 확인'], [/^확인\s*불가/, 'acc', '확인 못 함'], [/^REJECTED/, 'bad', '틀림'], [/^PASS$/, 'ok', '통과'], [/^WARN$/, 'mid', '주의'], [/^FAIL$/, 'bad', '실패'], [/^PENDING$/, 'acc', '확인 필요']];
  function enhance(root, ctx) {
    ctx = ctx || {};
    root.querySelectorAll('table').forEach(function (tb) {
      if (tb.parentNode && tb.parentNode.classList && tb.parentNode.classList.contains('cr-tw')) return;
      var w = el('div', 'cr-tw'); tb.parentNode.insertBefore(w, tb); w.appendChild(tb);
      var ths = [].slice.call(tb.querySelectorAll('thead th')), rows = [].slice.call(tb.querySelectorAll('tbody tr'));
      var names = ths.map(function (t) { return t.textContent.trim(); });
      w.tabIndex = 0; w.setAttribute('role', 'region'); w.setAttribute('aria-label', '표: ' + names.join(', '));
      if (ths.length >= 5) w.classList.add('cr-wide');
      for (var c = 0; c < ths.length; c++) {
        var tot = 0, num = 0, len = 0;
        rows.forEach(function (r) { var td = r.children[c]; if (!td) return; td.setAttribute('data-l', names[c]); var s = td.textContent.trim(); if (!s || s === '—' || s === '-') return; tot++; len += s.length; if (NUM_RE.test(s)) num++; });
        if (tot && num / tot >= 0.6) { rows.forEach(function (r) { if (r.children[c]) r.children[c].classList.add('cr-num'); }); ths[c].classList.add('cr-num'); }
        if (tot && len / tot > 90) rows.forEach(function (r) { if (r.children[c]) r.children[c].classList.add('cr-long'); });
      }
      rows.forEach(function (r) {
        [].forEach.call(r.children, function (td) {
          var n = td.firstChild; if (!n || n.nodeType !== 3) return;
          GRADE.some(function (g) { var m = g[0].exec(n.nodeValue.trim()); if (!m) return false; var b = el('span', 'bd ' + g[1], g[2]); b.title = m[0]; n.nodeValue = n.nodeValue.replace(m[0], ' '); td.insertBefore(b, n); return true; });
        });
      });
      if (rows.length > 20) {
        rows.slice(20).forEach(function (r) { r.classList.add('cr-hide'); });
        var b = btn('tb cr-more', '나머지 ' + (rows.length - 20) + '행 보기', function () { rows.forEach(function (r) { r.classList.remove('cr-hide'); }); b.remove(); });
        w.parentNode.insertBefore(b, w.nextSibling);
      }
    });
    root.querySelectorAll('pre > code').forEach(function (code) {
      var pre = code.parentNode;
      if (pre.parentNode && pre.parentNode.classList && pre.parentNode.classList.contains('cr-code')) return;
      var m = /language-([\w+#-]+)/.exec(code.className || ''); var lang = m ? m[1] : '';
      if (window.hljs) { try { if (lang && window.hljs.getLanguage(lang)) window.hljs.highlightElement(code); else if (!lang) { var r = window.hljs.highlightAuto(code.textContent); code.innerHTML = r.value; code.classList.add('hljs'); lang = r.language || ''; } } catch (e) { /* 강조 실패 — 글자 그대로 */ } }
      var box = el('div', 'cr-code'), hd = el('div', 'cr-codeh'), cp = btn('tb cr-copy', '복사', function () { copyText(code.textContent, cp); });
      hd.appendChild(el('span', '', lang || '코드')); hd.appendChild(cp);
      pre.parentNode.insertBefore(box, pre); box.appendChild(hd); box.appendChild(pre);
    });
    root.querySelectorAll('a[href]').forEach(function (a) {
      var href = a.getAttribute('href') || '';
      if (a._cr) return; a._cr = 1;
      if (/^work\//.test(href) && ctx.runId) { a.setAttribute('href', '/api/work/' + encodeURIComponent(ctx.runId) + '/' + href.slice(5).split('/').map(encodeURIComponent).join('/')); return; }
      if (!/^https?:\/\//i.test(href)) return;
      a.setAttribute('target', '_blank'); a.setAttribute('rel', 'noopener noreferrer');
      var t = a.textContent.trim(), dec = href; try { dec = decodeURI(href); } catch (e) { /* 그대로 */ }
      if (a.title === 'cr:src') { a.removeAttribute('title'); a.classList.add('cr-src'); }
      else if (/^https?:\/\//i.test(t)) { a.textContent = site(href); a.classList.add('cr-src'); }
      if (!a.title) a.title = dec;
      var U = ctx.urls || {}, st = U[href] || U[dec] || U[href.replace(/[).,]+$/, '')] || U[dec.replace(/[).,]+$/, '')] || '';   // 5K — 한글 주소는 인코딩된 채 오고 검증 쪽 열쇠는 닫는 괄호 앞에서 끊긴다
      if (!st || !ctx.onVerify) return;
      var g = String(st).split('|')[0], ok = g === 'PASS' || g === '확인' || g === 'ok';
      var k = btn('cr-ck' + (ok ? '' : ' cr-bad'), ok ? '✓' : '!', function () { ctx.onVerify(href); });
      k.title = (ok ? '기계가 이 출처를 확인했습니다.' : '기계가 이 출처를 확인하지 못했습니다.') + ' 누르면 검증 기록으로 갑니다.'; k.setAttribute('aria-label', k.title);
      a.parentNode.insertBefore(k, a.nextSibling);
    });
  }

  function verdictWord(v) { v = String(v || ''); return /PASS/.test(v) ? null : /FAIL/.test(v) ? ['bad', '실패'] : /WARN/.test(v) ? ['mid', '주의해서 볼 것'] : ['acc', '판정 못 함']; }
  function badge(x) { return x ? '<span class="bd ' + x[0] + '">' + H(x[1]) + '</span>' : ''; }
  function when(s) { var m = /^(\d{4})-(\d\d)-(\d\d) (\d\d:\d\d)$/.exec(s || ''); return m ? ((+m[1] !== new Date().getFullYear() ? +m[1] + '년 ' : '') + +m[2] + '월 ' + +m[3] + '일 ' + m[4]) : ''; }
  function metaLine(v) {
    var u = v.ui || {}, a = [[u.kind_ko, u.level_ko].filter(Boolean).join(', '), [when(u.started), u.sec ? dur(u.sec) : ''].filter(Boolean).join(', ')];
    var s = (v.seats || []).filter(function (x) { return !x.late; }), ok = s.filter(function (x) { return !/FAIL/.test(x.status || ''); }).length;
    if (s.length) a.push(ok === s.length ? '좌석 ' + ok + '개가 모두 답했습니다' : '좌석 ' + s.length + '개 가운데 ' + ok + '개가 답했습니다');
    return a.filter(Boolean).join('. ') + '.';
  }

  function apiResolve(rid, n, status, why, cb) {
    fetch('/api/resolve', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ run_id: rid, issues: [n], status: status, why: why, caller: { via: 'screen', window: '읽기 화면' } }) })
      .then(function (r) { return r.json(); }).then(cb, function () { cb({ error: '통신 실패' }); });
  }
  function apiResynth(rid, btn) {
    fetch('/api/resynth/' + encodeURIComponent(rid), { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' })
      .then(function (r) { return r.json(); }).then(function (d) {
        if (d.job) { var a = el('a', '', '다시 종합한 결과 보기'); a.href = BASE + '/view/' + encodeURIComponent(d.job); btn.replaceWith(a); }
        else { btn.disabled = false; btn.textContent = '다시 종합하지 못했습니다: ' + (d.error || '알 수 없음'); }
      }, function () { btn.disabled = false; btn.textContent = '서버에 닿지 않습니다. 다시 누르기'; });
  }
  function apiFollow(rid, q, cb) {
    fetch('/api/followup/' + encodeURIComponent(rid), { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: q, caller: { via: 'screen', window: '읽기 화면' } }) })
      .then(function (r) { return r.json(); }).then(cb, function () { cb({ error: '통신 실패' }); });
  }

  /* 이견 한 건. 「내 결정」(채택·기각·보류)은 이견 대장에 적힌다. */
  function issueCard(s, v, opts, pt, must) {
    var raw = String(s.claim || '').replace(/^\[[^\]]*→[^\]]*\]\s*/, '').trim(), i = raw.indexOf(' — '), a = i > 0 ? raw.slice(0, i) : raw, b = i > 0 ? raw.slice(i + 3) : '';
    var to = (s.target || {})['위치'] || '', st = (s.status && s.status !== '제기') ? s.status : (s.settled && s.settled !== '미정' ? s.settled : ''), ok = pt && pt.ok;
    var c = el('li'); c.id = 'cr-d-' + s.n;
    c.innerHTML = '<p class="cr-mt"><b>' + H(SEAT[s.seat] || s.seat) + '</b><span>' + (to && SEATL[to] ? (ok ? '확인' : '지적') + ', ' + H(to) + '의 답' : H(s.type || '')) + '</span>'
      + (!ok && s.severity === '상' ? '<span class="bd acc">중요</span>' : '') + (must ? '<span class="bd mid">정해 주실 것</span>' : '') + '<span class="bd ok cr-st"' + (st ? '' : ' hidden') + '>' + H(st) + '</span></p>'
      + '<p class="cr-cl">' + H(a) + '</p>' + (b ? '<p class="cr-wy">' + H(b) + '</p>' : '')
      + (s.settled_by && s.settled_by.length ? '<p class="cr-mt">검증 결과: ' + H(s.settled_by.join(', ')) + '</p>' : '') + (s.why ? '<p class="cr-mt">이유: ' + H(s.why) + '</p>' : '')
      + (safe((s.evidence || {}).url) ? '<p class="cr-mt">' + srcLink(s.evidence.url) + '</p>' : '');
    if (opts.onResolve && !ok) {
      var r = el('div', 'cr-res'), open = btn('tb', '내 결정 적기', function () {
        open.remove();
        var sel = el('select'), why = el('input'), go = btn('ghost', '적기'); sel.setAttribute('aria-label', '내 결정');
        ['채택', '기각', '보류'].forEach(function (x) { sel.appendChild(el('option', '', x)); });
        why.placeholder = '이유 (120자까지)'; why.maxLength = 120; why.setAttribute('aria-label', '이유');
        go.onclick = function () {
          go.disabled = true;
          opts.onResolve(v.run_id, s.n, sel.value, why.value || '화면 판정', function (res) {
            if (res && !res.error) { var k = c.querySelector('.cr-st'); k.hidden = false; k.textContent = sel.value; r.textContent = '「' + sel.value + '」로 적었습니다.'; }
            else { go.disabled = false; var e = r.querySelector('.cr-err') || r.appendChild(el('span', 'cr-err')); e.textContent = '적지 못했습니다: ' + ((res && res.error) || '알 수 없음'); }
          });
        };
        r.appendChild(sel); r.appendChild(why); r.appendChild(go); sel.focus();
      });
      r.appendChild(open); c.appendChild(r);
    }
    return c;
  }
  var SEAT = { claude: 'Claude', codex: 'ChatGPT', gemini: 'Gemini', pplx: 'Perplexity' }, SEATL = { Claude: 1, ChatGPT: 1, Gemini: 1, Perplexity: 1 };

  /* 결론 줄마다 근거로 가는 단추. 같은 이름의 절 → 적힌 좌석의 답 → 검증대장의 V번호 → 같은 낱말이 많은 검증 행 차례로 찾는다. */
  var SEATRE = [['Claude', /Claude|클로드/i], ['ChatGPT', /ChatGPT|Codex|GPT/i], ['Gemini', /Gemini|제미니/i], ['Perplexity', /Perplexity|퍼플렉시티/i]];
  function linkConcl(art, go) {
    var hs = [].slice.call(art.querySelectorAll('h2,h3')), h = hs.filter(function (x) { return /결론|권고|주문/.test(x.textContent); })[0]; if (!h) return;
    for (var n = h.nextElementSibling; n && !/^H[12]$/.test(n.tagName); n = n.nextElementSibling) {
      if (!/^[OU]L$/.test(n.tagName)) continue;
      [].forEach.call(n.children, function (li) {
        if (li.querySelector('a[href]')) return;
        var t = li.textContent || '', b = li.querySelector('strong'), name = b ? b.textContent.trim().replace(/[:：]$/, '') : '', refs = [];
        var sec = name.length > 3 && hs.filter(function (x) { return x.tagName === 'H3' && x.textContent.trim().slice(-name.length) === name; })[0];
        if (sec) refs.push(['근거 ' + ((/^[\d.]+/.exec(sec.textContent.trim()) || [''])[0]), function () { sec.scrollIntoView(); }]);
        else {
          SEATRE.forEach(function (s) { if (s[1].test(t)) refs.push([s[0] + '의 답', function () { go.seat(s[0]); }]); });
          (t.match(/V\d{1,3}/g) || []).slice(0, 3).forEach(function (x) { refs.push(['검증 ' + x, function () { go.verify(new RegExp('(^|\\s)' + x + '(\\s|$)')); }]); });
          if (!refs.length && go.hasVerify) refs.push(['근거', function () { go.words(t); }]);
        }
        var box = el('span', 'cr-ev');
        refs.slice(0, 4).forEach(function (r) { var a = el('a', 'cr-src', r[0]); a.href = '#'; a._cr = 1; a.onclick = function (e) { e.preventDefault(); r[1](); }; box.appendChild(document.createTextNode(' ')); box.appendChild(a); });
        (li.lastElementChild && li.lastElementChild.tagName === 'P' ? li.lastElementChild : li).appendChild(box);
      });
    }
  }
  function words(t) { return (String(t).match(/[가-힣A-Za-z0-9]{2,}/g) || []).filter(function (w) { return !/^(있다|한다|이다|없다|것이|수가|그리고|또는|에서|으로)$/.test(w); }); }
  function flash(n) { if (!n) return; n.scrollIntoView({ block: 'center' }); n.style.outline = '2px solid var(--acc)'; setTimeout(function () { n.style.outline = ''; }, 2500); }

  /* 이어 묻기: 이 run 의 앞 질문과 결론 요지를 데리고 새 run 을 연다. */
  function followBox(v, opts) {
    var d = el('div', 'cr-dock'), st = el('p'), f = el('form', 'comp'), ta = el('textarea'), b = btn('go', '보내기'); b.type = 'submit';
    st.hidden = true; st.setAttribute('role', 'status'); ta.rows = 1; ta.placeholder = '이 답에 이어서 물어보세요'; ta.setAttribute('aria-label', '이어서 묻기');
    var fit = function () { ta.style.height = '27px'; ta.style.height = Math.min(160, Math.max(27, ta.scrollHeight)) + 'px'; };
    ta.oninput = fit; ta.onkeydown = function (e) { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); f.requestSubmit(); } };
    f.onsubmit = function (e) {
      e.preventDefault(); var q = ta.value.trim(); if (!q || b.disabled) { ta.focus(); return; }
      b.disabled = true; st.hidden = false; st.textContent = '보내는 중입니다.';
      (opts.onFollow || apiFollow)(v.run_id, q, function (res) {
        b.disabled = false;
        if (res && res.job) { ta.value = ''; fit(); st.innerHTML = '새 질문을 시작했습니다. <a href="' + BASE + '/view/' + encodeURIComponent(res.job) + '">진행 보기</a>'; }
        else st.textContent = '보내지 못했습니다: ' + ((res && res.error) || '알 수 없음');
      });
    };
    f.appendChild(ta); f.appendChild(b); d.appendChild(st); d.appendChild(f);
    return d;
  }

  /* 알아 둘 점: 확인 못 한 항목은 한 문장으로 바로, 나머지 안내와 경고는 접어 둔다. */
  function noteBox(v, art, opts) {
    var hs = v.head || {}, ws = (hs.warns || []).slice(), a = hs.agree || {}, box = el('div', 'cr-note'), un = null;
    ws = ws.filter(function (w) { var m = /미확인 (\d+)건 — 결과 「미확인」 절/.exec(w); if (m) un = +m[1]; return !m; });
    if (un) {
      var r = el('div'); r.appendChild(el('span', '', '원문으로 확인하지 못한 항목이 ' + un + '건 있습니다.'));
      var h = [].filter.call(art.querySelectorAll('h2,h3'), function (x) { return /미확인/.test(x.textContent); })[0];
      if (h) r.appendChild(btn('cr-ln', '목록 보기', function () { h.scrollIntoView(); }));
      box.appendChild(r);
    }
    var dec = (hs.decide || []).filter(function (x) { return x.src !== '이견'; });
    if (dec.length) {
      var d = el('details'); d.open = true; d.appendChild(el('summary', '', '정해 주실 것 ' + dec.length + '건')); var ul = el('ul');
      dec.forEach(function (x) { ul.appendChild(el('li', '', x.issue + (x.positions ? ' — ' + x.positions : ''))); }); d.appendChild(ul); box.appendChild(d);
    }
    if (a.line) ws.unshift(a.line);
    else if (a.kind === '토의') ws.unshift('좌석이 다룬 쟁점 ' + a.issues + '건 가운데 ' + a.agree + '건은 뜻이 모였고 ' + a.split + '건은 갈렸습니다.' + (a.left ? ' ' + a.left + '건은 남았습니다.' : ''));
    if (ws.length) {
      var d2 = el('details'), ul2 = el('ul'); d2.appendChild(el('summary', '', (un || dec.length ? '그 밖에 알아 둘 점 ' : '알아 둘 점 ') + ws.length + '건'));
      ws.forEach(function (w) { ul2.appendChild(el('li', '', String(w).replace(/^[⚠ⓘ✗↻⏱\s]+/, ''))); }); d2.appendChild(ul2); box.appendChild(d2);
    }
    if ((v.late || []).length && !(v.resynth || {}).run_id && opts.onResynth) {
      var l = el('div'), nm = v.late.map(function (k) { return SEAT[k] || k; }).join(', ');
      l.appendChild(el('span', '', nm + '의 답이 늦게 와서 이 종합에는 빠졌습니다.'));
      var b = btn('cr-ln', '그 답까지 넣어 다시 종합', function () { b.disabled = true; b.textContent = '다시 종합하는 중입니다'; opts.onResynth(v.run_id, b); });
      l.appendChild(b); box.appendChild(l);
    }
    return box.children.length ? box : null;
  }

  function splitBody(v) {
    var b = String(v.body_md || ''), i = b.lastIndexOf('## 주장별 근거 대조표');
    if (i >= 0 && (((v.graph || {}).claims) || []).length) { var rest = b.slice(i + 5), j = rest.search(/\n## /); b = b.slice(0, i) + (j >= 0 ? rest.slice(j) : ''); }
    return b.replace(/^\s*# 최종보고서\s*\n/, '').trim();
  }

  function render(root, v, opts) {
    opts = opts || {};
    if (opts.onResolve === undefined) opts.onResolve = apiResolve;
    if (opts.onResynth === undefined) opts.onResynth = apiResynth;
    prefs(); root.textContent = ''; root.classList.add('cr');
    var rid = v.run_id, hs = v.head || {}, G = v.graph || { seats: [], points: [], claims: [] }, u = v.ui || {};
    var D = v.disputes || [], pts = {}; G.points.forEach(function (p) { pts[p.n] = p; });
    var ctx = { runId: rid, urls: v.url_states || {} };

    /* 머리 */
    var head = el('header', 'cr-col cr-head'), row = el('div', 'cr-row1'), act = el('div', 'cr-act');
    row.appendChild(el('h1', '', u.title || '합의부 결과')); if (opts.menu !== false) act.appendChild(viewMenu()); if (opts.extraButtons) opts.extraButtons(act);
    if (act.children.length) row.appendChild(act); head.appendChild(row);
    var meta = el('p', 'cr-meta'); meta.innerHTML = badge(verdictWord(hs.verdict)) + ' ' + H(metaLine(v)); meta.title = hs.verdict_line || ''; head.appendChild(meta);
    if (v.follow_of) { var fo = el('p', 'cr-meta', '앞 결과에 이어 물은 질문입니다. '), fa = el('a', '', '앞 결과 보기'); fa.href = BASE + '/view/' + encodeURIComponent(v.follow_of); fo.appendChild(fa); head.appendChild(fo); }
    if (v.question) { var qd = el('details'); qd.appendChild(el('summary', '', '질문 전체 보기')); var qf = el('div', 'cr-qf', v.question.split('\n## 호출자')[0].trim()); qf.tabIndex = 0; qd.appendChild(qf); head.appendChild(qd); }
    root.appendChild(head);

    /* 탭 */
    var nav = el('nav', 'cr-tabs'), nc = el('div', 'cr-col'), tl = el('div', 'cr-tl'), body = el('div', 'cr-col'), P = {}, cur = '', dock = null, tocw = null;
    nav.setAttribute('aria-label', '결과 보기'); tl.setAttribute('role', 'tablist'); nc.appendChild(tl); nav.appendChild(nc); root.appendChild(nav); root.appendChild(body);
    function tab(key, name, n, fill) {
      var b = btn('', name, function () { show(key, true); }), p = el('section', 'cr-pane' + (key === 'map' ? ' cr-map' : ''));
      if (n != null) b.appendChild(el('small', '', String(n)));
      b.setAttribute('role', 'tab'); p.setAttribute('role', 'tabpanel'); p.setAttribute('aria-label', name); p.hidden = true;
      if (key !== 'main') p.appendChild(el('h2', 'cr-pt', name));
      tl.appendChild(b); body.appendChild(p); P[key] = { b: b, p: p, fill: fill };
      b.onkeydown = function (e) { var d = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0; if (!d) return; var k = Object.keys(P), t = k[(k.indexOf(key) + d + k.length) % k.length]; show(t, true); P[t].b.focus(); };
      return p;
    }
    function need(key) { var x = P[key]; if (x && x.fill) { var f = x.fill; x.fill = null; f(x.p); } return x && x.p; }
    function show(key, user) {
      if (!P[key]) return; need(key); cur = key;
      Object.keys(P).forEach(function (k) { var on = k === key; P[k].b.setAttribute('aria-selected', String(on)); P[k].b.tabIndex = on ? 0 : -1; P[k].p.hidden = !on; });
      if (tocw) tocw.hidden = key !== 'main'; if (dock) dock.classList.toggle('cr-flow', key === 'map'); closePops();
      tl.scrollLeft = P[key].b.offsetLeft - tl.offsetLeft - 60;
      if (user) { var y = head.getBoundingClientRect().bottom + 8; if (y < 0) nav.scrollIntoView ? (nav.style.position = 'static', nav.scrollIntoView(), nav.style.position = '') : 0; }
      if (key === 'map' && P.map.cg && P.map.cg.fit) P.map.cg.fit();
    }

    /* 종합 답변 */
    var main = tab('main', '종합 답변'), art = el('article', 'cr-md');
    art.innerHTML = md(splitBody(v) || ((v.seats || []).length ? '종합 답변이 없습니다. 좌석별 답을 보십시오.' : '종합 답변이 없습니다.'));
    var wtxt = (hs.warns || []).map(function (w) { return w.replace(/[\s*]/g, ''); });
    art.querySelectorAll('blockquote').forEach(function (q) { var t = q.textContent.replace(/[\s*]/g, ''); if (/^[⚠ⓘ✗]/.test(t) && wtxt.indexOf(t) >= 0) q.remove(); });      // 알아 둘 점에 같은 줄이 있다
    var note = noteBox(v, art, opts); if (note) main.appendChild(note); main.appendChild(art);
    var end = el('div', 'cr-end'), cp = btn('tb', '복사', function () { fetch('/api/export/' + encodeURIComponent(rid) + '?fmt=md').then(function (r) { return r.text(); }).then(function (t) { copyText(t, cp); }); }); end.appendChild(cp);
    [['.md로 저장', 'md'], ['.txt로 저장', 'txt']].forEach(function (x) { var a = el('a', 'tb', x[0]); a.href = '/api/export/' + encodeURIComponent(rid) + '?fmt=' + x[1]; a.setAttribute('download', ''); a.style.color = 'inherit'; end.appendChild(a); });
    end.appendChild(btn('tb', '인쇄, PDF', function () { window.print(); })); main.appendChild(end);

    /* 논의 그림 */
    if (window.CG && G.seats.length > 1 && (G.points.length || G.claims.length)) tab('map', '논의 그림', null, function (p) { var m = el('div'); p.appendChild(m); setTimeout(function () { P.map.cg = window.CG.mount(m, G); }, 0); });

    /* 좌석별 답 */
    var S = v.seats || [], seatShow = null;
    if (S.length) tab('seat', '좌석별 답', S.length, function (p) {
      var sg = el('div', 'seg cr-seats'), bs = [], ds = []; sg.setAttribute('role', 'tablist'); p.appendChild(sg);
      S.forEach(function (s, i) {
        var b = btn('', s.label, function () { seatShow(i); }); b.setAttribute('role', 'tab'); b.appendChild(el('small', '', /FAIL/.test(s.status || '') ? '답하지 못함' : s.sec ? dur(s.sec) : '')); sg.appendChild(b); bs.push(b);
        var d = el('div', 'cr-md cr-sb'); d.innerHTML = '<h2 class="cr-pt">' + H(s.label) + '</h2>' + md(s.md || '답이 없습니다.'); enhance(d, ctx); p.appendChild(d); ds.push(d);
      });
      seatShow = function (i) { bs.forEach(function (b, j) { b.setAttribute('aria-selected', String(i === j)); ds[j].hidden = i !== j; }); }; seatShow(0);
    });

    /* 이견 */
    var real = D.filter(function (d) { return !(pts[d.n] && pts[d.n].ok); }), same = D.filter(function (d) { return pts[d.n] && pts[d.n].ok; }), must = {};
    (hs.decide || []).forEach(function (x) { if (x.src === '이견' && x.n != null) must[x.n] = 1; });
    real.sort(function (a, b) { return (must[b.n] || 0) - (must[a.n] || 0) || (b.severity === '상') - (a.severity === '상') || a.n - b.n; });
    if (D.length) tab('dis', '이견', real.length, function (p) {
      var dc = v.dispute_counts || {}, done = (dc['채택'] || 0) + (dc['기각'] || 0) + (dc['가려짐'] || 0);
      p.appendChild(el('p', 'cr-lead', real.length ? '좌석이 서로의 답에서 짚은 문제 ' + real.length + '건입니다. ' + (done ? '이 가운데 맞고 틀림을 가린 것은 ' + done + '건입니다.' : '아직 맞고 틀림을 가린 것은 없습니다.') : '좌석이 서로의 답에서 짚은 문제는 없습니다.'));
      var l = el('ul', 'cr-list'); real.forEach(function (d) { l.appendChild(issueCard(d, v, opts, pts[d.n], must[d.n])); }); p.appendChild(l);
      if (same.length) { var x = el('details'), l2 = el('ul', 'cr-list'); x.appendChild(el('summary', '', '문제없다고 확인한 것 ' + same.length + '건')); same.forEach(function (d) { l2.appendChild(issueCard(d, v, opts, pts[d.n])); }); x.appendChild(l2); p.appendChild(x); }
    });

    /* 근거 */
    var C = G.claims, EV = { pass: ['ok', '원출처 확인'], value: ['mid', '링크 열림, 값 있음'], link: ['', '링크만 열림'], fail: ['bad', '원출처에 없음'], '': ['', '기계 확인 못 함'] };
    if (C.length) tab('ev', '근거', C.length, function (p) {
      var n = {}; C.forEach(function (c) { n[c.state] = (n[c.state] || 0) + 1; });
      var s = [[n.pass, '사건번호나 조문, DOI까지 확인한 것'], [n.value, '출처 쪽에서 주장 값을 찾은 것'], [n.link, '링크가 열리는 것만 본 것'], [n.fail, '원출처에 없다고 나온 것'], [n[''], '기계가 확인하지 못한 것']].filter(function (x) { return x[0]; }).map(function (x) { return x[1] + '이 ' + x[0] + '건'; });
      p.appendChild(el('p', 'cr-lead', '종합 답변의 주장 ' + C.length + '건과 그 출처입니다. ' + s.join(', ') + '입니다. 기계가 확인하지 못했다는 말은 주장이 틀렸다는 뜻이 아닙니다.'));
      var l = el('ol', 'cr-list');
      C.forEach(function (c) {
        var li = el('li'), b = EV[c.state] || EV[''], src = String(c.source || '').replace(/https?:\/\/\S+/g, '').replace(c.doi || '\u0000', '').replace(/^[\s·,]+|[\s·,]+$/g, '');
        li.innerHTML = '<p class="cr-cl">' + H(c.text) + '</p><p class="cr-mt">' + badge(b) + (c.core ? '<span class="bd acc">결론의 근거</span>' : '') + (c.disputed ? '<span class="bd">다툼 있음</span>' : '')
          + '<span>' + H(c.seats.map(function (k) { return SEAT[k] || k; }).join(', ')) + '</span>' + srcLink(c.url, site(c.url) + (src ? ' ' + src : '')) + (c.doi ? srcLink('https://doi.org/' + c.doi, 'DOI') : '') + (!c.url && src ? '<span>' + H(src) + '</span>' : '') + '</p>';
        l.appendChild(li);
      }); p.appendChild(l);
    });

    /* 검증 기록 */
    var vr = v.verify_rows || [], vn = (v.verify_md || '').split('\n').filter(function (l) { return /^\|\s*V\d+/.test(l); }).length;
    if (v.verify_md || vr.length) tab('log', '검증 기록', vn || vr.length, function (p) {
      var d = el('div', 'cr-md'); d.style.paddingTop = '22px'; d.innerHTML = md(v.verify_md || ''); enhance(d, { runId: rid }); p.appendChild(d);
      if (vr.length) {
        var x = el('details'), t = el('div', 'cr-md'); x.appendChild(el('summary', '', '기계 대조까지 합친 검증 행 ' + vr.length + '건'));
        t.innerHTML = md('| # | 출처 | 판정 | 내용 |\n|---|---|---|---|\n' + vr.map(function (s) { return '| ' + s.n + ' | ' + s.seat + ' | ' + s.verdict + ' | ' + String(s.claim || '').replace(/\|/g, '/').replace(/\n/g, ' ') + ' |'; }).join('\n'));
        enhance(t, { runId: rid }); x.appendChild(t); p.appendChild(x);
      }
    });

    /* 작업 파일 */
    var wf = v.work || [];
    if (wf.length) tab('work', '작업 파일', wf.length, function (p) {
      var ul = el('ul', 'cr-files');
      ul.innerHTML = wf.map(function (f) { return '<li>' + (f.rel ? '<a href="' + H(f.rel) + '">' + H(f.name) + '</a>' : H(f.name)) + ' <span>' + H(Math.max(1, Math.round((f.size || 0) / 1024)).toLocaleString()) + 'KB' + (f.note ? ', ' + H(f.note) : '') + '</span></li>'; }).join('');
      enhance(ul, ctx); p.appendChild(ul);
    });

    /* 근거로 가기 */
    function rows() { var p = need('log'); return p ? [].slice.call(p.querySelectorAll('tbody tr')) : []; }
    function toRow(tr) { show('log', true); if (!tr) return; var d = tr.closest('details'); if (d) d.open = true; tr.classList.remove('cr-hide'); flash(tr); }
    var go = {
      hasVerify: !!P.log,
      seat: function (name) { var i = S.map(function (s) { return s.label.indexOf(name) === 0; }).indexOf(true); show('seat', true); if (i >= 0 && seatShow) seatShow(i); },
      verify: function (re) { toRow(rows().filter(function (tr) { return re.test(tr.textContent); })[0]); },
      words: function (t) { var ws = words(t), best = null, bs = 1; rows().forEach(function (tr) { var s = 0, x = tr.textContent; ws.forEach(function (w) { if (x.indexOf(w) >= 0) s++; }); if (s > bs) { bs = s; best = tr; } }); toRow(best); }
    };
    if (P.log) ctx.onVerify = function (href) { toRow(rows().filter(function (tr) { return tr.textContent.indexOf(href.slice(0, 60)) >= 0 || [].some.call(tr.querySelectorAll('a'), function (a) { return a.href === href; }); })[0]); };
    enhance(art, ctx); linkConcl(art, go);

    /* 목차 */
    var hh = [].slice.call(art.querySelectorAll('h1,h2,h3'));
    if (hh.length >= 4) {
      var toc = el('div', 'cr-toc');
      hh.forEach(function (h) { var a = el('a', h.tagName === 'H3' ? 'cr-h3' : '', (h.firstChild || h).textContent); a.textContent = h.textContent; a.href = '#'; a.onclick = function (e) { e.preventDefault(); closePops(); h.scrollIntoView(); }; toc.appendChild(a); });
      tocw = pop('목차', toc); nc.appendChild(tocw);
    }
    if (opts.onFollow !== false) { dock = followBox(v, opts); body.appendChild(dock); }
    show(splitBody(v) || !P.seat ? 'main' : 'seat');
    root._crPrint = function () { Object.keys(P).forEach(function (k) { if (k !== 'map') need(k); }); root.querySelectorAll('details').forEach(function (d) { d.open = true; }); };
    if (!root.dataset.crPrint) { root.dataset.crPrint = '1'; window.addEventListener('beforeprint', function () { if (root.offsetParent !== null && root._crPrint) root._crPrint(); }); }
    return root;
  }

  /* 결과를 읽어 그린다. 아직 도는 run 이면 진행을 보이다가 끝나면 결과로 바꾼다. */
  function load(root, rid, opts) {
    root.classList.add('cr'); root.innerHTML = '<p class="cr-msg">불러오는 중입니다.</p>';
    var id = encodeURIComponent(rid), say = function (t) { root.innerHTML = '<p class="cr-msg"></p>'; root.firstChild.textContent = t; return null; };
    var view = function () {
      return fetch('/api/view/' + id).then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); });
    };
    var watch = function (box) {
      return fetch('/api/status/' + id).then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
        if (!j || !j.results) return false;
        if (j.done) return view().then(function (x) { if (x.ok) render(root, x.d, opts); else say('결과를 읽지 못했습니다: ' + (x.d.error || '')); return true; });
        if (!box) { root.textContent = ''; var c = root.appendChild(el('div', 'cr-col cr-head')); c.appendChild(el('h1', '', '답을 모으고 있습니다')).style.cssText = 'font-size:23px;margin:6px 0 0'; box = c.appendChild(el('div')); }
        progress(box, j, SEAT); setTimeout(function () { if (root.isConnected) watch(box); }, 3000); return true;
      });
    };
    return view().then(function (x) {
      if (x.ok) { render(root, x.d, opts); return x.d; }
      return watch().then(function (on) { return on ? null : say('결과를 읽지 못했습니다: ' + (x.d.error || '')); });
    }, function () { return say('서버에 닿지 않습니다.'); });
  }

  /* 진행: 답변 받기 → 검증과 상호 반박 → 종합 답변 쓰기. 초는 이 화면이 본 시각으로 센다.
     act = {live, quick(좌석), clarify(좌석)} 를 주면 좌석 줄에 단추가 붙는다. */
  var STG = ['답변 받기', '검증과 상호 반박', '종합 답변 쓰기'];
  var PH = { answer: 0, collect: 0, extract: 0, verify: 1, rebut: 1, moderator: 1, debate: 1, report: 2, done: 3 };
  var IC = ['<svg class="cr-ic" viewBox="0 0 20 20" fill="none" stroke="var(--line)" stroke-width="2.4" aria-hidden="true"><circle cx="10" cy="10" r="8"/></svg>',
    '<svg class="cr-ic cr-spin" viewBox="0 0 20 20" fill="none" stroke="var(--acc)" stroke-width="2.4" aria-hidden="true"><path d="M10 2a8 8 0 1 1-8 8"/></svg>',
    '<svg class="cr-ic" viewBox="0 0 20 20" fill="none" stroke="var(--ok)" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 10.5l4 4 8-9"/></svg>'];
  function firstLine(t) { var x = String(t || '').split('\n').filter(function (l) { return l.trim() && !/^\s*(#|\||>|-{3}|```)/.test(l); })[0] || ''; x = x.replace(/[*`]/g, '').replace(/\[([^\]]*)\]\([^)]*\)/g, '$1').trim(); return x.length > 110 ? x.slice(0, 108) + '…' : x; }
  function progress(box, j, labels, act) {
    if (!box || !j) return;
    var t = box._crT; if (!t || t.id !== j.id) t = box._crT = { id: j.id, at: {}, key: '' };
    var idx = PH[j.phase] != null ? PH[j.phase] : 0; if (j.done) idx = 3;
    var now = Date.now() / 1000, res = j.results || {}, ks = Object.keys(res), got = ks.filter(function (k) { return res[k].status !== 'running'; }).length, T = {};
    for (var i = 0; i <= idx; i++) if (t.at[i] == null) t.at[i] = now;
    var run = function (i) { return i === idx || (i === 0 && idx < 3 && got < ks.length); };
    var h = STG.map(function (s, i) {
      var on = run(i), past = i < idx && !on, sec = t.at[i] != null ? (on ? now : (t.at[i + 1] || now)) - t.at[i] : 0;
      T['s' + i] = i === 0 && on ? ks.length + '개 중 ' + got + '개 도착' : on || past ? dur(sec) + (on ? '째' : '') : '기다리는 중';
      var li = '<li><h2' + (on || past ? '' : ' class="cr-wait"') + '>' + IC[on ? 1 : past ? 2 : 0] + H(s) + '<span data-t="s' + i + '"></span></h2>';
      if (i === 0 && ks.length) li += '<ul class="cr-sl">' + ks.map(function (k) {
        var r = res[k] || {}, L = ((act || {}).live || {})[k] || {}, r0 = r.status === 'running';
        T[k] = r0 ? (L.partial ? L.partial.toLocaleString() + '자 받음' : '답하는 중') : r.sec ? dur(r.sec) : '';
        var line = r0 ? '답하는 중입니다.' : r.status === 'error' ? '답하지 못했습니다. ' + firstLine(r.output) : (r.status === 'partial' ? '(미완) ' : '') + firstLine(r.output);
        return '<li><b>' + H((labels && labels[k]) || k) + '</b><p>' + H(line) + '</p><span data-t="' + H(k) + '"></span>'
          + (r0 && act && act.quick && L.stoppable ? '<button type="button" class="tb" data-q="' + H(k) + '"' + (L.requested ? ' disabled' : '') + '>' + (L.requested ? '지금까지의 답을 받는 중입니다' : '지금까지 조사한 것으로 바로 답하게 하기') + '</button>' : '')
          + (act && act.clarify && (r.clarify || []).length ? '<button type="button" class="tb" data-c="' + H(k) + '">되물은 것에 답하기</button>' : '') + '</li>';
      }).join('') + '</ul>';
      return li + '</li>';
    }).join('');
    if (h !== t.key) {
      t.key = h; box.innerHTML = '<ol class="cr-steps" aria-label="진행">' + h + '</ol>';
      box.querySelectorAll('[data-q]').forEach(function (b) { b.onclick = function () { b.disabled = true; act.quick(b.dataset.q); }; });
      box.querySelectorAll('[data-c]').forEach(function (b) { b.onclick = function () { act.clarify(b.dataset.c); }; });
    }
    box.querySelectorAll('[data-t]').forEach(function (s) { var x = T[s.dataset.t] || ''; if (s.textContent !== x) s.textContent = x; });
  }

  window.CR = { base: BASE, md: md, render: render, load: load, enhance: enhance, progress: progress, viewMenu: viewMenu, prefs: prefs, esc: H, copy: copyText, version: '6A-1' };
})();
