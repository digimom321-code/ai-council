// 회차 5B — 화면 모델 목록 JS(「이전 판…」 펼침 · 저장값 보존)를 앱 파일에서 떼어 node 로 돌린다. 실행: node tests/js_modellist_check.js
// DOM 은 최소 가짜(select·input 한 쌍)만 쓴다. 실패 0 이면 rc 0.
const fs = require('fs'), path = require('path');
const src = fs.readFileSync(path.join(__dirname, '..', 'multi_ai_app.py'), 'utf8');
const a = src.indexOf("const OLDER='__older__'"), b = src.indexOf('function buildTuner(cfg){');
const part = src.slice(a, b);
const esc = t => String(t);
const attr = t => String(t == null ? '' : t);
const CUSTOM = '__custom__';
const RESOLVE = { claude: {}, codex: {}, gemini: {}, pplx: {} };
const BAD = {};
const SPEC = { claude: { models: ['opus', 'claude-opus-5-5'] } };
class Sel { constructor() { this.innerHTML = ''; this._v = ''; this.style = {} }
  get options() { return [...this.innerHTML.matchAll(/<option(?: disabled)?(?: value="([^"]*)")?>/g)].map(m => ({ value: m[1] === undefined ? null : m[1] })); }
  set value(v) { this._v = this.options.some(o => o.value === v) ? v : (this.options[0] || {}).value; } get value() { return this._v; } }
const sel = new Sel(), inp = { style: {}, focus() {} };
const $ = q => q.endsWith('-msel') ? sel : inp;
eval(part.replace('const OLDER', 'var OLDER').replace('let MVIEW=null;', 'var MVIEW=null;').replace('const EXPAND={};', 'var EXPAND={};').replace('const MPREV={};', 'var MPREV={};'));
let fails = 0; const ok = (n, c) => { console.log((c ? 'PASS ' : 'FAIL ') + n); if (!c) fails++; };
MVIEW = { claude: { first: 'CLI 기본', latest: [['opus', 'opus (→ claude-opus-5-5)']], older: [['claude-opus-5-5', 'claude-opus-5-5'], ['claude-opus-4-8', 'claude-opus-4-8']] } };
let o = modelOpts('claude', SPEC.claude);
ok('접힘 — 첫 줄 + 최신 + 「이전 판… (2)」 + 직접 입력', o.map(x => x[0]).join(',') === ',opus,__older__,__custom__' && o[2][1] === '이전 판… (2)');
sel.innerHTML = optHtml('claude', SPEC.claude); sel.value = 'opus'; modelSel('claude');
sel.value = OLDER; modelSel('claude');
ok('「이전 판…」 고르면 펼쳐지고 고르던 값(opus)은 그대로', EXPAND.claude === true && sel.value === 'opus' && sel.options.some(x => x.value === 'claude-opus-4-8'));
ok('펼친 목록에 구분 줄(선택 불가) · 「이전 판…」 줄은 사라짐', sel.innerHTML.includes('<option disabled>── 이전 판 ──') && !sel.options.some(x => x.value === OLDER));
sel.value = 'claude-opus-4-8'; modelSel('claude');
ok('숨겼던 판을 고를 수 있다', sel.value === 'claude-opus-4-8' && MPREV.claude === 'claude-opus-4-8');
EXPAND.claude = false;
const cur = 'claude-opus-4-8', vv = MVIEW.claude; if (vv && vv.older.some(x => x[0] === cur)) EXPAND.claude = true;
sel.innerHTML = optHtml('claude', SPEC.claude); sel.value = cur;
ok('저장값이 숨긴 판 → 펼친 상태로 그 값을 보여줌(값 그대로)', EXPAND.claude === true && sel.value === cur);
MVIEW = null;
o = modelOpts('claude', SPEC.claude);
ok('view 없음(조회 실패) → 종전 전체 목록', o.map(x => x[0]).join(',') === ',opus,claude-opus-5-5,__custom__');
console.log(`\n합계 6 · FAIL ${fails}`);
process.exit(fails ? 1 : 0);
