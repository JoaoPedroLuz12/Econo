"""Leitura do catálogo de produtos (JSON).

Formato (percentuais escritos em %, como numa nota fiscal):

{
  "empresa": {"nome": "...", "uf": "SP", "municipio": 3550308, "regime": "Lucro Presumido"},
  "cenario": "tcu-cgibs",
  "perfis_custo": {
    "pneu": {"tipo": "st_monofasico", "ipi": 9.75, "icms": 18, "mva": 42, "pis_cofins_mono": 11.5},
    "insumo": {"tipo": "insumo", "icms": 18, "pis_cofins": 9.25}
  },
  "produtos": [
    {"nome": "Pneu 175/70 R13", "tipo": "bem", "ncm": "40111000", "preco": 389.90, "custo": 265,
     "volume_mensal": 120, "composicao_custo": "pneu"},
    {"nome": "Alinhamento", "tipo": "servico", "nbs": "120013110", "preco": 120, "custo": 12,
     "iss_venda": 5, "pis_cofins_venda": 3.65, "composicao_custo": "insumo"}
  ]
}

`composicao_custo` pode ser o nome de um perfil, um perfil escrito no próprio produto ou as
frações explícitas (icms_nao_recuperavel, icms_recuperavel, ipi, pis_cofins_nao_recuperavel,
pis_cofins_recuperavel), também em %.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .modelo import ComposicaoCusto, Produto, composicao_insumo, composicao_st_monofasico

CAMPOS_PCT_VENDA = ("icms_venda", "pis_cofins_venda", "iss_venda")
CAMPOS_COMPOSICAO = ("icms_nao_recuperavel", "icms_recuperavel", "ipi",
                     "pis_cofins_nao_recuperavel", "pis_cofins_recuperavel")


@dataclass
class Catalogo:
    empresa: dict
    cenario: str | None
    produtos: list[Produto]
    perfis: dict = field(default_factory=dict)
    notas: list[str] = field(default_factory=list)


def _composicao(spec, perfis: dict, nome_produto: str) -> ComposicaoCusto:
    if spec is None:
        return ComposicaoCusto()
    if isinstance(spec, str):
        if spec not in perfis:
            raise ValueError(f"{nome_produto}: perfil de custo '{spec}' não existe em perfis_custo")
        spec = perfis[spec]
    spec = dict(spec)
    tipo = spec.pop("tipo", None)
    spec.pop("descricao", None)
    if tipo == "st_monofasico":
        return composicao_st_monofasico(**spec)
    if tipo == "insumo":
        return composicao_insumo(**spec)
    if tipo in (None, "explicito"):
        return ComposicaoCusto(**{k: float(spec.get(k, 0)) / 100 for k in CAMPOS_COMPOSICAO})
    raise ValueError(f"{nome_produto}: tipo de perfil desconhecido '{tipo}'")


def carregar(caminho: str | Path) -> Catalogo:
    dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
    perfis = dados.get("perfis_custo", {})
    produtos = []
    for d in dados["produtos"]:
        d = dict(d)
        comp = _composicao(d.pop("composicao_custo", None), perfis, d.get("nome", "?"))
        for k in CAMPOS_PCT_VENDA:
            if k in d:
                d[k] = float(d[k]) / 100
        produtos.append(Produto(composicao=comp, **d))
    return Catalogo(
        empresa=dados["empresa"],
        cenario=dados.get("cenario"),
        produtos=produtos,
        perfis=perfis,
        notas=dados.get("notas", []),
    )
