/** Conta de compra parcelada, em centavos. Regras puras, sem DOM. */
export interface Parcelamento {
  numero: number; // parcela paga agora (0 = nenhuma)
  quantidade: number; // total de parcelas (0 = não informado)
  total: number; // valor total da compra (0 = não informado)
}

export const valorDaParcela = (total: number, quantidade: number): number => Math.round(total / quantidade);

/** Quanto já foi pago e quanto falta. Na última parcela o pago é o total (sem sobra de centavos). */
export function situacaoParcelas({ numero, quantidade, total }: Parcelamento): { pago: number; falta: number } | null {
  if (!numero || !quantidade || !total) return null;
  const pago = numero >= quantidade ? total : Math.min(total, valorDaParcela(total, quantidade) * numero);
  return { pago, falta: total - pago };
}
