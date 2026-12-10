/** Tipos de domínio. Espelham os modelos Pydantic do backend. Valores em centavos. */

export interface Lancamento {
  id: number;
  categoria: string;
  saida_centavos: number;
  entrada_centavos: number;
  ordem: number;
  /** Número da parcela paga; 0 ou ausente = sem parcela. */
  parcela?: number;
}

export type LancamentoEntrada = Pick<Lancamento, "categoria" | "saida_centavos" | "entrada_centavos" | "parcela">;

export interface Resumo {
  total_saidas: number;
  total_entradas: number;
  diferenca: number;
}

export interface Mes {
  ano_mes: string;
  copiado_de: string | null;
  criado_em: string;
}

export interface MesDetalhe extends Mes {
  lancamentos: Lancamento[];
  resumo: Resumo;
}

export interface ComparacaoMes {
  ano_mes: string;
  total_entradas: number;
  total_saidas: number;
  saldo: number;
}

export interface RespostaChat {
  resposta: string;
  intencao: string;
  dados: Record<string, unknown>;
  fonte: "regras" | "ia";
  aviso: string | null;
}

export interface CategoriaTotal {
  categoria: string;
  centavos: number;
}

export type SituacaoSaldo = "sobra" | "falta" | "zero";

export interface Usuario {
  id: number;
  email: string;
}
