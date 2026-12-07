# D-LIST: base quinzenal de itens para sair do sortimento

O script lê as vendas, o estoque e o mercado, aplica a regra de negócio e entrega o resultado de
duas formas: **uma tela (Streamlit)** com os itens sugeridos e **arquivos parquet** para o Qlik.
Atende as 29 lojas das duas bandeiras: **Rede Top** (varejo) e **Preceiro** (atacado).

### Como rodar

**Sem digitar nada:** dê **duplo clique em `rodar.bat`**, ou abra o `main.py` no VS Code e clique
no botão ▶ (o `.vscode/settings.json` já aponta para o Python do projeto). Os dois fazem o mesmo
que `python main.py`.

**Sem nenhuma opção, o `main.py` faz tudo** (leva cerca de 2 minutos):
1. calcula a análise;
2. grava os arquivos do Qlik na pasta configurada (`D_LIST_QLIK_DIR`);
3. gera os relatórios de comprador e da diretoria em `data/output/relatorios/`;
4. abre a tela no navegador.

Opções, para quando você quer só uma parte (ou para o agendador do servidor):

| Comando | Calcula e grava o Qlik | Gera relatórios | Abre a tela |
|---|---|---|---|
| `python main.py` | sim | sim | sim |
| `python main.py --so-calcular` | sim | não | não |
| `python main.py --relatorios` | sim | sim | não |
| `python main.py --sem-calculo` | não | não | sim |
| `python main.py --sem-calculo --relatorios` | não | sim | não |

Em um terminal comum, use o Python do projeto: `.venv\Scripts\python main.py`. No terminal do VS Code
basta `python main.py` (o ambiente é ativado sozinho).

## A tela

No topo, a **Visão geral da análise**: quantos itens foram analisados e quantos caíram em cada
quadrante (estrela, nicho, atenção e D-List), com a tabela "do total à D-LIST, etapa por etapa".
Depois, a lista de itens sugeridos (filtros na lateral: bandeira, departamento, comprador e
busca; a visão geral acompanha os filtros). **Clique em uma linha** e, embaixo, aparece o item com três abas:

| Aba | O que mostra |
|---|---|
| **Subgrupo (nosso)** | todos os itens do subgrupo, do que mais vende ao que menos vende: posição, decil (1 melhor, 10 pior), curva ABC, venda na janela, meses com venda, medianas do item e do subgrupo, preço médio, crescimento e Price Index. O item analisado fica em amarelo; em vermelho, o que está abaixo da mediana do subgrupo |
| **Mercado** | o ranking da categoria Nielsen: rank, decil, curva ABC, faturamento, unidades, preço médio, crescimento e se o item **está no nosso mix** (e em qual subgrupo) |
| **Vendas mês a mês** | venda, margem % e preço médio de cada mês |

Posição e decil seguem a **venda média por mês** (a mesma usada no quadrante); as medianas são
para referência. **Price Index** = nosso preço médio ÷ preço médio do mercado (100 = igual).

**Períodos** (também descritos no topo da tela):
- **Dados internos:** ano móvel = os últimos 12 meses fechados (hoje, nov/2025 a out/2026).
  *Var. % da nossa venda* compara esse ano móvel com os 12 meses anteriores.
