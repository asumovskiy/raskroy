// Static version only. Project data crosses the Python bridge as a single
// argument. No file contents or user text are ever executed as Python code.
import { loadPyodide } from "./runtime/pyodide.mjs";

async function bootstrap() {
  const [python, modules] = await Promise.all([
    loadPyodide({ indexURL: new URL("./runtime/", self.location.href).href }),
    fetch("./source.json").then((response) => response.json()),
  ]);
  python.FS.mkdir("raskroy");
  for (const [name, text] of Object.entries(modules)) {
    python.FS.writeFile(`raskroy/${name}`, text, { encoding: "utf8" });
  }
  const invoke = python.runPython(
    "from raskroy.presentation import respond\nrespond",
  );
  self.onmessage = ({ data }) => {
    try {
      self.postMessage(JSON.parse(invoke(data)));
    } catch {
      self.postMessage({
        error: "Не удалось выполнить расчёт. Проверьте файл и размеры.",
      });
    }
  };
  self.postMessage({ ready: true });
}
bootstrap().catch(() => self.postMessage({ fatal: true }));
