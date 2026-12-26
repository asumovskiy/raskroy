import {
  $,
  el,
  icon,
  button,
  dim,
  mm,
  number,
  direction,
  pad,
  svgNode,
} from "./documents.js";

let data,
  page,
  index = 0,
  step = 0,
  zoom = 1,
  timer = 0,
  selected = 0,
  drag = null;
const viewport = $("viewport"),
  drawing = $("drawing");
export const sheetNumber = () => index;
export function setDrawing(result) {
  data = result;
  const s = result.summary;
  $("sheet").replaceChildren(
    ...data.pages.map(
      (p, i) => new Option(`Лист ${i + 1} · ${p.pieces.length} шт.`, String(i)),
    ),
  );
  $("sheet").disabled = s.sheets === 1;
  $("ofTotal").textContent = `/ ${pad(s.sheets)}`;
  const pct = (100 * s.used) / s.area;
  $("yield").textContent = number(pct) + "%";
  document.querySelector(".ring").style.setProperty("--used", pct + "%");
  $("ncuts").textContent = s.cuts;
  $("nparts").textContent = s.pieces;
  $("metres").textContent = number(s.distance / 1000, 2) + " м";
  $("remains").textContent = number(s.spare / 1e6, 3) + " м²";
  openSheet(Math.min(index, s.sheets - 1), false);
}
export function pause() {
  clearInterval(timer);
  timer = 0;
  $("auto").replaceChildren(icon("play"));
  $("auto").setAttribute("aria-label", "Воспроизвести резы");
}
export function resetSheet() {
  index = 0;
  zoom = 1;
  selected = 0;
  hideSteps();
}
function openSheet(i, reset = true) {
  pause();
  const stepping = step > 0;
  index = i;
  page = data.pages[index];
  const job = data.plan.job;
  $("prevSheet").disabled = index === 0;
  $("nextSheet").disabled = index === data.pages.length - 1;
  $("sheetName").textContent = "Лист " + pad(index + 1);
  $("sheet").value = String(index);
  $("sizes").textContent = `${job.width} × ${job.height} мм`;
  drawing.replaceChildren(svgNode(page.drawing));
  if (reset) {
    zoom = 1;
    selected = 0;
  }
  size();
  $("pageTitle").textContent =
    `Лист ${index + 1} · резов: ${page.steps.length}`;
  $("initial").textContent =
    `№0 — лист ${job.width - 2 * job.trim} × ${job.height - 2 * job.trim} мм после обрезки. Пропил ${job.kerf} мм.`;
  $("step").max = page.steps.length || 1;
  $("steps").replaceChildren();
  const output = new Map(
    page.pieces.map((p) => [p.id, `${p.name} · ${dim(p)}`]),
  );
  for (const offcut of page.unused)
    output.set(offcut.id, `остаток ${dim(offcut)}`);
  page.steps.forEach((s, id) => {
    const li = el("li"),
      b = button("", () => {
        pause();
        highlight(id + 1, false);
      });
    const label = el("div");
    label.append(
      el("strong", `${mm(s.at)} мм ${direction(s)}`),
      el("span", `Из №${s.source.id} · ${dim(s.source)}`),
      el(
        "small",
        s.result
          .map((r) => `№${r.id}: ${output.get(r.id) ?? dim(r)}`)
          .join("  /  "),
      ),
    );
    b.append(el("span", pad(id + 1), "count"), label);
    li.append(b);
    $("steps").append(li);
  });
  if (!page.steps.length)
    $("steps").append(
      el("li", "Лист уже совпадает с размером детали. Резы не нужны."),
    );
  $("start").disabled = !page.steps.length || $("save").disabled;
  if (stepping && page.steps.length) highlight(1);
  else {
    const picked = selected;
    hideSteps();
    if (picked && page.pieces.some((p) => p.part === picked)) focusRow(picked);
  }
}
export function focusRow(n, bring = false) {
  if (!page || step) return;
  if (bring && n && !page.pieces.some((p) => p.part === n)) {
    const other = data.pages.findIndex((p) =>
      p.pieces.some((v) => v.part === n),
    );
    if (other >= 0) openSheet(other);
  }
  selected = n;
  const piece = page.pieces.find((p) => p.part === n);
  drawing.classList.toggle("focusing", !!piece);
  for (const node of drawing.querySelectorAll("[data-part]"))
    node.classList.toggle("active", Number(node.dataset.part) === n);
  for (const node of drawing.querySelectorAll("[data-offcut]"))
    node.classList.remove("active");
  for (const row of $("parts").children) {
    const on = Number(row.dataset.row) === n;
    row.classList.toggle("picked", on);
    row.querySelector(".tag").setAttribute("aria-pressed", String(on));
  }
  $("pointer").textContent = piece
    ? `${piece.name} · ${dim(piece)} мм${piece.turned ? " · 90°" : ""}`
    : "Все размеры в мм";
  if (bring && piece && innerWidth <= 960)
    viewport.scrollIntoView({ block: "center" });
}
export function toggleRow(n) {
  focusRow(n === selected ? 0 : n, true);
}
export function selectOffcut(i, id) {
  hideSteps();
  openSheet(i);
  const block = page.unused.find((b) => b.id === id);
  const node = drawing.querySelector(`[data-offcut="${id}"]`);
  node.classList.add("active");
  $("pointer").textContent = `Остаток №${id} · ${dim(block)} мм`;
  if (innerWidth < 960) viewport.scrollIntoView({ block: "center" });
}
function size() {
  const svg = drawing.firstElementChild;
  if (!svg) return;
  const { width: w, height: h } = svg.viewBox.baseVal;
  const width = viewport.clientWidth,
    height = viewport.clientHeight;
  const factor = zoom * Math.min(width / w, height / h);
  drawing.style.width = Math.max(width, w * factor) + "px";
  drawing.style.height = Math.max(height, h * factor) + "px";
  svg.style.width = w * factor + "px";
  svg.style.height = h * factor + "px";
  $("scale").textContent = Math.round(zoom * 100) + "%";
  $("out").disabled = zoom <= 1;
  $("in").disabled = zoom >= 6;
  viewport.classList.toggle("zoomed", zoom > 1);
}
function scaleTo(value) {
  const x =
    (viewport.scrollLeft + viewport.clientWidth / 2) / viewport.scrollWidth;
  const y =
    (viewport.scrollTop + viewport.clientHeight / 2) / viewport.scrollHeight;
  zoom = Math.max(1, Math.min(6, value));
  size();
  viewport.scrollLeft = x * viewport.scrollWidth - viewport.clientWidth / 2;
  viewport.scrollTop = y * viewport.scrollHeight - viewport.clientHeight / 2;
}
function mode(cuts) {
  $("edit").hidden = cuts;
  $("cuts").hidden = !cuts;
  $("timeline").hidden = !cuts;
  $("totals").hidden = cuts;
  $("editTab").setAttribute("aria-pressed", String(!cuts));
  $("cutsTab").setAttribute("aria-pressed", String(cuts));
  drawing.classList.toggle("playing", cuts);
}
function highlight(n, reveal = true) {
  if (!page?.steps.length) return;
  if (!step) {
    focusRow(0);
    mode(true);
  }
  step = Math.max(1, Math.min(n, page.steps.length));
  const s = page.steps[step - 1];
  $("step").value = String(step);
  $("pointer").textContent = `Заготовка №${s.source.id} · ${dim(s.source)} мм`;
  $("stepNumber").textContent = `Рез ${step} из ${page.steps.length}`;
  $("stepText").textContent = `${mm(s.at)} мм ${direction(s)}`;
  $("prev").disabled = step === 1;
  $("next").disabled = step === page.steps.length;
  for (const node of drawing.querySelectorAll("[data-step]"))
    node.setAttribute(
      "display",
      Number(node.dataset.step) === step ? "inline" : "none",
    );
  const buttons = $("steps").querySelectorAll("button");
  buttons.forEach((b, i) =>
    b.setAttribute("aria-current", i + 1 === step ? "step" : "false"),
  );
  if (reveal && innerWidth > 960)
    buttons[step - 1]?.scrollIntoView({ block: "nearest" });
}
export function hideSteps() {
  pause();
  step = 0;
  mode(false);
  for (const node of drawing.querySelectorAll("[data-step]"))
    node.setAttribute("display", "none");
  focusRow(0);
}
export function setupViewer() {
  new ResizeObserver(size).observe(viewport);
  $("sheet").onchange = () => openSheet(Number($("sheet").value));
  $("prevSheet").onclick = () => openSheet(index - 1);
  $("nextSheet").onclick = () => openSheet(index + 1);
  $("in").onclick = () => scaleTo(zoom * 1.4);
  $("out").onclick = () => scaleTo(zoom / 1.4);
  $("center").onclick = $("scale").onclick = () => scaleTo(1);
  viewport.onkeydown = (e) => {
    if (e.key === "+") scaleTo(zoom * 1.4);
    if (e.key === "-") scaleTo(zoom / 1.4);
    if (e.key === "Home") scaleTo(1);
  };
  viewport.onpointerdown = (e) => {
    if (e.pointerType !== "mouse" || e.button !== 0 || zoom === 1) return;
    drag = {
      x: e.clientX,
      y: e.clientY,
      left: viewport.scrollLeft,
      top: viewport.scrollTop,
      moved: false,
    };
  };
  viewport.onpointermove = (e) => {
    if (!drag || !e.buttons) return;
    const dx = e.clientX - drag.x,
      dy = e.clientY - drag.y;
    if (Math.hypot(dx, dy) > 4) {
      drag.moved = true;
      viewport.setPointerCapture(e.pointerId);
    }
    if (drag.moved) {
      viewport.scrollLeft = drag.left - dx;
      viewport.scrollTop = drag.top - dy;
    }
  };
  viewport.onpointercancel = () => {
    drag = null;
  };
  viewport.onclick = (e) => {
    const moved = drag?.moved;
    drag = null;
    if (moved || step) return;
    const part = e.target.closest("[data-part]");
    if (!part) {
      focusRow(0);
      return;
    }
    toggleRow(Number(part.dataset.part));
    const row = $("parts").querySelector(".picked");
    if (row && innerWidth > 960) row.scrollIntoView({ block: "nearest" });
  };
  $("start").onclick = $("cutsTab").onclick = () => {
    if (!page) return;
    if (!page.steps.length) {
      $("cuts").hidden = false;
      $("edit").hidden = true;
      $("cutsTab").setAttribute("aria-pressed", "true");
      $("editTab").setAttribute("aria-pressed", "false");
      return;
    }
    highlight(1);
    if (innerWidth <= 960) viewport.scrollIntoView({ block: "center" });
  };
  $("editTab").onclick = $("finish").onclick = hideSteps;
  $("step").oninput = () => {
    pause();
    highlight(Number($("step").value));
  };
  $("prev").onclick = () => {
    pause();
    highlight(step - 1);
  };
  $("next").onclick = () => {
    pause();
    highlight(step + 1);
  };
  $("auto").onclick = () => {
    if (timer) {
      pause();
      return;
    }
    if (step === page.steps.length) highlight(1);
    $("auto").setAttribute("aria-label", "Приостановить");
    $("auto").replaceChildren(icon("stop"));
    timer = setInterval(() => {
      if (step >= page.steps.length) pause();
      else highlight(step + 1);
    }, 1700);
  };
}
