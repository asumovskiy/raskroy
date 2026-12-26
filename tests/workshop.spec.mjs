import { test, expect } from "@playwright/test";
import { AxeBuilder } from "@axe-core/playwright";
import { execFileSync } from "node:child_process";
import { readFile, writeFile } from "node:fs/promises";

async function start(page, suffix = "") {
  await page.goto("./" + suffix, { waitUntil: "domcontentloaded" });
  await expect(page.locator("html")).toHaveAttribute(
    "data-engine",
    test.info().project.name,
  );
  await expect(page.locator("body.ready")).toBeVisible({ timeout: 55000 });
  await expect(page.locator('#state[data-kind="ok"]')).toBeVisible();
  await expect(page.locator("#alert")).toBeHidden();
}

async function choose(page, n) {
  await page.locator("#projects").click();
  const card = page.locator("#body .file").nth(n - 1);
  const name = await card.locator("b").innerText();
  await card.click();
  await expect(page.locator("#title")).toHaveValue(name);
  await expect(page.locator("#save")).toBeEnabled();
}

async function save(page, option) {
  await page.locator("#save").click();
  const download = page.waitForEvent("download");
  await page.locator("#body .file").filter({ hasText: option }).click();
  const file = await download;
  expect(await file.failure()).toBeNull();
  return readFile(await file.path(), "utf8");
}

async function upload(page, value) {
  const buffer = Buffer.from(
    typeof value === "string" ? value : JSON.stringify(value),
  );
  await page.locator("#file").setInputFiles({
    name: "карта.json",
    mimeType: "application/json",
    buffer,
  });
}

function cli(...args) {
  return execFileSync(
    test.info().config.metadata.python,
    ["-m", "raskroy", ...args],
    { encoding: "utf8", timeout: 30000 },
  );
}

async function audit(page) {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  expect(
    results.violations.map((v) => [
      v.id,
      v.nodes[0].target,
      v.nodes[0].failureSummary,
    ]),
  ).toEqual([]);
}

test.beforeEach(async ({ page }) => {
  page.on("pageerror", (e) => {
    throw e;
  });
});

test("Детали на карте, масштаб, шаги и поиск остатка", async ({ page }) => {
  await start(page);
  await expect(page.locator("#yield")).toHaveText("91,3%");
  await expect(page.locator("#nparts")).toHaveText("10");
  await expect(page.locator("#ncuts")).toHaveText("15");
  await expect(page.locator("#metres")).toHaveText("13,16 м");
  await expect(page.locator("#drawing [data-part]")).toHaveCount(10);
  await page.locator(".tag").first().click();
  await expect(page.locator(".panel.active")).toHaveCount(2);
  await page.locator('[data-part="3"] .face').first().click();
  await expect(page.locator(".row.picked .tag")).toHaveText("3");
  await page.keyboard.press("Escape");
  await page.locator("#in").click();
  await expect(page.locator("#scale")).toHaveText("140%");
  expect(
    await page
      .locator("#viewport")
      .evaluate((v) => v.scrollWidth > v.clientWidth),
  ).toBeTruthy();
  await page.locator("#center").click();
  await page.locator("#start").click();
  await expect(page.locator("#stepText")).toHaveText("392 мм сверху");
  await page.locator("#next").click();
  await expect(
    page.locator('#drawing [data-step][display="inline"]'),
  ).toHaveAttribute("data-step", "2");
  await page.locator("#step").press("End");
  await expect(page.locator("#stepNumber")).toHaveText("Рез 15 из 15");
  await expect(page.locator("#next")).toBeDisabled();
  await page.locator("#auto").click();
  await expect(page.locator("#step")).toHaveValue("2");
  await page.locator("#auto").click();
  await page.locator("#finish").click();
  await page.locator("#accounting").click();
  await expect(page.locator("dialog table")).toContainText("2,717 м²");
  await page.locator("dialog .line").first().click();
  await expect(page.locator("[data-offcut].active")).toHaveAttribute(
    "data-offcut",
    "14",
  );
});

