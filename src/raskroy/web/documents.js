export const $ = (id) => document.getElementById(id);
export function el(tag, text = "", classes = "") {
  const node = document.createElement(tag);
  if (text !== "") node.textContent = text;
  if (classes) node.className = classes;
  return node;
}
export const icon = (id) => {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const use = document.createElementNS(svg.namespaceURI, "use");
  use.setAttribute("href", `#${id}`);
  svg.append(use);
  svg.setAttribute("aria-hidden", "true");
  return svg;
};
export function button(text, action, classes = "") {
  const node = el("button", text, classes);
  node.type = "button";
  node.addEventListener("click", action);
  return node;
}
export const dim = (r) => `${r.w} × ${r.h}`;
export const mm = (i) => i.toLocaleString("ru-RU");
export const number = (n, places = 1) =>
  n.toLocaleString("ru-RU", {
    minimumFractionDigits: places,
    maximumFractionDigits: places,
  });
const area = (raw) =>
  raw > 0 && raw < 500 ? " < 0,001 м²" : `${number(raw / 1e6, 3)} м²`;
export const pad = (n) => String(n).padStart(2, "0");
export const direction = (s) => (s.axis === "x" ? "слева" : "сверху");
export const labelCount = (n) =>
  n % 10 === 1 && n % 100 !== 11
    ? "лист"
    : n % 10 >= 2 && n % 10 <= 4 && !(n % 100 >= 12 && n % 100 <= 14)
      ? "листа"
      : "листов";

