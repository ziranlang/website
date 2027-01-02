(() => {
  // Source snapshots from examples/core, keyed by directory and entry file.
  const sources = {
    color: {
      "main.ts":
        'import { print } from "ziran";\nimport { rgb } from "ziran/color/rgb.ts";\n\nexport function main() {\n  const accent = rgb(255, 0, 128);\n  print(accent);\n}',
      "main.js":
        'import { print } from "ziran";\nimport { rgb } from "ziran/color/rgb.ts";\n\nexport function main() {\n  const accent = rgb(255, 0, 128);\n  print(accent);\n}',
      "main.py":
        'import colorsys\n\nh, s, v = colorsys.rgb_to_hsv(1.0, 0.0, 128 / 255)\nr, g, b = colorsys.hsv_to_rgb(h, s, v)\ndigits = "0123456789abcdef"\n\ndef hex2(channel):\n    value = int(round(channel * 255))\n    return digits[value // 16] + digits[value % 16]\n\nprint("#" + hex2(r) + hex2(g) + hex2(b))',
      "main.lua": 'local color = require("color.rgb")\n\nprint(color.rgb(255, 0, 128))',
      "Main.java":
        "import ziran.Color;\n\npublic class Main {\n    public static void main(String[] args) {\n        System.out.println(Color.rgb(255, 0, 128));\n    }\n}",
      "main.c":
        '#include <zx.h>\n\nint main(void) {\n  Value rgb = zx_import("ziran/color/rgb.ts", "rgb");\n  zxv_print(zx_call(rgb, 255, 0, 128));\n  return 0;\n}',
      "main.go":
        'package main\n\nimport (\n\t"encoding/hex"\n\t"fmt"\n)\n\nfunc main() {\n\trgb := []byte{255, 0, 128}\n\tfmt.Println("#" + hex.EncodeToString(rgb))\n}',
      "Main.kt":
        'fun hex(channel: Int): String {\n    val digits = "0123456789abcdef"\n    return "${digits[channel / 16]}${digits[channel % 16]}"\n}\n\nfun main() {\n    println("#${hex(255)}${hex(0)}${hex(128)}")\n}',
      "main.ps":
        "program Color;\nfunction HexByte(Value: Integer): String;\nvar Digits: String;\nbegin\n  Digits := '0123456789abcdef';\n  Result := Copy(Digits, Value div 16 + 1, 1) +\n            Copy(Digits, Value mod 16 + 1, 1);\nend;\nbegin\n  WriteLn('#' + HexByte(255) + HexByte(0) + HexByte(128));\nend.",
      "main.rs":
        "extern \"C\" {\n    fn putchar(c: i32) -> i32;\n}\n\nfn hex(channel: usize) {\n    let digits = b\"0123456789abcdef\";\n    unsafe {\n        putchar(digits[channel / 16] as i32);\n        putchar(digits[channel % 16] as i32);\n    }\n}\n\nfn main() {\n    unsafe { putchar(b'#' as i32); }\n    hex(255);\n    hex(0);\n    hex(128);\n    unsafe { putchar(b'\\n' as i32); }\n}"
    },
    time: {
      "main.ts":
        'import { print } from "ziran";\nimport { calendarDate, dayOrdinal } from "ziran/time/calendar.ts";\n\nexport function main() {\n  const day = dayOrdinal(20240228);\n  print(calendarDate(day + 1));\n  print(calendarDate(day + 2));\n}',
      "main.js":
        'import { print } from "ziran";\nimport { calendarDate, dayOrdinal } from "ziran/time/calendar.ts";\n\nexport function main() {\n  const day = dayOrdinal(20240228);\n  print(calendarDate(day + 1));\n  print(calendarDate(day + 2));\n}',
      "main.py":
        'from datetime import date, timedelta\n\nday = date(2024, 2, 28)\nprint((day + timedelta(days=1)).strftime("%Y%m%d"))\nprint((day + timedelta(days=2)).strftime("%Y%m%d"))',
      "main.lua":
        'local calendar = require("time.calendar")\n\nlocal day = calendar.dayOrdinal(20240228)\nprint(calendar.calendarDate(day + 1))\nprint(calendar.calendarDate(day + 2))',
      "Main.java":
        "import ziran.Time;\n\npublic class Main {\n    public static void main(String[] args) {\n        int day = Time.dayOrdinal(20240228);\n        System.out.println(Time.calendarDate(day + 1));\n        System.out.println(Time.calendarDate(day + 2));\n    }\n}",
      "main.c":
        '#include <zx.h>\n\nint main(void) {\n  Value ordinal = zx_import("ziran/time/calendar.ts", "dayOrdinal");\n  Value calendar = zx_import("ziran/time/calendar.ts", "calendarDate");\n  double day = zx_number(zx_call(ordinal, 20240228));\n  zxv_print(zx_call(calendar, day + 1));\n  zxv_print(zx_call(calendar, day + 2));\n  return 0;\n}',
      "main.go":
        'package main\n\nimport (\n\t"fmt"\n\t"time"\n)\n\nfunc main() {\n\tday := time.Date(2024, 2, 28, 0, 0, 0, 0, time.UTC)\n\tfor i := 1; i <= 2; i++ {\n\t\tday = day.Add(24 * time.Hour)\n\t\tfmt.Println(day.Year()*10000 + int(day.Month())*100 + day.Day())\n\t}\n}',
      "Main.kt":
        "fun main() {\n    val year = 2024\n    val leap = year % 400 == 0 || (year % 4 == 0 && year % 100 != 0)\n    val last = if (leap) 29 else 28\n    for (day in 29..30) {\n        val date = if (day <= last) 200 + day else 300 + day - last\n        println(year * 10000 + date)\n    }\n}",
      "main.ps":
        "program LeapDay;\nvar Year, Last, Day: Integer;\nbegin\n  Year := 2024;\n  Last := 28;\n  if (Year mod 400 = 0) or ((Year mod 4 = 0) and (Year mod 100 <> 0)) then\n    Last := 29;\n  for Day := 29 to 30 do\n    if Day <= Last then WriteLn(Year * 10000 + 200 + Day)\n    else WriteLn(Year * 10000 + 300 + Day - Last);\nend.",
      "main.rs":
        'extern "C" {\n    fn putchar(c: i32) -> i32;\n}\n\nfn decimal(n: i32) {\n    if n >= 10 {\n        decimal(n / 10);\n    }\n    unsafe { putchar(48 + n % 10); }\n}\n\nfn main() {\n    let year = 2024;\n    let leap = year % 400 == 0 || (year % 4 == 0 && year % 100 != 0);\n    let last = if leap { 29 } else { 28 };\n    let mut day = 29;\n    while day <= 30 {\n        let date = if day <= last { 200 + day } else { 300 + day - last };\n        decimal(year * 10000 + date);\n        unsafe { putchar(10); }\n        day += 1;\n    }\n}'
    },
    csv: {
      "main.ts":
        'import { print } from "ziran";\nimport { parse, format } from "ziran/csv/csv.ts";\n\nexport function main() {\n  const rows = parse(\'city,region\\n"Lima, Peru",PE\', ",");\n  print(rows[1][0]);\n  print(format(rows, "|"));\n}',
      "main.js":
        'import { print } from "ziran";\nimport { parse, format } from "ziran/csv/csv.ts";\n\nexport function main() {\n  const rows = parse(\'city,region\\n"Lima, Peru",PE\', ",");\n  print(rows[1][0]);\n  print(format(rows, "|"));\n}',
      "main.py":
        "import csv\n\nrows = list(csv.reader(['city,region', '\"Lima, Peru\",PE']))\nprint(rows[1][0])\nfor row in rows:\n    print(\"|\".join(row))",
      "main.lua":
        'local csv = require("csv.csv")\n\nlocal rows = csv.parse(\'city,region\\n"Lima, Peru",PE\', ",")\nprint(rows[2][1])\nprint(csv.format(rows, "|"))',
      "Main.java":
        'import ziran.Csv;\n\npublic class Main {\n    public static void main(String[] args) {\n        var rows = Csv.parse("city,region\\n\\"Lima, Peru\\",PE", ",");\n        System.out.println(rows[1][0]);\n        System.out.println(Csv.format(rows, "|"));\n    }\n}',
      "main.c":
        '#include <zx.h>\n\nint main(void) {\n  Value parse = zx_import("ziran/csv/csv.ts", "parse");\n  Value format = zx_import("ziran/csv/csv.ts", "format");\n  Value rows = zx_call(parse, "city,region\\n\\"Lima, Peru\\",PE", ",");\n  zxv_print(zx_get(zx_get(rows, 1), 0));\n  zxv_print(zx_call(format, rows, "|"));\n  return 0;\n}',
      "main.go":
        'package main\n\nimport (\n\t"fmt"\n\t"strings"\n)\n\nfunc main() {\n\trow := `"Lima, Peru",PE`\n\tend := strings.Index(row, `",`)\n\tcity, region := row[1:end], row[end+2:]\n\tfmt.Println(city)\n\tfmt.Println("city|region")\n\tfmt.Println(city + "|" + region)\n}',
      "Main.kt":
        'fun main() {\n    val row = "\\"Lima, Peru\\",PE"\n    val end = row.indexOf("\\",")\n    val city = row.substring(1, end)\n    val region = row.substring(end + 2)\n    println(city)\n    println("city|region")\n    println("$city|$region")\n}',
      "main.ps":
        "program ReadCsv;\nvar Row, City, Region: String;\n    ClosingQuote: Integer;\nbegin\n  Row := '\"Lima, Peru\",PE';\n  ClosingQuote := Pos('\",', Row);\n  City := Copy(Row, 2, ClosingQuote - 2);\n  Region := Copy(Row, ClosingQuote + 2, Length(Row));\n  WriteLn(City);\n  WriteLn('city|region');\n  WriteLn(City + '|' + Region);\nend.",
      "main.rs":
        "extern \"C\" {\n    fn putchar(c: i32) -> i32;\n}\n\nfn main() {\n    let csv = b\"city,region\\n\\\"Lima, Peru\\\",PE\\n\\0\";\n    let mut start = 0;\n    while csv[start] != b'\"' {\n        start += 1;\n    }\n    let mut i = start + 1;\n    while csv[i] != b'\"' {\n        unsafe { putchar(csv[i] as i32); }\n        i += 1;\n    }\n    unsafe { putchar(10); }\n    i = 0;\n    let mut quoted = false;\n    while csv[i] != 0 {\n        let c = csv[i];\n        if c == b'\"' {\n            quoted = !quoted;\n        } else {\n            let out = if c == b',' && !quoted { b'|' } else { c };\n            unsafe { putchar(out as i32); }\n        }\n        i += 1;\n    }\n}"
    }
  };
  const languages = {
    ts: ["TypeScript", "main.ts", "typescript", "TS"],
    js: ["JavaScript", "main.js", "javascript", "JS"],
    python: ["Python", "main.py", "python", "PY"],
    lua: ["Lua", "main.lua", "lua", "Lua"],
    java: ["Java", "Main.java", "java", "Java"],
    c: ["C99", "main.c", "c", "C99"],
    go: ["Go", "main.go", "go", "Go"],
    kotlin: ["Kotlin", "Main.kt", "kotlin", "KT"],
    pascalscript: ["Pascal Script", "main.ps", "pascalscript", "PS"],
    rust: ["Rust", "main.rs", "rust", "RS"]
  };
  const outputs = {
    color: "#ff0080",
    time: "20240229\n20240301",
    csv: "Lima, Peru\ncity|region\nLima, Peru|PE"
  };
  const root = document.querySelector(".sampler");
  root.innerHTML = `
<div class="sample-head"><label for="sample-task">Code explorer</label><select id="sample-task"><option value="color">RGB to hex</option><option value="time">Leap day</option><option value="csv">Read CSV</option></select></div>
<div class="sample-langs" role="radiogroup" aria-label="Source language">${Object.entries(
    languages
  )
    .map(
      ([id, [name, , , short]]) =>
        `<label title="${name}"><input type="radio" name="sample-language" value="${id}" aria-label="${name}"><span>${short}</span></label>`
    )
    .join("")}</div>
<div class="sample-panes"><div><div class="sample-file"><a></a><button type="button">Copy source</button></div>
<pre tabindex="0" aria-label="Source code"><code></code></pre></div>
<details class="compare"><summary>Compare languages</summary>
<select aria-label="Comparison language">${Object.entries(languages)
    .map(
      ([id, [name, , , short]]) =>
        `<option value="${id}" title="${name}" aria-label="${name}">${short}</option>`
    )
    .join("")}</select>
<pre tabindex="0" aria-label="Comparison source"><code></code></pre></details></div>
<div class="sample-result"><div class="sample-label">Expected output</div><samp></samp><details><summary>Run locally</summary><div class="sample-file"><span>Terminal</span><button type="button">Copy command</button></div>
<code class="sample-run"></code></details></div>
<p class="sample-requirement" hidden>Rust requires the separate Ziran Rust frontend in <code>src/compiler/frontends/rust</code>.</p>
<div class="sample-links"><a></a><a></a></div><span class="sample-status" role="status"></span>`;
  const picker = root.querySelector("select");
  const comparison = root.querySelector(".compare select");
  const alternate = root.querySelector(".compare code");
  comparison.value = "python";
  if (
    root.matches(".examples-title + .sampler") &&
    matchMedia("(min-width: 960px)").matches
  ) {
    root.querySelector(".compare").open = true;
  }
  const inputs = [...root.querySelectorAll("input")];
  const source = root.querySelector("pre code");
  const run = root.querySelector(".sample-run");
  const [fileLink, coverage, guide] = root.querySelectorAll("a");
  const status = root.querySelector("[role=status]");
  const key = "ziran-example-language";
  const taskKey = "ziran-example-task";
  let revision = 0;
  function update() {
    revision++;
    const task = picker.value;
    const lang = inputs.find((input) => input.checked).value;
    const [name, file, grammar] = languages[lang];
    const path = `examples/core/${task}/${file}`;
    fileLink.href = `https://git.waozi.xyz/ziran/ziran/src/branch/master/${path}`;
    fileLink.textContent = `${task}/${file} ↗`;
    source.textContent = sources[task][file];
    source.className = `language-${grammar}`;
    window.Prism?.highlightElement(source);
    for (const option of comparison.options) {
      option.disabled = option.value === lang;
    }
    if (comparison.value === lang) {
      comparison.value = lang === "python" ? "ts" : "python";
    }
    const [, otherFile, otherGrammar] = languages[comparison.value];
    alternate.textContent = sources[task][otherFile];
    alternate.className = `language-${otherGrammar}`;
    window.Prism?.highlightElement(alternate);
    const rust = lang === "rust";
    root.querySelector(".sample-requirement").hidden = !rust;
    const entry = rust ? "build/sample-rust.c" : path;
    const prepare = rust
      ? `make -sC src/compiler/frontends/rust build/rust &&
src/compiler/frontends/rust/build/rust ${path} --edition 2021 -o ${entry} &&
`
      : "";
    run.textContent = `${prepare}./ziran run ${entry}`;
    const output = root.querySelector("samp");
    output.textContent = outputs[task];
    output.style.setProperty("--swatch", task === "color" ? outputs[task] : "");
    output.classList.toggle("has-swatch", task === "color");
    coverage.textContent = `${name} support →`;
    coverage.href = `coverage/${grammar}.html`;
    guide.textContent = `${{ color: "Color", time: "Time", csv: "CSV" }[task]} module →`;
    guide.href = `core/${task}.html`;
    for (const [selector, text] of [
      ["[data-command]", run.textContent],
      ["[data-check]", `${prepare}./ziran check ${entry} &&\n./ziran run ${entry}`],
      [
        "[data-build]",
        `${prepare}ZIRAN_DISTRIBUTION=direct ./ziran build ${entry} -o build/sample.zx &&\n./ziran run build/sample.zx`
      ]
    ]) {
      const node = document.querySelector(selector);
      if (node) {
        node.textContent = text;
        node.className = "language-sh";
        window.Prism?.highlightElement(node);
      }
    }
    status.textContent = `${name}, ${file}. Expected output: ${outputs[task]}`;
  }
  function restore() {
    let saved, task;
    try {
      saved = localStorage.getItem(key);
      task = localStorage.getItem(taskKey);
    } catch {
      /* Storage is optional. */
    }
    if (saved === "tsx") {
      saved = "ts";
    }
    (inputs.find((input) => input.value === saved) || inputs[0]).checked = true;
    picker.value = Object.hasOwn(sources, task) ? task : "color";
    update();
  }
  root.addEventListener("change", () => {
    update();
    try {
      localStorage.setItem(key, inputs.find((input) => input.checked).value);
      localStorage.setItem(taskKey, picker.value);
    } catch {
      /* Keep the current selection in memory. */
    }
  });
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) {
      restore();
    }
  });
  restore();
  for (const [index, button] of [...root.querySelectorAll("button")].entries()) {
    const original = button.textContent;
    const node = index ? run : source;
    let timer;
    root.addEventListener("change", () => {
      clearTimeout(timer);
      button.textContent = original;
    });
    button.onclick = async () => {
      const before = revision;
      try {
        await navigator.clipboard.writeText(node.textContent);
        if (before !== revision) {
          return;
        }
        button.textContent = "Copied ✓";
        status.textContent = original.slice(5) + " copied";
      } catch {
        if (before !== revision) {
          return;
        }
        window.getSelection().selectAllChildren(node);
        button.textContent = "Selected · copy manually";
        status.textContent = button.textContent;
      }
      clearTimeout(timer);
      timer = setTimeout(() => (button.textContent = original), 2000);
    };
  }
})();
