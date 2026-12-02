"""Garante que os testes nunca leiam nem gravem nos dados reais (data/): tudo vai para uma
pasta temporária. Precisa rodar antes de qualquer import de `app.config`."""

import atexit
import os
import shutil
import tempfile

_PASTA = tempfile.mkdtemp(prefix="dlist_testes_")
os.environ["D_LIST_DATA_DIR"] = _PASTA
# nem o .env de quem roda os testes pode levá-los a gravar na pasta de rede do Qlik
os.environ["D_LIST_QLIK_DIR"] = os.path.join(_PASTA, "qlik")
os.environ["D_LIST_RELATORIOS_DIR"] = os.path.join(_PASTA, "relatorios")
atexit.register(shutil.rmtree, _PASTA, ignore_errors=True)
