(() => {
  'use strict';
  const el = id => document.getElementById(id);
  const panel = el('design-tools'), details = el('dt-details'), body = el('dt-body');
  let serial = 0, pending;
  const groups = [
    ['촬영·편집', ['obs', 'resolve', 'auto_editor', 'ffmpeg', 'ffprobe']],
    ['자막·음성', ['whisper', 'caption', 'voxcpm', 'edge_tts']],
    ['모션·공간', ['hyperframes', 'remotion', 'node', 'blender', 'unreal']],
    ['그림·영상', ['comfyui', 'comfy_python', 'model_image', 'model_video', 'codex']],
    ['도판·문서', ['magick', 'fitz', 'soffice', 'python_pptx', 'playwright', 'browser']]
  ];
  function row(title, lines, style = '', tag = 'div') {
    if (!lines.length) return;
    const wrap = document.createElement('div'), name = document.createElement('strong');
    wrap.className = 'dt-row ' + style;
    name.textContent = title;
    const list = document.createElement('div');
    for (const text of lines) {
      const item = document.createElement(tag);
      item.textContent = text;
      list.append(item);
    }
    wrap.append(name, list);
    body.append(wrap);
  }
  function review(data) {
    const plan = data.mode === 'prepro' ? data.review_points : [];
    const watch = data.screening_points;
    if (!plan?.length && !watch?.length) return;
    const group = document.createElement('section');
    group.className = 'dt-review';
    const choices = document.createElement('div');
    choices.className = 'dt-review-choices';
    choices.setAttribute('role', 'group');
    choices.setAttribute('aria-label', '확인할 단계');
    const hint = document.createElement('p');
    const list = document.createElement('dl');
    list.id = 'dt-questions';
    list.setAttribute('aria-live', 'polite');
    const channels = {viewed: '재생', heard: '청취', both: '재생·청취'};
    function option(title, rows, help, screening) {
      if (!rows?.length) return;
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = title + ' · ' + rows.length;
      button.setAttribute('aria-controls', list.id);
      button.setAttribute('aria-pressed', 'false');
      choices.append(button);
      function display() {
        for (const b of choices.children) b.setAttribute('aria-pressed', String(b === button));
        hint.textContent = help;
        list.replaceChildren();
        for (const point of rows) {
          const name = document.createElement('dt'), note = document.createElement('dd');
          name.textContent = point.title;
          if (screening && channels[point.needs]) {
            const tag = document.createElement('small');
            tag.textContent = channels[point.needs];
            name.append(tag);
          }
          note.textContent = point.test;
          list.append(name, note);
        }
      }
      button.addEventListener('click', display);
      if (choices.children.length === 1) display();
    }
    option('기획 검토', plan, '글로 확인할 내용입니다. 짧은 의견은 앞선 문답과 기준판을 함께 적어 주세요.', false);
    option('실물 시사', watch, '시사 전입니다. 영상과 소리를 확인한 뒤 해당 판의 시각과 근거를 남깁니다.', true);
    group.append(choices, hint, list);
    body.append(group);
  }
  function render(data, source) {
    body.replaceChildren();
    body.scrollTop = 0;
    el('dt-kind').textContent = source;
    details.dataset.state = data.status || 'error';
    el('dt-summary').textContent = data.error || data.summary || '점검 결과를 확인할 수 없습니다.';
    if (data.error || !data.tools) return;
    const missing = data.tools.filter(t => t.required && data.missing.includes(t.id));
    const found = data.tools.filter(t => t.required && !data.missing.includes(t.id));
    const optional = data.tools.filter(t => !t.required && t.id !== 'qa');
    if (data.blocked) details.open = true;
    if (missing.length) row('필수 도구 미비', missing.map(t => t.name + ' · ' + t.label), 'dt-alert');
    if (found.length) row('필수 도구 확인', [found.map(t => t.name).join(' · ')]);
    if (data.mode === 'prepro') row('필수 제작 도구', ['없음 · 글로만 기획']);
    review(data);
    row('준비 방법', data.fixes, data.blocked ? 'dt-alert' : '');
    const qa = data.tools.find(t => t.id === 'qa');
    if (qa) row('독립 검수', [qa.label + (qa.state === 'tested' ? ' · ' + data.kit.join(', ') : '')]);
    for (const [name, ids] of groups) {
      const items = optional.filter(t => ids.includes(t.id) && t.state === 'found');
      if (items.length) row(name, [items.map(t => t.name).join(' · ')]);
    }
    const absent = optional.filter(t => t.state !== 'found');
    if (absent.length) row('선택 도구 미확인', [absent.map(t => t.name).join(' · ')]);
    row('확인할 사항', data.notes);
    row('로컬 검수 예시', data.examples, '', 'code');
    const more = data.discovery;
    if (more.clients?.length) {
      const evidence = more.clients.map(c => c.name + ' (' + c.evidence + ')').join(', ');
      row('작업 창 기록', [more.checked + ' · ' + evidence, '현재 창의 권한은 사용 직전에 확인합니다.']);
    }
    row('추가 탐색', [[more.capability, more.query, ...more.candidates].join(' · '), more.note]);
    const foot = document.createElement('p');
    foot.className = 'dt-foot';
    foot.textContent = '합의부 실행 기기의 설치 상태와 독립 검수 시험만 확인합니다. 로그인, 생성, 결제, 게시를 실행하지 않습니다.';
    body.append(foot);
  }
  function invalidate() {
    serial++;
    pending?.abort();
    pending = null;
  }
  async function preview(includeText = false) {
    if (panel.hidden) return;
    invalidate();
    const version = serial;
    const data = {design_task: el('dt-task').value, design_form: el('k-form').value,
                  design_mode: el('k-dmode').value};
    if (data.design_mode === 'prepro') data.phase = el('k-planphase').value;
    if (data.design_mode === 'prepro' || (data.design_mode === 'team' && data.design_form === 'video')) {
      if (el('k-asp').value) data.aspect = el('k-asp').value;
    }
    if (includeText) data.question = el('q').value.trim();
    const source = includeText && data.question ? '입력 내용 반영' : '선택 항목 기준 예시';
    const ctrl = pending = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 18000);
    body.replaceChildren();
    details.dataset.state = 'loading';
    el('dt-kind').textContent = source;
    el('dt-summary').textContent = '도구 확인 중…';
    try {
      const res = await fetch('/api/design_tools', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(data), signal: ctrl.signal
      });
      const report = await res.json();
      if (version === serial) {
        render(report, source);
        if (includeText) details.open = true;
      }
    } catch {
      if (version === serial) render({error: '서버의 도구 확인 기능에 연결할 수 없습니다. 다시 점검하세요.'}, source);
    } finally {
      clearTimeout(timer);
      if (version === serial) pending = null;
    }
  }
  el('dt-check').addEventListener('click', () => preview(true));
  for (const id of ['dt-task', 'k-form', 'k-asp']) el(id).addEventListener('change', () => preview());
  el('q').addEventListener('input', () => {
    if (!panel.hidden && el('dt-kind').textContent !== '선택 항목 기준 예시') {
      invalidate();
      el('dt-kind').textContent = '입력이 바뀌었습니다. 시작 전에 다시 확인합니다.';
      el('dt-summary').textContent = '점검이 필요합니다';
      body.replaceChildren();
      details.dataset.state = 'changed';
    }
  });
  window.designTools = {
    preview, select(active) {
      panel.hidden = !active;
      if (active) preview();
      else invalidate();
    },
    submitted(report) {
      invalidate();
      render(report, '시작 전 재확인');
    }
  };
})();
