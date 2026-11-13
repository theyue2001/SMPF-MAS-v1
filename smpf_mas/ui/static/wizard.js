"use strict";
// Guided import: one question per screen. Builds a "spec" from plain answers; the server writes the four input files
// and runs the same pipeline (validation -> bundle -> trace) that the advanced form and the CLI use.
// Uses helpers from app.js and intake.js ($, $$, api, esc, msg, guard, store, pickField, openPicker, openModal, ...).
const W = {step: 1, form: "", row: null, info: null, folder: "", files: [], pairs: {}, optionalCols: new Set(),
  interviewer: "訪談者、主持人、研究者", cols: {}, auth: {}, caseTyped: "", idmap: "", who: {}, survey: {}, rmap: {},
  consent: {mode: "", path: ""}, done: {}};
const NONE = "__none__";
const TYPE_CHOICES = [["interview", "訪談逐字稿"], ["observation", "觀察紀錄"], ["survey", "問卷資料表"],
  ["researcher_memo", "研究者備忘錄"], ["register", "只登錄、不分析（照片／影音／其他）"]];
const SLOT_LABEL = {topic: "研究主題", design_target: "設計對象", purpose: "研究目的", population: "目標族群", participant_count: "參與人數"};
const AUTH_LABEL = {
  deidentified: "資料已經去識別化", research_use_approved: "同意作為研究使用", external_ai_processing_approved: "同意交給外部 AI 處理"};
const STEP_NAMES = {1: "選問卷回應檔", 2: "核對專案資訊", 3: "選附件", 4: "誰是誰（受訪者對照表）", 5: "對應問卷裡的受訪者",
  6: "同意狀況", 7: "檢查結果"};

function stepsInUse() {
  const survey = W.files.some(f => f.type === "survey" && f.survey && f.survey.respondent_column);
  return [1, 2, 3, 4, ...(survey && unresolvedValues().length ? [5] : []), 6, 7];
}
function stepLabel() {
  const s = stepsInUse();
  return `步驟 ${s.indexOf(W.step) + 1} / ${s.length}：${STEP_NAMES[W.step]}`;
}

async function openWizard() {
  $("#run-empty").classList.add("hidden");
  $("#run-view").classList.add("hidden");
  const v = $("#intake-view");
  v.classList.remove("hidden");
  W.step = 1;
  drawWizard();
}

function frame(body, opts = {}) {
  const s = stepsInUse(), i = s.indexOf(W.step);
  const back = i > 0 && W.step !== 7 ? `<button type="button" id="wz-back" class="ghost">← 上一步</button>` : "";
  const next = opts.noNext ? "" : `<button type="button" id="wz-next">${esc(opts.nextLabel || "下一步 →")}</button>`;
  return `<div class="card wizard"><div class="wz-progress">${s.map((n, k) => `<span class="${n === W.step ? "cur" : k < i ? "done" : ""}">${k + 1}</span>`).join("")}</div>
    <h3>${esc(stepLabel())}</h3>${opts.intro ? `<p class="wz-intro">${opts.intro}</p>` : ""}${body}
    <div class="actions wz-nav">${back}${next}</div>
    ${W.step === 1 ? `<p class="note"><a href="#" id="wz-advanced">進階：自己準備四個設定檔</a>　｜　<a href="#" id="wz-cases">看已匯入的案例</a></p>` : ""}</div>`;
}

function nav(handlers) {
  $("#wz-back")?.addEventListener("click", () => { const s = stepsInUse(); W.step = s[Math.max(0, s.indexOf(W.step) - 1)]; drawWizard(); });
  $("#wz-next")?.addEventListener("click", guard(async () => {
    await handlers.next();
  }));
  $("#wz-advanced")?.addEventListener("click", e => { e.preventDefault(); guard(openIntake)(); });
  $("#wz-cases")?.addEventListener("click", guard(async e => { e.preventDefault(); await openIntake(); }));
  $$("[data-pick]").forEach(b => b.addEventListener("click", guard(() => openPicker(b))));
}
function goNext() { const s = stepsInUse(); W.step = s[Math.min(s.length - 1, s.indexOf(W.step) + 1)]; drawWizard(); }

function drawWizard() {
  const v = $("#intake-view");
  ({1: step1, 2: step2, 3: step3, 4: step4, 5: step5, 6: step6, 7: step7}[W.step])(v);
  window.scrollTo(0, 0);
}

