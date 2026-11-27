"""Relatórios do simulador: HTML (autocontido), CSV e JSON."""

from __future__ import annotations

import csv
import html
import json
from datetime import date
from pathlib import Path

from .modelo import ResultadoProduto, resumo_mensal
from .transicao import ANO_BASE, CENARIOS, Cenario

ANOS_TABELA = (2027, 2029, 2031, 2033)


# --- formatação pt-BR ------------------------------------------------------------------
def brl(v: float, casas: int = 2) -> str:
    s = f"{abs(v):,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return ("−" if v < -0.004 else "") + "R$ " + s


def mil(v: float) -> str:
    return brl(v / 1000, 1).replace("R$ ", "R$ ") + " mil"


def pct(v: float, casas: int = 1, sinal: bool = True) -> str:
    s = f"{abs(v) * 100:.{casas}f}".replace(".", ",")
    if not sinal:
        return s + "%"
    if round(v * 100, casas) == 0:
        return "0,0%"
    return ("+" if v > 0 else "−") + s + "%"


def num(v: float, casas: int = 2) -> str:
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def e(s) -> str:
    return html.escape(str(s))


def classe_var(v: float) -> str:
    if v > 0.0005:
        return "sobe"
    if v < -0.0005:
        return "cai"
    return "igual"


