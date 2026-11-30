import { Outlet } from "react-router-dom";
import { ContextPanel } from "./ContextPanel";
import { Sidebar } from "./Sidebar";
import { Topbar } from "./Topbar";

export function AppShell() {
  return (
    <div className="app-shell">
      <div className="app-frame">
        <Sidebar />
        <Topbar />
        <main id="top" className="content">
          <div className="wrap">
            <Outlet />
          </div>
        </main>
        <aside className="aside">
          <ContextPanel />
        </aside>
      </div>
      <footer className="app-footer">Demo reference data — not for clinical use</footer>
    </div>
  );
}
