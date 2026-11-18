# Deploy no servidor Linux

O cálculo é um comando só (`python main.py --so-calcular`), agendado pelo n8n, pelo cron ou por
outro agendador. Ele busca os arquivos do gestor, calcula e grava `data/output/dlist_qlik.xlsx` e
os parquets que a tela lê.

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

## 3. Variáveis de ambiente
| Variável | Para que serve |
|---|---|
| `D_LIST_DATA_DIR` | pasta de dados (input e output). Padrão: `data/` do projeto |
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
- O Qlik lê `data/output/dlist_qlik.xlsx`. Se o Excel estiver aberto em algum lugar, o script
  para com a mensagem pedindo para fechar.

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
