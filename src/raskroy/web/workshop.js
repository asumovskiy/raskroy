import {
  $,
  el,
  button,
  icon,
  show,
  message,
  balance,
  exportDialog,
  printAll,
  help,
  labelCount,
} from "./documents.js";
import {
  setupViewer,
  resetSheet,
  setDrawing,
  sheetNumber,
  selectOffcut,
  toggleRow,
  focusRow,
  pause,
  hideSteps,
} from "./viewer.js";

const wasm = document.documentElement.dataset.engine === "wasm";
const fields = ["title", "width", "height", "kerf", "trim"];
let worker,
  ready = !wasm,
  failed = false,
  active = null,
  queued = null,
  revision = 0,
  debounce,
  startupTimer;
let job,
  data,
  samples = [],
  valid = false,
  importedSheets = null,
  typing = null;
const past = [],
  future = [];

function status(text, kind = "ok") {
  $("state").textContent = text;
  $("state").dataset.kind = kind;
}
function availability(on) {
  valid = on;
  for (const b of document.querySelectorAll("[data-valid]")) b.disabled = !on;
  if (on) $("start").disabled = !data.pages[sheetNumber()]?.steps.length;
}
function report() {
  if (!ready) {
    status("Загружаем Python…", "busy");
    return;
  }
  const { proof, sheets } = data.summary;
  const exact = proof === "area" || proof === "exact";
  status(`${exact ? "Минимум" : "Проверено"}: ${sheets} ${labelCount(sheets)}`);
  $("info").textContent = data.baseline ? "Сравнить варианты" : "Как считали?";
  document.body.classList.add("ready");
}
function problem(text) {
  availability(false);
  $("alert").hidden = false;
  $("alert").textContent = text;
  document.body.classList.add("invalid");
  $("info").textContent = "Справка";
  status("Проверьте задание", "error");
}
function display(result, replace) {
  data = result;
  if (replace) {
    resetSheet();
    job = structuredClone(result.plan.job);
    fill();
  }
  $("alert").hidden = true;
  document.body.classList.remove("invalid");
  $("amount").textContent = `${result.summary.pieces} шт.`;
  setDrawing(result);
  availability(true);
  report();
}
function fatal() {
  clearTimeout(startupTimer);
  worker?.terminate();
  failed = true;
  ready = false;
  if (active?.id === revision) queued = active;
  active = null;
  problem(
    wasm
      ? "Не удалось загрузить Python. Проверьте подключение к сети."
      : "Нет связи с приложением. Проверьте, работает ли локальный сервер.",
  );
  const retry = button(
    "Повторить расчёт",
    () => {
      failed = false;
      ready = !wasm;
      $("alert").hidden = true;
      document.body.classList.remove("invalid");
      status(wasm ? "Загружаем Python…" : "Пересчитываем…", "busy");
      if (wasm) boot();
      if (queued?.id === revision) pump();
      else requestPlan();
    },
    "primary",
  );
  $("alert").append(retry);
  status("Расчёт недоступен", "error");
}
function delivered(result) {
  const request = active;
  active = null;
  if (request?.id === revision) {
    if (result.error) {
      if (request.replace) {
        message("Проект не открыт", result.error);
        if (request.previous) {
          availability(true);
          report();
        } else requestPlan();
      } else problem(result.error);
    } else {
      if (request.replace) {
        remember();
        // Only retain cuts from plans that Python has replayed successfully.
        if (JSON.parse(request.text).format)
          importedSheets = result.plan.sheets;
      }
      display(result, request.replace);
    }
  }
  pump();
}
async function pump() {
  if (active || !ready || !queued) return;
  active = queued;
  queued = null;
  if (wasm) {
    worker.postMessage(active.text);
    return;
  }
  try {
    const r = await fetch("./plan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: active.text,
    });
    if (!r.ok) throw new Error();
    delivered(await r.json());
  } catch {
    fatal();
  }
}
function requestPlan(input = null, replace = false) {
  const text =
    input ??
    JSON.stringify(
      importedSheets
        ? { format: data.plan.format, job, sheets: importedSheets }
        : job,
    );
  const id = ++revision,
    previous = valid;
  clearTimeout(debounce);
  queued = null;
  pause();
  availability(false);
  if (failed) {
    queued = { id, text, replace, previous };
    fatal();
    return;
  }
  status(
    !ready
      ? "Загружаем Python…"
      : replace
        ? "Проверяем проект…"
        : "Пересчитываем…",
    "busy",
  );
  debounce = setTimeout(
    () => {
      queued = { id, text, replace, previous };
      pump();
    },
    replace ? 0 : 155,
  );
}
function boot() {
  if (!wasm) return;
  try {
    worker = new Worker("./engine.js", { type: "module" });
  } catch {
    fatal();
    return;
  }
  startupTimer = setTimeout(fatal, 90000);
  worker.onmessage = ({ data: result }) => {
    if (result.fatal) {
      fatal();
      return;
    }
    if (result.ready) {
      clearTimeout(startupTimer);
      ready = true;
      if (valid) report();
      pump();
      return;
    }
    delivered(result);
  };
  worker.onerror = fatal;
}
function arrows() {
  $("undoEdit").disabled = !past.length;
  $("redoEdit").disabled = !future.length;
}
function checkpoint() {
  return { job: structuredClone(job), importedSheets };
}
function remember(keepCuts = false) {
  typing = null;
  past.push(checkpoint());
  if (!keepCuts) importedSheets = null;
  if (past.length > 60) past.shift();
  future.length = 0;
  arrows();
}
function change(event, field, key, value) {
  if (typing !== event.target) {
    remember(key === "title" || key === "name");
    typing = event.target;
  }
  field[key] = value;
  requestPlan();
}
function restore(back) {
  const from = back ? past : future,
    to = back ? future : past;
  if (!from.length) return;
  typing = null;
  to.push(checkpoint());
  ({ job, importedSheets } = from.pop());
  resetSheet();
  fill();
  arrows();
  requestPlan();
}
function readInput(target) {
  return target.type === "number"
    ? target.value === ""
      ? null
      : target.valueAsNumber
    : target.value;
}
const titleFor = {
  name: "Название",
  width: "Длина",
  height: "Ширина",
  qty: "Количество",
};
function input(part, key, row) {
  const value = el("input");
  value.value = part[key] ?? "";
  value.setAttribute("aria-label", `${titleFor[key]}, строка ${row}`);
  if (key === "name") {
    value.maxLength = 36;
    value.title = part[key];
  } else {
    value.type = "number";
    value.inputMode = "numeric";
    value.min = "1";
    value.max = key === "qty" ? 120 : 12000;
  }
  value.oninput = (e) => change(e, part, key, readInput(value));
  value.onblur = () => {
    typing = null;
    if (key === "name") value.title = value.value;
  };
  return value;
}
function rows() {
  const container = $("parts");
  container.replaceChildren();
  job.parts.forEach((part, i) => {
    const row = i + 1,
      div = el("div", "", "row");
    div.dataset.row = row;
    const tag = button(row, () => toggleRow(row), "tag");
    tag.setAttribute("aria-label", `Найти на карте, строка ${row}`);
    tag.title = "Найти на карте";
    const rotate = button(
      "",
      () => {
        remember();
        part.rotate = !part.rotate;
        sync();
        requestPlan();
      },
      "turn",
    );
    function sync() {
      rotate.replaceChildren(icon(part.rotate ? "rotate" : "lock"));
      rotate.title = part.rotate
        ? "Разрешён поворот на 90°. Нажмите, чтобы зафиксировать"
        : "Поворот запрещён. Нажмите, чтобы разрешить";
      rotate.setAttribute("aria-label", `Поворот, строка ${row}`);
      rotate.setAttribute("aria-pressed", part.rotate);
    }
    sync();
    const remove = button(
      "",
      () => {
        remember();
        job.parts.splice(i, 1);
        rows();
        focusRow(0);
        requestPlan();
      },
      "delete",
    );
    remove.append(icon("x"));
    remove.setAttribute("aria-label", `Удалить строку ${row}`);
    remove.title = "Удалить строку";
    remove.disabled = job.parts.length === 1;
    div.append(
      tag,
      input(part, "name", row),
      input(part, "width", row),
      input(part, "height", row),
      input(part, "qty", row),
      rotate,
      remove,
    );
    container.append(div);
  });
  $("add").disabled = job.parts.length >= 30;
}
function fill() {
  for (const key of fields) $(key).value = job[key] ?? "";
  rows();
}

