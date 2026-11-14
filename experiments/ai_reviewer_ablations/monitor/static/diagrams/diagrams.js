"use strict";

// The Diagrams page of Results: every verified program of the run, placed
// between the two human programs of its pair - the human slow submission and
// the fast one. One chart per metric, every usecase on each, so a problem is
// read against the others on one axis.
//
// Plotly is loaded the first time the page is opened rather than with the
// monitor: it is most of the bytes the page would otherwise ship, and the
// tables do not need it. Uses `$`, `el`, `table` and `getJSON` from app.js,
// which is loaded after this file and has run by the time anything here is
// called.

const diagrams = (() => {
  const PLOTLY_SOURCE = "/static/vendor/plotly/plotly.min.js";
  const BASELINE = "base";

  // Roles, not series: the two references and the suggestions are three
  // kinds of program. The first three slots of the validated categorical
  // palette, which stay apart in every pair for every colour-vision type.
  // The charts are light whatever the page's theme, so an exported image
  // looks the same as the one on screen.
  // A download arrow over a bar, for the mode bar's SVG button; Plotly
  // ships no icon for it.
  const SVG_ICON = {
    width: 1000,
    height: 1000,
    path: "M450 100h100v430h140l-190 210-190-210h140z M150 800h700v100h-700z",
  };

  const COLOURS = {
    suggestion: "#2a78d6",
    slow: "#eb6834",
    fast: "#1baf7a",
    wrong: "#8f8e89",
    corridor: "rgba(27, 175, 122, 0.08)",
    separator: "#e2e2de",
    grid: "#ececea",
    axis: "#c9c9c4",
    ink: "#1b1d21",
    muted: "#6b7078",
    surface: "#ffffff",
  };
  const FONT = 'ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif';
  const HEIGHT = 560;
  const MARGIN = { left: 76, right: 24, top: 118, bottom: 70 };
  const MARGIN_BOTTOM_PRESETS = 124;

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
  ];

  const view = {
    variant: "all",
    columns: "preset",
    wrong: true,
    presets: [BASELINE],
  };
  const state = { run: "", data: null, stale: true, plotly: null, ticket: 0 };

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
    } catch (failure) {
      // Private windows, cleared site data, storage disabled: not an error.
    }
  }

  function saveView() {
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
    if (options.keepOpen) {
      const menu = bar.querySelector("details.picker");
      if (menu) menu.open = true;
    }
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
      el("span", { class: "diagram-export-all" }, [
        el("span", { class: "filters-label" }, "export all:"),
        el("button", { type: "button", class: "link", onclick: () => exportAll(data, "png") }, "PNG"),
        el("button", { type: "button", class: "link", onclick: () => exportAll(data, "svg") }, "SVG"),
      ]),
    ]);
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
    return el("details", { class: "picker" }, [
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
      return {
        cells: [
          { node: el("code", { title: usecase.title }, shortName(usecase.id)) },
          { value: `${duration(slow.time_s)} · ${megabytes(slow.peak_memory_bytes)}` },
          { value: `${duration(fast.time_s)} · ${megabytes(fast.peak_memory_bytes)}` },
          { value: times(fast.values.speedup) },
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
  // a slot per chosen preset, or one slot when the presets are pooled.
  function geometryOf(data) {
    const usecases = data.usecases.filter((usecase) => usecase.verified);
    const presets = chosenPresets(data);
    const perPreset = view.columns === "preset";
    const slots = perPreset ? presets : [""];
    const gap = perPreset ? 1.5 : 0.7;
    const groups = usecases.map((usecase, index) => {
      const start = index * (slots.length + gap);
      return { usecase, start, end: start + slots.length - 1 };
    });
    const byUsecase = new Map(groups.map((group) => [group.usecase.id, group]));
    const position = (point) => {
      const group = byUsecase.get(point.usecase);
      if (!group) return null;
      return group.start + (perPreset ? slots.indexOf(point.ablation) : 0);
    };
    return { groups, slots, presets, perPreset, gap, position };
  }

  function pointsOf(metric, data, geometry) {
    const measured = data.suggestions.filter((one) =>
      one.verdict !== "failed" &&
      geometry.presets.includes(one.ablation) &&
      Number.isFinite(one.values[metric.id]));
    if (view.variant === "all") {
      return view.wrong ? measured : measured.filter((one) => one.verdict === "correct");
    }
    // The grain the percentile metrics use: one review is one generation,
    // and only a correct suggestion can be the one a user would keep.
    const best = new Map();
    for (const one of measured) {
      if (one.verdict !== "correct") continue;
      const held = best.get(one.reviewer_run_id);
      if (!held || one.values[metric.id] > held.values[metric.id]) {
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
    const width = geometry.perPreset ? 0.64 : 0.8;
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
    const geometry = geometryOf(data);
    const points = pointsOf(metric, data, geometry).filter((point) => {
      const x = geometry.position(point);
      return x !== null && x >= 0;
    });
    const placed = spread(points, data, geometry);
    const traces = [
      corridorTrace(metric, geometry),
      referenceTrace("slow", metric, geometry),
      referenceTrace("fast", metric, geometry),
      suggestionTrace("wrong", points, placed, metric),
      suggestionTrace("correct", points, placed, metric),
      directLabelTrace(metric, geometry),
    ].filter(Boolean);
    return {
      traces,
      layout: layoutOf(metric, data, geometry),
      config: {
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
      },
    };
  }

  // The band between the two humans of each pair: what a suggestion has to
  // land inside to be faster than the human slow submission and no faster
  // than a person managed.
  function corridorTrace(metric, geometry) {
    const x = [];
    const y = [];
    for (const group of geometry.groups) {
      const slow = group.usecase.references.slow.values[metric.id];
      const fast = group.usecase.references.fast.values[metric.id];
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

  // A reference is a boundary, not a point: a line across its usecase's
  // group, capped at both ends.
  function referenceTrace(kind, metric, geometry) {
    const name = kind === "slow" ? "human slow submission" : "human fast submission";
    const x = [];
    const y = [];
    const customdata = [];
    for (const group of geometry.groups) {
      const reference = group.usecase.references[kind];
      const value = reference.values[metric.id];
      if (!Number.isFinite(value)) continue;
      const row = [
        shortName(group.usecase.id),
        duration(reference.time_s),
        megabytes(reference.peak_memory_bytes),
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
        `<b>%{customdata[0]}</b><br>${name}<br>` +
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
      y: mine.map((one) => one.values[metric.id]),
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

  // The two boundaries named beside the last group, in ink: the legend says
  // the same, but a line labelled where it is drawn is read without a trip
  // to the legend - and the aqua line needs it, being under 3:1 against the
  // surface. A group whose two lines coincide is labelled wherever it is,
  // since the line drawn last hides the other.
  function directLabelTrace(metric, geometry) {
    const labels = [];
    geometry.groups.forEach((group, index) => {
      const slow = group.usecase.references.slow.values[metric.id];
      const fast = group.usecase.references.fast.values[metric.id];
      const x = group.end + 0.55;
      if (Number.isFinite(slow) && Number.isFinite(fast) && closeTo(slow, fast)) {
        labels.push({ x, y: slow, text: "slow = fast" });
      } else if (index === geometry.groups.length - 1) {
        if (Number.isFinite(slow)) labels.push({ x, y: slow, text: "slow" });
        if (Number.isFinite(fast)) labels.push({ x, y: fast, text: "fast" });
      }
    });
    if (!labels.length) return null;
    return {
      type: "scatter",
      mode: "text",
      x: labels.map((label) => label.x),
      y: labels.map((label) => label.y),
      text: labels.map((label) => label.text),
      textposition: "middle right",
      textfont: { color: COLOURS.ink, size: 12 },
      cliponaxis: false,
      hoverinfo: "skip",
      showlegend: false,
    };
  }

  function layoutOf(metric, data, geometry) {
    const named = geometry.perPreset && geometry.slots.length > 1;
    const bottom = named ? MARGIN_BOTTOM_PRESETS : MARGIN.bottom;
    const top = named ? MARGIN.top : MARGIN.top - 22;
    const plotHeight = HEIGHT - top - bottom;
    const first = geometry.groups[0];
    const last = geometry.groups[geometry.groups.length - 1];
    const tickvals = [];
    const ticktext = [];
    for (const group of geometry.groups) {
      if (geometry.perPreset && geometry.slots.length > 1) {
        geometry.slots.forEach((preset, index) => {
          tickvals.push(group.start + index);
          ticktext.push(preset);
        });
      } else {
        tickvals.push((group.start + group.end) / 2);
        ticktext.push(shortName(group.usecase.id));
      }
    }
    // With a slot per preset the ticks name the presets, so the usecases
    // are named above their groups instead.
    const headers = geometry.perPreset && geometry.slots.length > 1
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
    const separators = geometry.groups.slice(1).map((group, index) => {
      const x = (geometry.groups[index].end + group.start) / 2;
      return {
        type: "line",
        xref: "x",
        yref: "paper",
        x0: x,
        x1: x,
        y0: 0,
        y1: 1,
        line: { color: COLOURS.separator, width: 1 },
      };
    });
    const variant = VARIANTS.find((one) => one.id === view.variant).label;
    const presets = geometry.presets.length === data.presets.length && data.presets.length > 1
      ? `all ${data.presets.length} presets`
      : geometry.presets.join(", ");
    const subtitle = `${data.run} · ${presets} · ` +
      `${variant === "all" ? "all suggestions" : variant}`;

    return {
      height: HEIGHT,
      margin: { l: MARGIN.left, r: MARGIN.right, t: top, b: bottom },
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
        tickangle: geometry.perPreset && geometry.slots.length > 1 ? -40 : 0,
        range: [first.start - 0.8, last.end + 1.9],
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
      annotations: headers,
      shapes: separators,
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

  async function exportAll(data, format) {
    // One after another: a browser asked for several downloads at once may
    // drop all but the first, and asks once whether to allow the rest.
    for (const plot of $("diagrams").querySelectorAll(".diagram-plot")) {
      const metric = data.metrics.find((one) => one.id === plot.dataset.metric);
      if (metric) await exportChart(plot, metric, data, format);
    }
  }

  function fileName(metric, data) {
    const presets = chosenPresets(data);
    const which = presets.length === data.presets.length ? "all_presets" : presets.join("+");
    return [data.run, metric.id, which, view.variant, view.columns]
      .join("_")
      .replace(/[^A-Za-z0-9_+.-]+/g, "-");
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
  return { open, invalidate };
})();
