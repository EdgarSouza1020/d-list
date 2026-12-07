# Guia para reproduzir a tela no Qlik: arquivo, coluna e cálculo

Para quem vai montar as visões no Qlik. Para **cada elemento da tela** (Streamlit), este guia diz
qual arquivo usar, qual coluna, e como filtrar, somar ou calcular para chegar **no mesmo número**.

> **Como este guia foi validado.** Cada receita abaixo foi refeita **usando só os parquets**
> (com pandas) e comparada com o que o Streamlit mostra, em 5 itens das duas bandeiras. Todas
> bateram. Os exemplos numéricos vêm da geração de **23/11/2026**. O guia **não foi testado dentro
> do Qlik**: as fórmulas estão em pseudo-código simples (`&` junta textos, como no Qlik).
>
> Para entender a **regra de negócio** (por que um item entra na lista), veja
> [logica_de_negocio.md](logica_de_negocio.md). Este guia trata de **como ler os arquivos**.

---

## 0. Antes de começar

### 0.1 Os arquivos
Pasta: `\\bi\Fonte de Dados\fato_dlist`. Cada rodada grava 5 arquivos parquet com a **data de geração
no nome**:

| Arquivo | Uma linha por | Linhas (23/11) |
|---|---|---|
| `skus_AAAA-MM-DD.parquet` | SKU × bandeira | 18.780 |
| `mercado_AAAA-MM-DD.parquet` | item do mercado em cada categoria | 158.360 |
| `vendas_mensais_AAAA-MM-DD.parquet` | SKU × mês | 484.523 |
| `periodos_AAAA-MM-DD.parquet` | (uma linha) | 1 |
| `funil_previo_AAAA-MM-DD.parquet` | etapa × bandeira (o que fica de fora antes da análise) | 10 |

- **Os dias anteriores ficam na pasta.** Carregue com `skus_*.parquet` e use a coluna
  `data_geracao` para ficar com a geração mais recente (ou para comparar gerações).
- Toda tabela tem `data_geracao` (data, sem hora) como **primeira coluna**.

### 0.2 Como as tabelas se ligam
```
skus ──── chave_sku ──── vendas_mensais
skus ──── (bandeira + mercado_categoria = bandeira + categoria) ──── mercado
```
- `chave_sku` é o texto `Bandeira|cod_produto` (exemplo: `Rede Top|1538403`).
- Para ligar `skus` ao `mercado`, crie uma chave nos dois lados: `bandeira & '|' & mercado_categoria`
  em `skus` e `bandeira & '|' & categoria` em `mercado`.
- `mercado.chave_sku` só vem preenchida para os itens que são **nossos** (`no_nosso_mix = sim`).
- **Cuidado com chaves sintéticas.** As tabelas repetem nomes de coluna (`bandeira`, `cod_barras`,
  `chave_sku`, `data_geracao`) e o Qlik liga tudo que tem o mesmo nome. Renomeie as colunas no
  carregamento (ou use `QUALIFY`) para sobrarem só as chaves que você quer.

### 0.3 Seis regras de ouro
1. **Não refaça a regra de negócio no Qlik.** O quadrante, a prioridade, a curva ABC e a lista de
   D-LIST já vêm prontos. Use as colunas.
2. **Sempre respeite a bandeira.** A mesma mercadoria aparece uma vez em cada bandeira, com números
   diferentes. Sem filtrar, você soma o item duas vezes.
3. **Não some nem tire média de medianas, posições ou decis.** Mostre o valor da linha.
4. **"Item analisado" não é "tem posição preenchida".** Itens de subgrupo pequeno
   (`quadrante = sem_comparaveis`) **têm** posição, decil e curva preenchidos, mas **não são
   analisados**. Para saber se o item entra na comparação, use
   `quadrante` **diferente de** `em_maturacao` **e** `sem_comparaveis`.
5. **Porcentagens vêm em decimal**: `0,1315` é 13,1%. Formate como porcentagem.
6. **Vazio tem dois jeitos**: texto vazio (`''`) em `prioridade` e `situacao_novo`; nulo nas colunas
   numéricas e nas de mercado. Trate os dois.