// ------------------------------------------------------------------ 1. the form export
function step1(v) {
  v.innerHTML = frame(`<div class="form">${pickField("wz-form", "問卷回應檔（Google 表單下載的 CSV 或 Excel）", "file", "csv,xlsx")}
    <div id="wz-form-info"></div></div>`, {intro: "先選你從 Google 表單下載的回應檔。其他資料之後會一步一步問你。"});
  $("#wz-form").value = W.form;
  nav({next: async () => {
    const path = $("#wz-form").value.trim();
    if (!path) throw new Error("請先選擇檔案");
    W.form = path;
    let info = await api("/api/wizard/scan-form", {path, row: W.row});
    if (info.submissions > 1 && W.row == null) {
      $("#wz-form-info").innerHTML = `<div class="helpbox">這個檔案有 <b>${esc(info.submissions)}</b> 份提交。這次要處理哪一份？
        <select id="wz-row">${info.rows.map(r => `<option value="${esc(r.row)}">${esc(r.label)}</option>`).join("")}</select>
        <button type="button" id="wz-row-go">就是這份</button></div>`;
      $("#wz-row-go").addEventListener("click", guard(async () => {
        W.row = Number($("#wz-row").value);
        W.info = await api("/api/wizard/scan-form", {path, row: W.row}); prepareFromInfo(); goNext();
      }));
      return;
    }
    W.info = info; W.row = info.row; prepareFromInfo(); goNext();
  }});
}
function prepareFromInfo() {
  const i = W.info;
  W.cols = Object.fromEntries(Object.entries(i.slots).map(([k, v]) => [k, v.column]));
  W.auth = JSON.parse(JSON.stringify(i.auth));
}

// ------------------------------------------------------------------ 2. project info + authorization answers
function colSelect(id, headers, cur, blank) {
  return `<select id="${id}"><option value="">${esc(blank)}</option>${headers.map(h => `<option ${h === cur ? "selected" : ""}>${esc(h)}</option>`).join("")}</select>`;
}
function step2(v) {
  const i = W.info, H = i.headers;
  const rows = Object.entries(SLOT_LABEL).map(([k, label]) => `<tr><th>${esc(label)}</th>
    <td class="wz-val" id="wz-pv-${k}">${esc(valueOf(W.cols[k]))}</td><td>${colSelect("wz-c-" + k, H, W.cols[k], "（表單沒有這項）")}</td></tr>`).join("");
  const caseRow = `<tr><th>案例代碼</th><td id="wz-pv-case_id" class="wz-val">${esc(valueOf(W.cols.case_id))}</td>
    <td>${colSelect("wz-c-case_id", H, W.cols.case_id, "（表單沒有，我自己填）")}<input type="text" id="wz-case" placeholder="例如 CASE-2026-01" value="${esc(W.caseTyped)}"></td></tr>`;
  const auth = Object.entries(AUTH_LABEL).map(([k, label]) => {
    const a = W.auth[k];
    return `<div class="wz-auth"><b>${esc(label)}</b>${a.column ? `<div class="note">表單題目：${esc(a.column)}</div>` : ""}
      <div>${a.column ? `表單裡的答案：<span class="wz-val">${a.answer ? "「" + esc(a.answer) + "」" : "（這份提交沒有填）"}</span>` : "找不到這題"}</div>
      <label class="inline"><input type="radio" name="wz-a-${k}" value="yes" ${a.reads_as === true ? "checked" : ""}> 視為「是」</label>
      <label class="inline"><input type="radio" name="wz-a-${k}" value="no" ${a.reads_as === false ? "checked" : ""}> 視為「否」</label></div>`;
  }).join("");
  v.innerHTML = frame(`<div class="table-wrap"><table><tr><th>項目</th><th>我讀到的內容</th><th>在哪一欄</th></tr>${caseRow}${rows}</table></div>
    <h4>研究團隊在表單上的聲明</h4><p class="note">這三題是研究團隊自己的回答，由你確認我讀對了；我不會替你勾「是」。任何一項是「否」，系統不會分析這份資料。</p>${auth}`,
    {intro: "我從表頭猜了每項資料在哪一欄。請看「我讀到的內容」對不對，不對就換一欄。"});
  Object.keys({...SLOT_LABEL, case_id: 1}).forEach(k => $("#wz-c-" + k).addEventListener("change", () => {
    W.cols[k] = $("#wz-c-" + k).value || null; $("#wz-pv-" + k).textContent = valueOf(W.cols[k]);
  }));
  nav({next: async () => {
    W.caseTyped = $("#wz-case").value.trim();
    if (!W.cols.case_id && !W.caseTyped) throw new Error("請選案例代碼那一欄，或自己填一個案例代碼");
    for (const k of Object.keys(AUTH_LABEL)) {
      const r = $(`input[name="wz-a-${k}"]:checked`);
      if (!W.auth[k].column) throw new Error(`表單裡找不到「${AUTH_LABEL[k]}」這題，請先在表單補上再重新匯出`);
      if (!r) throw new Error(`請選擇「${AUTH_LABEL[k]}」要視為是或否`);
      W.auth[k].reads_as = r.value === "yes";
    }
    goNext();
  }});
}
function valueOf(col) { return col && W.info && W.info.values ? (W.info.values[col] || "") : ""; }

