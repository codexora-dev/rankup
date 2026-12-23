import {$} from "./common.js";
import {renderPreview} from "./board.js";
import {sportPresets} from "./sports.js";

const example = {
  ...sportPresets.standing_jump,
  id: "standing_jump",
  status: "preview",
  best: "198.5",
  rows: ["198.5", "186", "173.5"].map((score, index) => ({
    id: "example-" + index,
    rank: index + 1,
    name: ["예시 A", "예시 B", "예시 C"][index],
    score
  }))
};

renderPreview({
  design: {
    festival: $("#festival").textContent, booth: $("#booth").textContent, date: $("#hero-date").textContent,
    theme: "arena", accent: "#94a5ff", artwork: true, animation: false
  },
  images: [], image_versions: {}, events: [example]
});

