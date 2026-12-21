import {$, $$, dateTime, empty, escape as e, icon} from "./common.js";
import {actions, body, button, check, confirmAction, contains, ctx, dialog, errorBox,
  field, index, notice, onSubmit, player, records, reload, save, search, select, statuses, submit, table, title} from "./work.js";
import {designPage, settingsPage, backupsPage, bindConfig, bindActions} from "./config.js";
import {hitNames, sportFor, sportPresets, standardHits} from "./sports.js";

const nav = [["home","grid","운영 현황"],["events","trophy","종목"],["participants","users","참가자"],
  ["records","list","기록"],["design","palette","디자인"],["backups","backup","백업"],["settings","settings","설정"]];

const auditNames = {
  "record.add":"점수 등록", "record.edit":"점수 수정", "record.delete":"점수 삭제", "record.undo":"입력 취소",
  "participant.add":"참가자 등록", "participant.edit":"참가자 수정", "participant.delete":"참가자 삭제",
  "participant.restore":"참가자 복구", "event.add":"종목 추가", "event.edit":"종목 수정", "event.delete":"종목 삭제",
  "account.setup":"관리자 설정", "account.add":"운영자 계정 추가", "account.edit":"계정 수정",
  "design.update":"디자인 변경", "design.image":"이미지 변경", "settings.update":"설정 변경",
  "backup.create":"수동 백업", "backup.restore":"백업 복원", "server.stop":"서버 종료"
};

function audit(items) {
  return table(["시각","계정","작업","변경 내용"], items.map(item => [
    e(dateTime(item.at)), e(item.actor), e(auditNames[item.action] || item.action),
    item.before?.score != null ? `${e(item.before.score)} → ${item.after.deleted ? "삭제" : e(item.after.score)}` :
      e(item.after?.score ?? item.after?.name ?? item.before?.name ?? "")
  ]));
}

function dashboard() {
  const d = ctx.data;
  const active = d.events.filter(item => !item.deleted && item.status === "active");
  const health = d.health;
  const minutes = Math.max(0, Math.floor((Date.now() - new Date(health.started).getTime()) / 60000));
  return title("운영 현황", '<a class="button primary" href="/operator">점수 입력 ' + icon("arrow") + '</a>', d.design.booth + " · " + d.design.date) +
    notice(health.backup_error) + notice(health.storage_error) + `<div class="metrics">${[
      ["참가자",d.participants.filter(p => !p.deleted).length,"users"],["종목",d.events.filter(p => !p.deleted).length,"trophy"],
      ["기록",d.records.filter(p => !p.deleted).length,"list"],["진행 중 종목",active.length,"activity"]
    ].map(([label,n,glyph]) => `<div class="metric">${icon(glyph)}<span>${label}</span><b>${n}</b></div>`).join("")}</div>
    <section class="panel"><div class="panel-head"><h2>진행 중인 종목</h2><a href="/admin/events">종목 관리</a></div>
      ${active.length ? `<div class="event-tabs">${active.map(item => `<span class="event-tab">${icon(item.icon)}${e(item.name)}</span>`).join("")}</div>` :
        empty("진행 중인 종목이 없습니다","종목 관리에서 새 종목을 등록하세요.")}</section>
    <section class="panel"><div class="panel-head"><h2>서버 및 백업</h2>${health.can_shutdown ? button("shutdown","서버 종료","","danger") : ""}</div>
      <dl class="facts"><div><dt>서버 상태</dt><dd>실행 중 · ${Math.floor(minutes / 60)}시간 ${minutes % 60}분</dd></div>
        <div><dt>마지막 백업</dt><dd>${e(dateTime(health.last_backup))} ${health.backup_error ? "· 확인 필요" : health.last_backup ? "· 정상" : ""}</dd></div>
        <div><dt>다음 자동 백업</dt><dd>${e(dateTime(health.next_backup))}</dd></div>
        <div><dt>접속 주소</dt><dd>${health.addresses.map(url => `<a href="${e(url)}">${e(url)}</a>`).join(" · ")}</dd></div>
        <div><dt>현장 안내</dt><dd><a target="_blank" rel="noopener noreferrer"
          href="https://codexora-dev.github.io/rankup/#server=${encodeURIComponent(health.public_url.slice(0, -"/leaderboard".length))}">공개 미리보기와 현장 접속 링크 ↗</a></dd></div></dl></section>
    <section class="panel"><div class="panel-head"><h2>최근 기록</h2><a href="/admin/records">전체 기록</a></div>
      ${records(d.records.filter(item => !item.deleted).slice(0,5), false)}</section>
    <section class="panel"><div class="panel-head"><h2>최근 운영 활동</h2></div>${audit(d.audit.slice(0,8))}</section>`;
}

