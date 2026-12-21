import {$, initIcons} from "./common.js";
import {renderPreview} from "./board.js";
import {sportPresets} from "./sports.js";

const scores = {
  baseball: ["18", "15", "12"],
  basketball: ["9", "7", "6"],
  standing_jump: ["198.5", "186", "173.5"]
};
const events = Object.entries(sportPresets).map(([id, preset]) => ({
  ...preset,
  id,
  status: "preview",
  best: scores[id][0],
  rows: scores[id].map((score, index) => ({
    id: "example-" + index,
    rank: index + 1,
    name: ["예시 A", "예시 B", "예시 C"][index],
    score
  }))
}));

function serverOrigin(input) {
  const raw = input.trim();
  if (!raw || /^[/\\]/.test(raw) || /[\\\s]/.test(raw)) throw new Error("현장 서버 주소를 확인하세요.");
  const url = new URL(/^[a-z][a-z0-9+.-]*:\/\//i.test(raw) ? raw : "http://" + raw);
  if (!["http:", "https:"].includes(url.protocol) || !url.hostname || url.username || url.password ||
      !["/", "/leaderboard", "/leaderboard/"].includes(url.pathname) || url.search || url.hash) {
    throw new Error("부스에서 안내한 서버 주소를 입력하세요.");
  }
  return url.origin;
}

const form = $("#connect-form");
const input = form.elements.server;
const feedback = $("#connect-error");
const supplied = new URLSearchParams(location.hash.slice(1)).get("server");
if (supplied) {
  try { input.value = serverOrigin(supplied); } catch {}
}
form.addEventListener("submit", event => {
  event.preventDefault();
  feedback.hidden = true;
  try {
    const target = serverOrigin(input.value) + "/leaderboard";
    open(target, "_blank", "noopener,noreferrer");
  } catch {
    feedback.textContent = "부스에서 안내한 주소를 입력하세요. 예: 192.168.0.10:8000";
    feedback.hidden = false;
    input.focus();
  }
});
input.addEventListener("input", () => { feedback.hidden = true; });

initIcons();
renderPreview({
  design: {
    festival: $("#festival").textContent, booth: $("#booth").textContent, date: $("#hero-date").textContent,
    theme: "arena", accent: "#94a5ff", artwork: true, animation: false
  },
  images: [], image_versions: {}, events
});

