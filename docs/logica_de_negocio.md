# D-LIST: a lógica de negócio em uma página

Para explicar **como o sistema decide** quais itens sugerir para sair do sortimento, sem entrar
no código. Os diagramas abaixo estão em Mermaid: dá para colar no Excalidraw
(*Mais ferramentas > Mermaid para Excalidraw*) ou ver direto no GitHub.

## 1. A ideia em três frases

1. Cada item é comparado **só com os parecidos com ele**: mesmo subgrupo e mesma bandeira.
2. Vai para a D-LIST o item que **vende pouco e dá pouca margem**, e que está entre os **piores
   em unidades vendidas e em margem** ao mesmo tempo.
3. O mercado **não decide nada**: é uma informação ao lado de cada item da lista (se o item vai
   bem fora da nossa rede, o problema pode ser nosso).

> O sistema **sugere**. A decisão é sempre de uma pessoa (o gerente).

## 2. Visão geral: as três etapas

```mermaid
flowchart TD
    A["Itens que ja passaram de 90 dias de venda"] --> B["ETAPA 1: Quadrante<br/>Venda em R$ x Margem %"]
    B -->|"Estrela, Nicho ou Atencao"| X["Fica no sortimento"]
    B -->|"D-LIST"| C["ETAPA 2: Quartil<br/>Venda em unidades e Margem %"]
    C -->|"Nao esta no pior quartil nos dois"| X
    C -->|"Pior quartil nos dois ao mesmo tempo"| K{"E curva A do subgrupo?"}
    K -->|"Sim: excecao"| X
    K -->|"Nao"| D["Avanca como D-LIST<br/>respeitando o limite por subgrupo"]
    D --> E["ETAPA 3: Mercado<br/>Curva ABC e faturamento do item no mercado"]
    E --> F["LISTA UNICA de D-LIST<br/>com a coluna de mercado"]
```

## 3. Passo a passo

### 3.1 Quem entra na análise
- Itens com **código de barras real** (8 dígitos ou mais) e que **não são pesáveis**. Exceções
  decididas pelo negócio: Mercearia Doce e Bazar.
- Só o que está **ativo em pelo menos uma loja da bandeira**. Tirar da D-List é bloquear o item,
  então o que já está bloqueado não entra na comparação.
- **Açougue e FLV ficam de fora.**
- Período: **ano móvel**, os últimos 12 meses **fechados** (hoje, nov/2025 a out/2026). O mês em
  andamento nunca entra.

### 3.2 O item já pode ser analisado?
```mermaid
flowchart LR
    A["Primeira venda do item"] --> B{"Mais de 90 dias?"}
    B -->|"Nao"| C["Em maturacao: ainda nao e analisado"]
    B -->|"Sim"| D["Entra direto na analise"]
```
Se o item ficou **6 meses sem vender** e voltou, conta como item novo outra vez.

### 3.3 Etapa 1: o quadrante (venda em R$ × margem %)
Aqui **só entram a venda em R$ e a margem %**. As unidades vendidas ainda não são olhadas.

```mermaid
flowchart TD
    A["Item no seu subgrupo"] --> B{"Venda em R$ acima do item do meio do subgrupo?"}
    B -->|"Sim"| C{"Margem % acima da margem do subgrupo?"}
    B -->|"Nao"| D{"Margem % acima da margem do subgrupo?"}
    C -->|"Sim"| E["ESTRELA: vende bem e da margem"]
    C -->|"Nao"| F["ATENCAO: vende bem, mas a margem e baixa"]
    D -->|"Sim"| G["NICHO: vende pouco, mas da margem"]
    D -->|"Nao"| H["D-LIST: vende pouco e da pouca margem"]
```

|  | Margem **acima** do subgrupo | Margem **abaixo** do subgrupo |
|---|---|---|
| Venda **acima** do meio | **Estrela** | **Atenção** |
| Venda **abaixo** do meio | **Nicho** | **D-List** |

- "Meio" = a **mediana**: o item que fica no meio quando se ordenam os itens do subgrupo por
  venda média mensal.
- "Margem do subgrupo" = margem total do subgrupo ÷ venda total dele, no mesmo ano móvel.
- Estrela, Nicho e Atenção **ficam no sortimento**. Só o **D-List** segue para a etapa 2.

### 3.4 Etapa 2: o quartil (venda em unidades × margem %)
Os itens que apareceram como D-LIST no quadrante passam por um segundo filtro, agora com a
**venda em unidades** e a margem %.

```mermaid
flowchart TD
    A["Itens D-LIST do quadrante"] --> B{"Pior quartil em unidades vendidas?"}
    B -->|"Nao"| X["Fica no sortimento"]
    B -->|"Sim"| C{"Pior quartil em margem %?"}
    C -->|"Nao"| X
    C -->|"Sim"| K{"E curva A do subgrupo?"}
    K -->|"Sim"| X
    K -->|"Nao"| D["Avanca como D-LIST"]
    D --> E["Limite por subgrupo"]
```

- **Pior quartil** = os 25% mais fracos do subgrupo.
- O item precisa estar no pior quartil **nos dois ao mesmo tempo**: giro baixo e margem baixa
  não se compensam.
