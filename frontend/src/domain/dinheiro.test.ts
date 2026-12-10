import { describe, expect, it } from "vitest";
import { itensValidos, MAX_CENTAVOS, somarCentavos } from "./dinheiro";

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

describe("itensValidos", () => {
  it("mantém o histórico que bate com o valor", () => {
    expect(itensValidos([1000, 2000], 3000)).toEqual([1000, 2000]);
  });
  it("descarta o histórico se o valor foi trocado", () => {
    expect(itensValidos([1000, 2000], 500)).toEqual([]);
  });
});
