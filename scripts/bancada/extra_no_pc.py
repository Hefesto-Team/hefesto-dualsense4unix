from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from bancada import casa, jogo
from bancada import controle as ct
from bancada.contrato import RAIZ, Cenario, Passo

ENTRA_EM_S = 20.0
SAI_EM_S = 20.0
MORRE = {"no_pc.sai": signal.SIGTERM, "no_pc.morre": signal.SIGKILL}
INTERROMPIDO = 76


class QuemPedeNoPc:
    gestos = frozenset({"no_pc.entra", *MORRE})

    def __init__(self) -> None:
        self._filho: subprocess.Popen[bytes] | None = None
        self._pasta: tempfile.TemporaryDirectory[str] | None = None

    def montar(self, cenario: Cenario) -> None:
        self.desmontar()

    def fazer(self, passo: Passo) -> None:
        casa.exigir_a_vm()
        if passo.faz == "no_pc.entra":
            self._entrar(passo)
            return
        if self._filho is None or self._filho.poll() is not None:
            raise RuntimeError(f"o comando do controle de teste não está rodando: {self._dito()}")
        self._filho.send_signal(MORRE[passo.faz])
        rc = self._filho.wait(timeout=SAI_EM_S)
        if passo.faz == "no_pc.sai" and (rc != INTERROMPIDO or "chegou o SIGTERM" not in self._dito()):
            raise RuntimeError(f"o SIGTERM não encerrou limpo (rc {rc}): {self._dito()}")

    def _entrar(self, passo: Passo) -> None:
        if passo.em is None:
            raise ValueError("no_pc.entra pede em «em» o lugar que o controle de teste vai ocupar")
        if not (conta := jogo.de_quem("hidraw")):
            raise RuntimeError("o controle de teste do PC se prova na conta de quem usa, e não como root")
        self.desmontar()
        self._pasta = tempfile.TemporaryDirectory(prefix="no-pc-")
        pasta = Path(self._pasta.name)
        pasta.chmod(0o755)
        pedido = {"mesa": passo.valores["mesa"], "roteiro": passo.valores["roteiro"] * passo.valores.get("repete", 1)}
        (pasta / "roteiro.json").write_text(json.dumps(pedido), encoding="utf-8")
        with (pasta / "dito.txt").open("wb") as dito:
            self._filho = subprocess.Popen(
                [sys.executable, str(RAIZ / "scripts/bancada/no_pc.py"), str(pasta / "roteiro.json")], stdout=dito, stderr=dito,
                stdin=subprocess.DEVNULL, cwd=RAIZ, start_new_session=True, **conta,
                env={"HOME": str(casa.LAR), "XDG_RUNTIME_DIR": str(casa.CORRIDA), "PATH": "/usr/bin:/bin",
                     "PYTHONPATH": os.environ.get("PYTHONPATH", ""), "PYTHONDONTWRITEBYTECODE": "1", "LANG": "C.UTF-8"})
        limite = time.monotonic() + ENTRA_EM_S
        while ct.hidraw_do_endereco(ct.endereco_do_lugar(passo.em)) is None:
            if self._filho.poll() is not None or time.monotonic() > limite:
                raise RuntimeError(f"o controle de teste não entrou: {self._dito()}")
            time.sleep(0.05)

    def _dito(self) -> str:
        dito = Path(self._pasta.name) / "dito.txt" if self._pasta else None
        return " ".join(dito.read_text(encoding="utf-8", errors="replace").split())[-600:] if dito else "nada"

    def desmontar(self) -> None:
        if self._pasta is not None and (onde := os.environ.get("BANCADA_SAIDA")):
            (Path(onde) / "no-pc.txt").write_text(self._dito(), encoding="utf-8")
        filho, self._filho = self._filho, None
        if filho is not None and filho.poll() is None:
            filho.kill()
            filho.wait(timeout=SAI_EM_S)
        if self._pasta is not None:
            self._pasta.cleanup()
            self._pasta = None


ESTIMULOS = (QuemPedeNoPc,)
