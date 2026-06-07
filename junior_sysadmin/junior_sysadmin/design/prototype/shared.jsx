// shared.jsx — FakeScreen renders representative VM screen content (CSS only —
// these stand in for live VNC thumbnails). Exported to window for the other
// babel scripts. Reference only: replace with the real VNC stream/screenshot.

function FakeScreen({ kind, dim }) {
  const wrap = {
    position: "absolute", inset: 0, overflow: "hidden",
    fontFamily: "'IBM Plex Mono', monospace", background: "#000",
  };
  let body = null;
  if (kind === "w2k-setup") {
    body = (
      <div style={{ position: "absolute", inset: 0, background: "#0000a8", color: "#fff",
        fontSize: 7.5, lineHeight: 1.45, padding: "9% 7%", letterSpacing: 0.2 }}>
        <div style={{ color: "#fff", borderBottom: "1px solid #6a6aff", paddingBottom: 3, marginBottom: 8 }}>Windows 2000 Professional Setup</div>
        <div style={{ marginBottom: 7 }}>Welcome to Setup.</div>
        <div style={{ color: "#d6d6ff", marginBottom: 9 }}>This portion of the Setup program prepares Microsoft(R) Windows 2000(TM) to run on your computer.</div>
        <div style={{ color: "#d6d6ff" }}>&bull;&nbsp; To set up Windows 2000 now, press ENTER.</div>
        <div style={{ color: "#d6d6ff" }}>&bull;&nbsp; To repair an installation, press R.</div>
        <div style={{ color: "#d6d6ff" }}>&bull;&nbsp; To quit Setup, press F3.</div>
        <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, background: "#b0b0b0", color: "#000", fontSize: 7, padding: "2px 7%" }}>ENTER=Continue&nbsp;&nbsp; R=Repair&nbsp;&nbsp; F3=Quit</div>
      </div>
    );
  } else if (kind === "desktop") {
    body = (
      <div style={{ position: "absolute", inset: 0, background: "linear-gradient(160deg,#0a5a5a,#063b46)" }}>
        <div style={{ position: "absolute", top: 10, left: 10, display: "flex", flexDirection: "column", gap: 12 }}>
          {["My Computer", "Recycle Bin", "Network"].map((t) => (
            <div key={t} style={{ display: "flex", flexDirection: "column", alignItems: "center", width: 40, gap: 2 }}>
              <div style={{ width: 16, height: 13, background: "#cfd6d6", border: "1px solid #7d8a8a", borderRadius: 1 }}></div>
              <div style={{ fontSize: 5.5, color: "#dfeaea" }}>{t}</div>
            </div>
          ))}
        </div>
        <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: 16, background: "linear-gradient(#3a6ea5,#1c4a78)", borderTop: "1px solid #6f9ed1", display: "flex", alignItems: "center", padding: "0 3px", gap: 4 }}>
          <div style={{ fontSize: 6.5, fontWeight: 700, color: "#fff", background: "#2d8a3e", padding: "1.5px 5px", borderRadius: 2 }}>Start</div>
          <div style={{ flex: 1 }}></div>
          <div style={{ fontSize: 6, color: "#dfeaea" }}>3:14 PM</div>
        </div>
      </div>
    );
  } else if (kind === "login") {
    body = (
      <div style={{ position: "absolute", inset: 0, background: "radial-gradient(120% 120% at 50% 30%, #1b3a6b, #0a1f3f)", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 6 }}>
        <div style={{ width: 26, height: 26, borderRadius: "50%", background: "#cfd6e6", border: "1px solid #8fa0c0" }}></div>
        <div style={{ fontSize: 7, color: "#dfe6f2", fontFamily: "'IBM Plex Sans',sans-serif" }}>Administrator</div>
        <div style={{ width: 64, height: 9, background: "#0a1830", border: "1px solid #4a6394", borderRadius: 2 }}></div>
      </div>
    );
  } else if (kind === "boot") {
    body = (
      <div style={{ position: "absolute", inset: 0, background: "#000", color: "#c8c8c8", fontSize: 7, lineHeight: 1.5, padding: "8%" }}>
        <div>SeaBIOS (version 1.16.2)</div>
        <div>Machine UUID 7f3a...e1</div>
        <div style={{ marginTop: 6 }}>Booting from Hard Disk...</div>
        <div style={{ marginTop: 6, color: "#8a8a8a" }}>_</div>
      </div>
    );
  } else if (kind === "router") {
    body = (
      <div style={{ position: "absolute", inset: 0, background: "#04140a", color: "#7CFFB0", fontSize: 6.5, lineHeight: 1.55, padding: "8%" }}>
        <div>RouterOS 7.x &mdash; ether1 UP</div>
        <div>nat: masquerade out=ether1</div>
        <div>dhcp: 10.20.0.0/24 leased 3</div>
        <div style={{ color: "#3fae74" }}>fwd 10.20.0.5 :: ESTABLISHED</div>
        <div>uptime 4d 02:11:39</div>
      </div>
    );
  } else {
    body = (
      <div style={{ position: "absolute", inset: 0, background: "#050507", display: "flex", alignItems: "center", justifyContent: "center", color: "#3a3a42", fontSize: 8, letterSpacing: 1 }}>(not running)</div>
    );
  }
  return (
    <div style={wrap}>
      {body}
      {dim && <div style={{ position: "absolute", inset: 0, background: "rgba(2,2,6,.55)" }}></div>}
    </div>
  );
}

window.FakeScreen = FakeScreen;
