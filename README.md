# D-LIST: análise mensal de itens para sair do sortimento

O script lê as vendas, o estoque e o mercado, aplica a regra de negócio e entrega o resultado de
duas formas: **uma tela (Streamlit)** com os itens sugeridos.
Atende as 30 lojas das duas bandeiras: **Rede Top** (varejo) e **Preceiro** (atacado).

### Como rodar

**Sem digitar nada:** dê **duplo clique em `rodar.bat`**, ou abra o `main.py` no VS Code e clique
no botão ▶ (o `.vscode/settings.json` já aponta para o Python do projeto). Os dois fazem o mesmo
que `python main.py`.

**Sem nenhuma opção, o `main.py` faz tudo** (leva cerca de 2 minutos):
1. calcula a análise;
2. gera os relatórios de comprador e da diretoria em `data/output/relatorios/`;
3. abre a tela no navegador.

Opções, para quando você quer só uma parte (ou para o agendador do servidor):

| Comando | Calcula | Gera relatórios | Abre a tela |
|---|---|---|---|
| `python main.py` | sim | sim | sim |
| `python main.py --so-calcular` | sim | não | não |
| `python main.py --relatorios` | sim | sim | não |
| `python main.py --sem-calculo` | não | não | sim |
| `python main.py --sem-calculo --relatorios` | não | sim | não |
| `python main.py --acompanhamento` | não | não | não (só atualiza o acompanhamento do estoque) |
| `python main.py --pendencias` | não | não | não (só lista quem não respondeu a aprovação) |
| `python main.py --mercado` | não | não | não (baixa o relatório de mercado do NielsenIQ e troca o `export.xlsx`; precisa de `NIELSEN_USUARIO` e `NIELSEN_SENHA` no `.env`) |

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

Os Excel saem em `data/output/relatorios/AAAA-MM/` (na pasta compartilhada, em `Relatorios/AAAA-MM/`,
se `D_LIST_PASTA_COMPARTILHADA` estiver definida). **Só os Excel vão para lá**, para a pasta do time
comercial ficar limpa:

| Arquivo | O que é |
|---|---|
| `D-LIST AAAA-MM - Comprador - <nome>.xlsx` | o relatório de um comprador (anexo do e-mail) |
| `D-LIST AAAA-MM - Diretoria.xlsx` | o consolidado da diretoria |

O material do envio fica sempre em `data/output/envio/` (ou `D_LIST_ENVIO_DIR`), fora da pasta
compartilhada:

| Arquivo | O que é |
|---|---|
| `AAAA-MM/D-LIST AAAA-MM - Comprador - <nome>.html` e `... - Diretoria.html` | o texto de cada e-mail |
| `AAAA-MM/manifest.csv` | uma linha por relatório: destinatário, e-mail, assunto, anexo, corpo, itens e estoque |
| `pendencias.csv` | quem ainda não respondeu a aprovação (`main.py --pendencias`) |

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

Para explicar a lógica a quem não é técnico, veja [docs/logica_de_negocio.md](docs/logica_de_negocio.md)
(texto simples e diagramas).

## Aprovação e acompanhamento do estoque

**1. Aprovação (todo mês).** Junto com os relatórios, o sistema cria na pasta compartilhada
(`Aprovacao/AAAA-MM/`, dentro de `D_LIST_PASTA_COMPARTILHADA`; sem ela, `data/output/aprovacao/`) uma
planilha **por comprador**, `D-LIST AAAA-MM - Aprovação - <nome>.xlsx`, com os itens sugeridos a ele.
O **comprador** e o **gerente** marcam *Aprovar* ou *Rejeitar* nas colunas
amarelas (lista suspensa). A coluna **Situação** calcula sozinha: **só é aprovado quando os dois
aprovam**; um *Rejeitar* basta para rejeitar; sem resposta, fica *Pendente*. O sistema **nunca
sobrescreve** uma planilha que já existe: rodar de novo mantém as respostas. Para saber quem ainda
não respondeu (e o n8n mandar o lembrete), rode `python main.py --pendencias`: gera o
`envio/pendencias.csv`. Para colocar tudo para rodar na empresa (n8n, pasta compartilhada), veja
o [deploy/README.md](deploy/README.md).

**O que o mês seguinte faz com o que já foi decidido:**
- **Aprovado** (comprador e gerente): não é perguntado de novo. Enquanto o item estiver ativo em
  alguma loja, continua no relatório do comprador, na aba **Em bloqueio**, e **não** conta como item
  novo sugerido. Ele sai do relatório quando for bloqueado em **todas** as lojas da bandeira.
- **Rejeitado:** não volta a ser sugerido por **6 meses** (`MESES_SEM_REPETIR_REJEITADO`); depois
  disso pode voltar à lista.
- **Sem resposta:** o item é cobrado toda segunda enquanto ninguém responder; se aparecer em duas
  planilhas, só a mais nova conta.

**2. Acompanhamento do estoque (todo dia).** Para cada item aprovado, mostra em cada loja da bandeira
a situação, com o estoque e o valor a custo, e a **variação** desde a primeira vez que o item entrou
no acompanhamento:

