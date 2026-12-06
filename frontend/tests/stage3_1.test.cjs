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

function sourceLoader(timers = {}, overrides = {}, globals = {}) {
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
      require: (name) => Object.hasOwn(overrides, name) ? overrides[name] : name.startsWith("@/") ? load(name.slice(2)) : runtimeRequire(name),
      setTimeout: timers.setTimeout || setTimeout,
      clearTimeout: timers.clearTimeout || clearTimeout,
      document: { documentElement: { lang: "en" } },
      ...globals,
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

function drawerHarness() {
  const slots = [];
  let cursor = 0;
  let pendingRender = true;
  let tree;
  const effects = [];
  const depsMatch = (left, right) => left && right && left.length === right.length && left.every((value, index) => Object.is(value, right[index]));
  const hooks = {
    ...React,
    useState(initial) {
      const index = cursor++;
      if (!slots[index]) slots[index] = { value: typeof initial === "function" ? initial() : initial };
      return [slots[index].value, (next) => {
        const value = typeof next === "function" ? next(slots[index].value) : next;
        if (!Object.is(value, slots[index].value)) { slots[index].value = value; pendingRender = true; }
      }];
    },
    useRef(value) {
      const index = cursor++;
      if (!slots[index]) slots[index] = { current: value };
      return slots[index];
    },
    useMemo(factory, deps) {
      const index = cursor++;
      if (!slots[index] || !depsMatch(slots[index].deps, deps)) slots[index] = { value: factory(), deps };
      return slots[index].value;
    },
    useCallback(callback, deps) { return hooks.useMemo(() => callback, deps); },
    useEffect(callback, deps) {
      const index = cursor++;
      if (!slots[index] || !depsMatch(slots[index].deps, deps)) {
        slots[index]?.cleanup?.();
        slots[index] = { deps };
        effects.push(() => { slots[index].cleanup = callback(); });
      }
    },
  };
  let saved = {
    id: "trade-1", symbol: "EURUSD", direction: "BUY", broker_ticket: "9007199254740993",
    interventions: [], media: [], journal_entry: { notes_text: "initial notes", htf_bias: "BULLISH", confidence_pct: 80 },
  };
  const store = { locale: "en", realtimeVersion: 0, lastRealtimeEvent: null };
  const useAppStore = (select) => select(store);
  useAppStore.getState = () => store;
  let requests = 0;
  const apiClient = {
    getTradeDetail: async () => { requests++; return { data: structuredClone(saved) }; },
    listPlaybooks: async () => ({ data: { items: [] } }),
    patchTradeJournal: async (_id, fields) => { saved = { ...saved, journal_entry: fields }; return { data: fields }; },
    voiceToJournal: async () => { saved = { ...saved, journal_entry: { ...saved.journal_entry, notes_text: "voice journal" } }; return { data: {} }; },
  };
  const load = sourceLoader({ setTimeout: () => 0, clearTimeout() {} }, {
    react: hooks,
    "@/lib/api": { apiClient },
    "@/stores/appStore": { useAppStore },
  }, { window: { addEventListener() {}, removeEventListener() {} } });
  const { TradeDrawer } = load("components/journal/TradeDrawer");
  function render() {
    cursor = 0;
    pendingRender = false;
    tree = TradeDrawer({ tradeId: "trade-1", onClose() {}, onSaved() {} });
    while (effects.length) effects.shift()();
  }
  const elements = () => {
    const result = [];
    function walk(value) {
      if (Array.isArray(value)) { value.forEach(walk); return; }
      if (!React.isValidElement(value)) return;
      result.push(value);
      walk(value.props.children);
    }
    walk(tree);
    return result;
  };
  return {
    get requests() { return requests; },
    find(predicate) { const item = elements().find(predicate); assert.ok(item, "Drawer control exists"); return item; },
    has(predicate) { return elements().some(predicate); },
    async flush() {
      for (let iteration = 0; iteration < 8; iteration++) {
        if (pendingRender) render();
        await new Promise(setImmediate);
        if (!pendingRender) return;
      }
      throw new Error("Drawer render did not settle");
    },
    async event(fields) {
      saved = { ...saved, journal_entry: { ...saved.journal_entry, ...fields } };
      store.realtimeVersion++;
      store.lastRealtimeEvent = { type: "journal.updated", payload: { trade_id: "trade-1" } };
      pendingRender = true;
      await this.flush();
    },
  };
}

test("drawer realtime updates make one request and keep the replay tab mounted", async () => {
  const drawer = drawerHarness();
  await drawer.flush();
  drawer.find((item) => item.props.layoutId === "trade-drawer-tabs").props.onChange("replay");
  await drawer.flush();
  const before = drawer.requests;
  await drawer.event({ notes_text: "updated by Telegram" });
  assert.equal(drawer.requests, before + 1);
  assert.equal(drawer.find((item) => item.props.layoutId === "trade-drawer-tabs").props.value, "replay");
  assert.ok(drawer.has((item) => item.type.name === "TradeReplayPlayer"));
  drawer.find((item) => item.props.layoutId === "trade-drawer-tabs").props.onChange("details");
  await drawer.flush();
  assert.equal(drawer.find((item) => item.type === "textarea").props.value, "updated by Telegram");
});

test("drawer field edits survive realtime while clicks, cancel, save and voice reset correctly", async () => {
  const drawer = drawerHarness();
  await drawer.flush();
  assert.equal(drawer.find((item) => item.props.id === "trade-journal-form").props.onClickCapture, undefined);
  await drawer.event({ notes_text: "clean update" });
  assert.equal(drawer.find((item) => item.type === "textarea").props.value, "clean update");
  const bias = drawer.find((item) => item.props.value === "BULLISH" && Array.isArray(item.props.options));
  bias.props.onChange("BEARISH");
  await drawer.flush();
  await drawer.event({ htf_bias: "NEUTRAL", notes_text: "remote draft" });
  assert.ok(drawer.has((item) => item.props.value === "BEARISH" && Array.isArray(item.props.options)));
  assert.equal(drawer.find((item) => item.type === "textarea").props.value, "clean update");
  drawer.find((item) => item.props.onClick && item.props.className === "shrink-0").props.onClick();
  await drawer.flush();
  assert.equal(drawer.find((item) => item.type === "textarea").props.value, "remote draft");
  await drawer.event({ notes_text: "after cancel" });
  assert.equal(drawer.find((item) => item.type === "textarea").props.value, "after cancel");
  drawer.find((item) => item.props.value === "NEUTRAL" && Array.isArray(item.props.options)).props.onChange("BULLISH");
  await drawer.flush();
  await drawer.find((item) => item.props.id === "trade-journal-form").props.onSubmit({ preventDefault() {} });
  await drawer.flush();
  await drawer.event({ notes_text: "after save" });
  assert.equal(drawer.find((item) => item.type === "textarea").props.value, "after save");
  drawer.find((item) => item.props.value === "BULLISH" && Array.isArray(item.props.options)).props.onChange("BEARISH");
  await drawer.flush();
  drawer.find((item) => item.type === "input" && item.props.type === "file").props.onChange({ target: { files: [{ name: "voice.ogg" }], value: "voice.ogg" } });
  await drawer.flush();
  assert.equal(drawer.find((item) => item.type === "textarea").props.value, "voice journal");
  await drawer.event({ notes_text: "after voice" });
  assert.equal(drawer.find((item) => item.type === "textarea").props.value, "after voice");
  assert.match(drawer.find((item) => item.props.form === "trade-journal-form").props.className, /^flex-1 /);
});
