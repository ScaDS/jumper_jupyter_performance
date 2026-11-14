"use strict";

// The page holds no state beyond the last snapshot it was given. Update
// fetches a fresh one and everything is drawn again: a run is written by
// several jobs at once, so anything remembered here would be a guess about
// what the others have done since.

let snapshot = null;
let colourByShard = false;
let knownRuns = [];

const $ = (id) => document.getElementById(id);

function text(value) {
  return value === null || value === undefined ? "" : String(value);
}

function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === "class") node.className = value;
    else if (key === "html") node.innerHTML = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value !== null && value !== undefined) {
      node.setAttribute(key, String(value));
    }
  }
  for (const child of [].concat(children)) {
    if (child === null || child === undefined) continue;
    node.append(child.nodeType ? child : document.createTextNode(child));
  }
  return node;
}

function table(headers, rows, options = {}) {
  if (!rows.length) return el("p", { class: "empty" }, options.empty || "nothing yet");
  const head = el("tr", {}, headers.map((h) =>
    el("th", { class: h.num ? "num" : "" }, h.label ?? h)));
  const body = rows.map((row) => {
    const cells = row.cells.map((cell, index) =>
      el("td", { class: headers[index] && headers[index].num ? "num" : (cell.class || "") },
        cell.node || text(cell.value !== undefined ? cell.value : cell)));
    return el("tr", { class: row.class || "" }, cells);
  });
  return el("table", {}, [el("thead", {}, head), el("tbody", {}, body)]);
}

function bytes(value) {
  if (!value) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let size = value, unit = 0;
  while (size >= 1024 && unit < units.length - 1) { size /= 1024; unit += 1; }
  return `${size.toFixed(size < 10 && unit ? 1 : 0)} ${units[unit]}`;
}

function seconds(value) {
  if (!value) return "-";
  const total = Math.round(value);
  const h = Math.floor(total / 3600), m = Math.floor((total % 3600) / 60);
  if (h) return `${h}h ${m}m`;
  if (m) return `${m}m ${total % 60}s`;
  return `${total}s`;
}

// -- loading ------------------------------------------------------------

async function getJSON(url) {
  const response = await fetch(url, { cache: "no-store" });
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || response.statusText);
  return body;
}

function currentRun() {
  return $("run-select").value;
}

async function loadRuns() {
  try {
    catalogue = (await getJSON("/api/usecases")).usecases || {};
  } catch (failure) {
    catalogue = {};
  }
  const { runs } = await getJSON("/api/runs");
  knownRuns = runs;
  const select = $("run-select");
  const chosen = select.value || addressedRun();
  const option = (run) =>
    el("option", { value: run.name }, `${run.name}  (${run.records} records)`);
  select.replaceChildren(...runs.map(option));
  if (chosen && runs.some((run) => run.name === chosen)) select.value = chosen;
  $("compare-runs").replaceChildren(...runs.map(option));
}

async function update() {
  const button = $("update");
  button.disabled = true;
  button.textContent = "reading...";
  try {
    await loadRuns();
    const run = currentRun();
    combineState.key = "";
    combineState.rows = null;
    snapshot = await getJSON(`/api/snapshot?run=${encodeURIComponent(run)}`);
    const own = (snapshot.results && snapshot.results.summary) || [];
    await refreshCombined(selectedUsecases());
    render();
    // The diagrams read cli.verify's output, which may have grown since:
    // re-read now if they are on screen, on next opening if not.
    diagrams.invalidate();
    if (diagramsVisible()) diagrams.open(run);
  } catch (failure) {
    $("counters").replaceChildren(el("span", { class: "error" }, failure.message));
  } finally {
    button.disabled = false;
    button.textContent = "Update";
  }
}

// -- rendering ----------------------------------------------------------

function render() {
  renderHeader();
  renderInputs();
  renderShards();
  renderResults();
}

function renderHeader() {
  const { run, totals, records } = snapshot;
  $("run-path").textContent = run.path;
  $("read-at").textContent = `read ${snapshot.read_at.slice(11, 19)}`;

  const done = totals.states.ok || 0;
  const failed = totals.passes - done - (totals.states.running || 0) -
    (totals.states.pending || 0);
  $("counters").replaceChildren(
    counter(`${done}/${totals.passes}`, "passes done"),
    counter(`${totals.records}/${totals.records_expected}`, "records"),
    counter(String(records.empty_context), "empty context"),
    counter(String(failed > 0 ? failed : 0), "not ok"),
    counter(seconds(records.llm_latency_s), "llm time"),
    counter(bytes(run.size_bytes), "on disk"),
  );
}

function counter(value, label) {
  return el("div", { class: "counter" }, [el("b", {}, value), el("span", {}, label)]);
}

