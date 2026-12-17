from __future__ import annotations

import fcntl
import os
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
VIGIA = RAIZ / "scripts" / "bt_health_watchdog.sh"
ADAPTADOR = "02:FE:00:00:00:A1"
CONTROLE = "02:FE:00:00:00:01"
OBJETO = f"/org/bluez/hci0/dev_{CONTROLE.replace(':', '_')}"
TENTATIVAS = 6

DUBLES = {
    "busctl": f"""#!/bin/bash
case "$*" in
  *" Connect"|*" Connect "*) echo "$*" >>"$CHAMADAS"; /bin/sleep 0.2 ;;
  tree*) echo {OBJETO} ;;
  *" Address") echo 's "{ADAPTADOR}"' ;;
  *" Connected"|*" Bonded"|*" Trusted"|*" Paired") echo 'b true' ;;
esac
exit 0
""",
    "sleep": "#!/bin/bash\nexec /bin/sleep 0.3\n",
    "systemctl": "#!/bin/bash\nexit 0\n",
    "journalctl": "#!/bin/bash\nexit 0\n",
    "bluetoothctl": "#!/bin/bash\nexit 0\n",
    "sdptool": "#!/bin/bash\nexit 0\n",
}


class Casa:
    def __init__(self, raiz: Path) -> None:
        self.chamadas, self.trava = raiz / "chamadas", raiz / "radio.lock"
        self.chamadas.touch()
        self.trava.touch()
        bins = raiz / "bin"
        bins.mkdir()
        for nome, texto in DUBLES.items():
            (bins / nome).write_text(texto, encoding="utf-8")
            (bins / nome).chmod(0o755)
        bonde = raiz / "bluez" / ADAPTADOR / CONTROLE
        bonde.mkdir(parents=True)
        (bonde / "info").write_text(
            "[General]\nServices=00001124-0000-1000-8000-00805f9b34fb;\n[LinkKey]\nKey=00\n",
            encoding="utf-8")
        (raiz / "hidraw").mkdir()
        self.ambiente = {
            "PATH": f"{bins}:{os.environ['PATH']}", "HOME": str(raiz), "LC_ALL": "C.UTF-8",
            "CHAMADAS": str(self.chamadas), "HEFESTO_BT_SRC": str(raiz / "bluez"),
            "HEFESTO_BT_STAMP_DIR": str(raiz / "carimbos"),
            "HEFESTO_HIDRAW_ROOT": str(raiz / "hidraw"),
            "HEFESTO_RADIO_DIARIO_ROOT": str(raiz / "diario.jsonl"),
            "HEFESTO_RADIO_TRAVA": str(self.trava), "HEFESTO_BT_LOG_DEST": "none",
        }

    def subir(self) -> subprocess.Popen[str]:
        return subprocess.Popen(["bash", str(VIGIA)], env=self.ambiente, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def connects(self) -> list[str]:
        return self.chamadas.read_text(encoding="utf-8").splitlines()


@pytest.fixture
def casa(tmp_path: Path) -> Casa:
    return Casa(tmp_path)


def _ate(condicao: Callable[[], object], prazo_s: float) -> bool:
    fim = time.monotonic() + prazo_s
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.005)
    return False


def test_quem_pede_o_radio_entra_entre_duas_tentativas_e_o_vigia_sai(casa: Casa) -> None:
    vigia = casa.subir()
    try:
        assert _ate(casa.connects, 10.0), "o vigia não chegou a tentar"
        with casa.trava.open("r+") as trava:
            def pegar() -> bool:
                try:
                    fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    return False
                return True

            assert _ate(pegar, 10.0), "o vigia não soltou a trava do rádio"
            antes = len(casa.connects())
            assert antes < TENTATIVAS, "a trava só saiu depois da última tentativa"
            saida, _ = vigia.communicate(timeout=10)
            assert len(casa.connects()) == antes, "o vigia mexeu no rádio sem a trava"
        assert vigia.returncode == 0, saida
    finally:
        if vigia.poll() is None:
            vigia.kill()
            vigia.communicate()


def test_sem_ninguem_pedindo_o_vigia_faz_as_seis_tentativas_com_prazo_curto(casa: Casa) -> None:
    vigia = casa.subir()
    saida, _ = vigia.communicate(timeout=30)
    assert vigia.returncode == 0, saida
    tentativas = casa.connects()
    assert len(tentativas) == TENTATIVAS, saida
    for linha in tentativas:
        prazo = next((p for p in linha.split() if p.startswith("--timeout=")), "")
        assert prazo, linha
        assert 0 < int(prazo.removeprefix("--timeout=")) <= 5, linha
