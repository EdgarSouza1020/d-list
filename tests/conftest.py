"""Garante que os testes nunca leiam nem gravem nos dados reais (data/): tudo vai para uma
pasta temporária. Precisa rodar antes de qualquer import de `app.config`."""

import atexit
import os
import shutil
import tempfile

_PASTA = tempfile.mkdtemp(prefix="dlist_testes_")
os.environ["D_LIST_DATA_DIR"] = _PASTA
# nem o .env de quem roda os testes pode levá-los a gravar nos relatórios reais
os.environ["D_LIST_PASTA_COMPARTILHADA"] = ""
for _variavel, _subpasta in (("RELATORIOS", "relatorios"), ("APROVACAO", "aprovacao"),
                             ("ACOMPANHAMENTO", "acompanhamento"), ("ENVIO", "envio")):
    os.environ[f"D_LIST_{_variavel}_DIR"] = os.path.join(_PASTA, _subpasta)
atexit.register(shutil.rmtree, _PASTA, ignore_errors=True)
