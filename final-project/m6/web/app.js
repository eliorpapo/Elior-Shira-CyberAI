"use strict";
const $ = (id) => document.getElementById(id);
const {
  summary: s,
  cases,
  history: log,
  token,
} = JSON.parse($("packet").textContent);
const live = !!token;
const escapeMap = {
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;",
};
const esc = (v) => String(v).replace(/[&<>"']/g, (c) => escapeMap[c]);
const ml = "logistic_regression",
  base = "failed_login_count";
const actions = {
  accept: "Accepted",
  reject: "Challenged",
  request_evidence: "Evidence requested",
};
const status = (r) =>
  '<span class="tag ' +
  { accept: "ok", reject: "no", request_evidence: "hold" }[r.decision] +
  '">' +
  actions[r.decision] +
  "</span>";
const reviews = (key) => log.filter((r) => r.window_id === key);
const seen = (key) => reviews(key).at(-1);
const time = (iso) => esc(iso.substring(11, 19));
const badge = (c) =>
  c.mapping.technique_id
    ? '<span class="tag">T1110 proposed</span>'
    : '<span class="tag hold">Evidence gap</span>';
const defaults = cases.some((c) => c.lane === "priority") ? "priority" : "all";
$("lane").value = defaults;
let current = null,
  page = 0,
  analyst = "",
  busy = false;
const drafts = new Map();
$("mode").textContent = live
  ? "Local session"
  : log.length
    ? "Scripted replay"
    : "Read-only scan";
$("how").textContent = live
  ? "Local SQLite history · Check the records you reviewed"
  : "Read-only · Run python3 run.py serve to record a decision";
$("batch").textContent =
  "Batch " +
  s.batch_id.slice(0, 12) +
  "  /  " +
  s.runs +
  " runs  /  " +
  s.comparison_only +
  " count only";
function updateStats() {
  const reviewed = new Set(log.map((r) => r.window_id)).size;
  $("stats").innerHTML = [
    [s.events, "Events"],
    [s.windows, "Windows"],
    [s.alerts, "Alerts"],
    [s.priority_cases, "Priority"],
    [reviewed + "/" + s.cases, "Reviewed"],
  ]
    .map(([n, l]) => "<div><b>" + n + "</b><small>" + l + "</small></div>")
    .join("");
  $("download").disabled = !log.length;
}
function visible() {
  const search = $("search").value.trim().toLowerCase(),
    lane = $("lane").value;
  return cases.filter(
    (c) =>
      (lane === "all" ||
        lane === c.lane ||
        (lane === "open" && !seen(c.window_id)) ||
        (lane === "waiting" &&
          seen(c.window_id)?.decision === "request_evidence")) &&
      (!search ||
        c.window_id.toLowerCase().includes(search) ||
        c.events.some(
          (e) =>
            e.event_id.toLowerCase().includes(search) ||
            e.account_id.toLowerCase().includes(search),
        )),
  );
}
function list(reset) {
  const records = visible();
  if (reset) {
    page = 0;
    current = records[0] || null;
  }
  $("total").textContent = records.length;
  const rows = records.slice(page * 25, page * 25 + 25);
  $("queue").innerHTML =
    rows
      .map((c, i) => {
        const r = seen(c.window_id);
        return (
          '<button class="case ' +
          (c === current ? "selected" : "") +
          '" data-index="' +
          i +
          '" aria-pressed="' +
          (c === current) +
          '">' +
          '<div class="source">' +
          esc(c.source_id) +
          '</div><div class="line"><span>' +
          time(c.start_utc) +
          " UTC</span><span>" +
          c.event_count +
          " events</span></div>" +
          (r ? status(r) : badge(c)) +
          "</button>"
        );
      })
      .join("") || '<div class="help">No matching cases.</div>';
  $("queue")
    .querySelectorAll("button")
    .forEach(
      (b) =>
        (b.onclick = () => {
          if (busy) return;
          saveDraft();
          current = rows[Number(b.dataset.index)];
          list(false);
          detail();
          if (innerWidth < 761) $("detail").scrollIntoView();
        }),
    );
  $("nav").innerHTML = "";
  if (records.length > 25) {
    $("nav").innerHTML =
      '<button id="prev">Previous</button><small>' +
      (page + 1) +
      " / " +
      Math.ceil(records.length / 25) +
      '</small><button id="next">Next</button>';
    $("prev").disabled = !page;
    $("next").disabled = (page + 1) * 25 >= records.length;
    for (const [id, step] of [
      ["prev", -1],
      ["next", 1],
    ])
      $(id).onclick = () => {
        if (busy) return;
        saveDraft();
        page += step;
        current = records[page * 25];
        list(false);
        detail();
        $("queue").scrollTop = 0;
      };
  }
}
function saveDraft() {
  if (!current || !$("reason")) return;
  analyst = $("analyst").value;
  drafts.set(current.window_id, {
    reason: $("reason").value,
    decision: $("action").value,
    ids: checked(),
  });
}
function checked() {
  return Array.from(document.querySelectorAll("input.event:checked")).map(
    (x) => x.value,
  );
}
function score(c, m) {
  const val = c.scores[m],
    limit = s.thresholds[m],
    scale = m === ml ? 1 : Math.max(limit + 3, val);
  return (
    '<div class="score"><div class="line"><b>' +
    (m === ml ? "Logistic regression" : "Failure count") +
    '</b><span class="sub">' +
    (c.flags[m] ? "Flagged" : "Quiet") +
    "</span></div>" +
    "<strong>" +
    (m === ml ? val.toFixed(8) : val) +
    '</strong><div class="track"><div class="bar" style="width:' +
    (100 * val) / scale +
    '%"></div><span class="tick" style="left:' +
    (100 * limit) / scale +
    '%"></span></div>' +
    '<div class="sub">Cutoff ≥ ' +
    limit +
    "</div></div>"
  );
}
function detail() {
  const c = current;
  if (!c) {
    $("detail").innerHTML =
      '<div class="panel blank"><h2>No flagged windows in this view</h2><p>Check the filter or search term. Quiet windows do not require review.</p></div>';
    $("review").hidden = true;
    return;
  }
  $("review").hidden = false;
  const m = c.mapping,
    gap = !m.technique_id,
    entries = reviews(c.window_id);
  const d = drafts.get(c.window_id) || { ids: [], reason: "", decision: "" };
  const terms = Object.entries(c.explanation.contributions).sort(
    (a, b) => Math.abs(b[1]) - Math.abs(a[1]),
  );
  const why = terms
    .map(
      ([k, v]) =>
        "<tr><td>" +
        esc(k.replaceAll("_", " ")) +
        "</td><td>" +
        Number(c.features[k].toFixed(4)) +
        "</td><td>" +
        (v > 0 ? "+" : "") +
        v.toFixed(4) +
        "</td></tr>",
    )
    .join("");
  const rows = c.events
    .map((e) => {
      const cited = m.evidence_event_ids.includes(e.event_id);
      const pick = live
        ? '<input type="checkbox" class="event" value="' +
          esc(e.event_id) +
          '" aria-label="Checked ' +
          esc(e.event_id) +
          '" ' +
          (d.ids.includes(e.event_id) ? "checked" : "") +
          ">"
        : entries.at(-1)?.checked_event_ids.includes(e.event_id)
          ? '<span class="marked">✓</span>'
          : "";
      const same = e.account_id.startsWith(c.source_id + "-")
        ? e.account_id.slice(c.source_id.length + 1)
        : e.account_id;
      return (
        '<tr class="' +
        (cited ? "cited" : "") +
        '"><td>' +
        pick +
        '</td><td class="time">' +
        esc(e.timestamp.slice(11, -1)) +
        "<small>" +
        esc(e.event_id) +
        "</small></td>" +
        '<td title="' +
        esc(e.account_id) +
        '">' +
        esc(same) +
        "</td><td>" +
        esc(e.outcome) +
        "<small>" +
        (e.failure_reason
          ? esc(e.failure_reason.replaceAll("_", " "))
          : e.outcome === "failure"
            ? '<b class="warn">Reason missing</b>'
            : "—") +
        "</small></td>" +
        '<td class="marked">' +
        (cited ? "Cited" : "") +
        "</td></tr>"
      );
    })
    .join("");
  $("detail").innerHTML =
    '<section class="panel casehead"><div class="line"><h2>' +
    esc(c.source_id) +
    "</h2>" +
    badge(c) +
    "</div>" +
    '<p class="sub">' +
    esc(c.start_utc.slice(0, 10)) +
    " · " +
    time(c.start_utc) +
    " – " +
    time(c.end_exclusive_utc) +
    " UTC, end excluded</p>" +
    '<div class="scores">' +
    score(c, ml) +
    score(c, base) +
    "</div>" +
    '<div class="mapping ' +
    (gap ? "amber" : "") +
    '"><h3>' +
    (gap ? "Insufficient evidence for attribution" : "T1110 · Brute Force") +
    "</h3><p>" +
    esc(m.rationale) +
    "</p></div>" +
    "<details><summary>Why this score? View feature contributions</summary><p>Each signed term moves the model’s log-odds relative to its training mean. The logistic score ranks windows. It does not prove a technique.</p>" +
    "<table><thead><tr><th>Feature</th><th>Value</th><th>Log-odds term</th></tr></thead><tbody>" +
    why +
    "</tbody></table>" +
    "<p>Intercept " +
    c.explanation.intercept.toFixed(4) +
    " · Total " +
    c.explanation.log_odds.toFixed(4) +
    "</p></details>" +
    "<details><summary>Trace " +
    c.alert_ids.length +
    " alert ID" +
    (c.alert_ids.length > 1 ? "s" : "") +
    " and source records</summary><pre>" +
    esc(c.alert_ids.join("\n\n")) +
    "</pre>" +
    "<p>Complete normalized records, including full account IDs</p><pre>" +
    esc(JSON.stringify(c.events, null, 2)) +
    "</pre></details></section>" +
    '<section class="panel"><div class="evidence"><div class="line"><h2>Source events</h2><span class="sub">' +
    m.evidence_event_ids.length +
    " cited / " +
    c.events.length +
    " total</span></div>" +
    "<p>" +
    (live
      ? "Check records you inspected. "
      : "Checks show the saved selections. ") +
    'Cited rows are shaded.</p><button id="jump">Go to first citation ↓</button></div>' +
    "<table><thead><tr><th>✓</th><th>Time / event ID</th><th>Account</th><th>Outcome</th><th>Link</th></tr></thead><tbody>" +
    rows +
    "</tbody></table></section>";
  $("jump").onclick = () => {
    const row = document.querySelector("tr.cited");
    row.scrollIntoView({ block: "center" });
    row.tabIndex = -1;
    row.focus({ preventScroll: true });
  };
  const historyHtml = entries
    .slice()
    .reverse()
    .map(
      (r) =>
        '<div class="decision">' +
        status(r) +
        "<p>" +
        esc(r.reason) +
        '</p><div class="sub">' +
        esc(r.analyst) +
        " · Revision " +
        r.revision +
        '</div><div class="sub">' +
        esc(r.decided_at_utc) +
        " · " +
        r.checked_event_ids.length +
        " checked</div><details><summary>Checked events</summary><pre>" +
        esc(r.checked_event_ids.join("\n")) +
        "</pre></details></div>",
    )
    .join("");
  $("review").innerHTML =
    "<h2>" +
    (live
      ? "Analyst decision"
      : entries.length
        ? "Scripted decision"
        : "Review status") +
    "</h2>" +
    "<p>" +
    (live
      ? "Review the cited events and explain your decision. The original recommendation stays on record."
      : entries.length
        ? "Illustrative review with a fixed time. No human rating was collected."
        : "Awaiting review. Open the local session to record a decision.") +
    "</p>" +
    (live
      ? '<form id="form"><label class="field" for="analyst">Reviewer alias</label><input id="analyst" required maxlength="48" placeholder="Your alias">' +
        '<label class="field" for="action">Decision</label><select id="action" required><option value="">Choose a decision</option><option value="accept" ' +
        (gap ? "disabled" : "") +
        '>Accept proposal</option><option value="reject">Challenge / reject</option><option value="request_evidence">Request more evidence</option></select>' +
        '<label class="field" for="reason">Rationale</label><textarea id="reason" required minlength="12" maxlength="1000" placeholder="Which records support your decision? What remains uncertain?"></textarea>' +
        '<div class="sub" id="rule">' +
        (gap
          ? "There is no technique to accept. Check a cited event."
          : "Check all cited events to accept, or at least one to challenge or request evidence.") +
        "</div>" +
        '<button class="submit" type="submit">' +
        (entries.length ? "Save new revision" : "Save decision") +
        '</button></form><div role="status" id="feedback"></div>'
      : "") +
    (live && entries.length ? "<h3>Saved history</h3>" : "") +
    historyHtml +
    '<div class="reviewnote">A request for evidence stays open. No decision changes a detector output or blocks an account.</div>';
  if (live) {
    $("analyst").value = analyst;
    $("reason").value = d.reason;
    $("action").value = d.decision;
    const updateEvidence = () => {
      const n = checked().filter((id) =>
        m.evidence_event_ids.includes(id),
      ).length;
      $("jump").textContent =
        "Go to first citation ↓  ·  " +
        n +
        " of " +
        m.evidence_event_ids.length +
        " checked";
      if (!busy && $("feedback").textContent.startsWith("Inspect"))
        $("feedback").textContent = "";
    };
    document
      .querySelectorAll("input.event")
      .forEach((b) => (b.onchange = updateEvidence));
    updateEvidence();
    $("form").onsubmit = (e) => {
      e.preventDefault();
      submit(c, entries.length);
    };
  }
}
async function submit(c, revision) {
  if (busy) return;
  const info = $("feedback");
  info.className = "";
  info.textContent = "Saving…";
  const payload = {
    batch_id: s.batch_id,
    window_id: c.window_id,
    revision,
    analyst: $("analyst").value,
    decision: $("action").value,
    reason: $("reason").value,
    checked_event_ids: checked(),
  };
  function lock(v) {
    busy = v;
    document
      .querySelectorAll(
        "#form input,#form textarea,#form select,#form button,input.event,#search,#lane",
      )
      .forEach((n) => (n.disabled = v));
  }
  lock(true);
  try {
    const reply = await fetch("/decision", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Review-Token": token },
      body: JSON.stringify(payload),
    });
    const item = await reply.json();
    if (!reply.ok) {
      info.textContent = item.error;
      return;
    }
    log.push(item);
    drafts.delete(c.window_id);
    analyst = item.analyst;
    if (["open", "waiting"].includes($("lane").value)) $("lane").value = c.lane;
    page = Math.max(0, Math.floor(visible().indexOf(c) / 25));
    list(false);
    detail();
    updateStats();
    $("feedback").className = "good";
    $("feedback").textContent =
      "Saved revision " + item.revision + " to local history.";
  } catch (e) {
    info.textContent = "Save status unknown. Reload to verify before retrying.";
  } finally {
    lock(false);
  }
}
function filter() {
  if (!busy) {
    saveDraft();
    list(true);
    detail();
  }
}
$("search").oninput = filter;
$("lane").onchange = filter;
$("download").onclick = () => {
  const blob = new Blob([JSON.stringify({ batch: s, history: log }, null, 2)], {
    type: "application/json",
  });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "review-" + s.batch_id.slice(0, 12) + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1500);
};
list(true);
detail();
updateStats();
