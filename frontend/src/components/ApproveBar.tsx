import { FileDown, MessageCircle } from "lucide-react";
import { VoiceHint } from "./VoiceHint";

export function ApproveBar({
  openCount,
  approvedAt,
  onApprove,
  onPrintEmr,
  onPrintCard,
  onWhatsApp,
}: {
  openCount: number;
  approvedAt: string | null;
  onApprove: () => void;
  onPrintEmr: () => void;
  onPrintCard: () => void;
  onWhatsApp: () => void;
}) {
  const approved = Boolean(approvedAt);
  return (
    <section className="card" aria-label="Approval and outputs">
      <div className="row-between" style={{ flexWrap: "wrap" }}>
        <div>
          <p className="eyebrow">Approval</p>
          <h2 style={{ marginTop: 4 }}>
            {approved ? "Approved by Dr. Demo" : openCount ? `${openCount} issue${openCount === 1 ? "" : "s"} to resolve` : "Ready for review"}
          </h2>
          <p className="lede" style={{ marginTop: 4 }}>
            {approved
              ? "The note is read-only. Patient outputs are available."
              : "Approval is explicit and stays disabled while blocking issues are open."}
          </p>
        </div>
        <div className="btn-row">
          {!approved && (
            <>
              <button className="btn btn-primary" disabled={openCount > 0} onClick={onApprove}>
                Review and approve
              </button>
              <VoiceHint command="approve" />
            </>
          )}
          {approved && (
            <>
              <button className="btn btn-secondary" onClick={onPrintEmr}>
                <FileDown size={15} aria-hidden="true" /> Export EMR (PDF)
              </button>
              <button className="btn btn-secondary" onClick={onPrintCard}>
                <FileDown size={15} aria-hidden="true" /> Export Care Card (PDF)
              </button>
              <button className="btn btn-primary" onClick={onWhatsApp}>
                <MessageCircle size={15} aria-hidden="true" /> Share on WhatsApp
              </button>
            </>
          )}
        </div>
      </div>
    </section>
  );
}
