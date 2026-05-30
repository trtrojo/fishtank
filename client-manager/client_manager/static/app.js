const tbody = document.getElementById("vm-tbody");
const goldensTbody = document.getElementById("goldens-tbody");
const goldensSection = document.getElementById("goldens-section");
const buildsTbody = document.getElementById("builds-tbody");
const buildsSection = document.getElementById("builds-section");
const detailPanel = document.getElementById("detail-panel");
const detailTitle = document.getElementById("detail-title");
const detailBody = document.getElementById("detail-body");
const detailClose = document.getElementById("detail-close");
const progressPanel = document.getElementById("progress-panel");
const progressTitle = document.getElementById("progress-title");
const progressLog = document.getElementById("progress-log");
const progressClose = document.getElementById("progress-close");
const reloadBtn = document.getElementById("reload-config-btn");
const reloadToast = document.getElementById("reload-toast");

let currentDetailName = null;
let refreshTimer = null;
let goldensCache = [];   // last successful /api/goldens response (object form)

function badge(state) {
    return `<span class="badge badge-${state}">${state}</span>`;
}

function escapeHtml(s) {
    if (s == null) return "";
    return String(s).replace(/[&<>"']/g, c => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;",
        '"': "&quot;", "'": "&#39;"
    })[c]);
}

function goldenRef(g) {
    // g is vm.golden block: {name, declared, resolved, overlay_backed_by, available, newer_available}
    const ver = g.resolved ?? g.version ?? null;
    let txt = escapeHtml(g.name);
    if (ver != null) txt += `:v${ver}`;
    else txt += `:?`;
    if (g.declared == null && g.resolved != null) {
        txt += ` <span class="muted">(latest)</span>`;
    }
    if (g.overlay_backed_by != null && g.resolved != null && g.overlay_backed_by !== g.resolved) {
        txt += ` <span class="badge badge-drift">overlay v${g.overlay_backed_by}</span>`;
    }
    if (g.newer_available) {
        txt += ` <span class="badge badge-newer-golden">newer available</span>`;
    }
    return txt;
}

function actionButtons(vm) {
    const mis = vm.state === "misconfigured";
    const busy = vm.state === "busy";
    const running = vm.running;
    const disabled = (cond) => (cond ? " disabled" : "");
    return `
        <button data-action="start" data-name="${vm.name}"${disabled(running || busy || mis)}>Start</button>
        <button data-action="stop" data-name="${vm.name}"${disabled(!running || busy)}>Stop</button>
        <button data-action="restart" data-name="${vm.name}"${disabled(!running || busy || mis)}>Restart</button>
        <button data-action="reload" data-name="${vm.name}" class="danger"${disabled(busy || mis)}>Reload</button>
    `;
}

async function refresh() {
    try {
        const [vmsR, goldensR, buildsR] = await Promise.all([
            fetch("/api/vms").then(r => r.json()),
            fetch("/api/goldens").then(r => r.json()).catch(() => []),
            fetch("/api/builds").then(r => r.json()).catch(() => ({queue: [], recent: []})),
        ]);
        renderGoldens(goldensR);
        renderBuilds(buildsR);
        renderTable(vmsR);
        if (currentDetailName) await openDetail(currentDetailName, true);
    } catch (e) {
        console.error("refresh failed", e);
    }
}

