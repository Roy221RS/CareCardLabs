import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { ExternalLink } from "lucide-react";
import { api } from "../api/client";
import { buildWhatsAppUrl } from "../lib/whatsapp";

export function WhatsAppDialog({
  careCardId,
  patientPhone,
  onClose,
}: {
  careCardId: number;
  patientPhone: string;
  onClose: () => void;
}) {
  const [phone, setPhone] = useState(patientPhone);
  const [message, setMessage] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    api.whatsappText(careCardId)
      .then((result) => {
        if (!active) return;
        setPhone(result.phone ?? "");
        setMessage(result.text);
      })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : "Could not load the share message");
      });
    return () => {
      active = false;
    };
  }, [careCardId]);

  const href = message ? buildWhatsAppUrl(phone, message) : "#";
  return createPortal(
    <div className="modal-backdrop" role="presentation" onMouseDown={onClose}>
      <section
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="whatsapp-title"
        onMouseDown={(event) => event.stopPropagation()}
      >
        <p className="eyebrow">Patient share</p>
        <h2 id="whatsapp-title" className="modal__title" style={{ marginTop: 8 }}>Open WhatsApp</h2>
        <p className="lede">The message is built by the backend. Nothing is sent until you open the link.</p>
        <div className="field" style={{ marginTop: 20 }}>
          <label htmlFor="whatsapp-phone">Patient number</label>
          <input
            id="whatsapp-phone"
            value={phone}
            onChange={(event) => setPhone(event.target.value)}
            inputMode="tel"
          />
        </div>
        <div className="field" style={{ marginTop: 12 }}>
          <label htmlFor="whatsapp-message">Message preview</label>
          <textarea
            id="whatsapp-message"
            value={message}
            readOnly
            rows={8}
            style={{ minHeight: 180 }}
          />
        </div>
        {error && <p className="alert alert-error" style={{ marginTop: 12 }}>{error}</p>}
        <div className="btn-row" style={{ marginTop: 20 }}>
          <a className="btn btn-primary" href={href} target="_blank" rel="noopener noreferrer" aria-disabled={!message}>
            <ExternalLink size={15} aria-hidden="true" /> Send on WhatsApp
          </a>
          <button className="btn btn-secondary" onClick={onClose}>Close</button>
        </div>
      </section>
    </div>,
    document.body,
  );
}
