# D-LIST: base quinzenal de itens para sair do sortimento

O script lê as vendas, o estoque e o mercado, aplica a regra de negócio e entrega o resultado de
duas formas: **uma tela (Streamlit)** com os itens sugeridos e **um arquivo Excel** para o Qlik.
Atende as 29 lojas das duas bandeiras: **Rede Top** (varejo) e **Preceiro** (atacado).

```powershell
.venv\Scripts\python main.py                  # calcula (~2 min) e abre a tela
.venv\Scripts\python main.py --sem-calculo    # só abre a tela, com o último cálculo
.venv\Scripts\python main.py --so-calcular    # só calcula (uso do servidor)
```

## A tela

Em cima, a lista de itens sugeridos (filtros na lateral: bandeira, lista, departamento,
comprador e busca). **Clique em uma linha** e, embaixo, aparece o item com três abas:

| Aba | O que mostra |
|---|---|
| **Subgrupo (nosso)** | todos os itens do subgrupo, do que mais vende ao que menos vende: posição, decil (1 melhor, 10 pior), curva ABC, venda na janela, meses com venda, medianas do item e do subgrupo, preço médio, crescimento e Price Index. O item analisado fica em amarelo; em vermelho, o que está abaixo da mediana do subgrupo |
| **Mercado** | o ranking da categoria Scantrack: rank, decil, curva ABC, faturamento, unidades, preço médio, crescimento e se o item **está no nosso mix** (e em qual subgrupo) |
| **Vendas mês a mês** | venda, margem % e preço médio de cada mês |

Posição e decil seguem a **venda média por mês** (a mesma usada no quadrante); as medianas são
para referência. **Price Index** = nosso preço médio ÷ preço médio do mercado (100 = igual).

**Períodos** (também descritos no topo da tela):
- **Dados internos:** ano móvel = os últimos 12 meses fechados (hoje, nov/2025 a out/2026).
  *Var. % da nossa venda* compara esse ano móvel com os 12 meses anteriores.
