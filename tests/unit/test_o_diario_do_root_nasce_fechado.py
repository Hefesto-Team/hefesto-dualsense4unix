"""O diário do rádio do root só se lê por quem usa o produto.

O-DIARIO-DO-RADIO-DO-ROOT-SO-SE-LE-POR-QUEM-USA-O-PRODUTO-01
(D-2811-O-DIARIO-DO-RADIO-SE-FECHA-POR-MODO-E-GRUPO): o diário do root e o ``.1`` nascem
``root:hefesto 0640`` nos dois escritores em shell, e a linha da ponte não leva o nome da conta;
o diário da conta nasce ``0600``; o install acerta o que já existe; ``ler()`` com o diário do
root ilegível devolve o da conta e DIZ que não leu. A identidade (o endereço inteiro) fica no
diário local, e o serviço decide por essa identidade. Pasta e arquivos de mentira, sem root.

MORDIDAS: tire o ``umask`` e o ``chmod`` do ``_diario_escrever``, devolva o ``pedido_por``, volte o
``0o644`` do ``_anexar``, cale o ``PermissionError`` do ``_linhas``, tire a chamada do install.
"""

from __future__ import annotations

import contextlib
import json
import os
import stat
import subprocess
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import diario_do_radio as diario
from tests.unit import test_o_diario_do_radio as base

RAIZ = Path(__file__).resolve().parents[2]
ESCRITORES = [base.PONTE, base.WATCHDOG]
CAMADA = RAIZ / "scripts" / "lib" / "camada_de_maquina.sh"


def _escrever(escritor: Path, alvo: Path, *, umask: str = "000") -> None:
    roteiro = (
        f"umask {umask}\n"
        f'source <(sed -n "/^_json_texto() {{/,/^}}/p; /^_diario_escrever() {{/,/^}}/p" '
        f'"{escritor}")\n'
        f'_diario_escrever "{alvo}" "bt-ponte" "aplicou Trusted=true" "pedido" null null '
        '"\\"controle\\": \\"AA:BB:CC:00:00:22\\""\n'
    )
    subprocess.run(["bash", "-c", roteiro], check=True, timeout=30)


def _modo(caminho: Path) -> int:
    return stat.S_IMODE(os.stat(caminho).st_mode)


@pytest.mark.skipif(os.geteuid() == 0, reason="como root o chmod não separa o que se testa")
@pytest.mark.parametrize("escritor", ESCRITORES, ids=["ponte", "watchdog"])
@pytest.mark.parametrize("umask", ["000", "022", "077"])
def test_o_diario_do_root_nasce_0640_com_qualquer_umask(
    tmp_path: Path, escritor: Path, umask: str
) -> None:
    alvo = tmp_path / "pasta" / "radio-diario.jsonl"
    _escrever(escritor, alvo, umask=umask)
    assert _modo(alvo) == 0o640
    [entrada] = diario.ler(caminhos=[alvo])
    assert entrada["controle"] == "AA:BB:CC:00:00:22"


@pytest.mark.skipif(os.geteuid() == 0, reason="como root o chmod não separa o que se testa")
@pytest.mark.parametrize("escritor", ESCRITORES, ids=["ponte", "watchdog"])
def test_o_arquivo_nasce_fechado_mesmo_sem_o_chmod_que_corrige(
    tmp_path: Path, escritor: Path
) -> None:
    """Duas camadas: o ``umask`` da criação (sem janela aberta) e o ``chmod`` do que já existia."""
    mudo = tmp_path / "bin"
    mudo.mkdir()
    (mudo / "chmod").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    (mudo / "chmod").chmod(0o755)
    alvo = tmp_path / "radio-diario.jsonl"
    roteiro = (
        "umask 000\n"
        f'source <(sed -n "/^_json_texto() {{/,/^}}/p; /^_diario_escrever() {{/,/^}}/p" '
        f'"{escritor}")\n'
        f'_diario_escrever "{alvo}" "bt-ponte" "x" "y" null null\n')
    subprocess.run(["bash", "-c", roteiro], check=True, timeout=30,
                   env={"PATH": f"{mudo}:{os.environ['PATH']}"})
    assert _modo(alvo) == 0o640


