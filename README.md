# Econo · Simulador de impacto da reforma tributária por produto

Simula, produto a produto e ano a ano (2026 a 2033), o que a troca de PIS/COFINS, IPI, ICMS e ISS
pela CBS, pelo IBS e pelo Imposto Seletivo faz com o **preço**, a **margem** e o **imposto recolhido**
por uma empresa.

A CBS e o IBS de cada venda são calculados pela
[Calculadora de Tributos da Receita Federal](https://github.com/ReceitaFederal/calculadora-rtc-regime-regular),
rodando localmente. O simulador monta a operação de cada ano, chama a base de cálculo unificada e o
cálculo do regime geral, e faz a álgebra de preço e margem em volta.

Exemplo completo: [uma loja de pneus](exemplos/loja_pneus/README.md).

## Como usar

1. Suba a calculadora oficial (Java 25):

   ```bash
   scripts/subir_calculadora.sh
   ```

2. Em outro terminal, rode o simulador com um catálogo (só Python 3.10+, sem dependências):

   ```bash
   python3 -m simulador_rtc exemplos/loja_pneus/catalogo.json
   ```

   Saem três arquivos em `exemplos/loja_pneus/resultado/`: `relatorio.html`, `resultados.csv`
   (separado por `;`, abre no Excel) e `resultados.json`.

Opções úteis:

| Opção | Para quê |
|---|---|
| `--cenario tcu-cgibs \| cgibs \| trava-26-5` | troca as alíquotas de referência |
| `--sem-sensibilidade` | roda só um cenário |
| `--saida pasta/` | muda onde os relatórios são gravados |
| `--url http://...` | calculadora em outro endereço (ou `CALCULADORA_RTC_URL`) |

## O que o simulador responde

Para cada produto e cada ano:

- **Preço para manter a margem**: o preço ao consumidor, já com CBS/IBS, que preserva a margem em reais de hoje.
- **Margem com preço fixo**: o que acontece com a margem se o preço não mudar.
- **Imposto que a loja recolhe**: ICMS, PIS/COFINS, ISS, CBS e IBS, já descontados os créditos.
- **Carga da cadeia**: o total de tributos pagos do fabricante ao consumidor, como fração do preço final.
- **Custo para cliente empresa**: o preço menos o crédito de CBS/IBS que um comprador do regime regular aproveita.

## Como funciona

O preço de hoje é decomposto em três partes:

```
preço = valor do fornecedor sem tributos (N) + margem da loja (M) + tributos da cadeia
```

`N` sai do custo de compra menos os tributos embutidos nele: ICMS, ICMS-ST, IPI e PIS/COFINS.
Existem perfis prontos para descrever isso:

- `st_monofasico`: mercadoria com ICMS-ST, IPI e PIS/COFINS monofásico, como pneus e autopeças. Você informa IPI, ICMS, MVA e a alíquota do monofásico.
- `insumo`: insumo comprado de fornecedor do regime normal.
- `explicito`: você informa cada fração.

A hipótese central é que o fornecedor mantém `N` e só troca os tributos antigos pelos novos,
conforme o cronograma da EC 132/2023 e da LC 214/2025 (`simulador_rtc/transicao.py`):

| Ano | Tributos antigos | CBS | IBS |
|---|---|---|---|
| 2026 | todos | 0,9% (teste, compensável) | 0,1% (teste) |
| 2027–2028 | PIS/COFINS extintos, IPI zerado; ICMS e ISS cheios | referência − 0,1 p.p. | 0,1% |
| 2029–2032 | ICMS e ISS a 90%, 80%, 70% e 60% | referência | 10% a 40% da referência |
| 2033 | nenhum | referência | referência |

As alíquotas de referência ainda não foram fixadas, então ficam em cenários:

| Cenário | CBS | IBS | Total | Fonte |
|---|---|---|---|---|
| `tcu-cgibs` (padrão) | 11,3% | 18,7% | 30,0% | CBS 2027 calculada pelo TCU (out/2026); IBS projetado pelo CGIBS |
| `cgibs` | 9,21% | 18,7% | 27,91% | Resolução CGIBS 14/2026 |
| `trava-26-5` | 8,8% | 17,7% | 26,5% | referência original da LC 214/2025 |

O Senado tem até 15/12/2026 para fixar a alíquota de 2027. Quando ela sair, basta ajustar `CENARIOS`.

## Catálogo

Um arquivo JSON com a empresa, os perfis de custo e os produtos. Percentuais são escritos em %.
Veja `simulador_rtc/catalogo.py` para o formato completo e
[`exemplos/loja_pneus/catalogo.json`](exemplos/loja_pneus/catalogo.json) para um exemplo real.

```json
{
  "nome": "Pneu 175/70 R13", "tipo": "bem", "ncm": "40111000",
  "cst": "000", "cclasstrib": "000001",
  "preco": 389.90, "custo": 265.00, "volume_mensal": 120,
  "icms_venda": 0, "pis_cofins_venda": 0,
  "composicao_custo": "pneu"
}
```

`cst` e `cclasstrib` definem o tratamento na reforma, que pode ser tributação integral, redução de 30%,
de 60% ou de 100% etc. A calculadora valida se o NCM ou a NBS combina com a classificação e recusa o
item se não combinar. Para descobrir a classificação de um produto, consulte
`GET /api/calculadora/dados-abertos/classificacoes-tributarias/cbs-ibs/class-trib/{cClassTrib}?data=2027-01-01`
ou o Swagger em `http://localhost:8080/api/swagger-ui.html`.

## Limites

- Não calcula IRPJ, CSLL, folha nem o Simples Nacional. Empresas do Simples podem continuar recolhendo CBS/IBS pelo DAS.
- Despesas gerais como aluguel, energia e equipamentos também passam a gerar crédito e ainda não entram. Isso deixa o resultado conservador, sobretudo em serviços.
- Os resultados servem para planejamento e não têm valor fiscal. Confira alíquotas, MVA e enquadramentos com o seu contador.

## Testes

```bash
python3 -m unittest discover -s tests
```

Os testes usam um dublê da calculadora e não precisam dela rodando.
