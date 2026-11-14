"use strict";

// The helpers every script of the monitor builds the page with. A file of
// their own, so that a page exported from Diagrams - which has no monitor
// around it - carries them without the rest of app.js.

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
