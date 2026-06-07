const api = {
  list: () => fetch("/api/projects").then((r) => r.json()),
  create: (name) =>
    fetch("/api/projects", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name }),
    }),
  remove: (slug) => fetch(`/api/projects/${slug}`, { method: "DELETE" }),
  events: (slug) => fetch(`/api/projects/${slug}/events`).then((r) => r.json()),
};

async function refreshProjects() {
  const projects = await api.list();
  const ul = document.getElementById("projects");
  ul.innerHTML = "";
  for (const p of projects) {
    const li = document.createElement("li");
    const name = document.createElement("span");
    name.textContent = `${p.name} (${p.slug})`;
    name.className = "link";
    name.onclick = () => showEvents(p.slug, p.name);
    const del = document.createElement("button");
    del.textContent = "Delete";
    del.onclick = async () => {
      if (confirm(`Delete project ${p.slug}? This removes its lab directory.`)) {
        await api.remove(p.slug);
        refreshProjects();
      }
    };
    li.append(name, del);
    ul.append(li);
  }
}

async function showEvents(slug, name) {
  document.getElementById("events-title").textContent = `Events — ${name}`;
  const events = await api.events(slug);
  const ul = document.getElementById("events");
  ul.innerHTML = "";
  for (const e of events) {
    const li = document.createElement("li");
    li.textContent = `[${e.severity}] ${e.timestamp} ${e.operation} — ${e.message}`;
    ul.append(li);
  }
}

document.getElementById("project-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const input = document.getElementById("project-name");
  const name = input.value.trim();
  if (!name) return;
  const res = await api.create(name);
  if (res.status === 409) alert("A project with that name already exists.");
  input.value = "";
  refreshProjects();
});

document.getElementById("refresh").addEventListener("click", refreshProjects);
refreshProjects();
