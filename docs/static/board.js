import {$, api, empty, escape, formatNumber, icon, liveFeed, liveState, toast} from "./common.js";

const display = document.body.dataset.mode === "display";
const labels = {active: "진행 중", paused: "일시 중지", closed: "종료", preview: "예시"};
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)");
const cards = new Map();
let board, audio, soundEnabled = false;
let fetching = false, pending, motions = new Map(), motionTimer;
let artKey, defaultMusicLoop;

function renderDesign() {
  const d = board.design;
  $("#booth").textContent = d.booth;
  $("#festival").textContent = d.festival;
  $("#hero-date").textContent = d.date;
  $("#hero-date").hidden = !d.date;
  if (document.body.dataset.mode !== "preview") document.title = d.booth + " · RankUp";
  document.body.dataset.theme = d.theme;
  document.body.classList.toggle("no-motion", !d.animation);
  document.documentElement.style.setProperty("--chosen-accent", d.accent);
  const hero = $("#hero");
  hero.classList.toggle("has-art", d.artwork || board.images.includes("background"));
  const key = JSON.stringify([d.artwork, board.image_versions]);
  if (artKey !== key) {
    hero.style.setProperty("--hero-art", board.images.includes("background")
      ? 'url("/api/art/background?v=' + board.image_versions.background + '")'
      : d.artwork ? 'url("' + new URL("./booth-hero.webp", import.meta.url).href + '")' : "none");
    const logo = $("#booth-logo");
    logo.hidden = !board.images.includes("logo");
    if (!logo.hidden) logo.src = "/api/art/logo?v=" + board.image_versions.logo;
    artKey = key;
  }
  const count = $("#player-count");
  if (count) count.textContent = formatNumber(board.participants);
  if (display) {
    $("#sound").hidden = !d.sound;
    updateMusic();
  }
}

function renderPodium(event) {
  return `<div class="podium" aria-label="상위 3위">${[2, 1, 3].map(rank => {
    const winners = event.rows.filter(row => row.rank === rank);
    const winner = winners[0];
    return `<div class="podium-place place-${rank}${winner ? "" : " vacant"}">
      <div class="place-top">${icon(rank === 1 ? "trophy" : "medal")}<span>${rank}위</span></div>
      <div class="place-name">${winner ? escape(winner.name) : "—"}${winners.length > 1 ? `<small> 외 ${winners.length - 1}명</small>` : ""}</div>
      <div class="place-score">${winner ? `${escape(formatNumber(winner.score))} <small>${escape(event.unit)}</small>` : "—"}</div>
    </div>`;
  }).join("")}</div>`;
}

function renderTable(event, rows) {
  const shifts = motions.get(event.id);
  return `<table aria-label="${escape(event.name)} 전체 순위"><thead><tr>
    <th scope="col">순위</th><th scope="col">참가자</th><th scope="col">기록</th>
    </tr></thead><tbody>${rows.map(row => {
    const change = shifts?.get(row.id);
    const marker = change > 0 ? `<span class="rise" aria-label="${change}위 상승">▲${change}</span>`
      : change < 0 ? `<span class="fall" aria-label="${-change}위 하락">▼${-change}</span>`
      : row.recent ? '<span class="new-record" aria-label="신규 기록">NEW</span>' : "";
    return `<tr class="${change ? "changed" : ""}">
      <td class="rank-index">${row.rank}${marker}</td>
      <td><strong>${escape(row.name)}</strong>${row.number ? `<small>#${escape(row.number)}</small>` : ""}</td>
      <td><b>${escape(formatNumber(row.score))}</b> <small>${escape(event.unit)}</small></td>
    </tr>`;
  }).join("")}</tbody></table>`;
}

function updateMarkup(element, markup) {
  if (element.renderedMarkup === markup) return;
  element.innerHTML = markup;
  element.renderedMarkup = markup;
}

function getCard(event) {
  if (cards.has(event.id)) return cards.get(event.id);
  const element = document.createElement("section");
  element.className = "event-board";
  const headingId = "event-heading-" + event.id;
  element.setAttribute("aria-labelledby", headingId);
  const head = document.createElement("header");
  const podium = document.createElement("div");
  podium.className = "event-podium";
  const table = document.createElement("div");
  table.className = "rank-list";
  table.setAttribute("role", "region");
  table.setAttribute("aria-labelledby", headingId);
  element.append(head, podium, table);
  const card = {element, head, podium, table, headingId};
  cards.set(event.id, card);
  return card;
}

