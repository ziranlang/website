import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createReadStream, existsSync, readFileSync, statSync } from "node:fs";
import { createServer } from "node:http";
import { extname, resolve, sep } from "node:path";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { chromium } from "playwright-core";

const root = resolve("website/site");
const calls = JSON.parse(
  readFileSync(resolve(root, "assets/benchmark-pairs.json"), "utf8")
).cases.calls;

async function checkFunctionCalls(page, runtime) {
  assert.equal(await page.locator("#framework").inputValue(), runtime);
  const row = page
    .locator("#paired-table tbody tr")
    .filter({ hasText: "Function calls" });
  assert.deepEqual(
    await row.locator("td.zx, td.reference").allTextContents(),
    ["zx01", runtime].map((id) => (calls[id].launch_exit_ns[0] / 1e6).toFixed(3))
  );
}

const types = {
  ".html": "text/html",
  ".css": "text/css",
  ".js": "text/javascript",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".wasm": "application/wasm"
};
const server = createServer((request, response) => {
  const path = resolve(root, "." + new URL(request.url, "http://localhost").pathname);
  if (!path.startsWith(root + sep) || !existsSync(path) || !statSync(path).isFile()) {
    response.writeHead(404).end();
    return;
  }
  response.setHeader(
    "Content-Type",
    types[extname(path)] ?? "application/octet-stream"
  );
  createReadStream(path).pipe(response);
});
const files = [
  "main.ts",
  "main.js",
  "main.py",
  "main.lua",
  "Main.java",
  "main.c",
  "main.go",
  "Main.kt",
  "main.ps",
  "main.rs"
];
const labels = ["TS", "JS", "PY", "Lua", "Java", "C99", "Go", "KT", "PS", "RS"];
const names = [
  "TypeScript",
  "JavaScript",
  "Python",
  "Lua",
  "Java",
  "C99",
  "Go",
  "Kotlin",
  "Pascal Script",
  "Rust"
];
const tasks = ["color", "time", "csv"];
const outputs = new Map();
const commands = new Map();
execFileSync("make", ["-sC", "src/compiler/frontends/rust", "build/rust"]);
const scratch = mkdtempSync(resolve(tmpdir(), "ziran-explorer-"));
try {
  for (const name of tasks) {
    for (const file of files) {
      const path = `examples/core/${name}/${file}`;
      const rust = file === "main.rs";
      const entry = rust ? "build/sample-rust.c" : path;
      const generated = resolve(scratch, "sample-rust.c");
      const steps = [];
      if (rust) {
        const frontend = "src/compiler/frontends/rust/build/rust";
        const args = [path, "--edition", "2021", "-o", entry];
        execFileSync(frontend, [...args.slice(0, -1), generated]);
        steps.push(
          "make -sC src/compiler/frontends/rust build/rust",
          [frontend, ...args].join(" ")
        );
      }
      steps.push(`./ziran run ${entry}`);
      commands.set(path, steps.join(" &&\n"));
      outputs.set(
        path,
        execFileSync("./ziran", ["run", rust ? generated : entry], {
          encoding: "utf8"
        }).trimEnd()
      );
    }
  }
} finally {
  rmSync(scratch, { recursive: true });
}
const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM ?? "/usr/bin/chromium"
});

async function checkLandscape(page) {
  const terrain = page.getByRole("slider", { name: "Terrain height" });
  const ridge = page.locator("#ridges > path").first();
  const initial = await ridge.getAttribute("d");
  assert.ok(initial);
  await terrain.press("ArrowRight");
  assert.notEqual(await ridge.getAttribute("d"), initial);
  await terrain.press("ArrowLeft");
  assert.equal(await ridge.getAttribute("d"), initial);

  const motion = () =>
    page
      .locator(".print .sun, .print .birds")
      .evaluateAll((nodes) =>
        nodes.map((node) => getComputedStyle(node).animationName)
      );
  await page.emulateMedia({ reducedMotion: "reduce" });
  assert.deepEqual(await motion(), ["none", "none"]);
  await page.emulateMedia({ reducedMotion: "no-preference" });
  assert.deepEqual(await motion(), ["rise", "flight"]);
  assert.equal(await page.locator(".demo iframe").count(), 0);
}

