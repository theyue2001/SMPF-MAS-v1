"use strict";
// One-entry intake: files -> automatic validation -> researcher confirmation -> Stage 1.
// Uses the helpers of app.js ($, api, esc, msg, guard, store, loadSidebar, selectRun). No inline styles/handlers (CSP).
const IN = {summary: null, mappings: [], cases: []};
const LEVEL_LABEL = {blocking: "阻擋", warning: "警告", info: "資訊"};
const VSTATUS = {pass: "通過", pass_with_warnings: "通過（有警告）", blocked: "未通過"};
const TSTATUS = {pass: "通過", fail: "失敗", not_run: "未執行"};
const vbadge = s => `<span class="badge ${s === "pass" ? "pass" : s === "blocked" || s === "fail" ? "blocked" : "awaiting_human"}">${esc(VSTATUS[s] || TSTATUS[s] || s)}</span>`;

async function openIntake() {
  const data = await api("/api/intake");
  IN.mappings = data.mappings; IN.cases = data.cases;
  $("#run-empty").classList.add("hidden");
  $("#run-view").classList.add("hidden");
  const v = $("#intake-view");
  v.classList.remove("hidden");
  v.innerHTML = intakeForm();
  bindIntakeForm();
  if (IN.summary) renderIntakeSummary(IN.summary);
}

function pickField(id, label, want, exts) {
  return `<label>${esc(label)}<span class="pickrow"><input type="text" id="${id}">
    <button type="button" class="ghost" data-pick="${id}" data-want="${want}" data-exts="${exts}">瀏覽…</button></span></label>`;
}

// ---- server-side file picker (a browser file input cannot reveal real paths; the server lists folders, names only)
const PK = {path: "", parent: null, sel: null, want: "file", exts: [], input: null};
function ensurePicker() {
  let m = $("#picker");
  if (m) return m;
  m = document.createElement("div");
  m.id = "picker"; m.className = "modal hidden";
  m.innerHTML = `<div class="modal-card"><h3 id="pk-title">選擇檔案</h3><div id="pk-path" class="pathbar"></div>
    <div class="actions"><button type="button" id="pk-up" class="ghost small">↑ 上一層</button><button type="button" id="pk-roots" class="ghost small">磁碟機／常用位置</button></div>
    <ul id="pk-list" class="pk-list"></ul>
    <div class="actions"><button type="button" id="pk-choose" disabled>選擇</button><button type="button" id="pk-cancel" class="ghost">取消</button></div></div>`;
  document.body.appendChild(m);
  $("#pk-cancel").addEventListener("click", () => m.classList.add("hidden"));
  $("#pk-up").addEventListener("click", guard(() => browse(PK.parent || "")));
  $("#pk-roots").addEventListener("click", guard(() => browse("")));
  $("#pk-choose").addEventListener("click", () => {
    const v = PK.want === "dir" ? PK.path : PK.sel;
    if (!v) return;
    PK.input.value = v; m.classList.add("hidden");
  });
  $("#pk-list").addEventListener("click", guard(async e => {
    const li = e.target.closest("li[data-path]");
    if (!li) return;
    if (li.dataset.type === "dir") return browse(li.dataset.path);
    PK.sel = li.dataset.path;
    $$("#pk-list li").forEach(x => x.classList.toggle("sel", x === li));
    $("#pk-choose").disabled = false;
  }));
  $("#pk-list").addEventListener("dblclick", e => {
    const li = e.target.closest("li[data-type=file]");
    if (li) { PK.input.value = li.dataset.path; m.classList.add("hidden"); }
  });
  return m;
}
async function browse(path) {
  const r = await api("/api/fs/list", {path, want: PK.want, exts: PK.exts});
  PK.path = r.path; PK.parent = r.parent; PK.sel = null;
  $("#pk-path").textContent = r.path || "（請選擇磁碟機或常用位置）";
  $("#pk-up").disabled = !r.path;
  $("#pk-choose").disabled = PK.want === "dir" ? !r.path : true;
  $("#pk-choose").textContent = PK.want === "dir" ? "選擇此資料夾" : "選擇所點的檔案";
  const items = r.path ? r.entries : r.roots;
  $("#pk-list").innerHTML = (items.map(x => `<li data-path="${esc(x.path)}" data-type="${esc(x.type || "dir")}">${(x.type || "dir") === "dir" ? "📁" : "📄"} ${esc(x.name)}${x.size != null ? ` <span class="muted">${esc(Math.ceil(x.size / 1024))} KB</span>` : ""}</li>`).join("")
    || `<li class="muted">（此資料夾沒有符合的檔案或子資料夾）</li>`) + (r.truncated ? `<li class="muted">只顯示前 ${items.length} 項</li>` : "");
}
async function openPicker(btn) {
  const m = ensurePicker();
  PK.input = $("#" + btn.dataset.pick); PK.want = btn.dataset.want;
  PK.exts = btn.dataset.exts ? btn.dataset.exts.split(",") : [];
  $("#pk-title").textContent = PK.want === "dir" ? "選擇資料夾" : `選擇檔案（${PK.exts.map(x => "." + x).join(" ") || "任何類型"}）`;
  m.classList.remove("hidden");
  await browse(PK.input.value.trim());
}


