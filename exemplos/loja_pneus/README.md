# Exemplo: como uma loja de pneus usa o simulador

**Rodovia Pneus** é uma loja fictícia em São Paulo/SP, no Lucro Presumido. Ela revende pneus de carro,
moto e caminhão e rodas de liga leve, e tem uma oficina que faz alinhamento e balanceamento.
Os números abaixo saem de `python3 -m simulador_rtc exemplos/loja_pneus/catalogo.json`, no cenário
`tcu-cgibs` (CBS 11,3% + IBS 18,7%), com a calculadora da Receita versão 1.7.3, banco V0074.

## 1. Montar o catálogo

A loja exporta do ERP os itens que mais faturam: NCM ou NBS, preço, custo e volume mensal
([`catalogo.json`](catalogo.json)). Depois descreve como cada coisa é tributada hoje:

| Item | Como é tributado hoje | Perfil no catálogo |
|---|---|---|
| Pneus (NCM 4011) | ICMS-ST: a indústria recolhe o ICMS da cadeia inteira. PIS/COFINS monofásico de 11,5% na indústria e alíquota zero na revenda. IPI de 9,75% | `pneu` |
| Rodas (NCM 8708.70) | Autopeça: ICMS-ST e PIS/COFINS monofásico de 13,1% | `autopeca` |
| Alinhamento e balanceamento (NBS 1.2001.31.10) | ISS de 5% + PIS/COFINS cumulativo de 3,65%. Insumos como chumbo, válvula e graxa sem crédito | `insumo_oficina` |

Hoje a loja quase não recolhe imposto sobre os pneus: tudo vem embutido no custo de compra.
Pelo perfil `pneu`, cerca de **41% do custo** de um pneu é tributo.

## 2. Rodar e ler o resultado

```
Produto                                        Hoje         2027         2033     Var.  Margem c/ preço fixo
Pneu 175/70 R13                           R$ 389,90    R$ 381,64    R$ 365,08    −6,4%                +15,3%
Pneu 195/55 R15                           R$ 579,90    R$ 567,44    R$ 542,56    −6,4%                +15,5%
Pneu SUV 225/65 R17                       R$ 949,90    R$ 926,95    R$ 881,78    −7,2%                +18,1%
Pneu moto 100/80-18                       R$ 289,90    R$ 284,16    R$ 272,54    −6,0%                +14,1%
Pneu caminhão 295/80 R22.5 (frota)      R$ 2.690,00  R$ 2.589,25  R$ 2.400,27   −10,8%                +34,8%
Roda liga leve aro 15                     R$ 489,90    R$ 495,56    R$ 465,48    −5,0%                +11,1%
Alinhamento                               R$ 120,00    R$ 126,47    R$ 138,26   +15,2%                −14,4%
Balanceamento (4 rodas)                    R$ 80,00     R$ 84,11     R$ 91,47   +14,3%                −14,0%

Tributos recolhidos pela loja por mês: hoje R$ 4.913 → 2033 R$ 33.319
```

## 3. O que a loja aprende

**Pneus ficam mais baratos.** A carga da cadeia sobre um pneu de carro cai de cerca de 28% do preço
para 23,1% em 2033 (30% "por fora" equivale a 23,1% "por dentro"). Isso acontece porque somem o IPI,
o PIS/COFINS monofásico e o ICMS calculado sobre a MVA. Mantendo a margem em reais, o pneu aro 13 pode
cair de R$ 389,90 para R$ 365,08. Se a loja não repassar a queda, a margem sobe cerca de 15%.
Os concorrentes vão repassar, então o mais provável é que a vantagem vire preço.

**Serviços ficam mais caros.** Alinhamento e balanceamento pagam hoje cerca de 8,65% (ISS + PIS/COFINS)
e passam a pagar 30% sobre o valor, quase sem crédito, porque o custo é mão de obra. Para manter a margem,
o alinhamento sobe de R$ 120 para R$ 138. Se o preço ficar parado, a margem do serviço cai 14%.
O que a loja pode fazer:
- vender serviço junto com o pneu (montagem e balanceamento "inclusos"), equilibrando a conta pelo produto;
- registrar e creditar a CBS/IBS de energia, aluguel e equipamentos, que hoje não geram crédito no presumido e ainda não estão no simulador;
- reajustar em degraus: cerca de +5% em 2027 e o restante entre 2029 e 2033.

**Roda de liga sobe em 2027 antes de cair.** Com MVA alta, o ICMS-ST continua embutido no custo
até 2028. Na revenda com ST não há ICMS destacado, então ele entra na base da CBS/IBS da loja.
O preço sobe 1,2% em 2027 e só volta ao valor de hoje em 2031. Vale negociar com o fornecedor ou rever a MVA.

**A frota é a grande oportunidade.** Hoje a transportadora paga R$ 2.690 por um pneu de caminhão e não
recupera nada. Em 2033 ela paga R$ 2.400,27 e credita R$ 553,91 de CBS/IBS, com custo líquido de
**R$ 1.846,36 (−31%)**. Para clientes empresa, comprar de quem está no regime regular de CBS/IBS
vira vantagem competitiva. Isso pesa na escolha da loja entre continuar no Simples, se fosse o caso,
e entrar no regime regular.

**O caixa muda de lugar.** Hoje a loja recolhe uns R$ 4,9 mil por mês, quase tudo de ISS e PIS/COFINS
da oficina. Em 2027 passa a uns R$ 19,5 mil e em 2033 a R$ 33,3 mil, porque cada elo da cadeia passa a
recolher sobre o próprio valor agregado. Não é imposto a mais: é imposto que antes vinha embutido
no custo do pneu e agora sai da loja, com crédito do que ela paga ao fornecedor. Mesmo assim, exige:
- emissor de NF-e/NFC-e com os grupos de IBS/CBS (a calculadora gera e valida o XML: `POST /xml/generate`);
- capital de giro para o split payment, em que o imposto é retido na liquidação do cartão ou Pix;
- conferir se o fornecedor destaca a CBS/IBS corretamente, porque o crédito da loja depende disso.

**A alíquota ainda pode mudar.** No relatório, a tabela de sensibilidade mostra o pneu aro 13 entre
−6,4% e −8,9% e o alinhamento entre +12,1% e +15,2%, conforme o cenário. A direção não muda.

## 4. Rotina sugerida

1. **Agora (2026)**: montar o catálogo com os 20 a 50 itens que mais faturam e rodar os três cenários.
2. **Quando o Senado fixar a CBS de 2027** (prazo de 15/12/2026): atualizar `CENARIOS` e rodar de novo.
3. **Antes de cada tabela de preços**: rodar com os custos novos dos fornecedores.
4. **Na negociação com frotas**: usar a coluna "custo para cliente empresa" como argumento de venda.

O relatório completo fica em `resultado/relatorio.html`.
