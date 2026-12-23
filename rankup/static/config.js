import {$, $$, dateTime, escape as e} from "./common.js";
import {actions, body, button, check, confirmAction, ctx, dialog, errorBox, field, notice,
  onSubmit, reload, save, select, submit, table, title} from "./work.js";

export function designPage() {
  const d = ctx.data.design;
  return title("디자인",'<a class="button subtle" href="/display" target="_blank" rel="noopener">전광판 미리 보기 ↗</a>') +
    `<form class="panel stack" id="design-form"><h2>브랜딩</h2><div class="form-grid">
      ${field("행사 이름","festival",d.festival,'required maxlength="60"')}
      ${field("부스 이름","booth",d.booth,'required maxlength="60"')}
      ${field("행사 날짜","date",d.date,'maxlength="32"')}
      ${field("메인 색상","accent",d.accent,'type="color"')}
      ${select("전광판 테마","theme",[["arena","아레나"],["midnight","미드나이트"],["contrast","고대비"]],d.theme)}
      </div><div class="toggle-row">${check("기본 마스코트 배경","artwork",d.artwork)}
      ${check("애니메이션","animation",d.animation)}${check("효과음 사용 허용","sound",d.sound)}
      ${check("배경 음악 사용","music_enabled",d.music_enabled)}${check("배경 음악 기본 반복","music_loop",d.music_loop)}</div>
      ${errorBox}<div class="form-actions">${submit("디자인 저장")}</div>
    </form><section class="panel stack"><h2>이미지</h2><p class="muted">PNG, JPG, WebP · 파일당 최대 5MB</p>
      ${[["logo","로고"],["background","배경 이미지"]].map(([key,label]) => `<form data-upload="${key}" class="upload-row">
        ${ctx.data.images.includes(key) ? `<img src="/api/art/${key}?t=${Date.now()}" alt="현재 ${label}">` : ""}
        ${field(label,"file","",'type="file" accept="image/png,image/jpeg,image/webp" required')}
        <div class="inline-actions">${submit("업로드")}${ctx.data.images.includes(key) ? button("image-remove","제거",key,"danger") : ""}</div>
        ${errorBox}</form>`).join("")}
    </section>
    <section class="panel stack"><h2>전광판 배경 음악</h2>
      <p class="muted break">${e(ctx.data.music_name || (ctx.data.default_music ? "기본 음악 · 뭉탱이 월드" : "MP3 또는 WAV 파일을 올려 주세요."))}</p>
      <form class="upload-row" id="music-form">
        ${field("음악 파일 (10MB 이하)","file","",'type="file" accept=".mp3,.wav,audio/mpeg,audio/wav" required')}
        <div class="inline-actions">${submit("음악 업로드")}${ctx.data.music_name ? button("music-remove","음악 제거","","danger") : ""}</div>
        ${errorBox}
      </form>
    </section>`;
}

export function backupsPage() {
  const d = ctx.data;
  return title("백업 및 복원",button("backup","지금 백업","","primary"),"복원하면 참가자, 기록, 디자인, 계정이 백업 시점으로 돌아갑니다.") +
    notice(d.health.backup_error) + `<section class="panel"><div class="panel-head"><h2>서버에 저장된 ZIP</h2>
    <span class="muted">${d.backups.length}개</span></div>${table(["파일","생성 시각","크기","복원"],d.backups.map(item => [
      `<span class="break">${e(item.name)}</span>`,e(dateTime(item.time * 1000)),e(Math.max(1,Math.round(item.size / 1024))+" KB"),
      button("restore","복원",item.name,"danger")
    ]))}</section>`;
}

