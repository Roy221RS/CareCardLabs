import { Bell, Search } from "lucide-react";
import { api } from "../api/client";
import { useApp } from "./AppContext";
import { useEffect, useState } from "react";

export function Topbar() {
  const { search, setSearch } = useApp();
  const [pending, setPending] = useState(0);

  useEffect(() => {
    let active = true;
    api
      .clinicalNotes()
      .then((rows) => {
        if (active) setPending(rows.filter((row) => row.note_status === "draft").length);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);

  return (
    <header className="topbar">
      <a className="skip-link" href="#top">Skip to content</a>
      <div className="topbar__search">
        <Search size={18} aria-hidden="true" />
        <input
          type="search"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          aria-label="Search patients and consultations"
          placeholder="Search patients and consultations"
        />
      </div>
      <div className="topbar__actions">
        <button className="icon-btn" aria-label={`${pending} notes need review`} title="Notifications">
          <Bell size={18} aria-hidden="true" />
        </button>
        <div className="profile">
          <span className="profile__avatar" aria-hidden="true">DD</span>
          <span>Dr. Demo</span>
        </div>
      </div>
    </header>
  );
}
