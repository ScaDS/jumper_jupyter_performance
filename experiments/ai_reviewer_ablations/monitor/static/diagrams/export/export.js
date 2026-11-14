"use strict";

// The exports of the Diagrams page that stay interactive, both drawn in the
// browser and both holding only the charts ticked for export:
//
// - a page: one HTML file with the run's diagram data, the page's code and
//   Plotly inside, which opens offline with every toolbar control working;
// - a notebook: the figures in the outputs of its cells, interactive where
//   Plotly can draw (JupyterLab, VS Code) and a picture where it cannot
//   (GitHub), and drawn again from the notebook's own copy when it is run.
//
// Uses `el` from dom.js, `Plotly`, and `diagrams` to open a page it
// exported.

const diagramExport = (() => {
  const TEMPLATE = "/static/diagrams/export/export.html";
  // In the order the monitor loads them: the exported page runs the same
  // code on the copy of the data it carries.
  const SCRIPTS = [
    "/static/vendor/plotly/plotly.min.js",
    "/static/dom/dom.js",
    "/static/diagrams/diagrams.js",
    "/static/diagrams/export/export.js",
  ];
  const STYLES = [
    "/static/app.css",
    "/static/diagrams/diagrams.css",
    "/static/diagrams/export/export.css",
  ];
  // The camera of an exported chart saves what the page's camera saves.
  const CONFIG = { displaylogo: false, toImageButtonOptions: { format: "png", scale: 3 } };

  // -- page -------------------------------------------------------------

  async function page({ data, view, name }) {
    const [template, styles, scripts] = await Promise.all([
      fetchText(TEMPLATE),
      Promise.all(STYLES.map(fetchText)),
      Promise.all(SCRIPTS.map(fetchText)),
    ]);
    const exportedAt = new Date();
    const values = {
      title: escapeHtml(`${data.run} - diagrams`),
      note: escapeHtml(
        `Exported from the ablation monitor on ${stamp(exportedAt)}: a copy of ` +
        "the run's verification taken then. Nothing here is fetched, so it " +
        "opens offline.",
      ),
      styles: styles.join("\n"),
      // Inside a script element "</script>" would end it; "<" is escaped
      // where it can only stand, in a string.
      bundle: JSON.stringify({ data, view, exported_at: exportedAt.toISOString() })
        .replaceAll("<", "\\u003c"),
      scripts: scripts.map(inlineScript).join("\n"),
    };
    // One pass, so that a "{{" inside an inserted script is left alone.
    const html = template.replace(/\{\{(\w+)\}\}/g, (match, key) => values[key] ?? match);
    download(html, `${name}.html`, "text/html");
  }

  function inlineScript(source) {
    return `<script>\n${source.replace(/<\/script/gi, "<\\/script")}\n</script>`;
  }

  // -- notebook ---------------------------------------------------------

  // `charts` is [{plot, metric}], each plot a drawn Plotly chart: what is
  // saved is the figure as it is on screen, a zoom included.
  async function notebook({ run, summary, charts, name }) {
    const saved = [];
    for (const { plot, metric } of charts) {
      const figure = Plotly.Plots.graphJson(
        plot,
        false,
        "keepdata",
        "object",
      );
      const picture = await Plotly.toImage(plot, {
        format: "png",
        width: plot.clientWidth,
        height: plot.clientHeight,
        scale: 2,
      });
      saved.push({ metric, figure, png: picture.slice(picture.indexOf(",") + 1) });
    }
    const cells = [
      markdownCell([
        `# ${run} - diagrams`,
        "",
        `Exported from the ablation monitor on ${stamp(new Date())}: ${summary}.`,
        "",
        "Each chart is saved in the output of its cell: JupyterLab and VS Code " +
          "show it interactive - hover, zoom, legend - and GitHub as a picture. " +
          "Running the cells draws them again from `FIGURES`, which needs `plotly`.",
      ]),
      codeCell([
        "import plotly.io as pio",
        "",
        "# The figures as the monitor drew them, in Plotly's JSON.",
        "FIGURES = {",
        // A JSON string is a Python string literal with the same escapes.
        ...saved.map((one) =>
          `    ${JSON.stringify(one.metric.id)}: ${JSON.stringify(JSON.stringify(one.figure))},`),
        "}",
        'CONFIG = {"displaylogo": False, "toImageButtonOptions": {"format": "png", "scale": 3}}',
      ]),
      ...saved.map((one) => codeCell(
        [`pio.from_json(FIGURES[${JSON.stringify(one.metric.id)}], skip_invalid=True).show(config=CONFIG)`],
        [{
          output_type: "display_data",
          metadata: {},
          data: {
            "application/vnd.plotly.v1+json": { ...one.figure, config: CONFIG },
            "image/png": one.png,
            "text/plain": [`<Figure: ${one.metric.title}>`],
          },
        }],
      )),
    ];
    cells.forEach((cell, index) => { cell.id = `cell-${index}`; });
    const file = {
      cells,
      metadata: {
        kernelspec: { name: "python3", display_name: "Python 3", language: "python" },
        language_info: { name: "python" },
      },
      nbformat: 4,
      nbformat_minor: 5,
    };
    download(JSON.stringify(file, null, 1), `${name}.ipynb`, "application/x-ipynb+json");
  }

  function markdownCell(lines) {
    return { cell_type: "markdown", metadata: {}, source: sourceOf(lines) };
  }

  function codeCell(lines, outputs = []) {
    return {
      cell_type: "code",
      execution_count: null,
      metadata: {},
      outputs,
      source: sourceOf(lines),
    };
  }

  // nbformat keeps a cell's source as its lines, each but the last ending
  // in a newline.
  function sourceOf(lines) {
    return lines.map((line, index) => (index < lines.length - 1 ? `${line}\n` : line));
  }

  // -- common -----------------------------------------------------------

  async function fetchText(url) {
    const response = await fetch(url, { cache: "no-store" });
    if (!response.ok) throw new Error(`could not read ${url}: ${response.status}`);
    return response.text();
  }

  function download(content, name, type) {
    const url = URL.createObjectURL(new Blob([content], { type }));
    const link = el("a", { href: url, download: name });
    document.body.append(link);
    link.click();
    link.remove();
    // Late enough for the browser to have started saving the file.
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  }

  function stamp(date) {
    const pad = (number) => String(number).padStart(2, "0");
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ` +
      `${pad(date.getHours())}:${pad(date.getMinutes())}`;
  }

  function escapeHtml(value) {
    return String(value)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  // A page this file exported opens itself on the data it carries. Its menus
  // close on a click outside them, as the monitor's do.
  const bundle = document.getElementById("diagrams-bundle");
  if (bundle) {
    diagrams.openEmbedded(JSON.parse(bundle.textContent));
    document.addEventListener("click", (event) => {
      for (const menu of document.querySelectorAll("details.picker[open]")) {
        if (!menu.contains(event.target)) menu.open = false;
      }
    });
  }

  return { page, notebook };
})();