function renderGoldens(goldens) {
    // /api/goldens returns either a list of spec objects (new) or a dict
    // {name: [versions]} (legacy when no goldens: stanza). Hide panel for legacy.
    if (!Array.isArray(goldens) || goldens.length === 0) {
        goldensSection.classList.add("hidden");
        goldensCache = [];
        return;
    }
    goldensCache = goldens;
    goldensSection.classList.remove("hidden");
    goldensTbody.innerHTML = goldens.map(g => {
        const versions = g.versions.length
            ? g.versions.map(v => `v${v}`).join(", ")
            : "—";
        const latest = g.latest_version != null ? `v${g.latest_version}` : "—";
        const usedBy = g.used_by.length
            ? `${g.used_by.length} (${g.used_by.slice(0, 3).map(escapeHtml).join(", ")}${g.used_by.length > 3 ? "…" : ""})`
            : "—";
        const misReasons = g.misconfigured_reasons.length
            ? `<div class="reason-list">${g.misconfigured_reasons.map(escapeHtml).join("<br>")}</div>`
            : "";
        const running = g.running_build;
        const queuedCount = g.queued_builds.length - (running ? 1 : 0);
        let statusHtml;
        if (running) {
            statusHtml = `<span class="badge badge-busy">building → v${running.target_version ?? "?"}</span>`;
        } else if (queuedCount > 0) {
            statusHtml = `<span class="badge badge-stopped">queued ×${queuedCount}</span>`;
        } else if (g.misconfigured_reasons.length) {
            statusHtml = `<span class="badge badge-misconfigured">misconfigured</span>`;
        } else if (g.versions.length === 0) {
            statusHtml = `<span class="badge badge-stopped">never built</span>`;
        } else {
            statusHtml = `<span class="badge badge-running">ready</span>`;
        }
        const buildDisabled = (running || g.misconfigured_reasons.length) ? " disabled" : "";
        const stopDisabled = running ? "" : " disabled";
        const stopId = running ? running.id : "";
        return `
            <tr data-golden="${escapeHtml(g.name)}">
                <td class="name">${escapeHtml(g.name)}${misReasons}</td>
                <td>${latest}</td>
                <td>${versions}</td>
                <td>${usedBy}</td>
                <td>${statusHtml}</td>
                <td class="actions">
                    <button class="primary" data-build-golden="${escapeHtml(g.name)}"${buildDisabled}>
                        Build v${(g.latest_version ?? 0) + 1}
                    </button>
                    <button class="danger" data-stop-build="${escapeHtml(stopId)}"${stopDisabled}>
                        Stop
                    </button>
                </td>
            </tr>
        `;
    }).join("");
    goldensTbody.querySelectorAll("button[data-build-golden]").forEach(btn => {
        btn.addEventListener("click", () => buildGolden(btn.dataset.buildGolden));
    });
    goldensTbody.querySelectorAll("button[data-stop-build]").forEach(btn => {
        btn.addEventListener("click", () => abortBuild(btn.dataset.stopBuild));
    });
}

function renderBuilds(builds) {
    const queue = builds.queue || [];
    if (queue.length === 0) {
        buildsSection.classList.add("hidden");
        return;
    }
    buildsSection.classList.remove("hidden");
    buildsTbody.innerHTML = queue.map(b => {
        const target = b.target_version != null ? `v${b.target_version}` : "(pending)";
        const phase = b.phase;
        const started = b.started_at || "—";
        let actionsHtml = "";
        if (phase === "queued") {
            actionsHtml = `<button class="danger" data-cancel="${b.id}">Cancel</button>`;
        } else if (phase === "starting" || phase === "installing" || phase === "minting") {
            actionsHtml = `
                <button data-watch="${b.id}">Watch</button>
                <button class="danger" data-abort="${b.id}">Abort</button>
            `;
        }
        return `
            <tr>
                <td class="name">${escapeHtml(b.golden_name)}</td>
                <td>${target}</td>
                <td>${badge(phase === "queued" ? "stopped" : "busy")} ${escapeHtml(phase)}</td>
                <td><span class="muted">${escapeHtml(started)}</span></td>
                <td class="actions">${actionsHtml}</td>
            </tr>
        `;
    }).join("");
    buildsTbody.querySelectorAll("button[data-cancel]").forEach(btn => {
        btn.addEventListener("click", () => cancelBuild(btn.dataset.cancel));
    });
    buildsTbody.querySelectorAll("button[data-abort]").forEach(btn => {
        btn.addEventListener("click", () => abortBuild(btn.dataset.abort));
    });
    buildsTbody.querySelectorAll("button[data-watch]").forEach(btn => {
        btn.addEventListener("click", () => watchBuild(btn.dataset.watch));
    });
}

