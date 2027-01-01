// The address says what is open: #projects is a table, #projects/recipe-site a form, and
// #projects//new an empty one.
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
  const [name, key, action] = location.hash.slice(1).split("/").map(decodeURIComponent);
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
    if (action === "new") {
      document.title = `New in ${chosen} - fiche`;
      main.replaceChildren(...form(collection, null));
      return;
    }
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
        "You can't change these here. For that, fiche needs a Key to find a record by.",
      ),
    );
  }
  found.push(make("p", {}, make("a", { href: link(collection.name, "", "new") }, "Add a record")));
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

// Without a record, this is the form for a new one.
function form(collection, record) {
  const inputs = collection.fields
    .filter((field) => !(record && field.name === collection.key))
    .map((field) => ({ field, ...input(field, record ? record.values[field.name] : field.start) }));
  const file = record || collection.places === null ? null : place(collection);
  const values = () => Object.fromEntries(inputs.map((i) => [i.field.name, i.read()]));
  const where = () => file?.element.value ?? "";
  // What a field had when the form opened, as its own input gives it back
  const first = values();
  changes = () => {
    const changed = Object.entries(values()).filter(([name, value]) => !same(value, first[name]));
    return { ...Object.fromEntries(changed), ...(where() && { "": where() }) };
  };

  const save = make("button", { disabled: record !== null }, record ? "Save" : "Add");
  const errors = new Map();
  const fields = collection.fields.map((field) => {
    const shown = inputs.find((i) => i.field === field);
    const error = make("div", { className: "bad" });
    errors.set(field.name, error);
    return shown ? around(field, shown, error) : fixed(field, record);
  });
  const result = make(
    "form",
    { noValidate: true },
    ...(file ? [around({ name: "Save in" }, file, "")] : []),
    ...fields,
    make(
      "div",
      { className: "actions" },
      save,
      make("a", { href: link(collection.name) }, `Back to ${collection.name}`),
    ),
  );
  result.addEventListener("input", () => {
    save.disabled = record !== null && same(changes(), {});
    warned = false;
  });
  result.addEventListener("submit", async (event) => {
    event.preventDefault();
    save.disabled = true;
    for (const error of errors.values()) {
      error.replaceChildren();
    }
    try {
      await (record ? change(collection, record, changes()) : add(collection, values(), where()));
    } catch (error) {
      save.disabled = false;
      say(error.message, true);
      for (const [name, text] of Object.entries(error.fields)) {
        errors.get(name).append(text);
      }
    }
    scrollTo(0, 0);
  });
  if (!record) {
    return [make("h1", {}, `New in ${collection.name}`), result];
  }
  const problems = record.problems.map((text) => make("p", { className: "bad" }, text));
  return [
    make("h1", {}, record.key),
    make("p", { className: "quiet" }, record.file),
    ...problems,
    result,
    removal(collection, record),
  ];
}

// Which file a new record goes to, if there are several or the record gets one of its own
function place(collection) {
  const files = make("datalist", { id: "files" });
  files.append(...collection.places.map((name) => make("option", { value: name })));
  const element = make("input");
  element.setAttribute("list", files.id);
  const hint = `Required. A file that exists or a new one, which fits ${collection.pattern}.`;
  return { element, hint, more: files };
}

async function change(collection, record, values) {
  const before = Object.fromEntries(Object.keys(values).map((n) => [n, record.values[n]]));
  const done = await ask("set", { collection: collection.name, key: record.key, values, before });
  changes = () => ({});
  await open();
  finish("Saved in", done);
}

async function add(collection, values, file) {
  const done = await ask("add", { collection: collection.name, values, file });
  await leave(collection);
  finish("Added to", done);
}

// Shows what goes, and deletes it if you agree
function removal(collection, record) {
  const box = make("section");
  const askAgain = async (agreed) => {
    try {
      const done = await ask("delete", {
        collection: collection.name,
        key: record.key,
        before: record.values,
        agreed,
      });
      if (done.done) {
        await leave(collection);
        finish("Deleted. Changed", done);
        scrollTo(0, 0);
        return;
      }
      const { deleted, changed } = done.effects;
      const yes = button("Yes, delete", () => askAgain(done.effects), "danger");
      box.replaceChildren(
        listed("This deletes:", deleted),
        ...(changed.length > 0 ? [listed("And it changes:", changed)] : []),
        make("div", { className: "actions" }, yes, button("No, keep", start)),
      );
      yes.focus();
    } catch (error) {
      start();
      say(error.message, true);
      scrollTo(0, 0);
    }
  };
  const start = () => box.replaceChildren(button("Delete", () => askAgain(null), "danger"));
  start();
  return box;
}

const button = (text, onclick, className = "") =>
  make("button", { type: "button", className, onclick }, text);

const listed = (title, items) =>
  make("div", {}, title, make("ul", {}, ...items.map((item) => make("li", {}, item))));

// Goes to the table, also if the form has something that is not saved
async function leave(collection) {
  changes = () => ({});
  here = link(collection.name);
  location.hash = here;
  await open();
}

function finish(what, done) {
  const unused = done.unused.map((text) => `\nAfter this, ${text}.`).join("");
  say(
    (done.files.length > 0
      ? `${what} ${done.files.join(", ")}. You can now commit it.`
      : "Nothing had to change.") + unused,
  );
}

function fixed(field, record) {
  return make(
    "div",
    { className: "field" },
    make("strong", {}, field.name),
    make(
      "div",
      { className: "quiet" },
      `${field.description} Change it with fiche rename, which also changes the links to it.`.trim(),
    ),
    make("p", { className: "fixed" }, record.key),
  );
}

function around(field, shown, error) {
  const about = [
    field.description,
    field.required && "Required.",
    field.default && `If empty: ${field.default}.`,
    field.generated && "If empty, fiche makes one.",
    shown.hint,
  ];
  const notes = make("div", { className: "quiet" }, about.filter(Boolean).join(" "));
  if (field.kind === "choices") {
    return make("fieldset", {}, make("legend", {}, field.name), notes, shown.element, error);
  }
  shown.element.id = `field-${field.name.replaceAll(/\s/gu, "-")}`;
  notes.id = `${shown.element.id}-notes`;
  shown.element.setAttribute("aria-describedby", notes.id);
  return make(
    "div",
    { className: "field" },
    make("label", { htmlFor: shown.element.id }, field.name),
    notes,
    shown.element,
    shown.more ?? "",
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
  const long = ["long", "data", "body"].includes(field.kind);
  const element = make(long ? "textarea" : "input", { value: show(value) });
  if (long) {
    const [least, most] = field.kind === "body" ? [12, 30] : [3, 20];
    element.rows = Math.min(most, Math.max(least, show(value).split("\n").length + 1));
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
