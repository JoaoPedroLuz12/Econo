"""Cronograma da transição da Reforma Tributária do Consumo (EC 132/2023 e LC 214/2025).

Cada ano de 2026 a 2033 diz:
- quanto ainda resta dos tributos antigos (fator de 0 a 1 sobre a carga de hoje);
- quais alíquotas nominais de CBS e IBS valem naquele ano.

As alíquotas de referência definitivas ainda não foram fixadas. Por isso elas vêm de
um *cenário* (ver CENARIOS), que o usuário pode trocar ou editar.
"""

from __future__ import annotations

from dataclasses import dataclass

ANOS = list(range(2026, 2034))
ANO_BASE = 2025  # "hoje": o sistema antigo inteiro


@dataclass(frozen=True)
class Cenario:
    """Alíquotas de referência plenas (em %), usadas a partir de 2027."""

    nome: str
    descricao: str
    cbs: float
    ibs_uf: float
    ibs_mun: float

    @property
    def ibs(self) -> float:
        return self.ibs_uf + self.ibs_mun

    @property
    def total(self) -> float:
        return self.cbs + self.ibs


# A divisão do IBS entre estado e município é ilustrativa: para o preço só importa o total,
# porque os dois são recolhidos e creditados juntos.
CENARIOS: dict[str, Cenario] = {
    "tcu-cgibs": Cenario(
        nome="tcu-cgibs",
        descricao=(
            "CBS de 11,3% calculada pelo TCU para 2027 (out/2026, pendente de resolução do Senado) "
            "e IBS de 18,7% projetado pelo CGIBS (Resolução CGIBS 14/2026). Total 30,0%."
        ),
        cbs=11.3,
        ibs_uf=10.0,
        ibs_mun=8.7,
    ),
    "cgibs": Cenario(
        nome="cgibs",
        descricao="Alíquota-padrão de 27,91% usada pelo CGIBS em jul/2026: CBS 9,21% e IBS 18,70%.",
        cbs=9.21,
        ibs_uf=10.0,
        ibs_mun=8.7,
    ),
    "trava-26-5": Cenario(
        nome="trava-26-5",
        descricao="Referência de 26,5% da LC 214/2025 (estimativa original da Fazenda): CBS 8,8% e IBS 17,7%.",
        cbs=8.8,
        ibs_uf=9.5,
        ibs_mun=8.2,
    ),
}
CENARIO_PADRAO = "tcu-cgibs"


@dataclass(frozen=True)
class Ano:
    ano: int
    # Fração que ainda resta de cada tributo antigo (1 = igual a hoje, 0 = extinto)
    pis_cofins: float
    ipi: float
    icms: float
    iss: float
    # Alíquotas nominais de CBS e IBS no ano (%)
    cbs: float
    ibs_uf: float
    ibs_mun: float
    # Em 2026 a CBS/IBS é destacada na nota, mas compensada com PIS/COFINS ou dispensada:
    # não muda o preço nem o caixa de quem cumpre as obrigações acessórias.
    ano_teste: bool = False
    # Em 2026 as alíquotas já estão no banco da calculadora e não podem ser informadas.
    informar_aliquotas: bool = True

    @property
    def cbs_ibs(self) -> float:
        return self.cbs + self.ibs_uf + self.ibs_mun


def _fracao_icms_iss(ano: int) -> float:
    # EC 132, art. 128 do ADCT: alíquotas do ICMS e do ISS caem 10% ao ano de 2029 a 2032
    # e os dois tributos deixam de existir em 2033.
    return {2029: 0.9, 2030: 0.8, 2031: 0.7, 2032: 0.6}.get(ano, 1.0 if ano < 2029 else 0.0)


def _fracao_ibs(ano: int) -> float:
    # O IBS cresce para repor o que o ICMS e o ISS perdem: 10%, 20%, 30% e 40% da
    # referência de 2029 a 2032, referência cheia a partir de 2033.
    return {2029: 0.1, 2030: 0.2, 2031: 0.3, 2032: 0.4}.get(ano, 1.0)


def cronograma(cenario: Cenario) -> list[Ano]:
    anos: list[Ano] = []
    for a in ANOS:
        if a == 2026:
            # Ano de teste: CBS 0,9% e IBS 0,1% (estadual), valores oficiais do banco da calculadora.
            anos.append(Ano(a, 1, 1, 1, 1, 0.9, 0.1, 0.0, ano_teste=True, informar_aliquotas=False))
        elif a in (2027, 2028):
            # PIS/COFINS extintos e IPI zerado (salvo produtos com industrialização na ZFM).
            # CBS cheia menos 0,1 p.p.; IBS de 0,1% (0,05% UF + 0,05% município).
            anos.append(Ano(a, 0, 0, 1, 1, round(cenario.cbs - 0.1, 4), 0.05, 0.05))
        else:
            f = _fracao_icms_iss(a)
            g = _fracao_ibs(a)
            anos.append(
                Ano(a, 0, 0, f, f, cenario.cbs, round(cenario.ibs_uf * g, 4), round(cenario.ibs_mun * g, 4))
            )
    return anos
