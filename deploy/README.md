# Deploy no servidor Linux

O cálculo é um comando só (`python main.py --so-calcular`), agendado pelo n8n, pelo cron ou por
outro agendador. Ele busca os arquivos do gestor, calcula, grava os arquivos de trabalho em
`D_LIST_DATA_DIR/output` (o que a tela lê) e publica os parquets do Qlik na pasta `D_LIST_QLIK_DIR`.

## 0. Diferenças do seu computador para o servidor (confira antes)
| Ponto | O que fazer |
|---|---|
| **Versão do Python** | O desenvolvimento usa Python 3.14. O servidor precisa ter **a mesma versão** (ou outra que as bibliotecas de `requirements.txt` aceitem, no mínimo 3.11). Se a distribuição do servidor trouxer uma mais antiga, instale a certa com `pyenv` ou `uv` |
| **Os arquivos do gestor** | O desenvolvimento lê as vendas dos Excel por ano; **o servidor vai ler o `vendas.parquet`**. Teste com um parquet de verdade do gestor antes de ir para produção: os nomes das colunas precisam bater |
| **Maiúsculas e minúsculas** | No Linux `Estoque.parquet` e `estoque.parquet` são arquivos diferentes. Mantenha os nomes exatamente como em `app/config.py` |
| **Pasta de rede (CIFS)** | Nunca foi testada no Linux (só o código). Teste `mount` e a busca antes de agendar |
| **Fuso horário** | O pacote `tzdata` está no `requirements.txt` (o servidor mínimo pode não ter) |
| **Rodar sozinho** | O cálculo e a tela precisam de serviços próprios (veja as seções 4 e 5), e não de um terminal aberto |

## 1. Instalação
```bash
git clone <repositório> /opt/d-list && cd /opt/d-list
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```
O usuário que roda o agendamento precisa de leitura e escrita em `D_LIST_DATA_DIR`.

## 2. Pasta de rede (CIFS) do gestor
O script **não guarda senha**. O sistema monta o compartilhamento e o script só pede
`mount <ponto>` se ele ainda não estiver montado.

`/etc/dlist/cifs.cred` (`chmod 600`, dono = usuário que roda o script):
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

## 2b. Pasta do Qlik (escrita)
No Windows, o caminho é `\\bi\Fonte de Dados\fato_dlist`. **No Linux não existe caminho `\\bi\...`:**
a pasta precisa ser montada, como a do gestor, mas com uma conta que **escreva**.

`/etc/dlist/cifs_qlik.cred` (`chmod 600`, dono = usuário que roda o script) com `username`,
`password` e `domain` de uma conta com permissão de escrita em `fato_dlist`, e uma linha no
`/etc/fstab`:
```
//bi/Fonte\040de\040Dados/fato_dlist  /mnt/bi/fato_dlist  cifs  credentials=/etc/dlist/cifs_qlik.cred,rw,vers=3.0,uid=dlist,gid=dlist,noauto,user  0 0
```
(o `\040` é o espaço do nome "Fonte de Dados"). Monte com `mount /mnt/bi/fato_dlist` e defina
`D_LIST_QLIK_DIR=/mnt/bi/fato_dlist` e `D_LIST_QLIK_MOUNT_POINT=/mnt/bi/fato_dlist`. Com o ponto
de montagem definido, o script confere (e tenta montar) antes de gravar; se não conseguir, para sem
gravar nada. **Sem isso, uma pasta não montada seria só uma pasta vazia no disco local**, e os
arquivos ficariam lá, escondidos pela montagem. Use uma conta só para isso: ela escreve em um
lugar, e a do gestor só lê.

