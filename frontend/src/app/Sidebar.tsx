import { useState } from "react";
import { FileText, LayoutDashboard, Menu, Settings, Stethoscope, Users, X } from "lucide-react";
import { NavLink } from "react-router-dom";

const items = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/patients", label: "Patients", icon: Users },
  { to: "/consultations", label: "Consultations", icon: Stethoscope },
  { to: "/clinical-notes", label: "Clinical Notes", icon: FileText },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function Sidebar() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        className="rail__toggle"
        aria-label={open ? "Close navigation" : "Open navigation"}
        aria-expanded={open}
        onClick={() => setOpen((value) => !value)}
      >
        {open ? <X size={20} /> : <Menu size={20} />}
      </button>
      <aside className={`rail${open ? " rail--open" : ""}`} aria-label="Main navigation">
        <div className="rail__mark" aria-hidden="true">TL</div>
        <nav className="rail__nav">
          {items.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              title={label}
              aria-label={label}
              className="rail__link"
              onClick={() => setOpen(false)}
            >
              <Icon size={22} strokeWidth={1.8} />
              <span className="rail__label">{label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="rail__spacer" />
      </aside>
    </>
  );
}
