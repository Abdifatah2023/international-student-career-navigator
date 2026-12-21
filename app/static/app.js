"use strict";

const $ = (id) => document.getElementById(id);
let items = [];
let visit = 0; // changes at logout, so a late answer is never shown to someone else

async function api(method, path, body) {
  const response = await fetch(`/api${path}`, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  if (response.status === 204) return null;
  const data = await response.json().catch(() => ({}));
  if (response.ok) return data;
  // Validation errors arrive as a list, all others as one string.
  const text = Array.isArray(data.detail)
    ? data.detail.map((e) => e.msg.replace("Value error, ", "")).join(" ")
    : data.detail;
  const error = new Error(text || "Something went wrong. Please try again.");
  error.status = response.status;
  throw error;
}

function showLogin() {
  visit += 1;
  $("question-form").reset();
  $("answer").replaceChildren();
  items = [];
  $("items").replaceChildren();
  $("deadlines").replaceChildren();
  $("dates-form").reset();
  $("cost-total").textContent = "";
  $("cost-calls").replaceChildren();
  $("employer-form").reset();
  $("employer-results").replaceChildren();
  $("account").hidden = true;
  $("dashboard").hidden = true;
  $("login-view").hidden = false;
}

async function showDashboard(user) {
  const [tracker, checklist, costLog] = await Promise.all([
    api("GET", "/deadlines"),
    api("GET", "/checklist"),
    api("GET", "/llm-calls"),
  ]);
  items = checklist;
  $("account-email").textContent = user.email;
  $("account").hidden = false;
  $("login-view").hidden = true;
  $("dashboard").hidden = false;
  renderTracker(tracker);
  renderCostLog(costLog);
  render();
}

// Run an action and show any error. An expired session goes back to the login form.
async function run(action) {
  $("message").textContent = "";
  try {
    await action();
  } catch (error) {
    if (error.status === 401) showLogin();
    $("message").textContent = error.message;
  }
}

const DATE_FIELDS = [
  "program_end_date",
  "opt_recommendation_date",
  "opt_end_date",
  "stem_recommendation_date",
];

// Whole days from the visitor's own today. UTC avoids daylight saving errors.
function daysUntil(isoDate) {
  const now = new Date();
  const today = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
  return Math.round((Date.parse(isoDate) - today) / 86400000);
}

function describeDays(days) {
  if (days === 0) return "today";
  const count = Math.abs(days) === 1 ? "1 day" : `${Math.abs(days)} days`;
  return days > 0 ? `in ${count}` : `${count} ago`;
}

function sourceLink(url, about) {
  const link = document.createElement("a");
  link.href = url;
  link.target = "_blank";
  link.rel = "noopener";
  link.textContent = "Source";
  link.setAttribute("aria-label", `Official source for: ${about}`);
  return link;
}

function renderTracker(tracker) {
  for (const field of DATE_FIELDS) $(field).value = tracker.dates[field] ?? "";
  $("deadlines").replaceChildren(...tracker.deadlines.map((deadline) => {
    const what = document.createElement("span");
    what.className = "what";
    what.textContent = deadline.label;
    const day = document.createElement("strong");
    day.textContent = new Date(deadline.date).toLocaleDateString("en-US", {
      dateStyle: "medium",
      timeZone: "UTC",
    });
    const when = document.createElement("span");
    when.className = "when";
    when.textContent = describeDays(daysUntil(deadline.date));
    const li = document.createElement("li");
    li.append(what, day, when, sourceLink(deadline.source_url, deadline.label));
    return li;
  }));
}

function element(tag, text, className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  return node;
}

// Build a table from column titles and rows of ready-to-show text.
function table(titles, rows) {
  const grid = document.createElement("table");
  const head = grid.createTHead().insertRow();
  for (const title of titles) {
    const th = element("th", title);
    th.scope = "col";
    head.append(th);
  }
  const body = grid.createTBody();
  for (const cells of rows) body.insertRow().append(...cells.map((c) => element("td", c)));
  const scroll = document.createElement("div");
  scroll.className = "scroll";
  scroll.append(grid);
  return scroll;
}

const count = (number) => (number === null ? "unknown" : number.toLocaleString("en-US"));
const dollars = (cost) => (cost === null ? "unknown" : `$${cost.toFixed(6)}`);

function renderEmployers(result) {
  const parts = [];
  if (result.employers.length) {
    parts.push(table(
      ["Employer", "Year", "New: approved", "New: denied", "Continuing: approved",
        "Continuing: denied"],
      result.employers.map((e) => [e.name, e.fiscal_year, count(e.initial_approvals),
        count(e.initial_denials), count(e.continuing_approvals), count(e.continuing_denials)]),
    ));
    if (result.more) {
      parts.push(element("p", "Only the first matches are shown. Type more of the name."));
    }
  } else {
    parts.push(element("p", "No match in this data. Try a shorter or legal company name."));
  }
  const note = element("p", `${result.note} `, "note");
  note.append(sourceLink(result.source_url, "employer data"));
  $("employer-results").replaceChildren(...parts, note);
}

const ANSWER_NOTES = {
  not_covered: "The saved official pages do not answer this. Please ask your DSO.",
  unverified: "The AI's answer could not be matched to the official pages, so it is not"
    + " shown. These passages are the closest match:",
};

function renderAnswer(answer) {
  const parts = [];
  if (answer.status === "answered") {
    const text = answer.sentences.map((s) => `${s.text} [${s.source}]`).join(" ");
    parts.push(
      element("p", text, "sentences"),
      element("p", "This answer was written by AI and may leave out conditions. Check below"
        + " which case each source covers: a STEM OPT rule may not apply to regular OPT."),
    );
  } else {
    parts.push(element("p", ANSWER_NOTES[answer.status]));
  }
  for (const source of answer.sources) {
    const details = document.createElement("details");
    details.open = true; // the reader should see the source, not only the answer
    // A page's opening passage has no heading.
    const name = [source.title, source.heading].filter(Boolean).join(" > ");
    details.append(
      element("summary", `[${source.number}] ${name}`),
      element("p", source.text, "passage"),
    );
    const read = element("p", `Page read on ${source.read_on}. `);
    read.append(sourceLink(source.url, source.title));
    parts.push(details, read);
  }
  parts.push(element("p", answer.disclaimer, "note"));
  $("answer").replaceChildren(...parts);
}

function renderCostLog(log) {
  let total = `${log.calls} calls, estimated cost ${dollars(log.cost_usd)}`;
  if (log.calls_without_cost) total += ` (cost unknown for ${log.calls_without_cost})`;
  $("cost-total").textContent = total;
  $("cost-calls").replaceChildren(...(log.latest.length ? [table(
    ["Time", "Model", "Result", "Tokens in", "Tokens out", "Cost"],
    log.latest.map((c) => [new Date(c.called_at).toLocaleString("en-US"), c.model,
      c.succeeded ? "OK" : "Failed", count(c.input_tokens), count(c.output_tokens),
      dollars(c.cost_usd)]),
  )] : []));
}

// User text is only ever set with textContent, so it can never run as HTML.
function renderItem(item) {
  const li = document.createElement("li");
  li.className = item.done ? "done" : "";

  const box = document.createElement("input");
  box.type = "checkbox";
  box.checked = item.done;
  box.addEventListener("change", () =>
    run(async () => {
      try {
        Object.assign(item, await api("PATCH", `/checklist/${item.id}`, { done: box.checked }));
        li.className = item.done ? "done" : "";
        renderProgress();
      } finally {
        box.checked = item.done;
      }
    }));

  const title = document.createElement("span");
  title.textContent = item.title;
  const label = document.createElement("label");
  label.append(box, title);
  li.append(label);

  if (item.source_url) li.append(sourceLink(item.source_url, item.title));

  const remove = document.createElement("button");
  remove.type = "button";
  remove.className = "quiet";
  remove.textContent = "Delete";
  remove.setAttribute("aria-label", `Delete: ${item.title}`);
  remove.addEventListener("click", () =>
    run(async () => {
      await api("DELETE", `/checklist/${item.id}`);
      items = items.filter((other) => other !== item);
      render();
    }));
  li.append(remove);
  return li;
}

function renderProgress() {
  const done = items.filter((item) => item.done).length;
  $("progress").textContent = `${done} of ${items.length} ready`;
}

function render() {
  $("items").replaceChildren(...items.map(renderItem));
  renderProgress();
}

$("login-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const action = event.submitter?.value === "register" ? "register" : "login";
  run(async () => {
    const user = await api("POST", `/auth/${action}`, {
      email: $("email").value,
      password: $("password").value,
    });
    $("login-form").reset();
    await showDashboard(user);
  });
});