## 3. Variáveis de ambiente
| Variável | Para que serve |
|---|---|
| `D_LIST_DATA_DIR` | pasta de dados (input e output). Padrão: `data/` do projeto |
| `D_LIST_QLIK_DIR` | pasta onde os parquets do Qlik são gravados (veja a seção 2b). Sem ela, grava em `output/qlik` |
| `D_LIST_QLIK_MOUNT_POINT` | ponto de montagem da pasta do Qlik (ex.: `/mnt/bi/fato_dlist`). Defina no Linux |
| `D_LIST_CIFS_MOUNT_POINT` | ponto de montagem (ex.: `/mnt/gestor`) |
| `D_LIST_SALES_SOURCE_DIR` / `D_LIST_SALES_PATTERN` | pasta e padrão do parquet quinzenal de vendas |
| `D_LIST_STOCK_SOURCE_DIR` / `D_LIST_STOCK_PATTERN` | pasta e padrão do parquet diário de estoque |

Sem as pastas de origem, o script usa o que já estiver em `data/input/`.
Ele pega o arquivo **mais recente** que combine com o padrão, confere que é um parquet legível
e só então troca o do input (nunca deixa um arquivo pela metade). Se o arquivo do gestor tiver
mais de 2 dias, registra um aviso no log.

## 4. Agendamento
- Estoque muda todo dia e as vendas a cada 15 dias: rode `python main.py --so-calcular` **uma vez por dia**
  (ou, no mínimo, a cada 15 dias, logo depois de o gestor gerar as vendas).
- Código de saída: 0 ok, 1 falha ao buscar os arquivos (o log diz qual).
- O Qlik lê os parquets de `D_LIST_QLIK_DIR`. Se essa pasta não puder ser escrita, o script para
  com uma mensagem clara e código de saída diferente de zero.

## 4b. Relatórios mensais por e-mail
Para gerar os relatórios todo dia 10 (cron, 7h):
```
0 7 10 * * cd /opt/d-list && .venv/bin/python main.py --so-calcular --relatorios
```
O comando calcula e grava, em `D_LIST_RELATORIOS_DIR/AAAA-MM/`, um Excel e um HTML por comprador, os
da diretoria e o `manifest.csv`. **O script não envia e-mail.** O envio é um passo à parte (n8n,
Outlook ou o que a TI preferir): para cada linha do `manifest.csv`, mandar para `email`, com o
`assunto`, o corpo em `corpo_html` e o `anexo` (os dois arquivos estão na mesma pasta). Preencha os
endereços em `data/contatos.csv` (colunas `nome` e `email`, mais uma linha `Diretoria`). Pule as
linhas com `itens_sugeridos = 0`, se não quiser avisar quem não tem sugestão.

## 5. A tela (Streamlit)
```bash
.venv/bin/streamlit run streamlit_app.py --server.address 127.0.0.1 --server.port 8501
```
A tela lê os parquets de `data/output/` (gerados pelo cálculo) e atualiza sozinha quando o cálculo
roda de novo.

**Segurança: a tela ainda NÃO tem login.** Ela mostra margem e custo.
- Deixe `--server.address 127.0.0.1` e publique só por um proxy reverso (nginx) com HTTPS **dentro
  da rede interna ou VPN**. Não abra a porta para a internet nem para toda a rede.
- Antes de liberar para o time, é preciso login (`st.login`, com o login da empresa) e uma regra
  de quem vê o quê (comprador, gerente, diretor).

### Serviço da tela (systemd)
`/etc/systemd/system/dlist-tela.service`:
```
[Unit]
Description=D-List (tela)
After=network.target

[Service]
User=dlist
WorkingDirectory=/opt/d-list
Environment=D_LIST_DATA_DIR=/var/lib/d-list
ExecStart=/opt/d-list/.venv/bin/streamlit run streamlit_app.py --server.address 127.0.0.1 --server.port 8501
Restart=on-failure

[Install]
WantedBy=multi-user.target
```
Ative com `systemctl enable --now dlist-tela`. A tela fica só em `127.0.0.1`; quem atende a rede é
o nginx (com HTTPS).

## 6. Atualização dos dados com a tela no ar
O cálculo grava os parquets (e a lista em Excel) em um arquivo temporário e troca no fim, então a tela nunca
lê um arquivo pela metade enquanto ele roda. A tela passa a mostrar o resultado novo na próxima
vez que alguém abrir ou atualizar a página.