### 0.4 Constante que não está nos arquivos
**Total de lojas por bandeira**, usado em "Lojas com o item ativo": **Rede Top = 23** e
**Preceiro = 6**.

---

## 1. Mapa rápido: elemento da tela → arquivo

| Elemento da tela | Arquivo | Seção |
|---|---|---|
| Quadro de períodos (topo) | `periodos` | 2.1 |
| Cartões e lista de D-LIST | `skus` | 2.2 |
| Cabeçalho do item | `skus` | 2.3 |
| Aba **Subgrupo (nosso)** | `skus` | 2.4 |
| Aba **Mercado** | `mercado` (+ `skus`) | 2.5 |
| Aba **Vendas mês a mês** (gráficos e tabela) | `vendas_mensais` (+ `periodos`) | 2.6 |
| **Visão geral da análise** (do total à D-LIST) | `skus` e `funil_previo` | 2.7 |

---

## 2. Passo a passo por elemento

### 2.1 Quadro de períodos (topo da tela)
Arquivo: **`periodos`** (uma linha).

| Texto na tela | Coluna | Exemplo |
|---|---|---|
| Ano móvel (últimos 12 meses fechados) | `ano_movel` | nov/2025 a out/2026 |
| A variação compara com os 12 meses anteriores | `ano_anterior` | nov/2024 a out/2025 |
| Período do mercado | `mercado_periodo` | últimas 52 semanas, até a semana 45 (08/11/26) |
| Início e fim do ano móvel (datas) | `ano_movel_inicio`, `ano_movel_fim` | 01/11/2025 e 01/10/2026 |

`mercado_periodo_original` é o texto cru da base da Nielsen (`ult 52 sem - até s45 08/11/26`).

### 2.2 Lista de D-LIST e cartões
Arquivo: **`skus`**.

**Passo 1. Filtro da lista:** `na_dlist = verdadeiro`. A tela ainda oferece filtros opcionais:
`bandeira`, `departamento`, `comprador` e uma busca por texto em `produto`, `cod_produto` e
`cod_barras`.

**Passo 2. Ordem:** `valor_estoque` do maior para o menor.

**Passo 3. Colunas:**

| Coluna da tela | Coluna do arquivo | Como montar |
|---|---|---|
| Bandeira | `bandeira` | direto |
| Produto | `produto` | direto |
| Código | `cod_produto` | direto |
| Subgrupo | `subgrupo` | direto |
| Comprador | `comprador` | direto |
| Posição (venda) | `posicao_venda_subgrupo` e `skus_no_subgrupo` | `posicao_venda_subgrupo & ' de ' & skus_no_subgrupo` (exemplo: `27 de 29`) |
| Decil | `decil_venda_subgrupo` | direto (1 = melhor, 10 = pior) |
| Mercado | `performance_mercado` e `mercado_curva` | `performance_mercado & ' \| Curva ' & mercado_curva`. Se `mercado_curva` estiver vazia, só `performance_mercado` ("Sem dado de mercado") |
| Faturamento do item no mercado – 52 semanas (R$) | `mercado_valor` | direto |
| Estoque (R$ a custo) | `valor_estoque` | direto |

**Passo 4. Cartões do topo** (sobre as linhas que estão na lista, já com os filtros):

| Cartão | Cálculo |
|---|---|
| Itens na lista | contar as linhas (`chave_sku`) |
| Estoque parado (a custo) | soma de `valor_estoque` |
| Venda dos itens no ano móvel | soma de `venda_ano_movel` |

> Um produto que está na lista nas **duas bandeiras** conta **2** itens, como na tela.

### 2.3 Cabeçalho do item (item escolhido na lista)
Arquivo: **`skus`**, a linha do item (`chave_sku`).