$("dates-form").addEventListener("submit", (event) => {
  event.preventDefault();
  run(async () => {
    const dates = Object.fromEntries(DATE_FIELDS.map((f) => [f, $(f).value || null]));
    renderTracker(await api("PUT", "/deadlines", dates));
  });
});

$("add-form").addEventListener("submit", (event) => {
  event.preventDefault();
  run(async () => {
    items.push(await api("POST", "/checklist", { title: $("new-title").value }));
    $("add-form").reset();
    render();
  });
});

$("employer-form").addEventListener("submit", (event) => {
  event.preventDefault();
  run(async () => {
    $("employer-results").replaceChildren();
    const query = new URLSearchParams({ q: $("employer-name").value });
    renderEmployers(await api("GET", `/employers?${query}`));
  });
});

$("question-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const button = event.target.querySelector("button");
  const asked = visit;
  run(async () => {
    button.disabled = true;
    $("answer").replaceChildren(
      element("p", "Reading the official pages. This can take about a minute."));
    try {
      const answer = await api("POST", "/questions", { question: $("question").value });
      if (asked === visit) renderAnswer(answer);
    } catch (error) {
      if (asked !== visit) return;
      $("answer").replaceChildren();
      throw error;
    } finally {
      button.disabled = false;
    }
    if (asked === visit) renderCostLog(await api("GET", "/llm-calls"));
  });
});

$("logout").addEventListener("click", () =>
  run(async () => {
    await api("POST", "/auth/logout");
    showLogin();
  }));

run(async () => {
  try {
    await showDashboard(await api("GET", "/auth/me"));
  } catch (error) {
    showLogin();
    if (error.status !== 401) throw error;
  }
});
