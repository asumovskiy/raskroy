import { defineConfig } from "@playwright/test";
import { existsSync } from "node:fs";

const venv =
  process.platform === "win32"
    ? ".venv/Scripts/python.exe"
    : ".venv/bin/python";
const python = process.env.PYTHON || (existsSync(venv) ? venv : "python");
const remote = process.env.BASE_URL;
const native = "http://127.0.0.1:8911/";
const wasm = "http://127.0.0.1:8912/";

export default defineConfig({
  testDir: "tests",
  testMatch: "*.spec.mjs",
  workers: 2,
  timeout: 95000,
  expect: { timeout: 20000 },
  outputDir: remote ? "test-results/external" : "test-results/local",
  metadata: { python },
  use: {
    locale: "ru-RU",
    viewport: { width: 1440, height: 940 },
    channel: process.env.PW_CHANNEL,
    trace: "retain-on-failure",
  },
  projects: remote
    ? [
        {
          name: process.env.NATIVE ? "native" : "wasm",
          use: { baseURL: remote },
        },
      ]
    : [
        { name: "native", use: { baseURL: native } },
        { name: "wasm", use: { baseURL: wasm } },
      ],
  webServer: remote
    ? undefined
    : [
        {
          command: `"${python}" -m raskroy web --no-open --port 8911`,
          url: native,
        },
        { command: `"${python}" tools/preview.py --port 8912`, url: wasm },
      ],
});