- **Exceção da curva A:** o item que é **curva A do subgrupo** (junto com os outros A, faz 80% da
  venda do subgrupo) **nunca é sugerido**, mesmo cumprindo os critérios. Ele fica no sortimento e
  não ocupa vaga do limite. A curva é calculada dentro do subgrupo, com a venda média por mês do
  ano móvel.
- **Limite por subgrupo:** no máximo **25% dos itens** saem por rodada e **sempre ficam pelo
  menos 3**. **Subgrupo com menos de 15 itens comparáveis não é analisado**: poucos itens não dão uma
  comparação que justifique sugerir a saída de um deles.

### 3.5 Etapa 3: o mercado
O mercado **não retira nem inclui** itens: é uma **informação** ao lado de cada item da lista.
Usa a **curva ABC** do item no ranking de faturamento da categoria no mercado (Nielsen).

```mermaid
flowchart TD
    A["Item da lista de D-LIST"] --> B{"Aparece na pesquisa de mercado?"}
    B -->|"Nao"| S["Sem dado de mercado"]
    B -->|"Sim"| C{"Curva ABC do item na categoria"}
    C -->|"A"| D["Boa performance no mercado"]
    C -->|"B"| E["Performance razoavel no mercado"]
    C -->|"C"| F["Baixa performance no mercado"]
```

| Na lista aparece | Quer dizer |
|---|---|
| Boa performance no mercado \| Curva A | está entre os itens que fazem 80% do faturamento da categoria: o problema pode ser nosso (preço, exposição, ruptura) |
| Performance razoável no mercado \| Curva B | está na faixa intermediária (até 95% do faturamento) |
| Baixa performance no mercado \| Curva C | está na cauda da categoria: o item também vende pouco fora da nossa rede |
| Sem dado de mercado | o código de barras não aparece na pesquisa |

Junto vem o **faturamento do item no mercado** (últimas 52 semanas).

### 3.6 A lista única
Uma só lista de D-LIST, ordenada pelo valor do estoque parado. Cada item traz, entre outras
informações: subgrupo, comprador, gerente, posição e decil de venda no subgrupo, curva ABC,
medianas de venda e unidades (do item e do subgrupo), margem % do item e do subgrupo, a
**coluna de mercado**, o faturamento do item no mercado e o estoque.

### 3.7 Itens novos e o alerta
Item novo = começou a vender nos **últimos 6 meses** (a base não traz a data de cadastro; vale a
primeira venda).

| Situação | Significado |
|---|---|
| Em maturação | menos de 90 dias de venda: ainda não é analisado |
| Boa performance | já analisado e fora da D-List |
| Sugestão de D-LIST | já analisado e na lista de D-LIST |

**Alerta** = item ainda em maturação que, desde que entrou, já está entre os 25% piores do
subgrupo em unidades e margem. **É um aviso ao comprador, não uma sugestão de D-List.**

## 4. Exemplo real

**Whisky Johnnie Walker 750ml Gold Reserve** (Rede Top), no subgrupo Whisky, com 29 itens:

| Etapa | O que o sistema viu |
|---|---|
| 1. Quadrante | vende R$ 720 por mês contra R$ 4.139 do item do meio, e a margem de 13,2% está abaixo da do subgrupo (15,7%) → **D-List** |
| 2. Quartil | vende 2 unidades por mês (o item do meio vende 37) e está entre os piores em margem → **avança como D-LIST** |
| 3. Mercado | **Boa performance no mercado \| Curva A**: 41º de 338 itens da categoria, com R$ 276 mil de faturamento no mercado em 52 semanas |

Está na **lista de D-LIST**. A coluna de mercado diz ao comprador que o item vende bem fora da
nossa rede, então vale conferir preço, exposição e ruptura antes de decidir.

## 5. Palavras que aparecem nos números

| Termo | Em português simples |
|---|---|
| **Ano móvel** | os últimos 12 meses fechados, que andam um mês a cada análise |
| **Mediana** | o valor do meio quando se ordenam todos os itens (metade está acima, metade abaixo) |
| **Quartil** | quarto da lista: o pior quartil são os 25% mais fracos |
| **Decil** | décimo da lista: decil 1 são os 10% melhores, decil 10 os 10% piores |
| **Curva ABC** | A = itens que juntos fazem 80% do faturamento; B = até 95%; C = o resto |
| **Price Index** | nosso preço médio ÷ preço médio do mercado × 100 (100 = igual) |
| **Subgrupo** | grupo de produtos parecidos (por exemplo, Whisky): a base da comparação |

## 6. O que o arquivo do Qlik entrega

Um arquivo com cinco tabelas, todas com a coluna **`data_geracao`** (quando a informação foi
gerada). Pelo Qlik dá para chegar aos mesmos resultados da tela.

```mermaid
flowchart LR
    S["skus: uma linha por item e bandeira"] --- V["vendas_mensais: venda de cada item por mes"]
    S --- M["mercado: ranking das categorias do mercado"]
    S --- L["lista_para_decidir: a lista unica de D-LIST"]
    P["periodos: o que cada periodo cobre"]
```
`skus` e `vendas_mensais` ligam pela coluna `chave_sku`; `mercado` liga com `skus` pelo mesmo
`chave_sku` quando o item está no nosso mix.
