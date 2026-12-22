// SPDX-License-Identifier: BSD-3-Clause
// Copyright (c) 2026, The Pioneer Robotics Developers
// Runs the page's list of mechanisms (app_static/mechanisms.js) in Node, for tests/test_mechanisms_page.py.
// Reads {script, options, steps} from stdin and prints {links, spinning, text} after every step as a JSON list.
// A step is {show: found}, {click: key}, {pick: [key, value]}, {tick: [key, checked]} or {type: [key, text]}.
// The keys are the data-key values that mechanisms.js gives its controls.
import { readFileSync } from "node:fs";
import vm from "node:vm";

// Only as much of a browser's page as mechanisms.js uses.
class Element {
  constructor(tag) { Object.assign(this, { tag, children: [], dataset: {}, attributes: {}, own: "" }); }
  append(...children) { for (const c of children) { if (c instanceof Element) c.parent = this; this.children.push(c); } }
  replaceChildren(...children) { this.children = []; this.append(...children); }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  set textContent(text) { this.children = []; this.own = String(text); }
  get textContent() { return this.own + this.children.map((c) => (c instanceof Element ? c.textContent : c)).join(""); }
  all() { return this.children.flatMap((c) => (c instanceof Element ? [c, ...c.all()] : [])); }
  contains(other) { return this.all().includes(other); }
  closest(selector) { let e = this; while (e && !matches(e, selector)) e = e.parent; return e || null; }
  querySelectorAll(selector) { return this.all().filter((e) => matches(e, selector)); }
  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
  focus() {}
}
function matches(e, selector) {
  if (selector === "[data-key]") return "key" in e.dataset;
  if (selector.startsWith(".")) return (e.className || "").split(" ").includes(selector.slice(1));
  throw new Error(`mechanisms_runner.mjs does not know the selector ${selector}`);
}

const { script, options, steps } = JSON.parse(readFileSync(0, "utf8"));
const window = {};
const Option = function (text, value) { return Object.assign(new Element("option"), { textContent: text, value }); };
vm.runInNewContext(readFileSync(script, "utf8"), { window, document: { createElement: (tag) => new Element(tag), activeElement: null }, Option });

const root = new Element("div");
const list = window.cad2Mechanisms(root, options);
const find = (key) => {
  const found = root.querySelectorAll("[data-key]").find((e) => e.dataset.key === key);
  if (!found) throw new Error(`The page has no control ${key}`);
  return found;
};
const seen = [];
for (const step of steps) {
  const [[what, how]] = Object.entries(step);
  let another = null;
  if (what === "show") another = list.show(how);
  else if (what === "click") find(how).onclick();
  else if (what === "pick") { const e = find(how[0]); e.value = how[1]; e.onchange(); }
  else if (what === "tick") { const e = find(how[0]); e.checked = how[1]; e.onchange(); }
  else if (what === "type") { const e = find(how[0]); e.value = how[1]; e.oninput(); e.onchange(); }
  seen.push({ links: list.links(), spinning: list.spinning(), text: root.textContent, another });
}
console.log(JSON.stringify(seen));