function eventsPage() {
  const events = ctx.data.events.filter(item => !item.deleted).sort((a,b) => a.order - b.order || a.name.localeCompare(b.name,"ko"));
  const aggregation = {best:"최고",latest:"최신",sum:"누적",mean:"평균"};
  return title("종목 관리", button("event-add","종목 추가","","primary"), "채점 방식, 도전 횟수, 공개 여부를 관리합니다.") +
    `<section class="panel sport-presets"><div class="panel-head"><h2>스포츠 빠른 등록</h2></div>
      <div class="preset-grid">${Object.entries(sportPresets).map(([profile, preset]) =>
        `<button type="button" class="preset-button" data-action="event-preset" data-id="${profile}" style="--event-color:${preset.color}">
          ${icon(preset.icon)}<strong>${preset.name}</strong><span>${profile === "baseball" ? "타격별 배점" : profile === "basketball" ? "슛 성공 횟수" : "거리 측정 · cm"}</span>
        </button>`).join("")}</div></section>` +
    `<section class="panel">${table(["종목","채점","공개","진행 상태","관리"],events.map(item => [
      `<span class="event-name" style="--event-color:${e(item.color)}">${icon(item.icon)}<strong>${e(item.name)}</strong></span>`,
      aggregation[item.aggregation] + " · " + (item.direction === "high" ? "높은 점수 우선" : "낮은 점수 우선"),
      item.public ? "공개" : "비공개", `<span class="event-status ${e(item.status)}">${statuses[item.status]}</span>`,
      `<div class="inline-actions">${button("event-edit","수정",item.id)}${button("event-delete","삭제",item.id,"danger")}</div>`
    ]))}</section>`;
}

function eventEditor(item, profile = "custom") {
  const d = item || {icon:"trophy", color:"#94a5ff", unit:"점", minimum:"0", maximum:"100", attempts:3,
    order:0, direction:"high", aggregation:"best", ties:"shared", status:"active", public:true, points:[],
    ...sportPresets[profile]};
  const selectedSport = item ? sportFor(item) : profile;
  const hits = d.hit_values || standardHits;
  const editor = dialog(item ? "종목 수정" : "종목 추가", `<div class="form-grid">
    ${field("종목 이름","name",d.name,'required maxlength="60"')}
    ${field("점수 단위","unit",d.unit,'maxlength="16"')}
    ${select("입력 방식","sport",[["custom","일반 점수"],...Object.entries(sportPresets).map(([key,preset]) => [key,preset.name])], selectedSport)}
    ${select("아이콘","icon",[["trophy","트로피"],["target","과녁"],["timer","타이머"],["basketball","농구공"],["baseball","야구공"],["jump","멀리뛰기"],["medal","메달"],["zap","번개"],["flag","깃발"],["activity","활동"]], d.icon)}
    ${field("종목 색상","color",d.color,'type="color"')}
    ${field("최솟값","minimum",d.minimum,'required inputmode="decimal"')}
    ${field("최댓값","maximum",d.maximum,'required inputmode="decimal"')}
    ${field("최대 도전 횟수","attempts",d.attempts,'type="number" required min="1" max="10000"')}
    ${field("표시 순서","order",d.order,'type="number" required min="0" max="99999"')}
    ${select("점수 방향","direction",[["high","높은 점수 우선"],["low","낮은 점수 우선"]],d.direction)}
    ${select("기록 집계","aggregation",[["best","최고 기록"],["latest","최신 기록"],["sum","누적 기록"],["mean","평균 기록"]],d.aggregation)}
    ${select("공동 순위","ties",[["shared","공동 순위"],["first","먼저 기록한 참가자 우선"]],d.ties)}
    ${select("진행 상태","status",Object.entries(statuses),d.status)}
    ${check("소수점 허용","decimals",d.decimals)}${check("관람객에게 공개","public",d.public)}
    </div><fieldset id="hit-values" class="hit-settings form-grid" hidden>
      <legend>야구 타격별 배점</legend>
      ${hitNames.map((name, i) => field(name, "hit_" + i, hits[i], 'type="number" required min="0" max="10000"')).join("")}
    </fieldset>
    <label class="field"><span>설명</span><textarea name="description" maxlength="500" rows="2">${e(d.description)}</textarea></label>
    ${field("종합 랭킹 순위별 배점 (1위부터 쉼표로 구분)","points",d.points.join(", "),'placeholder="10, 7, 5, 3"')}`,
  async form => {
    const payload = body(form);
    payload.hit_values = payload.sport === "baseball" ? hitNames.map((_, i) => Number(payload["hit_" + i])) : hits;
    hitNames.forEach((_, i) => { delete payload["hit_" + i]; });
    for (const key of ["public","decimals"]) payload[key] = form.elements[key].checked;
    if (payload.points.trim() && !/^\s*\d+\s*(,\s*\d+\s*)*$/.test(payload.points)) throw new Error("순위별 배점을 쉼표로 구분한 정수로 입력하세요.");
    payload.points = payload.points.trim() ? payload.points.split(",").map(Number) : [];
    await save(item ? "events/" + item.id : "events", item ? "PUT" : "POST", payload);
    await reload(true);
  });
  const sportSelect = $("select[name=sport]", editor);
  const hitFields = $("#hit-values", editor);
  const updateHitFields = () => {
    hitFields.hidden = sportSelect.value !== "baseball";
    hitFields.disabled = hitFields.hidden;
  };
  sportSelect.addEventListener("change", updateHitFields);
  updateHitFields();
}