function renderTable(vms) {
    tbody.innerHTML = vms.map(vm => {
        const driftBadge = vm.drift ? `<span class="badge badge-drift">argv drift</span>` : "";
        let reasonsHtml = "";
        if (vm.state === "misconfigured") {
            const reasons = vm.misconfigured_reasons.map(r => {
                // Make "no version of golden 'foo' has been built yet" or
                // "golden missing: foo v1" actionable when we know the golden.
                const golden = goldenNameFromReason(r, vm.golden && vm.golden.name);
                if (golden && goldensCache.some(g => g.name === golden)) {
                    return `${escapeHtml(r)} — <a href="#" data-quick-build="${escapeHtml(golden)}">build it now</a>`;
                }
                return escapeHtml(r);
            });
            reasonsHtml = `<div class="reason-list">${reasons.join("<br>")}</div>`;
        }
        return `
            <tr class="vm-row" data-name="${vm.name}">
                <td class="name">${escapeHtml(vm.name)}</td>
                <td>${badge(vm.state)}${driftBadge}${reasonsHtml}</td>
                <td>${goldenRef(vm.golden)}</td>
                <td>${escapeHtml(vm.network)}</td>
                <td>${escapeHtml(vm.vnc)}</td>
                <td class="actions">${actionButtons(vm)}</td>
            </tr>
        `;
    }).join("");

    tbody.querySelectorAll("td.name").forEach(el => {
        el.addEventListener("click", () => openDetail(el.closest("tr").dataset.name));
    });
    tbody.querySelectorAll("button[data-action]").forEach(btn => {
        btn.addEventListener("click", () => runAction(btn.dataset.name, btn.dataset.action));
    });
    tbody.querySelectorAll("a[data-quick-build]").forEach(a => {
        a.addEventListener("click", ev => {
            ev.preventDefault();
            buildGolden(a.dataset.quickBuild);
        });
    });
}

function goldenNameFromReason(reason, fallback) {
    // Heuristic: "...golden 'NAME'..." or "...golden missing: NAME vN" or "golden missing: /path/NAME/vN.qcow2"
    const quoted = reason.match(/'([^']+)'/);
    if (quoted) return quoted[1];
    const colon = reason.match(/golden missing:\s*([A-Za-z0-9_-]+)\s+v/);
    if (colon) return colon[1];
    return fallback || null;
}

