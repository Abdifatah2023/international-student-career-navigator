"use strict";

const $ = (id) => document.getElementById(id);
let items = [];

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
  items = [];
  $("items").replaceChildren();
  $("deadlines").replaceChildren();
  $("dates-form").reset();
  $("account").hidden = true;
  $("dashboard").hidden = true;
  $("login-view").hidden = false;
}

async function showDashboard(user) {
  const [tracker, checklist] = await Promise.all([
    api("GET", "/deadlines"),
    api("GET", "/checklist"),
  ]);
  items = checklist;
  $("account-email").textContent = user.email;
  $("account").hidden = false;
  $("login-view").hidden = true;
  $("dashboard").hidden = false;
  renderTracker(tracker);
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