function render() {
  renderDesign();
  const search = $("#rank-search");
  const searchAvailable = board.events.some(event => event.rows.length);
  if (search) search.disabled = !searchAvailable;
  const query = !display && searchAvailable && search ? search.value.trim().toLowerCase() : "";
  const grid = $("#event-boards");
  const currentIds = new Set(board.events.map(event => event.id));
  for (const [id, card] of cards) {
    if (!currentIds.has(id)) {
      card.element.remove();
      cards.delete(id);
    }
  }

  let cursor = grid.firstElementChild;
  let visible = 0;
  for (const event of board.events) {
    const card = getCard(event);
    card.element.style.setProperty("--event-color", event.color);
    if (card.element !== cursor) grid.insertBefore(card.element, cursor);
    cursor = card.element.nextElementSibling;
    const rows = query ? event.rows.filter(row => (row.name + " " + row.number).toLowerCase().includes(query)) : event.rows;
    card.element.hidden = Boolean(query && !rows.length);
    if (card.element.hidden) continue;
    visible += 1;
    updateMarkup(card.head, `<div class="event-board-title"><span class="event-board-icon">${icon(event.icon)}</span>
      <h3 id="${escape(card.headingId)}">${escape(event.name)}</h3>
      <span class="event-status ${event.status}">${labels[event.status]}</span></div>
      ${event.description ? `<p class="event-board-description">${escape(event.description)}</p>` : ""}
      ${event.best == null ? "" : `<div class="event-meta">최고 기록 <strong>${escape(formatNumber(event.best))} ${escape(event.unit)}</strong></div>`}`);
    card.podium.hidden = Boolean(query || !rows.length);
    if (!card.podium.hidden) updateMarkup(card.podium, renderPodium(event));
    card.table.tabIndex = display && rows.length ? 0 : -1;
    const offset = card.table.scrollTop;
    updateMarkup(card.table, rows.length ? renderTable(event, rows) :
      empty("아직 기록이 없습니다", "첫 기록이 등록되면 순위가 표시됩니다."));
    card.table.scrollTop = offset;
  }

  const fallback = $("#board-message");
  grid.hidden = !visible;
  fallback.hidden = Boolean(visible);
  if (!visible) {
    updateMarkup(fallback, query ? empty("검색 결과가 없습니다", "닉네임이나 참가 번호를 확인하세요.") :
      empty("공개된 종목이 없습니다", "등록된 종목이 공개되면 여기에 표시됩니다."));
  }
}

function recordChange(previous, event) {
  if (!previous || !event.rows.length) return;
  if (event.best != null && (previous.best == null || (event.direction === "low"
    ? Number(event.best) < Number(previous.best)
    : Number(event.best) > Number(previous.best)))) {
    return "신기록! " + event.name + " · " + formatNumber(event.best) + " " + event.unit;
  }
  const leaders = new Set(previous.rows.filter(row => row.rank === 1).map(row => row.id));
  const newLeader = event.rows.find(row => row.rank === 1 && !leaders.has(row.id));
  if (newLeader) return event.name + " · 새로운 1위 " + newLeader.name;
}

function registerChanges(previousBoard) {
  const previousEvents = new Map(previousBoard?.events.map(event => [event.id, event]));
  const celebrations = [];
  motions = new Map();
  for (const event of board.events) {
    const previous = previousEvents.get(event.id);
    if (!previous) continue;
    const ranks = new Map(previous.rows.map(row => [row.id, row.rank]));
    const shifts = new Map();
    for (const row of event.rows) {
      const oldRank = ranks.get(row.id);
      if (oldRank && oldRank !== row.rank) shifts.set(row.id, oldRank - row.rank);
    }
    if (shifts.size) motions.set(event.id, shifts);
    const message = display && recordChange(previous, event);
    if (message) celebrations.push({id: event.id, message});
  }
  clearTimeout(motionTimer);
  if (motions.size) {
    motionTimer = setTimeout(() => { motions.clear(); render(); }, 10000);
  }
  return celebrations;
}

function celebrate(changes) {
  if (!changes.length) return;
  toast(changes.length === 1 ? changes[0].message : "종목 " + changes.length + "개의 상위 기록이 갱신됐습니다.");
  if (board.design.animation && !reduceMotion.matches) {
    for (const {id} of changes) {
      cards.get(id)?.podium.animate([{filter: "brightness(1.6)", transform: "scale(.985)"},
        {filter: "none", transform: "none"}], {duration: 850, easing: "ease-out"});
    }
  }
  if (audio?.state === "running" && soundEnabled && board.design.sound) {
    [523, 659, 784].forEach((frequency, index) => {
      const oscillator = audio.createOscillator(), envelope = audio.createGain();
      const start = audio.currentTime + index * .12;
      oscillator.frequency.value = frequency;
      envelope.gain.setValueAtTime(.055, start);
      envelope.gain.exponentialRampToValueAtTime(.001, start + .17);
      oscillator.connect(envelope).connect(audio.destination);
      oscillator.start(start);
      oscillator.stop(start + .18);
    });
  }
}

