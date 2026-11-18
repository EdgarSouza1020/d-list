# D-LIST: sugestão quinzenal de itens para sair do sortimento

A cada 15 dias o sistema aponta quais SKUs vendem pouco e dão pouca margem, **comparando cada
item só com os parecidos com ele**, e leva a lista para o comprador opinar e para o gerente
decidir. Atende as 29 lojas das duas bandeiras: **Rede Top** (varejo) e **Preceiro** (atacado).

> **Decisão final é sempre do gerente.** O sistema sugere, nunca bloqueia item sozinho.

---

## 1. O que o sistema faz (para o diretor)

| Pergunta | Onde responde |
|---|---|
| Quais itens vendem mal e dão pouca margem? | Lista principal e lista "Revisar" (seção 3) |
| Os itens novos estão funcionando? | Tela **Itens novos** e slides do PowerPoint (seção 5) |
| Quantos SKUs entraram e saíram no mês, e quanto isso pesou no faturamento? | Tela **Entradas e saídas** e PowerPoint |
| O que o mercado (Nielsen) diz do item? | Sinal de mercado em cada sugestão |
| Quem decidiu o quê, e as lojas já baixaram o item? | Banco de decisões e acompanhamento de estoque |

**O que entra na análise**
- Itens com código de barras real (8 dígitos ou mais) e que não são pesáveis. Exceções
  decididas pelo negócio: Mercearia Doce e Bazar entram mesmo assim (menos "vale gás").
- Só itens **ativos em pelo menos uma loja da bandeira**. Tirar um item da D-LIST é bloqueá-lo,
  então o que já está bloqueado não faz sentido analisar.
- **Açougue e FLV ficam de fora** (decisão do negócio).
- Janela de análise: **ano móvel, os últimos 12 meses fechados**. O mês em andamento nunca entra.

---

## 2. Como cada item é julgado (as 3 camadas)

Cada item é comparado **só com os outros do mesmo subgrupo e da mesma bandeira**. Um achocolatado
é medido contra outros achocolatados do Rede Top, nunca contra cerveja nem contra o Preceiro.

### Antes de tudo: o item já pode ser julgado?
- **Em maturação:** começou a vender há menos de 90 dias. Não é julgado.
- **Poucos meses:** passou dos 90 dias, mas tem menos de 3 meses de venda para avaliar. Não é julgado.
- **Maduro:** tem histórico. É julgado.
- Se o item ficou **6 meses sem vender e voltou**, conta como item novo.

### Camada 1: o quadrante (venda × margem)
Dentro do subgrupo, cada item é colocado contra a **mediana** (o item do meio) em duas medidas:
**venda em R$** e **margem em %**.

|  | Margem **alta** | Margem **baixa** |
|---|---|---|
| **Venda alta** | **Estrela**: vende bem e dá margem | **Atenção**: vende bem, mas a margem é baixa |
| **Venda baixa** | **Nicho**: vende pouco, mas dá margem | **D-List**: vende pouco e dá pouca margem |

Só o quadrante **D-List** é candidato a sair. Estrela, Nicho e Atenção ficam.

> **Por que Nicho e Atenção sempre têm o mesmo número de itens?** A mediana divide o subgrupo ao
> meio em cada medida. Os dois lados têm sempre o mesmo tamanho, então a conta fecha igual. É uma
> consequência da regra, não um erro. O que diferencia os dois é o valor (Atenção concentra a
> venda; Nicho concentra a margem), e é nele que se olha.

### Camada 2: a prioridade
Dos itens D-List, ganham **prioridade alta** os que estão no **pior quartil** (os 25% mais fracos
do subgrupo) em **unidades vendidas e em margem %** ao mesmo tempo. Giro baixo e margem baixa
juntos não se compensam. Subgrupos pequenos (3 a 7 itens) usam o pior terço.

Há ainda duas travas de segurança por subgrupo: **no máximo 25% dos itens saem por rodada** e
**sempre ficam pelo menos 3**. Subgrupo com menos de 3 itens comparáveis não é julgado.

### Camada 3: o mercado
O item é comparado com a posição dele na venda do mercado (Nielsen, canais "L4L AS Int SC" para
o varejo e "L4L C&C Int SC" para o atacado). O sinal pode ser:
- **confirma**: o item também é fraco no mercado;
- **contesta**: o item vende bem no mercado. O problema pode ser nosso (preço, exposição, ruptura);
- **neutro** ou **sem dado**.

### Resultado: duas listas
- **Lista principal**: prioridade alta e o mercado **não contesta**. É a lista para decidir.
- **Revisar**: prioridade alta, mas o mercado diz que o item vende bem. Vale conferir antes.

Na tela **Funil** dá para testar como o mercado entra: só avisar (padrão), precisar confirmar
(regra mais rígida, poucos itens) ou ser ignorado. Os números mudam na hora.

### E o decil e a curva ABC?
A **curva ABC** (A = itens que somam até 80% da venda do subgrupo, B até 95%, C o resto) existe
no sistema, mas **só como informação ao lado de cada item**. **Não decide nada.** Não usamos decil.
A decisão vem do quadrante e do pior quartil (camadas 1 e 2). Motivo: a ABC olha só a venda e
sempre produz uma cauda C, mesmo num subgrupo saudável. Cruzar venda com margem é mais justo.

---

## 3. Itens novos: o alerta

Item novo = começou a vender nos **últimos 6 meses** (a data é a da primeira venda do ciclo atual,
pois a base de vendas não traz a data de cadastro).

Cada item novo cai em uma destas situações:

