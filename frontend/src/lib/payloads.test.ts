import { describe, expect, it } from "vitest";
import { buildPatch } from "../features/products/ProductDetailPage";
import { buildCreatePayload } from "../features/quotations/shared";
import type { Product } from "../api/types";

const product = { id: "p", reference: "R1", family: "F", section: null, name: "N", unit: "pc", mrp: "100.00", gst_rate: "0.00", specs: { Amp: "20 A", Pole: 2 } } as unknown as Product;
const form = (o = {}) => ({ reference: "R1", family: "F", section: "", name: "N", unit: "pc", mrp: "100.00", gst: "0.00", specs: [{ id: 1, key: "Amp", value: "20 A" }, { id: 2, key: "Pole", value: "2" }], ...o });

describe("buildPatch", () => {
  it("sends nothing when untouched (specs with non-string values included)", () => expect(buildPatch(product, form())).toEqual({}));
  it("sends only changed fields, null for clears, and keeps 0 distinct from blank", () => {
    expect(buildPatch(product, form({ mrp: "100", name: "  New  name ", family: "", gst: "" }))).toEqual({ name: "New name", family: null, gst_rate: null });
    expect(buildPatch(product, form({ gst: "0" }))).toEqual({});
  });
  it("replaces the whole specs map when edited", () => {
    expect(buildPatch(product, form({ specs: [{ id: 1, key: "Amp", value: "32 A" }] }))).toEqual({ specs: { Amp: "32 A" } });
  });
});
describe("buildCreatePayload", () => {
  it("normalizes GSTIN and omits blank optionals and automatic supply type", () => {
    const p = buildCreatePayload({ name: " Acme  Ltd ", address: "", gstin: " 27abcde1234f1z5", supply: "", discount: "" }, [{ productId: "x", quantity: " 2 ", unit: "" }]);
    expect(p).toEqual({ customer_name: "Acme Ltd", customer_gstin: "27ABCDE1234F1Z5", lines: [{ product_id: "x", quantity: "2" }] });
  });
  it("includes explicit supply type, unit and discount", () => {
    const p = buildCreatePayload({ name: "A", address: "Road 1", gstin: "", supply: "inter_state", discount: "5" }, [{ productId: "x", quantity: "1.5", unit: "m" }]);
    expect(p.supply_type).toBe("inter_state"); expect(p.lines[0]).toEqual({ product_id: "x", quantity: "1.5", unit: "m" });
    expect(p.discount_percent).toBe("5");
  });
});
