import { AlertTriangle, Droplets, Moon, Sun, Sunset, Utensils } from "lucide-react";
import type { CareCard } from "../lib/api-types";
import { languageLabel } from "../lib/status";

function Timing({ item }: { item: CareCard["medicine_schedule"][number] }) {
  const slots = [
    item.morning && { icon: Sun, label: "Morning" },
    item.afternoon && { icon: Sunset, label: "Afternoon" },
    item.night && { icon: Moon, label: "Night" },
  ].filter(Boolean) as { icon: typeof Sun; label: string }[];
  const hasTiming = slots.length > 0 || Boolean(item.food) || item.days != null;
  return (
    <span className="row" style={{ gap: 6, flexWrap: "wrap" }}>
      {slots.map(({ icon: Icon, label }) => (
        <span className="chip chip-active" key={label}>
          <Icon size={12} aria-hidden="true" /> {label}
        </span>
      ))}
      {item.food && (
        <span className="chip chip-neutral">
          <Utensils size={12} aria-hidden="true" /> {item.food}
        </span>
      )}
      {item.days ? <span className="chip chip-neutral">{item.days} days</span> : null}
      {!hasTiming && <span className="chip chip-neutral">Not stated</span>}
    </span>
  );
}

export function CareCardPreview({ card }: { card: CareCard | null }) {
  if (!card) {
    return <div className="card card__body">No care card generated yet.</div>;
  }
  return (
    <div className="phone-preview">
      <div className="phone-preview__screen stack" style={{ gap: 16 }}>
        <div>
          <p className="eyebrow">{languageLabel(card.language)} care card</p>
          <p className="phone-preview__title" style={{ marginTop: 6 }}>
            {card.greeting ?? "Patient instructions"}
          </p>
        </div>
        <section>
          <p className="eyebrow">Medicines</p>
          <div className="stack" style={{ gap: 10, marginTop: 8 }}>
            {card.medicine_schedule.length === 0 && <p className="card__body">Not stated</p>}
            {card.medicine_schedule.map((item) => (
              <div className="card" key={item.medicine_id} style={{ padding: 12 }}>
                <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
                  <strong>{item.name_local}</strong>
                  {item.source === "doctor_command" && <span className="chip chip-review">Doctor added</span>}
                  {item.source === "doctor_manual" && <span className="chip chip-approved">Doctor entered</span>}
                </div>
                <div style={{ marginTop: 8 }}>
                  <Timing item={item} />
                </div>
                {item.instruction_local && <p className="card__body" style={{ marginTop: 8 }}>{item.instruction_local}</p>}
              </div>
            ))}
          </div>
        </section>
        <section>
          <p className="eyebrow">Care</p>
          <ul className="stack" style={{ gap: 6, marginTop: 8 }}>
            {card.diet.map((line, index) => <li key={`diet-${index}`}>{line}</li>)}
            {card.rest && <li>{card.rest}</li>}
            {card.hydration && (
              <li className="row" style={{ gap: 6 }}>
                <Droplets size={14} aria-hidden="true" /> {card.hydration}
              </li>
            )}
            {card.diet.length === 0 && !card.rest && !card.hydration && <li className="card__body">Not stated</li>}
          </ul>
        </section>
        <section className={card.red_flags.length > 0 ? "card--cream card" : undefined} style={card.red_flags.length > 0 ? { padding: 12 } : undefined}>
          <p className="row" style={{ gap: 6, fontWeight: 700 }}>
            <AlertTriangle size={14} aria-hidden="true" /> Red flags
          </p>
          <ul className="stack" style={{ gap: 6, marginTop: 8 }}>
            {card.red_flags.length > 0
              ? card.red_flags.map((line, index) => <li key={`flag-${index}`}>{line}</li>)
              : <li className="card__body">Not stated</li>}
          </ul>
        </section>
        <section>
          <p className="eyebrow">Follow-up</p>
          <p style={{ marginTop: 6 }}>{card.follow_up || "Not stated"}</p>
        </section>
        {card.doctor_entered.length > 0 && (
          <section>
            <p className="eyebrow">Doctor entered</p>
            <div className="row" style={{ gap: 6, flexWrap: "wrap", marginTop: 6 }}>
              {card.doctor_entered.map((path) => (
                <span className="chip chip-approved" key={path}>
                  {path.replaceAll("_", " ")}
                </span>
              ))}
            </div>
          </section>
        )}
      </div>
    </div>
  );
}
