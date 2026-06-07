import { useLab } from "./store/useLab";
import { tokens } from "./ui/tokens";
import { Sidebar } from "./shell/Sidebar";
import { TopBar } from "./shell/TopBar";
import ControlPanelView from "./views/ControlPanel";
import { ConsoleView } from "./views/ConsoleView";
import { GoldensView } from "./views/Goldens";
import { SlotsView } from "./views/Slots";
import { ManagementView } from "./views/Management";
import { EventsView } from "./views/Events";
import { IsosView } from "./views/Isos";
import { Toast } from "./ui/Toast";

export default function App() {
  const L = useLab();
  const t = tokens(L.theme);
  const View =
    L.view === "console" ? ConsoleView :
    L.view === "goldens" ? GoldensView :
    L.view === "slots" ? SlotsView :
    L.view === "mgmt" ? ManagementView :
    L.view === "isos" ? IsosView :
    L.view === "events" ? EventsView : ControlPanelView;
  return (
    <div style={{ display: "flex", height: "100vh", overflow: "hidden", background: t.app, color: t.txt }}>
      <Sidebar L={L} t={t} />
      <div style={{ flex: 1, display: "flex", flexDirection: "column", minWidth: 0 }}>
        <TopBar L={L} t={t} />
        {L.loading && (
          <div style={{ height: 2, background: t.accent, opacity: 0.7,
            animation: "jrpulse 1.4s ease-in-out infinite" }} aria-label="loading" />
        )}
        <View L={L} t={t} />
      </div>
      <Toast L={L} t={t} />
      {L.error && <div style={{ position: "fixed", bottom: 12, left: 12, color: t.red, fontSize: 11 }}>{L.error}</div>}
    </div>
  );
}
