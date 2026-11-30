import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "../api/client";
import { PatientFormDialog } from "./PatientFormDialog";

vi.mock("../api/client", () => ({
  api: {
    createPatient: vi.fn(),
    updatePatient: vi.fn(),
  },
}));

const createPatient = vi.mocked(api.createPatient);

describe("PatientFormDialog", () => {
  beforeEach(() => {
    createPatient.mockReset();
  });

  afterEach(() => {
    cleanup();
  });

  it("does not submit without a name", () => {
    render(<PatientFormDialog onClose={() => undefined} onSaved={() => undefined} />);
    expect(screen.getByRole("button", { name: "Add patient" })).toBeDisabled();
  });

  it("sends only entered facts and returns the saved patient", async () => {
    const saved = {
      id: 9,
      name: "New Patient",
      age_years: 34,
      weight_kg: null,
      sex: null,
      phone: null,
      preferred_language: "hi" as const,
      allergies: ["Penicillin"],
      active_medicines: [],
      is_synthetic: true,
      is_demo: false,
    };
    createPatient.mockResolvedValue(saved);
    const onSaved = vi.fn();

    render(<PatientFormDialog onClose={() => undefined} onSaved={onSaved} />);
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "New Patient" } });
    fireEvent.change(screen.getByLabelText("Age (years)"), { target: { value: "34" } });
    fireEvent.change(screen.getByLabelText("Preferred language"), { target: { value: "hi" } });

    const allergyInput = screen.getByLabelText("Add allergies");
    fireEvent.change(allergyInput, { target: { value: "Penicillin" } });
    fireEvent.keyDown(allergyInput, { key: "Enter" });

    fireEvent.click(screen.getByRole("button", { name: "Add patient" }));

    await waitFor(() => expect(onSaved).toHaveBeenCalledWith(saved));
    expect(createPatient).toHaveBeenCalledWith(
      expect.objectContaining({
        name: "New Patient",
        age_years: 34,
        weight_kg: null,
        preferred_language: "hi",
        allergies: ["Penicillin"],
        active_medicines: [],
      }),
    );
  });
});
