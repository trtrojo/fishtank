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
    name.onclick = () => { showEvents(p.slug, p.name); selectProject(p.slug); };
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

document.getElementById("refresh").addEventListener("click", () => {
  refreshProjects();
  refreshGoldens();
  refreshSlots();
  refreshMvms();
  refreshPanel();
});
refreshProjects();

// --- goldens ---
let selectedSlug = null;

const goldenApi = {
  list: (slug) => fetch(`/api/projects/${slug}/goldens`).then((r) => r.json()),
  create: (slug, body) =>
    fetch(`/api/projects/${slug}/goldens`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  start: (slug, gid) => fetch(`/api/projects/${slug}/goldens/${gid}/start`, { method: "POST" }),
  stop: (slug, gid) =>
    fetch(`/api/projects/${slug}/goldens/${gid}/stop`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ force: true }),
    }),
  finalize: (slug, gid) =>
    fetch(`/api/projects/${slug}/goldens/${gid}/finalize`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ confirm_generalized: true }),
    }),
  clone: (slug, gid, name) =>
    fetch(`/api/projects/${slug}/goldens/${gid}/clone`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name }),
    }),
  remove: (slug, gid) => fetch(`/api/projects/${slug}/goldens/${gid}`, { method: "DELETE" }),
};

function selectProject(slug) {
  closeConsole();
  selectedSlug = slug;
  document.getElementById("goldens-title").textContent = `Goldens — ${slug}`;
  document.getElementById("goldens-hint").classList.add("hidden");
  document.getElementById("golden-form").classList.remove("hidden");
  document.getElementById("slots-title").textContent = `Slots — ${slug}`;
  document.getElementById("slots-hint").classList.add("hidden");
  document.getElementById("slot-form").classList.remove("hidden");
  document.getElementById("mvm-title").textContent = `Management VMs — ${slug}`;
  document.getElementById("mvm-hint").classList.add("hidden");
  document.getElementById("mvm-form").classList.remove("hidden");
  refreshGoldens();
  refreshSlots();
  refreshMvms();
  startPanel(slug);
}

async function refreshGoldens() {
  if (!selectedSlug) return;
  const goldens = await goldenApi.list(selectedSlug);
  const ul = document.getElementById("goldens");
  ul.innerHTML = "";
  for (const g of goldens) {
    const li = document.createElement("li");
    const label = document.createElement("span");
    const where = g.running && g.session ? ` — VNC 127.0.0.1:${g.session.vnc_port}` : "";
    label.textContent = `${g.name} [${g.state}]${g.running ? " (running)" : ""}${where}`;
    const actions = document.createElement("span");
    const mk = (text, fn) => {
      const b = document.createElement("button");
      b.textContent = text;
      b.onclick = fn;
      return b;
    };
    if (g.state === "draft" && !g.running) {
      actions.append(mk("Start", async () => { await goldenApi.start(selectedSlug, g.id); refreshGoldens(); }));
      actions.append(mk("Finalize", async () => {
        if (confirm("Confirm the image is sysprepped/generalized (run sysprep /generalize /oobe /shutdown in the guest first). Seal now?")) {
          const r = await goldenApi.finalize(selectedSlug, g.id);
          if (!r.ok) alert((await r.json()).detail);
          refreshGoldens();
        }
      }));
    }
    if (g.running) {
      actions.append(mk("Stop", async () => { await goldenApi.stop(selectedSlug, g.id); refreshGoldens(); }));
      actions.append(mk("Console", () => openConsole(selectedSlug, "goldens", g.id, g.name)));
    }
    if (g.state === "ready") actions.append(mk("Clone", async () => {
      const name = prompt("New golden name for the rebuild:");
      if (name) { await goldenApi.clone(selectedSlug, g.id, name); refreshGoldens(); }
    }));
    actions.append(mk("Delete", async () => {
      if (confirm(`Delete golden ${g.name}?`)) { await goldenApi.remove(selectedSlug, g.id); refreshGoldens(); }
    }));
    li.append(label, actions);
    ul.append(li);
  }
}

document.getElementById("golden-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  if (!selectedSlug) return;
  const body = {
    name: document.getElementById("golden-name").value.trim(),
    install_iso: document.getElementById("golden-iso").value.trim(),
    disk_size_gb: Number(document.getElementById("golden-size").value) || 20,
  };
  if (!body.name || !body.install_iso) return;
  const r = await goldenApi.create(selectedSlug, body);
  if (!r.ok) alert((await r.json()).detail);
  document.getElementById("golden-name").value = "";
  refreshGoldens();
});