function renderInputs() {
  const { matrix, usecases, files } = snapshot.inputs;
  $("matrix").replaceChildren(el("div", { class: "matrix" }, [
    table(
      [{ label: "preset" }, { label: "family" }, ...matrix.sources.map((s) => ({ label: s }))],
      matrix.rows.map((row) => ({
        cells: [
          { node: el("code", {}, row.ablation) },
          row.family,
          ...matrix.sources.map((source) => ({
            value: row.sources[source] ? "on" : "off",
            class: row.sources[source] ? "on" : "off",
          })),
        ],
      })),
    ),
  ]));

  const rows = Object.entries(usecases).map(([id, manifest]) => ({
    cells: [
      { node: el("code", {}, id) },
      manifest.payload_type || "",
      { value: (manifest.reference_facts || []).length },
      { value: (manifest.benchmark || {}).replay_mode || "" },
      {
        node: el("button", {
          class: "cell", style: "border-left-width:1px",
          onclick: () => showUsecase(id, manifest),
        }, "facts and environment"),
      },
    ],
  }));
  $("usecases").replaceChildren(table(
    [{ label: "usecase" }, { label: "payload" }, { label: "facts", num: true },
     { label: "replay" }, { label: "" }],
    rows,
  ));

  $("input-files").replaceChildren(table(
    [{ label: "what" }, { label: "path" }],
    [
      { cells: ["strategies snapshot", { node: el("code", {}, files.strategies) }] },
      { cells: ["composed config", { node: el("code", {}, files.composed_config) }] },
    ],
  ));
}

function showUsecase(id, manifest) {
  const facts = (manifest.reference_facts || []).map((fact) => ({
    cells: [
      { node: el("code", {}, fact.id) },
      fact.source,
      { value: fact.weight },
      fact.fact,
    ],
  }));
  const environment = Object.entries(manifest.environment || {}).map(
    ([key, value]) => ({ cells: [{ node: el("code", {}, key) }, value] }));
  dialog(id, el("div", {}, [
    el("h2", {}, "Reference facts"),
    table([{ label: "id" }, { label: "source" }, { label: "weight", num: true },
           { label: "fact" }], facts),
    el("h2", {}, "Environment"),
    table([{ label: "variable" }, { label: "value" }], environment,
          { empty: "none pinned" }),
  ]));
}

function renderShards() {
  const { grid, shards, shard_count } = snapshot;
  const ablations = [...new Set(grid.map((entry) => entry.ablation))];
  const columns = Math.max(1, ablations.length);

  $("legend").replaceChildren(...(colourByShard
    ? Array.from({ length: shard_count }, (_, index) =>
        legendItem(`var(--shard-${index % 6})`, `shard ${index}`))
    : [["--ok", "ok"], ["--running", "running"], ["--pending", "pending"],
       ["--warn", "incomplete"], ["--bad", "failed or lost"]]
        .map(([token, label]) => legendItem(`var(${token})`, label))));

  const container = el("div", {
    class: "grid",
    style: `grid-template-columns: repeat(${columns}, minmax(150px, 1fr))`,
  });
  for (const entry of grid) {
    const share = entry.records_expected
      ? Math.min(100, (entry.records / entry.records_expected) * 100) : 0;
    container.append(el("button", {
      class: `cell ${colourByShard ? `shard-${entry.shard % 6}` : `state-${entry.state}`}`,
      onclick: () => showPass(entry),
      title: `${entry.usecase} | ${entry.ablation} | r${entry.repetition}`,
    }, [
      el("span", { class: "who" }, entry.ablation),
      el("span", { class: "what" },
        `${entry.state} · ${entry.records}/${entry.records_expected} · shard ${entry.shard}`),
      el("div", { class: "meter" }, el("i", { style: `width:${share}%` })),
    ]));
  }
  $("grid").replaceChildren(container);

  $("shards").replaceChildren(table(
    [{ label: "shard" }, { label: "job" }, { label: "queue" }, { label: "node" },
     { label: "elapsed" }, { label: "passes", num: true },
     { label: "records", num: true }, { label: "now" }],
    shards.map((row) => ({
      cells: [
        row.label || String(row.shard),
        row.job_id || "-",
        row.slurm_state || "-",
        row.node || "-",
        row.elapsed || "-",
        { value: `${row.passes_done}/${row.passes}` },
        { value: `${row.records}/${row.records_expected}` },
        row.current || "-",
      ],
    })),
  ));
}

function legendItem(colour, label) {
  return el("span", {}, [el("b", { style: `background:${colour}` }), label]);
}