- **Mercado:** o valor da coluna `Periods` da base do Scantrack (hoje, "últimas 52 semanas, até a
  semana 45 (08/11/26)"). *Var. % do mercado* compara com o mesmo período do ano anterior. Os dois
  períodos não terminam no mesmo dia (o nosso fecha no fim do mês).
- **Mediana do subgrupo:** é a mediana da coluna "Mediana venda/mês" entre os itens listados na
  tabela (no Excel, `=MEDIANA(coluna)`). Há um botão para baixar a tabela e conferir.

> **Segurança:** a tela ainda **não tem login**. Rode-a só no seu computador ou numa rede
> interna/VPN, nunca exposta. Veja o [deploy/README.md](deploy/README.md).

## O arquivo do Qlik

`data/output/dlist_qlik.xlsx`. **Toda aba tem a coluna `data_geracao`** (a data em que a
informação foi gerada).

---

### As abas

Duas abas, ambas com a coluna `data_geracao` (a data em que o arquivo foi gerado):

| Aba | Para quê |
|---|---|
| `lista_para_decidir` | **Para ler e filtrar no Excel.** Só os itens sugeridos (2.652), em português, cada um com a posição no subgrupo e ao lado da mediana do subgrupo |
| `skus` | **Para o Qlik.** Uma linha por SKU × bandeira, com a classificação de todos os itens analisados |

#### Colunas da `lista_para_decidir`
| Coluna | Significado |
|---|---|
| Lista | `1-Principal` (para decidir), `2-Revisar` (o mercado diz que vende bem, vale conferir) ou `3-Outros` |
| Itens no subgrupo / Posição em venda / Posição em margem % | com quantos itens o produto foi comparado e a posição dele (1 = o melhor; 29 de 29 = o pior) |
| Venda R$/mês, Unid./mês, Margem % | desempenho do item no ano móvel, cada um ao lado da **mediana do subgrupo** |
| Mercado | "Vende bem no mercado" (top 10% da categoria), "Também é fraco no mercado", "Mercado neutro" ou "Sem dado de mercado" |
| Lojas ativas, Estoque | em quantas lojas o item está ativo e o estoque atual (unidades e R$ a custo) |

#### Colunas da `skus`
- **Identificação:** `chave_sku` (`Rede Top|12345`), `bandeira`, `cod_produto`, `cod_barras`, `produto`,
  `departamento`, `grupo`, `subgrupo`, `comprador`, `gerente`, `mes_referencia` (último mês fechado).
- **Resultado:** `lista` (`principal`, `revisar`, `outros`; vazio = não sugerido), `quadrante`,
  `prioridade` (`alta` ou `normal`, só para o D-List), `sinal_mercado`, `motivo` (texto).
- **Itens novos:** `situacao_novo` (para quem começou a vender nos últimos 6 meses) e
  `alerta_maturacao` (verdadeiro = ainda não analisado, mas já está entre os 25% piores do
  subgrupo; é um aviso, não é D-LIST), `primeira_venda`.
- **Desempenho:** `venda_media_mes`, `qtde_media_mes`, `margem_pct` e, para comparar, o
  `skus_no_subgrupo`, as posições (`posicao_venda_subgrupo`, `posicao_margem_subgrupo`) e as
  medianas do subgrupo (`subgrupo_venda_mediana`, `subgrupo_qtde_mediana`, `subgrupo_margem_mediana`).
- **Estoque:** `lojas_ativas`, `estoque_total`, `valor_estoque` (a custo).

---

---

## 2. A regra de negócio

**O que entra na análise**
- Itens com código de barras real (8 dígitos ou mais) e não pesáveis. Exceções: Mercearia Doce e
  Bazar entram mesmo assim (menos "vale gás"), e o código de barras 4918455.
- Só itens **ativos em pelo menos uma loja da bandeira** (tirar da D-LIST é bloquear).
- **Açougue e FLV ficam de fora.**
- Janela: **ano móvel, últimos 12 meses fechados.** O mês em andamento nunca entra.

**O item já pode ser analisado?**
- *Em maturação*: menos de 90 dias desde a primeira venda. Não é analisado.
- *Poucos dados*: passou dos 90 dias, mas tem menos de 3 meses de venda para avaliar.
- *Maduro*: é analisado. Item que ficou 6 meses sem vender e voltou conta como novo.

**Camada 1: quadrante.** Cada item é comparado só com os do **mesmo subgrupo e da mesma
bandeira**, pela **mediana** de venda em R$ e de margem % (a lista também mostra a mediana do subgrupo):

|  | Margem alta | Margem baixa |
|---|---|---|
| **Venda alta** | Estrela | Atenção |
| **Venda baixa** | Nicho | **D-List** |

Só o quadrante D-List é candidato. (Nicho e Atenção sempre têm o mesmo número de itens: a mediana
divide o subgrupo ao meio em cada medida, então a conta fecha igual.)

**Camada 2: prioridade.** Dos D-List, *prioridade alta* = pior quartil (pior terço em subgrupo de
3 a 7 itens) em **unidades e em margem %** ao mesmo tempo. Travas por subgrupo: no máximo 25% dos
itens saem por rodada e sempre ficam pelo menos 3. Subgrupo com menos de 3 itens não é analisado.

**Camada 3: mercado** (Nielsen: canal "L4L AS Int SC" para Rede Top e "L4L C&C Int SC" para
Preceiro). *Contesta* = o item está entre os **10% que mais vendem da categoria** no mercado, então o
problema pode ser nosso (preço, exposição, ruptura). *Confirma* = curva C na metade de baixo da
categoria. A base do mercado tem centenas de itens por categoria e os nossos são quase todos da
"cabeça" dela; um corte mais largo (curva A ou 1º quartil) fazia 77% dos itens contestarem.

**Listas:** `principal` = prioridade alta e o mercado não contesta. `revisar` = prioridade alta,
mas o mercado contesta. `outros` = demais sugestões.

A curva ABC existe no cálculo só como informação auxiliar. Não decide nada e não há decil.

**Itens novos e alerta.** Novo = primeira venda nos últimos 6 meses (a base não traz a data de
cadastro). *Alerta* = item em maturação ou com poucos dados que, desde que entrou, está no pior
quartil do subgrupo em unidades e margem (precisa de 2 meses de venda e 3 itens maduros para
comparar). **Não é sugestão de D-LIST.**

---

## 3. Dados

| Arquivo | Origem |
|---|---|
| `data/input/vendas.parquet` (ou `2024.xlsx`, `2025.xlsx`...) | gestor, quinzenal |
| `data/input/fato_produto_unidade_estoque.parquet` | gestor, diário |
| `data/input/export.xlsx` | mercado (Nielsen) |
| `data/output/dlist_qlik.xlsx` | **gerado**: o que o Qlik lê |
| `data/output/*.parquet` | **gerado**: o que a tela lê (classificação, vendas mensais e mercado) |

Nada dentro de `data/` vai para o git. Em produção os parquets vêm de uma pasta de rede (CIFS):
veja [deploy/README.md](deploy/README.md).

---

## 4. Código

```
main.py            ponto de entrada (busca os arquivos do gestor, roda a análise e abre a tela)
streamlit_app.py   a tela
app/
  analise.py       a análise completa e a gravação do Excel do Qlik
  sales.py         elegibilidade e limpeza das vendas
  maturity.py      primeira venda e fase de maturação
  metrics.py       venda, margem e unidades no ano móvel
  classify.py      camadas 1 e 2 e as listas
  market.py        camada 3: mercado
  stock.py         estoque: itens ativos e valor parado
  dossie.py        as tabelas de um item (subgrupo, mercado, meses)
  formato.py       números no padrão brasileiro e cores da tela
  novos.py         itens novos e alerta de maturação
  curves.py        curva ABC
  fetch.py         traz os parquets da pasta de rede do gestor
  config.py        caminhos, lojas e variáveis de ambiente
tests/             testes automáticos
```

```powershell
.venv\Scripts\python -m pytest -q
.venv\Scripts\python -m pylint app tests main.py streamlit_app.py
```

Os números da regra ficam em constantes no topo de cada arquivo: `maturity.py` (90 dias, reentrada
em 6 meses, mínimo de 3 meses de avaliação), `classify.py` (25%, mínimo de 3 itens, quartil),
`market.py` (top 10% do mercado) e `novos.py` (janela de 6 meses, 2 meses para alerta).
