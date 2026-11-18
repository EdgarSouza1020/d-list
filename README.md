# D-LIST: base quinzenal de itens para sair do sortimento

O script lê as vendas, o estoque e o mercado, aplica a regra de negócio e gera **um arquivo
Excel** que o Qlik consome. Atende as 29 lojas das duas bandeiras: **Rede Top** (varejo) e
**Preceiro** (atacado).

```powershell
.venv\Scripts\python main.py        # ~3 minutos
```
Resultado: `data/output/dlist_qlik.xlsx`. **Toda aba tem a coluna `data_geracao`** (a data em que
a informação foi gerada). Aprovação, parecer e visões ficam por conta do Qlik.

---

## 1. O arquivo do Qlik

Seis abas. A aba **`dicionario`** explica cada aba e cada coluna (um teste garante que nenhuma
coluna fica sem explicação).

| Aba | Para quê |
|---|---|
| `lista_para_decidir` | **Para ler e filtrar no Excel.** Só os itens sugeridos (2.652), em português, cada um ao lado da mediana do seu subgrupo |
| `dicionario` | o que é cada aba e cada coluna |
| `skus` | Qlik: uma linha por SKU × bandeira, com a classificação de todos os itens (26 colunas) |
| `movimento_mensal` | Qlik: SKUs que entraram e saíram por mês e o peso dos novos no faturamento, por departamento, grupo, subgrupo, comprador e gerente |
| `funil_novos` | Qlik: a foto mensal dos itens novos, uma linha por etapa, já com a explicação de cada uma |
| `vendas_mensais` | Qlik: venda, unidades e margem de cada SKU por mês (histórico do item) |

`skus` e `vendas_mensais` se ligam pela coluna **`chave_sku`** (`Rede Top|12345`).

Na aba `movimento_mensal`, filtre por **`saida_confirmada`**: as saídas dos 2 últimos meses ainda
não existem (o item só sai depois de 3 meses sem vender), então o zero ali **não** significa que
ninguém saiu. Para o % do faturamento dos novos: `sum(venda_dos_novos) / sum(venda_total)`.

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

**Entradas e saídas.** *Entrou* = primeira venda no mês. *Saiu* = 3 meses fechados sem vender.
A venda dos novos é **bruta**: não desconta o que o item tirou de outros itens.

---

## 3. Dados

| Arquivo | Origem |
|---|---|
| `data/input/vendas.parquet` (ou `2024.xlsx`, `2025.xlsx`...) | gestor, quinzenal |
| `data/input/fato_produto_unidade_estoque.parquet` | gestor, diário |
| `data/input/export.xlsx` | mercado (Nielsen) |
| `data/output/dlist_qlik.xlsx` | **gerado**: o que o Qlik lê |
| `data/historico_novos.parquet` | **gerado**: memória mensal do funil dos itens novos. **Faça backup:** o passado não dá para recalcular |

Nada dentro de `data/` vai para o git. Em produção os parquets vêm de uma pasta de rede (CIFS):
veja [deploy/README.md](deploy/README.md).

---

## 4. Código

```
main.py            ponto de entrada (busca os arquivos do gestor e roda a análise)
app/
  analise.py       a análise completa e a gravação do Excel do Qlik
  sales.py         elegibilidade e limpeza das vendas
  maturity.py      primeira venda e fase de maturação
  metrics.py       venda, margem e unidades no ano móvel
  classify.py      camadas 1 e 2 e as listas
  market.py        camada 3: mercado
  stock.py         estoque: itens ativos e valor parado
  novos.py         itens novos, alerta e base de entradas e saídas
  curves.py        curva ABC
  fetch.py         traz os parquets da pasta de rede do gestor
  config.py        caminhos, lojas e variáveis de ambiente
tests/             testes automáticos
```

```powershell
.venv\Scripts\python -m pytest -q
.venv\Scripts\python -m pylint app tests main.py
```

Os números da regra ficam em constantes no topo de cada arquivo: `maturity.py` (90 dias, reentrada
em 6 meses, mínimo de 3 meses de avaliação), `classify.py` (25%, mínimo de 3 itens, quartil) e
`novos.py` (janela de 6 meses, 3 meses sem venda para sair, 2 meses para alerta).