async function showPass(entry) {
  const body = el("div", {}, [
    table([{ label: "field" }, { label: "value" }], [
      { cells: ["usecase", entry.usecase] },
      { cells: ["preset", entry.ablation] },
      { cells: ["repetition", String(entry.repetition)] },
      { cells: ["shard", String(entry.shard)] },
      { cells: ["state", entry.state] },
      { cells: ["status in index", entry.status || "not written yet"] },
      { cells: ["records", `${entry.records} of ${entry.records_expected}`] },
      { cells: ["generations seen", entry.generations_seen.join(", ") || "-"] },
      { cells: ["empty context", String(entry.empty_context)] },
      { cells: ["degraded replays", String(entry.degraded)] },
      { cells: ["error", entry.error || "-"] },
    ]),
  ]);

  const mine = snapshot.records.rows.filter((row) =>
    row.usecase === entry.usecase && row.ablation === entry.ablation &&
    row.repetition === entry.repetition);
  body.append(el("h2", {}, "Records"), table(
    [{ label: "generation", num: true }, { label: "phase" }, { label: "mode" },
     { label: "suggestions", num: true }, { label: "latency" }, { label: "tokens", num: true },
     { label: "" }],
    mine.map((row) => ({
      class: row.empty_context ? "gap" : "",
      cells: [
        { value: row.generation }, row.phase,
        row.degraded ? `${row.actual_replay_mode} (fell back)` : row.actual_replay_mode,
        { value: row.suggestions }, seconds(row.llm_latency_s),
        { value: row.total_tokens ?? "-" },
        { node: el("button", { class: "cell", style: "border-left-width:1px",
            onclick: () => showRecord(row.record_id) }, "open") },
      ],
    })),
  ));
  dialog(`${entry.usecase} | ${entry.ablation} | r${entry.repetition}`, body);
}

async function showRecord(recordId) {
  const run = $("run-select").value;
  dialog(recordId, el("p", { class: "empty" }, "reading..."));
  try {
    const record = await getJSON(
      `/api/record?run=${encodeURIComponent(run)}&id=${encodeURIComponent(recordId)}`);
    dialog(recordId, el("pre", {}, JSON.stringify(record, null, 2)));
  } catch (failure) {
    dialog(recordId, el("p", { class: "error" }, failure.message));
  }
}

function renderResults() {
  const { run, results, records } = snapshot;
  $("where").replaceChildren(table(
    [{ label: "what" }, { label: "where or how many" }],
    [
      { cells: ["run directory", { node: el("code", {}, run.path) }] },
      { cells: ["records", String(records.total)] },
      { cells: ["on disk", bytes(run.size_bytes)] },
      ...Object.entries(results.files).map(([name, present]) => ({
        cells: [name, present ? "written" : "not yet"],
      })),
    ],
  ));

  renderSummary();

  $("judge").replaceChildren(table(
    [{ label: "what" }, { label: "count", num: true }],
    [
      { cells: ["packets exported", { value: results.judge_packets }] },
      { cells: ["verdicts written", { value: results.judge_verdicts }] },
      { cells: ["gaps", { value: results.judge_gaps.length }] },
    ],
  ));
}

async function compare() {
  const chosen = [...$("compare-runs").selectedOptions].map((one) => one.value);
  if (chosen.length < 2) {
    $("comparison").replaceChildren(
      el("p", { class: "empty" }, "pick two or more runs"));
    return;
  }
  try {
    const merged = await getJSON(
      `/api/aggregate?runs=${encodeURIComponent(chosen.join(","))}`);
    const { comparable, differs } = merged.compatibility;
    const banner = comparable
      ? el("p", { class: "note" }, "These runs asked the same question.")
      : el("p", { class: "error" },
          `Not comparable: they differ in ${differs.join(", ")}. ` +
          "Shown side by side, not pooled.");
    const headers = [{ label: "usecase" }, { label: "preset" },
      { label: "metric" }, { label: "value" },
      ...merged.runs.map((run) => ({ label: run, num: true }))];
    const rows = merged.rows.map((row) => ({
      cells: [
        row.usecase, row.ablation, row.metric, row.reported_value,
        ...merged.runs.map((run) => ({
          value: row[run] ? fixed(row[run].estimate) : "-",
        })),
      ],
    }));
    $("comparison").replaceChildren(banner, table(headers, rows));
  } catch (failure) {
    $("comparison").replaceChildren(el("p", { class: "error" }, failure.message));
  }
}

// -- filters ------------------------------------------------------------

// What the viewer has narrowed the metric table to. An empty set means "no
// opinion", not "nothing": a facet whose values all got filtered out of a
// particular run would otherwise blank the table rather than ignore itself.
const filters = {
  show: "results",
  combine: "side_by_side",
  usecase: new Set(),
  ablation: new Set(),
  evaluation_method: new Set(),
  metric: new Set(),
};

const FACETS = [
  { key: "ablation", label: "preset" },
  { key: "evaluation_method", label: "method" },
  { key: "metric", label: "metric" },
];

// The three states of the one control the whole table hangs on. "results" is
// the default because two thirds of the rows are denominators and counters:
// useful next to their rate, noise when every one of them has its own line.
const SHOW_MODES = [
  { id: "results", label: "results", hint: "only the metrics' own answers" },
  { id: "inputs", label: "+inputs", hint: "and the quantities they are computed from" },
  { id: "all", label: "all", hint: "and the rows nothing measured" },
];

// One number per usecase, then the mean of those numbers. The usecase is
// the unit of analysis, so a payload measured many times does not outvote
// one measured twice.
const COMBINE_MODES = [
  {
    id: "side_by_side",
    label: "presets in columns",
    hint: "one table per usecase; read across for the effect of an ablation",
  },
  {
    id: "by_usecase",
    label: "usecases in columns",
    hint: "one table per preset; read across to compare the payloads",
  },
  {
    id: "per_usecase",
    label: "averaged",
    hint: "one table: the mean over the selected usecases, each weighing one",
  },
];