| Situação | Significado |
|---|---|
| **Em maturação** | menos de 90 dias de venda; não é julgado |
| **Em avaliação (poucos meses)** | passou dos 90 dias, mas ainda tem poucos meses para julgar |
| **Boa performance** | já julgado e fora da D-List |
| **Sugestão de D-LIST** | já julgado e entre os piores do subgrupo |

**Alerta:** um item ainda em maturação ou em avaliação que, desde que entrou, já está no pior
quartil do subgrupo em unidades e em margem. **Não é sugestão de D-LIST**, só um aviso ao
comprador de que o item merece acompanhamento. Para valer, o item precisa de pelo menos 2 meses de
venda depois do primeiro mês, e o subgrupo de pelo menos 3 itens maduros para comparar.

---

## 4. Entradas e saídas do sortimento (acompanhamento mensal)

Por mês e quebrável por **departamento, grupo, subgrupo, comprador e gerente**:

- **SKUs que entraram**: começaram a vender no mês.
- **SKUs que saíram**: ficaram **3 meses fechados sem vender**. Por isso a saída aparece
  com 3 meses de atraso (a de outubro só é confirmada em janeiro).
- **Venda dos itens novos** no mês e **% do faturamento** que eles representam.
- **Venda mensal perdida** pelos que saíram: a média mensal dos 12 meses antes da saída.

> A venda dos itens novos é **bruta**. Não desconta o que o item novo tirou de outros itens
> (canibalização). Para chamar de "incremental" seria preciso medir isso.

---

## 5. Como o time usa no dia a dia

### Abrir o sistema
```powershell
.venv\Scripts\python main.py
```
Calcula a análise (cerca de 2 minutos) e abre a tela no navegador. Opções:
- `python main.py --sem-calculo`: só abre a tela, com o último cálculo (rápido);
- `python main.py --so-calcular`: só calcula, sem abrir o navegador (uso do servidor).

Dentro da tela há o botão **Recalcular análise**, então não é preciso voltar ao terminal.

### As telas
| Tela | Para quê |
|---|---|
| Resumo | números gerais |
| Funil | de onde vem a lista e teste da regra do mercado |
| Itens novos | situação dos novos e alertas |
| Entradas e saídas | acompanhamento mensal com quebras |
| Quadrantes | os quatro quadrantes e os itens de cada subgrupo |
| Sugestões | a lista para decidir |
| Consulta de SKU | histórico e comparação de um item |

### PowerPoint mensal
Cada análise atualiza `data/output/acompanhamento_dlist.pptx`, no **template oficial**
(`data/input/template_oficial.pptx`). Todo mês entra um bloco de 4 slides (itens novos, entradas e
saídas, por departamento, por comprador e gerente) e **os meses anteriores ficam no arquivo**.
O formato foi baseado no gerador de apresentações de outro projeto.

A foto mensal que alimenta os slides antigos fica em `data/historico_novos.parquet`.
**Esse arquivo não dá para recalcular: faça backup dele e do banco de decisões.**

---

## 6. Fluxo de aprovação

1. A cada 15 dias o sistema gera a lista.
2. O **comprador** dá o parecer (concorda ou contesta, com motivo). Prazo: 3 dias.
3. O **gerente** decide. Prazo: 7 dias, depois lembrete diário.
4. O **diretor** acompanha a visão geral.
5. **Recusado** fica 6 meses fora da lista e depois volta a ser avaliado.
6. **Aprovado**: acompanhamento diário do estoque por loja (comprador, gerente e diretor veem
   quais lojas ainda não baixaram o item).

A decisão de **bloquear direto no banco ou avisar o cadastro** ainda está em aberto.

---

## 7. O que é guardado e onde

| Dado | Onde | Dá para refazer? |
|---|---|---|
| Decisões, rodadas e pareceres | `data/decisoes.db` (SQLite) | **Não. Faça backup.** |
| Foto mensal dos itens novos | `data/historico_novos.parquet` | **Não. Faça backup.** |
| Resultado da análise | `data/output/*.parquet` | Sim, pelo botão "Recalcular" |
| Vendas (do gestor) | `data/input/vendas.parquet` | Vem do gestor |

Em produção, a pasta de dados pode ficar fora do código com a variável `D_LIST_DATA_DIR`.
O banco e os `.parquet` não vão para o git.

---

## 8. Para quem mantém o código

```
main.py              ponto de entrada (calcula e abre a tela)
streamlit_app.py     a tela (navegação e filtros)
app_pages/           uma página por tela
app/
  analise.py         roda a análise completa
  sales.py           regras de elegibilidade e limpeza das vendas
  maturity.py        primeira venda e fase de maturação
  metrics.py         venda, margem e unidades no ano móvel
  classify.py        camadas 1 e 2 e as listas (principal / revisar)
  market.py          camada 3: mercado
  novos.py           itens novos, alerta e base mensal de entradas e saídas
  apresentacao.py    PowerPoint mensal no template
  decisions.py       banco de decisões e prazos
  pipeline.py        comandos para o n8n (quinzenal, diário, lembretes)
  report.py dossier.py kpis.py evidence.py   planilhas e textos dos relatórios
tests/               testes automáticos (pytest)
deploy/              instalação no servidor Linux, CIFS e fluxos do n8n
```

Testar e checar o código:
```powershell
.venv\Scripts\python -m pytest -q
.venv\Scripts\python -m pylint app tests app_pages main.py streamlit_app.py
```

Os números mágicos ficam em constantes no topo de cada arquivo: `maturity.py` (90 dias, 6 meses
de reentrada), `classify.py` (25%, mínimo de 3 itens, quartil), `novos.py` (janela de 6 meses,
3 meses sem venda para sair, 2 meses para alerta).

Instalação no servidor, CIFS e fluxos do n8n: veja [deploy/README.md](deploy/README.md).