// ------------------------------------------------------------------ 3. attachments
function surveyDefaults(f) { return f.survey || (f.survey = {header_row: 1, respondent_column: "", question_columns: [], headers: []}); }
function step3(v) {
  v.innerHTML = frame(`<div class="form">${pickField("wz-folder", "附件所在的資料夾（逐字稿、觀察紀錄、問卷表等）", "dir", "")}
    <div class="actions"><button type="button" id="wz-folder-go" class="ghost">讀取資料夾</button></div></div><div id="wz-files"></div>`,
    {intro: "把訪談逐字稿等檔案放在同一個資料夾，選那個資料夾。我會列出裡面的檔案，並猜每個是什麼。"});
  $("#wz-folder").value = W.folder;
  if (W.files.length) renderFiles();
  $("#wz-folder-go").addEventListener("click", guard(async () => {
    const r = await api("/api/wizard/scan-folder", {path: $("#wz-folder").value.trim()});
    W.folder = r.folder; W.files = r.files.map(f => ({...f, type: f.evidence_rule === "register_only" ? "register" : f.source_type, include: true}));
    W.pairs = (await api("/api/wizard/pair", {refs: W.info.refs, files: r.files})).pairs;
    renderFiles();
  }));
  nav({next: async () => {
    const use = W.files.filter(f => f.include);
    if (!use.length) throw new Error("請先讀取資料夾，並至少勾選一個要用的檔案");
    for (const f of use.filter(x => x.type === "survey")) {
      const s = surveyDefaults(f);
      if (!s.question_columns.length) throw new Error(`「${f.name}」是問卷資料表，請按「設定問卷」勾選題目欄`);
    }
    W.interviewer = ($("#wz-interviewer")?.value || W.interviewer);
    W.optionalCols = new Set();
    for (const r of W.info.refs) {
      const k = `${r.column}#${r.position}`;
      if (!W.pairs[k]) throw new Error("表單裡填過的每個上傳檔，都要選一個對應的檔案；沒有的請選「我沒有這個檔案」");
      if (W.pairs[k] === NONE) W.optionalCols.add(r.column);
    }
    goNext();
  }});
}
function renderFiles() {
  const box = $("#wz-files");
  const rows = W.files.map((f, i) => `<tr><td><input type="checkbox" data-inc="${i}" ${f.include ? "checked" : ""}></td><td>${esc(f.name)}</td>
    <td><select data-type="${i}">${TYPE_CHOICES.map(([k, l]) => `<option value="${k}" ${k === f.type ? "selected" : ""}>${esc(l)}</option>`).join("")}</select>
    ${f.type === "survey" ? `<button type="button" class="ghost small" data-svy="${i}">設定問卷</button>${f.survey && f.survey.question_columns.length ? " ✓" : ""}` : ""}</td></tr>`).join("");
  const refs = W.info.refs.map(r => {
    const k = `${r.column}#${r.position}`;
    return `<tr><td>${esc(r.column)}</td><td class="note">${esc(r.ref.length > 48 ? r.ref.slice(0, 45) + "…" : r.ref)}</td><td><select data-pair="${esc(k)}">
      <option value="">（請選擇）</option><option value="${NONE}" ${W.pairs[k] === NONE ? "selected" : ""}>我沒有這個檔案（這欄當作選用）</option>${W.files.map(f => `<option value="${esc(f.path)}" ${W.pairs[k] === f.path ? "selected" : ""}>${esc(f.name)}</option>`).join("")}</select></td></tr>`;
  }).join("");
  box.innerHTML = `<h4>資料夾裡的檔案</h4><div class="table-wrap"><table><tr><th>用</th><th>檔名</th><th>這是什麼？</th></tr>${rows}</table></div>
    ${refs ? `<h4>表單裡填過的上傳檔，各是資料夾裡哪一個？</h4><p class="note">表單只留下雲端連結，我無法判斷是哪個檔案；檔名相同的我已先對好。「沒有」代表你確認不需要，會當作選用並請你之後認可。</p>
      <div class="table-wrap"><table><tr><th>表單欄位</th><th>連結</th><th>對應的檔案</th></tr>${refs}</table></div>` : ""}
    <label>訪談逐字稿裡，訪談者／主持人怎麼稱呼？（用「、」分隔；這些人的話不會被當成受訪者證據）<input type="text" id="wz-interviewer" value="${esc(W.interviewer)}"></label>`;
  $$("[data-pair]", box).forEach(s => s.addEventListener("change", () => { W.pairs[s.dataset.pair] = s.value; }));
  $$("[data-inc]", box).forEach(c => c.addEventListener("change", () => { W.files[+c.dataset.inc].include = c.checked; }));
  $$("[data-type]", box).forEach(s => s.addEventListener("change", () => {
    const f = W.files[+s.dataset.type]; f.type = s.value; renderFiles();
  }));
  $$("[data-svy]", box).forEach(b => b.addEventListener("click", guard(() => openSurveyConfig(W.files[+b.dataset.svy]))));
}
async function openSurveyConfig(f) {
  const s = surveyDefaults(f);
  const load = async () => (await api("/api/identity/headers", {path: f.path, header_row: s.header_row})).headers;
  s.headers = await load();
  const draw = () => {
    const m = openModal("svy-modal", `<h3>設定問卷：${esc(f.name)}</h3>
      <div class="form"><label>表頭（題目文字）在第幾列？<input type="number" id="sv-row" min="1" value="${esc(s.header_row)}"></label>
      <div class="actions"><button type="button" id="sv-reload" class="ghost small">重新讀取欄位</button></div>
      <label>哪一欄是「受訪者」（姓名或代號）？<select id="sv-resp"><option value="">（沒有這欄／整份只有一個人）</option>${s.headers.filter(Boolean).map(h => `<option ${h === s.respondent_column ? "selected" : ""}>${esc(h)}</option>`).join("")}</select></label>
      <p><b>哪些欄是要分析的題目？</b></p><div class="sv-cols">${s.headers.filter(Boolean).map(h => `<label class="inline"><input type="checkbox" data-q="${esc(h)}" ${s.question_columns.includes(h) ? "checked" : ""}> ${esc(h)}</label>`).join("")}</div>
      <div class="actions"><button type="button" id="sv-ok">完成</button></div></div>`);
    $("#sv-reload").addEventListener("click", guard(async () => { s.header_row = Number($("#sv-row").value) || 1; s.headers = await load(); s.question_columns = []; draw(); }));
    $("#sv-ok").addEventListener("click", () => {
      s.respondent_column = $("#sv-resp").value;
      s.question_columns = $$("[data-q]", m).filter(c => c.checked).map(c => c.dataset.q).filter(q => q !== s.respondent_column);
      m.classList.add("hidden"); renderFiles();
    });
  };
  draw();
}

