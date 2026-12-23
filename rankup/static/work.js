import {$, $$, api, dateTime, empty, escape as e, icon, liveFeed, liveState, setAuth, toast} from "./common.js";
import {renderAdmin} from "./admin.js";
import {applyScoreTool, scoreTools, sportFor} from "./sports.js";

const root = $("#workspace");
export const ctx = {mode: document.body.dataset.mode, section: document.body.dataset.section || "home"};
const venue = ctx.mode === "score";
const scoreMode = venue || ctx.mode === "operator";
export const statuses = {active: "진행 중", paused: "일시 중지", closed: "종료"};
export const option = (id, label, current) => `<option value="${e(id)}" ${id === current ? "selected" : ""}>${e(label)}</option>`;
export const field = (label, name, value = "", attrs = "") => `<label class="field"><span>${e(label)}</span><input name="${name}" value="${e(value)}" ${attrs}></label>`;
export const select = (label, name, values, current) => `<label class="field"><span>${e(label)}</span><select name="${name}" aria-label="${e(label)}">${values.map(([id,text]) => option(id,text,current)).join("")}</select></label>`;
export const check = (label, name, checked) => `<label class="check"><input type="checkbox" name="${name}" ${checked ? "checked" : ""}> ${e(label)}</label>`;
export const button = (action, label, id = "", style = "subtle") => `<button type="button" class="button ${style}" data-action="${action}" data-id="${e(id)}">${e(label)}</button>`;
export const submit = label => `<button type="submit" class="button primary">${e(label)}</button>`;
export const search = (id, placeholder) => `<label class="search">${icon("search")}<input id="${id}" type="search" placeholder="${e(placeholder)}" aria-label="${e(placeholder)}"></label>`;
export const title = (label, actions = "", detail = "") => `<div class="work-head"><div><h1>${e(label)}</h1>${detail ? `<p>${e(detail)}</p>` : ""}</div><div class="work-controls">${actions}</div></div>`;
export const errorBox = '<p class="form-error" role="alert" hidden></p>';
export const notice = text => text ? `<p class="warning" role="alert">${e(text)}</p>` : "";
export const body = form => Object.fromEntries(new FormData(form));
export function participantFields(item) {
  return `<div class="span-grid">${check("익명 등록 (닉네임 자동 생성)", "anonymous", item?.anonymous)}</div>
    ${field("닉네임", "name", item?.anonymous ? "" : item?.name, 'maxlength="40" autocomplete="off" pattern="[\\p{L}\\p{M} ]+" title="글자와 띄어쓰기만 입력하세요"')}
    ${field("참가 번호 (선택)", "number", item?.number, 'maxlength="20" inputmode="numeric" autocomplete="off" pattern="[0-9]+" title="숫자만 입력하세요"')}
    ${field("학번 (선택 · 비공개)", "student_id", item?.student_id, 'maxlength="20" inputmode="numeric" autocomplete="off" pattern="[0-9]+" title="숫자만 입력하세요"')}
    ${field("실제 이름 (선택 · 비공개)", "real_name", item?.real_name, 'maxlength="60" autocomplete="off" pattern="[\\p{L}\\p{M} ]+" title="글자와 띄어쓰기만 입력하세요"')}`;
}

export function bindParticipantFields(form) {
  for (const key of ["name", "real_name"]) restrictInput(form.elements[key], /^[\p{L}\p{M} ]*$/u);
  for (const key of ["number", "student_id"]) restrictInput(form.elements[key], /^[0-9]*$/);
}

function restrictInput(input, pattern) {
  input.addEventListener("beforeinput", event => {
    if (event.isComposing || event.data == null || !event.inputType.startsWith("insert")) return;
    const proposed = input.value.slice(0, input.selectionStart) + event.data + input.value.slice(input.selectionEnd);
    if (!pattern.test(proposed)) event.preventDefault();
  });
}

