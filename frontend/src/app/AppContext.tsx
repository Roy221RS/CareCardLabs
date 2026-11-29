import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import { loadSettings, resetSettings, saveSettings, type Settings } from "../lib/settings";
import { ToastHost } from "./ToastHost";

type AppContextValue = {
  search: string;
  setSearch: (value: string) => void;
  settings: Settings;
  updateSettings: (patch: Partial<Settings>) => void;
  resetDemoSettings: () => void;
  notify: (message: string) => void;
};

const AppContext = createContext<AppContextValue | null>(null);

export function AppProvider({ children }: { children: ReactNode }) {
  const [search, setSearch] = useState("");
  const [settings, setSettings] = useState<Settings>(() => loadSettings());
  const [toasts, setToasts] = useState<{ id: number; message: string }[]>([]);

  const notify = useCallback((message: string) => {
    const id = Date.now() + Math.random();
    setToasts((current) => [...current, { id, message }]);
    window.setTimeout(() => {
      setToasts((current) => current.filter((toast) => toast.id !== id));
    }, 4200);
  }, []);

  const updateSettings = useCallback((patch: Partial<Settings>) => {
    setSettings((current) => {
      const next = { ...current, ...patch };
      saveSettings(next);
      return next;
    });
  }, []);

  const resetDemoSettings = useCallback(() => {
    const next = resetSettings();
    setSettings(next);
    notify("Demo preferences reset");
  }, [notify]);

  const value = useMemo(
    () => ({ search, setSearch, settings, updateSettings, resetDemoSettings, notify }),
    [search, settings, updateSettings, resetDemoSettings, notify],
  );

  return (
    <AppContext.Provider value={value}>
      {children}
      <ToastHost toasts={toasts} />
    </AppContext.Provider>
  );
}

export function useApp(): AppContextValue {
  const value = useContext(AppContext);
  if (!value) throw new Error("useApp must be used inside AppProvider");
  return value;
}