// ------------------------------------------------------------------ 4. who is who (identity map)
function firstSurvey() { return W.files.find(f => f.include && f.type === "survey"); }
function step4(v) {
  const hasMap = !!W.idmap;
  v.innerHTML = frame(`<div class="form">
    ${hasMap ? `<div class="helpbox">已有受訪者對照表：<b>${esc(Object.keys(W.who).length)}</b> 位（代號 ${esc(Object.keys(W.who).join("、"))}）。姓名只存在你的電腦，不會送給 Claude。</div>` : ""}
    <h4>${hasMap ? "要換一份嗎？" : "從有姓名的檔案建立"}</h4>
    ${pickField("wz-names", "含受訪者姓名的檔案（例如問卷檔或名單）", "file", "csv,xlsx")}
    <label>表頭在第幾列<input type="number" id="wz-names-row" min="1" value="1"></label>
    <div class="actions"><button type="button" id="wz-names-read" class="ghost">讀取欄位</button></div>
    <div id="wz-names-cols"></div>
    <hr><h4>或：我已經有做好的對照表</h4>
    ${pickField("wz-idfile", "身分對照表檔（.json 或 .csv）", "file", "json,csv")}
    <div class="actions"><button type="button" id="wz-idfile-go" class="ghost">使用這份對照表</button></div></div>`,
    {intro: "系統分析時只用代號（P01、P02…），真名留在你的電腦。這一步讓我知道誰是 P01、誰是 P02。"});
  const fs = firstSurvey();
  if (fs && !$("#wz-names").value) $("#wz-names").value = fs.path;
  $("#wz-names-read").addEventListener("click", guard(async () => {
    const r = await api("/api/identity/headers", {path: $("#wz-names").value.trim(), header_row: Number($("#wz-names-row").value) || 1});
    const guess = (re) => r.headers.find(h => re.test(h)) || "";
    const opt = (cur, blank) => `<option value="">${blank}</option>` + r.headers.filter(Boolean).map(h => `<option ${h === cur ? "selected" : ""}>${esc(h)}</option>`).join("");
    $("#wz-names-cols").innerHTML = `<label>哪一欄是姓名？<select id="wz-nm-name">${opt(guess(/姓名|名字|name/i), "（請選擇）")}</select></label>
      <label>暱稱欄（有的話選，答案裡若用暱稱才認得出來）<select id="wz-nm-alias">${opt(guess(/暱稱|nick/i), "（沒有）")}</select></label>
      <label>學號欄<select id="wz-nm-sid">${opt(guess(/學號|student/i), "（沒有）")}</select></label>
      <div class="actions"><button type="button" id="wz-nm-go">建立對照表</button></div>`;
    $("#wz-nm-go").addEventListener("click", guard(async () => {
      if (!$("#wz-nm-name").value) throw new Error("請選擇姓名欄");
      const b = await api("/api/identity/build", {source: $("#wz-names").value.trim(), header_row: Number($("#wz-names-row").value) || 1,
        name_column: $("#wz-nm-name").value, alias_columns: [$("#wz-nm-alias").value], student_id_column: $("#wz-nm-sid").value});
      await useIdmap(b.out);
      msg(`已建立 ${b.participants} 位受訪者的對照表`, true);
      drawWizard();
    }));
  }));
  $("#wz-idfile-go").addEventListener("click", guard(async () => { await useIdmap($("#wz-idfile").value.trim()); drawWizard(); }));
  nav({next: async () => {
    if (!W.idmap) throw new Error("請先建立或選擇身分對照表");
    await computeUnresolved();
    goNext();
  }});
}
async function useIdmap(path) {
  if (!path) throw new Error("請選擇檔案");
  const r = await api("/api/identity/lookup", {path});
  W.idmap = path; W.who = r.who; store.set("idmap", path);
  if (typeof WHO !== "undefined") { WHO.map = r.who; WHO.path = path; }
}