function restoreFilters() {
  // A per-viewer convenience, so a chosen view survives a reload. It lives
  // in the browser, never in the run directory, and a browser that refuses
  // to store it simply starts from the default.
  try {
    const saved = JSON.parse(localStorage.getItem("monitor.filters") || "{}");
    if (SHOW_MODES.some((mode) => mode.id === saved.show)) filters.show = saved.show;
    if (COMBINE_MODES.some((mode) => mode.id === saved.combine)) {
      filters.combine = saved.combine;
    }
    for (const facet of FACETS) {
      if (Array.isArray(saved[facet.key])) filters[facet.key] = new Set(saved[facet.key]);
    }
    if (Array.isArray(saved.usecase)) filters.usecase = new Set(saved.usecase);
  } catch (failure) {
    // Private windows, cleared site data, storage disabled: not an error.
  }
}

function saveFilters() {
  try {
    localStorage.setItem("monitor.filters", JSON.stringify({
      show: filters.show,
      combine: filters.combine,
      usecase: [...filters.usecase],
      ...Object.fromEntries(FACETS.map((f) => [f.key, [...filters[f.key]]])),
    }));
  } catch (failure) {
    // See restoreFilters.
  }
}

function hasValue(row) {
  return !Number.isNaN(parseFloat(row.estimate));
}

function applyFilters(rows) {
  let kept = (rows || []).filter((row) =>
    FACETS.every((facet) =>
      !filters[facet.key].size || filters[facet.key].has(row[facet.key])));

  if (filters.show === "results") {
    // Rows written before value_kind existed carry none, and a row with no
    // kind is a result: the alternative hides data because a run is old.
    kept = kept.filter((row) => (row.value_kind || "result") === "result");
  }
  if (filters.show !== "all") {
    // A reported value that no preset measured is a gap, not a comparison.
    // Dropping the whole key rather than the empty cells keeps the surviving
    // row readable: a metric is only absent when it is absent everywhere.
    const measured = new Set();
    for (const row of kept) {
      if (hasValue(row)) measured.add(`${row.usecase}\u0000${row.metric}.${row.reported_value}`);
    }
    kept = kept.filter((row) =>
      measured.has(`${row.usecase}\u0000${row.metric}.${row.reported_value}`));
  }
  return kept;
}

function picker(facet, rows) {
  const values = [...new Set(rows.map((row) => row[facet.key]).filter(Boolean))].sort();
  const chosen = filters[facet.key];
  const count = chosen.size ? ` (${chosen.size})` : "";
  return el("details", { class: "picker" }, [
    el("summary", {}, `${facet.label}${count}`),
    el("div", { class: "options" }, values.map((value) =>
      el("label", {}, [
        el("input", {
          type: "checkbox",
          checked: chosen.has(value) ? "checked" : null,
          onchange: (event) => {
            if (event.target.checked) chosen.add(value);
            else chosen.delete(value);
            saveFilters();
            renderSummary({ keepOpen: facet.key });
          },
        }),
        value,
      ]))),
  ]);
}

let catalogue = {};

function usecasePicker() {
  const values = Object.keys(catalogue).sort();
  const chosen = filters.usecase;
  const selected = values.filter((value) => chosen.has(value));
  const count = selected.length || values.length;

  const options = values.map((value) =>
    el("label", {}, [
      el("input", {
        type: "checkbox",
        checked: chosen.has(value) ? "checked" : null,
        onchange: (event) => {
          if (event.target.checked) chosen.add(value);
          else chosen.delete(value);
          saveFilters();
          recombine({ keepOpen: "usecase" });
        },
      }),
      value,
    ]));
  options.push(el("button", {
    type: "button",
    class: "link",
    onclick: () => {
      chosen.clear();
      saveFilters();
      recombine({ keepOpen: "usecase" });
    },
  }, "all"));

  return el("details", { class: "picker usecase-picker" }, [
    el("summary", {}, `usecases  ${count} of ${values.length}`),
    el("div", { class: "options" }, options),
  ]);
}

function combinedRunsNote() {
  const info = combineState.agreement;
  if (!info || (combineState.runs || []).length < 2) return null;
  const where = `From ${(combineState.runs || []).length} runs.`;
  const clashing = [
    ...new Set((combineState.rows || []).flatMap((row) => row.clashes || [])),
  ];
  if (clashing.length) {
    return el("p", { class: "error" },
      `${clashing.join(", ")} measured by more than one run - pick which, ` +
      "or the number depends on which was read last.");
  }
  if (info.presets_agree) {
    return el("p", { class: "note" },
      `${where} The presets mean the same thing in each.`);
  }
  // Usecases and protocol are expected to differ - that is what averaging
  // over usecases is for. A preset defined differently in two runs is not
  // one preset, and a column headed with its name would compare two things.
  return el("p", { class: "error" },
    `${where} ${info.detail} - a column is not one condition.`);
}

