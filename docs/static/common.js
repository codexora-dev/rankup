export const $ = (selector, scope = document) => scope.querySelector(selector);
export const $$ = (selector, scope = document) => [...scope.querySelectorAll(selector)];
export const escape = (value = "") => String(value ?? "").replace(/[&<>"']/g, c => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
}[c]));

const glyphs = {
  trophy: '<path d="M8 21h8m-4-4v4M7 4h10v7a5 5 0 0 1-10 0V4Zm0 2H4v2a4 4 0 0 0 3 4m10-6h3v2a4 4 0 0 1-3 4"/>',
  target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
  timer: '<circle cx="12" cy="14" r="8"/><path d="M10 2h4m-2 8v4l2 2m4-9 2-2"/>',
  baseball: '<circle cx="12" cy="12" r="9"/><path d="M7 4c4 4 4 12 0 16M17 4c-4 4-4 12 0 16M6 9l4-1m-4 7 4 1m4-8 4 1m-4 7 4-1"/>',
  jump: '<path d="M3 20h18m-13-4 8-10m-6 0h6v6M4 16h2m13 0h1"/>',
  basketball: '<circle cx="12" cy="12" r="9"/><path d="m6 6 12 12M6 18 18 6M3 11a11 11 0 0 0 8-8m2 18a11 11 0 0 1 8-8"/>',
  medal: '<circle cx="12" cy="15" r="5"/><path d="M9 11 5 3h5l4 7m1 1 4-8h-5l-2 4"/>',
  zap: '<path d="m13 2-9 12h7l-1 8 10-12h-7l1-8z"/>',
  flag: '<path d="M5 21V4m0 1c5-4 9 4 15 0v11c-6 4-10-4-15 0"/>',
  activity: '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
  search: '<circle cx="11" cy="11" r="6"/><path d="m16 16 4 4"/>',
  qr: '<path d="M3 3h7v7H3zm11 0h7v7h-7zM3 14h7v7H3zm11 0h3v3h-3zm7 0v3m-7 4h7v-2"/>',
  grid: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 10h18M10 10v11"/>',
  users: '<circle cx="9" cy="8" r="3"/><path d="M3 20v-2a5 5 0 0 1 5-5h2a5 5 0 0 1 5 5v2m1-15a3 3 0 0 1 0 6m3 9v-2a5 5 0 0 0-2-4"/>',
  list: '<path d="M9 6h12M9 12h12M9 18h12M3 6h2m-2 6h2m-2 6h2"/>',
  palette: '<path d="M12 3a9 9 0 1 0 0 18h2a2 2 0 0 0 1-4c-1-.6-.5-2 .5-2H18a3 3 0 0 0 3-3 9 9 0 0 0-9-9Z"/><path d="M7 12h.01M10 7h.01m5 0h.01m3 4h.01"/>',
  backup: '<path d="M4 10h16v10H4zM3 4h18v6H3zm6 10h6"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="m10 3-1 3-3 1-3 2 1 3-1 3 3 2 3 1 1 3h4l1-3 3-1 3-2-1-3 1-3-3-2-3-1-1-3z"/>',
  arrow: '<path d="M5 12h14m-6-6 6 6-6 6"/>',
  plus: '<path d="M12 5v14M5 12h14"/>'
};
export function icon(name) {
  return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    (Object.hasOwn(glyphs, name) ? glyphs[name] : glyphs.trophy) + '</svg>';
}
export function initIcons() {
  $$("[data-icon]").forEach(el => { el.innerHTML = icon(el.dataset.icon); });
}

let auth = {};
export function setAuth(value) { auth = value; }

export async function api(path, options = {}) {
  const headers = {...options.headers};
  if (options.method && options.method !== "GET") {
    headers["X-RankUp-Request"] = "1";
    if (auth.csrf) headers["X-RankUp-CSRF"] = auth.csrf;
  }
  let body = options.body;
  if (body !== undefined && !(body instanceof Blob)) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch("/api/" + path, {...options, body, headers, cache: "no-store"});
  } catch {
    throw new Error("서버에 연결할 수 없습니다. 같은 Wi-Fi에 연결돼 있는지 확인하세요.");
  }
  const value = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(typeof value.detail === "string" ? value.detail : "요청을 처리하지 못했습니다.");
    error.status = response.status;
    throw error;
  }
  return value;
}

let toastTimer;
export function toast(message, error = false) {
  const el = $("#toast");
  el.textContent = message;
  el.classList.toggle("error", error);
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, error ? 11000 : 4200);
}

export function liveState(state) {
  const el = $("#live");
  el.dataset.state = state;
  $("span", el).textContent = {online: "실시간 연결", offline: "재연결 중", connecting: "연결 중", error: "서버 오류"}[state];
}

export function liveFeed(onUpdate) {
  let current, heartbeat, retry, failures = 0;
  function connect() {
    if (current && current.readyState < 2) return;
    clearTimeout(retry);
    const url = new URL("/ws", location.href);
    url.protocol = location.protocol === "https:" ? "wss:" : "ws:";
    const ws = current = new WebSocket(url);
    function checkHeartbeat() {
      clearTimeout(heartbeat);
      heartbeat = setTimeout(() => ws.close(), 28000);
    }
    checkHeartbeat();
    ws.onmessage = () => {
      checkHeartbeat();
      failures = 0;
      onUpdate(true);
    };
    ws.onerror = () => ws.close();
    ws.onclose = () => {
      if (current !== ws) return;
      clearTimeout(heartbeat);
      liveState("offline");
      onUpdate(false);
      retry = setTimeout(connect, Math.min(10000, 850 * 2 ** failures++) + 150 * Math.random());
    };
  }
  connect();
  window.addEventListener("online", connect);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) { connect(); onUpdate(current?.readyState === 1); }
  });
}
export const formatNumber = value => value == null ? "—" : String(value).replace(/\B(?=(\d{3})+(?!\d)(?=\.|$))/g, ",");
export const dateTime = value => value ? new Intl.DateTimeFormat("ko-KR", {dateStyle: "short", timeStyle: "medium"}).format(new Date(value)) : "—";
export const empty = (heading, detail) => '<div class="empty"><span class="empty-icon">' + icon("trophy") + '</span><strong>' + escape(heading) + '</strong>' +
  (detail ? '<p>' + escape(detail) + '</p>' : "") + '</div>';

