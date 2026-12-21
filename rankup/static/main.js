import {initIcons} from "./common.js";

initIcons();
const mode = document.body.dataset.mode;
if (mode === "display" || mode === "public") {
  import("./board.js").then(module => module.startBoard());
} else {
  import("./work.js").then(module => module.startWork());
}

