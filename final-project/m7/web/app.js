"use strict";
const $ = id => document.getElementById(id);
const data = JSON.parse($("packet").textContent);
const {summary:s, cases, rows, token} = data;
const replay = !token && data.history.length > 0;
const names = {review_required:"Human review required",monitor_only:"Monitoring only",awaiting_evidence:"Awaiting evidence",resolved:"Resolved",quiet:"No alert"};
const help = {review_required:"Analyst action needed",monitor_only:"Watch, no task assigned",awaiting_evidence:"Open follow-up",resolved:"Decision on record",quiet:"Retained windows"};
const actions = {accept:"Accept proposal",reject:"Challenge assessment",request_evidence:"Request evidence",escalate:"Escalate for review"};
const byId = new Map(cases.map(c=>[c.window_id,c]));
const key = r => r.window_id;
const esc = x => String(x??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const clock = t => t.slice(11,16);
const pill = state => `<span class="pill ${state}">${names[state]}</span>`;
const limit=20;
let index=0, offset=0, selected=null, revisions=new Map(), visible=[], analyst="", busy=false;
const records = () => replay ? data.history.slice(0,index) : data.history;
const historyOf = r => revisions.get(key(r))||[];
const current = r => historyOf(r).at(-1)?.to_state || r.original_route;
const openCase = (id) => {
  selected=id;
  draw();
  if(matchMedia("(max-width:830px)").matches) $("review").scrollIntoView({block:"start"});
};
$("mode").textContent=token?"Live review · local":replay?"Scripted replay · read only":"Offline scan · read only";
$("batch").innerHTML=`<b>${s.events} events &nbsp; / &nbsp; ${s.windows} windows &nbsp; / &nbsp; ${s.alerts} alerts</b><br>${s.cases} distinct cases · Batch ${esc(s.batch_id.slice(0,10))}`;

const captions=[
  "Two detectors can flag one window. Compare their scores, then inspect why a missing reason prevents a mapping.",
  "The analyst checked all six cited failures and accepted T1110 as a hypothesis for investigation.",
  "The analyst challenged a proposal. Several mistakes by one user could explain the same events.",
  "The strongest score still lacks a failure reason. The request stays open while the reviewer seeks more evidence.",
  "Service B moved from monitoring to human review. The recorded reason and original detector scores stay visible.",
  "The reviewer challenged the need for further action. Service A stays in monitoring. One evidence request remains open."
];
function go(i) {
  if(busy)return;
  index=i;
  $("lane").value="all"; $("search").value=""; offset=0;
  selected=i?data.history[i-1].window_id:null;
  $("prev").disabled=i===0;
  $("step").textContent=`Guided replay   /   ${i===0?"Start":i+" of "+data.history.length}`;
  $("caption").textContent=captions[i];
  $("next").textContent=i===data.history.length?"Restart ↺":"Next step →";
  draw();
}
$("tour").hidden=!replay;
$("prev").onclick=()=>go(index-1);
$("next").onclick=()=>go((index+1)%(data.history.length+1));
function filter(lane) {
  if(busy)return;
  $("lane").value=lane; offset=0; selected=null; draw();
}
$("lane").onchange=()=>filter($("lane").value);
$("search").oninput=()=>filter($("lane").value);
function draw(message="") {
  revisions=new Map();
  for(const d of records()){
    if(!revisions.has(key(d)))revisions.set(key(d),[]);
    revisions.get(key(d)).push(d);
  }
  const lane=$("lane").value, q=$("search").value.trim().toLowerCase();
  const tally=Object.fromEntries(Object.keys(names).map(k=>[k,0]));
  visible=rows.filter(r=>{
    tally[current(r)]++;
    if(lane==="all"?current(r)==="quiet":current(r)!==lane)return false;
    if(!q)return true;
    return [r.source_id,r.scenario_run_id,r.window_id,...r.alert_ids,...(byId.get(key(r))?.events||[]).map(e=>e.event_id)]
      .some(x=>x.toLowerCase().includes(q));
  });
  $("stats").innerHTML=Object.keys(names).map(k=>`<button class="metric ${k}" data-lane="${k}" aria-pressed="${k===lane}"><b>${names[k]}</b><strong>${tally[k]}</strong><small>${help[k]}</small></button>`).join("");
  document.querySelectorAll(".metric").forEach(b=>b.onclick=()=>{ $("search").value=""; filter(b.dataset.lane===lane?"all":b.dataset.lane); });
  $("total").textContent=visible.length+" shown";
  if(!visible.some(r=>key(r)===selected))selected=visible[offset]?.window_id??null;
  if(selected)offset=Math.floor(visible.findIndex(r=>key(r)===selected)/limit)*limit;
  $("queue").innerHTML=visible.slice(offset,offset+limit).map(r=>
    `<button type="button" class="case" aria-current="${key(r)===selected}" data-id="${esc(key(r))}">${pill(current(r))}<strong>${esc(r.source_id)}</strong><small>${clock(r.start_utc)}–${clock(r.end_exclusive_utc)} UTC &nbsp; · &nbsp; ${r.event_count} events</small></button>`).join("")||'<div class="empty">No matches. Change the filter or clear your search.</div>';
  document.querySelectorAll(".case").forEach(b=>b.onclick=()=>{if(!busy)openCase(b.dataset.id)});
  const cursor=$("queue").querySelector('[aria-current="true"]');
  if(cursor) {
    const box=$("queue").getBoundingClientRect(), pos=cursor.getBoundingClientRect();
    if(pos.bottom>box.bottom)$("queue").scrollTop+=pos.bottom-box.bottom;
    if(pos.top<box.top)$("queue").scrollTop+=pos.top-box.top;
  }
  $("paging").innerHTML=visible.length>limit ? `<button id="earlier" ${offset?"":"disabled"}>Previous</button>${offset+1}–${Math.min(offset+limit,visible.length)}<button id="later" ${offset+limit<visible.length?"":"disabled"}>Next</button>` : `${tally.review_required+tally.awaiting_evidence} open across all queues · ${records().length} actions`;
  if($("earlier")) {
    $("earlier").onclick=()=>openCase(key(visible[offset-limit]));
    $("later").onclick=()=>openCase(key(visible[offset+limit]));
  }
  const r=visible.find(w=>key(w)===selected);
  if(!r){$("review").innerHTML='<div class="empty">Select a nonempty queue to view its evidence.</div>';return;}
  inspect(r,message);
}

function signal(r,m,label) {
  const hit=r.flags[m], score=r.scores[m];
  return `<div class="signal"><div class="between"><b>${label}</b><span class="${hit?"pass":"off"}">${hit?"Flagged":"Below cutoff"}</span></div>
    <strong>${m==="logistic_regression"?score.toFixed(8):score}</strong><small>cutoff ≥ ${s.thresholds[m]}</small></div>`;
}
function note(r) {
  const state=current(r), changed=state!==r.original_route;
  const escalated=historyOf(r).some(d=>d.decision==="escalate");
  const text={review_required:escalated?"A reviewer escalated this window. Inspect the cited events and record a separate decision.":"Review the cited events and document a decision.",
    monitor_only:"Escalate only if additional context warrants human review.",
    awaiting_evidence:"Follow up on the missing evidence. The case remains open.",
    resolved:"The decision is recorded. Further changes create a new revision.",
    quiet:"No reviewer action is available."};
  return `<div class="note ${state}"><b>${text[state]}</b><p>${changed?"Original route · "+names[r.original_route]+". ":""}${esc(r.reason)}</p></div>`;
}
function events(c,checked) {
  const ids=c.mapping.evidence_event_ids;
  return `<div class="between"><h3>Source events &nbsp; <small>${ids.length} cited / ${c.events.length} total</small></h3>
    <button id="jump">Find cited event ↓</button></div>
    <div class="scroll"><table><thead><tr><th>${token?"Check":"Checked"}</th><th>UTC</th><th>Event ID</th><th>Account</th><th>Outcome</th><th>Reason</th></tr></thead>
    <tbody>${c.events.map(e=>{
      const cited=ids.includes(e.event_id);
      return `<tr class="${cited?"cited":""}" tabindex="-1"><td>${token?
        `<input type="checkbox" aria-label="Checked ${esc(e.event_id)}" value="${esc(e.event_id)}">`:checked.includes(e.event_id)?"✓":"–"} ${cited?"Cited":""}</td>
        <td>${esc(e.timestamp.slice(11,-1))}</td><td class="code">${esc(e.event_id)}</td><td>${esc(e.account_id)}</td><td>${esc(e.outcome)}</td><td>${esc(e.failure_reason||(e.outcome==="failure"?"Missing":"—"))}</td></tr>`;
    }).join("")}</tbody></table></div>`;
}
function historyHtml(items) {
  if(!items.length)return "";
  return `<hr><h3>Decision history · ${items.length}</h3>`+items.slice().reverse().map(d=>`<div class="decision">
    <div class="between"><b>${actions[d.decision]} · Revision ${d.revision}</b><small>${esc(d.analyst)} · ${esc(d.decided_at_utc)}</small></div>
    <small>${names[d.from_state]} → ${names[d.to_state]}</small><p>${esc(d.reason)}</p>
    <details><summary>Checked events and record ID</summary><p class="code">${d.checked_event_ids.map(esc).join(" · ")}</p><code>${esc(d.record_sha256)}</code></details></div>`).join("");
}
function form(c,state) {
  const choices=state==="monitor_only"?["escalate"]:["request_evidence","accept","reject"];
  return `<form id="form">
    <h3>${state==="monitor_only"?"Optional escalation":"Record a decision"}</h3>
    <div class="hint">Select at least one cited event above. Acceptance requires every citation and a proposal.</div>
    <div class="signals"><label>Reviewer alias<input id="analyst" maxlength="48" required value="${esc(analyst)}"></label>
    <label>Action<select id="action">${choices.map(d=>`<option value="${d}" ${d==="accept"&&!c.mapping.technique_id?"disabled":""}>${actions[d]}</option>`).join("")}</select></label></div>
    <label>Rationale<textarea id="reason" required minlength="12" maxlength="1000" placeholder="Which events informed this decision? What uncertainty remains?"></textarea></label>
    <div class="between"><button class="submit" type="submit">${state==="monitor_only"?"Escalate for human review":"Save decision"}</button><span class="hint">Local SQLite · history retained</span></div>
    </form>`;
}
function inspect(r,message) {
  const c=byId.get(key(r)), items=historyOf(r), d=items.at(-1), state=current(r);
  const proposal=c?.mapping.technique_id;
  $("review").innerHTML=`<div class="between"><h2>${esc(r.source_id)}</h2>${pill(state)}</div>
    <div class="sub">${r.start_utc.slice(0,10)} &nbsp; · &nbsp; ${clock(r.start_utc)}–${clock(r.end_exclusive_utc)} UTC &nbsp; · &nbsp; ${r.event_count} events &nbsp; · &nbsp; ${r.alert_ids.length} alert IDs</div>
    ${note(r)}
    <div class="signals">${signal(r,"logistic_regression","Logistic regression")}${signal(r,"failed_login_count","Failure count")}</div>
    ${c?`<div class="mapping"><h3>ATT&amp;CK &nbsp; / &nbsp; ${proposal?"T1110 · Brute Force proposed":"Insufficient evidence"}</h3><p>${esc(c.mapping.rationale)}</p>
      <small>${proposal?"Repeated credential guessing is one possible explanation. The logs alone cannot prove intent.":"No technique assigned. The detection score does not establish a technique."}</small></div>`:""}
    <details><summary>Trace IDs${c?" and model contributions":""}</summary><p>Run &nbsp; <code>${esc(r.scenario_run_id)}</code></p><p>Window &nbsp; <code>${esc(key(r))}</code></p>
      ${r.alert_ids.map(id=>`<p>Alert &nbsp; <code>${esc(id)}</code></p>`).join("")}
      ${c?`<p>Signed contributions to model log-odds, relative to training means. Intercept ${c.explanation.intercept.toFixed(4)}. Total ${c.explanation.log_odds.toFixed(4)}.</p>
      <div class="scroll"><table><thead><tr><th>Feature</th><th>Value</th><th>Contribution</th></tr></thead><tbody>
      ${Object.entries(c.explanation.contributions).sort((a,b)=>Math.abs(b[1])-Math.abs(a[1])).map(([k,v])=>`<tr><td>${esc(k)}</td><td>${esc(c.features[k])}</td><td>${v.toFixed(4)}</td></tr>`).join("")}</tbody></table></div>`:""}</details>
    <div id="feedback" role="status">${esc(message)}</div>
    ${c?`${historyHtml(items)}<hr>${events(c,d?.checked_event_ids||[])}${token?form(c,state):'<div class="hint">Read-only snapshot. Start the local server to record your own decisions.</div>'}`:""}`;
  let jump=0;
  if(c)$("jump").onclick=()=>{
    const all=document.querySelectorAll("tr.cited"), el=all[jump++%all.length];
    el.focus(); el.scrollIntoView({block:"center"});
  };
  if(c&&token)$("form").onsubmit=ev=>save(ev,c,items.length);
}
async function save(ev,c,revision){
  ev.preventDefault();
  if(busy)return;
  busy=true;
  const button=document.querySelector(".submit");
  analyst=$("analyst").value.trim();
  const body={batch_id:s.batch_id,window_id:key(c),revision,analyst,decision:$("action").value,reason:$("reason").value.trim(),
    checked_event_ids:[...document.querySelectorAll("tr input:checked")].map(b=>b.value)};
  button.disabled=true; $("feedback").textContent="Saving…";
  try {
    const res=await fetch("/decision",{method:"POST",headers:{"Content-Type":"application/json","X-Review-Token":token},body:JSON.stringify(body)});
    const saved=await res.json();
    if(!res.ok)throw Error(saved.error);
    data.history.push(saved);
    $("lane").value="all"; $("search").value="";
    draw("Saved revision "+saved.revision+" · "+names[saved.to_state]);
  }catch(e){
    $("feedback").textContent=e.message;
    $("feedback").className="error";
  }finally{
    busy=false; button.disabled=false;
    $("feedback").scrollIntoView({block:"center"});
  }
}
$("download").onclick=()=>{
  const state=rows.map(r=>({...r,current_state:current(r),revision:historyOf(r).length}));
  const snapshot={summary:s,mode:token?"live":replay?"scripted":"scan",routes:state,history:records()};
  const link=document.createElement("a");
  link.href=URL.createObjectURL(new Blob([JSON.stringify(snapshot,null,2)],{type:"application/json"}));
  link.download="decisions-"+s.batch_id.slice(0,10)+".json";
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),2000);
};
if(replay)go(0);else draw();
