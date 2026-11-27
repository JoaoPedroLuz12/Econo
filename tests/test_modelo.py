"""Testes do motor sem a calculadora: um dublê aplica a alíquota informada sobre a base."""

import unittest
from decimal import Decimal

from simulador_rtc.calculadora import ResultadoItem
from simulador_rtc.modelo import (Contexto, Produto, Simulador, composicao_insumo, composicao_st_monofasico,
                                  resumo_mensal)
from simulador_rtc.transicao import CENARIOS, cronograma

D = lambda v: Decimal(str(round(v, 2)))  # noqa: E731


class CalculadoraFalsa:
    """Imita a calculadora: base = valor − ICMS − ISS (− PIS/COFINS em 2026); CBS/IBS = alíquota × base."""

    def classificacao(self, cclasstrib, data):
        red = 60.0 if cclasstrib == "200028" else 0.0
        return {"percentualReducaoCbs": red, "percentualReducaoIbsUf": red, "percentualReducaoIbsMun": red}

    def ncm(self, ncm, data):
        return {"subitem": "teste <i>x</i>"}

    def nbs(self, nbs, data):
        return {"descricao": "serviço"}

    def base_nfe(self, ano, tipo, v_prod, v_icms=0, v_pis=0, v_cofins=0):
        return Decimal(str(v_prod - (v_icms if ano <= 2032 else 0) - ((v_pis + v_cofins) if ano == 2026 else 0)))

    def base_nfse(self, ano, v_serv, v_iss=0, v_pis=0, v_cofins=0):
        return Decimal(str(v_serv - (v_iss if ano <= 2032 else 0) - ((v_pis + v_cofins) if ano == 2026 else 0)))

    def calcular(self, ano, uf, municipio, itens, aliquotas):
        if aliquotas is None:
            aliquotas = {"cbs": 0.9, "ibsEstadual": 0.1, "ibsMunicipal": 0.0}
        out = []
        for it in itens:
            red = 0.4 if it["cClassTrib"] == "200028" else 1.0
            b = it["baseCalculo"]
            out.append(ResultadoItem(
                estado="CALCULO_SIMULADO", vBC=D(b),
                vCBS=D(b * aliquotas["cbs"] * red / 100),
                vIBSUF=D(b * aliquotas["ibsEstadual"] * red / 100),
                vIBSMun=D(b * aliquotas["ibsMunicipal"] * red / 100),
            ))
        return out


def pneu(**kw):
    base = dict(nome="Pneu", tipo="bem", ncm="40111000", preco=400.0, custo=270.0, volume_mensal=10,
                composicao=composicao_st_monofasico(ipi=9.75, icms=18, mva=42, pis_cofins_mono=11.5))
    base.update(kw)
    return Produto(**base)


def servico(**kw):
    base = dict(nome="Alinhamento", tipo="servico", nbs="120013110", preco=120.0, custo=12.0, volume_mensal=10,
                iss_venda=0.05, pis_cofins_venda=0.0365, composicao=composicao_insumo(icms=18, pis_cofins=9.25))
    base.update(kw)
    return Produto(**base)


def simular(produtos, cenario="trava-26-5"):
    return Simulador(CalculadoraFalsa(), Contexto("SP", 3550308, CENARIOS[cenario])).simular(produtos)


class TesteTransicao(unittest.TestCase):
    def test_cronograma(self):
        anos = {a.ano: a for a in cronograma(CENARIOS["trava-26-5"])}
        self.assertTrue(anos[2026].ano_teste)
        self.assertEqual(anos[2027].pis_cofins, 0)
        self.assertAlmostEqual(anos[2027].cbs, 8.7)
        self.assertAlmostEqual(anos[2027].ibs_uf + anos[2027].ibs_mun, 0.1)
        self.assertEqual([anos[a].icms for a in range(2028, 2034)], [1, 0.9, 0.8, 0.7, 0.6, 0])
        self.assertAlmostEqual(anos[2030].ibs_uf + anos[2030].ibs_mun, 17.7 * 0.2)
        self.assertAlmostEqual(anos[2033].cbs_ibs, 26.5)


