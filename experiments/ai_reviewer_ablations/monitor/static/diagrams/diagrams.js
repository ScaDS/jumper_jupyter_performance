"use strict";

// The Diagrams page of Results: every verified program of the run, placed
// between the two human programs of its pair - the human slow submission and
// the fast one. One chart per metric, every usecase on each, so a problem is
// read against the others on one axis.
//
// Plotly is loaded the first time the page is opened rather than with the
// monitor: it is most of the bytes the page would otherwise ship, and the
// tables do not need it. Uses `$`, `el` and `table` from dom.js, `getJSON`
// from app.js - loaded after this file, and run by the time anything here
// is called - and `diagramExport` from export/export.js.
//
// The same code draws a page exported as HTML, on the data the page
// carries: see `openEmbedded`.

const diagrams = (() => {
  const PLOTLY_SOURCE = "/static/vendor/plotly/plotly.min.js";
  const BASELINE = "base";

  // A download arrow over a bar, for the mode bar's SVG button; Plotly
  // ships no icon for it.
  const SVG_ICON = {
    width: 1000,
    height: 1000,
    path: "M450 100h100v430h140l-190 210-190-210h140z M150 800h700v100h-700z",
  };

  // Roles, not series: the two references and the suggestions are three
  // kinds of program. The first three slots of the validated categorical
  // palette, which stay apart in every pair for every colour-vision type.
  // The charts are light whatever the page's theme, so an exported image
  // looks the same as the one on screen.
  const COLOURS = {
    suggestion: "#2a78d6",
    slow: "#eb6834",
    fast: "#1baf7a",
    wrong: "#8f8e89",
    corridor: "rgba(27, 175, 122, 0.08)",
    // The dataset's distribution: the corridor's hue, denser, since it is
    // the same humans, counted.
    density: "rgba(27, 175, 122, 0.16)",
    densityEdge: "rgba(27, 175, 122, 0.55)",
    separator: "#e2e2de",
    grid: "#ececea",
    axis: "#c9c9c4",
    ink: "#1b1d21",
    muted: "#6b7078",
    surface: "#ffffff",
  };
  // Points the wave's outline is drawn through, from the slowest to the
  // fastest submission.
  const DENSITY_STEPS = 120;
  // The narrowest kernel, in decades: a dataset whose submissions all
  // measured the same is drawn as a thin lens rather than divided by zero.
  const MIN_BANDWIDTH = 0.01;

  const FONT = 'ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif';
  const HEIGHT = 560;
  const MARGIN = { left: 76, right: 24, top: 118, bottom: 70 };
  const MARGIN_BOTTOM_PRESETS = 124;
  const MARGIN_BOTTOM_REPETITIONS = 150;
  // A distribution chart grows with its rows, within min and max - but
  // never so little that a row's name, 12 px high, meets the next one's.
  const RIDGE_HEIGHT = { min: 360, max: 1400, perUnit: 95, leastPerUnit: 26 };
  // Between the legend and the names of the lines above the first row.
  const RIDGE_LEGEND_GAP = 26;
  // Between the repetition columns of one preset and those of the next.
  const PRESET_GAP = 0.6;

  const VARIANTS = [
    {
      id: "all",
      label: "all",
      hint: "every suggestion that ran; a wrong answer is drawn hollow",
    },
    {
      id: "best",
      label: "best per generation",
      hint: "each generation's best correct suggestion by the chart's own " +
        "metric - the option a user would pick",
    },
  ];
  const COLUMNS = [
    {
      id: "preset",
      label: "per preset",
      hint: "a column per chosen preset inside each usecase",
    },
    {
      id: "pooled",
      label: "pooled",
      hint: "one column per usecase, the chosen presets together",
    },
    {
      id: "repetition",
      label: "per preset × repetition",
      hint: "a column per repetition inside each chosen preset - one " +
        "repetition is one review, so a whole response that failed is " +
        "an empty column",
    },
  ];

  const view = {
    variant: "all",
    columns: "preset",
    wrong: true,
    presets: [BASELINE],
    // Charts left out of an export, by metric: one added later is in.
    notExported: [],
  };
  const state = {
    run: "",
    data: null,
    stale: true,
    plotly: null,
    ticket: 0,
    embedded: false,
  };

  // -- view -------------------------------------------------------------

  function restoreView() {
    // A per-viewer convenience, like the table filters: it lives in the
    // browser, and a browser that refuses to store it starts from the
    // default.
    try {
      const saved = JSON.parse(localStorage.getItem("monitor.diagrams") || "{}");
      if (VARIANTS.some((variant) => variant.id === saved.variant)) {
        view.variant = saved.variant;
      }
      if (COLUMNS.some((column) => column.id === saved.columns)) {
        view.columns = saved.columns;
      }
      if (typeof saved.wrong === "boolean") view.wrong = saved.wrong;
      if (Array.isArray(saved.presets)) view.presets = saved.presets.map(String);
      if (Array.isArray(saved.notExported)) {
        view.notExported = saved.notExported.map(String);
      }
    } catch (failure) {
      // Private windows, cleared site data, storage disabled: not an error.
    }
  }

  function saveView() {
    // An exported page starts from the view it was exported with; the
    // monitor's storage is not its own.
    if (state.embedded) return;
    try {
      localStorage.setItem("monitor.diagrams", JSON.stringify(view));
    } catch (failure) {
      // See restoreView.
    }
  }

  // The presets on the charts, in the suite's order. A choice saved on
  // another run may name none of this run's presets; the baseline then
  // stands in, so the page never opens on empty charts.
  function chosenPresets(data) {
    const chosen = data.presets.filter((preset) => view.presets.includes(preset));
    if (chosen.length) return chosen;
    return data.presets.includes(BASELINE) ? [BASELINE] : data.presets.slice(0, 1);
  }

  // -- loading ----------------------------------------------------------

  function loadPlotly() {
    if (!state.plotly) {
      state.plotly = new Promise((resolve, reject) => {
        if (window.Plotly) {
          resolve(window.Plotly);
          return;
        }
        const script = document.createElement("script");
        script.src = PLOTLY_SOURCE;
        script.onload = () => resolve(window.Plotly);
        script.onerror = () => {
          state.plotly = null;
          reject(new Error(`could not load ${PLOTLY_SOURCE}`));
        };
        document.head.append(script);
      });
    }
    return state.plotly;
  }

  // Draws the run's diagrams, reading them first unless they are already
  // held and nothing has marked them stale since.
  async function open(run) {
    if (!run) return;
    if (state.data && state.run === run && !state.stale) {
      draw();
      return;
    }
    // Two quick changes of run must not let the older answer, arriving
    // last, paint over the newer one.
    const ticket = ++state.ticket;
    $("diagrams").replaceChildren(
      el("p", { class: "empty" }, "reading the verification..."));
    try {
      const [data] = await Promise.all([
        getJSON(`/api/diagrams?run=${encodeURIComponent(run)}`),
        loadPlotly(),
      ]);
      if (ticket !== state.ticket) return;
      state.run = run;
      state.data = data;
      state.stale = false;
      draw();
    } catch (failure) {
      if (ticket !== state.ticket) return;
      // The page is read from disk on every request, the server's routes
      // only when it starts: a server started before Diagrams existed
      // serves this page and refuses its data.
      const message = failure.message.includes("no route /api/diagrams")
        ? `${failure.message} - the monitor process is older than this page; ` +
          "restart python -m monitor"
        : failure.message;
      $("diagrams").replaceChildren(el("p", { class: "error" }, message));
    }
  }

  function invalidate() {
    state.stale = true;
  }

  // A page exported as HTML: the data, the view and Plotly came with it,
  // and nothing is fetched.
  function openEmbedded(bundle) {
    state.embedded = true;
    Object.assign(view, bundle.view);
    state.run = bundle.data.run;
    state.data = bundle.data;
    state.stale = false;
    state.plotly = Promise.resolve(window.Plotly);
    draw();
  }

  // -- page -------------------------------------------------------------

  function draw(options = {}) {
    const data = state.data;
    const verified = data.usecases.filter((usecase) => usecase.verified);
    const unverified = data.usecases.filter((usecase) => !usecase.verified);
    if (!verified.length) {
      $("diagrams").replaceChildren(el("p", { class: "empty" },
        "no verification in this run yet - run cli.verify"));
      return;
    }

    const bar = toolbar(data);
    const cards = data.metrics.map((metric) => chartCard(metric, data));
    $("diagrams").replaceChildren(...[
      bar,
      unverified.length
        ? el("p", { class: "note" },
            `Not verified yet, so not drawn: ${unverified.map((one) => one.id).join(", ")}.`)
        : null,
      pairsTable(data, verified),
      ...cards.map((card) => card.node),
    ].filter(Boolean));

    for (const card of cards) {
      const figure = figureOf(card.metric, data);
      Plotly.react(card.plot, figure.traces, figure.layout, figure.config);
    }
    reopen(bar, options.keepOpen);
  }

  // A menu stays open across the redraw its own checkbox caused.
  function reopen(bar, picker) {
    if (!picker) return;
    const menu = bar.querySelector(`details.picker[data-picker="${picker}"]`);
    if (menu) menu.open = true;
  }

  function toolbar(data) {
    const radios = (choices, key) => el("div", { class: "modes" }, choices.map((choice) =>
      el("label", { title: choice.hint }, [
        el("input", {
          type: "radio",
          name: `diagram-${key}`,
          checked: view[key] === choice.id ? "checked" : null,
          onchange: () => {
            view[key] = choice.id;
            saveView();
            draw();
          },
        }),
        choice.label,
      ])));

    return el("div", { class: "filters diagram-toolbar" }, [
      presetPicker(data),
      el("span", { class: "filters-label" }, "suggestions:"),
      radios(VARIANTS, "variant"),
      el("label", {
        class: "diagram-check",
        title: "draw suggestions that ran but answered wrongly, hollow",
      }, [
        el("input", {
          type: "checkbox",
          checked: view.wrong ? "checked" : null,
          disabled: view.variant === "best" ? "disabled" : null,
          onchange: (event) => {
            view.wrong = event.target.checked;
            saveView();
            draw();
          },
        }),
        "wrong answers",
      ]),
      el("span", { class: "filters-label" }, "columns:"),
      radios(COLUMNS, "columns"),
      exportBar(data),
    ]);
  }

  // What leaves the page, for the charts ticked under "charts": pictures,
  // a page of their own, or a notebook. An exported page cannot export a
  // page - the files it would be made of are on the monitor.
  function exportBar(data) {
    const status = el("span", { class: "diagram-export-status" });
    const none = !exportedMetrics(data).length;
    const button = (label, hint, action) => el("button", {
      type: "button",
      class: "link",
      title: hint,
      disabled: none ? "disabled" : null,
      onclick: () => runExport(status, action),
    }, label);
    return el("span", { class: "diagram-export" }, [
      chartPicker(data),
      el("span", { class: "filters-label" }, "export:"),
      button(
        "PNG",
        "one picture per chart, three times the screen size",
        () => exportImages(data, "png"),
      ),
      button(
        "SVG",
        "one vector picture per chart",
        () => exportImages(data, "svg"),
      ),
      state.embedded ? null : button(
        "HTML",
        "one file with the data and Plotly inside: the charts with every " +
          "control of this toolbar, offline, in any browser (about 5 MB)",
        () => exportPage(data),
      ),
      button(
        "notebook",
        "a Jupyter notebook with the charts in its cell outputs: " +
          "interactive in JupyterLab and VS Code, a picture on GitHub",
        () => exportNotebook(data),
      ),
      status,
    ]);
  }

  // One checkbox per chart: what the export buttons take.
  function chartPicker(data) {
    const chosen = exportedMetrics(data);
    const options = data.metrics.map((metric) =>
      el("label", {}, [
        el("input", {
          type: "checkbox",
          checked: chosen.includes(metric) ? "checked" : null,
          onchange: (event) => {
            const left = new Set(view.notExported);
            if (event.target.checked) left.delete(metric.id);
            else left.add(metric.id);
            view.notExported = [...left];
            saveView();
            redrawToolbar("charts");
          },
        }),
        metric.title,
      ]));
    const shortcut = (label, notExported) => el("button", {
      type: "button",
      class: "link",
      onclick: () => {
        view.notExported = notExported;
        saveView();
        redrawToolbar("charts");
      },
    }, label);
    options.push(el("span", { class: "picker-shortcuts" }, [
      shortcut("all", []),
      shortcut("none", data.metrics.map((metric) => metric.id)),
    ]));
    return el("details", { class: "picker", "data-picker": "charts" }, [
      el("summary", {}, `charts  ${chosen.length} of ${data.metrics.length}`),
      el("div", { class: "options" }, options),
    ]);
  }

  // The charts are not redrawn for a change of what is exported.
  function redrawToolbar(keepOpen) {
    const bar = toolbar(state.data);
    $("diagrams").querySelector(".diagram-toolbar").replaceWith(bar);
    reopen(bar, keepOpen);
  }

  function exportedMetrics(data) {
    return data.metrics.filter((metric) => !view.notExported.includes(metric.id));
  }

  // One checkbox per preset. The baseline alone is the default: the charts
  // answer "where does the reviewer land between the two humans" first,
  // and the ablations are what is switched on to see what moves.
  function presetPicker(data) {
    const chosen = chosenPresets(data);
    const options = data.presets.map((preset) =>
      el("label", {}, [
        el("input", {
          type: "checkbox",
          checked: chosen.includes(preset) ? "checked" : null,
          onchange: (event) => {
            const next = new Set(chosenPresets(data));
            if (event.target.checked) next.add(preset);
            else next.delete(preset);
            view.presets = data.presets.filter((one) => next.has(one));
            saveView();
            draw({ keepOpen: true });
          },
        }),
        preset === BASELINE ? `${preset} (baseline)` : preset,
      ]));
    const shortcut = (label, presets) => el("button", {
      type: "button",
      class: "link",
      onclick: () => {
        view.presets = presets;
        saveView();
        draw({ keepOpen: true });
      },
    }, label);
    options.push(el("span", { class: "picker-shortcuts" }, [
      shortcut("all", data.presets.slice()),
      shortcut("baseline only", [BASELINE]),
    ]));
    return el("details", { class: "picker", "data-picker": "presets" }, [
      el("summary", {}, `presets  ${chosen.length} of ${data.presets.length}`),
      el("div", { class: "options" }, options),
    ]);
  }

  // What every chart is drawn from, as numbers: the table view the charts
  // need, and the counts a point cloud cannot show - a suggestion that did
  // not run is on no chart at all.
  function pairsTable(data, verified) {
    const presets = chosenPresets(data);
    const rows = verified.map((usecase) => {
      const mine = data.suggestions.filter((one) =>
        one.usecase === usecase.id && presets.includes(one.ablation));
      const count = (verdict) => mine.filter((one) => one.verdict === verdict).length;
      const { slow, fast } = usecase.references;
      const dataset = (usecase.bounds || {}).dataset_time;
      return {
        cells: [
          { node: el("code", { title: usecase.title }, shortName(usecase.id)) },
          { value: `${duration(slow.time_s)} · ${megabytes(slow.peak_memory_bytes)}` },
          { value: `${duration(fast.time_s)} · ${megabytes(fast.peak_memory_bytes)}` },
          { value: times(fast.values.speedup) },
          { value: dataset ? duration(dataset.slow.time_s) : "-" },
          { value: dataset ? duration(dataset.fast.time_s) : "-" },
          { value: mine.length },
          { value: count("correct") },
          { value: count("wrong") },
          { value: count("failed") },
          { value: usecase.submissions },
        ],
      };
    });
    return el("details", { class: "diagram-pairs" }, [
      el("summary", {}, `pairs and counts, for ${presets.join(", ")}`),
      table(
        [
          { label: "usecase" },
          { label: "human slow", num: true },
          { label: "human fast", num: true },
          { label: "human speedup", num: true },
          { label: "slowest in dataset", num: true },
          { label: "fastest in dataset", num: true },
          { label: "suggestions", num: true },
          { label: "correct", num: true },
          { label: "wrong answer", num: true },
          { label: "did not run", num: true },
          { label: "CodeNet submissions", num: true },
        ],
        rows,
      ),
    ]);
  }

  function chartCard(metric, data) {
    const plot = el("div", { class: "diagram-plot", "data-metric": metric.id });
    // The chart carries its own title, so that an exported image says what
    // it is, and its own export buttons, in Plotly's mode bar.
    const node = el("article", { class: "diagram-card" }, [plot]);
    return { node, plot, metric };
  }

  // -- figure -----------------------------------------------------------

  // Where everything sits on the x axis: a group per usecase, and inside it
  // a slot per chosen preset, per preset and repetition, or one slot when
  // the presets are pooled. A slot's offset is its x inside the group.
  function geometryOf(data, options = {}) {
    const usecases = data.usecases.filter((usecase) => usecase.verified);
    const presets = chosenPresets(data);
    const mode = view.columns;
    const repetitions = mode === "repetition" ? repetitionsOf(data, presets) : [];
    const slots = [];
    if (mode === "pooled") {
      slots.push({ preset: null, repetition: null, offset: 0 });
    } else if (mode === "preset") {
      presets.forEach((preset, index) =>
        slots.push({ preset, repetition: null, offset: index }));
    } else {
      presets.forEach((preset, presetIndex) =>
        repetitions.forEach((repetition, index) => slots.push({
          preset,
          repetition,
          offset: presetIndex * (repetitions.length + PRESET_GAP) + index,
        })));
    }
    const width = slots[slots.length - 1].offset;
    const gap = options.gap ?? (mode === "pooled" ? 0.7 : 1.5);
    const groups = usecases.map((usecase, index) => {
      const start = index * (width + 1 + gap);
      return { usecase, start, end: start + width };
    });
    const byUsecase = new Map(groups.map((group) => [group.usecase.id, group]));
    const byKey = new Map(slots.map((slot) => [slotKey(slot.preset, slot.repetition), slot]));
    const position = (point) => {
      const group = byUsecase.get(point.usecase);
      const slot = byKey.get(slotKey(
        mode === "pooled" ? null : point.ablation,
        mode === "repetition" ? point.repetition ?? null : null,
      ));
      return group && slot ? group.start + slot.offset : null;
    };
    return { groups, slots, presets, repetitions, mode, gap, position };
  }

  // The repetitions the chosen presets were drawn in, whatever became of
  // them: a repetition whose every suggestion failed keeps its column, and
  // the column stays empty. A review without a record has no repetition
  // and comes last.
  function repetitionsOf(data, presets) {
    const found = new Set(data.suggestions
      .filter((one) => presets.includes(one.ablation))
      .map((one) => one.repetition ?? null));
    const repetitions = [...found].sort((left, right) =>
      (left === null) - (right === null) || left - right);
    return repetitions.length ? repetitions : [null];
  }

  function slotKey(preset, repetition) {
    return JSON.stringify([preset, repetition]);
  }

  function repetitionName(repetition, compact) {
    const number = repetition === null ? "?" : String(repetition);
    return compact ? number : `r${number}`;
  }

  function pointsOf(metric, data, geometry) {
    const measured = data.suggestions.filter((one) =>
      one.verdict !== "failed" &&
      geometry.presets.includes(one.ablation) &&
      Number.isFinite(valueOf(one, metric)));
    if (view.variant === "all") {
      return view.wrong ? measured : measured.filter((one) => one.verdict === "correct");
    }
    // The grain the percentile metrics use: one review is one generation,
    // and only a correct suggestion can be the one a user would keep.
    const best = new Map();
    for (const one of measured) {
      if (one.verdict !== "correct") continue;
      const held = best.get(one.reviewer_run_id);
      if (!held || valueOf(one, metric) > valueOf(held, metric)) {
        best.set(one.reviewer_run_id, one);
      }
    }
    return [...best.values()];
  }

  // Spreads each slot's points evenly across it, ordered by where they sit
  // in the grid, so repetitions read left to right and the same data always
  // lands in the same place.
  function spread(points, data, geometry) {
    const slots = new Map();
    for (const point of points) {
      const x = geometry.position(point);
      if (x === null || x < 0) continue;
      if (!slots.has(x)) slots.set(x, []);
      slots.get(x).push(point);
    }
    const width = geometry.mode === "pooled" ? 0.8 : 0.64;
    const placed = new Map();
    for (const [x, members] of slots) {
      members.sort((left, right) => gridOrder(left, right, data));
      members.forEach((point, rank) => {
        placed.set(point, members.length === 1
          ? x
          : x + ((rank + 0.5) / members.length - 0.5) * width);
      });
    }
    return placed;
  }

  function gridOrder(left, right, data) {
    return (data.presets.indexOf(left.ablation) - data.presets.indexOf(right.ablation)) ||
      ((left.repetition ?? 0) - (right.repetition ?? 0)) ||
      ((left.generation ?? 0) - (right.generation ?? 0)) ||
      (Number(left.label) - Number(right.label));
  }

  function figureOf(metric, data) {
    if (metric.orientation === "horizontal") return ridgeFigure(metric, data);
    const geometry = geometryOf(data);
    const points = pointsOf(metric, data, geometry).filter((point) => {
      const x = geometry.position(point);
      return x !== null && x >= 0;
    });
    const placed = spread(points, data, geometry);
    const labels = directLabels(metric, data, geometry);
    // Over a distribution, the wave takes the band's place: the band says
    // where the humans' extremes are, the wave where the humans are.
    const background = metric.values
      ? densityTraces(metric, data, geometry, "centred")
      : [corridorTrace(metric, geometry)];
    const traces = [
      ...background,
      referenceTrace("slow", metric, data, geometry),
      referenceTrace("fast", metric, data, geometry),
      suggestionTrace("wrong", points, placed, metric),
      suggestionTrace("correct", points, placed, metric),
      labels.trace,
    ].filter(Boolean);
    return {
      traces,
      layout: layoutOf(metric, data, geometry, labels),
      config: configOf(metric, data),
    };
  }

  function configOf(metric, data) {
    return {
      responsive: true,
      displaylogo: false,
      // The camera saves a PNG at three times the screen size; the SVG
      // button beside it is the one format Plotly's camera does not offer.
      modeBarButtons: [
        [
          "toImage",
          {
            name: "Download plot as an svg",
            icon: SVG_ICON,
            click: (plot) => exportChart(plot, metric, data, "svg"),
          },
        ],
        ["zoom2d", "pan2d"],
        ["zoomIn2d", "zoomOut2d", "resetScale2d"],
      ],
      toImageButtonOptions: { format: "png", scale: 3, filename: fileName(metric, data) },
    };
  }

  // A chart drawn over a distribution shows another chart's values, and
  // names it in `values`.
  function valueKey(metric) {
    return metric.values || metric.id;
  }

  function valueOf(program, metric) {
    return program.values[valueKey(metric)];
  }

  // The two programs a chart is drawn between, for one usecase: the pair's
  // two humans, or the dataset's extremes - the metric names which.
  function boundsOf(usecase, metric) {
    return (usecase.bounds || {})[metric.bounds || "pair"] || null;
  }

  function boundValue(usecase, metric, kind) {
    const bounds = boundsOf(usecase, metric);
    return bounds ? valueOf(bounds[kind], metric) : null;
  }

  function boundWords(metric, data) {
    return data.bounds[metric.bounds || "pair"];
  }

  // The band between the two bounds of each usecase: for the pair, what a
  // suggestion has to land inside to be faster than the human slow
  // submission and no faster than a person managed.
  function corridorTrace(metric, geometry) {
    const x = [];
    const y = [];
    for (const group of geometry.groups) {
      const slow = boundValue(group.usecase, metric, "slow");
      const fast = boundValue(group.usecase, metric, "fast");
      if (!Number.isFinite(slow) || !Number.isFinite(fast)) continue;
      const left = group.start - 0.45;
      const right = group.end + 0.45;
      x.push(left, right, right, left, left, null);
      y.push(slow, slow, fast, fast, slow, null);
    }
    if (!x.length) return null;
    return {
      type: "scatter",
      mode: "lines",
      x,
      y,
      fill: "toself",
      fillcolor: COLOURS.corridor,
      line: { width: 0 },
      hoverinfo: "skip",
      showlegend: false,
    };
  }

  // The dataset's submissions as a wave over each usecase's group: the
  // wider it is at a value, the more of them run at that speed. A kernel
  // density over the logarithm of the value - the axis is logarithmic, and
  // a fixed kernel there treats ×2 and ×20 alike - with Silverman's
  // bandwidth, cut at the slowest and the fastest submission so that it
  // ends on the two lines. Every wave is as wide at its peak as its group:
  // the shape is compared, not the number of submissions, which the hover
  // gives. "centred" spreads it both ways from the group's middle, a
  // violin; "standing" raises it from the group's far edge, which a
  // chart on its side shows as the floor of the row.
  function densityTraces(metric, data, geometry, shape) {
    const worse = boundWords(metric, data).worse;
    const wave = { x: [], y: [], customdata: [] };
    const median = { x: [], y: [], customdata: [] };
    for (const group of geometry.groups) {
      const values = ((group.usecase.distributions || {})[valueKey(metric)] || [])
        .filter((value) => Number.isFinite(value) && value > 0);
      if (!values.length) continue;
      const outline = densityOf(values);
      const name = shortName(group.usecase.id);
      let along;
      let back;
      if (shape === "standing") {
        // The rows read top down, so a row's floor is its largest position.
        const floor = group.end + 0.45;
        const reach = 0.92 * (group.end - group.start + 0.9);
        along = outline.map((point) => [floor - point.width * reach, point]);
        back = outline.slice().reverse().map((point) => [floor, point]);
      } else {
        const centre = (group.start + group.end) / 2;
        const reach = (group.end - group.start) / 2 + 0.45;
        along = outline.map((point) => [centre + point.width * reach, point]);
        back = outline.slice().reverse()
          .map((point) => [centre - point.width * reach, point]);
      }
      for (const [position, point] of [...along, ...back, along[0]]) {
        wave.x.push(position);
        wave.y.push(point.value);
        wave.customdata.push([name, values.length, worseShare(values, point.value)]);
      }
      wave.x.push(null);
      wave.y.push(null);
      wave.customdata.push(null);
      const middle = values[Math.floor(values.length / 2)];
      median.x.push(group.start - 0.45, group.end + 0.45, null);
      median.y.push(middle, middle, null);
      median.customdata.push([name, values.length], [name, values.length], null);
    }
    if (!wave.x.length) return [];
    const valueHover = `%{y:${metric.hover_format}}${metric.suffix}`;
    return [
      {
        type: "scatter",
        mode: "lines",
        name: "accepted submissions, density",
        legendrank: 5,
        ...wave,
        fill: "toself",
        fillcolor: COLOURS.density,
        line: { color: COLOURS.densityEdge, width: 1 },
        hoveron: "points",
        hovertemplate:
          `<b>%{customdata[0]}</b><br>${valueHover}: ` +
          `%{customdata[2]:.0%} of %{customdata[1]} accepted submissions ${worse}` +
          "<extra></extra>",
      },
      {
        type: "scatter",
        mode: "lines",
        name: "median of accepted submissions",
        legendrank: 6,
        ...median,
        line: { color: COLOURS.muted, width: 1.5, dash: "dash" },
        hovertemplate:
          `<b>%{customdata[0]}</b><br>median of %{customdata[1]} accepted ` +
          `submissions: ${valueHover}<extra></extra>`,
      },
    ];
  }

  // The outline of one wave: values from the smallest to the largest, each
  // with its density as a share of the peak.
  function densityOf(values) {
    const logs = values.map(Math.log10);
    const count = logs.length;
    const mean = logs.reduce((sum, value) => sum + value, 0) / count;
    const spread = Math.sqrt(
      logs.reduce((sum, value) => sum + (value - mean) ** 2, 0) / Math.max(count - 1, 1));
    const sorted = logs.slice().sort((left, right) => left - right);
    const quartile = (share) => sorted[Math.floor(share * (count - 1))];
    const range = (quartile(0.75) - quartile(0.25)) / 1.34;
    const scale = Math.min(spread, range) || spread || range;
    const bandwidth = Math.max(0.9 * scale * count ** -0.2, MIN_BANDWIDTH);
    let low = sorted[0];
    let high = sorted[count - 1];
    if (high - low < 2 * bandwidth) {
      // Nothing to cut at: one value, or a few close ones. The lens is
      // drawn whole around them.
      low -= 2 * bandwidth;
      high += 2 * bandwidth;
    }
    const heights = [];
    for (let step = 0; step <= DENSITY_STEPS; step += 1) {
      const at = low + ((high - low) * step) / DENSITY_STEPS;
      let height = 0;
      for (const value of logs) height += Math.exp(-0.5 * ((at - value) / bandwidth) ** 2);
      heights.push({ at, height });
    }
    const peak = Math.max(...heights.map((one) => one.height)) || 1;
    return heights.map((one) => ({ value: 10 ** one.at, width: one.height / peak }));
  }

  // The share of the submissions worse than *value*: every chart is better
  // when higher, so those below it. Runtime % and Memory %, read off the
  // wave.
  function worseShare(sorted, value) {
    let low = 0;
    let high = sorted.length;
    while (low < high) {
      const middle = (low + high) >> 1;
      if (sorted[middle] < value) low = middle + 1;
      else high = middle;
    }
    return low / sorted.length;
  }

  // A bound is a boundary, not a point: a line across its usecase's group,
  // capped at both ends.
  function referenceTrace(kind, metric, data, geometry) {
    const name = boundWords(metric, data).names[kind];
    const x = [];
    const y = [];
    const customdata = [];
    for (const group of geometry.groups) {
      const bounds = boundsOf(group.usecase, metric);
      const reference = bounds && bounds[kind];
      const value = reference ? valueOf(reference, metric) : null;
      if (!Number.isFinite(value)) continue;
      const row = [
        shortName(group.usecase.id),
        duration(reference.time_s),
        megabytes(reference.peak_memory_bytes),
        reference.label ? `CodeNet ${escapeMarkup(reference.label)}<br>` : "",
      ];
      x.push(group.start - 0.45, group.end + 0.45, null);
      y.push(value, value, null);
      customdata.push(row, row, null);
    }
    return {
      type: "scatter",
      mode: "lines+markers",
      name,
      legendrank: kind === "slow" ? 1 : 2,
      x,
      y,
      customdata,
      connectgaps: false,
      line: { color: COLOURS[kind], width: 2.5 },
      marker: {
        symbol: "line-ns",
        size: 14,
        color: COLOURS[kind],
        line: { color: COLOURS[kind], width: 2.5 },
      },
      hovertemplate:
        `<b>%{customdata[0]}</b><br>${name}<br>%{customdata[3]}` +
        "%{customdata[1]} · %{customdata[2]}<br>" +
        `${metric.title}: <b>%{y:${metric.hover_format}}${metric.suffix}</b><extra></extra>`,
    };
  }

  function suggestionTrace(verdict, points, placed, metric) {
    const mine = points.filter((one) => one.verdict === verdict && placed.has(one));
    if (!mine.length) return null;
    const correct = verdict === "correct";
    const name = correct
      ? (view.variant === "best" ? "best correct suggestion of a generation" : "correct suggestion")
      : "wrong answer";
    return {
      type: "scatter",
      mode: "markers",
      name,
      legendrank: correct ? 3 : 4,
      x: mine.map((one) => placed.get(one)),
      y: mine.map((one) => valueOf(one, metric)),
      customdata: mine.map((one) => [
        shortName(one.usecase),
        one.ablation,
        one.repetition ?? "-",
        one.generation ?? "-",
        one.label,
        escapeMarkup(clip(one.title || "untitled", 80)),
        duration(one.time_s),
        megabytes(one.peak_memory_bytes),
        correct ? "correct" : "wrong answer",
      ]),
      marker: correct
        ? {
            color: COLOURS.suggestion,
            size: 9,
            opacity: 0.9,
            line: { color: COLOURS.surface, width: 1 },
          }
        : {
            symbol: "circle-open",
            color: COLOURS.wrong,
            size: 8,
            line: { width: 1.5 },
          },
      hovertemplate:
        "<b>%{customdata[0]}</b> · %{customdata[1]}<br>" +
        "repetition %{customdata[2]}, generation %{customdata[3]}, " +
        "suggestion %{customdata[4]}<br>" +
        "<i>%{customdata[5]}</i><br>" +
        "%{customdata[6]} · %{customdata[7]}<br>" +
        `${metric.title}: <b>%{y:${metric.hover_format}}${metric.suffix}</b>` +
        "<extra>%{customdata[8]}</extra>",
    };
  }

  // The two bounds named where they are drawn, in ink: the legend says the
  // same, but a line labelled where it is drawn is read without a trip to
  // the legend - and the aqua line needs it, being under 3:1 against the
  // surface. The last group's names stand in the right margin, sized to
  // them, so that no number of columns can push them off the chart. A group
  // whose two lines coincide is named beside it wherever it is, since the
  // line drawn last hides the other.
  function directLabels(metric, data, geometry) {
    const words = boundWords(metric, data).labels;
    const beside = [];
    const margin = [];
    geometry.groups.forEach((group, index) => {
      const slow = boundValue(group.usecase, metric, "slow");
      const fast = boundValue(group.usecase, metric, "fast");
      const last = index === geometry.groups.length - 1;
      const named = [];
      if (Number.isFinite(slow) && Number.isFinite(fast) && closeTo(slow, fast)) {
        named.push({ y: slow, text: `${words.slow} = ${words.fast}` });
      } else if (last) {
        if (Number.isFinite(slow)) named.push({ y: slow, text: words.slow });
        if (Number.isFinite(fast)) named.push({ y: fast, text: words.fast });
      }
      for (const label of named) {
        (last ? margin : beside).push({ x: group.end + 0.55, ...label });
      }
    });
    const trace = beside.length
      ? {
          type: "scatter",
          mode: "text",
          x: beside.map((label) => label.x),
          y: beside.map((label) => label.y),
          text: beside.map((label) => label.text),
          textposition: "middle right",
          textfont: { color: COLOURS.ink, size: 12 },
          cliponaxis: false,
          hoverinfo: "skip",
          showlegend: false,
        }
      : null;
    // An annotation on a log axis is placed by the logarithm of its value.
    const annotations = margin.map((label) => ({
      x: 1,
      xref: "paper",
      xanchor: "left",
      xshift: 6,
      y: metric.scale === "log" ? Math.log10(label.y) : label.y,
      yref: "y",
      text: escapeMarkup(label.text),
      showarrow: false,
      font: { color: COLOURS.ink, size: 12 },
    }));
    // About 7 px a character at 12 px, and the shift before them.
    const width = Math.max(0, ...margin.map((label) => label.text.length)) * 7 + 12;
    return { trace, annotations, width };
  }

  function layoutOf(metric, data, geometry, labels) {
    const byRepetition = geometry.mode === "repetition";
    const manyPresets = geometry.presets.length > 1;
    // The ticks name what the slots are, so the usecases are named above
    // their groups instead - unless each group is one slot.
    const named = byRepetition || (geometry.mode === "preset" && manyPresets);
    const bottom = byRepetition
      ? (manyPresets ? MARGIN_BOTTOM_REPETITIONS : MARGIN.bottom)
      : (named ? MARGIN_BOTTOM_PRESETS : MARGIN.bottom);
    const top = named ? MARGIN.top : MARGIN.top - 22;
    const plotHeight = HEIGHT - top - bottom;
    // Past a dozen columns a group, "r0" no longer fits its column and
    // the number alone does.
    const compact = byRepetition && geometry.slots.length > 12;
    const first = geometry.groups[0];
    const last = geometry.groups[geometry.groups.length - 1];
    // In x units, so that the more columns there are, the more of them the
    // margin takes.
    const span = last.end - first.start;
    const tickvals = [];
    const ticktext = [];
    for (const group of geometry.groups) {
      if (named) {
        for (const slot of geometry.slots) {
          tickvals.push(group.start + slot.offset);
          ticktext.push(byRepetition ? repetitionName(slot.repetition, compact) : slot.preset);
        }
      } else {
        tickvals.push((group.start + group.end) / 2);
        ticktext.push(shortName(group.usecase.id));
      }
    }
    const headers = named
      ? geometry.groups.map((group) => ({
          x: (group.start + group.end) / 2,
          y: 1,
          xref: "x",
          yref: "paper",
          yanchor: "bottom",
          yshift: 4,
          text: `<b>${shortName(group.usecase.id)}</b>`,
          showarrow: false,
          font: { size: 13, color: COLOURS.ink },
        }))
      : [];
    // With repetitions under the ticks, the presets are named below them,
    // slanted like the preset ticks of the per-preset view.
    const presetLabels = byRepetition && manyPresets
      ? geometry.groups.flatMap((group) => geometry.presets.map((preset) => {
          const own = geometry.slots.filter((slot) => slot.preset === preset);
          return {
            x: group.start + (own[0].offset + own[own.length - 1].offset) / 2,
            y: 0,
            xref: "x",
            yref: "paper",
            xanchor: "right",
            yanchor: "top",
            yshift: -24,
            textangle: -40,
            text: escapeMarkup(preset),
            showarrow: false,
            font: { size: 12, color: COLOURS.ink },
          };
        }))
      : [];
    // Between usecases the strongest line once there are lines inside a
    // group: a solid one between presets, a dotted one between the
    // repetitions of a preset, so the columns read as columns.
    const separators = geometry.groups.slice(1).map((group, index) => separator(
      (geometry.groups[index].end + group.start) / 2,
      byRepetition ? COLOURS.axis : COLOURS.separator,
    ));
    if (byRepetition) {
      for (const group of geometry.groups) {
        geometry.slots.slice(1).forEach((slot, index) => {
          const before = geometry.slots[index];
          const x = group.start + (before.offset + slot.offset) / 2;
          separators.push(separator(
            x,
            COLOURS.separator,
            before.preset === slot.preset ? "dot" : "solid",
          ));
        });
      }
    }
    const subtitle = `${data.run} · ${viewSummary(data)}`;

    return {
      height: HEIGHT,
      margin: { l: MARGIN.left, r: Math.max(MARGIN.right, labels.width), t: top, b: bottom },
      paper_bgcolor: COLOURS.surface,
      plot_bgcolor: COLOURS.surface,
      font: { family: FONT, size: 12, color: COLOURS.ink },
      title: {
        text: `<b>${metric.title}</b><br>` +
          `<span style="font-size:12px;color:${COLOURS.muted}">${escapeMarkup(subtitle)}</span>`,
        x: 0,
        xref: "paper",
        xanchor: "left",
        y: 1,
        yref: "container",
        yanchor: "top",
        pad: { t: 14 },
        font: { size: 15 },
      },
      legend: {
        orientation: "h",
        x: 0,
        xanchor: "left",
        y: 1 + (named ? 30 : 8) / plotHeight,
        yanchor: "bottom",
        font: { size: 12, color: COLOURS.ink },
      },
      hoverlabel: { bgcolor: COLOURS.surface, bordercolor: COLOURS.axis, font: { color: COLOURS.ink } },
      xaxis: {
        tickvals,
        ticktext,
        tickangle: geometry.mode === "preset" && manyPresets ? -40 : 0,
        tickfont: { size: compact ? 10 : 12 },
        range: [first.start - Math.max(0.8, span * 0.01), last.end + Math.max(0.8, span * 0.01)],
        showgrid: false,
        zeroline: false,
        linecolor: COLOURS.axis,
        ticks: "",
      },
      yaxis: {
        type: metric.scale,
        title: { text: metric.axis, font: { size: 12, color: COLOURS.muted } },
        range: metric.range || undefined,
        tickformat: metric.tick_format || undefined,
        dtick: metric.scale === "log" ? "D2" : undefined,
        ticksuffix: metric.tick_format ? undefined : metric.suffix,
        gridcolor: COLOURS.grid,
        zeroline: false,
        linecolor: COLOURS.axis,
        automargin: true,
      },
      annotations: [...headers, ...presetLabels, ...labels.annotations],
      shapes: separators,
    };
  }

  // -- distribution charts ----------------------------------------------

  // A distribution chart lies on its side: the value along x, and each
  // usecase a row whose wave stands on the row's floor. The rows read top
  // down in the order the other charts read left to right, and inside a row
  // the suggestions keep their columns, as lines. Built as a column chart
  // and turned, so that a point means the same on both.
  function ridgeFigure(metric, data) {
    const presets = chosenPresets(data);
    const several = view.columns === "repetition" ||
      (view.columns === "preset" && presets.length > 1);
    const geometry = geometryOf(data, { gap: several ? 1.0 : 0.6 });
    const points = pointsOf(metric, data, geometry).filter((point) => {
      const position = geometry.position(point);
      return position !== null && position >= 0;
    });
    const placed = spread(points, data, geometry);
    const traces = [
      ...densityTraces(metric, data, geometry, "standing"),
      referenceTrace("slow", metric, data, geometry),
      referenceTrace("fast", metric, data, geometry),
      suggestionTrace("wrong", points, placed, metric),
      suggestionTrace("correct", points, placed, metric),
    ].filter(Boolean).map(turned);
    return {
      traces,
      layout: ridgeLayoutOf(metric, data, geometry, several),
      config: configOf(metric, data),
    };
  }

  // A column chart's trace on its side: the value moves to x, and what
  // reads it there follows.
  function turned(trace) {
    const result = { ...trace, x: trace.y, y: trace.x };
    if (result.hovertemplate) {
      result.hovertemplate = result.hovertemplate.replaceAll("%{y", "%{x");
    }
    if (result.marker && result.marker.symbol === "line-ns") {
      result.marker = { ...result.marker, symbol: "line-ew" };
    }
    return result;
  }

  function ridgeLayoutOf(metric, data, geometry, several) {
    const byRepetition = geometry.mode === "repetition";
    const manyPresets = geometry.presets.length > 1;
    const first = geometry.groups[0];
    const last = geometry.groups[geometry.groups.length - 1];
    const units = last.end - first.start + 0.9;
    const plotHeight = Math.max(
      Math.min(RIDGE_HEIGHT.max, Math.max(RIDGE_HEIGHT.min, units * RIDGE_HEIGHT.perUnit)),
      units * RIDGE_HEIGHT.leastPerUnit,
    );
    const top = MARGIN.top + RIDGE_LEGEND_GAP;
    // Room above the first row for the names of its two lines, in units.
    const above = (26 * units) / (plotHeight - 32);
    const below = (6 * units) / (plotHeight - 32);

    const slotName = (slot) => {
      if (!byRepetition) return slot.preset;
      const repetition = repetitionName(slot.repetition, false);
      return manyPresets ? `${slot.preset} · ${repetition}` : repetition;
    };
    const tickvals = [];
    const ticktext = [];
    for (const group of geometry.groups) {
      if (several) {
        for (const slot of geometry.slots) {
          tickvals.push(group.start + slot.offset);
          ticktext.push(slotName(slot));
        }
      } else {
        tickvals.push((group.start + group.end) / 2);
        ticktext.push(shortName(group.usecase.id));
      }
    }
    // About 7 px a character at 12 px. With a tick per column the usecase
    // stands beside its row, upright, left of the ticks.
    const tickWidth = Math.max(...ticktext.map((one) => String(one).length)) * 7;
    const left = several ? tickWidth + 46 : tickWidth + 18;
    const names = several
      ? geometry.groups.map((group) => ({
          x: 0,
          xref: "paper",
          xanchor: "right",
          xshift: -(tickWidth + 14),
          y: (group.start + group.end) / 2,
          yref: "y",
          textangle: -90,
          text: `<b>${shortName(group.usecase.id)}</b>`,
          showarrow: false,
          font: { size: 13, color: COLOURS.ink },
        }))
      : [];

    // The two lines named above the first row, and above any row whose two
    // lines coincide, since the one drawn last hides the other.
    const words = boundWords(metric, data).labels;
    const lineNames = [];
    geometry.groups.forEach((group, index) => {
      const slow = boundValue(group.usecase, metric, "slow");
      const fast = boundValue(group.usecase, metric, "fast");
      const named = [];
      if (Number.isFinite(slow) && Number.isFinite(fast) && closeTo(slow, fast)) {
        named.push({ value: slow, text: `${words.slow} = ${words.fast}` });
      } else if (index === 0) {
        if (Number.isFinite(slow)) named.push({ value: slow, text: words.slow });
        if (Number.isFinite(fast)) named.push({ value: fast, text: words.fast });
      }
      for (const label of named) {
        lineNames.push({
          x: metric.scale === "log" ? Math.log10(label.value) : label.value,
          xref: "x",
          y: group.start - 0.45,
          yref: "y",
          yanchor: "bottom",
          yshift: 2,
          text: escapeMarkup(label.text),
          showarrow: false,
          font: { size: 12, color: COLOURS.ink },
        });
      }
    });

    const separators = geometry.groups.slice(1).map((group, index) => ridgeSeparator(
      (geometry.groups[index].end + group.start) / 2,
      several ? COLOURS.axis : COLOURS.separator,
    ));
    if (several) {
      for (const group of geometry.groups) {
        geometry.slots.slice(1).forEach((slot, index) => {
          const before = geometry.slots[index];
          separators.push(ridgeSeparator(
            group.start + (before.offset + slot.offset) / 2,
            COLOURS.separator,
            before.preset === slot.preset ? "dot" : "solid",
          ));
        });
      }
    }
    const subtitle = `${data.run} · ${viewSummary(data)}`;

    return {
      height: plotHeight + top + 60,
      margin: { l: left, r: MARGIN.right + 16, t: top, b: 60 },
      paper_bgcolor: COLOURS.surface,
      plot_bgcolor: COLOURS.surface,
      font: { family: FONT, size: 12, color: COLOURS.ink },
      title: {
        text: `<b>${metric.title}</b><br>` +
          `<span style="font-size:12px;color:${COLOURS.muted}">${escapeMarkup(subtitle)}</span>`,
        x: 0,
        xref: "paper",
        xanchor: "left",
        y: 1,
        yref: "container",
        yanchor: "top",
        pad: { t: 14 },
        font: { size: 15 },
      },
      legend: {
        orientation: "h",
        x: 0,
        xanchor: "left",
        y: 1 + RIDGE_LEGEND_GAP / plotHeight,
        yanchor: "bottom",
        font: { size: 12, color: COLOURS.ink },
      },
      hoverlabel: { bgcolor: COLOURS.surface, bordercolor: COLOURS.axis, font: { color: COLOURS.ink } },
      xaxis: {
        type: metric.scale,
        title: { text: metric.axis, font: { size: 12, color: COLOURS.muted } },
        dtick: metric.scale === "log" ? "D2" : undefined,
        ticksuffix: metric.suffix,
        gridcolor: COLOURS.grid,
        zeroline: false,
        linecolor: COLOURS.axis,
      },
      yaxis: {
        tickvals,
        ticktext,
        // From the floor of the last row up to the top of the first: the
        // rows read top down.
        range: [last.end + 0.45 + below, first.start - 0.45 - above],
        showgrid: false,
        zeroline: false,
        ticks: "",
        automargin: false,
      },
      annotations: [...names, ...lineNames],
      shapes: separators,
    };
  }

  function ridgeSeparator(y, color, dash = "solid") {
    return {
      type: "line",
      xref: "paper",
      yref: "y",
      x0: 0,
      x1: 1,
      y0: y,
      y1: y,
      line: { color, width: 1, dash },
    };
  }

  function separator(x, color, dash = "solid") {
    return {
      type: "line",
      xref: "x",
      yref: "paper",
      x0: x,
      x1: x,
      y0: 0,
      y1: 1,
      line: { color, width: 1, dash },
    };
  }

  // -- export -----------------------------------------------------------

  // PNG at three times the screen size, for slides; SVG for a paper, where
  // it stays sharp at any size. Both are drawn in the browser - nothing on
  // the cluster needs kaleido for this.
  function exportChart(plot, metric, data, format) {
    return Plotly.downloadImage(plot, {
      format,
      scale: format === "png" ? 3 : 1,
      width: plot.clientWidth,
      height: plot.clientHeight,
      filename: fileName(metric, data),
    });
  }

  async function exportImages(data, format) {
    // One after another: a browser asked for several downloads at once may
    // drop all but the first, and asks once whether to allow the rest.
    for (const { plot, metric } of exportedCharts(data)) {
      await exportChart(plot, metric, data, format);
    }
  }

  // The page as it is now - presets, modes and all - with only the ticked
  // charts, and only their values in the data it carries.
  function exportPage(data) {
    const kept = new Set(exportedMetrics(data).map(valueKey));
    const only = (values) => Object.fromEntries(
      Object.entries(values).filter(([id]) => kept.has(id)));
    const place = (program) => ({ ...program, values: only(program.values) });
    const placeBoth = (both) => both && { slow: place(both.slow), fast: place(both.fast) };
    return diagramExport.page({
      data: {
        ...data,
        metrics: exportedMetrics(data),
        usecases: data.usecases.map((usecase) => (usecase.verified
          ? {
              ...usecase,
              references: placeBoth(usecase.references),
              bounds: Object.fromEntries(Object.entries(usecase.bounds || {})
                .map(([id, both]) => [id, placeBoth(both)])),
              distributions: only(usecase.distributions || {}),
            }
          : usecase)),
        suggestions: data.suggestions.map(place),
      },
      view: { ...view, notExported: [] },
      name: fileStem(data, "diagrams"),
    });
  }

  function exportNotebook(data) {
    const columns = COLUMNS.find((one) => one.id === view.columns).label;
    return diagramExport.notebook({
      run: data.run,
      summary: `${viewSummary(data)}, ${columns}`,
      charts: exportedCharts(data),
      name: fileStem(data, "diagrams"),
    });
  }

  async function runExport(status, action) {
    status.className = "diagram-export-status";
    status.textContent = "exporting...";
    try {
      await action();
      status.textContent = "";
    } catch (failure) {
      status.className = "diagram-export-status error";
      status.textContent = `export failed: ${failure.message}`;
    }
  }

  // The drawn charts the export takes, in the page's order.
  function exportedCharts(data) {
    const kept = new Set(exportedMetrics(data).map((metric) => metric.id));
    return [...$("diagrams").querySelectorAll(".diagram-plot")]
      .filter((plot) => kept.has(plot.dataset.metric))
      .map((plot) => ({
        plot,
        metric: data.metrics.find((metric) => metric.id === plot.dataset.metric),
      }));
  }

  function fileName(metric, data) {
    return fileStem(data, metric.id);
  }

  function fileStem(data, what) {
    const presets = chosenPresets(data);
    const which = presets.length === data.presets.length ? "all_presets" : presets.join("+");
    return [data.run, what, which, view.variant, view.columns]
      .join("_")
      .replace(/[^A-Za-z0-9_+.-]+/g, "-");
  }

  // The presets and the variant, as the subtitles and the notebook say them.
  function viewSummary(data) {
    const presets = chosenPresets(data);
    const named = presets.length === data.presets.length && data.presets.length > 1
      ? `all ${data.presets.length} presets`
      : presets.join(", ");
    return `${named} · ${view.variant === "all" ? "all suggestions" : "best per generation"}`;
  }

  // -- formatting -------------------------------------------------------

  function shortName(usecaseId) {
    return String(usecaseId).split("/").pop();
  }

  function duration(value) {
    if (!Number.isFinite(value)) return "-";
    return `${value.toFixed(value < 10 ? 2 : 1)} s`;
  }

  function megabytes(value) {
    if (!Number.isFinite(value)) return "-";
    return `${(value / 1048576).toFixed(0)} MiB`;
  }

  function times(value) {
    return Number.isFinite(value) ? `${value.toFixed(1)}×` : "-";
  }

  function closeTo(left, right) {
    return Math.abs(left - right) <= 0.01 * Math.max(Math.abs(left), Math.abs(right), 1e-9);
  }

  function clip(value, length) {
    const text = String(value);
    return text.length > length ? `${text.slice(0, length - 1)}…` : text;
  }

  // Plotly reads a subset of HTML in hover text and titles, and a
  // suggestion's title is the model's prose.
  function escapeMarkup(value) {
    return String(value)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;");
  }

  restoreView();
  return { open, invalidate, openEmbedded };
})();
