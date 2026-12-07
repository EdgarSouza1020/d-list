@echo off
rem Roda o D-LIST com o Python do projeto (a pasta .venv). Duplo clique faz tudo:
rem calcula, grava os arquivos do Qlik, gera os relatorios e abre a tela.
rem Aceita as mesmas opcoes do main.py, por exemplo:  rodar.bat --sem-calculo
cd /d "%~dp0"
.venv\Scripts\python.exe main.py %*
echo.
pause