class TesteComposicao(unittest.TestCase):
    def test_st_monofasico(self):
        c = composicao_st_monofasico(ipi=10, icms=18, mva=40, pis_cofins_mono=11.5)
        # Pf = 1; IPI 0,10; ICMS total = 0,18 × 1,1 × 1,4 = 0,2772; custo = 1 + 0,1 + 0,0972 = 1,1972
        self.assertAlmostEqual(c.ipi, 0.1 / 1.1972, places=6)
        self.assertAlmostEqual(c.icms_nao_recuperavel, 0.2772 / 1.1972, places=6)
        self.assertAlmostEqual(c.pis_cofins_nao_recuperavel, 0.115 / 1.1972, places=6)


class TesteMotor(unittest.TestCase):
    def test_2026_nao_muda_preco_nem_margem(self):
        (rp,) = simular([pneu()])
        r = next(x for x in rp.serie("manter_margem") if x.ano == 2026)
        self.assertAlmostEqual(r.preco, 400.0, places=2)
        self.assertAlmostEqual(r.margem, rp.produto.margem_hoje, places=6)
        self.assertGreater(r.cbs, 0)  # destacado, mas não cobrado

    def test_2033_preco_e_valor_liquido_mais_margem_mais_iva(self):
        (rp,) = simular([pneu()])
        p = rp.produto
        r = rp.serie("manter_margem")[-1]
        esperado = (p.custo_liquido + p.margem_hoje) * 1.265
        self.assertAlmostEqual(r.preco, esperado, delta=0.02)
        self.assertAlmostEqual(r.carga_cadeia, 0.265 / 1.265, places=3)
        # a loja recolhe a alíquota sobre o próprio valor agregado
        self.assertAlmostEqual(r.recolhimento_loja, p.margem_hoje * 0.265, delta=0.03)

    def test_manter_margem_preserva_margem_todo_ano(self):
        for rp in simular([pneu(), servico()]):
            for r in rp.serie("manter_margem"):
                self.assertAlmostEqual(r.margem, rp.produto.margem_hoje, places=6, msg=f"{rp.produto.nome} {r.ano}")

    def test_manter_preco_preserva_preco(self):
        for rp in simular([pneu(), servico()]):
            for r in rp.serie("manter_preco"):
                self.assertAlmostEqual(r.preco, rp.produto.preco, delta=0.02)

    def test_servico_com_pouco_insumo_fica_mais_caro(self):
        (rp,) = simular([servico()])
        self.assertGreater(rp.serie("manter_margem")[-1].variacao_preco, 0.10)

    def test_reducao_de_aliquota(self):
        cheio, reduzido = simular([servico(), servico(nome="Educação", cclasstrib="200028")])
        self.assertLess(reduzido.serie("manter_margem")[-1].preco, cheio.serie("manter_margem")[-1].preco)
        self.assertAlmostEqual(reduzido.aliquota_efetiva[2033], 0.265 * 0.4, places=6)

    def test_cliente_empresa_credita_cbs_ibs(self):
        (rp,) = simular([pneu(cliente="empresa")])
        r = rp.serie("manter_margem")[-1]
        self.assertAlmostEqual(r.custo_cliente_empresa, r.preco - r.cbs - r.ibs, places=6)

    def test_resumo_mensal(self):
        rps = simular([pneu(), servico()])
        m = resumo_mensal(rps, "manter_margem")
        self.assertEqual(m[0]["ano"], 2025)
        self.assertAlmostEqual(m[0]["faturamento"], 400 * 10 + 120 * 10)
        self.assertAlmostEqual(m[-1]["margem"], m[0]["margem"], places=4)

    def test_valida_entrada(self):
        with self.assertRaises(ValueError):
            Produto(nome="x", tipo="bem", preco=1, custo=1)
        with self.assertRaises(ValueError):
            Produto(nome="x", tipo="servico", preco=1, custo=1)


if __name__ == "__main__":
    unittest.main()