| Situação | O que significa |
|---|---|
| **Ativo sem estoque: bloquear agora** | OBRIGATÓRIO: ativo e sem estoque, não há motivo para manter. É o que o e-mail diário cobra |
| **Ativo com estoque: falta bloquear** | pode terminar de vender, mas deve bloquear quando o estoque zerar |
| **Bloqueado com estoque** | já bloqueado, falta escoar o estoque |
| **Bloqueado sem estoque** | o item já saiu dessa loja |

O resumo traz os **principais pontos do dia** (o que bloquear, andamento do escoamento, onde o
estoque não baixa há 7+ dias e onde ele está concentrado). Usa o `fato_produto_unidade_estoque.parquet`
do gestor (status, estoque e custo por loja), que se atualiza todo dia. **O e-mail diário só sai**
(um por comprador) **quando há loja ativa e sem estoque**; sem nada para bloquear, ninguém recebe.

```powershell
.venv\Scripts\python main.py --acompanhamento
```

Saída em `data/output/acompanhamento de estoque/` (ou `D_LIST_ACOMPANHAMENTO_DIR`), com nomes fixos (o de hoje
substitui o de ontem, então cada pessoa abre sempre o mesmo arquivo):

| Arquivo | Para quem | O que tem |
|---|---|---|
| `Acompanhamento - Comprador - <nome>.xlsx` | cada comprador | resumo, itens que pedem ação, **por item** e **por loja** |
| `Acompanhamento - Gerente - <nome>.xlsx` | cada gerente | o mesmo, com resumo por comprador e o andamento das aprovações |
| `Acompanhamento - Diretoria.xlsx` | diretoria | tudo, com resumo por gerente e por comprador |

A aba **Aprovações** (gerente e diretoria) mostra quem já respondeu a planilha e quantos itens estão
pendentes. A foto diária do estoque fica em `data/output/historico_estoque.parquet`.
## Onde os arquivos são gravados

| Pasta | O que tem |
|---|---|
| `data/output/` | arquivos de trabalho: o que a tela lê e a `lista_para_decidir.xlsx` |
| `data/output/relatorios/` | os relatórios mensais (ou `D_LIST_RELATORIOS_DIR`) |

Para entregar tudo na pasta compartilhada, copie `.env.example` para `.env` (o `.env` não vai para o
git) e defina `D_LIST_PASTA_COMPARTILHADA`: dela saem `Relatorios/`, `Aprovacao/` e `Acompanhamento de Estoque/`.

---

## 2. A regra de negócio

**O que entra na análise**
- Itens com código de barras real (8 dígitos ou mais) e não pesáveis. Exceções: Mercearia Doce e
  Bazar entram mesmo assim (menos "vale gás"), e o código de barras 4918455.
- Só itens **ativos em pelo menos uma loja da bandeira** (tirar da D-LIST é bloquear).
- **Açougue, FLV e Almoxarifado ficam de fora.**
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
ficam pelo menos 3. **Subgrupo com menos de 5 itens comparáveis não é analisado.**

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
| `data/input/vendas.parquet` (ou `2025.xlsx`, `2026.xlsx`...) | gestor, mensal (mês anterior fechado). Traz `Venda R$` e `Venda R$ Oferta` (o % de oferta é recalculado pelo sistema) |
| `data/input/fato_produto_unidade_estoque.parquet` | gestor, diário |
| `data/input/export.xlsx` | mercado (Nielsen); traz o preço médio (PMV) do mercado |
| `data/output/*.parquet` | **gerado**: o que a tela lê (classificação, vendas mensais e mercado) |
| `data/output/aprovacao/` | **planilha de aprovação** de cada mês (preenchida por comprador e gerente) |
| `data/output/lista_para_decidir.xlsx` | **gerado**: a lista de D-LIST em Excel, para ler e filtrar |

Nada dentro de `data/` vai para o git. Em produção os parquets vêm de uma pasta de rede (CIFS):
veja [deploy/README.md](deploy/README.md).

---

## 4. Código

```
main.py            ponto de entrada (busca os arquivos do gestor, roda a análise e abre a tela)
api.py             a API (FastAPI) que o n8n chama no servidor; roda o main.py
streamlit_app.py   a tela
Dockerfile, docker-compose.yml   o container da API (veja deploy/README.md)
deploy/n8n/       os três fluxos do n8n (mensal, lembrete semanal, acompanhamento diário)
app/
  analise.py       a análise completa
  relatorio.py     relatórios mensais: números, texto do e-mail e manifest
  relatorio_excel.py   o desenho dos Excel (cartões, gráficos, tabelas)
  email_layout.py  o visual padrão dos e-mails (cores, moldura); assinatura.py = a assinatura
  envio.py         o que o n8n recebe pela API: e-mails do mês e lembretes
  aprovacao.py     a planilha de aprovação (comprador e gerente) e a leitura das respostas
  acompanhamento.py        estoque por loja dos itens aprovados
  acompanhamento_excel.py  os Excel do acompanhamento (comprador, gerente, diretoria)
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
pip install -r requirements-dev.txt   # uma vez, para desenvolver
.venv\Scripts\python -m pytest -q
.venv\Scripts\python -m pylint app tests main.py api.py streamlit_app.py
```

Os números da regra ficam em constantes no topo de cada arquivo: `maturity.py` (90 dias, reentrada
em 6 meses), `classify.py` (25%, mínimo de 3 itens, quartil) e `novos.py` (janela de 6 meses,
2 meses para alerta).