test("Изменения, отмена, неверные размеры и последняя редакция", async ({
  page,
}) => {
  await start(page);
  await page.locator("#trim").fill("35");
  await expect(page.locator("#state")).toHaveText("Минимум: 2 листа");
  await page.locator("#nextSheet").click();
  await expect(page.locator("#sheetName")).toHaveText("Лист 02");
  await page.locator("#undoEdit").click();
  await expect(page.locator("#trim")).toHaveValue("10");
  await expect(page.locator("#state")).toHaveText("Минимум: 1 лист");
  await page.locator("#redoEdit").click();
  await expect(page.locator("#state")).toHaveText("Минимум: 2 листа");
  await page.locator("#width").fill("15");
  await expect(page.locator("#alert")).toContainText("После обрезки");
  await expect(page.locator("#save")).toBeDisabled();
  await expect(page.locator("#print")).toBeDisabled();
  await page.locator("#width").fill("2440");
  await page.locator("#trim").fill("10");
  await page.locator("#kerf").fill("0");
  await page.locator("#kerf").fill("6");
  await expect(page.locator("#metres")).toHaveText("13,14 м");
  await page.locator("#add").click();
  await page.getByLabel("Название, строка 6").fill("А & Б <12>");
  await expect(page.locator("#nparts")).toHaveText("11");
  await expect(page.locator("#alert")).toBeHidden();
  await page.locator(".delete").last().click();
  await expect(page.locator("#nparts")).toHaveText("10");
  await page.locator(".turn").first().click();
  await expect(page.locator(".turn").first()).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  const result = JSON.parse(await save(page, "Только задание"));
  expect(result.parts[0].rotate).toBe(true);
  expect(result.kerf).toBe(6);
});

test("Экспорт совпадает с CPython: примеры, JSON, SVG и CSV", async ({
  page,
}, info) => {
  await start(page);
  for (const n of [2, 3, 4, 1]) {
    await choose(page, n);
    const job = info.outputPath(`job-${n}.json`),
      plan = info.outputPath(`plan-${n}.json`);
    const rawJob = await save(page, "Только задание");
    const rawPlan = await save(page, "Проект и карта");
    expect(JSON.parse(rawJob)).toEqual(
      JSON.parse(cli("example", "--number", String(n))),
    );
    await writeFile(job, rawJob);
    await writeFile(plan, rawPlan);
    expect(JSON.parse(rawPlan)).toEqual(JSON.parse(cli("plan", job)));
    const stats = JSON.parse(cli("check", plan, "--job", job));
    expect(stats.valid).toBe(true);
    if (n === 2) {
      await page.locator("#sheet").selectOption("2");
      await expect(page.locator("#nextSheet")).toBeDisabled();
      await expect(page.locator("#drawing svg")).toHaveAttribute(
        "aria-label",
        /Лист 3,/,
      );
      const svg = info.outputPath("sheet.svg"),
        csv = info.outputPath("cuts.csv");
      cli("plan", plan, "--sheet", "3", "-o", svg);
      cli("plan", plan, "-o", csv);
      expect(await save(page, "SVG")).toEqual(await readFile(svg, "utf8"));
      expect(await save(page, "CSV")).toEqual(await readFile(csv, "utf8"));
    }
  }
});

test("Воспроизведение чужой карты, отказ испорченному файлу и история", async ({
  page,
}) => {
  await start(page, "#example-4");
  await expect(page.locator("#info")).toHaveText("Сравнить варианты");
  await page.locator("#info").click();
  await expect(page.locator("#body")).toContainText(
    "Быстрый подбор: 2 листа. Точный расчёт: 1 лист.",
  );
  await page.getByRole("button", { name: "Показать быстрый вариант" }).click();
  await expect(page.locator("#state")).toHaveText("Проверено: 2 листа");
  const before = JSON.parse(await save(page, "Проект и карта"));
  await page.locator("#title").fill("Моя витрина");
  const renamed = JSON.parse(await save(page, "Проект и карта"));
  expect(renamed.sheets).toEqual(before.sheets);
  await choose(page, 1);
  const corrupt = structuredClone(renamed);
  corrupt.sheets[0].cuts[0].source = 111;
  await upload(page, corrupt);
  await expect(page.locator("dialog")).toContainText(
    "заготовка №111 недоступна",
  );
  await page.keyboard.press("Escape");
  await expect(page.locator("#title")).toHaveValue("Тумба для винила");
  await upload(page, renamed);
  await expect(page.locator("#title")).toHaveValue("Моя витрина");
  await page.locator("#info").click();
  await page.getByRole("button", { name: "Пересчитать по размерам" }).click();
  await expect(page.locator("#state")).toHaveText("Минимум: 1 лист");
  await page.locator("#undoEdit").click();
  expect(JSON.parse(await save(page, "Проект и карта"))).toEqual(renamed);
  await upload(page, '{"title":"а","title":"б"}');
  await expect(page.locator("dialog")).toContainText("повторяющиеся ключи");
});

