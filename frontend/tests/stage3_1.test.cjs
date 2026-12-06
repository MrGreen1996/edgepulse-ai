const assert = require("node:assert/strict");
const { createRequire } = require("node:module");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { test } = require("node:test");
const ts = require("typescript");
const React = require("react");
const { renderToStaticMarkup } = require("react-dom/server");

const frontend = path.resolve(__dirname, "..");
const runtimeRequire = createRequire(path.join(frontend, "package.json"));

function sourceLoader(timers = {}) {
  const cache = new Map();
  function load(relative) {
    const base = path.join(frontend, "src", relative);
    const filename = [base, `${base}.ts`, `${base}.tsx`].find((candidate) => fs.existsSync(candidate) && fs.statSync(candidate).isFile());
    assert.ok(filename, `Source exists: ${relative}`);
    if (cache.has(filename)) return cache.get(filename).exports;
    const module = { exports: {} };
    cache.set(filename, module);
    const { outputText } = ts.transpileModule(fs.readFileSync(filename, "utf8"), {
      compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true },
    });
    vm.runInNewContext(outputText, {
      module, exports: module.exports,
      require: (name) => name.startsWith("@/") ? load(name.slice(2)) : runtimeRequire(name),
      setTimeout: timers.setTimeout || setTimeout,
      clearTimeout: timers.clearTimeout || clearTimeout,
      document: { documentElement: { lang: "en" } },
    }, { filename });
    return module.exports;
  }
  return load;
}

test("toast deduplication, four-item cap, dismissal and 4s expiry", () => {
  const scheduled = new Map();
  let nextTimer = 0;
  const load = sourceLoader({
    setTimeout: (callback, delay) => { assert.equal(delay, 4000); scheduled.set(++nextTimer, callback); return nextTimer; },
    clearTimeout: (id) => scheduled.delete(id),
  });
  const { toast, useToastStore } = load("stores/toastStore");
  const first = toast.success("  Saved  ");
  assert.equal(toast.success("Saved"), first);
  assert.equal(useToastStore.getState().toasts.length, 1);
  toast.info("Synced");
  toast.warning("Attention");
  toast.error("Failed");
  const last = toast.success("Latest");
  assert.equal(useToastStore.getState().toasts.length, 4);
  assert.equal(useToastStore.getState().toasts.some((item) => item.id === first), false);
  assert.equal(scheduled.size, 4);
  toast.dismiss(last);
  assert.equal(useToastStore.getState().toasts.length, 3);
  for (const expire of Array.from(scheduled.values())) expire();
  assert.equal(useToastStore.getState().toasts.length, 0);
  assert.equal(scheduled.size, 0);
});

test("buttons retain their label space, expose busy state and disable loading clicks", () => {
  const load = sourceLoader();
  const { Button } = load("components/ui/button");
  const html = renderToStaticMarkup(React.createElement(Button, { isLoading: true, loadingText: "Saving" }, "Save journal"));
  assert.match(html, /disabled=""/);
  assert.match(html, /aria-busy="true"/);
  assert.match(html, /invisible/);
  assert.match(html, /Save journal/);
  assert.match(html, /animate-spin/);
  assert.match(html, /Saving/);
});

test("ActionForm busy context also renders a submit spinner", () => {
  const load = sourceLoader();
  const { Button } = load("components/ui/button");
  const { FormBusyContext } = load("components/ui/ActionForm");
  const html = renderToStaticMarkup(React.createElement(FormBusyContext.Provider, { value: true }, React.createElement(Button, { type: "submit" }, "Submit")));
  assert.match(html, /aria-busy="true"/);
  assert.match(html, /animate-spin/);
  assert.match(html, /disabled=""/);
});

test("replay entry and extra history stay inside candle bounds including single bars", () => {
  const { replayContextRange, replayEntryIndex } = sourceLoader()("lib/replayViewport");
  const candles = Array.from({ length: 200 }, (_, i) => ({ time_unix: i * 60 }));
  assert.equal(replayEntryIndex(candles, 6030), 100);
  for (const last of [0, 1, 19, 199]) {
    for (const entry of [-10, 0, 1, 100, 1000]) {
      const range = replayContextRange(entry, last, 50);
      assert.ok(0 <= range.from && range.from <= range.to && range.to <= last);
    }
  }
  const context = replayContextRange(100, 199, 50);
  assert.equal(context.from, 41);
  assert.equal(context.to, 100);
});

test("Persian and English custom reasons render accessible selectable cards", () => {
  const { ExitReasonSelector } = sourceLoader()("components/journal/ExitReasonSelector");
  for (const [locale, direction, plan] of [["fa", "rtl", "عدم پایبندی به برنامه"], ["en", "ltr", "Not Following Plan"]]) {
    const html = renderToStaticMarkup(React.createElement(ExitReasonSelector, {
      locale, value: "CUSTOM", custom: "ترس از برگشت قیمت", onChange() {}, onCustomChange() {},
    }));
    assert.match(html, new RegExp(`dir="${direction}"`));
    assert.ok(html.includes(plan));
    assert.match(html, /maxLength="280"/i);
    assert.match(html, /aria-pressed="true"/);
    assert.match(html, /aria-invalid="false"/);
    assert.doesNotMatch(html, /<select/);
  }
});