| Na tela | Coluna | Como montar |
|---|---|---|
| Posição (venda) | `posicao_venda_subgrupo`, `skus_no_subgrupo` | `27 de 29` |
| Decil (1 melhor, 10 pior) | `decil_venda_subgrupo` | direto |
| Curva ABC | `curva_abc` | direto (A, B ou C) |
| Mercado | `performance_mercado`, `mercado_curva` | igual à lista |
| Faturamento do item no mercado – 52 semanas | `mercado_valor` | direto |
| Estoque (a custo) | `valor_estoque` | direto |
| Lojas com o item ativo | `lojas_ativas` | `lojas_ativas & ' de ' & total de lojas da bandeira` (Rede Top 23, Preceiro 6) |
| Faixa azul com o motivo | `motivo` | texto pronto |

Nome completo, hierarquia (`departamento` › `grupo` › `subgrupo`), `cod_barras`, `comprador` e
`gerente` vêm direto da mesma linha.

### 2.4 Aba "Subgrupo (nosso)"
Arquivo: **`skus`**. É a tabela com **todos os itens do subgrupo do item escolhido**.

**Passo 1. Filtro (as quatro condições juntas):**
1. `bandeira` = a do item;
2. `grupo` = o do item;
3. `subgrupo` = o do item;
4. `quadrante` diferente de `em_maturacao` e de `sem_comparaveis`.

> Use `grupo` **e** `subgrupo`: o mesmo nome de subgrupo pode existir em grupos diferentes.

**Passo 2. Ordem:** `posicao_venda_subgrupo` crescente (equivale a `venda_media_mes` decrescente).

**Passo 3. Colunas:**

| Coluna da tela | Coluna do arquivo |
|---|---|
| Posição (venda) | `posicao_venda_subgrupo` |
| Decil (1 melhor, 10 pior) | `decil_venda_subgrupo` |
| Curva ABC | `curva_abc` |
| Produto | `produto` |
| Código | `cod_produto` |
| Subgrupo (nosso) | `subgrupo` |
| Categoria Nielsen do mercado | `mercado_categoria` |
| **Venda total – ano móvel (R$)** | `venda_ano_movel` |
| **Qtde. total vendida – ano móvel** | `qtde_ano_movel` |
| **Margem % total – ano móvel** | `margem_pct_ano_movel` |
| Margem % do subgrupo | `subgrupo_margem_pct` |
| Meses com venda (no ano móvel) | `meses_com_venda` |
| Mediana venda/mês – ano móvel (R$) | `venda_mediana_mes` |
| Mediana do subgrupo: venda/mês (R$) | `subgrupo_venda_mediana_mes` |
| Mediana unidades/mês – ano móvel | `qtde_mediana_mes` |
| Mediana do subgrupo: unidades/mês | `subgrupo_qtde_mediana_mes` |
| Preço médio – ano móvel (R$) | `preco_medio` |
| Var. % da nossa venda (ano móvel vs 12 meses anteriores) | `var_venda_pct` |
| Var. % do mercado (período do mercado vs ano anterior) | `var_mercado_pct` |
| Price Index | `price_index` |

> Na tela, os cabeçalhos das colunas de ano móvel trazem o período, por exemplo
> "Venda total – ano móvel nov/25 a out/26 (R$)". Aqui eles estão abreviados.
>
> A "Margem % do subgrupo" **não é uma mediana**: é a margem total do subgrupo (margem ÷ venda de
> todos os itens somados). Para conferir: `subgrupo_margem_pct` = soma(`margem_pct_ano_movel` ×
> `venda_ano_movel`) ÷ soma(`venda_ano_movel`) dos itens comparáveis.

**Passo 4. Destaques da tela:**
- a linha do **item escolhido** em amarelo;
- em **vermelho**, nos outros itens, quando:
  `margem_pct_ano_movel < subgrupo_margem_pct`, ou
  `venda_mediana_mes < subgrupo_venda_mediana_mes`, ou
  `qtde_mediana_mes < subgrupo_qtde_mediana_mes`;
- cores do decil (verde = 1 até vermelho = 10) e da curva ABC (A verde, B amarelo, C vermelho);
- variações (`var_venda_pct`, `var_mercado_pct`): verde se positivas, vermelho se negativas.

### 2.5 Aba "Mercado"
Arquivo: **`mercado`**. É o ranking de **toda a categoria Nielsen** do item.