function combineBar(rows) {
  const modes = el("div", { class: "modes" }, COMBINE_MODES.map((mode) =>
    el("label", { title: mode.hint }, [
      el("input", {
        type: "radio",
        name: "combine",
        checked: filters.combine === mode.id ? "checked" : null,
        onchange: () => {
          filters.combine = mode.id;
          saveFilters();
          recombine();
        },
      }),
      mode.label,
    ])));
  return el("div", { class: "filters" }, [
    usecasePicker(),
    el("span", { class: "filters-label" }, "combine:"),
    modes,
  ]);
}

function filterBar(rows) {
  const modes = el("div", { class: "modes" }, SHOW_MODES.map((mode) =>
    el("label", { title: mode.hint }, [
      el("input", {
        type: "radio",
        name: "show",
        checked: filters.show === mode.id ? "checked" : null,
        onchange: () => {
          filters.show = mode.id;
          saveFilters();
          renderSummary();
        },
      }),
      mode.label,
    ])));

  const reset = el("button", {
    type: "button",
    class: "link",
    onclick: () => {
      filters.show = "results";
      for (const facet of FACETS) filters[facet.key].clear();
      saveFilters();
      renderSummary();
    },
  }, "reset");

  return el("div", { class: "filters" }, [
    el("span", { class: "filters-label" }, "show:"),
    modes,
    ...FACETS.map((facet) => picker(facet, rows)),
    reset,
  ]);
}

const combineState = { key: "", rows: null, usecases: [] };

async function refreshCombined(usecases) {
  const key = usecases.join(",");
  if (combineState.key === key && combineState.rows) return;
  const result = await getJSON("/api/combined?" + new URLSearchParams({
    usecases: usecases.join(","),
  }));
  combineState.key = key;
  combineState.rows = result.rows;
  combineState.usecases = result.usecases;
  combineState.runs = result.runs || [];
  combineState.agreement = result.agreement || null;
  combineState.source = result.source_rows || [];
}

async function recombine(options = {}) {
  const own = (snapshot && snapshot.results && snapshot.results.summary) || [];
  try {
    await refreshCombined(selectedUsecases());
  } catch (failure) {
    combineState.rows = null;
    $("summary").replaceChildren(
      el("p", { class: "error" }, failure.message));
    return;
  }
  renderSummary(options);
}

function selectedUsecases() {
  const known = Object.keys(catalogue);
  const chosen = [...filters.usecase].filter((one) => known.includes(one));
  return chosen.length ? chosen.sort() : known.sort();
}

function renderSummary(options = {}) {
  const own = (snapshot && snapshot.results && snapshot.results.summary) || [];
  const all = own;
  const usecases = selectedUsecases();
  const chosen = all.filter((row) => usecases.includes(row.usecase));

  // Combining first, filtering second: the filters narrow which rows are
  // read, and the combine mode decides what a row is. Doing it the other
  // way round would average whatever the filter happened to leave.
  //
  // All three shapes come from the same selection. Only the averaged one
  // uses the combined rows; the other two transpose the sources.
  const sources = combineState.source && combineState.source.length
    ? combineState.source
    : chosen;
  const axis = filters.combine === "by_usecase" ? "usecase" : "ablation";
  const combined = filters.combine === "per_usecase"
    ? (combineState.rows || [])
    : sources;
  const shown = applyFilters(combined);

  const combineRow = combineBar(all);
  const bar = filterBar(combined);
  const counted = el("p", { class: "note counted" },
    filters.combine === "per_usecase"
      ? `${shown.length} rows, averaged over ${usecases.length} usecase` +
        `${usecases.length === 1 ? "" : "s"}, each weighing one`
      : `${shown.length} rows over ${usecases.length} usecase` +
        `${usecases.length === 1 ? "" : "s"}`);

  // combinedRunsNote is null when there is nothing to say, and
  // replaceChildren would print that as the text "null".
  $("summary").replaceChildren(...[
    combineRow, combinedRunsNote(), bar, counted,
    ...comparisonTables(shown, axis),
  ].filter(Boolean));
  // Fading needs the laid-out width of each key, so it follows the insert.
  setKeyWidth(metricView.keyWidth);

  if (options.keepOpen === "usecase") {
    const menu = combineRow.querySelector("details.picker");
    if (menu) menu.open = true;
  } else if (options.keepOpen) {
    // Changing one checkbox re-renders the bar, which would otherwise shut
    // the menu after every single click.
    const index = FACETS.findIndex((facet) => facet.key === options.keepOpen);
    const menus = bar.querySelectorAll("details.picker");
    if (menus[index]) menus[index].open = true;
  }
}

// A preset reads as a column, a metric as a row. The experiment asks one
// question - what changes when a source is removed - and that question is
// answered by reading across, which a flat list of (preset, metric, value)
// rows makes a person do with their finger.
const CATEGORY_TITLES = {
  analysis: "Analysis metrics",
  suggestions: "Suggestions metrics",
};

