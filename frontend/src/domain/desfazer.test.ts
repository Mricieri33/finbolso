import { describe, expect, it } from "vitest";
import { trocarIdNoHistorico, type Passo } from "./desfazer";

describe("trocarIdNoHistorico", () => {
  it("troca o id em todos os passos, inclusive na ordem salva", () => {
    const passos: Passo[] = [{ tipo: "criou", id: 1 }, { tipo: "criou", id: 2 }, { tipo: "ordenou", antes: [2, 1] }];
    expect(trocarIdNoHistorico(passos, 1, 9)).toEqual([
      { tipo: "criou", id: 9 }, { tipo: "criou", id: 2 }, { tipo: "ordenou", antes: [2, 9] },
    ]);
  });
});