async function refresh(online) {
  pending = online;
  if (fetching) return;
  fetching = true;
  try {
    while (pending !== undefined) {
      const connected = pending;
      pending = undefined;
      try {
        const previous = board;
        board = await api("board");
        const changes = previous?.revision !== board.revision ? registerChanges(previous) : [];
        $("#operation-info").hidden = false;
        render();
        liveState(connected === null ? "connecting" : connected ? "online" : "offline");
        celebrate(changes);
      } catch (error) {
        liveState(error.status ? "error" : "offline");
        board = null;
        clearTimeout(motionTimer);
        cards.clear();
        const grid = $("#event-boards");
        grid.replaceChildren();
        grid.hidden = true;
        $("#rank-search").disabled = true;
        $("#operation-info").hidden = true;
        if (display) $("#background-music").pause();
        const message = $("#board-message");
        message.hidden = false;
        updateMarkup(message, empty("현장 서버에 연결할 수 없습니다", error.message) +
          '<div class="offline-preview-link"><a class="button subtle" href="https://codexora-dev.github.io/rankup/" target="_blank" rel="noopener noreferrer">디자인 미리보기 ↗</a></div>');
      }
    }
  } finally {
    fetching = false;
  }
}

function syncMusicButtons() {
  const player = $("#background-music");
  $("#music-play").textContent = player.paused ? "음악 재생" : "음악 일시정지";
  const repeat = $("#music-repeat");
  repeat.setAttribute("aria-pressed", String(player.loop));
  repeat.textContent = player.loop ? "반복 켜짐" : "반복 꺼짐";
}

function updateMusic() {
  const player = $("#background-music");
  const enabled = board.design.music_enabled && Boolean(board.music_version);
  $("#music-panel").hidden = !enabled;
  if (!enabled) player.pause();
  if (enabled && player.dataset.version !== board.music_version) {
    player.dataset.version = board.music_version;
    player.src = "/api/music?v=" + encodeURIComponent(board.music_version);
  }
  if (defaultMusicLoop !== board.design.music_loop) {
    defaultMusicLoop = board.design.music_loop;
    player.loop = defaultMusicLoop;
  }
  syncMusicButtons();
}

function startDisplay() {
  const player = $("#background-music");
  player.volume = .28;
  ["play", "pause", "ended"].forEach(event => player.addEventListener(event, syncMusicButtons));
  $("#music-repeat").addEventListener("click", () => {
    player.loop = !player.loop;
    syncMusicButtons();
  });
  $("#music-play").addEventListener("click", async () => {
    if (!player.paused) {
      player.pause();
      return;
    }
    try { await player.play(); }
    catch { toast("배경 음악을 재생할 수 없습니다. 관리자 화면에서 음악 파일을 확인하세요.", true); }
  });
  $("#fullscreen").addEventListener("click", async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await document.documentElement.requestFullscreen();
    } catch { toast("브라우저의 전체 화면 메뉴를 사용하세요.", true); }
  });
  document.addEventListener("fullscreenchange", () => {
    $("#fullscreen").textContent = document.fullscreenElement ? "전체 화면 종료" : "전체 화면";
  });
  $("#sound").addEventListener("click", async event => {
    const control = event.currentTarget;
    try {
      if (!audio) audio = new AudioContext();
      if (audio.state !== "running") await audio.resume();
      soundEnabled = !soundEnabled;
      control.textContent = soundEnabled ? "효과음 끄기" : "효과음 켜기";
    } catch { toast("이 브라우저에서 효과음을 사용할 수 없습니다.", true); }
  });
  setInterval(() => {
    if (reduceMotion.matches || !board?.design.animation || document.hidden) return;
    for (const {table, element} of cards.values()) {
      if (element.hidden || table.matches(":hover, :focus-within")) continue;
      const limit = table.scrollHeight - table.clientHeight;
      if (limit > 1) table.scrollTop = table.scrollTop >= limit - 1 ? 0 : table.scrollTop + 1;
    }
  }, 45);
}

export function renderPreview(example) {
  board = example;
  render();
}

export function startBoard() {
  $("#rank-search").addEventListener("input", () => { if (board) render(); });
  if (display) startDisplay();
  refresh(null);
  liveFeed(refresh);
}

