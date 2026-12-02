'use strict';
const $ = id => document.getElementById(id);
const esc = value => String(value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const colors = ['#4263eb','#d47832','#249b85','#9965ce','#dc6689'];
let config, incident, investigation, modelData, auditData=[];
let busy=false, selectedService=null, metric='latency_ms', timeWindow=35, recovered=false, recoveryResult=null;
const viewNames={investigation:'Incident investigation',models:'Model explorer',benchmark:'Evaluation benchmark',audit:'Audit trail'};
const subtitles={investigation:'From first signal to verified recovery. Follow the evidence.',models:'Compare every candidate. Understand why a model was selected.',benchmark:'Reproducible results, with their limitations in view.',audit:'An inspectable history of scenarios, decisions, and recovery.'};

async function api(path,data){
 const res=await fetch(path,data?{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':config.csrf_token},body:JSON.stringify(data)}:{});
 const result=await res.json();if(!res.ok)throw Error(result.error||'Request failed');return result;
}
function notice(message,error=false){$('notice').textContent=message;$('notice').classList.toggle('error',error);}
function updateControls(){
 document.querySelectorAll('button').forEach(b=>b.disabled=busy);
 $('inject').disabled=busy||!config;
 $('investigate').disabled=busy||!incident;
 $('export').disabled=busy||!investigation;
 $('use-llm').disabled=busy||!config?.llm_configured;
 $('time-window').disabled=!incident;
 ['scenario','severity','seed'].forEach(id=>$(id).disabled=busy||!config);
}
async function task(fn){
 if(busy)return;busy=true;document.body.classList.add('loading');updateControls();
 try{await fn();}catch(e){notice(e.message,true);}
 finally{busy=false;document.body.classList.remove('loading');updateControls();}
}
function setProgress(step){
 ['observe','investigate','recover'].forEach((name,i)=>{const e=$('stage-'+name);e.classList.toggle('current',i===step);e.classList.toggle('complete',i<step);});
}
function rootCandidate(){return !recovered&&investigation?.analysis.detected?investigation.analysis.ranking[0].service:null;}
function topology(){
 const obs=incident?.observation, root=rootCandidate();
 const node=s=>{
  const avg=obs?obs.telemetry.slice(-6).reduce((n,t)=>n+t.services[s].error_rate,0)/6:0;
  const state=root===s?'root':avg>.02?'warn':'';
  return `<button class="node ${state} ${selectedService===s?'selected':''}" data-service="${s}" aria-pressed="${selectedService===s}" title="Inspect ${s}">${s}</button>`;
 };
 $('topology').innerHTML=`<div class="topo-row">${node('gateway')}</div><div class="connector">↓</div><div class="topo-row">${node('checkout')}</div><div class="connector">↙ &nbsp; &nbsp; &nbsp; ↘</div><div class="topo-row">${node('inventory')}${node('payment')}</div><div class="connector">↘ &nbsp; &nbsp; &nbsp; ↙</div><div class="topo-row">${node('database')}</div>`;
 $('topology').querySelectorAll('[data-service]').forEach(b=>b.addEventListener('click',()=>selectService(b.dataset.service)));
 serviceDetail();
}
function selectService(service){selectedService=selectedService===service?null:service;topology();chart();}
function serviceDetail(){
 if(!incident){$('service-detail').textContent='Inject a scenario, then select a service to inspect its telemetry.';return;}
 $('time-label').textContent=`${timeWindow*incident.observation.window_seconds}s`;
 if(!selectedService){$('service-detail').textContent=`Showing all services at ${timeWindow*incident.observation.window_seconds}s. Select a node or chart legend to focus.`;return;}
 const p=incident.observation.telemetry[timeWindow].services[selectedService];
 $('service-detail').innerHTML=`<strong>${esc(selectedService)}</strong> · window ${timeWindow}<div class="service-metrics"><div><strong>${p.latency_ms.toFixed(1)}<span> ms</span></strong><span>Latency</span></div><div><strong>${(100*p.error_rate).toFixed(2)}<span>%</span></strong><span>Error rate</span></div><div><strong>${p.cpu_pct.toFixed(1)}<span>%</span></strong><span>CPU</span></div><div><strong>${p.memory_pct.toFixed(1)}<span>%</span></strong><span>Memory</span></div></div>`;
}
function chart(){
 if(!incident)return;
 const obs=incident.observation,steps=obs.telemetry;
 const series=selectedService?[selectedService]:obs.services;
 const val=p=>p[metric]*(metric==='error_rate'?100:1);
 const values=steps.flatMap(t=>series.map(s=>val(t.services[s])));
 const max=Math.max(metric==='latency_ms'?10:1,Math.max(...values)*1.12);
 const w=600,h=220,l=42,r=15,t=14,b=28;
 const px=i=>l+i/(steps.length-1)*(w-l-r),py=v=>h-b-v/max*(h-t-b);
 let svg=`<svg viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(metric)} across ${steps.length} recorded windows${selectedService?' for '+esc(selectedService):''}">`;
 for(let i=0;i<=4;i++){const v=max*i/4,y=py(v);svg+=`<line class="grid-line" x1="${l}" y1="${y}" x2="${w-r}" y2="${y}"/><text x="0" y="${y+3}">${v<10?v.toFixed(1):Math.round(v)}</text>`;}
 for(let i=0;i<steps.length;i+=7)svg+=`<text x="${px(i)-9}" y="${h-5}">${i*obs.window_seconds}s</text>`;
 svg+=`<line class="cursor-line" x1="${px(timeWindow)}" y1="${t}" x2="${px(timeWindow)}" y2="${h-b}"/>`;
 series.forEach(s=>{
  const c=colors[obs.services.indexOf(s)];
  const d=steps.map((step,i)=>`${i?'L':'M'}${px(i).toFixed(1)},${py(val(step.services[s])).toFixed(1)}`).join(' ');
  svg+=`<path d="${d}" fill="none" stroke="${c}" stroke-width="2" stroke-linecap="round"/><circle cx="${px(timeWindow)}" cy="${py(val(steps[timeWindow].services[s]))}" r="3.5" fill="${c}"><title>${esc(s)}: ${val(steps[timeWindow].services[s]).toFixed(2)}${metric==='latency_ms'?' ms':'%'}</title></circle>`;
 });
 svg+='</svg><div class="chart-legend">'+obs.services.map((s,j)=>`<button class="legend-button ${selectedService===s?'selected':''}" data-service="${s}" aria-pressed="${selectedService===s}"><svg viewBox="0 0 8 8" aria-hidden="true"><circle cx="4" cy="4" r="3" fill="${colors[j]}"/></svg>${s}</button>`).join('')+'</div>';
 $('chart').innerHTML=svg;
 $('chart').querySelectorAll('[data-service]').forEach(b=>b.addEventListener('click',()=>selectService(b.dataset.service)));
}
function reset(){
 investigation=null;recovered=false;recoveryResult=null;selectedService=null;timeWindow=35;
 $('time-window').value='35';$('candidate').textContent='—';$('duration').textContent='—';
 $('state').textContent='Ready to investigate';$('state-detail').textContent=incident.scenario;
 $('engine').textContent='Offline';$('engine-detail').textContent='Awaiting investigation';
 $('report').className='empty';$('report').textContent='Telemetry captured. Investigate to rank causes and collect evidence.';
 ['ranking','plan'].forEach(id=>$(id).replaceChildren());
 $('evidence-search').value='';$('evidence').textContent='Awaiting investigation.';$('trace').textContent='Awaiting investigation.';$('evidence-count').textContent='0';
 setProgress(1);
}
$('inject').addEventListener('click',()=>task(async()=>{
 const seed=Number($('seed').value);
 if(!Number.isSafeInteger(seed)||seed<0)throw Error('Enter a nonnegative whole-number seed.');
 notice('Generating your scenario and capturing service telemetry…');
 incident=await api('/api/incidents',{fault:$('scenario').value,seed,severity:Number($('severity').value)});
 reset();topology();chart();notice(`Episode ${incident.id} captured. Select a service or start an investigation.`);
}));
$('investigate').addEventListener('click',()=>task(async()=>{
 notice('Investigating service dependencies and collecting evidence…');
 const next=await api('/api/investigate',{id:incident.id,use_llm:$('use-llm').checked});
 investigation=next;renderInvestigation();
 notice(next.generation.status==='fallback'?'LLM synthesis was unavailable or failed validation. Showing the evidence template.':'Investigation complete. Review the supporting evidence before approving recovery.');
}));
function renderEvidence(){
 const q=$('evidence-search').value.trim().toLowerCase();
 const all=investigation?.evidence||[];
 const items=all.filter(e=>JSON.stringify(e).toLowerCase().includes(q));
 $('evidence-count').textContent=q?`${items.length}/${all.length}`:String(all.length);
 $('evidence').className='';
 $('evidence').innerHTML=items.length?items.map(e=>`<div class="evidence-item"><span class="evidence-id">${esc(e.id)}</span><strong>${esc(e.service)}</strong><span class="event-pill">${esc(e.kind)}</span><p>${esc(e.message||JSON.stringify(e.facts||{version:e.version,window:e.window}))}</p></div>`).join(''):'<p class="no-results">No matching evidence.</p>';
}
function renderInvestigation(){
 const d=investigation,a=d.analysis,root=a.detected?a.ranking[0].service:null;
 $('state').textContent=a.detected?'Anomaly detected':'Healthy';$('state-detail').textContent=d.plan?'Recovery plan ready':a.detected?'Escalation required':'No recovery action needed';
 $('candidate').textContent=root||'None';$('duration').textContent=`${d.elapsed_ms.toFixed(1)} ms`;
 $('engine').textContent=d.generation.status==='generated'?'LLM':'Offline';$('engine-detail').textContent=d.generation.model||'Deterministic evidence template';
 topology();setProgress(d.plan?2:1);
 $('report').className='';
 $('report').innerHTML=`<div class="report-summary">${esc(d.report.summary)}</div><div class="report-meta">${esc(d.generation.mode)} · Ranking scores are uncalibrated, not confidence probabilities.</div>${d.report.hypotheses.map(h=>`<div class="hypothesis"><strong>${esc(h.service)}</strong> — ${esc(h.explanation)}<br><span class="evidence-id">${h.evidence_ids.map(esc).join(' · ')}</span></div>`).join('')}`;
 $('ranking').innerHTML=`<div class="rankings">${a.ranking.map((r,i)=>`<div class="rank-chip">${i+1}. ${esc(r.service)}<strong>${r.score.toFixed(3)}</strong><progress max="1" value="${Math.max(0,Math.min(1,r.score))}" aria-label="${esc(r.service)} ranking score"></progress></div>`).join('')}</div>`;
 renderEvidence();$('trace').className='';
 $('trace').innerHTML=d.tool_trace.map(s=>`<div class="step"><span>${s.step}</span>${esc(s.tool.replaceAll('_',' '))}<details><summary>Inspect inputs and result</summary><pre>${esc(JSON.stringify({arguments:s.arguments,result:s.result},null,2))}</pre></details></div>`).join('');
 if(d.plan){
  $('plan').innerHTML=`<div class="plan"><div><strong>Proposed: ${esc(d.plan.action)} → ${esc(d.plan.service)}</strong><p>${esc(d.plan.runbook_id)} · One-use approval · Simulation only</p></div><button id="approve" class="primary">Approve sandbox recovery</button></div>`;
  $('approve').addEventListener('click',()=>task(async()=>{
   notice('Applying the approved intervention and checking post-action telemetry…');
   const result=await api('/api/approve',{id:incident.id,plan_token:d.plan_token,approved:true});
   recoveryResult=result;recovered=result.recovered;incident.observation=result.observation;
   chart();topology();setProgress(recovered?3:2);
   $('state').textContent=recovered?'Recovery verified':'Not recovered';$('state-detail').textContent='Counterfactual simulation result';
   $('plan').innerHTML=`<div class="plan"><div><strong>${recovered?'✓ Recovery verified':'Recovery did not resolve this incident'}</strong><p>${esc(result.scope)} The evidence above remains the pre-recovery investigation.</p></div></div>`;
   notice(recovered?'Post-intervention telemetry is healthy. Approval and results are recorded in the audit trail.':'The intervention did not restore health. Investigate again.',!recovered);
  }));
 }else $('plan').innerHTML='<p class="description">No recovery proposed. The system abstains when evidence is insufficient or telemetry is healthy.</p>';
}
async function benchmark(){
 const b=await api('/api/benchmark');if(b.pending){$('benchmark-content').textContent='Run python -m incidentlab benchmark to generate results.';return;}
 const pct=v=>(v*100).toFixed(1)+'%';
 $('benchmark-content').innerHTML=`<div class="metric-cards"><div><strong>${b.episodes}</strong><span>Held-out episodes</span></div><div><strong>${b.recovery.verified_successes}/${b.recovery.attempted}</strong><span>Proposed recoveries verified</span></div><div><strong>${b.latency.offline_investigation_p95_ms.toFixed(1)} ms</strong><span>Offline investigation p95</span></div></div><div class="table-scroll"><table><thead><tr><th>Method</th><th>Detection recall</th><th>False-alert episodes</th><th>Root top-1</th><th>Root top-3</th></tr></thead><tbody>${Object.entries(b.metrics).map(([name,m])=>`<tr><td>${esc(name.replaceAll('_',' '))}</td><td>${pct(m.detection_recall)}</td><td>${pct(m.false_alert_episode_rate)}</td><td>${pct(m.root_top1_accuracy)}</td><td>${pct(m.root_top3_accuracy)}</td></tr>`).join('')}</tbody></table></div><p class="description">Rules are a competitive baseline. Added model complexity must earn its operational cost.</p><h2>Measurement boundaries</h2><ul class="limitations">${b.limitations.map(l=>`<li>${esc(l)}</li>`).join('')}</ul><details><summary>Training configuration</summary><pre>${esc(JSON.stringify(b.training,null,2))}</pre></details>`;
}
async function modelComparison(){modelData=await api('/api/model-comparison');renderModels();}
function renderModels(){
 if(!modelData)return;
 if(modelData.pending){$('models-content').textContent='Run python -m ml.train --models all to compare models.';return;}
 const r=modelData,q=$('model-search').value.trim().toLowerCase(),familyFilter=$('model-family').value,sort=$('model-sort').value;
 const pct=x=>(100*x).toFixed(1)+'%';let total=0;
 const tables=Object.entries(r.models).filter(([family])=>familyFilter==='all'||familyFilter===family).map(([family,models])=>{
  const key=family==='classifiers'?'root_top1_accuracy':'balanced_accuracy';
  const rows=Object.entries(models).filter(([name])=>name.replaceAll('_',' ').includes(q.replaceAll('_',' ')));
  rows.sort((a,b)=>sort==='name'?a[0].localeCompare(b[0]):sort==='speed'?a[1].fit_seconds-b[1].fit_seconds:b[1][sort][key]-a[1][sort][key]);total+=rows.length;
  if(!rows.length)return '';
  return `<h2>${family==='classifiers'?'Root-cause classifiers':'Anomaly detectors'} <span class="count">${rows.length}</span></h2><div class="table-scroll"><table><thead><tr><th>Model</th><th>Validation ${family==='classifiers'?'top-1':'balanced accuracy'}</th><th>Test ${family==='classifiers'?'top-1':'balanced accuracy'}</th><th>Fit seconds</th></tr></thead><tbody>${rows.map(([name,m])=>{const selected=Object.values(r.selection).includes(name);return `<tr class="${selected?'selected-row':''}"><td>${esc(name.replaceAll('_',' '))}${selected?'<span class="winner">SELECTED</span>':''}</td><td><div class="score-cell"><progress value="${m.validation[key]}" max="1" aria-label="Validation score"></progress>${pct(m.validation[key])}</div></td><td>${pct(m.test[key])}</td><td>${m.fit_seconds.toFixed(2)}</td></tr>`;}).join('')}</tbody></table></div>`;
 }).join('');
 $('models-content').innerHTML=`<p class="description">Selected: <strong>${esc(r.selection.classifier.replaceAll('_',' '))}</strong> + <strong>${esc(r.selection.detector.replaceAll('_',' '))}</strong>. Selection uses validation results, never test results.</p>`+(total?tables:'<p class="no-results">No models match these filters.</p>')+`<details><summary>Evaluation limitations</summary><ul class="limitations">${r.limitations.map(x=>`<li>${esc(x)}</li>`).join('')}</ul></details>`;
}
async function audit(){auditData=await api('/api/audit');renderAudit();}
function renderAudit(){
 const q=$('audit-search').value.trim().toLowerCase();const events=auditData.filter(e=>(e.incident_id+' '+e.kind).toLowerCase().includes(q));
 $('audit-content').innerHTML=events.length?events.map(e=>`<div class="evidence-item"><span class="evidence-id">${esc(e.incident_id)}</span><strong>${esc(e.kind.replaceAll('_',' '))}</strong><p>${esc(new Date(e.timestamp).toLocaleString())}</p><details><summary>Inspect recorded event</summary><pre>${esc(JSON.stringify(e.payload,null,2))}</pre></details></div>`).join(''):'<p class="no-results">No matching events recorded.</p>';
}
async function changeView(view){
 document.querySelectorAll('main>section').forEach(s=>s.hidden=s.id!==`view-${view}`);
 document.querySelectorAll('.nav').forEach(b=>{b.classList.toggle('active',b.dataset.view===view);if(b.dataset.view===view)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current');});
 $('page-title').textContent=viewNames[view];$('breadcrumb').textContent=viewNames[view];$('page-subtitle').textContent=subtitles[view];
 if(view==='benchmark')await benchmark();if(view==='models')await modelComparison();if(view==='audit')await audit();
}
document.querySelectorAll('.nav').forEach(b=>b.addEventListener('click',()=>task(()=>changeView(b.dataset.view))));
document.querySelectorAll('.metric').forEach(b=>b.addEventListener('click',()=>{
 metric=b.dataset.metric;document.querySelectorAll('.metric').forEach(x=>{x.classList.toggle('active',x===b);x.setAttribute('aria-pressed',String(x===b));});chart();
}));
$('time-window').addEventListener('input',()=>{timeWindow=Number($('time-window').value);chart();serviceDetail();});
$('clear-service').addEventListener('click',()=>{selectedService=null;topology();chart();});
$('evidence-search').addEventListener('input',renderEvidence);
$('model-search').addEventListener('input',renderModels);
['model-family','model-sort'].forEach(id=>$(id).addEventListener('change',renderModels));
$('audit-search').addEventListener('input',renderAudit);
$('refresh-audit').addEventListener('click',()=>task(audit));
function setTheme(theme){document.documentElement.dataset.theme=theme;$('theme-toggle').setAttribute('aria-label',`Switch to ${theme==='dark'?'light':'dark'} theme`);try{localStorage.setItem('incident-lab-theme',theme);}catch{}}
$('theme-toggle').addEventListener('click',()=>setTheme(document.documentElement.dataset.theme==='dark'?'light':'dark'));
try{setTheme(localStorage.getItem('incident-lab-theme')==='dark'?'dark':'light');}catch{}
$('export').addEventListener('click',()=>{
 if(!investigation)return;
 // Approval tokens stay in memory and are deliberately excluded from exported reports.
 const {plan_token,...report}=investigation;
 const blob=new Blob([JSON.stringify({incident_id:incident.id,scenario:incident.scenario,exported_at:new Date().toISOString(),investigation:report,recovery:recoveryResult},null,2)],{type:'application/json'});
 const url=URL.createObjectURL(blob),link=document.createElement('a');link.href=url;link.download=`incident-${incident.id}.json`;document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
 notice('Investigation report exported. Approval tokens were excluded.');
});
(async()=>{
 updateControls();topology();
 try{
  config=await api('/api/config');
  $('scenario').innerHTML=Object.entries(config.scenarios).map(([k,v])=>`<option value="${esc(k)}" ${k==='pool_exhaustion'?'selected':''}>${esc(v.label)}</option>`).join('');
  $('use-llm').title=config.llm_configured?'Synthesize a report using your configured provider':'Configure an LLM provider on the server to enable synthesis';
 }catch(e){notice(e.message,true);}finally{updateControls();}
})();
