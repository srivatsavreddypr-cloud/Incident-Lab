// Optional DOM integration test. Start the Python server first, then npm run test:ui.
const {JSDOM,VirtualConsole}=require('jsdom');
const assert=require('node:assert/strict');
const base=process.env.INCIDENT_TEST_URL||'http://127.0.0.1:8765';
async function waitFor(predicate){const end=Date.now()+10000;while(Date.now()<end){if(predicate())return;await new Promise(r=>setTimeout(r,30));}throw Error('UI state transition timed out');}
(async()=>{
 const errors=[];let exportedBlob;const console=new VirtualConsole();console.on('jsdomError',e=>errors.push(e.message));
 const dom=await JSDOM.fromURL(base,{resources:'usable',runScripts:'dangerously',virtualConsole:console,
   beforeParse(window){window.fetch=(url,opts)=>fetch(new URL(url,base),opts);window.Blob=Blob;window.URL.createObjectURL=blob=>{exportedBlob=blob;return 'blob:test';};window.URL.revokeObjectURL=()=>{};window.HTMLAnchorElement.prototype.click=function(){};}});
 const doc=dom.window.document;const el=id=>doc.getElementById(id);
 await waitFor(()=>el('scenario')?.options.length===7);
 el('inject').click();await waitFor(()=>!el('investigate').disabled);
 el('investigate').click();await waitFor(()=>el('approve')&&!el('approve').disabled);
 assert.match(el('state').textContent,/Anomaly detected/);
 assert.equal(doc.querySelectorAll('#trace .step').length,7);
 assert.ok(doc.querySelectorAll('#evidence .evidence-item').length>0);
 doc.querySelector('#topology [data-service="inventory"]').click();
 assert.match(el('service-detail').textContent,/inventory/);
 doc.querySelector('[data-metric="error_rate"]').click();
 assert.match(doc.querySelector('#chart>svg').getAttribute('aria-label'),/error_rate/);
 el('time-window').value='15';el('time-window').dispatchEvent(new dom.window.Event('input'));
 assert.equal(el('time-label').textContent,'150s');
 el('evidence-search').value='no-such-evidence';el('evidence-search').dispatchEvent(new dom.window.Event('input'));
 assert.equal(doc.querySelectorAll('#evidence .evidence-item').length,0);
 el('evidence-search').value='';el('evidence-search').dispatchEvent(new dom.window.Event('input'));
 el('theme-toggle').click();assert.equal(doc.documentElement.dataset.theme,'dark');
 el('theme-toggle').click();assert.equal(doc.documentElement.dataset.theme,'light');
 el('export').click();const exported=JSON.parse(await exportedBlob.text());
 assert.ok(exported.investigation.evidence.length>0);assert.equal(exported.investigation.plan_token,undefined);

 el('approve').click();await waitFor(()=>el('state').textContent==='Recovery verified');
 await waitFor(()=>!doc.querySelector('[data-view="benchmark"]').disabled);
 doc.querySelector('[data-view="benchmark"]').click();await waitFor(()=>doc.querySelector('#benchmark-content table'));
 await waitFor(()=>!doc.querySelector('[data-view="audit"]').disabled);
 doc.querySelector('[data-view="models"]').click();await waitFor(()=>doc.querySelector('#models-content table'));
 assert.equal(doc.querySelectorAll('#models-content tbody tr').length,18);
 el('model-family').value='classifiers';el('model-family').dispatchEvent(new dom.window.Event('change'));
 assert.equal(doc.querySelectorAll('#models-content tbody tr').length,14);
 el('model-search').value='forest';el('model-search').dispatchEvent(new dom.window.Event('input'));
 assert.equal(doc.querySelectorAll('#models-content tbody tr').length,1);
 el('model-search').value='';el('model-search').dispatchEvent(new dom.window.Event('input'));
 el('model-sort').value='speed';el('model-sort').dispatchEvent(new dom.window.Event('change'));
 const times=[...doc.querySelectorAll('#models-content tbody tr')].map(row=>Number(row.lastElementChild.textContent));
 assert.deepEqual(times,[...times].sort((a,b)=>a-b));

 await waitFor(()=>!doc.querySelector('[data-view="audit"]').disabled);
 doc.querySelector('[data-view="audit"]').click();await waitFor(()=>doc.querySelector('#audit-content .evidence-item'));
 await waitFor(()=>!doc.querySelector('[data-view="investigation"]').disabled);
 doc.querySelector('[data-view="investigation"]').click();await waitFor(()=>!el('inject').disabled);
 el('scenario').value='healthy';el('inject').click();await waitFor(()=>!el('investigate').disabled);
 el('investigate').click();await waitFor(()=>el('state').textContent==='Healthy');
 assert.equal(el('approve'),null);
 assert.deepEqual(errors,[]);
 dom.window.close();
 process.stdout.write('UI DOM smoke passed: injection, investigation, evidence, recovery, benchmark, audit, healthy abstention. Service/metric/time controls, evidence/model filters, theme switching, sorting, and token-free export passed. No script errors.\n');
})().catch(e=>{process.stderr.write(String(e.stack)+'\n');process.exit(1)});
