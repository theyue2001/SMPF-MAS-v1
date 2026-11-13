"use strict";
const TOKEN = document.querySelector('meta[name="smpf-token"]').content;
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => Array.from(el.querySelectorAll(s));
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const num = (v, d = 3) => (typeof v === "number" ? (Number.isInteger(v) ? String(v) : v.toFixed(d)) : esc(v ?? ""));
const STATUS = {completed: "已完成", awaiting_human: "等你決策", awaiting_agent: "等子代理", failed: "失敗", blocked: "被擋下", pass: "通過",
  escalate_to_human: "需人工", abstain: "棄權", return_to_domain_agent: "退回代理", resolved: "已處理", open: "待處理"};
const badge = s => `<span class="badge ${esc(s)}">${esc(STATUS[s] || s)}</span>`;
const store = {
  get(k) { try { return localStorage.getItem("smpf." + k) || ""; } catch (e) { return ""; } },
  set(k, v) { try { localStorage.setItem("smpf." + k, v); } catch (e) { /* storage may be blocked */ } },
};
const LEVEL = {visceral: "本能", behavioral: "行為", reflective: "反思"};
const CAT = {form: "造形", function: "功能", use: "使用", emotion: "情感"};
const METHOD = {multiplicative_step12: "乘法式 M（Step 12）", weighted_additive_step13: "加權加法式 P（Step 13）"};
const S = {runId: null, tab: "overview", detail: null, cases: [], tabChosen: false, showAdv: false};

