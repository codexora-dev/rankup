import {$} from "./common.js";

export const sportPresets = {
  standing_jump: {name: "제자리멀리뛰기", icon: "jump", color: "#16826a", unit: "cm", minimum: "0", maximum: "400",
    decimals: true, description: "뛴 거리를 cm로 기록합니다."}
};

export function sportFor(event) {
  if (!event) return "custom";
  const name = event.name.normalize("NFKC").replace(/\s/g, "");
  if (event.sport === "standing_jump" || !event.sport && ["제자리멀리뛰기", "멀리뛰기"].includes(name)) {
    return "standing_jump";
  }
  return "custom";
}

export function scoreTools(event) {
  if (sportFor(event) !== "standing_jump" || event.unit.trim().toLowerCase() !== "cm") return "";
  return '<details class="distance-tool"><summary>m로 측정한 거리 변환</summary><div class="distance-fields">' +
    '<label class="field"><span>측정 거리 (m)</span><input data-meters inputmode="decimal" placeholder="1.85" maxlength="12"></label>' +
    '<button class="button subtle" type="button" data-score-convert>cm로 입력</button></div></details>';
}

export function applyScoreTool(scope, event, input) {
  const raw = $("[data-meters]", scope).value.trim();
  if (!/^\d+(?:\.\d+)?$/.test(raw)) throw new Error("m 단위 거리를 숫자로 입력하세요. 예: 1.85");
  const value = Number((Number(raw) * 100).toFixed(4));
  if (value < Number(event.minimum) || value > Number(event.maximum)) {
    throw new Error("이 종목은 " + event.minimum + "~" + event.maximum + " " + event.unit + "까지 입력할 수 있습니다.");
  }
  if (!event.decimals && !Number.isInteger(value)) throw new Error("이 종목은 정수만 저장할 수 있습니다.");
  input.value = String(value);
}

