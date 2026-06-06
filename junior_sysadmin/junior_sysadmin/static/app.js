const state = {
  projects: [],
  profiles: [],
  events: [],
  selectedProjectId: null,
};

const els = {
  projects: document.querySelector("#projects"),
  profiles: document.querySelector("#profiles"),
  events: document.querySelector("#events"),
  projectForm: document.querySelector("#project-form"),
  projectName: document.querySelector("#project-name"),
  profileForm: document.querySelector("#profile-form"),
  profileContext: document.querySelector("#profile-context"),
  profileName: document.querySelector("#profile-name"),
  profileRam: document.querySelector("#profile-ram"),
  profileCpu: document.querySelector("#profile-cpu"),
  refresh: document.querySelector("#refresh"),
};

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const payload = await response.json();
  if (!response.ok) {
    throw new Error(payload.error || "Request failed");
  }
  return payload;
}

async function load() {
  const [{ projects }, { events }] = await Promise.all([
    api("/api/projects"),
    api("/api/events?limit=20"),
  ]);
  state.projects = projects;
  state.events = events;
  if (!state.selectedProjectId && projects.length > 0) {
    state.selectedProjectId = projects[0].id;
  }
  await loadProfiles();
  render();
}

async function loadProfiles() {
  if (!state.selectedProjectId) {
    state.profiles = [];
    return;
  }
  const { profiles } = await api(`/api/projects/${state.selectedProjectId}/profiles`);
  state.profiles = profiles;
}

function render() {
  renderProjects();
  renderProfiles();
  renderEvents();
}

function renderProjects() {
  if (state.projects.length === 0) {
    els.projects.innerHTML = `<p class="muted">No projects yet.</p>`;
    return;
  }
  els.projects.innerHTML = state.projects
    .map((project) => {
      const selected = project.id === state.selectedProjectId ? " selected" : "";
      return `
        <button class="item${selected}" type="button" data-project-id="${project.id}">
          <div class="item-header">
            <span class="item-title">${escapeHtml(project.name)}</span>
            <span class="badge">${escapeHtml(project.state)}</span>
          </div>
          <div class="meta">
            ${escapeHtml(project.slug)}<br />
            ${escapeHtml(project.network_mode)} ${escapeHtml(project.mcast_address)} on ${escapeHtml(project.local_bind_address)}<br />
            ${escapeHtml(project.workspace_path)}
          </div>
        </button>
      `;
    })
    .join("");

  els.projects.querySelectorAll("[data-project-id]").forEach((button) => {
    button.addEventListener("click", async () => {
      state.selectedProjectId = Number(button.dataset.projectId);
      await loadProfiles();
      render();
    });
  });
}

function renderProfiles() {
  const project = state.projects.find((item) => item.id === state.selectedProjectId);
  if (!project) {
    els.profileForm.classList.add("hidden");
    els.profileContext.textContent = "Select a project to manage draft profiles.";
    els.profiles.innerHTML = "";
    return;
  }

  els.profileForm.classList.remove("hidden");
  els.profileContext.textContent = `Project: ${project.name}`;
  if (state.profiles.length === 0) {
    els.profiles.innerHTML = `<p class="muted">No Golden Profiles yet.</p>`;
    return;
  }
  els.profiles.innerHTML = state.profiles
    .map(
      (profile) => `
        <article class="item">
          <div class="item-header">
            <span class="item-title">${escapeHtml(profile.name)}</span>
            <span class="badge">${escapeHtml(profile.state)}</span>
          </div>
          <div class="meta">
            ${escapeHtml(profile.slug)}<br />
            ${profile.ram_mb} MB RAM · ${profile.cpu_count} CPU · ${escapeHtml(profile.lock_state)}
          </div>
        </article>
      `,
    )
    .join("");
}

function renderEvents() {
  if (state.events.length === 0) {
    els.events.innerHTML = `<p class="muted">No events yet.</p>`;
    return;
  }
  els.events.innerHTML = state.events
    .map(
      (event) => `
        <div class="event">
          <span>${escapeHtml(event.created_at)}</span>
          <span>${escapeHtml(event.message)}</span>
          <span>${escapeHtml(event.status)}</span>
        </div>
      `,
    )
    .join("");
}

els.projectForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  await api("/api/projects", {
    method: "POST",
    body: JSON.stringify({ name: els.projectName.value }),
  });
  els.projectName.value = "";
  state.selectedProjectId = null;
  await load();
});

els.profileForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  await api(`/api/projects/${state.selectedProjectId}/profiles`, {
    method: "POST",
    body: JSON.stringify({
      name: els.profileName.value,
      ram_mb: Number(els.profileRam.value),
      cpu_count: Number(els.profileCpu.value),
    }),
  });
  els.profileName.value = "";
  await load();
});

els.refresh.addEventListener("click", load);

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => {
    const entities = {
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#039;",
    };
    return entities[char];
  });
}

load().catch((error) => {
  document.body.insertAdjacentHTML("afterbegin", `<p class="error">${escapeHtml(error.message)}</p>`);
});
