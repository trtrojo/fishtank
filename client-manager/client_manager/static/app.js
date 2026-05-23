const tbody = document.getElementById("vm-tbody");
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

function badge(state) {
    return `<span class="badge badge-${state}">${state}</span>`;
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
        const r = await fetch("/api/vms");
        const vms = await r.json();
        renderTable(vms);
        if (currentDetailName) {
            await openDetail(currentDetailName, true);
        }
    } catch (e) {
        console.error("refresh failed", e);
    }
}

function renderTable(vms) {
    tbody.innerHTML = vms.map(vm => {
        const driftBadge = vm.drift ? `<span class="badge badge-drift">drift</span>` : "";
        const reasons = (vm.state === "misconfigured")
            ? `<div class="reason-list">${vm.misconfigured_reasons.map(escapeHtml).join("<br>")}</div>`
            : "";
        return `
            <tr class="vm-row" data-name="${vm.name}">
                <td class="name">${escapeHtml(vm.name)}</td>
                <td>${badge(vm.state)}${driftBadge}${reasons}</td>
                <td>${escapeHtml(vm.golden.name)}:v${vm.golden.version}</td>
                <td>${escapeHtml(vm.network)}</td>
                <td>${escapeHtml(vm.vnc)}</td>
                <td class="actions">${actionButtons(vm)}</td>
            </tr>
        `;
    }).join("");

    tbody.querySelectorAll("td.name").forEach(el => {
        el.addEventListener("click", () => {
            openDetail(el.closest("tr").dataset.name);
        });
    });
    tbody.querySelectorAll("button[data-action]").forEach(btn => {
        btn.addEventListener("click", () => {
            runAction(btn.dataset.name, btn.dataset.action);
        });
    });
}

function escapeHtml(s) {
    if (s == null) return "";
    return String(s).replace(/[&<>"']/g, c => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;",
        '"': "&quot;", "'": "&#39;"
    })[c]);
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

    detailTitle.textContent = vm.name;
    detailBody.innerHTML = `
        <dl>
            <dt>State</dt>
            <dd>${badge(vm.state)}${vm.drift ? `<span class="badge badge-drift">config drift — restart to apply</span>` : ""}
                ${vm.newer_golden_available ? `<span class="badge badge-newer-golden">newer golden available</span>` : ""}</dd>

            ${vm.state === "misconfigured" ? `<dt>Issues</dt><dd class="reason-list">${vm.misconfigured_reasons.map(escapeHtml).join("<br>")}</dd>` : ""}

            <dt>VNC</dt><dd>${escapeHtml(vm.vnc)}</dd>
            <dt>Golden</dt>
            <dd>${escapeHtml(vm.golden.name)}:v${vm.golden.version}
                ${vm.golden_versions_available.length > 1
                    ? ` — available: ${vm.golden_versions_available.map(v => "v"+v).join(", ")}`
                    : ""}</dd>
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
        const reader = r.body.getReader();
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
    } catch (e) {
        appendProgress(`stream error: ${e}`);
    } finally {
        progressClose.classList.remove("hidden");
        await refresh();
    }
}

function appendProgress(line) {
    let display = line;
    try {
        const obj = JSON.parse(line);
        if (obj.event === "heartbeat") {
            display = `· heartbeat ${obj.ts}`;
        } else if (obj.phase && obj.detail) {
            display = `[${obj.phase}] ${obj.detail}`;
        } else if (obj.phase === "begin") {
            display = `[begin] ${obj.op || ""}`;
        } else if (obj.phase === "done") {
            display = `[done] status=${obj.status}`;
        } else if (obj.phase === "error") {
            display = `[error] ${obj.message}`;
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
