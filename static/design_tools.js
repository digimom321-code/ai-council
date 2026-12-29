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
    if (data.mode === 'prepro' && data.review_points?.length) {
      const group = document.createElement('section');
      group.className = 'dt-review';
      const heading = document.createElement('strong');
      heading.textContent = '이번 기획에서 확인할 것 · ' + data.review_points.length;
      const list = document.createElement('dl');
      for (const point of data.review_points) {
        const name = document.createElement('dt'), note = document.createElement('dd');
        name.textContent = point.title;
        note.textContent = point.test;
        list.append(name, note);
      }
      group.append(heading, list);
      body.append(group);
    }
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
  for (const id of ['dt-task', 'k-form']) el(id).addEventListener('change', () => preview());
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
