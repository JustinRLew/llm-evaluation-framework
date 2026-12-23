'use strict';
const $ = id => document.getElementById(id);
const put = (id, val) => { $(id).textContent = val; };
function el(tag, value, cls='') {
  const n = document.createElement(tag);
  n.className = cls;
  n.textContent = value;
  return n;
}
let report, selected, notes = new Map();
const pct = n => n == null ? 'N/A' : +(n * 100).toFixed(1) + '%';
const cash = n => '$' + n.toFixed(4);
const ids = xs => xs.join(', ') || 'none';
const tag = (v, ok) => el('span',v,'tag ' + (ok ? 'pass':'fail'));
const key = () => JSON.stringify([selected.id,$('repeat').value]);
function metrics() {
  const {baseline:a, candidate:b, cases, versions, decision, gates} = report;
  put('versions',versions.join('  →  ') + '   ·   ' + cases.length + ' cases   ·   ' + cases[0].candidate.length + ' repeats each');
  put('verdict', decision);
  $('summary').classList.toggle('pass',decision === 'PASS');
  const failed = gates.filter(g => !g.passed).length;
  put('why',failed + ' of ' + gates.length + ' gates failed  ·  ' + b.critical_failures + ' critical cases failed');
  $('metrics').replaceChildren();
  for (const [name,k,fmt,lower] of [
      ['Grounded pass rate','grounded',pct,false],['Answer accuracy','accuracy',pct,false],
      ['P95 latency','p95_ms',v=>v+' ms',true],['Mean cost / response','mean_usd',cash,true]]) {
    const card = el('div',name);
    const d = b[k]-a[k];
    const delta = lower ? (a[k] ? pct(d/a[k]) : 'N/A') : +(d*100).toFixed(1)+' pp';
    card.append(el('strong',fmt(b[k])),el('b',(d>0 && a[k] ? '+':'')+delta,d===0?'':(lower?d<0:d>0)?'good':'bad'), 'vs '+fmt(a[k]));
    $('metrics').append(card);
  }
  $('rules').replaceChildren();
  for (const g of gates) {
    const row = el('div','','line');
    row.append(el('strong',g.name),el('code',+g.actual.toFixed(5)+' '+g.op+' '+g.limit),tag(g.passed?'Pass':'Fail',g.passed));
    $('rules').append(row);
  }
  $('breakdown').replaceChildren();
  for (const [name,k] of [['Citation set match','citation_match'],['Retrieval recall at 3','recall_at_3'],
                        ['Correct abstention','abstention'],['Repeat stability','stability']]) {
    const r = el('div','','line');
    r.append(el('span',name),el('strong',pct(a[k])+' → '+pct(b[k])));
    $('breakdown').append(r);
  }
}
function inspect() {
  const n = $('repeat').selectedIndex;
  const {baseline,candidate,required} = selected;
  $('comparison').replaceChildren();
  const refs = new Set(required);
  for (const [label,s] of [['Baseline',baseline[n]],['Candidate',candidate[n]]]) {
    const box = el('div','');
    box.append(el('small',label.toUpperCase()),el('strong',s.answer ?? 'Abstain'),
      tag(s.grounded?'Pass':'Fail',s.grounded),el('p','Cited: '+ids(s.citations)),
      el('p','Retrieved: '+ids(s.retrieved)),el('p',s.latency_ms+' ms · '+cash(s.cost_usd)));
    for (const issue of s.errors) box.append(el('p',issue,'bad'));
    for (const id of [...s.citations,...s.retrieved]) refs.add(id);
    $('comparison').append(box);
  }
  $('passages').replaceChildren();
  for (const id of refs) {
    const p = el('p','');
    p.append(el('code',id+' · '),Object.hasOwn(report.sources,id)?report.sources[id]:'Unknown citation');
    $('passages').append(p);
  }
  const item = notes.get(key());
  $('note').value = item?.note || '';
  $('vote').selectedIndex = item?.voteIndex || 0;
  put('saved',item?'Note saved in this tab.':'');
}
function choose(r) {
  selected = r;
  document.querySelectorAll('.item').forEach(b=>b.setAttribute('aria-pressed',b.value===r.id));
  put('category',r.category.toUpperCase()+(r.critical?' · CRITICAL':''));
  put('question',r.question);
  put('targets','Expected: '+(r.answers.join(' or ') || 'Abstain')+'  ·  Required sources: '+ids(r.required));
  $('repeat').replaceChildren(...r.candidate.map(s=>new Option('Repeat '+s.repeat,s.repeat)));
  $('repeat').selectedIndex = Math.max(0,r.candidate.findIndex(s=>!s.grounded));
  inspect();
}
function list() {
  const filtered = report.cases.filter(c=>$('filter').selectedIndex===0 || c.change===$('filter').value);
  const rank = {'Regression':0,'Still failing':1,'Fixed':2,'Passed':3};
  filtered.sort((a,b)=>rank[a.change]-rank[b.change]);
  $('cases').replaceChildren();
  $('inspector').hidden = !filtered.length;
  for(const r of filtered) {
    const b=el('button','','item'),line=el('div','','line');
    b.value=r.id;
    line.append(el('strong',r.category+(r.critical?' · Critical':'')),el('span',r.change,'tag '+r.change.toLowerCase()));
    b.append(line,el('p',r.question));
    b.onclick=()=>{choose(r);if(innerWidth<=810)$('inspector').scrollIntoView();};
    $('cases').append(b);
  }
  if(filtered.length)choose(filtered[0]);
  else $('cases').append(el('p','No matching cases.','pad'));
}
function load(r, label) {
  if(r.schema!==1 || !Array.isArray(r.cases) || !r.cases.length || r.cases.some(c=>
      !c.baseline?.length || c.baseline.length!==c.candidate?.length) || !['PASS','HOLD'].includes(r.decision))
      throw Error('Invalid report');
  report=r;
  notes=new Map();
  $('filter').selectedIndex=0;
  metrics();list();
  put('origin',label);put('status','');
}
$('file').onchange=async e=>{
  const f=e.target.files[0];
  if(!f)return;
  e.target.value='';
  if(notes.size && !confirm('Opening a report clears saved notes. Continue?'))return;
  const previous=report, oldNotes=notes;
  try {
    if(f.size>5000000)throw Error('Too large');
    load(JSON.parse(await f.text()),'Local report');
  } catch {
    report=previous;notes=oldNotes;
    if(report){metrics();list();}
    put('status','Choose an evaluate.py report under 5 MB.');
  }
};
$('save').onclick=()=>{
  if(!report)return;
  const a=el('a','');
  a.download='review.json';
  a.href=URL.createObjectURL(new Blob([JSON.stringify({report,notes:[...notes.values()]},null,2)],{type:'application/json'}));
  a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
};
$('record').onclick=()=>{
  if(!$('note').value.trim())return $('note').focus();
  notes.set(key(),{case:selected.id,repeat:Number($('repeat').value),note:$('note').value.trim(),
    vote:$('vote').value,voteIndex:$('vote').selectedIndex});
  put('saved','Note saved in this tab.');
};
$('gates').onclick=()=>$('modal').showModal();
$('close').onclick=()=>$('modal').close();
$('repeat').onchange=inspect;
$('filter').onchange=list;
fetch('report.json').then(r=>r.json()).then(r=>load(r,'Synthetic example'))
  .catch(()=>put('status','Could not load report.json. Open a local report instead.'));
