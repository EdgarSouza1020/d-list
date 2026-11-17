# Deploy no servidor Linux

## 1. Instalação
```bash
git clone <repositório> /opt/d-list && cd /opt/d-list   # rode tudo a partir desta pasta
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp deploy/dlist.env.example /etc/dlist/dlist.env   # e ajuste os valores
```
O usuário que roda o n8n/cron precisa de leitura e escrita em `D_LIST_DATA_DIR`.

## 2. Pasta de rede (CIFS) do gestor
O script **não guarda senha**. O sistema monta o compartilhamento e o script só pede
`mount <ponto>` se ele ainda não estiver montado.

`/etc/dlist/cifs.cred` (permissão `chmod 600`, dono = usuário do pipeline):
```
username=usuario_de_leitura
password=...
domain=EMPRESA
```
`/etc/fstab` (uma linha; a opção `user` deixa o usuário comum montar):
```
//SERVIDOR/compartilhamento  /mnt/gestor  cifs  credentials=/etc/dlist/cifs.cred,ro,vers=3.0,uid=dlist,gid=dlist,noauto,user  0 0
```
Teste: `mount /mnt/gestor && ls /mnt/gestor`. Use uma conta **somente leitura**: o script só copia.

## 3. Variáveis (`dlist.env.example`)
| Variável | Para que serve |
|---|---|
| `D_LIST_DATA_DIR` | pasta de dados (input, output, history, logs, banco) |
| `D_LIST_CIFS_MOUNT_POINT` | ponto de montagem (ex.: `/mnt/gestor`) |
| `D_LIST_SALES_SOURCE_DIR` / `D_LIST_SALES_PATTERN` | pasta e padrão do parquet quinzenal de vendas |
| `D_LIST_STOCK_SOURCE_DIR` / `D_LIST_STOCK_PATTERN` | pasta e padrão do parquet diário de estoque |

O script pega o arquivo **mais recente** que combine com o padrão, valida que é um parquet
legível e só então troca o do input (nunca deixa um arquivo pela metade). Se o arquivo de origem
tiver mais de 2 dias, o JSON traz um aviso.

## 4. Contatos
`data/contatos.json` (fora do git): e-mails de diretor, gerentes e compradores. O pipeline coloca
o e-mail (e o cc do gerente nos arquivos dos compradores) no `manifest.json` e lista em
`sem_email` quem está sem endereço.

## 5. O ciclo de uma rodada (comprador dá o parecer, gerente decide)

```
Dia 0   quinzenal   -> diretor recebe a visão geral; cada comprador recebe o arquivo dele (parecer);
                       cada gerente recebe só um AVISO (o arquivo vem depois)
Dia 0-3             -> compradores devolvem o arquivo preenchido  -> comando `parecer`
Dia 3   consolidar  -> o script JUNTA os pareceres e gera UM arquivo por gerente, com o parecer
                       de cada comprador ao lado de cada item (quem discorda vem primeiro)
Dia 3-10            -> o gerente decide e devolve UM arquivo   -> comando `importar`
Dia 10+ lembretes   -> todo dia, até devolver
```
O gerente nunca abre arquivos de compradores: o `consolidar` faz a compilação. Comprador que não
deu parecer não trava a rodada: o item aparece como **Sem parecer**.

## 6. Fluxos no n8n
Cada fluxo roda **um comando** (nó *Execute Command* ou SSH) e lê a **última linha** do stdout,
que é um JSON. Código de saída: 0 ok, 1 falha, 2 arquivo preenchido com erro (o JSON traz `erros`).

| Fluxo | Gatilho | Comando | O que fazer com o JSON |
|---|---|---|---|
| Quinzenal | agendado a cada 15 dias | `python -m app.pipeline quinzenal` | `pacotes`: enviar `arquivo` + `dossies` para `email` (cc em `cc`) a diretor e compradores; `avisos_gerentes`: avisar cada gerente |
| Parecer | e-mail de comprador com anexo `.xlsx` | `python -m app.pipeline parecer <anexo>` | `ok`: confirmar; saída 2: devolver `erros` ao comprador |
| Consolidar | agendado, 3 dias após o quinzenal | `python -m app.pipeline consolidar` | `pacotes`: enviar `arquivo` + `dossies` ao gerente; avisar quem está em `compradores_sem_parecer` |
| Decisão | e-mail de gerente com anexo `.xlsx` | `python -m app.pipeline importar <anexo>` | `ok`: confirmar; saída 2: devolver `erros` ao gerente |
| Lembretes | agendado, todo dia | `python -m app.pipeline lembretes` | `lembretes_compradores` (parecer atrasado) e `lembretes` (decisão atrasada, cc compradores) |
| Estoque | agendado, todo dia | `python -m app.pipeline diario` | `pacotes`: enviar `arquivo` ao `email` (diretor, gerente, comprador) |

- **Prazos** (`config.py`): comprador 3 dias para o parecer (`PRAZO_PARECER_DIAS`); gerente 7 dias
  para decidir, contados do envio do consolidado (`PRAZO_DECISAO_DIAS`). Depois do prazo, os
  lembretes disparam todo dia.
- **Recusa**: item recusado fica 6 meses sem ser sugerido (`RECUSA_MESES`).
- Cada comando grava log em `D_LIST_DATA_DIR/logs/` e usa uma trava para não rodar duas vezes ao
  mesmo tempo.
- Ordem sugerida dos agendamentos diários: `diario` primeiro e `lembretes` depois.