function findsSomething(row) {
  const low = parseFloat(row.paired_delta_ci_low);
  const high = parseFloat(row.paired_delta_ci_high);
  return !Number.isNaN(low) && !Number.isNaN(high) &&
    ((low > 0 && high > 0) || (low < 0 && high < 0));
}

function comparisonTables(rows, axis = "ablation") {
  if (!rows || !rows.length) {
    return [el("p", { class: "empty" }, "no summary.csv yet - run cli.report")];
  }

  const baseline = rows.find((row) => row.ablation === "base")
    ? "base" : rows[0].ablation;
  const byPreset = axis === "ablation";
  // Whichever axis is not in the columns groups the tables.
  const group = byPreset ? "usecase" : "ablation";

  const presets = [...new Set(rows.map((row) => row.ablation))]
    .sort((a, b) => (a === baseline ? -1 : b === baseline ? 1 : a < b ? -1 : 1));
  const usecases = [...new Set(rows.map((row) => row.usecase))].sort();
  const columns = byPreset ? presets : usecases;
  const groups = byPreset ? usecases : presets;

  const out = [];
  for (const heading of groups) {
    if (groups.length > 1 || !byPreset) out.push(el("h3", {}, heading || "all"));
    for (const category of ["analysis", "suggestions"]) {
      const mine = rows.filter((row) =>
        row[group] === heading && row.category === category);
      if (!mine.length) continue;

      // One row per reported value, in the order the metrics registered
      // them, so a metric's values stay together.
      const keys = [];
      const cells = new Map();
      const named = new Map();
      const families = new Map();
      for (const row of mine) {
        const key = `${row.metric}.${row.reported_value}`;
        if (!cells.has(key)) { keys.push(key); cells.set(key, {}); }
        cells.get(key)[byPreset ? row.ablation : row.usecase] = row;
        if (row.value_name) named.set(key, row.value_name);
        if (row.metric_name) families.set(row.metric, row.metric_name);
      }

      out.push(el("h3", {}, CATEGORY_TITLES[category] || category));
      out.push(metricTable({
        keys,
        cells,
        named,
        families,
        columns,
        baseline,
        byPreset,
      }));
    }
  }
  return out;
}

function metricValue(row, column, baseline, byPreset) {
  if (!row) return "-";
  const shown = fixed(row.estimate);
  if (row.per_usecase) {
    // A combined cell carries the usecases it was made of, so
    // the number can never be read without seeing whether the
    // payloads agreed.
    const parts = Object.entries(row.per_usecase)
      .map(([usecase, value]) => `${usecase}: ${fixed(value)}`);
    return el("span", {
      class: parts.length ? "combined-cell" : "",
      title: parts.length
        ? `k=${row.k}\n${parts.join("\n")}`
        : "no usecase measured this",
    }, shown);
  }
  if ((byPreset && column === baseline) || !findsSomething(row)) {
    return shown;
  }
  // Marked where the interval of the difference from the
  // baseline stays clear of zero - the point estimate alone
  // says nothing about whether the presets differ.
  return el("b", {
    class: "finding-cell",
    title: `vs ${baseline}: ${fixed(row.paired_delta)} ` +
      `(${interval(row.paired_delta_ci_low,
                   row.paired_delta_ci_high)}, ` +
      `n=${row.paired_n})`,
  }, shown);
}

// -- metric table -------------------------------------------------------

// How the viewer left the metric tables: ablations folded or not, and how
// wide the key column was dragged. A per-viewer convenience, like the
// filters.
const KEY_WIDTH_DEFAULT = 90;
const metricView = { ablationsOpen: false, keyWidth: KEY_WIDTH_DEFAULT };

function restoreMetricView() {
  try {
    const saved = JSON.parse(localStorage.getItem("monitor.metricView") || "{}");
    if (typeof saved.ablationsOpen === "boolean") {
      metricView.ablationsOpen = saved.ablationsOpen;
    }
    if (Number.isFinite(saved.keyWidth)) metricView.keyWidth = saved.keyWidth;
  } catch (failure) {
    // See restoreFilters.
  }
}

function saveMetricView() {
  try {
    localStorage.setItem("monitor.metricView", JSON.stringify(metricView));
  } catch (failure) {
    // See restoreFilters.
  }
}

// What a folded set of ablations still says: how many of them differ from
// the baseline, and in which direction.
function ablationDigest(rowCells, ablations) {
  const differing = ablations.filter((column) =>
    rowCells[column] && findsSomething(rowCells[column]));
  if (!differing.length) {
    return el("span", { class: "digest", title: "no ablation differs from the baseline" }, "·");
  }
  const up = differing.filter((column) =>
    parseFloat(rowCells[column].paired_delta_ci_low) > 0).length;
  const down = differing.length - up;
  return el("span", { class: "digest", title: `differ: ${differing.join(", ")}` }, [
    up ? el("span", { class: "up" }, `▲${up}`) : null,
    up && down ? " " : null,
    down ? el("span", { class: "down" }, `▼${down}`) : null,
  ]);
}