export function syncParticipantFields(form, enabled = true) {
  const {anonymous, name, number, student_id, real_name} = form.elements;
  for (const control of [anonymous, number, student_id, real_name]) control.disabled = !enabled;
  name.disabled = !enabled || anonymous.checked;
  name.required = !name.disabled;
  name.placeholder = anonymous.checked ? "등록하면 자동 생성됩니다" : "";
}

export function participantPayload(form) {
  const {name, number, student_id, real_name, anonymous} = form.elements;
  return {name: name.disabled ? "" : name.value, number: number.value, student_id: student_id.value,
    real_name: real_name.value, anonymous: anonymous.checked};
}

function clearParticipant(form) {
  for (const key of ["name", "number", "student_id", "real_name"]) form.elements[key].value = "";
  form.elements.anonymous.checked = false;
}

function scoreFormat(input, event) {
  const negative = Number(event?.minimum) < 0;
  input.inputMode = event?.decimals || negative ? "decimal" : "numeric";
  input.pattern = (negative ? "-?" : "") + "[0-9]+" + (event?.decimals ? "(?:[.][0-9]{1,4})?" : "");
  input.title = event?.decimals ? "숫자를 입력하세요. 소수점 이하는 최대 네 자리입니다." : "정수를 입력하세요.";
}

