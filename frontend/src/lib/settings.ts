export type Settings = {
  defaultLanguage: "hi" | "kn" | "en";
  defaultScriptId: string | null;
  muteSpokenConfirmation: boolean;
  preferBrowserTts: boolean;
};

const KEY = "carecardlabs.settings.v1";

export const defaultSettings: Settings = {
  defaultLanguage: "hi",
  defaultScriptId: null,
  muteSpokenConfirmation: false,
  preferBrowserTts: false,
};

export function loadSettings(): Settings {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return defaultSettings;
    return { ...defaultSettings, ...(JSON.parse(raw) as Partial<Settings>) };
  } catch {
    return defaultSettings;
  }
}

export function saveSettings(settings: Settings): void {
  localStorage.setItem(KEY, JSON.stringify(settings));
}

export function resetSettings(): Settings {
  localStorage.removeItem(KEY);
  return defaultSettings;
}