function participantsPage() {
  return title("참가자 관리",button("participant-add","참가자 추가","","primary"),"닉네임 또는 참가 번호로 기록을 확인합니다.") +
    `<section class="panel"><div class="panel-head">${search("filter","닉네임 또는 참가 번호")}</div><div id="filtered"></div></section>`;
}

function participantEditor(item) {
  dialog(item ? "참가자 수정" : "참가자 추가",
    field("닉네임","name",item?.name,'required maxlength="40"') + field("참가 번호 (선택)","number",item?.number,'maxlength="20"'),
  async form => {
    await save(item ? "participants/" + item.id : "participants",item ? "PUT" : "POST",body(form));
    await reload(true);
  });
}

function participantDetails(id) {
  const items = ctx.data.records.filter(item => item.participant_id === id);
  const counts = ctx.data.events.map(event => [e(event.name),items.filter(item => !item.deleted && item.event_id === event.id).length])
    .filter(([,count]) => count);
  dialog(player(ctx.data.participants.find(item => item.id === id)), `<h3>종목별 도전 횟수</h3>
    ${table(["종목","도전"],counts)}<h3>전체 기록</h3>${records(items,false)}`);
}

function recordsPage() {
  return title("기록 관리",'<a class="button primary" href="/operator">점수 입력</a>') +
    `<section class="panel"><div class="panel-head">${search("filter","닉네임·참가 번호·종목")}</div><div id="filtered"></div></section>
    <section class="panel"><div class="panel-head"><h2>최근 기록 변경 이력</h2></div>
      ${audit(ctx.data.audit.filter(item => item.action.startsWith("record.")))}</section>`;
}

function renderFilter() {
  const target = $("#filtered"), query = $("#filter").value, d = ctx.data;
  if (ctx.section === "participants") {
    target.innerHTML = table(["닉네임","참가 번호","기록","상태","관리"],
      d.participants.filter(item => contains(player(item),query)).map(item => [
        e(item.name),e(item.number || "—"),button("participant-details",d.records.filter(r => !r.deleted && r.participant_id === item.id).length + "개 보기",item.id),
        item.deleted ? "삭제" : "등록",
        item.deleted ? button("participant-restore","복구",item.id) : `<div class="inline-actions">
          ${button("participant-edit","수정",item.id)}${button("participant-delete","삭제",item.id,"danger")}</div>`
      ]));
  } else {
    const people = index(d.participants), events = index(d.events);
    target.innerHTML = records(d.records.filter(item => contains(player(people.get(item.participant_id)) + " " + (events.get(item.event_id)?.name || ""),query)));
  }
}

export function renderAdmin(root) {
  const pages = {home:dashboard, events:eventsPage, participants:participantsPage, records:recordsPage, design:designPage, backups:backupsPage, settings:settingsPage};
  const query = $("#filter")?.value;
  const content = pages[ctx.section]();
  if (ctx.section === "home" && $("#admin-content")?.innerHTML === content) return;
  root.innerHTML = `<div class="admin-layout"><aside class="admin-rail"><div class="rail-title">축제 운영</div>
    <nav aria-label="관리자 메뉴">${nav.map(([id,glyph,label]) => `<a href="${id === "home" ? "/admin" : "/admin/" + id}" ${id === ctx.section ? 'aria-current="page"' : ""}>
      ${icon(glyph)}${label}</a>`).join("")}</nav><a class="rail-extra" href="/operator">${icon("arrow")} 점수 입력</a>
    </aside><div class="admin-content" id="admin-content">${content}</div></div>`;
  const filter = $("#filter");
  if (filter) { filter.value = query || ""; filter.addEventListener("input",renderFilter); renderFilter(); }
  bindConfig();
  Object.assign(actions,{
    "event-add": () => eventEditor(),
    "event-preset": id => eventEditor(null, id),
    "event-edit": id => eventEditor(ctx.data.events.find(item => item.id === id)),
    "event-delete": id => confirmAction("종목 삭제","전광판과 새 점수 입력 목록에서 숨깁니다. 기존 기록은 보관됩니다.","events/" + id,"DELETE","삭제"),
    "participant-add": () => participantEditor(),
    "participant-edit": id => participantEditor(ctx.data.participants.find(item => item.id === id)),
    "participant-delete": id => confirmAction("참가자 삭제","이 참가자의 기록을 랭킹에서 숨깁니다. 나중에 복구할 수 있습니다.","participants/" + id,"DELETE","삭제"),
    "participant-restore": id => confirmAction("참가자 복구","기존 유효 기록이 랭킹에 다시 표시됩니다.","participants/" + id + "/restore","POST","복구"),
    "participant-details": participantDetails,
    shutdown: () => confirmAction("서버 정상 종료","종료 백업을 만든 뒤 연결을 종료합니다.","shutdown","POST","종료",
      async () => { root.innerHTML = empty("종료 요청을 보냈습니다","서버 창에서 종료 백업이 완료됐는지 확인하세요."); })
  });
  bindActions();
}