async function openDetail(name, suppressFetchIfSame = false) {
    currentDetailName = name;
    const r = await fetch(`/api/vms/${encodeURIComponent(name)}`);
    if (!r.ok) {
        currentDetailName = null;
        detailPanel.classList.add("hidden");
        return;
    }
    const vm = await r.json();
    const isos = await fetch("/api/isos").then(r => r.json()).catch(() => []);

    const g = vm.golden;
    const overlayLine = g.overlay_backed_by != null
        ? `overlay backed by v${g.overlay_backed_by}`
        : "no overlay on disk";

    detailTitle.textContent = vm.name;
    detailBody.innerHTML = `
        <dl>
            <dt>State</dt>
            <dd>${badge(vm.state)}${vm.drift ? `<span class="badge badge-drift">argv drift — restart to apply</span>` : ""}
                ${g.newer_available ? `<span class="badge badge-newer-golden">newer golden available</span>` : ""}</dd>

            ${vm.state === "misconfigured" ? `<dt>Issues</dt><dd class="reason-list">${vm.misconfigured_reasons.map(escapeHtml).join("<br>")}</dd>` : ""}

            <dt>VNC</dt><dd>${escapeHtml(vm.vnc)}</dd>
            <dt>Golden</dt>
            <dd>${escapeHtml(g.name)}
                — declared: ${g.declared == null ? "<em>latest</em>" : "v" + g.declared}
                — resolved: ${g.resolved == null ? "—" : "v" + g.resolved}
                — ${overlayLine}
                ${g.available.length ? ` — available: ${g.available.map(v => "v"+v).join(", ")}` : ""}</dd>
            <dt>Network</dt><dd>${escapeHtml(JSON.stringify(vm.network_detail))}</dd>
            <dt>Hardware</dt><dd>${escapeHtml(vm.hardware.ram)} RAM, ${vm.hardware.cpus} CPU(s)</dd>
            <dt>Seed</dt><dd>${vm.seed ? `${escapeHtml(vm.seed.path)} (${vm.seed.type})` : "—"}</dd>

            <dt>Default CD-ROM</dt><dd>${vm.cdrom_default ? escapeHtml(vm.cdrom_default) : "—"}</dd>
            <dt>Ad-hoc CD-ROM</dt>
            <dd>
                <div class="cdrom-row">
                    ${vm.running ? `
                        <select id="cdrom-select">
                            <option value="">(eject)</option>
                            ${isos.map(i => `<option value="${escapeHtml(i)}" ${vm.cdrom_mounted === i ? "selected" : ""}>${escapeHtml(i)}</option>`).join("")}
                        </select>
                        <button id="cdrom-apply">Apply</button>
                        <span>${vm.cdrom_mounted ? `mounted: ${escapeHtml(vm.cdrom_mounted)}` : "(none)"}</span>
                    ` : "<em>(start VM to mount)</em>"}
                </div>
            </dd>

            <dt>Overlay</dt><dd>${escapeHtml(vm.overlay_path)}</dd>
            <dt>Backing golden</dt><dd>${escapeHtml(vm.golden_path)}</dd>
            <dt>QMP socket</dt><dd>${escapeHtml(vm.qmp_socket)}</dd>
            <dt>Pidfile</dt><dd>${escapeHtml(vm.pidfile)}</dd>

            <dt>QEMU command</dt>
            <dd>
                <pre>${escapeHtml(vm.qemu_command)}</pre>
                <button id="copy-cmd">Copy command</button>
            </dd>
        </dl>
    `;

    detailPanel.classList.remove("hidden");

    const applyBtn = document.getElementById("cdrom-apply");
    if (applyBtn) {
        applyBtn.addEventListener("click", async () => {
            const sel = document.getElementById("cdrom-select");
            const choice = sel.value;
            applyBtn.disabled = true;
            try {
                if (choice === "") {
                    await fetch(`/api/vms/${encodeURIComponent(name)}/cdrom`, { method: "DELETE" });
                } else {
                    await fetch(`/api/vms/${encodeURIComponent(name)}/cdrom`, {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({ iso: choice }),
                    });
                }
                await openDetail(name);
            } finally {
                if (document.getElementById("cdrom-apply")) {
                    document.getElementById("cdrom-apply").disabled = false;
                }
            }
        });
    }

    const copyBtn = document.getElementById("copy-cmd");
    if (copyBtn) {
        copyBtn.addEventListener("click", () => {
            navigator.clipboard.writeText(vm.qemu_command);
            copyBtn.textContent = "Copied";
            setTimeout(() => { copyBtn.textContent = "Copy command"; }, 1200);
        });
    }
}

detailClose.addEventListener("click", () => {
    detailPanel.classList.add("hidden");
    currentDetailName = null;
});

async function runAction(name, action) {
    const confirmMessage = action === "reload"
        ? `Reload ${name} from its golden image? The overlay will be discarded.`
        : null;
    if (confirmMessage && !confirm(confirmMessage)) return;

    progressTitle.textContent = `${action}: ${name}`;
    progressLog.textContent = "";
    progressClose.classList.add("hidden");
    progressPanel.classList.remove("hidden");

    try {
        const r = await fetch(`/api/vms/${encodeURIComponent(name)}/${action}`, {
            method: "POST",
        });
        if (!r.ok) {
            const err = await r.text();
            appendProgress(`error: ${err}`);
            progressClose.classList.remove("hidden");
            return;
        }
        await streamNdjson(r);
    } catch (e) {
        appendProgress(`stream error: ${e}`);
    } finally {
        progressClose.classList.remove("hidden");
        await refresh();
    }
}

async function buildGolden(name) {
    progressTitle.textContent = `build: ${name}`;
    progressLog.textContent = "";
    progressClose.classList.add("hidden");
    progressPanel.classList.remove("hidden");
    appendProgress(`queued build of ${name} — watch VNC at the multiplexer 'builder' slot`);

    try {
        const r = await fetch(`/api/goldens/${encodeURIComponent(name)}/build`, { method: "POST" });
        if (!r.ok) {
            appendProgress(`error: ${await r.text()}`);
            progressClose.classList.remove("hidden");
            return;
        }
        const bs = await r.json();
        appendProgress(`build id: ${bs.id}`);
        await streamBuild(bs.id);
    } catch (e) {
        appendProgress(`stream error: ${e}`);
    } finally {
        progressClose.classList.remove("hidden");
        await refresh();
    }
}

