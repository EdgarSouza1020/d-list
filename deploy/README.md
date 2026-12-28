# Deploy no servidor Linux (container FastAPI + n8n)

O d-list roda em um **container** com uma API (FastAPI), igual aos outros projetos: o n8n chama a
API por HTTP, dentro da rede `n8n_default`. O projeto fica em
`/DKR/volumes/scripts/comercial/d-list`.

## 0. O desenho

```
n8n  ──HTTP──►  container d-list (api.py)  ──roda──►  main.py
 │                   │
 │                   ├─ lê   : /dados/input (vendas em Excel, estoque, export.xlsx do mercado)
 │                   │         /bi = MOUNT-BI = \\bi\analytics\d-list (parquets do B.I, quando existirem)
 │                   ├─ grava: /compartilhada = MOUNT-COMERCIAL/Analise D-LIST  (só o que o time usa)
 │                   │            ├─ Relatorios/AAAA-MM/              só os Excel (compradores e diretoria)
 │                   │            ├─ Aprovacao/AAAA-MM/               uma planilha por comprador
 │                   │            └─ Acompanhamento de Estoque/       estoque por loja dos itens aprovados
 │                   └─ grava: /dados/output/envio/  (de trabalho: manifest, HTML dos e-mails)
 └─ recebe da API os e-mails prontos (assunto, destinatário, HTML) e baixa os Excel para anexar
```

O script **não envia e-mail**: a API devolve ao n8n tudo pronto e o n8n envia. O n8n **não precisa
montar nenhuma pasta**: os Excel vêm pela própria API. Três fluxos (arquivos em `deploy/n8n/`):

| Quando | Chamada da API | O que faz |
|---|---|---|
| **Dia 7, 6h** | `POST /mercado` | baixa o relatório de mercado do NielsenIQ e troca o `export.xlsx` (se o download vier errado, o antigo continua valendo) |
| **Dia 10, 7h** | `POST /mensal` | analisa, gera os Excel, cria as planilhas de aprovação e devolve um e-mail por comprador |
| **Toda segunda, 8h** | `POST /pendencias` | devolve quem ainda não respondeu (comprador ou gerente), com o lembrete pronto |
| **Todo dia, 8h** | `POST /acompanhamento` | traz o estoque do dia, atualiza o acompanhamento dos itens aprovados e devolve um **aviso por comprador que tem loja ativa e sem estoque** (sem ninguém nessa situação, não envia nada) |

Só roda uma coisa por vez: se o n8n chamar enquanto outra execução está em andamento, a API responde
409. Se o `main.py` falhar (vendas atrasadas, pasta fora do ar...), responde 500 com o fim do log, e o
fluxo manda esse texto para o administrador.

## 1. Antes de ligar: os dados do mês
- **Vendas:** por enquanto são os Excel por ano (`2025.xlsx`, `2026.xlsx`...) em
  `/DKR/volumes/scripts/comercial/d-list/data/input/`, copiados à mão **até o dia 9**, com o mês
  anterior fechado. (O script **não** lê Excel do B.I. Quando o coordenador gerar o parquet de
  vendas em `MOUNT-BI`, descomente as duas linhas de vendas no `docker-compose.yml`: o parquet passa a
  ter prioridade.)
  Se os dados estiverem atrasados, o script **para** com a mensagem "as vendas vão só até MM/AAAA" e
  não gera nada com dados velhos (você recebe o erro por e-mail).
- **Mercado (Nielsen):** é baixado **sozinho no dia 7** pelo fluxo 4 (`POST /mercado`), que entra
  no NielsenIQ com o Chrome do container e salva `data/input/export.xlsx`. O login fica no `.env`
  **do servidor** (`/DKR/volumes/scripts/comercial/d-list/.env`, fora do git):
  ```
  NIELSEN_USUARIO=...
  NIELSEN_SENHA=...
  ```
  O arquivo baixado é conferido antes de trocar o `export.xlsx`; uma cópia de cada download fica em
  `data/output/mercado_historico/`. Se a raspagem falhar, o fluxo avisa você e o `export.xlsx` do mês
  anterior continua valendo (o script avisa se ele tiver mais de 40 dias). Se o site mudar e a
  raspagem parar de achar os botões, ela guarda uma foto da tela em `data/output/nielsen_debug/`.
