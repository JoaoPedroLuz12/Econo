"""Motor do simulador de impacto da reforma por produto.

Ideia central
-------------
Para cada produto, o preço de hoje é decomposto em três partes:

    preço = valor líquido do fornecedor (N) + margem da loja (M) + tributos da cadeia

N é o que sobra do custo de compra depois de tirar todos os tributos embutidos nele
(ICMS, ICMS-ST, IPI, PIS/COFINS). A hipótese do simulador é que o fornecedor mantém N e
apenas troca os tributos antigos pelos novos, ano a ano, conforme o cronograma.

Para cada ano de 2026 a 2033 o simulador responde duas perguntas:

- **manter margem**: qual preço preserva a margem em reais da loja?
- **manter preço**: se a loja não mexer no preço, o que acontece com a margem?

A CBS e o IBS de cada venda são calculados pela calculadora oficial da Receita Federal
(base de cálculo unificada + cálculo do regime geral). O motor só faz a álgebra em volta.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from .calculadora import Calculadora
from .transicao import ANO_BASE, Ano, Cenario, cronograma


# ---------------------------------------------------------------------------------------
# Entrada
# ---------------------------------------------------------------------------------------
@dataclass
class ComposicaoCusto:
    """Tributos embutidos no custo de compra, como fração do custo (0,10 = 10%)."""

    icms_nao_recuperavel: float = 0.0  # ICMS-ST e ICMS que a loja não credita
    icms_recuperavel: float = 0.0  # ICMS destacado que a loja credita (quando não há ST)
    ipi: float = 0.0
    pis_cofins_nao_recuperavel: float = 0.0  # monofásico do fabricante, ou cumulativo
    pis_cofins_recuperavel: float = 0.0  # crédito do não cumulativo (lucro real)

    @property
    def total(self) -> float:
        return (self.icms_nao_recuperavel + self.icms_recuperavel + self.ipi
                + self.pis_cofins_nao_recuperavel + self.pis_cofins_recuperavel)


def composicao_st_monofasico(ipi: float, icms: float, mva: float, pis_cofins_mono: float) -> ComposicaoCusto:
    """Mercadoria que chega à revenda com ICMS-ST, IPI e PIS/COFINS monofásico (pneus, autopeças).

    Parâmetros em %. Sobre o valor da nota do fabricante (Pf, com o ICMS próprio e o
    PIS/COFINS dentro do preço):
        IPI        = ipi × Pf
        base ST    = (Pf + IPI) × (1 + MVA)
        ICMS total = icms × base ST          (próprio do fabricante + ST)
        custo loja = Pf + IPI + (ICMS total − ICMS próprio)
    """
    ipi, icms, mva, pc = ipi / 100, icms / 100, mva / 100, pis_cofins_mono / 100
    pf = 1.0
    v_ipi = ipi * pf
    icms_total = icms * (pf + v_ipi) * (1 + mva)
    custo = pf + v_ipi + (icms_total - icms * pf)
    return ComposicaoCusto(
        icms_nao_recuperavel=icms_total / custo,
        ipi=v_ipi / custo,
        pis_cofins_nao_recuperavel=pc * pf / custo,
    )


def composicao_insumo(icms: float = 0, pis_cofins: float = 0, ipi: float = 0,
                      credita_icms: bool = False, credita_pis_cofins: bool = False) -> ComposicaoCusto:
    """Insumo comprado de fornecedor do regime normal (ICMS e PIS/COFINS por dentro). Em %."""
    icms, pis_cofins, ipi = icms / 100, pis_cofins / 100, ipi / 100
    # nota = preço com ICMS/PIS/COFINS por dentro; IPI por fora
    custo = 1.0 + ipi
    c = ComposicaoCusto(ipi=ipi / custo)
    if credita_icms:
        c.icms_recuperavel = icms / custo
    else:
        c.icms_nao_recuperavel = icms / custo
    if credita_pis_cofins:
        c.pis_cofins_recuperavel = pis_cofins / custo
    else:
        c.pis_cofins_nao_recuperavel = pis_cofins / custo
    return c


@dataclass
class Produto:
    nome: str
    tipo: str  # "bem" ou "servico"
    preco: float  # preço de venda hoje, por unidade
    custo: float  # custo de compra hoje (insumos, no caso de serviço), por unidade
    ncm: str | None = None
    nbs: str | None = None
    cst: str = "000"
    cclasstrib: str = "000001"
    unidade: str = "UN"
    volume_mensal: float = 0.0
    cliente: str = "consumidor"  # "consumidor" (NFC-e) ou "empresa" (NF-e, toma crédito)
    # Tributos sobre a venda hoje, em fração do preço
    icms_venda: float = 0.0  # 0 quando o ICMS já veio retido por ST
    pis_cofins_venda: float = 0.0  # 0 no monofásico; 0,0365 cumulativo; 0,0925 não cumulativo
    iss_venda: float = 0.0
    composicao: ComposicaoCusto = field(default_factory=ComposicaoCusto)
    observacao: str = ""

    def __post_init__(self):
        if self.tipo not in ("bem", "servico"):
            raise ValueError(f"{self.nome}: tipo deve ser 'bem' ou 'servico'")
        if self.tipo == "bem" and not self.ncm:
            raise ValueError(f"{self.nome}: bem precisa de NCM")
        if self.tipo == "servico" and not self.nbs:
            raise ValueError(f"{self.nome}: serviço precisa de NBS")
        if self.composicao.total >= 1:
            raise ValueError(f"{self.nome}: tributos no custo somam 100% ou mais")

    # --- Hoje ------------------------------------------------------------------------------
    @property
    def custo_liquido(self) -> float:
        """N: custo de compra sem nenhum tributo embutido."""
        return self.custo * (1 - self.composicao.total)

    def creditos_hoje(self) -> float:
        c = self.composicao
        cred = 0.0
        if self.icms_venda > 0:
            cred += self.custo * c.icms_recuperavel
        if self.pis_cofins_venda > 0:
            cred += self.custo * c.pis_cofins_recuperavel
        return cred

    def tributos_venda_hoje(self) -> float:
        return self.preco * (self.icms_venda + self.pis_cofins_venda + self.iss_venda)

    @property
    def margem_hoje(self) -> float:
        return self.preco - self.custo - (self.tributos_venda_hoje() - self.creditos_hoje())


# ---------------------------------------------------------------------------------------
# Saída
# ---------------------------------------------------------------------------------------
@dataclass
class ResultadoAno:
    ano: int
    estrategia: str  # "hoje", "manter_margem", "manter_preco"
    preco: float  # o que o cliente paga (com CBS/IBS por fora)
    valor_operacao: float  # preço sem CBS/IBS (vProd / vServ)
    base_cbs_ibs: float
    cbs: float
    ibs: float
    icms: float  # ICMS devido pela loja na venda (débito − crédito)
    pis_cofins: float
    iss: float
    custo_compra: float  # quanto a loja paga ao fornecedor
    credito_cbs_ibs_compra: float
    custo_efetivo: float  # custo de compra menos todos os créditos
    margem: float
    carga_cadeia: float  # todos os tributos da cadeia / preço
    recolhimento_loja: float  # tributos que a loja recolhe (líquido de créditos)
    custo_cliente_empresa: float  # preço menos o crédito de CBS/IBS de um cliente do regime regular
    variacao_preco: float = 0.0
    variacao_margem: float = 0.0
    estado_api: str = ""
    memoria: dict = field(default_factory=dict)
    ano_teste: bool = False


@dataclass
class ResultadoProduto:
    produto: Produto
    hoje: ResultadoAno
    anos: list[ResultadoAno]
    aliquota_efetiva: dict[int, float]  # CBS+IBS efetiva por ano, depois de reduções
    reducao: dict
    descricao_codigo: str = ""

    def serie(self, estrategia: str) -> list[ResultadoAno]:
        return [r for r in self.anos if r.estrategia == estrategia]

    def para_dict(self) -> dict:
        p = asdict(self.produto)
        return {
            "produto": p,
            "custo_liquido": self.produto.custo_liquido,
            "descricao_codigo": self.descricao_codigo,
            "reducao": self.reducao,
            "aliquota_efetiva": self.aliquota_efetiva,
            "hoje": asdict(self.hoje),
            "anos": [asdict(r) for r in self.anos],
        }


@dataclass
class Contexto:
    uf: str
    municipio: int
    cenario: Cenario


# ---------------------------------------------------------------------------------------
# Motor
# ---------------------------------------------------------------------------------------
class Simulador:
    def __init__(self, calc: Calculadora, contexto: Contexto):
        self.calc = calc
        self.ctx = contexto
        self.anos = cronograma(contexto.cenario)

    # --- dados oficiais -------------------------------------------------------------------
    def _reducao(self, p: Produto, ano: int) -> dict:
        ct = self.calc.classificacao(p.cclasstrib, f"{ano}-06-15")
        return {
            "cbs": float(ct.get("percentualReducaoCbs") or 0),
            "ibs_uf": float(ct.get("percentualReducaoIbsUf") or 0),
            "ibs_mun": float(ct.get("percentualReducaoIbsMun") or 0),
            "descricao": ct.get("descricaoTratamentoTributario", ""),
        }

    def _aliq_efetiva(self, a: Ano, red: dict) -> float:
        return (a.cbs * (1 - red["cbs"] / 100) + a.ibs_uf * (1 - red["ibs_uf"] / 100)
                + a.ibs_mun * (1 - red["ibs_mun"] / 100)) / 100

    def _descricao(self, p: Produto) -> str:
        try:
            if p.ncm:
                d = self.calc.ncm(p.ncm, "2027-06-15")
                return re.sub(r"<[^>]+>", "", d.get("subitem") or d.get("posicao") or "")
            d = self.calc.nbs(p.nbs, "2027-06-15")
            return d.get("descricao") or ""
        except Exception:  # noqa: BLE001 - descrição é só informativa
            return ""

    # --- álgebra --------------------------------------------------------------------------
    def _lado_compra(self, p: Produto, a: Ano, r: float) -> dict:
        """O que a loja paga ao fornecedor no ano e quanto recupera de crédito."""
        c, C0, N = p.composicao, p.custo, p.custo_liquido
        icms_nr = C0 * c.icms_nao_recuperavel * a.icms
        icms_r = C0 * c.icms_recuperavel * a.icms
        ipi = C0 * c.ipi * a.ipi
        pc_nr = C0 * c.pis_cofins_nao_recuperavel * a.pis_cofins
        pc_r = C0 * c.pis_cofins_recuperavel * a.pis_cofins
        # O fornecedor cobra CBS/IBS por fora sobre o valor sem ICMS/IPI/PIS/COFINS.
        # Hipótese: o insumo tem o mesmo tratamento (cClassTrib) do item vendido.
        cbs_ibs = 0.0 if a.ano_teste else round(N * r, 2)
        custo_compra = N + icms_nr + icms_r + ipi + pc_nr + pc_r + cbs_ibs
        credito_icms = icms_r if p.icms_venda > 0 else 0.0
        credito_pc = pc_r if p.pis_cofins_venda > 0 and a.pis_cofins > 0 else 0.0
        creditos = credito_icms + credito_pc + cbs_ibs
        return {
            "custo_compra": custo_compra,
            "credito_cbs_ibs": cbs_ibs,
            "credito_icms": credito_icms,
            "credito_pc": credito_pc,
            "custo_efetivo": custo_compra - creditos,
        }

    def _aliquotas_venda(self, p: Produto, a: Ano) -> tuple[float, float, float]:
        return p.icms_venda * a.icms, p.pis_cofins_venda * a.pis_cofins, p.iss_venda * a.iss

    def _fator_base(self, p: Produto, a: Ano, ai: float, ap: float, ass: float) -> float:
        # Fração do valor da operação que vira base de CBS/IBS (estimativa para resolver o preço;
        # o valor exato vem do endpoint oficial de base unificada).
        k = 1.0 - (ai if p.tipo == "bem" else 0) - (ass if p.tipo == "servico" else 0)
        if a.ano == 2026:
            k -= ap
        return k

    def _base_oficial(self, p: Produto, a: Ano, v: float, ai: float, ap: float, ass: float) -> float:
        pis, cofins = v * ap * 0.18, v * ap * 0.82  # divisão só para preencher os dois campos
        if p.tipo == "bem":
            tipo_doc = 65 if p.cliente == "consumidor" else 55
            return float(self.calc.base_nfe(a.ano, tipo_doc, round(v, 2), round(v * ai, 2), round(pis, 2), round(cofins, 2)))
        return float(self.calc.base_nfse(a.ano, round(v, 2), round(v * ass, 2), round(pis, 2), round(cofins, 2)))

    # --- simulação ------------------------------------------------------------------------
    def simular(self, produtos: list[Produto]) -> list[ResultadoProduto]:
        resultados = []
        reducoes = {}
        for p in produtos:
            reducoes[p.nome] = {a.ano: self._reducao(p, a.ano) for a in self.anos}

        # 1) álgebra: valor da operação e base em cada ano e estratégia
        planos: list[tuple[Produto, Ano, str, float, dict, float, float]] = []
        for p in produtos:
            for a in self.anos:
                red = reducoes[p.nome][a.ano]
                r = self._aliq_efetiva(a, red)
                ai, ap, ass = self._aliquotas_venda(p, a)
                compra = self._lado_compra(p, a, r)
                k = self._fator_base(p, a, ai, ap, ass)
                r_preco = 0.0 if a.ano_teste else r
                # manter margem: v·(1−ai−ap−ass) − custo_efetivo = M0
                v_margem = (p.margem_hoje + compra["custo_efetivo"]) / (1 - ai - ap - ass)
                # manter preço: v·(1 + r·k) = P0
                v_preco = p.preco / (1 + r_preco * k)
                for estrategia, v in (("manter_margem", v_margem), ("manter_preco", v_preco)):
                    base = self._base_oficial(p, a, v, ai, ap, ass)
                    planos.append((p, a, estrategia, v, compra, base, r))

        # 2) CBS/IBS oficial: uma chamada por ano com todos os itens daquele ano
        oficiais: dict[int, object] = {}
        for a in self.anos:
            idx = [i for i, pl in enumerate(planos) if pl[1].ano == a.ano]
            itens = []
            for i in idx:
                p, _, _, _, _, base, _ = planos[i]
                itens.append({"ncm": p.ncm, "nbs": p.nbs if not p.ncm else None, "cst": p.cst,
                              "cClassTrib": p.cclasstrib, "baseCalculo": round(base, 2),
                              "quantidade": 1, "unidade": p.unidade})
            aliq = ({"cbs": a.cbs, "ibsEstadual": a.ibs_uf, "ibsMunicipal": a.ibs_mun}
                    if a.informar_aliquotas else None)
            res = self.calc.calcular(a.ano, self.ctx.uf, self.ctx.municipio, itens, aliq)
            for i, ri in zip(idx, res):
                oficiais[i] = ri

        # 3) monta os resultados
        por_produto: dict[str, list[ResultadoAno]] = {p.nome: [] for p in produtos}
        for i, (p, a, estrategia, v, compra, base, r) in enumerate(planos):
            ofi = oficiais[i]
            if not ofi.ok:
                erros = "; ".join(f"{e.get('code')}: {e.get('detail')}" for e in ofi.erros)
                raise ValueError(f"{p.nome} ({a.ano}): a calculadora rejeitou o item — {erros}")
            cbs, ibs = float(ofi.vCBS), float(ofi.vIBS)
            ai, ap, ass = self._aliquotas_venda(p, a)
            icms = v * ai - compra["credito_icms"]
            pc = v * ap - compra["credito_pc"]
            iss = v * ass
            if a.ano_teste:
                # destacado e compensado/dispensado: não entra no preço nem no caixa
                preco = v
                cbs_ibs_recolher = 0.0
            else:
                preco = v + cbs + ibs
                cbs_ibs_recolher = cbs + ibs - compra["credito_cbs_ibs"]
            margem = v * (1 - ai - ap - ass) - compra["custo_efetivo"]
            carga = (preco - p.custo_liquido - margem) / preco
            por_produto[p.nome].append(ResultadoAno(
                ano=a.ano, estrategia=estrategia, preco=preco, valor_operacao=v, base_cbs_ibs=float(ofi.vBC),
                cbs=cbs, ibs=ibs, icms=icms, pis_cofins=pc, iss=iss,
                custo_compra=compra["custo_compra"], credito_cbs_ibs_compra=compra["credito_cbs_ibs"],
                custo_efetivo=compra["custo_efetivo"], margem=margem, carga_cadeia=carga,
                recolhimento_loja=icms + pc + iss + cbs_ibs_recolher,
                custo_cliente_empresa=preco - (0.0 if a.ano_teste else cbs + ibs),
                variacao_preco=preco / p.preco - 1,
                variacao_margem=(margem / p.margem_hoje - 1) if p.margem_hoje else 0.0,
                estado_api=ofi.estado, memoria=ofi.memoria, ano_teste=a.ano_teste,
            ))

        for p in produtos:
            resultados.append(ResultadoProduto(
                produto=p,
                hoje=self._hoje(p),
                anos=por_produto[p.nome],
                aliquota_efetiva={a.ano: self._aliq_efetiva(a, reducoes[p.nome][a.ano]) for a in self.anos},
                reducao=reducoes[p.nome][2033],
                descricao_codigo=self._descricao(p),
            ))
        return resultados

    def _hoje(self, p: Produto) -> ResultadoAno:
        icms = p.preco * p.icms_venda - (p.custo * p.composicao.icms_recuperavel if p.icms_venda else 0)
        pc = p.preco * p.pis_cofins_venda - (p.custo * p.composicao.pis_cofins_recuperavel if p.pis_cofins_venda else 0)
        iss = p.preco * p.iss_venda
        return ResultadoAno(
            ano=ANO_BASE, estrategia="hoje", preco=p.preco, valor_operacao=p.preco, base_cbs_ibs=0, cbs=0, ibs=0,
            icms=icms, pis_cofins=pc, iss=iss, custo_compra=p.custo, credito_cbs_ibs_compra=0,
            custo_efetivo=p.custo - p.creditos_hoje(), margem=p.margem_hoje,
            carga_cadeia=(p.preco - p.custo_liquido - p.margem_hoje) / p.preco,
            recolhimento_loja=icms + pc + iss, custo_cliente_empresa=p.preco,
        )


def resumo_mensal(resultados: list[ResultadoProduto], estrategia: str) -> list[dict]:
    """Soma, para cada ano, faturamento, margem e tributos recolhidos pela loja no mês."""
    linhas = []
    anos = [ANO_BASE] + sorted({r.ano for rp in resultados for r in rp.anos})
    for ano in anos:
        fat = marg = rec = cbs_ibs = 0.0
        for rp in resultados:
            vol = rp.produto.volume_mensal
            r = rp.hoje if ano == ANO_BASE else next(x for x in rp.anos if x.ano == ano and x.estrategia == estrategia)
            fat += r.preco * vol
            marg += r.margem * vol
            rec += r.recolhimento_loja * vol
            if not r.ano_teste:
                cbs_ibs += (r.cbs + r.ibs - r.credito_cbs_ibs_compra) * vol
        linhas.append({"ano": ano, "faturamento": fat, "margem": marg, "recolhimento": rec, "cbs_ibs_liquido": cbs_ibs})
    return linhas