// --- slots ---
const slotApi = {
  list: (slug) => fetch(`/api/projects/${slug}/slots`).then((r) => r.json()),
  create: (slug, body) =>
    fetch(`/api/projects/${slug}/slots`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  deploy: (slug, sid) => fetch(`/api/projects/${slug}/slots/${sid}/deploy`, { method: "POST" }),
  undeploy: (slug, sid) => fetch(`/api/projects/${slug}/slots/${sid}/undeploy`, { method: "POST" }),
  start: (slug, sid) => fetch(`/api/projects/${slug}/slots/${sid}/start`, { method: "POST" }),
  stop: (slug, sid) =>
    fetch(`/api/projects/${slug}/slots/${sid}/stop`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ force: true }),
    }),
  reset: (slug, sid) => fetch(`/api/projects/${slug}/slots/${sid}/reset`, { method: "POST" }),
  remove: (slug, sid) => fetch(`/api/projects/${slug}/slots/${sid}`, { method: "DELETE" }),
};

async function refreshSlots() {
  if (!selectedSlug) return;
  const [slotList, goldenList] = await Promise.all([
    slotApi.list(selectedSlug),
    goldenApi.list(selectedSlug),
  ]);
  const select = document.getElementById("slot-golden");
  select.innerHTML = "";
  for (const g of goldenList.filter((g) => g.state === "ready")) {
    const opt = document.createElement("option");
    opt.value = g.id;
    opt.textContent = g.name;
    select.append(opt);
  }
  const ul = document.getElementById("slots");
  ul.innerHTML = "";
  for (const s of slotList) {
    const li = document.createElement("li");
    const label = document.createElement("span");
    const where = s.running && s.session ? ` — VNC 127.0.0.1:${s.session.vnc_port}` : "";
    label.textContent = `${s.name} [${s.state}]${s.running ? " (running)" : ""}${where}`;
    const actions = document.createElement("span");
    const mk = (text, fn) => {
      const b = document.createElement("button");
      b.textContent = text;
      b.onclick = fn;
      return b;
    };
    if (s.state === "empty") {
      actions.append(mk("Deploy", async () => { await slotApi.deploy(selectedSlug, s.id); refreshSlots(); }));
      actions.append(mk("Delete", async () => {
        if (confirm(`Delete slot ${s.name}?`)) { await slotApi.remove(selectedSlug, s.id); refreshSlots(); }
      }));
    } else if (s.state === "deployed" && !s.running) {
      actions.append(mk("Start", async () => { await slotApi.start(selectedSlug, s.id); refreshSlots(); }));
      actions.append(mk("Reset", async () => { await slotApi.reset(selectedSlug, s.id); refreshSlots(); }));
      actions.append(mk("Undeploy", async () => { await slotApi.undeploy(selectedSlug, s.id); refreshSlots(); }));
      actions.append(mk("Delete", async () => {
        if (confirm(`Delete slot ${s.name}?`)) { await slotApi.remove(selectedSlug, s.id); refreshSlots(); }
      }));
    } else if (s.running) {
      actions.append(mk("Stop", async () => { await slotApi.stop(selectedSlug, s.id); refreshSlots(); }));
      actions.append(mk("Console", () => openConsole(selectedSlug, "slots", s.id, s.name)));
    }
    li.append(label, actions);
    ul.append(li);
  }
}

document.getElementById("slot-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  if (!selectedSlug) return;
  const golden_id = document.getElementById("slot-golden").value;
  if (!golden_id) return;
  const body = {
    name: document.getElementById("slot-name").value.trim(),
    hostname: document.getElementById("slot-hostname").value.trim(),
    golden_id,
  };
  if (!body.name || !body.hostname) return;
  const r = await slotApi.create(selectedSlug, body);
  if (!r.ok) alert((await r.json()).detail);
  document.getElementById("slot-name").value = "";
  document.getElementById("slot-hostname").value = "";
  refreshSlots();
});

// --- management VMs ---
const mvmApi = {
  list: (slug) => fetch(`/api/projects/${slug}/managements`).then((r) => r.json()),
  create: (slug, body) =>
    fetch(`/api/projects/${slug}/managements`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  start: (slug, mid) => fetch(`/api/projects/${slug}/managements/${mid}/start`, { method: "POST" }),
  stop: (slug, mid) =>
    fetch(`/api/projects/${slug}/managements/${mid}/stop`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ force: true }),
    }),
  remove: (slug, mid) => fetch(`/api/projects/${slug}/managements/${mid}`, { method: "DELETE" }),
};