**Passo 1. Descobrir a categoria:** em `skus`, `mercado_categoria` do item. Se estiver **vazia**,
o item não aparece na pesquisa: a tela mostra "Este item não aparece na pesquisa de mercado" e
nenhuma tabela.

**Passo 2. Filtro:** em `mercado`, `bandeira` = a do item **e** `categoria` = `mercado_categoria`
do item.

**Passo 3. Ordem:** `ranking` crescente (1 = o que mais fatura).

**Passo 4. Colunas:**

| Coluna da tela | Coluna do arquivo |
|---|---|
| Rank | `ranking` |
| Decil (1 melhor, 10 pior) | `decil` |
| Curva ABC | `curva_abc` |
| Item | `item` |
| Cód. barras | `cod_barras` |
| Categoria Nielsen do mercado | `categoria` |
| Subgrupo (nosso), se está no mix | `subgrupo_nosso` (vazio quando não é nosso) |
| Faturamento do item no mercado (R$) | `faturamento` |
| Unidades | `unidades` |
| Preço médio (R$) | `preco_medio` |
| Var. % do mercado (período vs ano anterior) | `var_mercado_pct` |
| Está no nosso mix? | `no_nosso_mix` (`sim` ou `não`) |

**Passo 5. Destaque:** a linha com `cod_barras` igual ao do item escolhido, em amarelo.

**Opções de visualização da tela:**
- **Em torno do item** (padrão): linhas com `ranking` entre o do item **menos 15** e **mais 15**;
- **Categoria inteira**: sem esse corte;
- **Só o que está no nosso mix**: `no_nosso_mix = sim`.

`itens_categoria` (total de itens da categoria) e `participacao` (fatia do item no faturamento da
categoria) também estão no arquivo, mas a tela não os mostra nessa tabela.

### 2.6 Aba "Vendas mês a mês"
Arquivo: **`vendas_mensais`** (e `periodos` para a janela de 12 meses).

**Passo 1. Filtro:** `chave_sku` = a do item.

**Passo 2. Valores do mês** (cada mês já vem em **uma linha** com o total de todas as lojas da
bandeira; some por `mes_ref` por segurança):

| Na tela | Cálculo |
|---|---|
| Mês | `mes_ref` (sempre o dia 1), exibido como `nov/25` (gráfico) ou `11/2025` (tabela) |
| Venda (R$) | soma de `venda` |
| Unidades | soma de `qtde` |
| Margem (R$) | soma de `margem` |
| **Margem %** | `margem ÷ venda`, **só quando a venda é maior que zero** (senão, vazio) |
| **Preço médio (R$)** | `venda ÷ qtde`, **só quando a qtde é maior que zero** (senão, vazio) |

**Passo 3. Mês sem venda aparece com zero.** O arquivo **não traz linha** para o mês em que o item
não vendeu. A tela completa o calendário **do primeiro mês do item até `ano_movel_fim`**
(`periodos`), com zero em venda, unidades e margem. No Qlik, use um calendário mestre.

**Passo 4. Gráficos: só o ano móvel.** Limite os dois gráficos aos meses com `mes_ref` entre
`ano_movel_inicio` e `ano_movel_fim` (`periodos`). São sempre **12 meses**.
- *Venda por mês (R$)*: barras de `venda`.
- *Margem % de cada mês*: linha da margem % do mês. Nos meses sem venda a linha **quebra**
  (não ligue pontos que não existem).

**Passo 5. Tabela: todo o histórico.** Mesmas colunas, **sem o corte dos 12 meses**: do primeiro mês
do item até `ano_movel_fim`, com o **mês mais recente em cima**.

> ### Alerta: o gráfico não soma, necessariamente, a "Venda total – ano móvel"
> A coluna `venda_ano_movel` (em `skus`) **não conta os 3 meses de maturação** dos itens que
> começaram a vender há menos de 15 meses, e só soma os meses com unidades positivas. O gráfico e a
> tabela mostram **todos os meses**. Por isso, para esses itens, a soma dos 12 meses do gráfico é
> **maior** que `venda_ano_movel`.
> Na geração de 23/11, isso acontece em **1.580 dos 9.136 itens analisados** (e em 163 dos 404 da
> lista). **É assim também na tela.** Portanto: use `skus` para os números do ano móvel e
> `vendas_mensais` só para o histórico mês a mês. **Não reconstrua `venda_ano_movel` somando
> `vendas_mensais`.**

