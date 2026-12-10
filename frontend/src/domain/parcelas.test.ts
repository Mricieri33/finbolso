import { describe, expect, it } from "vitest";
import { situacaoParcelas, valorDaParcela } from "./parcelas";

describe("parcelas", () => {
  it("divide o total e soma o que já foi pago", () => {
    expect(valorDaParcela(120000, 10)).toBe(12000);
    expect(situacaoParcelas({ numero: 3, quantidade: 10, total: 120000 })).toEqual({ pago: 36000, falta: 84000 });
  });
  it("na última parcela não sobra centavo", () => {
    expect(situacaoParcelas({ numero: 3, quantidade: 3, total: 10000 })).toEqual({ pago: 10000, falta: 0 });
  });
  it("sem todos os dados não calcula", () => {
    expect(situacaoParcelas({ numero: 3, quantidade: 0, total: 10000 })).toBeNull();
  });
});
