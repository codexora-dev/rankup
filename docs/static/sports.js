import {$, escape} from "./common.js";

export const hitNames = ["안타", "2루타", "3루타", "홈런"];
export const standardHits = [1, 2, 3, 4];
export const sportPresets = {
  baseball: {name: "야구", icon: "baseball", color: "#ff987a", unit: "점", minimum: "0", maximum: "100",
    decimals: false, description: "타격 결과를 누르면 정해진 배점이 더해집니다."},
  basketball: {name: "농구", icon: "basketball", color: "#ffc771", unit: "개", minimum: "0", maximum: "50",
    decimals: false, description: "한 도전에서 성공한 슛 개수를 기록합니다."},
  standing_jump: {name: "제자리멀리뛰기", icon: "jump", color: "#6ee7b7", unit: "cm", minimum: "0", maximum: "400",
    decimals: true, description: "뛴 거리를 cm로 기록합니다."}
};

// Recognize these names when loading events created before input profiles existed.
export function sportFor(event) {
  if (!event) return "custom";
  if (event.sport) return event.sport;
  const name = event.name.normalize("NFKC").replace(/\s/g, "");
  if (name === "멀리뛰기") return "standing_jump";
  return Object.keys(sportPresets).find(key => sportPresets[key].name === name) || "custom";
}

const adjust = (label, delta) =>
  '<button class="button subtle" type="button" data-score-delta="' + delta + '">' + escape(label) + '</button>';
const reset = '<button class="button subtle" type="button" data-score-clear>초기화</button>';

export function scoreTools(event) {
  const sport = sportFor(event);
  if (sport === "baseball") {
    const weights = event.hit_values || standardHits;
    return '<div class="score-shortcuts" role="group" aria-label="야구 빠른 입력">' + hitNames.map((name, i) =>
      adjust(name + " +" + weights[i], weights[i])).join("") + '</div><div class="score-shortcuts secondary">' +
      adjust("−1", -1) + reset + '</div>';
  }
  if (sport === "basketball") {
    return '<div class="score-shortcuts" role="group" aria-label="농구 빠른 입력">' +
      adjust("−1", -1) + adjust("성공 +1", 1) + adjust("+5", 5) + reset + '</div>';
  }
  if (sport === "standing_jump" && event.unit.trim().toLowerCase() === "cm") {
    return '<details class="distance-tool"><summary>m로 측정한 거리 변환</summary><div class="distance-fields">' +
      '<label class="field"><span>측정 거리 (m)</span><input data-meters inputmode="decimal" placeholder="1.85" maxlength="12"></label>' +
      '<button class="button subtle" type="button" data-score-convert>cm로 입력</button></div></details>';
  }
  return "";
}

export function applyScoreTool(scope, control, event, input) {
  if (control.hasAttribute("data-score-clear")) {
    input.value = "";
    return;
  }
  const convert = control.hasAttribute("data-score-convert");
  const raw = (convert ? $("[data-meters]", scope).value : input.value).trim();
  if ((convert || raw) && !/^-?(?:\d+(?:\.\d*)?|\.\d+)$/.test(raw)) {
    throw new Error(convert ? "m 단위 거리를 숫자로 입력하세요. 예: 1.85" : "현재 점수를 숫자로 입력하세요.");
  }
  const value = convert ? Number(raw) * 100 : (raw ? Number(raw) : 0) + Number(control.dataset.scoreDelta);
  const rounded = Number(value.toFixed(4));
  if (rounded < Number(event.minimum) || rounded > Number(event.maximum)) {
    throw new Error("이 종목은 " + event.minimum + "~" + event.maximum + " " + event.unit + "까지 입력할 수 있습니다.");
  }
  if (!event.decimals && !Number.isInteger(rounded)) throw new Error("이 종목은 정수만 저장할 수 있습니다.");
  input.value = String(rounded);
}