### 2.7 Visão geral da análise (do total de itens até a D-LIST)
Arquivo: **`skus`**. São contagens de linhas (`chave_sku`), com os mesmos filtros da tela
(`bandeira`, `departamento`, `comprador`). Cada linha é um SKU **por bandeira**.

| Número na tela | Como contar |
|---|---|
| Itens no sortimento ativo | todas as linhas |
| Fora da análise: em maturação | `quadrante = em_maturacao` |
| Fora da análise: subgrupo com menos de 15 itens | `quadrante = sem_comparaveis` |
| **Itens analisados** | total − em maturação − sem comparáveis |
| Estrela / Nicho / Atenção / D-List | `quadrante = estrela` / `nicho` / `atencao` / `d_list` |
| Dos D-List, no pior quartil em unidades e margem | `prioridade = alta` |
| Curva A do subgrupo: ficam no sortimento | `protegido_curva_a = verdadeiro` |
| Cortados pelo limite de 25% por subgrupo | `prioridade = alta` − protegidos − na D-LIST |
| **Na lista de D-LIST** | `na_dlist = verdadeiro` |

A frase da tela é: "Foram analisados **X** itens: A estrela, B nicho, C atenção e D D-List. Destes,
E seguem para a lista de D-LIST", com X = analisados, A a D = os quatro quadrantes e E = `na_dlist`.
O "% dos itens analisados" de cada quadrante é o quadrante dividido pelos analisados. As quatro
contagens de quadrante somam sempre os itens analisados.

**De onde vêm os itens (antes da análise).** O primeiro número ("Itens no sortimento ativo") já é
o resultado de vários filtros que acontecem **antes** de a tabela `skus` existir. Para mostrar o que
ficou de fora, use a tabela **`funil_previo`**: uma linha por etapa e bandeira, com `etapa`, `ordem`
(a sequência), `bandeira` e `itens` (**quantos itens sobram depois dessa etapa**). Para uma etapa,
some `itens` das bandeiras escolhidas; "saíram nesta etapa" é `itens` da etapa anterior menos `itens`
da etapa (a primeira etapa não tem). A última etapa ("entram na análise") é igual ao total de `skus`.

---

## 3. Dicionário das colunas

### 3.1 `skus` (uma linha por SKU × bandeira)

**Identificação**

| Coluna | Tipo | O que é |
|---|---|---|
| `data_geracao` | data | quando o arquivo foi gerado |
| `chave_sku` | texto | `Bandeira\|cod_produto`, a chave única da linha |
| `mes_referencia` | data | último mês fechado usado na análise (dia 1) |
| `bandeira` | texto | Rede Top ou Preceiro |
| `cod_produto`, `cod_barras` | texto | códigos do produto |
| `produto`, `departamento`, `grupo`, `subgrupo` | texto | descrição e hierarquia |
| `comprador`, `gerente` | texto | responsáveis |

**Resultado da análise**

| Coluna | Tipo | O que é |
|---|---|---|
| `na_dlist` | booleano | **verdadeiro = o item está na lista de D-LIST** |
| `protegido_curva_a` | booleano | cumpriria os critérios, mas é curva A do subgrupo e ficou de fora |
| `quadrante` | texto | `estrela`, `nicho`, `atencao`, `d_list`, `em_maturacao` ou `sem_comparaveis` |
| `prioridade` | texto | `alta` ou `normal` (só para `d_list`); **vazio (`''`)** nos demais |
| `motivo` | texto | explicação em linguagem natural |

**Posição no subgrupo** (1 = o melhor)