# --- CSV / JSON --------------------------------------------------------------------------
def salvar_csv(resultados: list[ResultadoProduto], caminho: Path) -> None:
    campos = ["produto", "codigo", "ano", "estrategia", "preco", "valor_operacao", "base_cbs_ibs", "cbs", "ibs",
              "icms", "pis_cofins", "iss", "custo_compra", "credito_cbs_ibs_compra", "custo_efetivo", "margem",
              "carga_cadeia", "recolhimento_loja", "custo_cliente_empresa", "variacao_preco", "variacao_margem",
              "estado_api"]
    with open(caminho, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(campos)
        for rp in resultados:
            p = rp.produto
            for r in [rp.hoje] + rp.anos:
                w.writerow([p.nome, p.ncm or p.nbs] + [
                    (f"{getattr(r, c):.6f}".replace(".", ",") if isinstance(getattr(r, c), float) else getattr(r, c))
                    for c in campos[2:]
                ])


def salvar_json(resultados: list[ResultadoProduto], meta: dict, caminho: Path) -> None:
    caminho.write_text(json.dumps({"meta": meta, "produtos": [rp.para_dict() for rp in resultados]},
                                  ensure_ascii=False, indent=1, default=str), encoding="utf-8")


# --- gráficos SVG --------------------------------------------------------------------------
def _sparkline(rp: ResultadoProduto, lo: float, hi: float) -> str:
    """Variação do preço (mantendo a margem) de hoje a 2033, numa escala comum a todas as linhas."""
    pts = [(ANO_BASE, 0.0)] + [(r.ano, r.variacao_preco) for r in rp.serie("manter_margem")]
    w, h, pad = 132, 34, 3
    x = lambda a: pad + (a - ANO_BASE) / (2033 - ANO_BASE) * (w - 2 * pad)  # noqa: E731
    y = lambda v: pad + (hi - v) / (hi - lo) * (h - 2 * pad)  # noqa: E731
    d = " ".join(f"{'M' if i == 0 else 'L'}{x(a):.1f},{y(v):.1f}" for i, (a, v) in enumerate(pts))
    fim = pts[-1][1]
    cor = "var(--sobe)" if fim > 0.0005 else "var(--cai)" if fim < -0.0005 else "var(--muted)"
    area = d + f" L{x(2033):.1f},{y(0):.1f} L{x(ANO_BASE):.1f},{y(0):.1f} Z"
    return (
        f'<svg class="spark" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
        f'aria-label="Preço de hoje a 2033: {pct(fim)}">'
        f'<line x1="{pad}" x2="{w - pad}" y1="{y(0):.1f}" y2="{y(0):.1f}" class="zero"/>'
        f'<path d="{area}" fill="{cor}" fill-opacity="0.14" stroke="none"/>'
        f'<path d="{d}" fill="none" stroke="{cor}" stroke-width="1.6" stroke-linejoin="round"/>'
        f'<circle cx="{x(2033):.1f}" cy="{y(fim):.1f}" r="2.6" fill="{cor}"/></svg>'
    )


def _barras_recolhimento(linhas: list[dict]) -> str:
    """Tributos que a loja recolhe por mês, separando os antigos da CBS/IBS."""
    w, h = 720, 260
    ml, mr, mt, mb = 56, 12, 26, 34
    topo = max(l["recolhimento"] for l in linhas)
    passo = 10000 if topo > 30000 else 5000
    teto = (int(topo // passo) + 1) * passo
    n = len(linhas)
    larg = (w - ml - mr) / n
    bw = larg * 0.58
    y = lambda v: mt + (1 - v / teto) * (h - mt - mb)  # noqa: E731
    partes = [f'<svg viewBox="0 0 {w} {h}" class="barras" role="img" '
              f'aria-label="Tributos recolhidos pela loja por mês, de hoje a 2033">']
    for t in range(0, teto + 1, passo):
        partes.append(f'<line x1="{ml}" x2="{w - mr}" y1="{y(t):.1f}" y2="{y(t):.1f}" class="grade"/>')
        partes.append(f'<text x="{ml - 8}" y="{y(t) + 4:.1f}" text-anchor="end" class="eixo">'
                      f'{num(t / 1000, 0)} mil</text>')
    for i, l in enumerate(linhas):
        cx = ml + larg * i + larg / 2
        novo = l["cbs_ibs_liquido"]
        antigo = l["recolhimento"] - novo
        y0, y1, y2 = y(0), y(antigo), y(antigo + novo)
        if antigo > 0:
            partes.append(f'<rect x="{cx - bw / 2:.1f}" y="{y1:.1f}" width="{bw:.1f}" height="{y0 - y1:.1f}" '
                          f'class="b-antigo"><title>Tributos antigos: {brl(antigo, 0)}</title></rect>')
        if novo > 0:
            partes.append(f'<rect x="{cx - bw / 2:.1f}" y="{y2:.1f}" width="{bw:.1f}" height="{y1 - y2:.1f}" '
                          f'class="b-novo"><title>CBS/IBS líquido: {brl(novo, 0)}</title></rect>')
        partes.append(f'<text x="{cx:.1f}" y="{y2 - 7:.1f}" text-anchor="middle" class="valor">'
                      f'{num(l["recolhimento"] / 1000, 1)}</text>')
        rot = "hoje" if l["ano"] == ANO_BASE else str(l["ano"])
        partes.append(f'<text x="{cx:.1f}" y="{h - mb + 18}" text-anchor="middle" class="eixo">{rot}</text>')
    partes.append("</svg>")
    return "".join(partes)


# --- HTML ------------------------------------------------------------------------------------
CSS = """
/* Layout: faixa de cabeçalho com marca de pista, depois coluna única de leitura (máx. 1120px) com tabelas roláveis. */
:root {
  --bg: #f3f4f6; --surface: #ffffff; --ink: #1a1d21; --muted: #5b6470; --line: #d9dde3;
  --accent: #d69a00; --accent-ink: #7f5800; --sobe: #b3392f; --cai: #2c7a4b;
  --antigo: #9aa3ae; --novo: #d69a00;
  --f-display: "Barlow Condensed", "Arial Narrow", "Roboto Condensed", sans-serif;
  --f-body: "IBM Plex Sans", system-ui, -apple-system, "Segoe UI", sans-serif;
  --f-num: "IBM Plex Mono", ui-monospace, "SFMono-Regular", Menlo, monospace;
}
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) {
  --bg: #111316; --surface: #191c20; --ink: #e8eaed; --muted: #9ba3ad; --line: #2b3037;
  --accent: #f2b417; --accent-ink: #f2b417; --sobe: #f0786c; --cai: #5cc48a;
  --antigo: #5d6670; --novo: #f2b417; color-scheme: dark; } }
:root[data-theme="dark"] {
  --bg: #111316; --surface: #191c20; --ink: #e8eaed; --muted: #9ba3ad; --line: #2b3037;
  --accent: #f2b417; --accent-ink: #f2b417; --sobe: #f0786c; --cai: #5cc48a;
  --antigo: #5d6670; --novo: #f2b417; color-scheme: dark; }
* { box-sizing: border-box; }
body { background: var(--bg); color: var(--ink); font-family: var(--f-body); font-size: 15px; line-height: 1.55; margin: 0; }
.wrap { max-width: 1120px; margin: 0 auto; padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); }
header.topo { background: var(--surface); border-bottom: 1px solid var(--line); }
header.topo .wrap { padding-block: 28px 22px; display: grid; gap: 10px; }
.pista { height: 4px; background: repeating-linear-gradient(90deg, var(--accent) 0 28px, transparent 28px 46px); }
.eyebrow { font-family: var(--f-num); font-size: 12px; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); margin: 0; }
h1, h2, h3 { font-family: var(--f-display); font-weight: 700; text-wrap: balance; margin: 0; line-height: 1.08; }
h1 { font-size: clamp(32px, 5vw, 48px); letter-spacing: .005em; }
h2 { font-size: 28px; }
h3 { font-size: 21px; }
.lead { max-width: 68ch; color: var(--muted); margin: 0; }
.chips { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 4px; }
.chip { font-family: var(--f-num); font-size: 12px; border: 1px solid var(--line); border-radius: 4px; padding: 3px 8px; color: var(--muted); background: var(--bg); }
.chip b { color: var(--ink); font-weight: 600; }
main.wrap { padding-block: 28px 56px; display: grid; gap: 40px; }
section { display: grid; gap: 14px; min-width: 0; }
section > p { margin: 0; max-width: 72ch; }
.fatos { display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 1px; background: var(--line); border: 1px solid var(--line); border-radius: 6px; overflow: hidden; }
.fato { background: var(--surface); padding: 16px 18px; display: grid; gap: 4px; align-content: start; }
.fato .rot { font-size: 13px; color: var(--muted); }
.fato .val { font-family: var(--f-display); font-size: 38px; font-weight: 700; line-height: 1; font-variant-numeric: tabular-nums; }
.fato .sub { font-size: 13px; color: var(--muted); }
.sobe { color: var(--sobe); } .cai { color: var(--cai); } .igual { color: var(--muted); }
.tabela { overflow-x: auto; border: 1px solid var(--line); border-radius: 6px; background: var(--surface); }
table { border-collapse: collapse; width: 100%; font-size: 14px; }
th, td { padding: 9px 12px; text-align: right; white-space: nowrap; border-bottom: 1px solid var(--line); }
th:first-child, td:first-child { text-align: left; }
thead th { font-family: var(--f-num); font-size: 11px; font-weight: 500; letter-spacing: .06em; text-transform: uppercase; color: var(--muted); background: var(--bg); }
tbody tr:last-child td { border-bottom: 0; }
td.n, td .n { font-family: var(--f-num); font-variant-numeric: tabular-nums; font-size: 13px; }
td .cod { display: block; font-family: var(--f-num); font-size: 11px; color: var(--muted); }
td.destaque { font-weight: 600; }
.grupo td { background: var(--bg); font-family: var(--f-num); font-size: 11px; letter-spacing: .06em; text-transform: uppercase; color: var(--muted); padding-block: 6px; }
.spark { display: block; }
.spark .zero { stroke: var(--line); stroke-width: 1; stroke-dasharray: 2 2; }
.grafico { background: var(--surface); border: 1px solid var(--line); border-radius: 6px; padding: 14px 10px 6px; overflow-x: auto; }
.barras { width: 100%; min-width: 520px; height: auto; display: block; }
.barras .grade { stroke: var(--line); stroke-width: 1; }
.barras .eixo { fill: var(--muted); font-family: var(--f-num); font-size: 11px; }
.barras .valor { fill: var(--ink); font-family: var(--f-num); font-size: 11px; font-weight: 600; }
.b-antigo { fill: var(--antigo); } .b-novo { fill: var(--novo); }
.legenda { display: flex; flex-wrap: wrap; gap: 16px; font-size: 13px; color: var(--muted); padding: 0 6px 8px; }
.legenda span::before { content: ""; display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 6px; vertical-align: -1px; background: var(--c); }
details { background: var(--surface); border: 1px solid var(--line); border-radius: 6px; }
details + details { margin-top: -6px; }
summary { cursor: pointer; padding: 12px 16px; display: flex; flex-wrap: wrap; gap: 6px 16px; align-items: baseline; list-style: none; }
summary::-webkit-details-marker { display: none; }
summary::before { content: "+"; font-family: var(--f-num); color: var(--accent-ink); width: 1ch; }
details[open] summary::before { content: "−"; }
summary:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; border-radius: 6px; }
summary .nome { font-family: var(--f-display); font-size: 20px; font-weight: 600; }
summary .meta { font-size: 13px; color: var(--muted); }
.detalhe { padding: 0 16px 16px; display: grid; gap: 12px; min-width: 0; }
.detalhe .tabela { border-radius: 4px; }
.detalhe p { margin: 0; max-width: 78ch; font-size: 14px; }
.memoria { font-size: 13px; color: var(--muted); border-left: 3px solid var(--accent); padding-left: 12px; max-width: 78ch; }
.nota-ano { font-family: var(--f-num); font-size: 11px; color: var(--muted); }
ul.hipoteses { margin: 0; padding-left: 20px; display: grid; gap: 6px; max-width: 80ch; }
footer { color: var(--muted); font-size: 13px; }
footer .wrap { padding-block: 0 40px; }
"""

FONTES = ('<link rel="preconnect" href="https://fonts.googleapis.com">'
          '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
          '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@600;700'
          '&family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans:wght@400;500;600&display=swap">')


def _media_ponderada(rps: list[ResultadoProduto], ano: int, estrategia: str, campo: str) -> float:
    tot = peso = 0.0
    for rp in rps:
        r = next(x for x in rp.anos if x.ano == ano and x.estrategia == estrategia)
        w = rp.produto.preco * rp.produto.volume_mensal
        tot += getattr(r, campo) * w
        peso += w
    return tot / peso if peso else 0.0


def gerar_html(resultados: list[ResultadoProduto], empresa: dict, cenario: Cenario, versao: dict,
               sensibilidade: dict[str, list[ResultadoProduto]] | None = None, notas: list[str] | None = None,
               perfis: dict | None = None, completo: bool = True) -> str:
    bens = [rp for rp in resultados if rp.produto.tipo == "bem"]
    servs = [rp for rp in resultados if rp.produto.tipo == "servico"]
    mensal = resumo_mensal(resultados, "manter_margem")
    hoje_m, fim_m = mensal[0], mensal[-1]

    # escala comum das sparklines
    vals = [r.variacao_preco for rp in resultados for r in rp.serie("manter_margem")] + [0.0]
    lo, hi = min(vals) - 0.01, max(vals) + 0.01

    fatos = []
    if bens:
        v = _media_ponderada(bens, 2033, "manter_margem", "variacao_preco")
        fatos.append(("Mercadorias em 2033", pct(v), classe_var(v),
                      "Variação média do preço, mantendo a margem em reais, ponderada pelo faturamento"))
    if servs:
        v = _media_ponderada(servs, 2033, "manter_margem", "variacao_preco")
        fatos.append(("Serviços em 2033", pct(v), classe_var(v),
                      "Variação média do preço para manter a margem do serviço"))
    fatos.append(("Tributos recolhidos por mês",
                  f"{num(hoje_m['recolhimento'] / 1000, 1)} → {num(fim_m['recolhimento'] / 1000, 1)} mil",
                  "igual",
                  "Hoje × 2033, em R$. A CBS/IBS passa a ser apurada pela loja, com crédito do que paga ao fornecedor"))
    frota = [rp for rp in resultados if rp.produto.cliente == "empresa"]
    if frota:
        rp = frota[0]
        r = rp.serie("manter_margem")[-1]
        v = r.custo_cliente_empresa / rp.produto.preco - 1
        fatos.append((f"Custo líquido para cliente empresa", pct(v), classe_var(v),
                      f"{rp.produto.nome}: preço menos o crédito de CBS/IBS do comprador, em 2033"))

    out = []
    if completo:
        out.append('<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">'
                   '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">')
    out.append(f"<title>Reforma na {e(empresa.get('nome', 'empresa')).replace(' (exemplo)', '')}</title>")
    out.append('<meta name="claude:viewport-fit-sides" content="cover">')
    out.append(FONTES)
    out.append(f"<style>{CSS}</style>")
    if completo:
        out.append("</head><body>")

    out.append('<header class="topo"><div class="wrap">')
    out.append('<p class="eyebrow">Simulação de impacto da Reforma Tributária do Consumo · 2026 a 2033</p>')
    out.append(f"<h1>{e(empresa.get('nome', ''))}</h1>")
    if empresa.get("descricao"):
        out.append(f'<p class="lead">{e(empresa["descricao"])}</p>')
    out.append('<div class="chips">')
    out.append(f'<span class="chip"><b>{e(empresa.get("uf", ""))}</b> · município {e(empresa.get("municipio", ""))}</span>')
    if empresa.get("regime"):
        out.append(f'<span class="chip">regime atual <b>{e(empresa["regime"])}</b></span>')
    out.append(f'<span class="chip">cenário <b>{e(cenario.nome)}</b> · CBS {num(cenario.cbs, 2)}% + IBS {num(cenario.ibs, 2)}%</span>')
    out.append(f'<span class="chip">calculadora RFB <b>{e(versao.get("versaoApp", "?"))}</b> · banco {e(versao.get("versaoDb", "?"))}</span>')
    out.append(f'<span class="chip">gerado em {date.today().strftime("%d/%m/%Y")}</span>')
    out.append("</div></div></header><div class=\"pista\" aria-hidden=\"true\"></div>")

    out.append('<main class="wrap">')

    # Resumo
    out.append('<section><h2>O que muda</h2><div class="fatos">')
    for rot, val, cls, sub in fatos:
        out.append(f'<div class="fato"><span class="rot">{e(rot)}</span><span class="val {cls}">{e(val)}</span>'
                   f'<span class="sub">{e(sub)}</span></div>')
    out.append("</div></section>")

    # Tabela de preços
    out.append('<section><h2>Preço para manter a margem</h2>')
    out.append('<p>Preço ao consumidor, com CBS e IBS incluídos, que preserva a margem em reais de hoje. '
               'A última coluna mostra o outro caminho: o que acontece com a margem se o preço não mudar.</p>')
    out.append('<div class="tabela"><table><thead><tr><th>Produto</th><th>Hoje</th>')
    for a in ANOS_TABELA:
        out.append(f"<th>{a}</th>")
    out.append('<th>2033 × hoje</th><th>Trajetória</th><th>Margem com preço fixo, 2033</th></tr></thead><tbody>')
    for titulo, grupo in (("Mercadorias", bens), ("Serviços", servs)):
        if not grupo:
            continue
        out.append(f'<tr class="grupo"><td colspan="{len(ANOS_TABELA) + 5}">{titulo}</td></tr>')
        for rp in grupo:
            p = rp.produto
            serie = {r.ano: r for r in rp.serie("manter_margem")}
            fixo = rp.serie("manter_preco")[-1]
            out.append(f'<tr><td>{e(p.nome)}<span class="cod">{"NCM " + p.ncm if p.ncm else "NBS " + p.nbs}</span></td>')
            out.append(f'<td class="n">{brl(p.preco)}</td>')
            for a in ANOS_TABELA:
                out.append(f'<td class="n">{brl(serie[a].preco)}</td>')
            v = serie[2033].variacao_preco
            out.append(f'<td class="n destaque {classe_var(v)}">{pct(v)}</td>')
            out.append(f"<td>{_sparkline(rp, lo, hi)}</td>")
            vm = fixo.variacao_margem
            # margem subir é bom para a loja: cor invertida
            cls = "cai" if vm > 0.0005 else "sobe" if vm < -0.0005 else "igual"
            out.append(f'<td class="n {cls}">{pct(vm)} <span class="cod">{brl(fixo.margem)} por unidade</span></td></tr>')
    out.append("</tbody></table></div>")
    out.append('<p class="nota-ano">2026 é ano de teste: a CBS (0,9%) e o IBS (0,1%) aparecem na nota, '
               'mas são compensados com PIS/COFINS ou dispensados, e o preço não muda.</p></section>')

    # Recolhimento mensal
    out.append('<section><h2>Quanto a loja recolhe por mês</h2>')
    out.append(f'<p>Soma de ICMS, PIS/COFINS, ISS, CBS e IBS que a própria loja paga, já descontados os créditos, '
               f'com o volume mensal do catálogo e o preço que mantém a margem. Hoje grande parte do imposto dos pneus '
               f'é paga pelo fabricante (ICMS-ST e PIS/COFINS monofásico). Com a CBS/IBS, cada elo da cadeia recolhe '
               f'sobre o próprio valor agregado, e o pagamento passa a sair da loja.</p>')
    out.append('<div class="grafico"><div class="legenda">'
               '<span style="--c: var(--antigo)">ICMS, PIS/COFINS e ISS</span>'
               '<span style="--c: var(--novo)">CBS e IBS (débito menos crédito)</span>'
               '<span>valores em R$ mil por mês</span></div>')
    out.append(_barras_recolhimento(mensal))
    out.append("</div>")
    out.append('<div class="tabela"><table><thead><tr><th>Ano</th><th>Faturamento</th><th>Margem bruta</th>'
               '<th>Tributos recolhidos</th><th>dos quais CBS/IBS</th></tr></thead><tbody>')
    for l in mensal:
        out.append(f'<tr><td>{"hoje" if l["ano"] == ANO_BASE else l["ano"]}</td><td class="n">{brl(l["faturamento"], 0)}</td>'
                   f'<td class="n">{brl(l["margem"], 0)}</td><td class="n">{brl(l["recolhimento"], 0)}</td>'
                   f'<td class="n">{brl(l["cbs_ibs_liquido"], 0)}</td></tr>')
    out.append("</tbody></table></div></section>")

    # Sensibilidade
    if sensibilidade:
        nomes = list(sensibilidade)
        out.append('<section><h2>E se a alíquota for outra?</h2>')
        out.append('<p>As alíquotas de referência definitivas ainda não foram fixadas. '
                   'Variação do preço em 2033, mantendo a margem, em cada cenário:</p>')
        out.append('<div class="tabela"><table><thead><tr><th>Produto</th>')
        for n in nomes:
            c = CENARIOS[n]
            out.append(f"<th>{e(n)}<br>{num(c.total, 2)}%</th>")
        out.append("</tr></thead><tbody>")
        for i, rp in enumerate(resultados):
            out.append(f"<tr><td>{e(rp.produto.nome)}</td>")
            for n in nomes:
                v = sensibilidade[n][i].serie("manter_margem")[-1].variacao_preco
                out.append(f'<td class="n {classe_var(v)}">{pct(v)}</td>')
            out.append("</tr>")
        out.append("</tbody></table></div>")
        out.append('<ul class="hipoteses">')
        for n in nomes:
            out.append(f"<li><b>{e(n)}</b>: {e(CENARIOS[n].descricao)}</li>")
        out.append("</ul></section>")

    # Detalhe por produto
    out.append('<section><h2>Ano a ano, por produto</h2>')
    out.append('<p>Cenário que mantém a margem. CBS e IBS vêm da calculadora oficial da Receita Federal. '
               'Carga da cadeia é o total de tributos pagos do fabricante ao consumidor, como fração do preço final.</p>')
    for rp in resultados:
        p = rp.produto
        fim = rp.serie("manter_margem")[-1]
        out.append(f'<details><summary><span class="nome">{e(p.nome)}</span>'
                   f'<span class="meta">{"NCM " + p.ncm if p.ncm else "NBS " + p.nbs} · cClassTrib {e(p.cclasstrib)} '
                   f'· carga da cadeia {pct(rp.hoje.carga_cadeia, 1, False)} hoje → {pct(fim.carga_cadeia, 1, False)} em 2033</span>'
                   f'</summary><div class="detalhe">')
        if rp.descricao_codigo:
            out.append(f'<p class="nota-ano">{e(rp.descricao_codigo)}</p>')
        txt = (f"Hoje: preço {brl(p.preco)}, custo de compra {brl(p.custo)}, dos quais "
               f"{pct(p.composicao.total, 1, False)} são tributos embutidos. "
               f"Valor do fornecedor sem tributos: {brl(p.custo_liquido)}. Margem bruta da loja: {brl(p.margem_hoje)}.")
        out.append(f"<p>{txt}</p>")
        if p.observacao:
            out.append(f"<p>{e(p.observacao)}</p>")
        out.append('<div class="tabela"><table><thead><tr><th>Ano</th><th>Preço</th><th>CBS</th><th>IBS</th>'
                   f'<th>{"ICMS" if p.tipo == "bem" else "ISS"} + PIS/COFINS</th><th>Pago ao fornecedor</th>'
                   '<th>Crédito CBS/IBS</th><th>Loja recolhe</th><th>Margem</th><th>Carga da cadeia</th>'
                   + ('<th>Custo p/ cliente empresa</th>' if p.cliente == "empresa" else "")
                   + '</tr></thead><tbody>')
        for r in [rp.hoje] + rp.serie("manter_margem"):
            antigos = (r.icms if p.tipo == "bem" else r.iss) + r.pis_cofins
            rot = "hoje" if r.ano == ANO_BASE else str(r.ano) + (" (teste)" if r.ano_teste else "")
            out.append(f'<tr><td>{rot}</td><td class="n">{brl(r.preco)}</td><td class="n">{brl(r.cbs)}</td>'
                       f'<td class="n">{brl(r.ibs)}</td><td class="n">{brl(antigos)}</td>'
                       f'<td class="n">{brl(r.custo_compra)}</td><td class="n">{brl(r.credito_cbs_ibs_compra)}</td>'
                       f'<td class="n">{brl(r.recolhimento_loja)}</td><td class="n">{brl(r.margem)}</td>'
                       f'<td class="n">{pct(r.carga_cadeia, 1, False)}</td>'
                       + (f'<td class="n">{brl(r.custo_cliente_empresa)}</td>' if p.cliente == "empresa" else "")
                       + "</tr>")
        out.append("</tbody></table></div>")
        if fim.memoria.get("cbs"):
            out.append(f'<p class="memoria">Memória de cálculo da Receita (2033, CBS): {e(fim.memoria["cbs"])}</p>')
        out.append("</div></details>")
    out.append("</section>")

    # Hipóteses
    out.append('<section><h2>Hipóteses</h2><ul class="hipoteses">')
    hip = [
        "O fornecedor mantém o próprio preço sem tributos e só troca os tributos antigos pelos novos. "
        "Resíduos de tributo mais acima na cadeia, que também somem, não foram contados: o efeito real nas mercadorias tende a ser um pouco mais favorável.",
        "Transição da EC 132/2023 e da LC 214/2025: PIS/COFINS extintos e IPI zerado em 2027 (exceto produtos com industrialização na Zona Franca); "
        "CBS cheia menos 0,1 p.p. e IBS de 0,1% em 2027 e 2028; ICMS e ISS caem 10% ao ano de 2029 a 2032, enquanto o IBS sobe na mesma proporção; sistema novo completo em 2033.",
        "Base de CBS/IBS calculada pelo endpoint oficial de base unificada. Na revenda com ICMS-ST não há ICMS destacado, "
        "então até 2032 o ICMS embutido no custo integra a base da CBS/IBS da loja.",
        "A loja está no regime regular de CBS/IBS e credita tudo o que paga ao fornecedor. "
        "Despesas gerais (aluguel, energia, equipamentos) também passam a gerar crédito e não foram incluídas: elas melhoram o resultado, principalmente nos serviços.",
        "Imposto de renda, CSLL, folha e Simples Nacional estão fora do escopo. Uma empresa do Simples pode continuar recolhendo CBS/IBS pelo DAS "
        "e deve simular as duas opções com o contador.",
        "As alíquotas de 2027 em diante são estimativas. Os cálculos com alíquotas informadas saem da calculadora como CALCULO_SIMULADO.",
    ]
    for h in hip:
        out.append(f"<li>{e(h)}</li>")
    for n in notas or []:
        out.append(f"<li>{e(n)}</li>")
    for nome, perf in (perfis or {}).items():
        if perf.get("descricao"):
            out.append(f"<li>Perfil de custo <b>{e(nome)}</b>: {e(perf['descricao'])}</li>")
    out.append("</ul></section>")

    out.append("</main>")
    out.append('<footer><div class="wrap">Gerado pelo simulador_rtc, usando a Calculadora de Tributos da Receita Federal '
               '(github.com/ReceitaFederal/calculadora-rtc-regime-regular). Simulação para planejamento, sem valor fiscal.</div></footer>')
    if completo:
        out.append("</body></html>")
    return "\n".join(out)