async function api(path, body) {
  const opt = body === undefined ? {} : {method: "POST", headers: {"Content-Type": "application/json", "X-SMPF-Token": TOKEN}, body: JSON.stringify(body)};
  const r = await fetch(path, opt);
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
function msg(text, ok) {
  const m = $("#msg");
  m.textContent = text; m.className = "msg " + (ok ? "ok" : "err");
  if (ok) setTimeout(() => m.classList.add("hidden"), 4000);
}
const guard = fn => async (...a) => { try { await fn(...a); } catch (e) { msg(e.message, false); } };

// ------------------------------------------------------------------ sidebar
async function loadSidebar() {
  S.cases = await api("/api/cases");
  $("#case-select").innerHTML = S.cases.filter(c => c.loadable && (!c.intake_confirmation_required || c.intake_confirmed)).map(c =>
    `<option value="${esc(c.path)}">${esc(c.case_id)}｜${esc(c.title)}（${esc(c.case_type)}）</option>`).join("");
  const cfgs = await api("/api/configs");
  $("#config-select").innerHTML = `<option value="">（互動式，不預先登錄）</option>` + cfgs.map(c => `<option>${esc(c)}</option>`).join("");
  noteCase();
  await loadRuns();
}
function noteCase() {
  const c = S.cases.find(x => x.path === $("#case-select").value);
  if (!c) return;
  $("#case-note").textContent = `證據 ${c.evidence} 筆；外部 AI 處理授權：${c.external_ai_processing_approved ? "是" : "否（Claude Code 子代理不會收到任何資料）"}` + (c.has_fixtures ? "；有預寫 fixture" : "");
}
async function loadRuns() {
  const runs = await api("/api/runs");
  $("#runs").innerHTML = runs.map(r => `<li data-run="${esc(r.run_id)}" class="${r.run_id === S.runId ? "sel" : ""}">
    <b>${esc(r.case_id)}</b> ${esc(r.condition)} ${badge(r.status)}<br><span class="muted">${esc(r.run_id)}｜${esc(r.backend)}｜${esc(r.phase || "")}</span></li>`).join("") || `<li class="muted">尚無執行</li>`;
}

// ------------------------------------------------------------------ run view
async function selectRun(id) {
  S.runId = id;
  S.detail = await api(`/api/runs/${id}`);
  if (!S.tabChosen && S.detail.status === "awaiting_human") S.tab = "review";   // go straight to what needs the person
  history.replaceState(null, "", `#run=${encodeURIComponent(id)}&tab=${S.tab}`);
  $("#run-empty").classList.add("hidden");
  $("#intake-view")?.classList.add("hidden");
  $("#run-view").classList.remove("hidden");
  renderHead();
  await renderTab();
  await loadRuns();
}
function renderHead() {
  const d = S.detail;
  $("#run-head").innerHTML = `<div class="card"><h3>${esc(d.case_meta.title)}（${esc(d.case_id)}）</h3>
    <div>${badge(d.status)} 階段 <b>${esc(d.phase)}</b>｜條件 ${esc(d.condition)}｜後端 ${esc(d.backend.type)}｜run_id <code>${esc(d.run_id)}</code></div>
    <div class="actions"><button id="btn-advance">推進（決定性步驟）</button>
    <button id="btn-export-draft" class="ghost">匯出草稿</button> <button id="btn-export-final" class="ghost">匯出正式成果</button>
    <label class="note"><input type="checkbox" id="chk-excerpts"> 匯出證據摘錄</label></div></div>`;
  $("#btn-advance").addEventListener("click", guard(async () => { S.detail = await api(`/api/runs/${S.runId}/advance`, {}); renderHead(); await renderTab(); msg("已推進", true); }));
  $("#btn-export-draft").addEventListener("click", guard(() => doExport(true)));
  $("#btn-export-final").addEventListener("click", guard(() => doExport(false)));
}
async function doExport(draft) {
  const r = await api(`/api/runs/${S.runId}/export`, {draft, include_excerpts: $("#chk-excerpts").checked});
  S.detail = await api(`/api/runs/${S.runId}`);
  renderHead(); await renderTab();
  msg(`已匯出（${r.status}，${r.page_size}，${r.pages} 頁）`, true);
}
async function renderTab() {
  $$("#tabs button[data-tab]").forEach(b => b.classList.toggle("active", b.dataset.tab === S.tab));
  const advActive = !!$(`#tabs button.adv[data-tab="${S.tab}"]`);
  $("#tabs").classList.toggle("show-adv", S.showAdv || advActive);
  $("#tabs-more").textContent = S.showAdv || advActive ? "收合 ▴" : "更多 ▾";
  const body = $("#tab-body");
  body.innerHTML = `<p class="muted">載入中…</p>`;
  body.innerHTML = await TABS[S.tab]();
  $$("table", body).forEach(t => { const w = document.createElement("div"); w.className = "table-wrap"; t.replaceWith(w); w.appendChild(t); });
  if (BIND[S.tab]) BIND[S.tab]();
}

const TABS = {
  async overview() {
    const d = S.detail;
    const acts = (d.next_actions || []).map(a => {
      if (a.type === "dispatch_subagent") return `<li>等待 Claude Code 子代理 <b>${esc(a.subagent)}</b>（${esc(a.task)}）${a.answered ? "：已回覆，可推進" : ""}<br><span class="muted">封包 <code>${esc(a.packet_path)}</code></span><br>在 Claude Code 執行：<code>/smpf-step ${esc(d.run_dir)}</code></li>`;
      if (a.type === "human_decision") return `<li>需要人工決策：${esc(a.gate)}（${esc(a.kind)}）→ 請到「人工審查」分頁</li>`;
      if (a.type === "export") return `<li>已完成，可匯出正式成果</li>`;
      return `<li>${esc(a.type)} <code>${esc(a.command || "")}</code></li>`;
    }).join("") || "<li class='muted'>無</li>";
    const ga = d.gate_attempts ? Object.entries(d.gate_attempts).map(([g, n]) => `<td>${esc(g)}：${n}</td>`).join("") : "";
    const files = (d.exports || []).map(f => `<li><a href="/api/runs/${esc(S.runId)}/files/${esc(f)}">${esc(f)}</a></li>`).join("") || "<li class='muted'>尚未匯出</li>";
    return `<div class="grid2"><div class="card"><h3>下一步</h3><ul>${acts}</ul></div>
      <div class="card"><h3>預期需要的人工輸入（協調代理預判）</h3><ul>${(d.anticipated || []).map(x => `<li>${esc(x)}</li>`).join("")}</ul></div></div>
      <div class="card"><h3>閘門檢核次數</h3><table><tr>${ga}</tr></table></div>
      <div class="card"><h3>正式交付檔案</h3><ul>${files}</ul><p class="note">正式版需 G4 完成且有設計團隊決策紀錄；草稿版有浮水印。</p></div>
      <div class="card"><h3>近期流程紀錄</h3><table><tr><th>時間</th><th>事件</th></tr>${(d.history || []).slice().reverse().map(h => `<tr><td>${esc(h.at)}</td><td>${esc(h.event)} ${esc(h.decision || "")}</td></tr>`).join("")}</table></div>`;
  },
  async review() {
    const rq = await api(`/api/runs/${S.runId}/requests`);
    const st = await api(`/api/runs/${S.runId}/stages`);
    S.stages = st;
    const open = rq.requests.filter(r => r.status !== "resolved");
    const forms = open.map(r => requestForm(r, st)).join("") || `<p class="muted">目前沒有待決請求。</p>`;
    const hist = rq.decisions.slice().reverse().map(h => `<tr><td>${esc(h.decided_at)}</td><td>${esc(h.request_id)}</td><td>${esc(h.decision)}</td><td>${esc(h.reviewer_role)} / ${esc(h.reviewer_id)}</td><td>${esc(h.rationale)}</td><td>${esc(h.channel || "")}</td></tr>`).join("");
    const help = open.length ? `<div class="helpbox"><b>怎麼做：</b>往下看每個待決請求 → 在「決策」選一個 → 填理由 → 按「送出決策」。不確定時選「暫停」。
      想要白話逐項說明，也可以回 Claude Code 請它產生 G1／G2 裁決報告，用一句話回覆即可。</div>` : "";
    return `${help}<div class="warnbox">每一筆決策都會以你填寫的審核人身分記錄於執行日誌（管道：ui），並在同一個 Gate 重新檢核。</div>${forms}
      <div class="card"><h3>決策紀錄</h3><table><tr><th>時間</th><th>請求</th><th>決策</th><th>角色／審核人</th><th>理由</th><th>管道</th></tr>${hist}</table></div>`;
  },
  async evidence() {
    const ev = await api(`/api/runs/${S.runId}/evidence`);
    if (typeof ensureWho === "function") await ensureWho();      // local who-is-who (names stay in this browser)
    return `<table><tr><th>ID</th><th>類型</th><th>來源</th><th>參與者／情境</th><th>同意</th><th>狀態</th><th>可分析</th><th>可送 Claude Code</th><th>疑似個資</th><th>摘錄</th><th>定位</th></tr>
      ${ev.map(e => `<tr><td>${esc(e.evidence_id)}</td><td>${esc(e.evidence_type)}</td><td>${esc(e.source_type)}</td><td>${esc(typeof whoLabel === "function" ? whoLabel(e.participant_id) : (e.participant_id || ""))} / ${esc(e.context_id || "")}</td>
      <td>${esc(e.consent_status)}</td><td>${esc(e.status)}</td><td>${e.usable ? "是" : "否：" + esc(e.reason)}</td><td>${e.sent_to_claude_code_allowed ? "是" : "否：" + esc(e.external_reason)}</td>
      <td>${esc((e.pii_flags || []).join(", "))}</td><td>${esc(e.text)}</td><td><code>${esc(e.source_locator || "")}</code></td></tr>`).join("")}</table>`;
  },
  async needs() {
    const st = await api(`/api/runs/${S.runId}/stages`);
    const ctx = st.stage1_context_analysis, nd = st.stage1_needs, ap = st.approved_G1;
    if (!nd) return `<p class="muted">第一階段尚未產出。</p>`;
    const ok = new Set(ap ? ap.approved_need_ids : []), ex = new Set(ap ? ap.excluded_need_ids : []);
    return `<div class="card"><h3>情境摘要（情境分析代理）</h3><table><tr><th>情境</th><th>Evidence</th><th>摘要</th></tr>
      ${(ctx ? ctx.context_summaries : []).map(c => `<tr><td>${esc(c.context_id)}</td><td>${esc(c.evidence_ids.join(", "))}</td><td>${esc(c.summary ?? "（未產生）")}</td></tr>`).join("")}</table>
      ${ctx && ctx.data_gaps.length ? `<p>資料缺口：${esc(ctx.data_gaps.join("；"))}</p>` : ""}</div>
      <div class="card"><h3>使用者需求 UR（需求結構化代理；狀態 ${esc(nd.status)}）</h3><table><tr><th>UR</th><th>描述</th><th>經驗層次</th><th>設計面向</th><th>次分類</th><th>Evidence</th><th>代理狀態</th><th>G1</th></tr>
      ${nd.needs.map(n => `<tr><td>${esc(n.need_id)}</td><td>${esc(n.text)}</td><td>${esc(LEVEL[n.experience_level] || n.experience_level)}</td><td>${esc(CAT[n.design_category] || n.design_category)}</td>
      <td>${esc([...(n.secondary_levels || []).map(x => LEVEL[x] || x), ...(n.secondary_categories || []).map(x => CAT[x] || x)].join(", "))}</td><td>${esc((n.evidence_ids || []).join(", "))}</td><td>${esc(n.status)}</td>
      <td>${ok.has(n.need_id) ? "核准" : ex.has(n.need_id) ? "排除" : "—"}</td></tr>`).join("")}</table>
      <p class="note">合併／拆分紀錄：${esc(JSON.stringify(nd.dedup_review))}</p></div>`;
  },
  async qfd() {
    const st = await api(`/api/runs/${S.runId}/stages`);
    const env = st.stage2_requirements, c = st.stage2_qfd_calc;
    if (!env) return `<p class="muted">第二階段尚未產出。</p>`;
    const drs = env.requirements.map(r => r.requirement_id);
    const k = {}; (c ? c.importance_used : []).forEach(x => k[x.need_id] = x);
    const rel = {}; (c ? c.relations_used : []).forEach(x => rel[x.need_id + "|" + x.requirement_id] = x.strength);
    const needs = c ? c.need_ids : [];
    const ap2 = st.approved_G2, act = new Set(ap2 ? ap2.active_requirement_ids : []), exl = new Set(ap2 ? ap2.excluded_requirement_ids : []);
    return `<div class="card"><h3>設計要求 DR</h3><table><tr><th>DR</th><th>設計要求</th><th>對應 UR</th><th>Evidence</th><th>代理狀態</th><th>G2</th></tr>
      ${env.requirements.map(r => `<tr><td>${esc(r.requirement_id)}</td><td>${esc(r.requirement_text)}</td><td>${esc(r.linked_need_ids.join(", "))}</td><td>${esc(r.evidence_ids.join(", "))}</td><td>${esc(r.status)}</td><td>${act.has(r.requirement_id) ? "核准" : exl.has(r.requirement_id) ? "排除" : "—"}</td></tr>`).join("")}</table></div>
      <div class="card"><h3>UR × DR 關聯矩陣（計算狀態 ${esc(c ? c.status : "未計算")}）</h3><table><tr><th>UR</th><th>k</th>${drs.map(d => `<th>${esc(d)}</th>`).join("")}</tr>
      ${needs.map(n => `<tr><td>${esc(n)}</td><td class="num" title="${esc(k[n] ? k[n].provenance + "：" + k[n].source_or_protocol : "缺")}">${k[n] ? k[n].score : "<b>缺</b>"}</td>${drs.map(d => `<td class="num">${rel[n + "|" + d] ?? "<i>未評估</i>"}</td>`).join("")}</tr>`).join("")}
      ${c && c.h ? `<tr><th>h_j</th><td></td>${drs.map(d => `<td class="num">${num(c.h[d])}</td>`).join("")}</tr><tr><th>Q_j</th><td></td>${drs.map(d => `<td class="num">${num(c.q ? c.q[d] : null)}</td>`).join("")}</tr><tr><th>QFD-only</th><td></td>${drs.map(d => `<td class="num">${num(c.qfd_only_rank ? c.qfd_only_rank[d] : null)}</td>`).join("")}</tr>` : ""}</table>
      ${c && c.error ? `<p class="issue nw">${esc(c.error)}</p>` : ""}</div>
      <div class="card"><h3>屋頂（DR × DR，不計入 h_j）</h3><table><tr><th>DR a</th><th>DR b</th><th>相關</th><th>狀態</th></tr>${(env.roof || []).map(r => `<tr><td>${esc(r.requirement_a)}</td><td>${esc(r.requirement_b)}</td><td>${esc(r.correlation ?? "未評估")}</td><td>${esc(r.status)}</td></tr>`).join("") || "<tr><td colspan=4 class='muted'>未提供（全部視為未評估）</td></tr>"}</table>
      <p>必備覆核標記：${esc((env.mandatory_review_tags || []).map(t => t.requirement_id + ":" + t.category).join(", ") || "無")}</p></div>`;
  },
  async soc() {
    const st = await api(`/api/runs/${S.runId}/stages`);
    const env = st.stage3_soc, c = st.stage3_soc_calc, w = st.human_weights_soc;
    if (!env) return `<p class="muted">第三階段尚未產出。</p>`;
    return `<div class="card"><h3>SOC 權重</h3>${w ? `<p>${esc(JSON.stringify(w.weights))}｜核准 ${esc(w.decision_id)}（${esc(w.approved_by_role)}，${esc(w.provenance)}）</p>` : "<p class='issue'>尚未核准</p>"}</div>
      <div class="card"><h3>SOC 候選評分（SOC 評估代理；計算狀態 ${esc(c ? c.status : "未計算")}）</h3><table><tr><th>DR</th><th>C</th><th>M</th><th>Me</th><th>C 正規化</th><th>M 正規化</th><th>Me 正規化</th><th>SOC_j</th><th>Evidence</th><th>理由</th><th>狀態</th></tr>
      ${env.assessments.map(a => { const r = a.requirement_id, n = c && c.normalized; return `<tr><td>${esc(r)}</td><td class="num">${a.ratings.comprehensibility ?? "<i>未評估</i>"}</td><td class="num">${a.ratings.manageability ?? "<i>未評估</i>"}</td><td class="num">${a.ratings.meaningfulness ?? "<i>未評估</i>"}</td>
      <td class="num">${n ? num(n.comprehensibility[r]) : ""}</td><td class="num">${n ? num(n.manageability[r]) : ""}</td><td class="num">${n ? num(n.meaningfulness[r]) : ""}</td><td class="num">${c && c.s ? num(c.s[r]) : ""}</td>
      <td>${esc((a.evidence_ids || []).join(", "))}</td><td>${esc(a.system_level_rationale || "")}</td><td>${esc(a.status)}</td></tr>`; }).join("")}</table>
      <p class="note">SOC 為設計要求的「預期心理支持價值」，不是使用者的實際 SOC 或心理健康成效；1–7 細部錨點仍為未驗證草案。</p></div>`;
  },
  async rankings() {
    const st = await api(`/api/runs/${S.runId}/stages`);
    const p = st.stage4_prioritization, f = st.stage4_final_selection, d = st.human_method_decision;
    if (!p) return `<p class="muted">尚未計算排序。</p>`;
    const pos = {}; if (f) f.ordered_requirement_ids.forEach((r, i) => pos[r] = i + 1);
    return `<div class="card"><h3>三種排序（全部保留）</h3><p>α/β：${esc(JSON.stringify(p.integration_weights))}</p><table><tr><th>DR</th><th>Q_j</th><th>SOC_j</th><th>M_j</th><th>P_j</th><th>QFD-only 名次</th><th>M 名次</th><th>P 名次</th><th>M−P 名次差</th><th>團隊方法位置</th></tr>
      ${p.requirements.map(r => `<tr><td>${esc(r.requirement_id)}</td><td class="num">${num(r.qfd_normalized)}</td><td class="num">${num(r.soc_weighted)}</td><td class="num">${num(r.step12_multiplicative_joint_strength)}</td><td class="num">${num(r.step13_weighted_additive_score)}</td>
      <td class="num">${r.qfd_only_rank}</td><td class="num">${r.multiplicative_rank}</td><td class="num">${r.weighted_additive_rank}</td><td class="num">${r.multiplicative_rank - r.weighted_additive_rank}</td><td class="num">${pos[r.requirement_id] ?? "未決定"}</td></tr>`).join("")}</table>
      <p class="note">名次差只是描述；系統與 Claude 不推薦方法。</p></div>
      <div class="card"><h3>設計團隊決策</h3>${d ? `<table>${Object.entries(d).map(([k, v]) => `<tr><th>${esc(k)}</th><td>${esc(typeof v === "object" ? JSON.stringify(v) : v)}</td></tr>`).join("")}</table>` : "<p>尚無決策；系統狀態 <b>" + esc(p.system_status) + "</b></p>"}</div>`;
  },
  async gates() {
    const reps = await api(`/api/runs/${S.runId}/gates`);
    return reps.slice().reverse().map(r => `<div class="card"><h3>${esc(r.gate_id)} 第 ${r.attempt} 次 ${badge(r.decision)} <span class="muted">${esc(r.checked_at)}｜數值門檻：${esc(r.numeric_thresholds)}</span></h3>
      <table><tr><th>代碼</th><th>對象</th><th>說明</th><th>嚴重度</th><th>可豁免</th><th>處理</th></tr>${r.issues.map(i => `<tr><td>${esc(i.code)}</td><td>${esc(i.subject)}</td><td>${esc(i.message)}</td><td>${esc(i.severity)}</td><td>${i.waivable ? "是" : "否"}</td><td>${esc(i.resolution)}</td></tr>`).join("") || "<tr><td colspan=6 class='muted'>無議題</td></tr>"}</table></div>`).join("") || `<p class="muted">尚無閘門報告。</p>`;
  },
  async trace() {
    const st = await api(`/api/runs/${S.runId}/stages`);
    const drs = st.stage2_requirements ? st.stage2_requirements.requirements.map(r => r.requirement_id) : [];
    return `<div class="card"><label>選擇設計要求 <select id="trace-dr">${drs.map(d => `<option>${esc(d)}</option>`).join("")}</select></label> <button id="trace-go">追溯</button></div><div id="trace-out"></div>`;
  },
  async log() {
    const lg = await api(`/api/runs/${S.runId}/log?tail=300`);
    return `<div class="card">${lg.verified ? "<span class='badge pass'>雜湊鏈驗證通過</span>" : "<span class='badge failed'>雜湊鏈驗證失敗</span> " + esc(lg.problems.join("; "))}</div>
      <table><tr><th>#</th><th>時間</th><th>事件</th><th>階段／Gate</th><th>代理</th><th>狀態</th><th>模型／Prompt</th><th>細節</th></tr>
      ${lg.events.slice().reverse().map(e => `<tr><td>${e.seq}</td><td>${esc(e.ts)}</td><td>${esc(e.event_type)}</td><td>${esc(e.stage || e.gate_id || "")}</td><td>${esc(e.agent_id || "")}</td><td>${esc(e.status || "")}</td>
      <td>${esc(e.model_version || "")}<br>${esc(e.prompt_version || "")}</td><td><code>${esc(JSON.stringify(e.details || {}).slice(0, 220))}</code></td></tr>`).join("")}</table>`;
  },
};

function requestForm(r, st) {
  const issues = r.issues.map(i => `<details class="issue ${i.waivable ? "" : "nw"}"><summary><b>${esc(i.code)}</b>｜${esc(i.subject)} <span class="muted">${i.waivable ? "可接受豁免" : "不可豁免"}</span></summary>
    <div class="issue-body">${esc(i.message)} ${i.requires_input ? "<br>需要輸入：" + esc(i.requires_input) : ""}</div></details>`).join("");
  const subjects = Array.from(new Set(r.issues.map(i => i.subject.split("|")[0]).filter(s => /^(UR|DR)/.test(s))));
  const missingK = r.issues.filter(i => i.code === "IMPORTANCE_MISSING").map(i => i.subject);
  const need = new Set(r.required_inputs || []);
  const sw = st.human_weights_soc, ab = st.human_weights_integration;
  const aiIssues = r.issues.filter(i => (i.code || "").startsWith("IMPORTANCE_AI_"));
  const cands = Object.fromEntries((((st.stage2_importance || {}).proposals) || []).map(p => [p.need_id, p]));
  let inputs = "";
  if (need.has("importance_review")) inputs += `<fieldset><legend>UR 重要度：AI 候選分數審查（來源 ai_estimate；評分規準為未核定候選；未接受的不會成為 k_i）</legend>${aiIssues.map(i => { const p = cands[i.subject] || {}; const n = esc(i.subject); return `<div class="card"><b>${n}</b> 候選分數 ${esc(p.candidate_score ?? "—")}（${esc(p.status || "")}）｜引用證據 ${esc((p.evidence_ids || []).join("、") || "—")}<br>理由：${esc(p.rationale || "—")}<br>不確定：${esc(p.uncertainty_note || "—")}<br><label>動作 <select data-impact="${n}"><option value="">未決</option><option value="accept">接受 AI 候選（需有候選分數）</option><option value="override">自填分數</option></select></label> <label>自填 <select data-impscore="${n}"><option value="">—</option>${[1, 2, 3, 4, 5].map(v => `<option>${v}</option>`).join("")}</select></label> <label>備註／理由（自填必填） <input type="text" data-impnote="${n}"></label></div>`; }).join("")}</fieldset>`;
  if (need.has("importance_records")) inputs += `<fieldset><legend>UR 重要度（1–5，需有既有評分來源或核准程序）</legend>${missingK.map(n => `<label>${esc(n)} <select data-imp="${esc(n)}"><option value="">—</option>${[1, 2, 3, 4, 5].map(v => `<option>${v}</option>`).join("")}</select> 來源／程序 <input type="text" data-impsrc="${esc(n)}"></label>`).join("")}</fieldset>`;
  if (need.has("soc_weights_approval")) inputs += weightFields("soc", [["comprehensibility", "w_C 可理解性"], ["manageability", "w_M 可管理性"], ["meaningfulness", "w_Me 意義感"]], "SOC 權重核准（本案例專屬；總和須為 1）");
  if (need.has("integration_weights_approval")) inputs += weightFields("ab", [["alpha", "α（QFD）"], ["beta", "β（SOC）"]], "α/β 核准（本案例專屬；總和須為 1）");
  if (need.has("method_decision")) inputs += `<fieldset><legend>設計團隊最終方法決策（三種排序已計算；系統不預選）</legend>
    <label><input type="radio" name="method-${esc(r.request_id)}" value="multiplicative_step12"> ${METHOD.multiplicative_step12}</label>
    <label><input type="radio" name="method-${esc(r.request_id)}" value="weighted_additive_step13"> ${METHOD.weighted_additive_step13}</label>
    <label>決策編號 <input type="text" data-md="decision_id"></label><label>決策版本 <input type="text" data-md="decision_version" value="1"></label>
    <label>核准角色 <input type="text" data-md="approved_by_role"></label><label>核准人（匿名代號） <input type="text" data-md="approved_by"></label>
    <label>設計目標 <input type="text" data-md="design_goal"></label><label>理由 <textarea data-md="reason"></textarea></label>
    <label><input type="checkbox" data-md-pre> 預先登錄（預註冊）</label>
    <p class="note">權重自動帶入已核准紀錄：SOC ${esc(sw ? JSON.stringify(sw.weights) : "未核准")}；α/β ${esc(ab ? JSON.stringify(ab.weights) : "未核准")}</p></fieldset>`;
  return `<div class="card form" data-req="${esc(r.request_id)}"><h3>${esc(r.gate_id)}（第 ${r.gate_attempt} 次檢核）｜${esc(r.kind)} ${badge(r.status)}</h3>
    <details class="issues" open><summary>待處理議題（${r.issues.length} 項）</summary>${issues}</details>
    <label>決策 <select data-f="decision">${r.allowed_decisions.map(d => `<option value="${esc(d)}">${esc({accept: "接受（豁免可豁免議題）", request_revision: "要求修訂（退回負責代理）", explicitly_not_evaluate: r.gate_id === "G1" ? "明確不評估（排除指定 UR/DR）" : "明確不評估（只限 DR；移除 UR 須退回 G1，RD-OD19）", pause: "暫停", provide_input: "提供人工輸入"}[d] || d)}</option>`).join("")}</select></label>
    ${subjects.length ? `<fieldset><legend>不評估的對象（僅「明確不評估」使用）</legend>${subjects.map(s => `<label><input type="checkbox" data-subj value="${esc(s)}"> ${esc(s)}</label>`).join("")}</fieldset>` : ""}
    <label>退回階段（僅「要求修訂」；空白＝本 Gate 的階段） <select data-f="target_stage"><option value="">—</option><option>stage1</option><option>stage2</option><option>stage3</option></select></label>
    ${inputs}
    <div class="grid2"><label>審核人代號 <input type="text" data-f="reviewer_id" value="${esc(store.get("reviewer_id"))}"></label><label>審核角色 <input type="text" data-f="reviewer_role" value="${esc(store.get("reviewer_role"))}" placeholder="researcher / design_team / expert"></label></div>
    <label>理由（必填） <textarea data-f="rationale"></textarea></label>
    <button data-submit="${esc(r.request_id)}">送出決策</button></div>`;
}
function weightFields(prefix, dims, legend) {
  return `<fieldset data-w="${prefix}"><legend>${esc(legend)}</legend>${dims.map(([k, l]) => `<label>${esc(l)} <input type="number" step="0.01" min="0" max="1" data-wk="${k}"></label>`).join("")}
    <label>核准決議編號 <input type="text" data-wf="decision_id"></label><label>核准角色 <input type="text" data-wf="approved_by_role"></label><label>核准人 <input type="text" data-wf="approved_by"></label></fieldset>`;
}
function collectDecision(card) {
  const f = k => $(`[data-f="${k}"]`, card)?.value?.trim();
  const dec = {request_id: card.dataset.req, decision: f("decision"), reviewer_id: f("reviewer_id"), reviewer_role: f("reviewer_role"), rationale: f("rationale")};
  if (!dec.reviewer_id || !dec.reviewer_role || !dec.rationale) throw new Error("請填寫審核人代號、角色與理由");
  if (dec.decision === "explicitly_not_evaluate") dec.subjects = $$("[data-subj]:checked", card).map(x => x.value);
  if (dec.decision === "request_revision" && f("target_stage")) dec.target_stage = f("target_stage");
  if (dec.decision === "provide_input") {
    const payload = {}, now = new Date().toISOString();
    const imp = $$("[data-imp]", card).filter(s => s.value).map(s => ({need_id: s.dataset.imp, score: Number(s.value), source_or_protocol: $(`[data-impsrc="${s.dataset.imp}"]`, card).value.trim()}));
    if (imp.length) { if (imp.some(x => !x.source_or_protocol)) throw new Error("每個重要度都需要來源／程序"); payload.importance_records = imp; }
    const rev = $$("[data-impact]", card).filter(s => s.value).map(s => {
      const n = s.dataset.impact, o = {need_id: n, action: s.value, note: $(`[data-impnote="${n}"]`, card).value.trim()};
      if (s.value === "override") { const sc = $(`[data-impscore="${n}"]`, card).value; if (!sc || !o.note) throw new Error(`${n}：自填分數需有分數與理由`); o.score = Number(sc); }
      return o; });
    if (rev.length) payload.importance_review = rev;
    for (const [prefix, key] of [["soc", "soc_weights_approval"], ["ab", "integration_weights_approval"]]) {
      const fs = $(`[data-w="${prefix}"]`, card); if (!fs) continue;
      const weights = {}; $$("[data-wk]", fs).forEach(i => { if (i.value !== "") weights[i.dataset.wk] = Number(i.value); });
      if (!Object.keys(weights).length) continue;
      const wf = k => $(`[data-wf="${k}"]`, fs).value.trim();
      payload[key] = {weights, decision_id: wf("decision_id"), approved_by_role: wf("approved_by_role"), approved_by: wf("approved_by") || null, approved_at: now, provenance: "human_entry"};
    }
    const m = $(`input[name="method-${card.dataset.req}"]:checked`, card);
    if (m) {
      const md = k => $(`[data-md="${k}"]`, card).value.trim();
      const sw = S.stages.human_weights_soc, ab = S.stages.human_weights_integration;
      if (!sw || !ab) throw new Error("權重尚未核准，無法記錄方法決策");
      payload.method_decision = {decision_id: md("decision_id"), decision_version: md("decision_version"), method: m.value, approved_by_role: md("approved_by_role"), approved_by: md("approved_by"),
        design_goal: md("design_goal"), reason: md("reason"), method_version: "SMPF-MAS spec v0.10 / formula 0.7", soc_weights: sw.weights, integration_weights: ab.weights, decided_at: now, preregistered: $("[data-md-pre]", card).checked};
    }
    if (!Object.keys(payload).length) throw new Error("沒有填入任何人工輸入");
    dec.payload = payload;
  }
  return dec;
}
const BIND = {
  review() {
    $$("[data-submit]").forEach(b => b.addEventListener("click", guard(async () => {
      const card = b.closest("[data-req]");
      const dec = collectDecision(card);
      if (!confirm(`以 ${dec.reviewer_role}/${dec.reviewer_id} 身分送出「${dec.decision}」？此紀錄不可刪除。`)) return;
      S.detail = await api(`/api/runs/${S.runId}/decision`, dec);
      store.set("reviewer_id", dec.reviewer_id); store.set("reviewer_role", dec.reviewer_role);   // convenience only; the server logs what is sent
      renderHead(); await renderTab(); msg("決策已記錄並在同一 Gate 重新檢核", true);
    })));
  },
  trace() {
    $("#trace-go")?.addEventListener("click", guard(async () => {
      const t = await api(`/api/runs/${S.runId}/trace/${encodeURIComponent($("#trace-dr").value)}`);
      $("#trace-out").innerHTML = `<div class="card"><h3>${esc(t.requirement_id)}｜${esc(t.requirement_text)}（${esc(t.status_at_G2)}）</h3>
        <table><tr><th>UR</th><th>描述</th><th>分類</th><th>Evidence → 來源定位</th></tr>${t.linked_needs.map(n => `<tr><td>${esc(n.need_id)}</td><td>${esc(n.text)}</td><td>${esc(LEVEL[n.experience_level] || "")}／${esc(CAT[n.design_category] || "")}</td>
        <td>${n.evidence.map(e => `${esc(e.evidence_id)}（${esc(e.evidence_type)}）→ <code>${esc(e.source_locator)}</code>：${esc(e.text)}`).join("<br>")}</td></tr>`).join("")}</table>
        <p>h_j = ${num(t.qfd_raw_h)}；排序：${esc(JSON.stringify(t.scores_and_ranks))}</p><p>SOC：${esc(JSON.stringify(t.soc_assessment))}</p></div>`;
    }));
  },
};

// ------------------------------------------------------------------ wiring
document.addEventListener("DOMContentLoaded", guard(async () => {
  $("#case-select").addEventListener("change", noteCase);
  $("#refresh-runs").addEventListener("click", guard(loadRuns));
  $("#runs").addEventListener("click", guard(async e => { const li = e.target.closest("li[data-run]"); if (li) await selectRun(li.dataset.run); }));
  $("#tabs").addEventListener("click", guard(async e => { const b = e.target.closest("button[data-tab]"); if (b) { S.tab = b.dataset.tab; S.tabChosen = true; history.replaceState(null, "", `#run=${encodeURIComponent(S.runId)}&tab=${S.tab}`); await renderTab(); } }));
  $("#tabs-more").addEventListener("click", guard(async () => { S.showAdv = !($("#tabs").classList.contains("show-adv")); await renderTab(); }));
  $("#create-run").addEventListener("click", guard(async () => {
    const r = await api("/api/runs", {case: $("#case-select").value, condition: $("#cond-select").value, backend: $("#backend-select").value, config: $("#config-select").value});
    msg("已建立 " + r.run_id, true); await selectRun(r.run_id);
  }));
  await loadSidebar();
  const h = new URLSearchParams(location.hash.slice(1));
  if (h.get("tab") && TABS[h.get("tab")]) { S.tab = h.get("tab"); S.tabChosen = true; }
  if (h.get("run")) await selectRun(h.get("run"));
}));