| Coluna | Tipo | O que é |
|---|---|---|
| `skus_no_subgrupo` | número | quantos itens foram comparados no subgrupo |
| `posicao_venda_subgrupo` | número | posição pela venda média mensal |
| `decil_venda_subgrupo` | número | `CEIL(posição × 10 ÷ skus_no_subgrupo)`; 1 = melhores, 10 = piores |
| `curva_abc` | texto | A, B ou C dentro do subgrupo (venda média mensal) |
| `posicao_margem_subgrupo` | número | posição pela margem % total |

**Ano móvel** (12 meses fechados; só meses com venda, a partir do fim da maturação)

| Coluna | Tipo | O que é |
|---|---|---|
| `venda_ano_movel` | número | venda total em R$ |
| `qtde_ano_movel` | número | unidades vendidas no total (**não é mensal**) |
| `margem_pct_ano_movel` | número | margem total ÷ venda total (decimal; **pode ser negativa**) |
| `subgrupo_margem_pct` | número | a mesma conta para o subgrupo todo (itens comparáveis somados) |
| `meses_com_venda` | número | meses do ano móvel com venda |
| `venda_media_mes` | número | `venda_ano_movel ÷ meses_com_venda` (é a base do quadrante, da posição e da curva) |

**Medianas** (mediana dos meses com venda do item; a do subgrupo é a mediana entre os itens)

| Coluna | Tipo | O que é |
|---|---|---|
| `venda_mediana_mes`, `subgrupo_venda_mediana_mes` | número | venda mensal (R$) |
| `qtde_mediana_mes`, `subgrupo_qtde_mediana_mes` | número | unidades por mês |

**Preço e variações**

| Coluna | Tipo | O que é |
|---|---|---|
| `preco_medio` | número | `venda_ano_movel ÷ qtde_ano_movel` |
| `price_index` | número | `preco_medio ÷ mercado_preco_medio × 100` (100 = igual ao mercado) |
| `var_venda_pct` | número | venda do ano móvel ÷ venda dos 12 meses anteriores − 1 (decimal; vazio se não havia venda no ano anterior) |
| `var_mercado_pct` | número | faturamento do período do mercado ÷ o mesmo período do ano anterior − 1 |

**Mercado** (vazio quando o código de barras não aparece na pesquisa)

| Coluna | Tipo | O que é |
|---|---|---|
| `performance_mercado` | texto | Boa, Razoável ou Baixa performance no mercado (curva A, B ou C), ou "Sem dado de mercado" |
| `mercado_categoria` | texto | categoria Nielsen do item |
| `mercado_ranking`, `mercado_itens_categoria` | número | posição do item e total de itens da categoria |
| `mercado_curva` | texto | curva ABC do item na categoria |
| `mercado_valor` | número | faturamento **do item** no mercado (R$, 52 semanas) |
| `mercado_unidades`, `mercado_preco_medio` | número | unidades e preço médio do item no mercado |
| `mercado_periodo` | texto | período do mercado (texto cru da Nielsen) |

**Itens novos e estoque**

| Coluna | Tipo | O que é |
|---|---|---|
| `primeira_venda` | data | primeiro mês de venda do ciclo atual do item |
| `situacao_novo` | texto | `Em maturação`, `Boa performance` ou `Sugestão de D-LIST` (para quem começou a vender nos últimos 6 meses); **vazio (`''`)** nos demais |
| `alerta_maturacao` | booleano | item ainda em maturação que já está entre os 25% piores do subgrupo (aviso; não é D-List) |
| `lojas_ativas` | número | em quantas lojas da bandeira o item está ativo |
| `estoque_total`, `valor_estoque` | número | unidades em estoque hoje e valor a custo (R$) |

**Quando cada coluna vem vazia**

| Situação do item | O que fica vazio |
|---|---|
| `em_maturacao` | posição, decil, curva, medianas do item e do subgrupo, margem %, preço médio, price index. `venda_ano_movel` vale 0 |
| `sem_comparaveis` | nada de desempenho fica vazio, **mas o item não foi analisado**: ignore posição, decil e curva |
| qualquer um, sem mercado | `mercado_*`, `price_index` |
| qualquer um, sem ano anterior | `var_venda_pct` |