const snapApi = {
  create: (slug, mid, label) =>
    fetch(`/api/projects/${slug}/managements/${mid}/snapshots`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ label }),
    }),
  restore: (slug, mid, sid) =>
    fetch(`/api/projects/${slug}/managements/${mid}/snapshots/${sid}/restore`, { method: "POST" }),
  remove: (slug, mid, sid) =>
    fetch(`/api/projects/${slug}/managements/${mid}/snapshots/${sid}`, { method: "DELETE" }),
  protect: (slug, mid, sid, prot) =>
    fetch(`/api/projects/${slug}/managements/${mid}/snapshots/${sid}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ protected: prot }),
    }),
};

async function refreshMvms() {
  if (!selectedSlug) return;
  const mvms = await mvmApi.list(selectedSlug);
  const ul = document.getElementById("mvms");
  ul.innerHTML = "";
  for (const m of mvms) {
    const li = document.createElement("li");
    const label = document.createElement("span");
    const where = m.running && m.session ? ` — VNC 127.0.0.1:${m.session.vnc_port}` : "";
    label.textContent = `${m.name} [${m.running ? "running" : "stopped"}]${where}`;
    const actions = document.createElement("span");
    const mk = (text, fn) => {
      const b = document.createElement("button");
      b.textContent = text;
      b.onclick = fn;
      return b;
    };
    if (m.running) {
      actions.append(mk("Stop", async () => { await mvmApi.stop(selectedSlug, m.id); refreshMvms(); }));
      actions.append(mk("Console", () => openConsole(selectedSlug, "managements", m.id, m.name)));
    } else {
      actions.append(mk("Start", async () => { await mvmApi.start(selectedSlug, m.id); refreshMvms(); }));
      actions.append(mk("Delete", async () => {
        if (confirm(`Delete management VM ${m.name}?`)) { await mvmApi.remove(selectedSlug, m.id); refreshMvms(); }
      }));
    }
    if (!m.running) {
      actions.append(mk("Snapshot", async () => {
        const lbl = prompt("Snapshot label?");
        if (!lbl) return;
        const r = await snapApi.create(selectedSlug, m.id, lbl);
        if (!r.ok) alert((await r.json()).detail);
        refreshMvms();
      }));
    }
    li.append(label, actions);
    if (m.snapshots && m.snapshots.length) {
      const snaps = document.createElement("ul");
      snaps.className = "list";
      for (const s of m.snapshots) {
        const sli = document.createElement("li");
        const slabel = document.createElement("span");
        const marks = (s.id === m.current_parent ? " ●" : "") + (s.protected ? " 🔒" : "");
        slabel.textContent = `${s.label}${marks}`;
        const sact = document.createElement("span");
        if (!m.running) {
          sact.append(mk("Restore", async () => {
            if (confirm(`Restore ${m.name} to '${s.label}'? Current changes are discarded.`)) {
              const r = await snapApi.restore(selectedSlug, m.id, s.id);
              if (!r.ok) alert((await r.json()).detail);
              refreshMvms();
            }
          }));
        }
        sact.append(mk(s.protected ? "Unprotect" : "Protect", async () => {
          await snapApi.protect(selectedSlug, m.id, s.id, !s.protected);
          refreshMvms();
        }));
        sact.append(mk("Delete", async () => {
          const r = await snapApi.remove(selectedSlug, m.id, s.id);
          if (!r.ok) alert((await r.json()).detail);
          refreshMvms();
        }));
        sli.append(slabel, sact);
        snaps.append(sli);
      }
      li.append(snaps);
    }
    ul.append(li);
  }
}

document.getElementById("mvm-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  if (!selectedSlug) return;
  const iso = document.getElementById("mvm-iso").value.trim();
  const nat = document.getElementById("mvm-nat").checked;
  const body = {
    name: document.getElementById("mvm-name").value.trim(),
    install_iso: iso || null,
    disk_size_gb: Number(document.getElementById("mvm-size").value) || 20,
    external_nic: nat ? { mode: "user" } : null,
  };
  if (!body.name) return;
  const r = await mvmApi.create(selectedSlug, body);
  if (!r.ok) alert((await r.json()).detail);
  document.getElementById("mvm-name").value = "";
  document.getElementById("mvm-iso").value = "";
  refreshMvms();
});

// --- console ---
let activeViewer = null;

function openConsole(slug, kind, id, name) {
  closeConsole();
  document.getElementById("console-panel").classList.remove("hidden");
  document.getElementById("console-title").textContent = `Console — ${name}`;
  activeViewer = new VNCViewer("#console-host", {
    basePath: `/api/projects/${slug}/${kind}/${id}/console`,
    toolbar: true,
  });
}

function closeConsole() {
  const fcb = document.getElementById("focus-control-bar");
  if (fcb) fcb.remove();
  if (activeViewer) { activeViewer.destroy(); activeViewer = null; }
  document.getElementById("console-panel").classList.add("hidden");
}

document.getElementById("console-close").addEventListener("click", closeConsole);

// --- control panel ---
const vmApi = {
  list: (slug) => fetch(`/api/projects/${slug}/vms`).then((r) => r.json()),
  power: (slug, action, vms) =>
    fetch(`/api/projects/${slug}/power`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action, vms }),
    }).then((r) => r.json()),
};

function _reportPower(res) {
  const failed = (res && res.results || []).filter((x) => !x.ok);
  if (failed.length) {
    alert("Power action failed:\n" +
          failed.map((f) => `${f.id}: ${f.error}`).join("\n"));
  }
}

const selectedVms = new Map();   // id -> {id, kind}
let panelTimer = null;

function _bulkBar() {
  const bar = document.getElementById("bulk-bar");
  document.getElementById("bulk-count").textContent = `${selectedVms.size} selected`;
  bar.classList.toggle("hidden", selectedVms.size === 0);
}

async function refreshPanel() {
  if (!selectedSlug) return;
  const vms = await vmApi.list(selectedSlug);
  if (!Array.isArray(vms)) {            // project gone / error -> stop polling
    if (panelTimer) { clearInterval(panelTimer); panelTimer = null; }
    return;
  }
  const grid = document.getElementById("vm-grid");
  grid.innerHTML = "";
  for (const vm of vms) {
    const tile = document.createElement("div");
    tile.className = "vm-tile";

    const head = document.createElement("div");
    head.className = "vm-tile-head";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = selectedVms.has(vm.id);
    cb.onchange = () => {
      if (cb.checked) selectedVms.set(vm.id, { id: vm.id, kind: vm.kind });
      else selectedVms.delete(vm.id);
      _bulkBar();
    };
    const label = document.createElement("span");
    label.textContent = `${vm.name} [${vm.kind}/${vm.state}]${vm.running ? " ●" : " ○"}`;
    head.append(cb, label);

    const screen = document.createElement("div");
    screen.className = "vm-screen";
    if (vm.running) {
      const img = document.createElement("img");
      img.alt = vm.name;
      img.src = `/api/projects/${selectedSlug}/${vm.kind}s/${vm.id}/console/screenshot?t=${Date.now()}`;
      img.onclick = () => focusVm(vm);
      screen.append(img);
    } else {
      screen.textContent = "(not running)";
    }

    tile.append(head, screen);
    grid.append(tile);
  }
  _bulkBar();
}

function focusVm(vm) {
  openConsole(selectedSlug, `${vm.kind}s`, vm.id, vm.name);
  renderControlBar(vm);
}

function renderControlBar(vm) {
  let bar = document.getElementById("focus-control-bar");
  if (bar) bar.remove();
  bar = document.createElement("div");
  bar.id = "focus-control-bar";
  bar.className = "bulk-bar";
  const mk = (label, action, danger) => {
    const b = document.createElement("button");
    b.textContent = label;
    if (danger) b.className = "danger";
    b.onclick = async () => {
      if (danger && !confirm(`${label} ${vm.name}?`)) return;
      const res = await vmApi.power(selectedSlug, action, [{ id: vm.id, kind: vm.kind }]);
      _reportPower(res);
      refreshPanel();
    };
    return b;
  };
  bar.append(
    mk("Shutdown", "shutdown"), mk("Reboot", "reboot"),
    mk("Pause", "pause"), mk("Resume", "resume"),
    mk("Ctrl+Alt+Del", "cad"), mk("Force off", "off", true),
  );
  document.getElementById("console-panel").append(bar);
}

document.getElementById("bulk-bar").addEventListener("click", async (ev) => {
  const action = ev.target.dataset.bulk;
  if (!action) return;
  if (action === "off" && !confirm(`Force off ${selectedVms.size} VM(s)?`)) return;
  const vms = [...selectedVms.values()];
  const res = await vmApi.power(selectedSlug, action, vms);
  _reportPower(res);
  refreshPanel();
});

function startPanel(slug) {
  document.getElementById("panel-title").textContent = `Control Panel — ${slug}`;
  document.getElementById("panel-hint").classList.add("hidden");
  selectedVms.clear();
  refreshPanel();
  if (panelTimer) clearInterval(panelTimer);
  panelTimer = setInterval(refreshPanel, 3000);
}