// ------------------------------------------------------------------ 5. survey respondents that cannot be resolved
function surveyFiles() { return W.files.filter(f => f.include && f.type === "survey" && f.survey && f.survey.respondent_column); }
function unresolvedValues() {
  // values are fetched lazily in step5; before that assume none (the step is shown only when something needs mapping)
  return W.unresolved || [];
}
async function computeUnresolved() {
  const known = new Set(Object.keys(W.who));
  Object.values(W.who).forEach(ns => ns.forEach(n => known.add(n)));
  const out = [];
  for (const f of surveyFiles()) {
    const r = await api("/api/wizard/column-values", {path: f.path, header_row: f.survey.header_row, column: f.survey.respondent_column});
    r.values.forEach(val => { if (!known.has(val)) out.push({file: f.path, name: f.name, value: val}); });
  }
  W.unresolved = out;
  return out;
}
function step5(v) {
  const ids = Object.keys(W.who);
  const rows = W.unresolved.map((u, i) => `<tr><td>${esc(u.name)}</td><td>${esc(u.value)}</td><td><select data-rm="${i}">
    <option value="">（不是受訪者，略過）</option>${ids.map(p => `<option ${W.rmap[u.file + "\u0001" + u.value] === p ? "selected" : ""}>${esc(p)}</option>`).join("")}</select></td></tr>`).join("");
  v.innerHTML = frame(`<div class="table-wrap"><table><tr><th>問卷檔</th><th>受訪者欄的內容</th><th>是誰？</th></tr>${rows}</table></div>`,
    {intro: "問卷「受訪者」欄裡有些內容，我無法自動對到你的對照表（例如 R01 這種代碼）。請指出每個是誰；不是受訪者的就略過。"});
  nav({next: async () => {
    $$("[data-rm]").forEach(s => { const u = W.unresolved[+s.dataset.rm]; W.rmap[u.file + "\u0001" + u.value] = s.value; });
    goNext();
  }});
}