export function show(title, ...nodes) {
  $("caption").textContent = title;
  $("body").replaceChildren(...nodes);
  if (!$("modal").open) $("modal").showModal();
  $("modal").scrollTop = 0;
}
export function message(title, details) {
  show(title, el("p", details));
}
function link(text, url) {
  const a = el("a", text);
  a.href = url;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  return a;
}
export function help(staticMode) {
  const refs = el("div", "", "refs");
  refs.append(
    link("Код на GitHub", "https://github.com/asumovskiy/raskroy"),
    link("Шрифт Golos", "./fonts/Golos-LICENSE.txt"),
    link("Шрифт PT Mono", "./fonts/PTMono-LICENSE.txt"),
  );
  if (staticMode) refs.append(link("Python и Pyodide", "./runtime/NOTICE.txt"));
  show(
    "Как пользоваться",
    el(
      "p",
      "Введите размеры в целых миллиметрах. Длина идёт слева направо, ширина — сверху вниз. Отступ снимается с четырёх сторон до начала раскроя.",
    ),
    el(
      "p",
      "Замок сохраняет направление детали. Откройте его, если деталь можно развернуть на 90°. Нажмите на номер строки или деталь на карте, чтобы найти все её экземпляры.",
    ),
    el("h3", "Читаем карту"),
    el(
      "p",
      "«По шагам» показывает очередной сквозной рез. Красная линия проходит по пропилу, размер указан до его ближнего края. Для следующего шага найдите заготовку по номеру. Единый шаблон листа действует на весь проект.",
    ),
    el(
      "p",
      "Программа не учитывает зажимы, дефекты материала, толщину кромки и допустимую ширину обрезков. На краю возможна подрезка тоньше диска. Перед работой проверьте технологию. Это расчётная схема, а не программа для станка.",
    ),
    el("h3", "Файлы и данные"),
    el(
      "p",
      staticMode
        ? "Расчёт выполняет Python внутри вкладки. Загруженный JSON обрабатывается на устройстве."
        : "Расчёт выполняет локальный процесс Python на этом компьютере.",
    ),
    el(
      "p",
      "До 30 строк и 120 деталей. Проект хранится в памяти вкладки. Сохраните JSON до перезагрузки. Изменения можно отменить кнопками над заданием или Ctrl+Z. Для сохранения нажмите Ctrl+S.",
    ),
    refs,
  );
}
function table(labels, rows) {
  const t = el("table"),
    h = el("tr");
  for (const text of labels) h.append(el("th", text));
  t.createTHead().append(h);
  const body = t.createTBody();
  for (const row of rows) {
    const tr = el("tr");
    for (const text of row) tr.append(el("td", text));
    body.append(tr);
  }
  return t;
}
export function balance(data, select, imported, open) {
  const s = data.summary;
  const explanation = {
    area: "Число листов совпало с нижней границей по площади с учётом пропила. Меньше листов не хватит.",
    exact:
      "Минимальное число листов найдено точным перебором вариантов сквозного раскроя с отсечением лишних комбинаций.",
    heuristic:
      "Выбран лучший из нескольких вариантов размещения. Возможно, существует более плотный раскрой.",
    imported:
      "Резы загруженной карты проверены. Поиск более плотного варианта не запускался.",
  }[s.proof];
  const head = el("div", "", "headline");
  head.append(
    el("b", `${s.sheets} ${labelCount(s.sheets)}`),
    el("span", `Нижняя граница: ${s.lower}`),
  );
  const options = [];
  if (data.baseline) {
    const n = data.baseline.sheets.length;
    options.push(
      el(
        "p",
        `Быстрый подбор: ${n} ${labelCount(n)}. Точный расчёт: ${s.sheets} ${labelCount(s.sheets)}. Можно открыть первую карту и сравнить расположение деталей. Вернуться получится через «Отменить» или повторный расчёт.`,
      ),
    );
    options.push(
      button("Показать быстрый вариант", () => open(data.baseline), "primary"),
    );
  } else if (imported) {
    options.push(
      button("Пересчитать по размерам", () => open(data.plan.job), "primary"),
    );
  }
  const rows = [
    ["В деталях", s.used],
    ["Остатки", s.spare],
    ["Пропил", s.sawdust],
    ["Обрезка по краям", s.trim],
    ["Всего", s.area],
  ].map(([title, a]) => [title, area(a), number((a / s.area) * 100) + "%"]);
  const scraps = el("div", "", "scraps");
  data.pages.forEach((page, index) => {
    if (!page.unused.length) return;
    scraps.append(el("h3", `Лист ${index + 1}`));
    for (const block of page.unused) {
      const b = button(
        "",
        () => {
          $("modal").close();
          select(index, block.id);
        },
        "line",
      );
      b.append(
        el("span", `№${block.id} · ${dim(block)} мм`),
        el("span", area(block.w * block.h)),
        icon("right"),
      );
      scraps.append(b);
    }
  });
  show(
    "Расход материала",
    head,
    el("p", explanation),
    ...options,
    table(["Все листы", "Площадь", "Доля"], rows),
    el(
      "h3",
      scraps.children.length ? "Остатки по убыванию площади" : "Без остатков",
    ),
    el(
      "p",
      "Доля деталей считается от полной площади закупаемых листов." +
        (scraps.children.length
          ? " Нажмите на остаток, чтобы увидеть его на карте."
          : ""),
    ),
    scraps,
  );
}
function save(text, name, mime) {
  const a = el("a");
  a.href = URL.createObjectURL(new Blob([text], { type: mime }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 15000);
  $("modal").close();
}
export function exportDialog(data, index) {
  const file = (title, desc, cb) => {
    const node = button("", cb, "file");
    const body = el("div");
    body.append(el("b", title), el("small", desc));
    node.append(body, icon("download"));
    return node;
  };
  const steps = [
    [
      "sheet",
      "step",
      "source",
      "width_mm",
      "height_mm",
      "axis",
      "at_mm",
      "length_mm",
      "first_id",
      "second_id",
    ],
  ];
  data.pages.forEach((page, i) =>
    page.steps.forEach((step, j) =>
      steps.push([
        i + 1,
        j + 1,
        step.source.id,
        step.source.w,
        step.source.h,
        step.axis,
        step.at,
        step.length,
        step.result[0].id,
        step.result[1]?.id ?? "",
      ]),
    ),
  );
  show(
    "Сохранить",
    file(
      "Проект и карта · JSON",
      "Все листы, детали и последовательность резов",
      () =>
        save(
          JSON.stringify(data.plan, null, 2) + "\n",
          "raskroy.json",
          "application/json",
        ),
    ),
    file(
      `Чертёж листа ${index + 1} · SVG`,
      "Масштабируемая схема с размерами",
      () =>
        save(
          data.pages[index].drawing,
          `list-${index + 1}.svg`,
          "image/svg+xml",
        ),
    ),
    file(
      "Порядок резов · CSV",
      "Все листы, отсчёт от левого или верхнего края",
      () =>
        save(
          steps.map((r) => r.join(",")).join("\r\n") + "\r\n",
          "rez.csv",
          "text/csv;charset=utf-8",
        ),
    ),
    file(
      "Только задание · JSON",
      "Исходные размеры для повторного расчёта",
      () =>
        save(
          JSON.stringify(data.plan.job, null, 2) + "\n",
          "zadanie.json",
          "application/json",
        ),
    ),
    el(
      "p",
      "В JSON сохраняется название проекта. Для PDF нажмите «Печать» и выберите сохранение в файл.",
    ),
  );
}
export function svgNode(markup) {
  // Only the Python renderer supplies drawing markup. Imported plans contain
  // plain rectangles and cuts and must pass replay before reaching this point.
  const svg = new DOMParser().parseFromString(
    markup,
    "image/svg+xml",
  ).documentElement;
  if (svg.localName !== "svg") throw new Error("Невозможно построить чертёж.");
  return document.importNode(svg, true);
}
export function printAll(data) {
  $("printout").replaceChildren();
  const j = data.plan.job;
  data.pages.forEach((page, i) => {
    const article = el("article");
    const h = el("h2", j.title);
    h.append(el("span", `Лист ${i + 1} из ${data.pages.length}`));
    const meta = el(
      "p",
      `${j.width} × ${j.height} мм · Обрезка ${j.trim} мм с каждой стороны · Пропил ${j.kerf} мм · Длина резов ${mm(page.distance)} мм`,
    );
    // Use a separate namespace per printed sheet; do not duplicate SVG ids.
    const diagram = svgNode(page.drawing);
    for (const item of diagram.querySelectorAll('[fill^="url(#"]'))
      item.setAttribute(
        "fill",
        item.getAttribute("fill").replace("url(#", "url(#print-"),
      );
    for (const item of diagram.querySelectorAll("[id]"))
      item.id = "print-" + item.id;
    const grid = el("div", "", "report");
    const rows = page.pieces.map((p) => [
      p.part,
      p.name,
      dim(p) + (p.turned ? " ↻" : ""),
      `№${p.id}`,
    ]);
    const details = table(["№", "Деталь", "На листе, мм", "Выход"], rows);
    grid.append(diagram, details);
    const steps = page.steps.map((s, n) => [
      n + 1,
      `№${s.source.id} · ${dim(s.source)}`,
      `${s.at} ${direction(s)}`,
      s.result.map((b) => `№${b.id} · ${dim(b)}`).join(" / "),
    ]);
    article.append(
      h,
      meta,
      grid,
      el("h3", "Сквозные резы · все размеры в мм"),
      table(["Шаг", "Заготовка", "До пропила", "Новые заготовки"], steps),
      el(
        "p",
        "№0 — лист после обрезки. Проверьте направление волокон и ограничения оборудования. Схема не в масштабе 1:1.",
      ),
    );
    $("printout").append(article);
  });
}