// ---- identity map: build it from the questionnaire, and a local "who is who" view (names stay in this browser)
const WHO = {map: null, path: ""};
async function ensureWho() {
  const p = store.get("idmap");
  if (!p || (WHO.path === p && WHO.map)) return;
  try { WHO.map = (await api("/api/identity/lookup", {path: p})).who; WHO.path = p; } catch (e) { WHO.map = null; }
}
function whoLabel(pid) {
  if (!pid) return "";
  const n = WHO.map && WHO.map[pid];
  return n && n.length ? `${pid}（${n[0]}）` : pid;
}
function openModal(id, html) {
  let m = $("#" + id);
  if (!m) { m = document.createElement("div"); m.id = id; m.className = "modal hidden"; document.body.appendChild(m); }
  m.innerHTML = `<div class="modal-card">${html}</div>`;
  m.classList.remove("hidden");
  return m;
}
async function showWho() {
  const path = $("#in-idmap").value.trim();
  if (!path) throw new Error("請先選擇身分對照表");
  const r = await api("/api/identity/lookup", {path});
  store.set("idmap", path); WHO.map = r.who; WHO.path = path;
  const rows = Object.entries(r.who).map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(v.join("、"))}</td></tr>`).join("");
  const m = openModal("who-modal", `<h3>誰是誰</h3><p class="note">只顯示在這個瀏覽器；不會寫進專案，也不會送給 Claude。</p>
    <div class="table-wrap"><table><tr><th>代號</th><th>姓名／別名</th></tr>${rows}</table></div>
    <div class="actions"><button type="button" id="who-close" class="ghost">關閉</button></div>`);
  $("#who-close").addEventListener("click", () => m.classList.add("hidden"));
}
async function openIdmapBuilder() {
  const m = openModal("idmap-modal", `<h3>從問卷自動建立身分對照表</h3>
    <p class="note">姓名只在你的電腦處理，檔案存到專案外（預設 使用者資料夾/SMPF_secure）。代號依列順序 P01、P02…；不會猜暱稱，問卷有暱稱欄請一併選。</p>
    <div class="form">
      ${pickField("ib-src", "問卷匯出檔（.csv UTF-8 或 .xlsx）", "file", "csv,xlsx")}
      <label>表頭所在列（第幾列，通常是 1）<input type="number" id="ib-row" min="1" value="1"></label>
      <div class="actions"><button type="button" id="ib-read" class="ghost">讀取欄位</button></div>
      <label>姓名欄（必選）<select id="ib-name"></select></label>
      <label>暱稱欄（選填）<select id="ib-alias"></select></label>
      <label>學號欄（選填）<select id="ib-sid"></select></label>
      <label>已有的參與者代號欄（選填；不選則自動編 P01…）<select id="ib-id"></select></label>
      <label>輸出檔完整路徑（選填；留空用預設位置，且不會覆蓋已存在的不同檔案）<input type="text" id="ib-out"></label>
      <div class="actions"><button type="button" id="ib-go" disabled>建立</button><button type="button" id="ib-close" class="ghost">關閉</button></div>
      <div id="ib-result"></div>
    </div>`);
  $$("[data-pick]", m).forEach(b => b.addEventListener("click", guard(() => openPicker(b))));
  $("#ib-close").addEventListener("click", () => m.classList.add("hidden"));
  $("#ib-read").addEventListener("click", guard(async () => {
    const r = await api("/api/identity/headers", {path: $("#ib-src").value.trim(), header_row: Number($("#ib-row").value) || 1});
    const opts = (blank) => `<option value="">${blank}</option>` + r.headers.map(h => `<option>${esc(h)}</option>`).join("");
    $("#ib-name").innerHTML = opts("（請選擇）"); $("#ib-alias").innerHTML = opts("（不用）");
    $("#ib-sid").innerHTML = opts("（不用）"); $("#ib-id").innerHTML = opts("（自動編號）");
    $("#ib-go").disabled = false;
    $("#ib-result").innerHTML = `<p class="note">共 ${esc(r.data_rows)} 列資料</p>`;
  }));
  $("#ib-go").addEventListener("click", guard(async () => {
    const name = $("#ib-name").value;
    if (!name) throw new Error("請選擇姓名欄");
    const r = await api("/api/identity/build", {source: $("#ib-src").value.trim(), header_row: Number($("#ib-row").value) || 1,
      name_column: name, alias_columns: [$("#ib-alias").value], student_id_column: $("#ib-sid").value,
      id_column: $("#ib-id").value, out: $("#ib-out").value.trim()});
    $("#in-idmap").value = r.out; store.set("idmap", r.out);
    $("#ib-result").innerHTML = `<div class="helpbox"><b>已建立</b>：${esc(r.participants)} 位（略過空白列 ${esc(r.skipped_blank_rows)}）<br>代號：${esc(r.participant_ids.join("、"))}<br>
      檔案：<code>${esc(r.out)}</code>（已填入「身分對照表」欄）<br><span class="note">${esc(r.note)}</span></div>`;
    await ensureWho();
  }));
}

function intakeForm() {
  const maps = IN.mappings.map(m => `<option>${esc(m)}</option>`).join("");
  const done = IN.cases.map(c => `<li data-case="${esc(c.case_id)}"><b>${esc(c.case_id)}</b> ${vbadge(c.validation)} ${c.confirmed ? '<span class="badge pass">已確認</span>' : '<span class="badge awaiting_human">待確認</span>'}
    <span class="muted">證據 ${esc(c.evidence_included ?? "?")} 筆</span></li>`).join("") || `<li class="muted">尚無匯入紀錄</li>`;
  return `<div class="card"><h3>匯入研究資料</h3>
    <ol class="steps"><li>填寫 Google 表單（研究團隊）</li><li>下載回應 CSV／XLSX 並備妥附件</li><li class="cur">在此檢查（自動）</li><li>檢視摘要並確認</li><li>啟動第一階段</li></ol>
    <p class="note">離線處理，不連網、不呼叫 LLM。路徑填你電腦上的位置；身分對照表與原始檔保管庫必須放在專案資料夾外。</p>
    <div class="form">
      ${pickField("in-form", "表單回應匯出檔（.csv UTF-8 或 .xlsx）", "file", "csv,xlsx")}
      <label>欄位對應設定 <select id="in-mapping">${maps}</select></label>
      ${pickField("in-att", "附件清單（.json 或 .csv）", "file", "json,csv")}
      ${pickField("in-consent", "同意登錄（.json 或 .csv）", "file", "json,csv")}
      ${pickField("in-idmap", "身分對照表（專案資料夾外；研究資料必填）", "file", "json,csv")}
      <div class="actions"><button type="button" class="ghost small" id="in-idmap-build">沒有？從問卷自動建立…</button>
      <button type="button" class="ghost small" id="in-idmap-who">顯示誰是誰</button></div>
      ${pickField("in-vault", "原始檔保管庫資料夾（選填，專案資料夾外）", "dir", "")}
      <label>案例代碼（表單沒有此欄時填寫）<input type="text" id="in-case"></label>
      <label>資料列號（匯出檔有多列時填，1 = 第一列）<input type="number" id="in-row" min="1"></label>
      <label><input type="checkbox" id="in-replace"> 允許取代已確認的同案例資料（舊版會封存，不會刪除）</label>
      <div class="actions"><button id="in-check">檢查資料並建立資料包</button></div>
    </div></div>
    <div id="in-result"></div>
    <div class="card"><h3>已匯入的案例</h3><ul class="intake-list">${done}</ul></div>`;
}

function bindIntakeForm() {
  $("#in-idmap-build").addEventListener("click", guard(openIdmapBuilder));
  $("#in-idmap-who").addEventListener("click", guard(showWho));
  $$("[data-pick]").forEach(b => b.addEventListener("click", guard(() => openPicker(b))));
  $("#in-check").addEventListener("click", guard(async () => {
    const val = id => $(id).value.trim();
    const body = {form_export: val("#in-form"), mapping: val("#in-mapping"), attachment_manifest: val("#in-att"),
      consent_register: val("#in-consent"), identity_map: val("#in-idmap"), vault: val("#in-vault"),
      case_id: val("#in-case"), row: val("#in-row") ? Number(val("#in-row")) : null, replace: $("#in-replace").checked};
    $("#in-result").innerHTML = `<p class="muted">檢查中…</p>`;
    try {
      IN.summary = await api("/api/intake/check", body);
      if (body.identity_map) store.set("idmap", body.identity_map);
    } catch (e) { $("#in-result").innerHTML = ""; throw e; }
    renderIntakeSummary(IN.summary);
  }));
  $$(".intake-list li[data-case]").forEach(li => li.addEventListener("click", guard(async () => {
    IN.summary = await api(`/api/intake/${encodeURIComponent(li.dataset.case)}`);
    renderIntakeSummary(IN.summary);
  })));
}

function findingRow(f) {
  const cls = f.level === "blocking" ? "issue nw" : f.level === "warning" ? "issue" : "issue info";
  const extra = (f.where ? `（${esc(f.where)}）` : "") + (f.count ? ` ×${esc(f.count)}` : "");
  return `<div class="${cls}" title="${esc(f.code)}"><b>${esc(f.message)}</b>${extra}<div class="issue-body">怎麼辦：${esc(f.fix)}</div></div>`;
}

function renderIntakeSummary(s) {
  const box = $("#in-result");
  const p = s.project || {}, pa = s.participants || {}, a = s.attachments || {}, e = s.evidence || {}, au = s.authorization || {};
  const conf = s.confirmation || {confirmed: false};
  const yn = v => (v ? "是" : "否");
  const all = s.findings || [];
  const blocking = all.filter(f => f.level === "blocking"), warns = all.filter(f => f.level === "warning"), infos = all.filter(f => f.level === "info");
  const built = s.bundle_built !== false;
  let banner;
  if (!s.ready_to_confirm) {
    banner = `<div class="banner bad">還不能繼續：有 ${blocking.length || 1} 件事要先處理<small>修正來源檔案後，回到上一步重新檢查。</small></div>`;
  } else if (conf.confirmed) {
    banner = `<div class="banner ok">資料已確認，可以開始第一階段</div>`;
  } else if (warns.length) {
    banner = `<div class="banner warn">資料可以用，但有 ${warns.length} 件事請你看過並接受<small>沒問題就往下按「確認資料無誤」。</small></div>`;
  } else {
    banner = `<div class="banner ok">資料沒問題<small>請往下按「確認資料無誤」。</small></div>`;
  }
  const facts = built ? `<p>我讀到：<b>${esc(a.registered)}</b> 份附件、<b>${esc(e.included)}</b> 筆可分析的證據、<b>${esc(pa.in_evidence)}</b> 位受訪者的資料` +
    `${e.candidates > e.included ? `（另有 ${esc(e.candidates - e.included)} 筆因同意狀態或疑似個資沒有納入）` : ""}。</p>` : "";
  const todo = blocking.length ? `<div class="card"><h3>要先處理的事</h3>${blocking.map(findingRow).join("")}</div>` : "";
  const review = warns.length ? `<div class="card"><h3>請你看過的事</h3>${warns.map(findingRow).join("")}</div>` : "";
  const rows = (a.received || []).map(r => `<tr><td>${esc(r.source_id)}</td><td>${esc(r.source_type)}</td><td>${esc(r.format)}</td><td>${esc(r.processing_status)}</td>
    <td>${esc(r.consent_status)}</td><td class="num">${esc(r.evidence_included)} / ${esc(r.evidence_candidates)}</td></tr>`).join("");
  const details = built ? `<details class="card"><summary>看詳細資料（給想核對的人）</summary>
    <table><tr><th>研究主題</th><td>${esc(p.topic || "—")}</td><th>設計標的</th><td>${esc(p.design_target || "—")}</td></tr>
    <tr><th>目標族群</th><td>${esc(p.population || "—")}</td><th>資料分類</th><td>${esc(p.data_classification || "")}（${esc(p.case_type || "")}）</td></tr>
    <tr><th>參與者人數</th><td>表單回報 ${pa.reported ?? "未填"}；證據涵蓋 ${esc(pa.in_evidence)}</td>
    <th>授權（研究團隊聲明）</th><td>去識別化 ${yn(au.deidentified)}／研究用途 ${yn(au.research_use_approved)}／外部 AI 處理 ${yn(au.external_ai_processing_approved)}</td></tr>
    <tr><th>資料驗證</th><td>${vbadge(s.validation.status)}（阻擋 ${s.validation.blocking}、警告 ${s.validation.warnings}）</td>
    <th>證據追溯</th><td>${vbadge(s.traceability.status)}${s.traceability.status !== "not_run" ? `（檢查 ${esc(s.traceability.evidence_checked)} 筆）` : ""}</td></tr></table>
    <h4>附件</h4><table><tr><th>來源</th><th>類型</th><th>格式</th><th>狀態</th><th>同意</th><th>證據（納入／候選）</th></tr>${rows}</table>
    ${infos.length ? `<h4>其他說明</h4>${infos.map(findingRow).join("")}` : ""}
    <p class="note">案例代碼：${esc(s.case_id || "")}。系統不會補造、推測或自動修正任何缺漏。</p></details>` : "";
  const canConfirm = s.ready_to_confirm && !conf.confirmed;
  const tail = conf.confirmed
    ? `<div class="card"><h3>已確認</h3><p>${esc(conf.confirmed_by || "")}｜${esc(conf.confirmed_at || "")}</p>
       ${Object.entries(conf.explanations || {}).map(([k, v]) => `<p>你寫的說明：${esc(v)}</p>`).join("")}
       ${s.case_path ? startForm(s) : `<p class="warnbox">此資料包不在專案資料夾內，請改用 CLI 建立執行。</p>`}</div>`
    : canConfirm ? `<div class="card"><h3>確認</h3>
       <div class="form"><label>你的名字或代號<input type="text" id="cf-id" value="${esc(store.get("reviewer_id"))}"></label>
       <label>你的角色（例如：研究主持人）<input type="text" id="cf-role" value="${esc(store.get("reviewer_role"))}"></label>
       ${(s.explanations_required || []).map(c => `<label>請說明（必填）：${esc((all.find(f => f.code === c) || {}).message || c)}
         <textarea data-explain="${esc(c)}" rows="2"></textarea></label>`).join("")}
       ${warns.length ? `<label class="inline block"><input type="checkbox" id="cf-ack"> 我看過上面 ${warns.length} 件事，接受它們</label>` : ""}
       <input type="hidden" id="cf-note" value="">
       <div class="actions"><button id="cf-go">確認資料無誤</button></div></div>
       <p class="note">確認會留下紀錄；之後資料包若被改動，確認就失效。確認後才能開始第一階段。</p></div>` : "";
  box.innerHTML = banner + `<div class="card">${facts}${built && p.topic ? `<p>研究主題：${esc(p.topic)}</p>` : ""}</div>` + todo + review + details + tail;
  $("#cf-go")?.addEventListener("click", guard(confirmIntake));
  $("#st-go")?.addEventListener("click", guard(startStage1));
}

async function confirmIntake() {
  const s = IN.summary;
  const rid = $("#cf-id").value.trim(), role = $("#cf-role").value.trim();
  if (!confirm(`以 ${role}/${rid} 身分確認案例 ${s.case_id} 的資料？確認紀錄不可刪除。`)) return;
  const explanations = {};
  $$("[data-explain]").forEach(t => { explanations[t.dataset.explain] = t.value.trim(); });
  if (Object.values(explanations).some(v => !v)) throw new Error("請為每個標示「必填」的警告寫下說明");
  IN.summary = await api("/api/intake/confirm", {case_id: s.case_id, reviewer_id: rid, reviewer_role: role,
    acknowledge_warnings: !!$("#cf-ack")?.checked, note: $("#cf-note").value.trim(), explanations});
  store.set("reviewer_id", rid); store.set("reviewer_role", role);
  renderIntakeSummary(IN.summary);
  await loadSidebar();
  msg("已確認；可以建立第一階段執行", true);
}

function startForm(s) {
  return `<h3>開始分析</h3><div class="form"><p>預設使用「完整 MAS（B1）＋ Claude Code 子代理」。</p>
    <details><summary>進階選項（做 A/B 比較才需要改）</summary>
    <label>實驗條件<select id="st-cond"><option value="B1">B1 完整 MAS</option><option value="B2">B2 MAS（關閉補充記憶查詢）</option><option value="A">A 單一 LLM 基準</option></select></label>
    <label>語意後端<select id="st-backend"><option value="claude_code">Claude Code 子代理（任務封包）</option><option value="none">無（代理一律 abstain）</option></select></label></details>
    <div class="actions"><button id="st-go">開始第一階段</button></div></div>`;
}

async function startStage1() {
  const s = IN.summary;
  const r = await api("/api/runs", {case: s.case_path, condition: $("#st-cond").value, backend: $("#st-backend").value});
  msg("已建立 " + r.run_id, true);
  await selectRun(r.run_id);
}

// the "匯入研究資料" button is bound by wizard.js (guided mode); openIntake() above is the advanced form
