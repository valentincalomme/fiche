// The address says what is open: #projects is a table, and #projects/recipe-site a form.
const main = document.querySelector("main");
const nav = document.querySelector("nav");
const message = document.querySelector("#message");
let changes = () => ({}); // what the open form would save
let here = location.hash;
let warned = false; // that leaving loses changes

const DATE = /^(?:\d{4}-\d\d-\d\d)?$/u; // or empty

// Why the server refused something, with the reason for each field if there is one
class Refusal extends Error {
  constructor({ message: text, fields = {} }, options) {
    super(text, options);
    this.fields = fields;
  }
}

// Every text from a file goes through this, and never through innerHTML.
function make(tag, attributes = {}, ...children) {
  const element = Object.assign(document.createElement(tag), attributes);
  element.append(...children);
  return element;
}

function say(text, bad = false) {
  message.textContent = text;
  message.hidden = !text;
  message.className = bad ? "bad" : "";
}

async function ask(path, body) {
  const options = body && { method: "POST", body: JSON.stringify(body) };
  let response;
  try {
    response = await fetch(path, options);
  } catch (cause) {
    throw new Refusal(
      { message: "fiche doesn't answer. Is it still running in your terminal?" },
      { cause },
    );
  }
  const result = await response.json();
  if (!response.ok) {
    throw new Refusal(result);
  }
  return result;
}

const link = (...parts) => `#${parts.map(encodeURIComponent).join("/")}`;
const show = (value) => (Array.isArray(value) ? value.join(", ") : (value ?? ""));
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

async function open() {
  const [name, key] = location.hash.slice(1).split("/").map(decodeURIComponent);
  changes = () => ({});
  try {
    const collections = await ask("collections");
    const chosen = name || collections[0].name;
    nav.replaceChildren(
      ...collections.map((c) => {
        const item = make("a", { href: link(c.name) }, `${c.name} `, make("span", {}, c.records));
        if (c.name === chosen) {
          item.setAttribute("aria-current", "page");
        }
        return item;
      }),
    );
    const collection = await ask(`collections/${encodeURIComponent(chosen)}`);
    const record = collection.records.find((r) => key !== undefined && r.key === key);
    document.title = `${record ? key : chosen} - fiche`;
    main.replaceChildren(...(record ? form(collection, record) : table(collection)));
    if (key !== undefined && !record) {
      say(`${chosen} has no record ${key}`, true);
    }
  } catch (error) {
    main.replaceChildren();
    say(error.message, true);
  }
}

function table(collection) {
  const found = [make("h1", {}, collection.name)];
  if (collection.key === null) {
    found.push(
      make(
        "p",
        { className: "quiet" },
        "You can only look at these here. To change a record, fiche needs a Key to find it by.",
      ),
    );
  }
  found.push(...collection.problems.map((text) => make("p", { className: "bad" }, text)));
  const rows = collection.records.map((record) => {
    const cells = collection.fields.map((field) => make("td", {}, show(record.values[field.name])));
    if (record.key !== null) {
      const at = collection.fields.findIndex((f) => f.name === collection.key);
      cells[at].replaceChildren(make("a", { href: link(collection.name, record.key) }, record.key));
    }
    if (record.problems.length > 0) {
      cells[0].append(make("div", { className: "bad" }, record.problems.join("\n")));
      cells[0].title = record.problems.join("\n");
    }
    return make("tr", {}, ...cells);
  });
  const names = collection.fields.map((field) => make("th", { scope: "col" }, field.name));
  found.push(
    make(
      "div",
      { className: "scroll" },
      make("table", {}, make("thead", {}, make("tr", {}, ...names)), make("tbody", {}, ...rows)),
    ),
  );
  return found;
}

function form(collection, record) {
  const inputs = collection.fields
    .filter((f) => f.kind !== "fixed")
    .map((field) => ({ field, ...input(field, record.values[field.name]) }));
  // What a field had when the form opened, as its own input gives it back
  const first = new Map(inputs.map((i) => [i.field.name, i.read()]));
  changes = () =>
    Object.fromEntries(
      inputs
        .map((i) => [i.field.name, i.read()])
        .filter(([name, value]) => !same(value, first.get(name))),
    );

  const save = make("button", { disabled: true }, "Save");
  const errors = new Map();
  const fields = collection.fields.map((field) => {
    const shown = inputs.find((i) => i.field === field);
    const error = make("div", { className: "bad" });
    errors.set(field.name, error);
    return around(collection, field, shown, record, error);
  });
  const result = make(
    "form",
    { noValidate: true },
    ...fields,
    make(
      "div",
      { className: "actions" },
      save,
      make("a", { href: link(collection.name) }, `Back to ${collection.name}`),
    ),
  );
  result.addEventListener("input", () => {
    save.disabled = same(changes(), {});
    warned = false;
  });
  result.addEventListener("submit", async (event) => {
    event.preventDefault();
    const values = changes(); // never empty, because the button is off then, and so is Enter
    save.disabled = true;
    for (const error of errors.values()) {
      error.replaceChildren();
    }
    const before = Object.fromEntries(Object.keys(values).map((n) => [n, record.values[n]]));
    try {
      const done = await ask("set", {
        collection: collection.name,
        key: record.key,
        values,
        before,
      });
      changes = () => ({});
      await open();
      const unused = done.unused.map((text) => `\nAfter this, ${text}.`).join("");
      say(
        (done.files.length > 0
          ? `Saved in ${done.files.join(", ")}. You can now commit it.`
          : "Nothing had to change.") + unused,
      );
    } catch (error) {
      save.disabled = false;
      say(error.message, true);
      for (const [name, text] of Object.entries(error.fields)) {
        errors.get(name).append(text);
      }
    }
    scrollTo(0, 0);
  });
  const problems = record.problems.map((text) => make("p", { className: "bad" }, text));
  return [
    make("h1", {}, record.key),
    make("p", { className: "quiet" }, record.file),
    ...problems,
    result,
  ];
}