### 3.2 `mercado` (uma linha por item do mercado, por bandeira)

| Coluna | Tipo | O que é |
|---|---|---|
| `data_geracao` | data | quando foi gerado |
| `bandeira` | texto | o canal da Nielsen já convertido (Rede Top ou Preceiro) |
| `categoria` | texto | categoria Nielsen |
| `cod_barras`, `item` | texto | código de barras e descrição do item |
| `periodo_mercado` | texto | período do mercado |
| `ranking`, `itens_categoria` | número | posição pelo faturamento e total de itens da categoria |
| `decil` | número | `CEIL(ranking × 10 ÷ itens_categoria)` |
| `curva_abc` | texto | A, B ou C pelo faturamento na categoria |
| `faturamento`, `unidades`, `preco_medio` | número | do item no período |
| `var_mercado_pct` | número | contra o mesmo período do ano anterior |
| `participacao` | número | fatia do item no faturamento da categoria |
| `no_nosso_mix` | texto | `sim` ou `não` |
| `subgrupo_nosso`, `chave_sku` | texto | só quando é nosso |

### 3.3 `vendas_mensais` (uma linha por SKU × mês, só meses que tiveram movimento)

| Coluna | Tipo | O que é |
|---|---|---|
| `data_geracao` | data | quando foi gerado |
| `chave_sku`, `bandeira`, `cod_produto` | texto | identificação |
| `mes_ref` | data | primeiro dia do mês (só meses fechados) |
| `venda`, `qtde`, `margem` | número | totais do mês, somando todas as lojas da bandeira |

Há 45 linhas com `qtde` ≤ 0 e 21 com `venda` < 0 (devoluções): são reais, mantenha.

### 3.4 `periodos` (uma linha)

`data_geracao`, `ano_movel_inicio`, `ano_movel_fim` (datas), `ano_movel` e `ano_anterior`
(textos), `mercado_periodo_original` (texto cru) e `mercado_periodo` (texto em português).

---

## 4. Exemplo completo para conferir (geração de 23/11/2026)

Item: **Whisky Johnnie Walker 750ml Gold Reserve**, `chave_sku` = `Rede Top|1538403`.

**Quadro de períodos:** ano móvel nov/2025 a out/2026; variação contra nov/2024 a out/2025;
mercado: últimas 52 semanas, até a semana 45 (08/11/26).

**Lista (linha do item):**

| Campo | Valor esperado |
|---|---|
| Bandeira / Produto / Código | Rede Top / Whisky Johnnie Walker 750ml Gold Reserve / 1538403 |
| Subgrupo / Comprador | Whisky / Luciano Giacomini |
| Posição (venda) / Decil | 27 de 29 / 10 |
| Mercado | Boa performance no mercado \| Curva A |
| Faturamento do item no mercado | 276.143 (R$ 276.143,44) |
| Estoque (R$ a custo) | 18.977 |

**Cartões da lista inteira (sem filtros):** **404** itens (Rede Top 253, Preceiro 151); estoque
parado **R$ 676.222**; venda no ano móvel **R$ 2.484.061**.

**Cabeçalho do item:** curva **C**, lojas **14 de 23**.

**Linha do item na tabela do subgrupo** (29 itens no subgrupo; o 1º é o Whisky White Horse 1l,
código 599484):

| Coluna | Valor |
|---|---|
| Venda total – ano móvel | R$ 8.157,38 |
| Qtde. total vendida | 28 |
| Margem % total – ano móvel / Margem % do subgrupo | 13,2% / 15,7% |
| Meses com venda | 9 |
| Mediana venda/mês / do subgrupo | R$ 719,89 / R$ 4.138,52 |
| Mediana unidades/mês / do subgrupo | 2 / 37 |
| Preço médio | R$ 291,34 |
| Var. % da nossa venda / do mercado | −9,8% / +121,8% |
| Price Index | 107 |