export const player = item => item ? item.name + (item.number ? " #" + item.number : "") : "삭제된 참가자";
export const contains = (value, query) => value.toLowerCase().includes(query.trim().toLowerCase());
export const index = items => new Map(items.map(item => [item.id, item]));
export const actions = {};
export function table(head, rows) {
  if (!rows.length) return empty("표시할 항목이 없습니다");
  return `<div class="table-scroll"><table><thead><tr>${head.map(value => `<th scope="col">${e(value)}</th>`).join("")}</tr></thead><tbody>
    ${rows.map(values => `<tr>${values.map(value => `<td>${value}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}
export function onSubmit(form, action) {
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const control = $("button[type=submit]", form);
    if (form.dataset.saving) return;
    form.dataset.saving = "1";
    if (control) control.disabled = true;
    const feedback = $(".form-error", form);
    if (feedback) feedback.hidden = true;
    try { await action(form); }
    catch (error) {
      if (feedback) { feedback.textContent = error.message; feedback.hidden = false; }
      else toast(error.message, true);
    } finally {
      delete form.dataset.saving;
      if (control) control.disabled = false;
      if (form.id === "score-form") scoreHelp();
    }
  });
}

export function dialog(label, fields, save, submitLabel = "저장") {
  if (ctx.dialog?.open) ctx.dialog.close();
  const el = document.createElement("dialog");
  ctx.dialog = el;
  el.className = "dialog";
  el.setAttribute("aria-labelledby", "dialog-title");
  el.innerHTML = `<form class="stack"><div class="dialog-head"><h2 id="dialog-title">${e(label)}</h2>
    <button class="button subtle close" type="button" aria-label="닫기">✕</button></div>
    ${fields}${errorBox}<div class="form-actions"><button class="button subtle close" type="button">${save ? "취소" : "닫기"}</button>
    ${save ? submit(submitLabel) : ""}</div></form>`;
  document.body.append(el);
  $$(".close", el).forEach(control => control.addEventListener("click", () => el.close()));
  el.addEventListener("close", () => { if (ctx.dialog === el) ctx.dialog = null; el.remove(); });
  onSubmit($("form", el), async form => { if (save) { await save(form); el.close(); } });
  el.showModal();
  return el;
}

export async function save(path, method, payload, message = "저장했습니다.") {
  const result = await api(path, {method, body: payload});
  toast(result.warning || message, Boolean(result.warning));
  return result;
}

export function confirmAction(label, detail, path, method, verb, after = () => reload(true)) {
  dialog(label, `<p class="break">${e(detail)}</p>`, async () => {
    await save(path, method, undefined, verb + " 작업을 완료했습니다.");
    await after();
  }, verb);
}

export function records(items, controls = true) {
  const people = index(ctx.data.participants), events = index(ctx.data.events);
  const admin = ctx.mode === "admin";
  return table(["참가자", "종목", "점수", "입력 시각", ...(controls ? ["관리"] : [])], items.map(item => {
    const event = events.get(item.event_id);
    const edit = !item.deleted && !event?.deleted && (admin || item.own && event?.status === "active");
    return [e(player(people.get(item.participant_id))), e(event?.name || "삭제된 종목"),
      `<strong>${e(item.score)}</strong> ${e(event?.unit)}${item.deleted ? ' <span class="event-status closed">삭제</span>' : ""}`,
      e(dateTime(item.created_at)), ...(controls ? [`<div class="inline-actions">
      ${edit ? button("record-edit", "수정", item.id) : ""}
      ${admin && !item.deleted ? button("record-delete", "삭제", item.id, "danger") : ""}</div>`] : [])];
  }));
}

actions["record-edit"] = id => {
  const record = ctx.data.records.find(item => item.id === id);
  const event = ctx.data.events.find(item => item.id === record.event_id);
  const editor = dialog("기록 수정", field("점수", "score", record.score, 'required maxlength="18"'), async form => {
    await save("records/" + id, "PUT", {score: form.elements.score.value, version: record.version});
    await reload(true);
  });
  const input = $("input[name=score]", editor);
  scoreFormat(input, event);
  restrictInput(input, /^-?[0-9]*(?:[.][0-9]*)?$/);
};
actions["record-delete"] = id => {
  const record = ctx.data.records.find(item => item.id === id);
  confirmAction("기록 삭제", "점수가 랭킹에서 제외됩니다. 변경 이력에서 확인할 수 있습니다.",
    "records/" + id + "?version=" + record.version, "DELETE", "삭제");
};
actions["reset-results"] = async () => {
  await reload();
  const revision = ctx.data.revision;
  const {participants: people, records: saved} = ctx.data.reset_counts;
  dialog("참가자·점수 초기화",
    `<p>참가자 ${people}명과 기록 ${saved}건을 초기화합니다. 종목 설정과 계정은 유지되고, 실행 전 전체 데이터를 백업합니다.</p>
    ${field("확인 문구", "confirm", "", 'required maxlength="3" placeholder="초기화" autocomplete="off"')}`, async form => {
      if (form.elements.confirm.value.trim() !== "초기화") throw new Error("확인 문구에 초기화를 입력하세요.");
      await save("reset-results", "POST", {confirm: "초기화", revision}, "참가자와 점수를 초기화했습니다.");
      await reload();
    }, "참가자·점수 초기화");
};
actions.undo = id => confirmAction("직전 입력 취소", "본인의 가장 최근 점수가 랭킹에서 제외됩니다.", "records/" + id + "/undo", "POST", "입력 취소");

function renderLogin() {
  const setup = ctx.session.setup;
  root.innerHTML = `<section class="auth-panel panel">
    <div class="work-emblem">${icon("activity")}</div><h1>${setup ? "최초 관리자 설정" : "RankUp 로그인"}</h1>
    <p>${setup ? "서버 노트북에서 관리자 계정을 만들고 종목을 등록하세요." : "점수 입력과 축제 운영을 위한 계정으로 로그인하세요."}</p>
    ${setup && !ctx.session.local ? notice("서버 노트북에서 127.0.0.1 주소로 접속하세요.") : `<form class="stack" id="login">
      ${field("계정 이름", "username", "", 'required autocomplete="username" minlength="3" maxlength="32"')}
      ${field("비밀번호", "password", "", setup ? 'required type="password" minlength="10" maxlength="128" autocomplete="new-password"' : 'required type="password" maxlength="128" autocomplete="current-password"')}
      ${errorBox}${submit(setup ? "관리자 계정 만들기" : "로그인")}</form>`}
    <a href="/">랭킹 화면으로 돌아가기</a></section>`;
  const form = $("#login");
  if (form) onSubmit(form, async form => {
    await api(setup ? "setup" : "login", {method: "POST", body: body(form)});
    if (setup) location.href = "/admin/events";
    else await initialize();
  });
}

function renderOperator() {
  root.innerHTML = `<section class="operator-layout">
    ${title("점수 입력", venue ? '<a class="button subtle" href="/operator">운영자 로그인</a>' :
      ctx.session.role === "admin" ? '<a class="button subtle" href="/admin">관리자 화면</a>' : "",
      venue ? "현장 기록 접수" : ctx.session.username + " · 운영")}
    <form class="panel stack" id="score-form" data-entry="existing">
      ${select("종목", "event_id", [], "")}
      <div class="segmented"><button type="button" data-entry-select="existing" aria-pressed="true">기존 참가자</button>
        <button type="button" data-entry-select="new" aria-pressed="false">새 참가자</button></div>
      <div id="existing-player" class="stack compact">${search("player-search", "닉네임 또는 참가 번호로 찾기")}
        ${select("참가자", "participant_id", [], "")}</div>
      <div id="new-player" class="form-grid" hidden>${participantFields()}
        ${venue ? "" : '<div class="form-actions span-grid"><button type="button" id="register-only" class="button subtle">참가자만 등록</button></div>'}
      </div>
      <p id="score-help" class="muted"></p>
      ${field("점수", "score", "", 'required inputmode="decimal" autocomplete="off" maxlength="18" aria-describedby="score-help"')}
      <div id="score-tools" hidden></div>
      ${errorBox}${submit("기록 저장")}
    </form>
    ${venue ? "" : `<section class="panel"><div class="panel-head"><h2>최근 기록</h2><div id="operator-undo"></div></div>
      <div id="operator-history"></div></section><div class="form-actions">
      ${button("reset-results", "참가자·점수 초기화", "", "danger")}</div>`}</section>`;
  const form = $("#score-form");
  form.elements.event_id.required = true;
  bindParticipantFields(form);
  restrictInput(form.elements.score, /^-?[0-9]*(?:[.][0-9]*)?$/);
  const syncNewPlayer = () => syncParticipantFields(form, form.dataset.entry === "new");
  syncNewPlayer();
  form.elements.anonymous.addEventListener("change", syncNewPlayer);
  let pending;
  $$("[data-entry-select]").forEach(control => control.addEventListener("click", () => {
    const isNew = control.dataset.entrySelect === "new";
    form.dataset.entry = control.dataset.entrySelect;
    $$("[data-entry-select]").forEach(b => b.setAttribute("aria-pressed", String(b === control)));
    $("#existing-player").hidden = isNew;
    $("#new-player").hidden = !isNew;
    syncNewPlayer();
    (isNew ? (form.elements.name.disabled ? form.elements.anonymous : form.elements.name) : $("#player-search")).focus();
    scoreHelp();
  }));
  const register = $("#register-only");
  register?.addEventListener("click", async () => {
    if (form.dataset.saving || $$("#new-player input").some(input => !input.reportValidity())) return;
    form.dataset.saving = "1";
    register.disabled = true;
    const feedback = $(".form-error", form);
    feedback.hidden = true;
    scoreHelp();
    try {
      const added = await save("participants", "POST",
        participantPayload(form), "참가자를 등록했습니다.");
      clearParticipant(form);
      $("#player-search").value = "";
      $("[data-entry-select=existing]").click();
      await reload();
      form.elements.participant_id.value = added.id;
      form.elements.score.focus();
    } catch (error) {
      feedback.textContent = error.message;
      feedback.hidden = false;
    } finally {
      delete form.dataset.saving;
      register.disabled = false;
      scoreHelp();
    }
  });
  $("#player-search").addEventListener("input", syncOperator);
  form.elements.event_id.addEventListener("change", () => {
    form.elements.score.value = "";
    $(".form-error", form).hidden = true;
    try { sessionStorage.setItem("rankup:last-event", form.elements.event_id.value); } catch {}
  });
  form.addEventListener("change", scoreHelp);
  $("#score-tools").addEventListener("click", event => {
    const control = event.target.closest("button");
    if (!control || form.dataset.saving) return;
    const selected = ctx.data.events.find(item => item.id === form.elements.event_id.value);
    if (!selected) return;
    const feedback = $(".form-error", form);
    feedback.hidden = true;
    try { applyScoreTool(event.currentTarget, selected, form.elements.score); }
    catch (error) { feedback.textContent = error.message; feedback.hidden = false; }
  });
  $("#score-tools").addEventListener("keydown", event => {
    if (event.key === "Enter" && event.target.matches("[data-meters]")) {
      event.preventDefault();
      $("[data-score-convert]", event.currentTarget).click();
    }
  });
  form.elements.score.addEventListener("input", () => { $(".form-error", form).hidden = true; });
  onSubmit(form, async form => {
    const entered = body(form);
    const payload = {event_id: entered.event_id, score: entered.score,
      ...(form.dataset.entry === "new" ? {participant: participantPayload(form)} :
        {participant_id: entered.participant_id})};
    const key = JSON.stringify(payload);
    if (pending?.key !== key) pending = {key, id: uuid()};
    const record = await save(venue ? "score/records" : "records", "POST", {...payload, request_id: pending.id}, "기록을 저장했습니다.");
    pending = null;
    form.elements.score.value = "";
    if (form.dataset.entry === "new") {
      clearParticipant(form);
      $("[data-entry-select=existing]").click();
    }
    $("#player-search").value = "";
    await reload();
    form.elements.participant_id.value = record.participant_id;
    form.elements.score.focus();
  });
  syncOperator(true);
}

function uuid() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  return [...bytes].map((byte, i) => ([4,6,8,10].includes(i) ? "-" : "") + byte.toString(16).padStart(2,"0")).join("");
}

function scoreHelp() {
  const form = $("#score-form");
  if (!form) return;
  const event = ctx.data.events.find(item => item.id === form.elements.event_id.value && !item.deleted && item.status === "active");
  const person = form.elements.participant_id.value;
  const existing = form.dataset.entry === "existing";
  const attempts = existing && person ? ctx.data.records.filter(r => !r.deleted && r.event_id === event?.id && r.participant_id === person).length : 0;
  form.elements.participant_id.required = existing;
  const input = form.elements.score;
  scoreFormat(input, event);
  const sport = sportFor(event);
  const label = sport === "standing_jump" ? "측정 거리" : "점수";
  $("span", input.parentElement).textContent = label;
  const tools = $("#score-tools");
  const key = event ? JSON.stringify([event.id, sport, event.unit]) : "";
  if (tools.dataset.key !== key) {
    tools.dataset.key = key;
    tools.innerHTML = scoreTools(event);
    tools.hidden = !tools.innerHTML;
    const meters = $("[data-meters]", tools);
    if (meters) restrictInput(meters, /^[0-9]*(?:[.][0-9]*)?$/);
  }
  $("#score-help").textContent = event ?
    `${event.minimum}~${event.maximum} ${event.unit} · ${event.decimals ? "소수점 최대 4자리" : "정수"} · 도전 ${attempts}/${event.attempts}회` :
    "진행 중인 종목을 등록하면 기록을 입력할 수 있습니다.";
  $("button[type=submit]", form).disabled = Boolean(form.dataset.saving) || !event || attempts >= event.attempts;
}

function replaceOptions(el, options) {
  const value = el.value;
  const key = JSON.stringify(options);
  if (el.dataset.options === key) return;
  el.dataset.options = key;
  el.innerHTML = options.map(([id,label]) => option(id,label,value)).join("");
}

function syncOperator(first = false) {
  const form = $("#score-form");
  if (!form) return;
  const events = ctx.data.events.filter(item => !item.deleted && !item.archived && item.status === "active").sort((a,b) => a.order - b.order || a.name.localeCompare(b.name,"ko"));
  replaceOptions(form.elements.event_id, [["","종목 선택"], ...events.map(item => [item.id, item.name + (item.public ? "" : " (비공개)")])]);
  if (first === true) {
    let remembered;
    try { remembered = sessionStorage.getItem("rankup:last-event"); } catch {}
    if (events.some(event => event.id === remembered)) form.elements.event_id.value = remembered;
    else if (events.length === 1) form.elements.event_id.value = events[0].id;
  }
  const people = ctx.data.participants.filter(item => !item.deleted && contains(player(item), $("#player-search").value))
    .sort((a,b) => a.name.localeCompare(b.name,"ko"));
  replaceOptions(form.elements.participant_id, [["",people.length ? "참가자 선택" : "일치하는 참가자 없음"], ...people.map(item => [item.id, player(item)])]);
  if (!venue) {
    $("#operator-undo").innerHTML = ctx.data.last ? button("undo", "직전 입력 취소", ctx.data.last) : "";
    $("#operator-history").innerHTML = records(ctx.data.records.filter(item => !item.deleted).slice(0,12));
  }
  scoreHelp();
}

let loadSequence = 0;
export async function reload(draw = false) {
  const request = ++loadSequence;
  const data = await api(venue ? "score" : "work");
  if (request !== loadSequence) return;
  ctx.data = data;
  if (scoreMode) syncOperator();
  else if (draw) renderAdmin(root);
}

function failure(error) {
  root.innerHTML = `<div class="panel auth-panel">${empty("운영 화면을 열 수 없습니다", error.message)}${button("reload", "다시 시도")}</div>`;
  liveState(error.status ? "error" : "offline");
}
async function initialize() {
  try {
    if (venue) {
      ctx.data = await api("score");
      renderOperator();
      return;
    }
    ctx.session = await api("session");
    setAuth(ctx.session);
    $("#logout").hidden = !ctx.session.role;
    if (!ctx.session.role) renderLogin();
    else if (ctx.mode === "admin" && ctx.session.role !== "admin") {
      root.innerHTML = `<div class="panel auth-panel">${empty("관리자 권한이 필요합니다")}<a class="button primary" href="/operator">운영자 화면</a></div>`;
    } else {
      ctx.data = await api("work");
      if (ctx.mode === "admin") renderAdmin(root); else renderOperator();
    }
  } catch (error) {
    if (venue && error.status === 403) {
      root.innerHTML = `<section class="panel auth-panel">${empty("현장 Wi-Fi에서 점수를 입력할 수 있습니다", error.message)}
        <a class="button primary" href="/operator">운영자 로그인</a></section>`;
    } else failure(error);
  }
  finally { root.setAttribute("aria-busy", "false"); }
}
actions.reload = initialize;

export async function startWork() {
  root.addEventListener("click", async event => {
    const control = event.target.closest("[data-action]");
    if (!control || control.disabled) return;
    try { await actions[control.dataset.action]?.(control.dataset.id, control); }
    catch (error) { toast(error.message, true); }
  });
  $("#logout")?.addEventListener("click", async () => {
    try { await api("logout", {method:"POST"}); location.reload(); }
    catch (error) { if (error.status === 401) location.reload(); else toast(error.message, true); }
  });
  await initialize();
  let refreshing = false;
  liveFeed(async connected => {
    if (refreshing) return;
    refreshing = true;
    try {
      if (venue && ctx.data) await reload();
      else if (!ctx.session) await initialize();
      else if (!ctx.dialog?.open && ctx.session.role && (ctx.mode === "operator" || ctx.section === "home" && ctx.session.role === "admin")) {
        await reload(ctx.mode === "admin");
      }
      liveState(connected ? "online" : "offline");
    } catch (error) {
      liveState(error.status ? "error" : "offline");
      if (error.status === 401) await initialize();
      else if (error.status === 503 && !venue) failure(error);
    } finally { refreshing = false; }
  });
}


