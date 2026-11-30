import { useState } from "react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Medicine } from "../lib/api-types";
import { MedicineTable, medicineDraft, type MedicineDraft } from "./MedicineTable";

const medicine: Medicine = {
  id: "med_1",
  brand: "Pan-D",
  generic: null,
  strength: null,
  dose: "40 mg",
  frequency: "once daily",
  timing: "morning",
  duration: "5 days",
  corrected: null,
  correction_confirmed: false,
  source_segment_ids: [],
  source: "doctor_manual",
};

function Harness({
  onSaveEdit = () => undefined,
  onCancelEdit = () => undefined,
}: {
  onSaveEdit?: () => void;
  onCancelEdit?: () => void;
}) {
  const [editingMedicineId, setEditingMedicineId] = useState<string | null>(null);
  const [draft, setDraft] = useState<MedicineDraft | null>(null);

  return (
    <MedicineTable
      medicines={[medicine]}
      segments={[]}
      highlighted={[]}
      onSource={() => undefined}
      onEdit={(item) => {
        setEditingMedicineId(item.id);
        setDraft(medicineDraft(item));
      }}
      onRemove={() => undefined}
      readOnly={false}
      editingMedicineId={editingMedicineId}
      draft={draft}
      onDraftChange={setDraft}
      onSaveEdit={onSaveEdit}
      onCancelEdit={() => {
        setEditingMedicineId(null);
        onCancelEdit();
      }}
    />
  );
}

describe("MedicineTable", () => {
  afterEach(cleanup);

  it("opens the editor directly under the clicked medicine row", () => {
    render(<Harness />);

    expect(screen.queryByRole("group", { name: "Edit Pan-D" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Edit" }));

    const editor = screen.getByRole("group", { name: "Edit Pan-D" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(editor.closest("tr")?.previousElementSibling?.textContent).toContain("Pan-D");
    expect(screen.getByRole("button", { name: "Edit" })).toHaveAttribute("aria-expanded", "true");
  });

  it("closes the inline editor on outside click while keeping edited values", () => {
    const onCancelEdit = vi.fn();
    render(<Harness onCancelEdit={onCancelEdit} />);

    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    fireEvent.change(screen.getByLabelText("Dose"), { target: { value: "20 mg" } });
    expect((screen.getByLabelText("Dose") as HTMLInputElement).value).toBe("20 mg");

    fireEvent.mouseDown(document.body);
    expect(screen.queryByRole("group", { name: "Edit Pan-D" })).toBeNull();
    expect(onCancelEdit).toHaveBeenCalledTimes(1);
  });

  it("saves the edited draft from the inline editor", () => {
    const onSaveEdit = vi.fn();
    render(<Harness onSaveEdit={onSaveEdit} />);

    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    fireEvent.change(screen.getByLabelText("Duration"), { target: { value: "7 days" } });
    fireEvent.click(screen.getByRole("button", { name: "Save edit" }));

    expect(onSaveEdit).toHaveBeenCalledTimes(1);
  });
});