@pytest.mark.skipif(os.geteuid() == 0, reason="como root o chmod não separa o que se testa")
@pytest.mark.parametrize("escritor", ESCRITORES, ids=["ponte", "watchdog"])
def test_o_giro_leva_o_modo_e_o_diario_aberto_de_antes_se_fecha(
    tmp_path: Path, escritor: Path
) -> None:
    alvo = tmp_path / "radio-diario.jsonl"
    alvo.write_bytes(b'{"carimbo": 1, "o_que": "x"}\n' * 20000)
    alvo.chmod(0o644)
    assert alvo.stat().st_size > 524288
    _escrever(escritor, alvo)
    girado = tmp_path / "radio-diario.jsonl.1"
    assert girado.exists() and _modo(girado) == 0o640
    assert _modo(alvo) == 0o640
    assert len(diario.ler(caminhos=[alvo])) == 1


@pytest.mark.parametrize("escritor", ESCRITORES, ids=["ponte", "watchdog"])
def test_o_escritor_nao_segue_link_no_diario(tmp_path: Path, escritor: Path) -> None:
    alvo = tmp_path / "radio-diario.jsonl"
    de_fora = tmp_path / "de-fora"
    de_fora.write_text("", encoding="utf-8")
    de_fora.chmod(0o644)
    alvo.symlink_to(de_fora)
    _escrever(escritor, alvo)
    assert de_fora.read_text(encoding="utf-8") == ""
    assert _modo(de_fora) == 0o644


def test_a_linha_da_ponte_nao_leva_o_nome_da_conta_e_leva_a_identidade(tmp_path: Path) -> None:
    """Sob ``sudo`` a ponte ignora os desvios de teste: o campo some do texto, e aqui se vê que a
    linha não traz a chave nem vazia."""
    import time

    agora = int(time.time())
    acervo = tmp_path / "acervo"
    base._snapshot(acervo, agora - 600, [(base.ADAPTADOR, base.VERMELHO)])
    bond = tmp_path / "bluetooth" / base.ADAPTADOR / base.VERMELHO
    bond.mkdir(parents=True)
    (bond / "info").write_text(base._info_com_chave(), encoding="utf-8")
    ambiente = base._ambiente_da_ponte(tmp_path, HEFESTO_BT_LAPIDES=str(acervo / ".lapides"))
    resultado = subprocess.run(
        ["bash", str(base.PONTE), "esquecer"],
        input=f"{base.ADAPTADOR.lower()}\n{base.VERMELHO.lower()}\n",
        capture_output=True, text=True, timeout=60, env=ambiente, check=False)
    assert resultado.returncode == 0, resultado.stderr
    bruto = (tmp_path / "diario-root.jsonl").read_text(encoding="utf-8")
    assert "pedido_por" not in bruto
    [entrada] = [json.loads(linha) for linha in bruto.splitlines()]
    assert entrada["controle"] == base.VERMELHO
    assert entrada["adaptador"] == base.ADAPTADOR


