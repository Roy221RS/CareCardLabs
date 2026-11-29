import { api } from "../api/client";
import { useAsync } from "../api/useAsync";
import { useApp } from "../app/AppContext";
import { LanguagePicker } from "../components/LanguagePicker";

export function Settings() {
  const { settings, updateSettings, resetDemoSettings, notify } = useApp();
  const scripts = useAsync(() => api.demoScripts(), []);

  return (
    <div className="stack enter-once">
      <header className="page-head">
        <div>
          <p className="eyebrow">Local demo preferences</p>
          <h1 style={{ marginTop: 6 }}>Settings</h1>
          <p className="lede">These choices affect this browser only.</p>
        </div>
      </header>

      <section className="card" style={{ maxWidth: 760 }}>
        <p className="alert alert-info">
          Preferences are stored in this browser only. Clinical rules are not configurable here.
        </p>
        <div className="grid grid-2" style={{ marginTop: 20 }}>
          <LanguagePicker
            value={settings.defaultLanguage}
            onChange={(value) => updateSettings({ defaultLanguage: value })}
            label="Default care-card language"
          />
          <div className="field">
            <label htmlFor="settings-script">Default demo script</label>
            <select
              id="settings-script"
              value={settings.defaultScriptId ?? ""}
              onChange={(event) => updateSettings({ defaultScriptId: event.target.value || null })}
            >
              <option value="">No script selected</option>
              {(scripts.data ?? []).map((script) => (
                <option value={script.id} key={script.id}>{script.id} · {script.segment_count} segments</option>
              ))}
            </select>
            <span className="field__hint">
              {(scripts.data ?? []).length === 0 ? "No demo scripts are loaded in this build." : "Used when starting a consultation."}
            </span>
          </div>
        </div>
        <div className="stack" style={{ marginTop: 20 }}>
          <label className="toggle">
            <input
              type="checkbox"
              checked={settings.muteSpokenConfirmation}
              onChange={(event) => updateSettings({ muteSpokenConfirmation: event.target.checked })}
            />
            Mute spoken confirmation
          </label>
          <label className="toggle">
            <input
              type="checkbox"
              checked={settings.preferBrowserTts}
              onChange={(event) => updateSettings({ preferBrowserTts: event.target.checked })}
            />
            Prefer browser TTS when provider audio is unavailable
          </label>
        </div>
        <div className="btn-row" style={{ marginTop: 24 }}>
          <button className="btn btn-secondary" onClick={resetDemoSettings}>Reset local demo state</button>
          <button className="btn btn-quiet" onClick={() => notify("Settings saved in this browser")}>Save</button>
        </div>
      </section>
    </div>
  );
}