try {
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const base = `http://127.0.0.1:${server.address().port}`;
  for (const width of [390, 1440]) {
    const page = await browser.newPage({
      viewport: { width, height: 900 },
      permissions: ["clipboard-read", "clipboard-write"]
    });
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    for (const route of ["index", "get-started", "examples"]) {
      await page.goto(`${base}/${route}.html`);
      const picker = page.locator(".sampler");
      assert.deepEqual(
        await picker.locator(".sample-langs span").allTextContents(),
        labels
      );
      assert.deepEqual(
        await picker.locator(".compare option").allTextContents(),
        labels
      );
      assert.deepEqual(
        await picker
          .locator(".sample-langs input")
          .evaluateAll((nodes) => nodes.map((node) => node.ariaLabel)),
        names
      );
      const rows = await picker
        .locator(".sample-langs label")
        .evaluateAll((nodes) => new Set(nodes.map((node) => node.offsetTop)).size);
      assert.equal(rows, width === 390 ? 2 : 1);
      if (route === "index") {
        await checkLandscape(page);
      } else {
        assert.equal(
          await picker.locator("input:checked").inputValue(),
          "pascalscript"
        );
        assert.equal(await picker.locator("#sample-task").inputValue(), "csv");
      }
      for (const task of tasks) {
        await picker.locator("#sample-task").selectOption(task);
        for (const [i, file] of files.entries()) {
          await picker.locator("label span").nth(i).click();
          const path = `examples/core/${task}/${file}`;
          assert.equal(
            await picker.locator('pre[aria-label="Source code"] code').textContent(),
            readFileSync(path, "utf8").trimEnd(),
            path
          );
          assert.equal(
            await picker.locator("samp").textContent(),
            outputs.get(path),
            path
          );
          assert(
            (await picker.locator("a").first().getAttribute("href")).endsWith(path)
          );
          assert.equal(
            await picker.locator(".sample-run").textContent(),
            commands.get(path)
          );
          assert(
            await picker.locator('pre[aria-label="Source code"] .token').count(),
            path
          );
          assert.equal(
            await picker.locator(".sample-requirement").isVisible(),
            file === "main.rs"
          );
          for (const code of await page
            .locator("[data-command],[data-check],[data-build]")
            .all()) {
            assert((await code.textContent()).includes(path));
          }
          assert(
            await page.evaluate(
              () => document.documentElement.scrollWidth <= innerWidth
            )
          );
          for (const link of await picker.locator(".sample-links a").all()) {
            assert(existsSync("website/site/" + (await link.getAttribute("href"))));
          }
        }
      }
      if (!(await picker.locator(".compare").evaluate((node) => node.open))) {
        await picker.locator(".compare summary").click();
      }
      for (const file of files.slice(0, -1)) {
        await picker
          .locator(".compare select")
          .selectOption({ index: files.indexOf(file) });
        assert.equal(
          await picker.locator(".compare code").textContent(),
          readFileSync(`examples/core/csv/${file}`, "utf8").trimEnd()
        );
      }
      await picker.locator(".compare select").selectOption("python");
      assert.equal(
        await picker.locator(".compare code").textContent(),
        readFileSync("examples/core/csv/main.py", "utf8").trimEnd()
      );
      await picker.locator(".sample-result summary").click();
      for (const [i, selector] of [
        'pre[aria-label="Source code"] code',
        ".sample-run"
      ].entries()) {
        await picker.locator("button").nth(i).click();
        assert.equal(
          await page.evaluate(() => navigator.clipboard.readText()),
          await picker.locator(selector).textContent()
        );
      }
      await picker.locator("input:checked").press("ArrowLeft");
      assert.equal(await picker.locator("input:checked").inputValue(), "pascalscript");
      console.log(
        `${route}, ${width}px: ${outputs.size} examples, copy and keyboard checks passed`
      );
    }
    await page.goto(`${base}/benchmarks.html`);
    await page.waitForSelector("#paired-table tbody tr");
    assert.deepEqual(
      await page
        .locator("#framework option")
        .evaluateAll((nodes) => nodes.slice(0, 2).map((node) => node.value)),
      ["luajit", "uxn"]
    );
    await checkFunctionCalls(page, "luajit");
    await page.goto(`${base}/benchmarks.html?compare=uxn`);
    await page.waitForSelector("#paired-table tbody tr");
    await checkFunctionCalls(page, "uxn");
    assert.deepEqual(errors, []);
    await page.close();
  }
} finally {
  await browser.close();
  server.close();
}