Como o número nasce: `preco_medio` = 8.157,38 ÷ 28 = 291,34; `price_index` = 291,34 ÷ 271,53 × 100
= 107,3; `venda_media_mes` = 8.157,38 ÷ 9 = 906,38; `var_venda_pct` = 8.157,38 ÷ 9.039,48 − 1
= −9,8%. A mediana do subgrupo, 4.138,52, é o 15º dos 29 valores de `venda_mediana_mes`.

**Aba Mercado:** categoria **WHISKY**, **338** itens; o item é o **41º** (decil 2, curva A), com
faturamento de R$ 276.143,44, 1.017 unidades, preço médio R$ 271,53, variação +121,8%, está no
nosso mix (`sim`), subgrupo nosso Whisky.

**Aba Vendas mês a mês (últimos 12 meses):**

| Mês | Venda (R$) | Unid. | Margem (R$) | Margem % | Preço médio |
|---|---|---|---|---|---|
| nov/25 | 859,70 | 3 | 118,00 | 13,7% | 286,57 |
| dez/25 | 1.079,79 | 3 | 241,24 | 22,3% | 359,93 |
| jan/26 | 719,89 | 2 | 165,38 | 23,0% | 359,95 |
| fev/26 | 0,00 | 0 | 0,00 | vazio | vazio |
| mar/26 | 359,90 | 1 | 73,45 | 20,4% | 359,90 |
| abr/26 | 359,90 | 1 | 87,93 | 24,4% | 359,90 |
| mai/26 | 659,80 | 2 | 118,32 | 17,9% | 329,90 |
| jun/26 | 0,00 | 0 | 0,00 | vazio | vazio |
| jul/26 | 989,70 | 3 | 178,75 | 18,1% | 329,90 |
| ago/26 | 2.468,90 | 11 | −109,45 | −4,4% | 224,45 |
| set/26 | 0,00 | 0 | 0,00 | vazio | vazio |
| out/26 | 659,80 | 2 | 199,34 | 30,2% | 329,90 |

A soma dos 12 meses é **R$ 8.157,38**, igual à `venda_ano_movel`. (Este item tem mais de 15 meses,
então não há a diferença do alerta da seção 2.6.) A tabela do histórico vai de **fev/2024 a
out/2026: 33 meses**, dos quais 26 têm linha no arquivo e 7 são completados com zero.

---

## 5. Checklist de conferência

Depois de montar as visões, confira:

1. **Cartões:** 404 itens, R$ 676.222 de estoque e R$ 2.484.061 de venda (geração de 23/11).
2. **Lista:** o item 1538403 na Rede Top aparece com "27 de 29", decil 10 e "Boa performance no
   mercado | Curva A".
3. **Subgrupo:** a tabela do Whisky da Rede Top tem **29** linhas (se tiver mais, você esqueceu de
   excluir `em_maturacao` e `sem_comparaveis`; se tiver o dobro, esqueceu a bandeira).
4. **Mercado:** a categoria WHISKY da Rede Top tem **338** linhas.
5. **Mês a mês:** 12 barras de nov/25 a out/26, somando R$ 8.157,38, com três meses zerados.
6. **Outra geração:** troque a `data_geracao` e confira que os períodos do topo mudam junto.

## 6. Dúvidas frequentes

| Pergunta | Resposta |
|---|---|
| Por que a posição é "27 de 29" e não "27 de 87"? | O total é `skus_no_subgrupo`: só os itens **comparáveis** do subgrupo (já passaram de 90 dias), não todos os cadastrados |
| Por que um item de prioridade "alta" não está na lista? | Veja `protegido_curva_a` (é curva A do subgrupo), o limite de 25% por subgrupo e se o subgrupo tem 15 itens ou mais |
| O item aparece sem `posicao_venda_subgrupo`. É erro? | Não: está em maturação (menos de 90 dias) |
| O item tem posição, mas "Sem comparáveis". E agora? | O subgrupo tem menos de 15 itens comparáveis: o item **não é analisado**. Ignore posição e decil |
| Posso somar `valor_estoque` de todo o `skus`? | Pode, **por bandeira**. É estoque de hoje por SKU × bandeira |
| Qual `data_geracao` usar? | A mais recente. Os dias anteriores ficam na pasta, e dá para comparar gerações |