async function load(file) {
  if (!file) return;
  if (file.size > 256 * 1024) {
    message("Проект не открыт", "Размер файла превышает 256 КиБ.");
    return;
  }
  try {
    const id = revision;
    const text = new TextDecoder("utf-8", { fatal: true }).decode(
      await file.arrayBuffer(),
    );
    if (id === revision) requestPlan(text, true);
  } catch {
    message("Проект не открыт", "Нужен файл в кодировке UTF-8.");
  }
}
function catalog() {
  const options = samples.map((sample, i) => {
    const b = button(
      "",
      () => {
        $("modal").close();
        requestPlan(JSON.stringify(sample), true);
      },
      "file",
    );
    const txt = el("div");
    txt.append(
      el("b", sample.title),
      el(
        "small",
        [
          `Один лист · ${sample.width} × ${sample.height} мм`,
          "Несколько листов и поворот деталей",
          "Почему для пяти деталей нужны два листа",
          "Сравнение быстрого подбора и точного расчёта",
        ][i],
      ),
    );
    b.append(txt, icon("right"));
    return b;
  });
  const fresh = button(
    "Новое задание",
    () => {
      const obj = {
        title: "Новый проект",
        width: 2440,
        height: 1220,
        trim: 0,
        kerf: 3,
        parts: [
          { name: "Деталь 1", width: 600, height: 400, qty: 1, rotate: true },
        ],
      };
      $("modal").close();
      requestPlan(JSON.stringify(obj), true);
    },
    "primary",
  );
  fresh.prepend(icon("plus"));
  show(
    "Проекты",
    fresh,
    el("h3", "Примеры"),
    ...options,
    el(
      "p",
      "Текущее задание можно вернуть кнопкой «Отменить». Для работы после перезагрузки сохраните проект как JSON.",
    ),
  );
}
function download() {
  if (valid) exportDialog(data, sheetNumber());
}
function expenses() {
  if (!valid) return;
  pause();
  balance(data, selectOffcut, importedSheets !== null, (value) => {
    $("modal").close();
    requestPlan(JSON.stringify(value), true);
  });
}
function wire() {
  for (const key of fields) {
    $(key).oninput = (e) => change(e, job, key, readInput(e.target));
    $(key).onblur = () => {
      typing = null;
    };
  }
  $("title").onfocus = (e) => e.target.select();
  $("add").onclick = () => {
    remember();
    job.parts.push({
      name: `Деталь ${job.parts.length + 1}`,
      width: Math.min(300, Math.max(1, job.width - 2 * job.trim)),
      height: Math.min(200, Math.max(1, job.height - 2 * job.trim)),
      qty: 1,
      rotate: true,
    });
    rows();
    const name = $("parts").lastElementChild.querySelector("input");
    name.focus();
    name.select();
    requestPlan();
  };
  $("undoEdit").onclick = () => restore(true);
  $("redoEdit").onclick = () => restore(false);
  $("projects").onclick = catalog;
  $("about").onclick = () => help(wasm);
  $("info").onclick = () => (valid ? expenses() : help(wasm));
  $("accounting").onclick = $("offcuts").onclick = expenses;
  $("close").onclick = () => $("modal").close();
  $("modal").onclick = (e) => {
    if (e.target === $("modal")) $("modal").close();
  };
  $("open").onclick = () => $("file").click();
  $("file").onchange = () => {
    const f = $("file").files[0];
    $("file").value = "";
    load(f);
  };
  $("save").onclick = download;
  $("print").onclick = () => window.print();
  window.addEventListener("beforeprint", () => {
    pause();
    if (valid) printAll(data);
    else
      $("printout").replaceChildren(
        el("p", "Исправьте задание перед печатью."),
      );
  });
  window.addEventListener("afterprint", () => $("printout").replaceChildren());
  window.addEventListener("dragover", (e) => e.preventDefault());
  window.addEventListener("drop", (e) => {
    e.preventDefault();
    if (!$("modal").open) load(e.dataTransfer.files[0]);
  });
  document.addEventListener("keydown", (e) => {
    if ($("modal").open) return;
    if (e.key === "Escape") {
      hideSteps();
      focusRow(0);
    }
    if (!e.ctrlKey && !e.metaKey) return;
    if (e.code === "KeyS") {
      e.preventDefault();
      download();
    } else if (e.code === "KeyO") {
      e.preventDefault();
      $("file").click();
    } else if (
      e.target.tagName !== "INPUT" &&
      (e.code === "KeyZ" || e.code === "KeyY")
    ) {
      e.preventDefault();
      restore(e.code === "KeyZ" && !e.shiftKey);
    }
  });
}
async function init() {
  setupViewer();
  try {
    const [preview, projects] = await Promise.all(
      ["preview.json", "examples.json"].map((name) =>
        fetch(`./${name}`).then((r) => r.json()),
      ),
    );
    samples = projects;
    display(preview, true);
    wire();
    boot();
    const match = /^#example-([1-9]\d*)$/.exec(location.hash);
    const sample = match && projects[Number(match[1]) - 1];
    if (sample && sample !== projects[0])
      requestPlan(JSON.stringify(sample), true);
  } catch (e) {
    console.error(e);
    problem("Не удалось открыть редактор. Обновите страницу.");
  }
}
init();