test("Печать всех листов, уникальные узоры SVG и карта без резов", async ({
  page,
}) => {
  await start(page);
  await choose(page, 2);
  await page.emulateMedia({ media: "print" });
  await page.evaluate(() => window.dispatchEvent(new Event("beforeprint")));
  await expect(page.locator("#printout article")).toHaveCount(3);
  await expect(page.locator("#printout .report tbody tr")).toHaveCount(23);
  await expect(page.locator("#printout article > table tbody tr")).toHaveCount(
    31,
  );
  const ids = await page
    .locator("svg pattern")
    .evaluateAll((nodes) => nodes.map((n) => n.id));
  expect(new Set(ids).size).toBe(ids.length);
  expect(
    (await page.pdf({ preferCSSPageSize: true, printBackground: true })).length,
  ).toBeGreaterThan(20000);
  await page.evaluate(() => window.dispatchEvent(new Event("afterprint")));
  await page.emulateMedia({ media: "screen" });
  await upload(page, {
    title: "Лист целиком",
    width: 100,
    height: 80,
    kerf: 3,
    trim: 0,
    parts: [{ name: "Щит", width: 80, height: 100, rotate: true, qty: 1 }],
  });
  await expect(page.locator("#ncuts")).toHaveText("0");
  await expect(page.locator("#start")).toBeDisabled();
  await page.locator("#cutsTab").click();
  await expect(page.locator("#steps")).toContainText("Резы не нужны");
  await page.locator("#editTab").click();
  await page.locator(".turn").click();
  await expect(page.locator("#alert")).toContainText("Разрешите поворот");
});

test("120 деталей, 30 строк и расчёт в открытой вкладке без сети", async ({
  page,
  context,
}, info) => {
  const requests = [];
  context.on("request", (r) => {
    if (r.method() !== "GET") requests.push(r.url());
  });
  await start(page);
  if (info.project.name === "wasm") await context.setOffline(true);
  const job = {
    title: "Большая партия",
    width: 2440,
    height: 1220,
    kerf: 3,
    trim: 10,
    parts: Array.from({ length: 30 }, (_, i) => ({
      name: `Панель ${i + 1}`,
      width: 100 + i * 13,
      height: 250 + i * 4,
      qty: 4,
      rotate: Boolean(i % 2),
    })),
  };
  await upload(page, job);
  await expect(page.locator("#nparts")).toHaveText("120");
  await expect(page.locator("#add")).toBeDisabled();
  await expect(page.locator("#state")).toHaveText("Проверено: 5 листов");
  await page.locator("#offcuts").click();
  await expect(page.locator("#body")).toContainText(
    "Возможно, существует более плотный раскрой",
  );
  await page.keyboard.press("Escape");
  const result = JSON.parse(await save(page, "Проект и карта"));
  const source = info.outputPath("input.json");
  await writeFile(source, JSON.stringify(job));
  expect(result).toEqual(JSON.parse(cli("plan", source)));
  if (info.project.name === "wasm") expect(requests).toEqual([]);
  await page.getByLabel("Количество, строка 30").fill("5");
  await expect(page.locator("#alert")).toContainText("до 120 деталей");
});

test("Адаптация от 320 пикселей и доступность редактора, резов и отчёта", async ({
  page,
}) => {
  await start(page);
  await audit(page);
  await page.locator("#cutsTab").click();
  await audit(page);
  await page.locator("#editTab").click();
  await choose(page, 2);
  for (const width of [1920, 1366, 1024, 961, 768, 651, 414, 375, 320]) {
    await page.setViewportSize({ width, height: 820 });
    await page.evaluate(
      () =>
        new Promise((r) =>
          requestAnimationFrame(() => requestAnimationFrame(r)),
        ),
    );
    const overflow = await page.evaluate(() =>
      [
        document.documentElement,
        document.querySelector("#edit"),
        document.querySelector(".toolbar"),
      ]
        .filter((n) => n.scrollWidth > n.clientWidth + 1)
        .map((n) => n.className),
    );
    expect(overflow, `width=${width}`).toEqual([]);
  }
  await page.locator("#nextSheet").click();
  await expect(page.locator("#sheetName")).toHaveText("Лист 02");
  await audit(page);
  await page.locator("#info").click();
  await audit(page);
});

test("Повторная загрузка сохраняет задание после сбоя сети", async ({
  page,
}, info) => {
  const url =
    info.project.name === "wasm" ? "**/runtime/pyodide.mjs" : "**/plan";
  await page.route(url, (route) => route.abort(), { times: 1 });
  await page.goto("./");
  await expect(page.locator("#parts .row")).toHaveCount(5);
  await page.locator("#trim").fill("35");
  await page.getByRole("button", { name: "Повторить расчёт" }).click();
  await expect(page.locator("#state")).toHaveText("Минимум: 2 листа", {
    timeout: 55000,
  });
  await expect(page.locator("#trim")).toHaveValue("35");
});