function around(collection, field, shown, record, error) {
  const about = [
    field.description,
    shown && field.required && "Required.",
    shown && field.default && `If empty: ${field.default}.`,
    shown?.hint,
  ];
  const notes = make("div", { className: "quiet" }, about.filter(Boolean).join(" "));
  if (!shown) {
    const why =
      field.name === collection.key
        ? "Change it with fiche rename, which also changes the links to it."
        : "Change this text in the file.";
    notes.append(" ", why);
    return make(
      "div",
      { className: "field" },
      make("strong", {}, field.name),
      notes,
      make("p", { className: "fixed" }, show(record.values[field.name])),
    );
  }
  if (field.kind === "choices") {
    return make("fieldset", {}, make("legend", {}, field.name), notes, shown.element, error);
  }
  shown.element.id = `field-${field.name}`;
  notes.id = `${shown.element.id}-notes`;
  shown.element.setAttribute("aria-describedby", notes.id);
  return make(
    "div",
    { className: "field" },
    make("label", { htmlFor: shown.element.id }, field.name),
    notes,
    shown.element,
    error,
  );
}

// Each input has a function that gives its value back: a text, a list, or null if it's empty.
function input(field, value) {
  if (field.kind === "choices" && (value === null || Array.isArray(value))) {
    const now = value ?? [];
    const names = [...field.choices, ...now.filter((v) => !field.choices.includes(v))];
    const boxes = names.map((name) =>
      make("input", { type: "checkbox", value: name, checked: now.includes(name) }),
    );
    const element = make(
      "div",
      { className: "options" },
      ...boxes.map((box) => make("label", { className: "option" }, box, ` ${box.value}`)),
    );
    // Those that were there keep their order
    const read = () => {
      const on = boxes.filter((box) => box.checked).map((box) => box.value);
      return some([...now.filter((v) => on.includes(v)), ...on.filter((v) => !now.includes(v))]);
    };
    return { element, read };
  }
  if (field.kind === "choice") {
    const names = [...field.choices];
    if (value !== null && !names.includes(value)) {
      names.unshift(value);
    }
    const options = ["", ...names].map((name) => make("option", { value: name }, name));
    const element = make("select", {}, ...options);
    element.value = value ?? "";
    return { element, read: () => element.value || null };
  }
  if (field.kind === "items") {
    const element = make("textarea", { value: (value ?? []).join("\n"), rows: 4 });
    const read = () =>
      some(
        element.value
          .split("\n")
          .map((v) => v.trim())
          .filter(Boolean),
      );
    return { element, read, hint: "One on each line." };
  }
  if (field.kind === "date" && DATE.test(value ?? "")) {
    const element = make("input", { type: "date", value: value ?? "" });
    return { element, read: () => element.value || null };
  }
  const long = field.kind === "long" || field.kind === "data";
  const element = make(long ? "textarea" : "input", { value: show(value) });
  if (long) {
    element.rows = Math.min(20, Math.max(3, show(value).split("\n").length + 1));
  }
  const hint = field.kind === "data" ? "Written as YAML, such as {city: Ghent} or [a, b]." : "";
  if (hint) {
    element.className = "data";
  }
  return { element, read: () => element.value || null, hint };
}

const some = (list) => (list.length > 0 ? list : null);

addEventListener("beforeunload", (event) => {
  if (!same(changes(), {})) {
    event.preventDefault();
  }
});
addEventListener("hashchange", () => {
  if (location.hash === here) {
    return;
  }
  // Not with confirm(), which does nothing in the browser panel of VS Code
  if (!same(changes(), {}) && !warned) {
    warned = true;
    location.hash = here;
    say("You have changes that are not saved. Leave again to lose them.", true);
    scrollTo(0, 0);
    return;
  }
  warned = false;
  here = location.hash;
  say("");
  open();
});
open();
