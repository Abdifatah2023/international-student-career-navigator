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
    ? data.detail.map((e) => e.msg).join(" ")
    : data.detail;
  const error = new Error(text || "Something went wrong. Please try again.");
  error.status = response.status;
  throw error;
}

function showLogin() {
  items = [];
  $("items").replaceChildren();
  $("account").hidden = true;
  $("checklist-view").hidden = true;
  $("login-view").hidden = false;
}

async function showChecklist(user) {
  items = await api("GET", "/checklist");
  $("account-email").textContent = user.email;
  $("account").hidden = false;
  $("login-view").hidden = true;
  $("checklist-view").hidden = false;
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

  if (item.source_url) {
    const link = document.createElement("a");
    link.href = item.source_url;
    link.target = "_blank";
    link.rel = "noopener";
    link.textContent = "Source";
    link.setAttribute("aria-label", `Official source for: ${item.title}`);
    li.append(link);
  }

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
    await showChecklist(user);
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
    await showChecklist(await api("GET", "/auth/me"));
  } catch (error) {
    showLogin();
    if (error.status !== 401) throw error;
  }
});