- **Estoque:** por enquanto é o `fato_produto_unidade_estoque.parquet` que estiver em `data/input/`.
  **Atenção:** o acompanhamento diário usa esse arquivo; se ninguém o atualizar, o acompanhamento
  repete o estoque do último arquivo. Quando o coordenador gerar o parquet diário em `MOUNT-BI`,
  descomente as duas linhas de estoque no `docker-compose.yml` e o script o traz sozinho todo dia.
- **E-mails:** `data/contatos.csv` (colunas `nome` e `email`) com cada comprador, cada gerente
  (**Eduardo, Érica, Douglas**, como aparecem na base) e uma linha `Diretoria`. Quem não está lá não
  recebe e-mail, e o resumo do dia 10 avisa quem faltou.

## 2. Instalação (uma vez)
```bash
cd /DKR/volumes/scripts/comercial
git clone <repositório> d-list && cd d-list
mkdir -p data/input data/output
# copie para data/input o export.xlsx e, para data/, o contatos.csv
```
Confira no `docker-compose.yml` os dois caminhos montados (`MOUNT-COMERCIAL/Analise D-LIST` e
`MOUNT-BI`). Depois:
```bash
docker compose up -d --build
docker logs d-list            # deve mostrar "Uvicorn running on http://0.0.0.0:8000"
curl http://127.0.0.1:8010/   # {"status":"no ar","em_execucao":false}
```
- `./data` do projeto vira `/dados` no container (input, arquivos de trabalho e contatos).
- A rede `n8n_default` já existe (é a do seu n8n). Dentro dela o n8n chama `http://d-list:8000`.
- Para atualizar o código: `git pull && docker compose up -d --build`.

## 3. As pastas de rede
As duas pastas já estão **montadas no servidor** e o compose as repassa ao container. O script não
guarda senha.
- **Área comercial (leitura e escrita):** `/DKR/volumes/scripts/comercial/MOUNT-COMERCIAL`
  (`//redetop.com.br/arquivosx/Central de Negocios/Comercial`). O script grava em
  `MOUNT-COMERCIAL/Analise D-LIST`. A conta usada na montagem precisa de **escrita** nessa pasta.
- **B.I (somente leitura):** `/DKR/volumes/scripts/comercial/MOUNT-BI` (`\\bi\analytics\d-list`),
  de onde virão os parquets de vendas e estoque quando o coordenador começar a gerá-los.

Confira com `mount | grep MOUNT`. Se uma delas **não** estiver montada (por exemplo, depois de
reiniciar o servidor), a pasta é só uma pasta vazia no disco: o container não vê os arquivos reais e
o time comercial não vê o que o script gravar. Garanta que as montagens subam no boot, **antes** do
Docker (`_netdev`, `nofail` e, se preciso, `x-systemd.requires=`), e reinicie o container depois de
remontar.

Permissões sugeridas (no Windows): o time comercial **edita** `Aprovacao/` e só **lê** `Relatorios/` e
`Acompanhamento de Estoque/`, para ninguém apagar um relatório sem querer.

## 4. O n8n
1. Em **Workflows > Import from File**, importe os três arquivos de `deploy/n8n/`.
2. Em cada nó **Send Email**, escolha a credencial SMTP e troque o remetente
   (`SEU_EMAIL@redetop.com.br`).
3. No nó **Configuração** (o 1º depois do gatilho), preencha `email_teste` e `email_admin`.
   Deixe `modo_teste = true`: **todos os e-mails vão para você**, com o nome do destinatário real no
   assunto.
4. Rode cada fluxo com o botão **Teste manual** e confira os e-mails.
5. Quando estiver tudo certo, mude `modo_teste` para `false` e **ative** os três fluxos.

Se o n8n não alcançar `http://d-list:8000`, confira se os dois containers estão na rede `n8n_default`
(`docker network inspect n8n_default`).

O que cada fluxo faz:
- **1 Mensal:** chama `/mensal`; envia um resumo ao administrador (quantos relatórios, quem está sem
  e-mail); para cada comprador baixa o Excel (`/anexo`) e envia o e-mail com o texto e o anexo; se der
  erro, avisa o administrador.
