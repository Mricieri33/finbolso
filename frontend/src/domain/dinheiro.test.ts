import { describe, expect, it } from "vitest";
import { MAX_CENTAVOS, somarCentavos } from "./dinheiro";

describe("somarCentavos", () => {
  it("soma as parcelas", () => {
    expect(somarCentavos([1050, 2000, 5])).toBe(3055);
  });
  it("lista vazia vale zero", () => {
    expect(somarCentavos([])).toBe(0);
  });
  it("total acima do limite é recusado", () => {
    expect(somarCentavos([MAX_CENTAVOS, 1])).toBeNull();
  });
});