- **Mercado:** o valor da coluna `Periods` da base do Nielsen (hoje, "últimas 52 semanas, até a
  semana 45 (08/11/26)"). *Var. % do mercado* compara com o mesmo período do ano anterior. Os dois
  períodos não terminam no mesmo dia (o nosso fecha no fim do mês).
- **Mediana do subgrupo:** é a mediana da coluna "Mediana venda/mês" entre os itens listados na
  tabela (no Excel, `=MEDIANA(coluna)`). Há um botão para baixar a tabela e conferir.

> **Segurança:** a tela ainda **não tem login**. Rode-a só no seu computador ou numa rede
> interna/VPN, nunca exposta. Veja o [deploy/README.md](deploy/README.md).

## Relatórios mensais (comprador e diretoria)

Uma vez por mês (por exemplo, todo dia 10) o sistema gera um **relatório por comprador** e um
**consolidado para a diretoria**, prontos para enviar por e-mail:

Para gerar só os relatórios (o `python main.py` sem opção também os gera):

```powershell
.venv\Scripts\python main.py --relatorios
```

Saída em `data/output/relatorios/AAAA-MM/` (ou em `D_LIST_RELATORIOS_DIR`):

| Arquivo | O que é |
|---|---|
| `D-LIST AAAA-MM - Comprador - <nome>.xlsx` | o relatório de um comprador (anexo do e-mail) |
| `D-LIST AAAA-MM - Comprador - <nome>.html` | o texto do e-mail desse comprador |
| `D-LIST AAAA-MM - Diretoria.xlsx` e `.html` | o consolidado da diretoria e o texto do e-mail |
| `manifest.csv` | uma linha por relatório: destinatário, e-mail, assunto, anexo, corpo, itens e estoque |

**O Excel do comprador** tem 5 abas: **Resumo** (cartões com itens sugeridos, estoque parado, venda e
% da carteira; gráficos por departamento e por performance no mercado; os maiores estoques parados),
**Visão geral** (do total de itens até a D-LIST, com os quadrantes em gráfico), **Itens D-LIST** (a lista com filtros, cores de decil, curva e mercado, e em vermelho o que está
abaixo do subgrupo), **Alertas de itens novos** e **Como ler**.

**O Excel da diretoria** tem: **Resumo** (cartões, por bandeira, por comprador e o gráfico),
**Visão geral** (o funil da análise, por bandeira), **Por comprador**, **Por departamento**, **Todos os itens**, **Alertas** e **Como ler**.

O sistema **não envia** o e-mail: gera os arquivos e o `manifest.csv`. Para o `manifest.csv` já vir
com os endereços, crie `data/contatos.csv` (fora do git) com as colunas `nome` e `email`, com o nome
do comprador exatamente como aparece no relatório e uma linha `Diretoria`:

```
nome;email
Luciano Giacomini;luciano@empresa.com
Diretoria;diretor@empresa.com
```
Comprador sem item sugerido também recebe o relatório (com o aviso "nenhum item neste mês"); quem
envia pode pular as linhas com `itens_sugeridos = 0`. Itens sem comprador no cadastro entram no
consolidado da diretoria, mas não geram um relatório individual.

## O arquivo do Qlik

Para montar as visões no Qlik, com **os mesmos números e a mesma lógica da tela**. São arquivos
**parquet**, um por tabela, gravados em uma pasta própria (veja "Onde os arquivos são gravados").

**Toda tabela tem a coluna `data_geracao`** (a data em que a informação foi gerada) na primeira
posição.

| Tabela | Uma linha por | Para quê |
|---|---|---|
| `skus` | SKU × bandeira (18.780) | tudo que a tela mostra de cada item e do seu subgrupo |
| `mercado` | item do mercado em cada categoria (158.360) | o ranking da categoria e se o item está no nosso mix |
| `vendas_mensais` | SKU × mês (484.523) | o histórico mês a mês de cada item |
| `periodos` | (uma linha) | o que o ano móvel e o período do mercado cobrem |
| `funil_previo` | etapa × bandeira | quantos itens sobram depois de cada filtro que vem antes da análise (Açougue e FLV, bloqueados, pesáveis, sem venda) |

A lista de D-LIST no Qlik é o filtro `na_dlist = verdadeiro` da tabela `skus`.

**Como ligar as tabelas no Qlik:** `skus` e `vendas_mensais` pela coluna `chave_sku`
(`Rede Top|12345`). `mercado` também traz `chave_sku` quando o item está no nosso mix
(`no_nosso_mix = sim`).

#### Colunas da `skus` (49)
- **Identificação:** `chave_sku`, `mes_referencia` (último mês fechado), `bandeira`,
  `cod_produto`, `cod_barras`, `produto`, `departamento`, `grupo`, `subgrupo`, `comprador`,
  `gerente`.
- **Resultado:** `na_dlist` (verdadeiro = está na lista de D-LIST), `protegido_curva_a` (verdadeiro =
  cumpriria os critérios, mas é curva A do subgrupo e fica de fora), `quadrante`,
  `prioridade` (`alta`/`normal`, só para o D-List), `motivo` (texto).
- **Posição no subgrupo:** `skus_no_subgrupo`, `posicao_venda_subgrupo` (1 = melhor),
  `decil_venda_subgrupo` (1 melhor, 10 pior), `curva_abc`, `posicao_margem_subgrupo`.
- **Ano móvel (12 meses):** `venda_ano_movel`, `qtde_ano_movel`, `margem_pct_ano_movel`,
  `meses_com_venda`, `venda_media_mes`.
- **Medianas (item e subgrupo):** `venda_mediana_mes`, `subgrupo_venda_mediana_mes`,
  `qtde_mediana_mes`, `subgrupo_qtde_mediana_mes`. A do subgrupo é a mediana entre os itens
  comparados. `subgrupo_margem_pct` é a margem % do subgrupo (margem total ÷ venda total dele no
  ano móvel), para comparar com `margem_pct_ano_movel`.
- **Preço e variação:** `preco_medio`, `price_index` (100 = igual ao mercado), `var_venda_pct`
  (nosso ano móvel contra os 12 meses anteriores), `var_mercado_pct` (mercado contra o mesmo
  período do ano anterior).
- **Mercado:** `performance_mercado` (Boa, Razoável ou Baixa performance no mercado, pela curva A, B
  ou C do item na categoria; ou Sem dado de mercado),
  `mercado_categoria`, `mercado_ranking`, `mercado_itens_categoria`, `mercado_curva`,
  `mercado_valor`, `mercado_unidades`, `mercado_preco_medio`, `mercado_periodo`.
- **Itens novos:** `primeira_venda`, `situacao_novo`, `alerta_maturacao` (verdadeiro = ainda não
  analisado, mas já entre os 25% piores do subgrupo; é um aviso, não é D-List).
- **Estoque:** `lojas_ativas`, `estoque_total`, `valor_estoque` (a custo).

> A **decisão** (quadrante e prioridade) usa a venda média por mês e a margem % do ano móvel. As
> medianas mensais são para referência e comparação com o subgrupo.

#### Colunas da `mercado`
`bandeira`, `categoria`, `cod_barras`, `item`, `periodo_mercado`, `ranking`, `itens_categoria`,
`decil`, `curva_abc`, `faturamento`, `unidades`, `preco_medio`, `var_mercado_pct`,
`participacao`, `no_nosso_mix` (`sim`/`não`), `subgrupo_nosso`, `chave_sku`.

#### Colunas da `vendas_mensais`
`chave_sku`, `bandeira`, `cod_produto`, `mes_ref`, `venda`, `qtde`, `margem`.

Para explicar a lógica a quem não é técnico, veja [docs/logica_de_negocio.md](docs/logica_de_negocio.md)
(texto simples e diagramas).

**Para montar as visões no Qlik** e chegar nos mesmos números da tela (qual arquivo, qual coluna e
como calcular, passo a passo, com um exemplo para conferir), veja
[docs/guia_qlik_passo_a_passo.md](docs/guia_qlik_passo_a_passo.md).

### Onde os arquivos são gravados
O script separa dois lugares, para não misturar o que é de trabalho com o que é entregue:

| Pasta | O que tem | Quem usa |
|---|---|---|
| `data/output/` | arquivos de trabalho: o que a tela lê e a `lista_para_decidir.xlsx` | você e a tela |
| **pasta do Qlik** | os parquets `skus`, `mercado`, `vendas_mensais` e `periodos` | o Qlik |

A pasta do Qlik é definida pela variável `D_LIST_QLIK_DIR`. Para gravar na pasta de rede:

1. Copie `.env.example` para `.env` (o `.env` não vai para o git);
2. Deixe nele a linha `D_LIST_QLIK_DIR=\\bi\Fonte de Dados\fato_dlist`;
3. Rode `python main.py`. Os arquivos saem em `\\bi\Fonte de Dados\fato_dlist`.

Sem essa variável, os parquets vão para `data/output/qlik`, bom para testar sem mexer na pasta de
rede. Quem roda o script precisa de **permissão de escrita** na pasta do Qlik. Se o caminho não
existir ou não puder ser escrito, o script para com uma mensagem dizendo isso (a tela e a lista em
Excel já foram atualizadas nesse ponto).

**O nome de cada arquivo leva a data de geração**: `skus_2026-11-23.parquet`,
`mercado_2026-11-23.parquet`, `vendas_mensais_2026-11-23.parquet` e `periodos_2026-11-23.parquet`.
Rodar de novo no mesmo dia substitui os arquivos do dia. Os de dias anteriores **ficam na pasta**: o
Qlik escolhe qual usar (por exemplo, carregando `skus_*.parquet` e filtrando a `data_geracao` mais
recente). Nada é apagado pelo script.

Cada parquet é gravado em um arquivo temporário (`skus_2026-11-23.parquet.tmp`) e trocado no fim, então o Qlik
nunca lê um arquivo pela metade nem confunde o temporário com uma tabela. A tabela `periodos` é a
última a ser gravada.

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
- *Maduro*: passou dos 90 dias e já entra direto na análise. Item que ficou 6 meses sem vender e
  voltou conta como novo.

**Etapa 1: quadrante (venda em R$ × margem %).** Cada item é comparado só com os do **mesmo
subgrupo e da mesma bandeira**. As unidades vendidas ainda não entram aqui.

|  | Margem alta | Margem baixa |
|---|---|---|
| **Venda alta** | Estrela | Atenção |
| **Venda baixa** | Nicho | **D-List** |

"Venda alta" = acima do item do meio (a mediana) do subgrupo; "margem alta" = acima da margem %
do subgrupo (margem total ÷ venda total dele, no ano móvel). Só o D-List segue para a etapa 2.

**Etapa 2: quartil (venda em unidades × margem %).** Entre os D-List do quadrante, avança como
**D-LIST** quem está no pior quartil em **unidades e em
margem % ao mesmo tempo**. **Exceção:** item de **curva A do subgrupo** nunca é sugerido (fica
no sortimento e não ocupa vaga). Travas por subgrupo: no máximo 25% dos itens saem por rodada e sempre
ficam pelo menos 3. **Subgrupo com menos de 15 itens comparáveis não é analisado.**

**Etapa 3: mercado** (Nielsen: canal "L4L AS Int SC" para Rede Top e "L4L C&C Int SC" para
Preceiro). **Não decide nada**: é uma coluna na lista, pela curva ABC do item na categoria
(A = boa performance, B = razoável, C = baixa), com o faturamento do item no mercado nas
últimas 52 semanas. Boa performance no mercado indica que o problema pode ser nosso (preço, exposição,
ruptura).

**A lista:** uma só, a de D-LIST (`na_dlist`). Não há mais listas "principal", "revisar" e
"outros".

**Itens novos e alerta.** Novo = primeira venda nos últimos 6 meses (a base não traz a data de
cadastro). *Alerta* = item ainda em maturação que, desde que entrou, está no pior
quartil do subgrupo em unidades e margem (precisa de 2 meses de venda e 3 itens maduros para
comparar). **Não é sugestão de D-LIST.**

---

## 3. Dados

| Arquivo | Origem |
|---|---|
| `data/input/vendas.parquet` (ou `2024.xlsx`, `2025.xlsx`...) | gestor, quinzenal |
| `data/input/fato_produto_unidade_estoque.parquet` | gestor, diário |
| `data/input/export.xlsx` | mercado (Nielsen) |
| pasta do Qlik (`D_LIST_QLIK_DIR`) | **gerado**: os parquets que o Qlik lê |
| `data/output/*.parquet` | **gerado**: o que a tela lê (classificação, vendas mensais e mercado) |
| `data/output/lista_para_decidir.xlsx` | **gerado**: a lista de D-LIST em Excel, para ler e filtrar |

Nada dentro de `data/` vai para o git. Em produção os parquets vêm de uma pasta de rede (CIFS):
veja [deploy/README.md](deploy/README.md).

---

## 4. Código

```
main.py            ponto de entrada (busca os arquivos do gestor, roda a análise e abre a tela)
streamlit_app.py   a tela
app/
  analise.py       a análise completa
  qlik.py          as tabelas do Qlik e a gravação dos parquets na pasta publicada
  relatorio.py     relatórios mensais: números, texto do e-mail e manifest
  relatorio_excel.py   o desenho dos Excel (cartões, gráficos, tabelas)
  lista.py         a lista de D-LIST em Excel para leitura
  sales.py         elegibilidade e limpeza das vendas
  maturity.py      primeira venda e fase de maturação
  metrics.py       venda, margem e unidades no ano móvel
  classify.py      etapas 1 e 2: quadrante, prioridade e a lista de D-LIST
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
em 6 meses), `classify.py` (25%, mínimo de 3 itens, quartil) e `novos.py` (janela de 6 meses,
2 meses para alerta).
