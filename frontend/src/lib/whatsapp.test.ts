import { describe, expect, it } from "vitest";
import { buildWhatsAppUrl } from "./whatsapp";

describe("buildWhatsAppUrl", () => {
  it("strips formatting and encodes the message", () => {
    const url = buildWhatsAppUrl("+91 90000 00001", "Take medicine after food");
    expect(url).toBe("https://wa.me/919000000001?text=Take%20medicine%20after%20food");
  });
});
