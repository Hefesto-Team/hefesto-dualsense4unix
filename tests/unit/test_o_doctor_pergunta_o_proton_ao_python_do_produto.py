"""O doctor pergunta o Proton fixado ao Python do produto.

Sprint O-DOCTOR-PERGUNTA-O-PROTON-AO-PYTHON-DO-PRODUTO-01.

D-2811-O-DOCTOR-PERGUNTA-O-PROTON-AO-PYTHON-DO-PRODUTO: o ``check_proton_pin`` roda o
``proton_pin.py`` pelo Python do produto, a lista de variáveis do lançamento mora num módulo sem
dependência (a ficha do Proton não puxa mais o daemon) e o ``pino_que_vale`` diz quando não
conferiu as versões instaladas, em vez de devolver calado o pino do ``proton-pin.conf``.

Lar de mentira só com o GE-Proton11-12 instalado e um ``python3`` no PATH sem ``structlog``.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

from hefesto_dualsense4unix.daemon import launch_env
from hefesto_dualsense4unix.integrations import envs_do_lancamento
from hefesto_dualsense4unix.integrations import proton_pin as pp
from hefesto_dualsense4unix.integrations import qualificar_proton as qp

RAIZ = Path(__file__).resolve().parents[2]
SRC = RAIZ / "src"
GE = "GE-Proton11-12-x86_64"
CONF = {"name": "GE-Proton11-7-x86_64", "url": "https://exemplo.invalido/x.tar.gz",
        "sha256": "0" * 64}


def _ge_que_passa(compat: Path, nome: str = GE) -> Path:
    """Um GE-Proton de mentira que cumpre o contrato de strings e traz o script ``proton``."""
    pasta = compat / nome
    pasta.mkdir(parents=True)
    (pasta / "proton").write_text("#!/usr/bin/env python3\nprint(1)\n", encoding="utf-8")
    (pasta / "version").write_text(f"1 {nome}\n", encoding="utf-8")
    for _componente, arquivos, texto in qp.CONTRATO_DE_STRINGS:
        alvo = pasta / "files/lib64/wine" / arquivos[0]
        alvo.parent.mkdir(parents=True, exist_ok=True)
        with alvo.open("ab") as destino:
            destino.write(texto.encode("ascii") + b"\0")
    return pasta


@pytest.fixture()
def lar() -> Iterator[Path]:
    """HOME de mentira: uma Steam de verdade com só o GE 11-12 em ``compatibilitytools.d``."""
    pasta = Path(tempfile.mkdtemp(prefix="hd"))
    casa = pasta / "lar"
    raiz = casa / ".steam/steam"
    (raiz / "config").mkdir(parents=True)
    (raiz / "steamapps").mkdir()
    (raiz / "steam.sh").write_text("", encoding="utf-8")
    (raiz / "config/config.vdf").write_text('"InstallConfigStore"\n{\n}\n', encoding="utf-8")
    _ge_que_passa(raiz / "compatibilitytools.d")
    yield casa
    shutil.rmtree(pasta, ignore_errors=True)


def _sem_structlog(onde: Path) -> Path:
    """Uma pasta que, no começo do ``PYTHONPATH``, faz o ``import structlog`` falhar."""
    pasta = onde / "sem-structlog"
    pasta.mkdir()
    (pasta / "structlog.py").write_text(
        'raise ImportError("sem structlog, como o python3 do sistema")\n', encoding="utf-8")
    return pasta


def _ambiente_dos_pythons(lar: Path) -> dict[str, Path]:
    """O ``python3`` do PATH (sem structlog, anota quem o chamou) e o do produto (completo)."""
    bin_ = lar.parent / "bin"
    bin_.mkdir()
    chamadas = lar.parent / "chamadas-do-python3.txt"
    sem = _sem_structlog(lar.parent)
    (bin_ / "python3").write_text(
        "#!/bin/sh\n"
        f'printf "%s\\n" "$*" >> "{chamadas}"\n'
        f'PYTHONPATH="{sem}:{SRC}" exec "{sys.executable}" "$@"\n', encoding="utf-8")
    (bin_ / "python3").chmod(0o755)
    produto = lar / ".local/share/hefesto-dualsense4unix/venv/bin/python"
    produto.parent.mkdir(parents=True)
    produto.write_text(
        f'#!/bin/sh\nPYTHONPATH="{SRC}" exec "{sys.executable}" "$@"\n', encoding="utf-8")
    produto.chmod(0o755)
    return {"bin": bin_, "chamadas": chamadas, "produto": produto, "sem": sem}


def _check_proton_pin(lar: Path, bin_: Path, extra: dict[str, str] | None = None) -> str:
    roteiro = lar.parent / "rodar.sh"
    roteiro.write_text(
        f'export HOME="{lar}"\nsource "{RAIZ}/scripts/doctor.sh"\ncheck_proton_pin\n',
        encoding="utf-8")
    ambiente = {"HOME": str(lar), "PATH": f"{bin_}:/usr/bin:/bin", "LC_ALL": "C.UTF-8",
                "XDG_STATE_HOME": str(lar / ".local/state"),
                "XDG_CONFIG_HOME": str(lar / ".config"), **(extra or {})}
    feito = subprocess.run(["bash", str(roteiro)], env=ambiente, capture_output=True, text=True,
                           timeout=120, check=False)
    return feito.stdout + feito.stderr


class TestODoctorUsaOPythonDoProduto:
    def test_o_pino_atualizado_nao_vira_ausente_nem_jogo_fora(self, lar: Path) -> None:
        """D-2811-O-DOCTOR-PERGUNTA-O-PROTON-AO-PYTHON-DO-PRODUTO:
        MORDIDA: devolva o ``python3`` cru às chamadas do ``proton_pin.py`` do doctor."""
        pythons = _ambiente_dos_pythons(lar)

        saida = _check_proton_pin(lar, pythons["bin"])

        assert "AUSENTE" not in saida, saida
        assert "fora do Proton pinado" not in saida, saida
        assert "NÃO aponta pro Proton pinado" in saida or "GE-Proton11-12" in saida, saida
        chamadas = pythons["chamadas"]
        feitas = chamadas.read_text(encoding="utf-8") if chamadas.exists() else ""
        assert "proton_pin" not in feitas, (
            f"o python3 do sistema ainda respondeu pelo Proton fixado: {feitas}")

    def test_sem_o_python_do_produto_a_ficha_sozinha_ja_nao_acusa(self, lar: Path) -> None:
        """Máquina sem a venv: o ``python3`` sem structlog responde certo, porque a ficha não
        puxa o daemon. MORDIDA: devolva o ``import`` de ``launch_env`` ao ``envs_pedidas``."""
        pythons = _ambiente_dos_pythons(lar)
        pythons["produto"].unlink()

        saida = _check_proton_pin(lar, pythons["bin"])

        assert "AUSENTE" not in saida, saida
        assert "fora do Proton pinado" not in saida, saida


class TestAListaDasVariaveisMoraSemDependencia:
    def test_a_ficha_nao_puxa_o_daemon_e_roda_sem_structlog(self, lar: Path) -> None:
        """MORDIDA: faça o ``envs_pedidas`` importar de ``daemon.launch_env``."""
        sem = _sem_structlog(lar.parent)
        codigo = (
            "import sys\n"
            "from hefesto_dualsense4unix.integrations import qualificar_proton as qp\n"
            "print(len(qp.envs_pedidas()))\n"
            "print('hefesto_dualsense4unix.daemon.launch_env' in sys.modules)\n"
        )
        feito = subprocess.run(
            [sys.executable, "-c", codigo],
            env={**os.environ, "PYTHONPATH": f"{sem}:{SRC}"},
            capture_output=True, text=True, timeout=120, check=False)

        assert feito.returncode == 0, feito.stderr
        quantas, puxou = feito.stdout.split()
        assert int(quantas) == len(qp.envs_pedidas())
        assert puxou == "False"

    def test_o_daemon_e_a_ficha_leem_a_mesma_lista(self) -> None:
        assert launch_env.ENV_ALLOWLIST is envs_do_lancamento.ENV_ALLOWLIST
        assert qp.envs_pedidas()[:len(envs_do_lancamento.ENV_ALLOWLIST)] == (
            envs_do_lancamento.ENV_ALLOWLIST)

    def test_o_modulo_da_lista_nao_importa_nada_do_produto(self) -> None:
        fonte = (SRC / "hefesto_dualsense4unix/integrations/envs_do_lancamento.py").read_text(
            encoding="utf-8")
        assert "hefesto_dualsense4unix" not in fonte.replace(
            '"""', "").split("from __future__")[1]


