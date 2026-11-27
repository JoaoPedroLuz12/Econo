"""Linha de comando.

    python -m simulador_rtc exemplos/loja_pneus/catalogo.json
    python -m simulador_rtc catalogo.json --cenario cgibs --saida resultados/ --sem-sensibilidade
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .calculadora import URL_PADRAO, Calculadora, ErroCalculadora
from .catalogo import carregar
from .modelo import Contexto, Simulador, resumo_mensal
from .relatorio import brl, gerar_html, pct, salvar_csv, salvar_json
from .transicao import CENARIO_PADRAO, CENARIOS


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="simulador_rtc", description="Simulador de impacto da reforma tributária por produto")
    ap.add_argument("catalogo", help="arquivo JSON com a empresa e os produtos")
    ap.add_argument("--cenario", choices=sorted(CENARIOS), help=f"alíquotas de referência (padrão: o do catálogo ou {CENARIO_PADRAO})")
    ap.add_argument("--saida", default=None, help="pasta dos relatórios (padrão: ao lado do catálogo, em resultado/)")
    ap.add_argument("--url", default=URL_PADRAO, help="URL da calculadora (padrão: %(default)s)")
    ap.add_argument("--sem-sensibilidade", action="store_true", help="não roda os outros cenários")
    ap.add_argument("--fragmento", action="store_true", help="HTML sem <html>/<head>/<body> (para publicar como artifact)")
    args = ap.parse_args(argv)

    cat = carregar(args.catalogo)
    nome_cenario = args.cenario or cat.cenario or CENARIO_PADRAO
    calc = Calculadora(args.url)
    try:
        versao = calc.versao()
    except ErroCalculadora as e:
        print(e, file=sys.stderr)
        return 2

    def rodar(nome: str):
        ctx = Contexto(uf=cat.empresa["uf"], municipio=int(cat.empresa["municipio"]), cenario=CENARIOS[nome])
        return Simulador(calc, ctx).simular(cat.produtos)

    try:
        resultados = rodar(nome_cenario)
        sens = None
        if not args.sem_sensibilidade:
            sens = {n: (resultados if n == nome_cenario else rodar(n)) for n in CENARIOS}
    except (ErroCalculadora, ValueError) as e:
        print(f"Erro: {e}", file=sys.stderr)
        return 1

    saida = Path(args.saida) if args.saida else Path(args.catalogo).parent / "resultado"
    saida.mkdir(parents=True, exist_ok=True)
    html = gerar_html(resultados, cat.empresa, CENARIOS[nome_cenario], versao, sens, cat.notas, cat.perfis,
                      completo=not args.fragmento)
    (saida / "relatorio.html").write_text(html, encoding="utf-8")
    salvar_csv(resultados, saida / "resultados.csv")
    salvar_json(resultados, {"empresa": cat.empresa, "cenario": nome_cenario, "calculadora": versao},
                saida / "resultados.json")

    # resumo no terminal
    print(f"Calculadora RFB {versao.get('versaoApp')} (banco {versao.get('versaoDb')}) · cenário {nome_cenario}\n")
    print(f"{'Produto':38s} {'Hoje':>12s} {'2027':>12s} {'2033':>12s} {'Var.':>8s} {'Margem c/ preço fixo':>21s}")
    for rp in resultados:
        s = {r.ano: r for r in rp.serie("manter_margem")}
        f = rp.serie("manter_preco")[-1]
        print(f"{rp.produto.nome[:38]:38s} {brl(rp.produto.preco):>12s} {brl(s[2027].preco):>12s} "
              f"{brl(s[2033].preco):>12s} {pct(s[2033].variacao_preco):>8s} {pct(f.variacao_margem):>21s}")
    m = resumo_mensal(resultados, "manter_margem")
    print(f"\nTributos recolhidos pela loja por mês: hoje {brl(m[0]['recolhimento'], 0)} → 2033 {brl(m[-1]['recolhimento'], 0)}")
    print(f"\nRelatórios em {saida}/ (relatorio.html, resultados.csv, resultados.json)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