def test_o_diario_da_conta_nasce_0600_sem_depender_do_fchmod(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(diario.os, "fchmod", lambda *_a: None)
    antes = os.umask(0)
    try:
        alvo = tmp_path / "estado" / "radio-diario.jsonl"
        diario.registrar("teste", "ação", "porque", caminho=alvo)
    finally:
        os.umask(antes)
    assert _modo(alvo) == 0o600


def test_o_diario_da_conta_nasce_0600_e_o_de_antes_se_fecha(tmp_path: Path) -> None:
    alvo = tmp_path / "estado" / "radio-diario.jsonl"
    diario.registrar("teste", "ação", "porque", caminho=alvo)
    assert _modo(alvo) == 0o600
    alvo.chmod(0o644)
    diario.registrar("teste", "ação de novo", "porque", caminho=alvo)
    assert _modo(alvo) == 0o600
    assert [e["o_que"] for e in diario.ler(caminhos=[alvo])] == ["ação", "ação de novo"]


class _Registro:
    def __init__(self) -> None:
        self.avisos: list[tuple[str, dict[str, Any]]] = []

    def warning(self, evento: str, **campos: Any) -> None:
        self.avisos.append((evento, campos))


@pytest.mark.skipif(os.geteuid() == 0, reason="o root lê qualquer arquivo")
def test_o_diario_do_root_ilegivel_devolve_o_da_conta_e_diz_que_nao_leu(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    da_conta = tmp_path / "conta.jsonl"
    do_root = tmp_path / "root.jsonl"
    diario.registrar("serviço", "da conta", "x", caminho=da_conta, agora=10.0)
    diario.registrar("bt-ponte", "do root", "y", caminho=do_root, agora=5.0)
    do_root.chmod(0)
    registro = _Registro()
    monkeypatch.setattr(diario, "logger", registro)
    monkeypatch.setenv(diario.ENV_DIARIO, str(da_conta))
    monkeypatch.setenv(diario.ENV_DIARIO_DO_ROOT, str(do_root))
    diario._SEM_PERMISSAO_JA_DITA.clear()
    try:
        assert [e["o_que"] for e in diario.ler()] == ["da conta"]
        assert [a[0] for a in registro.avisos] == ["diario_do_radio_ilegivel"]
        assert registro.avisos[0][1]["frase"] == diario.AVISO_DO_DIARIO_ILEGIVEL
        assert diario.AVISO_DO_DIARIO_ILEGIVEL.startswith("não li o diário do root")
        diario.ler()
        assert len(registro.avisos) == 1, "a mesma falta não se repete a cada leitura"
        do_root.chmod(0o640)
        assert [e["o_que"] for e in diario.ler()] == ["do root", "da conta"]
        do_root.chmod(0)
        diario.ler()
        assert len(registro.avisos) == 2, "voltou a faltar depois de ler: diz de novo"
    finally:
        with contextlib.suppress(OSError):
            do_root.chmod(0o640)
        diario._SEM_PERMISSAO_JA_DITA.clear()


def test_o_diario_que_nao_existe_ainda_nao_e_aviso(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    registro = _Registro()
    monkeypatch.setattr(diario, "logger", registro)
    assert diario.ler(caminhos=[tmp_path / "nada.jsonl"]) == []
    assert registro.avisos == []


def _funcao_do_install(nome: str) -> str:
    texto = CAMADA.read_text(encoding="utf-8")
    inicio = texto.index(f"{nome}() {{")
    return texto[inicio:texto.index("\n}\n", inicio) + 3]


@pytest.mark.skipif(os.geteuid() == 0, reason="como root o chmod não separa o que se testa")
def test_o_install_fecha_o_diario_que_ja_existe_e_nao_segue_link(tmp_path: Path) -> None:
    pasta = tmp_path / "varlib"
    pasta.mkdir()
    for nome in ("radio-diario.jsonl", "radio-diario.jsonl.1"):
        (pasta / nome).write_text("{}\n", encoding="utf-8")
        (pasta / nome).chmod(0o644)
    de_fora = tmp_path / "de-fora"
    de_fora.write_text("", encoding="utf-8")
    de_fora.chmod(0o644)
    (pasta / "radio-diario.jsonl.2").symlink_to(de_fora)
    roteiro = (
        "warn() { printf 'aviso %s\\n' \"$*\" >&2; }\n"
        "sudo() { \"$@\"; }\n"
        f"{_funcao_do_install('_fechar_o_diario_do_root')}\n"
        "_fechar_o_diario_do_root\n")
    feito = subprocess.run(
        ["bash", "-c", roteiro], capture_output=True, text=True, check=False, timeout=30,
        env={"PATH": os.environ["PATH"], "HEFESTO_VARLIB_DO_ROOT": str(pasta)})
    assert feito.returncode == 0, feito.stderr
    assert _modo(pasta / "radio-diario.jsonl") == 0o640
    assert _modo(pasta / "radio-diario.jsonl.1") == 0o640
    assert _modo(de_fora) == 0o644


def test_o_install_fecha_o_diario_logo_depois_da_conta_entrar_no_grupo() -> None:
    corpo = _funcao_do_install("install_bt_ponte_privilegiada_host")
    assert corpo.index("_garantir_a_conta_no_grupo_hefesto") < corpo.index(
        "_fechar_o_diario_do_root")
    assert corpo.index("_fechar_o_diario_do_root") < corpo.index("regra-sudo")