class TestOPinoQueValeNaoEngoleCalado:
    def test_ficha_quebrada_devolve_o_conf_e_o_motivo(
        self, lar: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """MORDIDA: devolva o ``except Exception: return nome`` sem motivo."""
        compat = lar / ".steam/steam/compatibilitytools.d"

        def _quebra(*_a: object, **_k: object) -> object:
            raise RuntimeError("ficha quebrada de mentira")

        monkeypatch.setattr(qp, "ficha", _quebra)

        vale, motivo = pp.pino_que_vale_ou_motivo(CONF, compat)

        assert vale == CONF["name"]
        assert "ficha quebrada de mentira" in motivo
        assert pp.pino_que_vale(CONF, compat) == CONF["name"]

    def test_sem_falha_o_motivo_vem_vazio_e_vale_a_mais_nova(self, lar: Path) -> None:
        compat = lar / ".steam/steam/compatibilitytools.d"

        assert pp.pino_que_vale_ou_motivo(CONF, compat) == (GE, "")

    def test_o_relatorio_diz_que_nao_conferiu_e_por_que(
        self, lar: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        monkeypatch.setenv("HOME", str(lar))
        monkeypatch.setattr(qp, "ficha", lambda *_a, **_k: (_ for _ in ()).throw(
            RuntimeError("ficha quebrada de mentira")))
        conf = lar.parent / "proton-pin.conf"
        conf.write_text(
            f"name={CONF['name']}\nurl={CONF['url']}\nsha256={CONF['sha256']}\n",
            encoding="utf-8")

        rc = pp.main(["--report", "--conf", str(conf),
                      "--compat-dir", str(lar / ".steam/steam/compatibilitytools.d"),
                      "--config-vdf", str(lar / ".steam/steam/config/config.vdf")])

        assert rc == 0
        relatorio = capsys.readouterr().out
        assert "pino_nao_conferido" in relatorio
        assert "ficha quebrada de mentira" in relatorio

    def test_o_doctor_mostra_o_aviso_em_vez_de_um_pino_errado_dado_como_certo(
        self, lar: Path
    ) -> None:
        """A ficha quebrada de dentro do ``proton_pin.py --report`` do doctor chega ao texto."""
        pythons = _ambiente_dos_pythons(lar)
        quebra = lar.parent / "quebra-a-ficha"
        quebra.mkdir()
        (quebra / "sitecustomize.py").write_text(
            "import hefesto_dualsense4unix.integrations.qualificar_proton as qp\n"
            "def _quebra(*a, **k):\n"
            "    raise RuntimeError('ficha quebrada de mentira')\n"
            "qp.ficha = _quebra\n", encoding="utf-8")
        pythons["produto"].write_text(
            f'#!/bin/sh\nPYTHONPATH="{quebra}:{SRC}" exec "{sys.executable}" "$@"\n',
            encoding="utf-8")

        saida = _check_proton_pin(lar, pythons["bin"])

        assert "não consegui conferir as versões do Proton instaladas" in saida, saida
        assert "ficha quebrada de mentira" in saida, saida