// ------------------------------------------------------------------ 6. consent
function step6(v) {
  v.innerHTML = frame(`<div class="form">
    <label class="inline block"><input type="radio" name="wz-cs" value="all" ${W.consent.mode === "all" ? "checked" : ""}> <b>全部受訪者都已簽署同意書</b>，同意研究使用這些資料</label>
    <label class="inline block"><input type="radio" name="wz-cs" value="file" ${W.consent.mode === "file" ? "checked" : ""}> <b>有些人同意、有些人不同意（或撤回）</b>，我有一份同意登錄檔</label>
    ${pickField("wz-cfile", "同意登錄檔（.csv 或 .json；欄位見說明文件）", "file", "csv,json")}
    <label class="inline block"><input type="radio" name="wz-cs" value="unsure" ${W.consent.mode === "unsure" ? "checked" : ""}> <b>我不確定</b>（系統不會使用任何資料，先去確認）</label></div>`,
    {intro: "這是你對受訪者同意狀況的聲明，會記錄下來。我不會替你決定。"});
  $("#wz-cfile").value = W.consent.path;
  nav({next: async () => {
    const r = $('input[name="wz-cs"]:checked');
    if (!r) throw new Error("請選擇一個答案");
    W.consent = {mode: r.value, path: $("#wz-cfile").value.trim()};
    if (r.value === "file" && !W.consent.path) throw new Error("請選擇同意登錄檔");
    goNext();
  }});
}

// ------------------------------------------------------------------ 7. run + result
function buildSpec() {
  const files = W.files.filter(f => f.include).map(f => {
    const isReg = f.type === "register";
    const e = {path: f.path, source_type: isReg ? (["photo", "video", "audio"].includes(f.source_type) ? f.source_type : "other") : f.type,
      evidence_rule: isReg ? "register_only" : undefined};
    if (f.type === "survey") {
      const s = f.survey, map = {};
      Object.entries(W.rmap).forEach(([k, p]) => { const [file, val] = k.split("\u0001"); if (file === f.path) map[val] = p || null; });
      e.survey = {header_row: s.header_row, respondent_column: s.respondent_column, question_columns: s.question_columns, respondent_map: map};
    }
    return e;
  });
  return {form_export: W.form, row: W.row, case_id: W.caseTyped, columns: W.cols, auth: W.auth,
    uploads: W.info.uploads, optional_uploads: [...W.optionalCols],
    pairs: Object.fromEntries(Object.entries(W.pairs).filter(([, v]) => v && v !== NONE)), files,
    interviewer_labels: W.interviewer.split(/[、,，]/).map(x => x.trim()).filter(Boolean), identity_map: W.idmap, consent: W.consent};
}
async function step7(v, replace = false) {
  v.innerHTML = frame(`<p class="muted">檢查中…（讀檔、去識別化、建立資料包、逐筆核對證據來源）</p>`, {noNext: true});
  try {
    IN.summary = await api("/api/wizard/run", {spec: buildSpec(), replace});
  } catch (e) {
    const dup = e.message.includes("CASE_ALREADY_IMPORTED_DIFFERENT_DATA");
    v.innerHTML = frame(`<div class="warnbox">${esc(e.message)}</div><div class="actions"><button type="button" id="wz-retry" class="ghost">← 回去修改</button>
      ${dup ? `<button type="button" id="wz-replace">用這次的資料取代舊版（舊版會封存、不會刪除）</button>` : ""}</div>`, {noNext: true});
    $("#wz-retry").addEventListener("click", () => { W.step = 6; drawWizard(); });
    $("#wz-replace")?.addEventListener("click", guard(() => step7(v, true)));
    return;
  }
  v.innerHTML = `<div id="in-result"></div><div class="actions"><button type="button" id="wz-redo" class="ghost">← 回去修改回答</button></div>`;
  $("#wz-redo").addEventListener("click", () => { W.step = 1; drawWizard(); });
  renderIntakeSummary(IN.summary);
}

document.addEventListener("DOMContentLoaded", () => {
  $("#open-intake")?.addEventListener("click", guard(openWizard));
});