// A summary written before value_name existed, and every supporting
// quantity, has no short name: its reported value, spelled out, reads
// better than a dash.
function spelledOut(key) {
  const words = key.split(".")[1].replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

function metricTable({ keys, cells, named, families, columns, baseline, byPreset }) {
  // Only presets fold: the baseline stays, the ablations hide behind one
  // column. Usecases in the columns are not variations of one of them.
  const foldable = byPreset && columns.includes(baseline) && columns.length > 1;
  const ablations = foldable ? columns.filter((column) => column !== baseline) : [];
  const open = !foldable || metricView.ablationsOpen;
  const leading = foldable ? [baseline] : columns;
  const trailing = foldable && open ? ablations : [];
  const width = 3 + leading.length + (foldable ? 1 : 0) + trailing.length;

  const handle = el("button", {
    type: "button",
    class: "key-resize",
    "aria-label": "key column width: drag, or use the arrow keys",
    title: "drag to widen; double-click to fit the keys",
  });

  const toggle = foldable ? el("button", {
    type: "button",
    class: "ablation-toggle",
    "aria-expanded": String(open),
    title: open ? "hide the ablations" : "show the ablations",
    onclick: () => {
      metricView.ablationsOpen = !metricView.ablationsOpen;
      saveMetricView();
      renderSummary();
    },
  }, open ? "◂" : `+${ablations.length} ablations ▸`) : null;

  const label = (column) =>
    byPreset && column === baseline ? `${column} (baseline)` : column;
  const head = el("tr", {}, [
    el("th", {}, [el("span", { class: "key-head" }, "key"), handle]),
    el("th", {}, "family"),
    el("th", {}, "metric"),
    ...leading.map((column) => el("th", { class: "num" }, label(column))),
    foldable ? el("th", { class: "fold" }, toggle) : null,
    ...trailing.map((column) => el("th", { class: "num" }, label(column))),
  ]);

  const row = (key, index, shown) => {
    const name = named.get(key) || spelledOut(key);
    const metric = key.split(".")[0];
    const family = families.get(metric) || "";
    // The family - the spreadsheet's name for the whole metric - is said
    // once, on the first of its rows; repeated on each it is noise.
    const previous = index > 0 ? shown[index - 1].split(".")[0] : null;
    const values = cells.get(key);
    return el("tr", { class: `metric-row reference-${metricHelp.referenceOf(key)}` }, [
      el("td", { title: key }, el("code", { class: "key-clip" }, key)),
      el("td", { class: "metric-family" }, previous === metric ? "" : family),
      el("td", {}, metricHelp.has(key)
        ? el("button", {
            type: "button",
            class: "metric-trigger",
            "data-metric": key,
            "data-family": family,
            "aria-describedby": "metric-popup",
          }, name)
        : name),
      ...leading.map((column) => el("td", { class: "num" },
        metricValue(values[column], column, baseline, byPreset))),
      foldable ? el("td", { class: "fold" }, open ? null : ablationDigest(values, ablations)) : null,
      ...trailing.map((column) => el("td", { class: "num" },
        metricValue(values[column], column, baseline, byPreset))),
    ]);
  };

  // Bands only where a reference tells rows apart; a table of judge
  // metrics has none to show.
  const body = [];
  if (keys.some((key) => metricHelp.referenceOf(key) !== "none")) {
    for (const group of metricHelp.groups) {
      const mine = keys.filter((key) => metricHelp.referenceOf(key) === group.id);
      if (!mine.length) continue;
      body.push(el("tr", { class: `reference-band reference-${group.id}` },
        el("td", { colspan: width }, group.title)));
      body.push(...mine.map(row));
    }
  } else {
    body.push(...keys.map(row));
  }

  const node = el("table", { class: "metric-table" }, [
    el("thead", {}, head), el("tbody", {}, body),
  ]);
  wireKeyResize(node, handle);
  return el("div", { class: "metric-scroll" }, node);
}

// The key column is clipped to one width shared by every metric table, and
// the end of a long key fades out under the edge rather than stopping on a
// cut letter.
function setKeyWidth(width) {
  metricView.keyWidth = Math.round(Math.max(48, Math.min(640, width)));
  $("summary").style.setProperty("--key-width", `${metricView.keyWidth}px`);
  for (const clip of $("summary").querySelectorAll(".key-clip")) {
    clip.classList.toggle("overflows", clip.scrollWidth > clip.clientWidth + 1);
  }
}

function fullKeyWidth() {
  return Math.max(...[...$("summary").querySelectorAll(".key-clip")]
    .map((clip) => clip.scrollWidth));
}

function wireKeyResize(node, handle) {
  let startX = 0;
  let startWidth = 0;
  handle.addEventListener("pointerdown", (event) => {
    event.preventDefault();
    startX = event.clientX;
    startWidth = metricView.keyWidth;
    handle.setPointerCapture(event.pointerId);
    node.classList.add("resizing");
    metricHelp.hide(true);
  });
  handle.addEventListener("pointermove", (event) => {
    if (!handle.hasPointerCapture(event.pointerId)) return;
    setKeyWidth(startWidth + event.clientX - startX);
  });
  const stop = (event) => {
    if (handle.hasPointerCapture(event.pointerId)) {
      handle.releasePointerCapture(event.pointerId);
    }
    node.classList.remove("resizing");
    saveMetricView();
  };
  handle.addEventListener("pointerup", stop);
  handle.addEventListener("pointercancel", stop);
  handle.addEventListener("dblclick", () => {
    // Between the full length of the keys and the compact default.
    const full = fullKeyWidth();
    setKeyWidth(metricView.keyWidth >= full ? KEY_WIDTH_DEFAULT : full);
    saveMetricView();
  });
  handle.addEventListener("keydown", (event) => {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    setKeyWidth(metricView.keyWidth + (event.key === "ArrowRight" ? 20 : -20));
    saveMetricView();
  });
}

function fixed(value) {
  const number = parseFloat(value);
  return Number.isNaN(number) ? "-" : number.toFixed(3);
}

function interval(low, high) {
  const a = parseFloat(low), b = parseFloat(high);
  return Number.isNaN(a) || Number.isNaN(b) ? "-" : `${a.toFixed(3)} .. ${b.toFixed(3)}`;
}

// -- chrome -------------------------------------------------------------

function dialog(title, body) {
  $("dialog-title").textContent = title;
  $("dialog-body").replaceChildren(body);
  $("overlay").hidden = false;
}

// Which tab is open, and on Results which page, lives in the address: a
// reload, or a link sent to someone, lands where it was - #results/diagrams.
function showTab(name) {
  document.querySelectorAll(".tab").forEach((one) =>
    one.classList.toggle("is-active", one.dataset.tab === name));
  document.querySelectorAll(".panel").forEach((one) =>
    one.classList.toggle("is-active", one.id === `panel-${name}`));
  if (diagramsVisible()) diagrams.open(currentRun());
}

function showSubtab(name) {
  document.querySelectorAll(".subtab").forEach((one) =>
    one.classList.toggle("is-active", one.dataset.subtab === name));
  document.querySelectorAll(".subpanel").forEach((one) =>
    one.classList.toggle("is-active", one.id === `subpanel-${name}`));
  if (diagramsVisible()) diagrams.open(currentRun());
}

// Plotly measures its container when it draws, so the diagrams are drawn
// only while they can be seen.
function diagramsVisible() {
  return $("panel-results").classList.contains("is-active") &&
    $("subpanel-diagrams").classList.contains("is-active");
}

function writeAddress() {
  const tab = document.querySelector(".tab.is-active").dataset.tab;
  const page = document.querySelector(".subtab.is-active").dataset.subtab;
  const run = currentRun();
  history.replaceState(
    null,
    "",
    (run ? `?run=${encodeURIComponent(run)}` : location.pathname) +
      (tab === "results" ? `#results/${page}` : `#${tab}`),
  );
}

// The run named in the address, which the run menu opens on until someone
// picks another.
function addressedRun() {
  return new URLSearchParams(location.search).get("run") || "";
}

function readAddress() {
  const [tab, page] = location.hash.slice(1).split("/");
  if ([...document.querySelectorAll(".subtab")].some((one) => one.dataset.subtab === page)) {
    showSubtab(page);
  }
  if ([...document.querySelectorAll(".tab")].some((one) => one.dataset.tab === tab)) {
    showTab(tab);
  }
}

document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    showTab(tab.dataset.tab);
    writeAddress();
  });
});
document.querySelectorAll(".subtab").forEach((subtab) => {
  subtab.addEventListener("click", () => {
    showSubtab(subtab.dataset.subtab);
    writeAddress();
  });
});
window.addEventListener("hashchange", readAddress);

$("compare").addEventListener("click", compare);
$("update").addEventListener("click", update);
$("run-select").addEventListener("change", () => {
  writeAddress();
  update();
});
$("colour-by-shard").addEventListener("change", (event) => {
  colourByShard = event.target.checked;
  if (snapshot) renderShards();
});
$("dialog-close").addEventListener("click", () => { $("overlay").hidden = true; });
$("overlay").addEventListener("click", (event) => {
  if (event.target === $("overlay")) $("overlay").hidden = true;
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") $("overlay").hidden = true;
  if (event.key === "r" && !event.metaKey && !event.ctrlKey) update();
});

// One filter menu open at a time: a click anywhere outside an open menu,
// another menu's button included, closes it. A click inside, on one of its
// checkboxes, leaves it open.
function closeMenusOutside(target) {
  for (const menu of document.querySelectorAll("details.picker[open]")) {
    if (!menu.contains(target)) menu.open = false;
  }
}
document.addEventListener("click", (event) => closeMenusOutside(event.target));
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") closeMenusOutside(null);
});

restoreFilters();
restoreMetricView();
readAddress();
update();