- **2 Lembrete semanal:** chama `/pendencias` e envia um lembrete a cada comprador ou gerente que ainda
  não respondeu. Com tudo respondido, não envia nada.
- **4 Mercado (dia 7):** chama `/mercado` e avisa o administrador (sucesso ou erro).
- **3 Acompanhamento diário:** chama `/acompanhamento`, que atualiza os Excel da pasta
  `Acompanhamento de Estoque`. Para cada comprador com **loja ativa e sem estoque** de item aprovado,
  envia um e-mail "bloquear hoje" com as lojas, o resumo e os principais pontos. Sem ninguém nessa
  situação, não envia nada. Se falhar, avisa o administrador.

O visual dos e-mails (cores, assinatura) está em `app/email_layout.py` e `app/assinatura.py`. Para
usar a assinatura oficial, substitua o `app/assinatura.py` pelo do outro projeto.

## 5. Como é a aprovação
- Dia 10 o script cria, para cada comprador, `Aprovacao/AAAA-MM/D-LIST AAAA-MM - Aprovação - <nome>.xlsx`
  com os itens sugeridos a ele. **Nunca sobrescreve** uma planilha que já existe.
- O **comprador** e o **gerente** abrem a mesma planilha e marcam *Aprovar* ou *Rejeitar* em cada
  item. Só é aprovado quem os **dois** aprovam.
- No Excel em rede, uma pessoa edita por vez: comprador e gerente devem abrir em momentos diferentes.
- O acompanhamento diário lê **todas** as planilhas de `Aprovacao/` e usa os itens aprovados. Um item
  aprovado continua no acompanhamento nos meses seguintes.
- Sem comprador no cadastro, o item sugerido não entra em nenhuma planilha. O script avisa quantos
  foram.

## 6. Variáveis de ambiente (já definidas no `docker-compose.yml`)
| Variável | Para que serve |
|---|---|
| `D_LIST_DATA_DIR` | pasta de dados (input e arquivos de trabalho). No container: `/dados` |
| `D_LIST_PASTA_COMPARTILHADA` | a pasta compartilhada. Dela saem `Relatorios/`, `Aprovacao/` e `Acompanhamento de Estoque/` |
| `D_LIST_RELATORIOS_DIR`, `D_LIST_APROVACAO_DIR`, `D_LIST_ACOMPANHAMENTO_DIR` | trocam uma das três subpastas (opcional) |
| `D_LIST_ENVIO_DIR` | onde ficam o `manifest.csv`, os e-mails em HTML e o `pendencias.csv`. Padrão: `data/output/envio/` |
| `D_LIST_SALES_SOURCE_DIR` / `D_LIST_SALES_PATTERN` | pasta e padrão do parquet mensal de vendas |
| `D_LIST_STOCK_SOURCE_DIR` / `D_LIST_STOCK_PATTERN` | pasta e padrão do parquet diário de estoque |

O script pega o arquivo **mais recente** que combine com o padrão, confere que é um parquet legível e
só então troca o do input (nunca deixa um arquivo pela metade). Avisa no log se as vendas tiverem mais
de 40 dias, ou o estoque, mais de 2.

## 7. A tela (Streamlit)
A tela **não faz parte do container** (a imagem só tem a análise e a API). Rode-a no seu computador ou
em outro lugar, apontando para os arquivos de `data/output/`. **Ela ainda não tem login** e mostra
margem e custo: não a publique para a rede toda.

## 8. Roteiro de primeiro teste (antes de ativar os fluxos)
1. `mount | grep MOUNT` e `ls "/DKR/volumes/scripts/comercial/MOUNT-COMERCIAL/Analise D-LIST"`.
2. Confira `data/input/export.xlsx` e `data/contatos.csv`.
3. `docker compose up -d --build` e `curl http://127.0.0.1:8010/`.
4. Chame à mão (demora uns 2 minutos): `curl -X POST http://127.0.0.1:8010/mensal | head -c 600`.
   Verifique que apareceram `Relatorios/AAAA-MM/` (só os Excel) e `Aprovacao/AAAA-MM/` (uma planilha
   por comprador).
5. Preencha duas linhas de uma planilha de teste e chame `POST /pendencias` e `POST /acompanhamento`.
6. Só então importe os fluxos no n8n (em `modo_teste`, com os e-mails indo só para você).