export function settingsPage() {
  const d = ctx.data, s = d.settings;
  return title("시스템 설정",button("account-add","운영자 계정 추가")) +
    `<form class="panel stack" id="settings-form"><h2>전광판과 백업</h2><div class="form-grid">
      ${field("자동 백업 간격 (분)","interval",s.interval,'type="number" required min="1" max="1440"')}
      ${field("로컬 백업 보관 기간 (일)","retention",s.retention,'type="number" required min="1" max="365"')}
      ${field("최대 로컬 백업 개수","backup_limit",s.backup_limit,'type="number" required min="3" max="1000"')}
      ${field("외부 백업 폴더 (선택)","external_path",s.external_path,'maxlength="800" placeholder="E:\\RankUp-Backups"')}
      ${field("QR에 사용할 서버 주소 (선택)","public_url",s.public_url,'maxlength="300" placeholder="http://192.168.0.10:8000"')}
      </div><p class="muted break">현재 QR 주소 · ${e(d.health.public_url)}</p>
      <div class="toggle-row">${check("종합 랭킹 표시","overall",s.overall)}</div>
      ${errorBox}<div class="form-actions">${submit("설정 저장")}</div>
    </form><section class="panel"><div class="panel-head"><h2>계정 관리</h2></div>
      ${table(["계정","권한","상태","관리"],d.users.map(user => [e(user.username),user.role === "admin" ? "최고 관리자" : "운영자",
        user.active ? "활성" : "비활성",button("account-edit","수정",user.id)]))}</section>`;
}

function editAccount(item) {
  dialog(item ? "계정 수정" : "운영자 추가",
    (item ? `<p>${e(item.username)}</p>` : field("계정 이름","username","",'required minlength="3" maxlength="32" autocomplete="off"')) +
    field(item ? "새 비밀번호 (선택)" : "비밀번호","password","","type=password minlength=10 maxlength=128 autocomplete=new-password " + (item ? "" : "required")) +
    (item?.role === "operator" ? check("계정 활성화","active",item.active) : ""),
  async form => {
    const payload = body(form);
    if (item) { payload.active = form.elements.active?.checked ?? true; payload.password ||= null; }
    await save(item ? "accounts/" + item.id : "accounts", item ? "PUT" : "POST", payload);
    if (item?.username === ctx.session.username && payload.password) location.reload(); else await reload(true);
  });
}

export function bindConfig() {
  for (const [id,path,keys] of [["design-form","design",["artwork","animation","sound","music_enabled","music_loop"]],
    ["settings-form","settings",["overall"]]]) {
    const form = $("#" + id);
    if (!form) continue;
    onSubmit(form, async form => {
      const payload = path === "settings" ? {...ctx.data.settings, ...body(form)} : body(form);
      keys.forEach(key => { payload[key] = form.elements[key].checked; });
      await save(path,"PUT",payload);
      await reload(true);
    });
  }
  const musicForm = $("#music-form");
  if (musicForm) onSubmit(musicForm, async form => {
    const file = form.elements.file.files[0];
    await save("music?name=" + encodeURIComponent(file.name), "PUT", file, "배경 음악을 저장했습니다.");
    await reload(true);
  });
  $$("[data-upload]").forEach(form => onSubmit(form, async form => {
    await save("art/" + form.dataset.upload,"PUT",form.elements.file.files[0],"이미지를 저장했습니다.");
    await reload(true);
  }));
}

export function bindActions() {
  Object.assign(actions,{
    "account-add": () => editAccount(),
    "account-edit": id => editAccount(ctx.data.users.find(item => item.id === id)),
    "music-remove": () => confirmAction("배경 음악 제거","업로드한 음악을 전광판에서 제거합니다.","music","DELETE","제거"),
    "image-remove": id => confirmAction("이미지 제거","업로드된 이미지를 전광판에서 제거합니다.","art/" + id,"DELETE","제거"),
    backup: async (_,control) => {
      control.disabled = true;
      try { await save("backups","POST",undefined,"ZIP 백업을 만들었습니다."); await reload(true); }
      finally { control.disabled = false; }
    },
    restore: id => confirmAction("백업 복원",id + " 파일을 복원합니다. 현재 데이터를 먼저 백업하고 모든 계정의 세션을 종료합니다.",
      "backups/" + encodeURIComponent(id) + "/restore","POST","복원",async () => { location.reload(); })
  });
}

