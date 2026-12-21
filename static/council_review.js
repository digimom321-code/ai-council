/* Review is optional. Its only state is the form and the currently open preview. */
(function () {
  'use strict'
  const one = s => document.querySelector(s)
  const all = s => Array.from(document.querySelectorAll(s))
  const esc = s => String(s ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
  const labels = {claude:'Claude',codex:'ChatGPT',gemini:'Gemini',pplx:'Perplexity'}
  const depths = {quick:['간단','예비검토',1],standard:['표준','독립 심사 2 · 종합 1',3],deep:['심층','독립 심사 3 · 반론 1 · 종합 1',5]}
  const subjects = {general:'일반',humanities:'인문사회',law:'법학·규정',empirical:'실증·통계',science:'과학·기술',interdisciplinary:'융합'}
  const jobs = {quick:['예비검토'], standard:['논증과 구성','근거와 방법','종합 총평'],
                deep:['논증과 구성','근거와 방법','반례와 대안','반론 재검토','종합 총평']}
  const aliases = k => labels[k] || k
  const number = x => Number(x).toLocaleString('ko-KR')
  const depth = () => one('#rkPanel input[name=rkDepth]:checked').value
  const fields = () => all('#rkPanel input[name=rkField]:checked').map(x=>x.value)
  const blocks = value => value.trim().split(/(?:\r?\n[ \t]*){2,}/).map((text,i)=>({paragraph:i+1,text}))
  let writing = false, configured = false, active = false, initPlaceholder = ''
  let available = {}, otherDraft = '', reviewDraft = ''
  function roleSelectors(){
    const mode = depth(), roles = jobs[mode], search = {quick:0,standard:1,deep:2}[mode]
    const extra = Object.keys(labels).filter(k=>k!=='pplx')
    const pool = extra.filter(k=>available[k]?.available)
    let seq = 0
    one('#rkLimitBrief').hidden=mode==='quick'
    one('#rkRoles').innerHTML = roles.map((role,i)=>{
      const key = i===search?'pplx':pool.length?pool[seq++%pool.length]:extra[seq++%extra.length]
      const options = (i===search?['pplx']:extra).map(k=>'<option value="'+k+'" '+(key===k?'selected':'')+'>'+
        labels[k]+(available[k]?.available?'':' · 연결 확인')+'</option>').join('')
      return '<label>'+role+'<select '+(i===search?'disabled':'')+' data-rk-role="'+i+'">'+options+'</select></label>'
    }).join('')
    if(typeof markTuner==='function')markTuner()
    sync()
  }
  function notice(message){
    const el=one('#rkIssue')
    el.textContent=message||''
    el.hidden=!message
  }
  function sync(){
    if(!active)return
    const q=one('#q').value.trim(), count=depths[depth()][2], cap=+one('#rkLimit').value
    const parts=q?blocks(q):[]
    const chars=parts.reduce((s,p)=>s+Array.from(p.text).length,0)
    one('#rkNames').textContent=all('#rkRoles select').map(x=>labels[x.value]).join(' → ')
    one('#rkCount').textContent=number(chars)+' / 30,000자 · '+parts.length+' / 200문단'
    const issue=count>cap?'선택한 깊이에 '+count+'회가 필요합니다. 호출 한도를 조절하거나 깊이를 낮추세요.':
      chars>30000||parts.length>200?'검토 범위를 30,000자·200문단 이내로 나눠 주세요.':
      !fields().length?'한 분야 이상 선택하세요.':''
    notice(issue)
    const button=one('#go')
    if(one('#stop').style.display!=='inline-block'&&!writing){
       button.disabled=!!issue
       button.textContent='전송 전 확인 · '+count+'회'
    }
  }
  function init(){
    const box=one('#rkPanel')
    if(!box||configured)return
    configured=true
    const q=one('#q')
    initPlaceholder=q.placeholder
    box.innerHTML='<div class="rkLine"><h2>원고 심사</h2><label>호출 한도 <select id="rkLimit">'+
      [1,3,5].map(n=>'<option '+(n===5?'selected':'')+' value="'+n+'">'+n+'회</option>').join('')+
      '</select></label></div><fieldset class="rkDepth"><legend>심사 깊이</legend>'+
      Object.entries(depths).map(([key,v])=>'<label><input type="radio" name="rkDepth" value="'+key+'" '+
        (key==='standard'?'checked':'')+'><span><b>'+v[0]+' · '+v[2]+'회</b><small>'+v[1]+'</small></span></label>').join('')+
      '</fieldset><fieldset class="rkFields"><legend>검토 분야 · 중복 선택</legend>'+
      Object.entries(subjects).map(([key,name])=>'<label><input type="checkbox" name="rkField" value="'+key+'" '+
        (key==='general'?'checked':'')+'>'+name+'</label>').join('')+'</fieldset>'+
      '<details class="rkAdvanced"><summary>심사자별 엔진 <span id="rkNames"></span></summary>'+
      '<div id="rkRoles"></div><label id="rkLimitBrief">후속 단계에 보낼 심사자별 의견 한도 '+
      '<select id="rkBrief">'+[2400,3800,8000,13024].map(n=>'<option value="'+n+'" '+(n===13024?'selected':'')+'>'+
      number(n)+'자</option>').join('')+'</select></label><small>합의부의 Perplexity 좌석을 포함합니다. 같은 엔진의 재검토는 독립 교차 검증으로 세지 않습니다. 모델과 사고 수준은 ‘자세히’에서 지정합니다.</small></details>'+
      '<label for="rkInstruction">별도로 검토할 점 · 선택</label>'+
      '<input type="text" id="rkInstruction" maxlength="2000" placeholder="예시 · 결과와 결론이 같은 범위를 다루는지 살펴보세요.">'+
      '<div class="rkLine"><label for="q">원고 · 빈 줄로 문단 구분</label>'+
      '<label class="rkPick">TXT·MD 열기<input type="file" id="rkFile" accept=".txt,.md"></label></div>'+
      '<p class="rkNote">이전 질문과 작업 폴더는 첨부하지 않습니다. 확인 단계에서 선택한 합의부 서버로 원고를 전달합니다. 심사 시작을 누르기 전에는 AI를 호출하지 않습니다.</p>'
    box.addEventListener('change',e=>{
      if(e.target.hasAttribute('data-rk-role')&&typeof markTuner==='function')markTuner()
      if(e.target.name==='rkDepth')return roleSelectors()
      if(e.target.name==='rkField'&&e.target.checked){
        if(e.target.value==='general')all('#rkPanel [name=rkField]').forEach(x=>x.checked=x.value==='general')
        else one('#rkPanel [value=general]').checked=false
      }
      sync()
    })
    one('#rkFile').onchange=async e=>{
      const file=e.target.files[0]
      e.target.value=''
      if(!file)return
      if(!/\.(txt|md)$/i.test(file.name)||file.size>256000){notice('256 KB 이하의 UTF-8 TXT 또는 Markdown 파일을 선택하세요.');return}
      const previous=q.value
      try{
        const raw=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer())
        if(!active||previous!==q.value)return
        if(previous.trim()&&!confirm('입력 칸에 있던 글을 선택한 파일 내용으로 바꿀까요?'))return
        q.value=raw;sync();q.focus()
      }catch(_){notice('UTF-8로 저장된 글을 선택하세요.')}
    }
    q.addEventListener('input',sync)
    roleSelectors()
  }
  function toggle(on,engines){
    available=engines||{}
    init()
    if(active!==on){
      const q=one('#q')
      if(on){otherDraft=q.value;q.value=reviewDraft}
      else{reviewDraft=q.value;q.value=otherDraft}
    }
    active=on
    one('.ask').classList.toggle('rkActive',on)
    one('#rkPanel').hidden=!on
    one('#rkFoot').hidden=!on
    if(on){
      one('#q').placeholder='심사할 원고를 붙여 넣으세요. 원고는 그대로 두고 총평과 수정안을 나누어 보여 드립니다.'
      roleSelectors()
    }else{
      one('#q').placeholder=initPlaceholder
      if(!writing&&one('#stop').style.display!=='inline-block'){one('#go').disabled=false;one('#go').textContent='질의 개시'}
    }
  }
  function body(seatSettings){
    const roles=all('#rkRoles select').map(x=>x.value)
    return {kind:'review',question:one('#rkInstruction').value.trim(),review_fields:fields(),review_depth:depth(),
      review_engines:roles,review_paragraphs:blocks(one('#q').value),review_limit:+one('#rkLimit').value,
      review_brief_limit:+one('#rkBrief').value,seat_cfg:seatSettings(Array.from(new Set(roles))),
      via:'화면',timeout:+one('#timeout').value}
  }
  async function post(path,request){
    const response=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(request)})
    const r=await response.json()
    if(!response.ok||r.error)throw Error(r.error||'심사 요청을 확인하세요.')
    return r
  }
  function confirmPlan(plan){
    const d=one('#rkPreview')
    const missing=Array.from(new Set(plan.roles.map(s=>s.engine))).filter(k=>!available[k]?.available)
    d.innerHTML='<div class="rkLine"><h2>심사 전 확인</h2><button type="button" data-rk-back aria-label="닫기">닫기</button></div>'+
      '<p class="rkEstimate"><b>'+depths[plan.depth][0]+' · 좌석 '+plan.calls+'회</b><span>'+
      plan.fields.map(f=>esc(subjects[f])).join(' · ')+'</span></p>'+
      '<p>원고 '+number(plan.chars)+'자 · 기본 입력 '+number(plan.input_chars)+'자 · 후속 의견 포함 최대 '+number(plan.max_input_chars)+'자</p>'+
      '<p class="rkNote">역할 지시문과 후속 검토에 보내는 의견을 포함한 분량입니다. 출력과 실제 사용량과 비용은 모델 및 요금제에 따라 다릅니다. 자동 재시도는 하지 않습니다.</p>'+
      (plan.warning?'<p class="rkWarn">'+esc(plan.warning)+'</p>':'')+
      (missing.length?'<p class="rkWarn">'+missing.map(k=>esc(aliases(k))).join(' · ')+
        ' 연결을 확인하세요. 지금 시작하면 일부 의견을 받지 못할 수 있습니다.</p>':'')+
      '<div class="rkSteps">'+plan.roles.map(s=>'<details><summary><strong>'+(s.index+1)+'. '+esc(s.role)+'</strong> · '+
        esc(aliases(s.engine))+' · '+esc(s.model||'기본 모델')+' · '+esc(s.effort||'기본 수준')+
        '<small>최대 '+number(s.max_chars)+'자 · 전송문 보기</small></summary>'+
        '<pre>'+esc(s.prompt)+'</pre></details>').join('')+'</div>'+
      (plan.brief_warning?'<p class="rkNote">'+esc(plan.brief_warning)+'</p>':'')+
      '<label class="rkAck"><input type="checkbox" id="rkAgree">선택한 원고와 심사 의견이 위 엔진에 전달되고 합의부 실행 기록에 남는 점을 확인했습니다.</label>'+
      '<div class="rkActions"><button type="button" data-rk-back>돌아가기</button><button class="go" disabled type="button" id="rkBegin">심사 시작 · '+plan.calls+'회</button></div>'
    return new Promise(resolve=>{
      d.onclose=()=>{
        const accepted=d.returnValue==='start'
        d.replaceChildren()
        resolve(accepted)
      }
      d.returnValue=''
      d.querySelectorAll('[data-rk-back]').forEach(b=>b.onclick=()=>d.close('back'))
      one('#rkAgree').onchange=e=>one('#rkBegin').disabled=!e.target.checked
      one('#rkBegin').onclick=()=>{if(one('#rkAgree').checked)d.close('start')}
      d.showModal()
      d.scrollTop=0
    })
  }
  async function ask(settings,start){
    if(writing||one('#go').disabled||!active)return
    if(!one('#q').value.trim()){notice('심사할 글을 입력하세요.');one('#q').focus();return}
    writing=true
    const button=one('#go')
    button.disabled=true
    button.textContent='전송 내용을 확인하고 있습니다…'
    let started=false
    try{
      const request=body(settings),stamp=JSON.stringify(request)
      const plan=await post('/api/review/preview',request)
      if(!active||JSON.stringify(body(settings))!==stamp)throw Error('내용이 달라졌습니다. 다시 확인하세요.')
      if(!await confirmPlan(plan))return
      if(!active||JSON.stringify(body(settings))!==stamp)throw Error('내용이 달라졌습니다. 다시 확인하세요.')
      const result=await post('/api/ask',{...request,review_proof:plan.proof,review_confirmed:true})
      started=true
      start(result.job,result.seats,'원고 심사 · '+number(plan.chars)+'자 · '+plan.calls+'회',true,result.settings||{},plan.warning)
      one('#stage').classList.add('rkReviewStage')
      one('#proceed').style.display='none'
      one('#rbody').textContent='원고에서 검토할 부분을 찾고 있습니다.'
      one('#stage').scrollIntoView({block:'start'})
    }catch(e){
      notice(e.message||'요청을 처리하지 못했습니다.')
    }finally{
      writing=false
      if(!started){
        button.disabled=false
        button.textContent='질의 개시'
        if(active&&!one('#rkIssue').textContent)sync()
        else if(active)button.textContent='전송 전 확인 · '+depths[depth()][2]+'회'
      }
    }
  }

  // Mark only the differing middle, without splitting a Unicode code point.
  function highlight(text,other){
    if(!text||!other||text===other)return esc(text)
    const a=Array.from(text),b=Array.from(other),min=Math.min(a.length,b.length)
    let left=0,right=0
    while(left<min&&a[left]===b[left])left++
    while(right<min-left&&a[a.length-1-right]===b[b.length-1-right])right++
    const end=a.length-right
    return esc(a.slice(0,left).join(''))+'<mark>'+esc(a.slice(left,end).join(''))+'</mark>'+esc(a.slice(end).join(''))
  }
  function render(el,r){
    const box=document.createElement('article')
    box.className='rkReport'
    const here=sel=>box.querySelector(sel)
    const many=sel=>Array.from(box.querySelectorAll(sel))
    const byId=new Map(r.items.map(row=>[row.id,row]))
    const place=row=>row.paragraph?row.paragraph+'문단':'위치 확인'
    const urgent=row=>row.verdict==='FAIL'||row.conflict
    const reader=row=>esc(row.role)+' · '+esc(aliases(row.engine))
    const jump=id=>'<button class="rkJump" type="button" data-rk-jump="'+esc(id)+'">'+esc(id)+'</button>'
    const related=new Map()
    const groups=r.links.map(group=>{
      group.ids.forEach(id=>related.set(id,group.ids.filter(key=>key!==id)))
      const first=byId.get(group.ids[0])
      if(!first)return ''
      return '<div class="rkGroup"><b class="'+(group.conflict?'rkRisk':'rkMatch')+'">'+
        (group.conflict?'이견':'같은 수정안')+'</b><span>'+esc(place(first))+' · ‘'+
        esc(first.before.slice(0,100))+(first.before.length>100?'…':'')+'’</span>'+
        '<span>'+group.ids.map(jump).join(' ')+'</span></div>'
    })
    const lines=r.priority_ids.map(id=>{
      const row=byId.get(id)
      if(!row)return ''
      const reason=Array.from(row.reason)
      return '<li><button type="button" data-rk-jump="'+esc(id)+'"><strong>'+esc(place(row))+'</strong><span>'+
        esc(reason.slice(0,120).join(''))+(reason.length>120?'…':'')+'</span><small>'+esc(id)+' ↘</small></button></li>'
    })
    const ordered=r.items.slice().sort((a,b)=>
      (a.paragraph||Infinity)-(b.paragraph||Infinity)||
      (a.start??Infinity)-(b.start??Infinity)||a.reader-b.reader)
    const cards=ordered.map(row=>{
      const tag=row.conflict?'이견':row.hold?'직접 확인':row.shared?'같은 수정안':urgent(row)?'우선 수정':'개선 제안'
      const cls=row.conflict||row.hold?'rkRisk':row.shared?'rkMatch':''
      const quote=row.anchored?'수정 전':'심사자가 제시한 구절 · 위치 미확인'
      return '<article class="rkItem" data-rk-row="'+esc(row.id)+'" tabindex="-1">'+
        '<div class="rkItemHead"><strong>'+esc(place(row))+'</strong><b class="'+cls+'">'+tag+'</b>'+
        '<span>'+reader(row)+' · '+esc(row.id)+'</span></div>'+
        '<div class="rkPair"><div><b>'+quote+'</b><p>'+ (highlight(row.before,row.after)||'지정하지 않음')+'</p></div>'+
        '<div><b>수정안</b><p>'+(highlight(row.after,row.before)||'저자가 직접 확인할 부분입니다.')+'</p></div></div>'+
        '<p class="rkReason"><strong>수정 이유</strong> '+esc(row.reason)+'</p>'+
        (row.hold?'<p class="rkCaution">'+esc(row.hold)+'</p>':'')+
        (related.has(row.id)?'<div class="rkCompare">같은 구절의 다른 의견 '+related.get(row.id).map(jump).join(' ')+'</div>':'')+'</article>'
    })
    const filters=[
      ['all','전체',()=>true],['urgent','우선 수정',urgent],
      ['dispute','이견',row=>row.conflict],['held','직접 확인',row=>row.hold],
      ['match','같은 수정안',row=>row.shared]]
    const readers=r.opinions.map(op=>'<details class="rkOpinion"><summary>'+reader(op)+
       '<span>'+(op.error?'확인 필요':op.phase==='synthesis'?'종합':op.count+'건')+'</span></summary>'+
       '<p>'+esc(op.error||op.summary)+'</p></details>').join('')
    box.innerHTML='<header class="rkSummary"><div class="rkCaption">합의부 Review · '+
      esc(depths[r.depth]?.[0]||'심사')+' · '+r.fields.map(f=>esc(subjects[f])).join(' / ')+'</div>'+
      '<div class="rkLine"><h2>'+(r.preliminary?'예비검토':'종합 총평')+'</h2><span>'+
      (r.complete?'완료':r.stopped?'중단':'부분 결과')+' · '+number(r.calls)+' / '+number(r.planned)+'회 · 입력 '+
      number(r.input_chars)+'자</span></div>'+
      (r.warning?'<p class="rkCaution">'+esc(r.warning)+'</p>':'')+
      (!r.complete?'<p class="rkCaution">모든 단계를 마치지 못했습니다. 아래 심사자별 의견에서 진행한 범위를 확인하세요.</p>':'')+
      (r.brief_notes||[]).map(line=>'<p class="rkCaution">'+esc(line)+'</p>').join('')+
      '<p class="rkIntro">'+esc(r.summary||'종합 총평을 받지 못했습니다. 개별 의견을 살펴보세요.')+'</p>'+
      '<p class="rkDisclaimer">원고는 그대로입니다. 인용과 수치는 해당 자료의 원문에서 확인하세요.</p></header>'+
      (lines.length?'<h3>우선 확인할 곳</h3><ol class="rkPriority">'+lines.slice(0,3).join('')+'</ol>'+
       (lines.length>3?'<details><summary>추가 의견 '+(lines.length-3)+'건</summary><ol class="rkPriority">'+
       lines.slice(3).join('')+'</ol></details>':''):'')+
      (groups.length?'<h3>같은 구절에 대한 의견</h3>'+groups.join('')+
       '<p class="rkDisclaimer">문구가 같은 수정안도 사실 확인을 거쳐야 합니다. 번호를 눌러 수정 이유를 비교하세요.</p>':'')+
      '<details class="rkOpinions" '+(!r.complete?'open':'')+'><summary>심사자별 의견 · '+r.opinions.length+'단계</summary>'+readers+'</details>'+
      '<div class="rkLine"><h3>세부 수정사항</h3><output class="rkTotal" aria-live="polite"></output></div>'+
      (cards.length?'<div class="rkTools"><div role="group" aria-label="의견 종류">'+filters.map(([key,name,test])=>
       '<button type="button" data-rk-filter="'+key+'" aria-pressed="'+(key==='all')+'">'+name+' '+r.items.filter(test).length+'</button>').join('')+
       '</div><select aria-label="심사자 선택"><option value="">모든 심사자</option>'+
       r.opinions.filter(op=>op.count).map(op=>'<option value="'+esc(op.index)+'">'+reader(op)+'</option>').join('')+
       '</select><input type="search" aria-label="의견 검색" placeholder="문단·구절·이유 검색"></div>':'')+
      '<p class="rkEmpty">'+(cards.length?'조건에 맞는 의견이 없습니다.':'받은 세부 의견이 없습니다.')+'</p>'+cards.join('')
    el.appendChild(box)
    if(!cards.length)return
    let selected='all'
    const search=here('[type=search]'), select=here('select'), rows=many('[data-rk-row]')
    function refresh(){
      const test=filters.find(f=>f[0]===selected)[2], query=search.value.trim().toLowerCase()
      let count=0
      rows.forEach((card,i)=>{
        const row=ordered[i]
        card.hidden=!test(row)||(select.value!==''&&Number(select.value)!==row.reader)||
          ![place(row),row.id,row.role,row.engine,row.before,row.after,row.reason,row.hold].join(' ').toLowerCase().includes(query)
        if(!card.hidden)count++
      })
      many('[data-rk-filter]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.rkFilter===selected)))
      here('.rkTotal').textContent=count+' / '+cards.length+'건'
      here('.rkEmpty').hidden=count!==0
    }
    search.oninput=select.onchange=refresh
    many('[data-rk-filter]').forEach(b=>b.onclick=()=>{selected=b.dataset.rkFilter;refresh()})
    many('[data-rk-jump]').forEach(b=>b.onclick=()=>{
      selected='all';search.value=select.value='';refresh()
      const card=rows.find(c=>c.dataset.rkRow===b.dataset.rkJump)
      if(card){card.focus({preventScroll:true});card.scrollIntoView({block:'center'})}
    })
    refresh()
  }
  window.CouncilReview={toggle,ask,sync,render}
})()
