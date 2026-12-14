import { describe, expect, it } from "vitest";
import { formatInr, formatGst, formatQty } from "./format";
import { groupFolders, normalizeManufacturer } from "./manufacturer";
import { decimalError, gstinError, normalizeGstin, quantityError } from "./validation";
import type { Catalog } from "../api/types";

describe("formatInr", () => {
  it("uses Indian grouping without floats", () => {
    expect(formatInr("1234567.5")).toBe("₹12,34,567.50");
    expect(formatInr("999")).toBe("₹999.00");
    expect(formatInr("100000")).toBe("₹1,00,000.00");
    expect(formatInr("-1234.567")).toBe("-₹1,234.56");
    expect(formatInr("12345678901234567.89")).toBe("₹12,34,56,78,90,12,34,567.89");
  });
  it("handles missing values", () => expect(formatInr(null)).toBe("—"));
});
describe("gst and qty", () => {
  it("keeps null distinct from zero", () => {
    expect(formatGst(null)).toBe("Not set");
    expect(formatGst("0.00")).toBe("0%");
    expect(formatGst("18.00")).toBe("18%");
    expect(formatQty("10.000")).toBe("10");
    expect(formatQty("2.500")).toBe("2.5");
  });
});
describe("manufacturer folders", () => {
  const c = (id: string, m: string) => ({ id, manufacturer_name: m } as Catalog);
  it("normalizes and keeps first spelling", () => {
    expect(normalizeManufacturer("  Acme   Electric ")).toBe("acme electric");
    const f = groupFolders([c("1", "Acme  Electric"), c("2", "ACME electric"), c("3", "Other")]);
    expect(f).toHaveLength(2);
    expect(f[0].name).toBe("Acme Electric");
    expect(f[0].catalogs).toHaveLength(2);
  });
});
describe("validation", () => {
  it("validates GSTIN format", () => {
    expect(gstinError("27ABCDE1234F1Z5")).toBeNull();
    expect(gstinError("27abcde1234f1z5")).toBeNull();
    expect(gstinError("bad")).not.toBeNull();
    expect(normalizeGstin(" 27abcde1234f1z5 ")).toBe("27ABCDE1234F1Z5");
  });
  it("validates decimals", () => {
    expect(quantityError("1.2345")).toMatch(/at most 3/);
    expect(quantityError("0")).toMatch(/greater than 0/);
    expect(quantityError("")).toMatch(/required/);
    expect(quantityError("12.5")).toBeNull();
    expect(decimalError("101", { label: "GST", maxFrac: 2, max: 100 })).toMatch(/at most 100/);
  });
});