async function watchBuild(id) {
    progressTitle.textContent = `watch build: ${id}`;
    progressLog.textContent = "";
    progressClose.classList.add("hidden");
    progressPanel.classList.remove("hidden");
    try {
        await streamBuild(id);
    } catch (e) {
        appendProgress(`stream error: ${e}`);
    } finally {
        progressClose.classList.remove("hidden");
        await refresh();
    }
}

async function streamBuild(id) {
    const r = await fetch(`/api/builds/${encodeURIComponent(id)}/stream`);
    if (!r.ok) {
        appendProgress(`stream error: ${await r.text()}`);
        return;
    }
    await streamNdjson(r);
}

async function streamNdjson(response) {
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buf = "";
    while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        let nl;
        while ((nl = buf.indexOf("\n")) >= 0) {
            const line = buf.slice(0, nl).trim();
            buf = buf.slice(nl + 1);
            if (line) appendProgress(line);
        }
    }
    if (buf.trim()) appendProgress(buf.trim());
}

async function cancelBuild(id) {
    if (!confirm(`Cancel queued build ${id}?`)) return;
    const r = await fetch(`/api/builds/${encodeURIComponent(id)}`, { method: "DELETE" });
    if (!r.ok) showToast(`cancel failed: ${await r.text()}`, true);
    await refresh();
}

async function abortBuild(id) {
    if (!confirm(`Abort running build ${id}? The build VM will be killed and partial artifacts discarded.`)) return;
    const r = await fetch(`/api/builds/${encodeURIComponent(id)}/abort`, { method: "POST" });
    if (!r.ok) showToast(`abort failed: ${await r.text()}`, true);
    await refresh();
}

function appendProgress(line) {
    let display = line;
    try {
        const obj = JSON.parse(line);
        if (obj.event === "heartbeat") {
            display = `· heartbeat ${obj.ts}`;
        } else if (obj.event === "still-installing") {
            display = `· still installing (elapsed ${obj.elapsed_sec}s)`;
        } else if (obj.phase && obj.detail) {
            display = `[${obj.phase}] ${obj.detail}`;
        } else if (obj.phase === "begin") {
            display = `[begin] ${obj.op || obj.golden || ""}`;
        } else if (obj.phase === "done") {
            display = `[done] ${obj.status || "ok"}${obj.version ? " v"+obj.version : ""}`;
        } else if (obj.phase === "error") {
            display = `[error] ${obj.message}`;
        } else if (obj.phase) {
            display = `[${obj.phase}]${obj.target_version ? " → v"+obj.target_version : ""}`;
        } else {
            display = line;
        }
    } catch (_) { /* keep raw */ }
    progressLog.textContent += display + "\n";
    progressLog.scrollTop = progressLog.scrollHeight;
}

progressClose.addEventListener("click", () => {
    progressPanel.classList.add("hidden");
});

reloadBtn.addEventListener("click", async () => {
    reloadBtn.disabled = true;
    try {
        const r = await fetch("/api/reload-config", { method: "POST" });
        if (!r.ok) {
            const err = await r.text();
            showToast(`reload failed: ${err}`, true);
            return;
        }
        const summary = await r.json();
        const parts = [];
        if (summary.added.length) parts.push(`+${summary.added.length} added`);
        if (summary.removed.length) parts.push(`-${summary.removed.length} removed`);
        if (summary.drifted.length) parts.push(`${summary.drifted.length} drifted`);
        if (summary.orphans.length) parts.push(`${summary.orphans.length} ORPHAN`);
        showToast(parts.length ? parts.join(", ") : "no changes");
        await refresh();
    } finally {
        reloadBtn.disabled = false;
    }
});

function showToast(msg, isError = false) {
    reloadToast.textContent = msg;
    reloadToast.classList.toggle("error", isError);
    reloadToast.classList.remove("hidden");
    setTimeout(() => reloadToast.classList.add("hidden"), 4000);
}

refresh();
refreshTimer = setInterval(refresh, 3000);
