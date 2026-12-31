from __future__ import annotations

import asyncio
import errno
import io
import json
import logging
import os
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import structlog

from hefesto_dualsense4unix.app.actions import atos_da_bandeja as bandeja
from hefesto_dualsense4unix.cli import cmd_limpar
from hefesto_dualsense4unix.daemon import connection, lifecycle
from hefesto_dualsense4unix.daemon import main as daemon_main
from hefesto_dualsense4unix.daemon.subsystems import external_mask as em
from hefesto_dualsense4unix.daemon.subsystems import vigia_do_laco as vl
from hefesto_dualsense4unix.integrations import curas_da_casa as curas
from hefesto_dualsense4unix.integrations import dualsense_bt_audio as bt
from hefesto_dualsense4unix.integrations import retrato_do_som, tela_do_jogo
from hefesto_dualsense4unix.integrations import vigia_do_jogo_novo as vigia
from hefesto_dualsense4unix.integrations.porta_do_som import NoDeSom
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.schema import MatchAny, Profile
from hefesto_dualsense4unix.testing import FakeController
from hefesto_dualsense4unix.utils import (
    escrita_inteira,
    estimulos,
    maquina,
    nome_do_fio,
    repetidor,
    ultimos_minutos,
    xdg_paths,
)
from hefesto_dualsense4unix.utils import leitura_do_diario as leitura
from hefesto_dualsense4unix.utils import logging_config as lc
from hefesto_dualsense4unix.utils import o_que_se_baixa as tabela
from hefesto_dualsense4unix.utils import session as session_mod
from hefesto_dualsense4unix.utils.session import load_gamepad_emulation, save_gamepad_emulation

MACS = ("aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02", "aa:bb:cc:00:00:03", "aa:bb:cc:00:00:04")
IDENTIDADE_VOLATIL = "dev:0003:057E:2009.0001"
MASCARAS = ("dualsense", "xbox", "nintendo")


def _a_pasta_so_tem(pasta: Path, *nomes: str) -> None:
    assert sorted(p.name for p in pasta.iterdir()) == sorted(nomes), "sobrou temporário"


@pytest.fixture
def disco_cheio(monkeypatch: pytest.MonkeyPatch) -> None:
    real = os

    def escreve_a_metade(fd: int, dados: Any) -> int:
        real.write(fd, bytes(dados)[:2])
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(
        escrita_inteira, "os", SimpleNamespace(**{**vars(real), "write": escreve_a_metade})
    )


@pytest.fixture
def casa_das_mascaras(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    alvo = tmp_path / "config"

    def _config_dir(ensure: bool = False) -> Path:
        if ensure:
            alvo.mkdir(parents=True, exist_ok=True)
        return alvo

    monkeypatch.setattr(xdg_paths, "config_dir", _config_dir)
    monkeypatch.setattr(session_mod, "config_dir", _config_dir)
    return alvo


def _mascaras_de_antes(casa: Path, mascaras: list[str]) -> Path:
    casa.mkdir(parents=True, exist_ok=True)
    arquivo = casa / em.ARQUIVO_DE_MASCARAS_DE_ANTES
    entradas = [{"identity": mac.replace(":", ""), "flavor": m} for mac, m in zip(MACS, mascaras, strict=False)]
    arquivo.write_text(json.dumps({"version": 1, "masks": entradas}), encoding="utf-8")
    return arquivo


def test_as_mascaras_validas_sao_as_tres() -> None:
    assert set(em.mascaras_validas()) == set(MASCARAS)
    assert em.normalizar_mascara(" XBOX ") == "xbox"
    assert em.normalizar_mascara("wiimote") is None


@pytest.mark.parametrize("modo", MASCARAS)
@pytest.mark.parametrize("quem", [*MACS, IDENTIDADE_VOLATIL, None])
def test_a_mascara_e_a_mesma_para_todo_controle(modo: str, quem: str | None) -> None:
    assert em.mascara_efetiva(quem, modo) == modo


def test_sem_arquivo_de_mascaras_nada_acontece(casa_das_mascaras: Path) -> None:
    assert em.o_arquivo_de_mascaras_vira_o_modo(None) is None
    assert not (casa_das_mascaras / em.ARQUIVO_DE_MASCARAS_DE_ANTES).exists()


def test_com_perfil_ativo_o_arquivo_de_mascaras_so_sai(casa_das_mascaras: Path) -> None:
    save_gamepad_emulation(True, "dualsense")
    arquivo = _mascaras_de_antes(casa_das_mascaras, ["xbox", "xbox"])
    assert em.o_arquivo_de_mascaras_vira_o_modo("Jogo") is None
    assert not arquivo.exists()
    assert load_gamepad_emulation() == (True, "dualsense"), "o computador não muda"


@pytest.mark.parametrize(
    ("mascaras", "fica"),
    [(["xbox"], "xbox"), (["nintendo", "nintendo", "xbox"], "nintendo"), (["xbox", "dualsense"], "xbox")],
)
def test_o_arquivo_de_mascaras_sem_perfil_vai_ao_computador_uma_vez_e_sai(
    casa_das_mascaras: Path, mascaras: list[str], fica: str
) -> None:
    save_gamepad_emulation(True, "dualsense")
    arquivo = _mascaras_de_antes(casa_das_mascaras, mascaras)
    assert em.o_arquivo_de_mascaras_vira_o_modo(None) == fica
    assert not arquivo.exists()
    assert load_gamepad_emulation() == (True, fica)
    assert em.o_arquivo_de_mascaras_vira_o_modo(None) is None, "uma vez só"
    assert load_gamepad_emulation() == (True, fica)


def test_com_o_pad_desligado_o_arquivo_de_mascaras_espera(casa_das_mascaras: Path) -> None:
    save_gamepad_emulation(False, None)
    arquivo = _mascaras_de_antes(casa_das_mascaras, ["xbox"])
    antes = arquivo.read_bytes()
    assert em.o_arquivo_de_mascaras_vira_o_modo(None) is None
    assert arquivo.read_bytes() == antes
    assert load_gamepad_emulation()[0] is False


def test_o_arquivo_de_mascaras_vazio_so_sai(casa_das_mascaras: Path) -> None:
    save_gamepad_emulation(True, "dualsense")
    arquivo = _mascaras_de_antes(casa_das_mascaras, [])
    assert em.o_arquivo_de_mascaras_vira_o_modo(None) is None
    assert not arquivo.exists()
    assert load_gamepad_emulation() == (True, "dualsense")


@pytest.mark.parametrize("conteúdo", ["{", "[]", '{"masks": "sei lá"}'])
def test_o_arquivo_de_mascaras_ilegivel_fica_intocado(casa_das_mascaras: Path, conteúdo: str) -> None:
    save_gamepad_emulation(True, "dualsense")
    casa_das_mascaras.mkdir(parents=True, exist_ok=True)
    arquivo = casa_das_mascaras / em.ARQUIVO_DE_MASCARAS_DE_ANTES
    arquivo.write_text(conteúdo, encoding="utf-8")
    assert em.o_arquivo_de_mascaras_vira_o_modo(None) is None
    assert arquivo.read_text(encoding="utf-8") == conteúdo
    assert load_gamepad_emulation() == (True, "dualsense")


@pytest.fixture
def lar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    casa = tmp_path / "casa"
    for var, sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_STATE_HOME", ".local/state"),
                     ("XDG_CACHE_HOME", ".cache"), ("XDG_DATA_HOME", ".local/share")):
        (casa / sub).mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(var, str(casa / sub))
    monkeypatch.setenv("HOME", str(casa))
    (tmp_path / "proc").mkdir()
    monkeypatch.setenv("HEFESTO_RAIZ_PROC", str(tmp_path / "proc"))
    return casa


def _cache(lar: Path) -> Path:
    return lar / ".cache" / "hefesto-dualsense4unix"


def _sobra_e_fica(lar: Path) -> tuple[Path, Path]:
    sobra = next(b.caminho for b in tabela.BAIXADOS if b.raiz == "cache" and b.sobra)
    fica = next(b.caminho for b in tabela.BAIXADOS
                if b.raiz == "cache" and not b.sobra and b.caminho.endswith("-backport"))
    return _cache(lar) / sobra, _cache(lar) / fica


def _montar_o_cache(lar: Path) -> tuple[Path, Path]:
    sobra, fica = _sobra_e_fica(lar)
    for pasta in (sobra, fica):
        pasta.mkdir(parents=True)
        (pasta / "arquivo").write_bytes(b"x" * 2_097_152)
    return sobra, fica


def test_o_limpar_seco_mostra_o_tamanho_e_nao_apaga(lar: Path, capsys: pytest.CaptureFixture[str]) -> None:
    sobra, fica = _montar_o_cache(lar)
    cmd_limpar.limpar_cmd(seco=True)
    saida = capsys.readouterr().out
    assert str(sobra) in saida and "2 MB" in saida and str(fica) not in saida
    assert (sobra / "arquivo").is_file() and (fica / "arquivo").is_file()


def test_o_limpar_apaga_a_sobra_e_deixa_o_que_o_produto_le(lar: Path) -> None:
    sobra, fica = _montar_o_cache(lar)
    cmd_limpar.limpar_cmd(seco=False)
    assert not sobra.exists()
    assert (fica / "arquivo").is_file()


def test_o_limpar_nao_segue_atalho_para_fora_do_cache(lar: Path, tmp_path: Path,
                                                      capsys: pytest.CaptureFixture[str]) -> None:
    fora = tmp_path / "documentos"
    fora.mkdir()
    (fora / "carta.txt").write_text("x", encoding="utf-8")
    fica = _sobra_e_fica(lar)[1]
    fica.mkdir(parents=True)
    (fica / "arquivo").write_bytes(b"x")
    sobras = [b.caminho for b in tabela.BAIXADOS if b.raiz == "cache" and b.sobra]
    (_cache(lar) / sobras[0]).symlink_to(fora)
    (_cache(lar) / sobras[1]).symlink_to(fica)
    cmd_limpar.limpar_cmd(seco=False)
    assert (fora / "carta.txt").is_file() and (fica / "arquivo").is_file()
    assert "Nada a limpar." in capsys.readouterr().out


def test_o_limpar_tira_tambem_a_sobra_vazia(lar: Path, capsys: pytest.CaptureFixture[str]) -> None:
    sobra = _sobra_e_fica(lar)[0]
    sobra.mkdir(parents=True)
    cmd_limpar.limpar_cmd(seco=False)
    assert not sobra.exists()
    assert "Nada a limpar." not in capsys.readouterr().out


def test_sem_sobra_o_limpar_diz_que_nao_ha_nada(lar: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cmd_limpar.limpar_cmd(seco=False)
    assert "Nada a limpar." in capsys.readouterr().out


def _processo(proc: Path, pid: int, *, cwd: Path | None = None, args: tuple[str, ...] = ()) -> None:
    pasta = proc / str(pid)
    pasta.mkdir()
    (pasta / "cmdline").write_bytes("\0".join(args).encode() + b"\0")
    if cwd is not None:
        (pasta / "cwd").symlink_to(cwd)


@pytest.mark.parametrize("como", ["cwd", "citada", "construtor"])
def test_a_obra_que_uma_compilacao_usa_fica_e_o_limpar_diz(
        lar: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], como: str) -> None:
    obra = next(b for b in tabela.BAIXADOS if b.raiz == "cache" and b.sobra and b.caminho.endswith("-obra"))
    alvo = _cache(lar) / obra.caminho
    (alvo / "build").mkdir(parents=True)
    (alvo / "build" / "x.o").write_bytes(b"x")
    outra = next(_cache(lar) / b.caminho for b in tabela.BAIXADOS
                 if b.raiz == "cache" and b.sobra and Path(b.baixa[0]).name != Path(obra.baixa[0]).name)
    outra.mkdir(parents=True)
    proc = tmp_path / "proc"
    _processo(proc, 1, cwd=tmp_path, args=("ls", f"{outra.resolve()}-vizinha"))
    if como == "cwd":
        _processo(proc, 4242, cwd=alvo.resolve() / "build", args=("ninja",))
    elif como == "citada":
        _processo(proc, 4242, cwd=tmp_path, args=("meson", "setup", f"--prefix={alvo.resolve()}/destino"))
        _processo(proc, 4243, cwd=tmp_path, args=("tar", "-xf", "x.tar", "-C", str(alvo.resolve())))
    else:
        _processo(proc, 4242, args=("bash", obra.baixa[0], "--revisao", "3"))
    cmd_limpar.limpar_cmd(seco=False)
    saida = capsys.readouterr().out
    assert (alvo / "build" / "x.o").is_file()
    assert f"{alvo.resolve()} fica: uma compilação está usando a pasta." in saida
    assert not outra.exists()


def test_o_interruptor_desligado_fica_desligado_sem_espaco_em_disco(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, disco_cheio: None
) -> None:
    from hefesto_dualsense4unix.interface.pacotes import a09_sistema as a09

    alvo = tmp_path / "config" / "aplicar_a_cada_jogo_novo"
    alvo.parent.mkdir()
    alvo.write_bytes(f"{vigia.DESLIGADO}\n".encode())
    antes = alvo.read_bytes()
    monkeypatch.setattr(vigia, "caminho_do_interruptor", lambda config_home=None: alvo)
    with pytest.raises(RuntimeError, match="Não consegui guardar a escolha"):
        a09._guardar_o_interruptor(True)
    assert alvo.read_bytes() == antes, "o arquivo foi cortado antes de a escolha nova entrar"
    assert vigia.interruptor_ligado() is False
    _a_pasta_so_tem(alvo.parent, alvo.name)


def test_o_interruptor_grava_inteiro_quando_ha_espaco(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from hefesto_dualsense4unix.interface.pacotes import a09_sistema as a09

    alvo = tmp_path / "config" / "aplicar_a_cada_jogo_novo"
    monkeypatch.setattr(vigia, "caminho_do_interruptor", lambda config_home=None: alvo)
    a09._guardar_o_interruptor(False)
    assert alvo.read_text(encoding="utf-8") == f"{vigia.DESLIGADO}\n"
    assert vigia.interruptor_ligado() is False
    a09._guardar_o_interruptor(True)
    assert vigia.interruptor_ligado() is True
    _a_pasta_so_tem(alvo.parent, alvo.name)


AUTOSTART_DESLIGADO = (
    "[Desktop Entry]\nType=Application\nExec=/opt/hefesto/run.sh --tray\n"
    "X-GNOME-Autostart-enabled=false\nHidden=true\n"
)
AUTOSTART_DE_FABRICA = "[Desktop Entry]\nType=Application\nExec=/opt/hefesto/run.sh --tray\n"


@pytest.fixture
def autostart(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    alvo = tmp_path / "autostart" / "hefesto-dualsense4unix-tray.desktop"
    alvo.parent.mkdir()
    monkeypatch.setattr(bandeja, "caminho_do_autostart", lambda: alvo)
    monkeypatch.setattr(bandeja, "garantir_a_bandeja", lambda *_a, **_k: False)
    monkeypatch.setattr(bandeja, "bandejas_da_sessao", lambda: [])
    monkeypatch.setattr(bandeja, "fechar_as_bandejas", lambda *_a, **_k: [])
    monkeypatch.setattr(bandeja, "_o_autostart_de_fabrica", lambda: AUTOSTART_DE_FABRICA)
    return alvo


def test_o_autostart_desligado_fica_igual_sem_espaco_em_disco(autostart: Path, disco_cheio: None) -> None:
    autostart.write_text(AUTOSTART_DESLIGADO, encoding="utf-8")
    antes = autostart.read_bytes()
    with pytest.raises(OSError):
        bandeja.escolher_a_bandeja(True)
    assert autostart.read_bytes() == antes
    assert bandeja.bandeja_ligada() is False
    _a_pasta_so_tem(autostart.parent, autostart.name)


@pytest.mark.parametrize("cortado", ["", "X-GNOME-Autostart-enabled=true\n", "[Desktop Entry]\n"])
def test_o_autostart_cortado_no_disco_renasce_inteiro_ao_ligar(autostart: Path, cortado: str) -> None:
    autostart.write_text(cortado, encoding="utf-8")
    bandeja.escolher_a_bandeja(True)
    texto = autostart.read_text(encoding="utf-8")
    assert "[Desktop Entry]" in texto
    linhas = texto.splitlines()
    assert "Exec=/opt/hefesto/run.sh --tray" in linhas
    assert "X-GNOME-Autostart-enabled=true" in linhas and "Hidden=false" in linhas
    assert bandeja.bandeja_ligada() is True


def test_o_autostart_cortado_desligado_tambem_renasce_inteiro(autostart: Path) -> None:
    autostart.write_text("", encoding="utf-8")
    bandeja.escolher_a_bandeja(False)
    linhas = autostart.read_text(encoding="utf-8").splitlines()
    assert "Exec=/opt/hefesto/run.sh --tray" in linhas
    assert "X-GNOME-Autostart-enabled=false" in linhas and "Hidden=true" in linhas
    assert bandeja.bandeja_ligada() is False


def test_o_autostart_inteiro_nao_troca_o_que_quem_usa_escreveu(autostart: Path) -> None:
    autostart.write_text("[Desktop Entry]\nExec=/meu/caminho --tray\nName=Meu\n", encoding="utf-8")
    bandeja.escolher_a_bandeja(False)
    linhas = autostart.read_text(encoding="utf-8").splitlines()
    assert "Exec=/meu/caminho --tray" in linhas and "Name=Meu" in linhas
    assert "Exec=/opt/hefesto/run.sh --tray" not in linhas


def _cura_que_caiu() -> tuple[Any, Any]:
    caiu = curas.Cura("x", "x", curas.CAIU, "a cura caiu", "rode o instalador")
    return caiu, curas.Maquina(kernel="7.0.0", comando=lambda _a: None)


def test_a_ficha_do_portal_e_o_aviso_do_kernel_ficam_os_de_antes_sem_espaco(
    tmp_path: Path, disco_cheio: None
) -> None:
    guarda = tmp_path / "portal" / "ficha"
    guarda.parent.mkdir()
    guarda.write_text("ficha-de-antes", encoding="utf-8")
    tela_do_jogo.FonteDoPortal(guarda)._guardar("ficha-nova")
    assert guarda.read_text(encoding="utf-8") == "ficha-de-antes"
    _a_pasta_so_tem(guarda.parent, "ficha")
    estado = tmp_path / "estado" / curas.ARQUIVO_DO_AVISO
    estado.parent.mkdir()
    estado.write_text('{"kernel": "6.1.0", "frase": "de antes"}', encoding="utf-8")
    caiu, maq = _cura_que_caiu()
    assert curas.avisar_uma_vez_por_kernel([caiu], maquina=maq, estado=estado,
                                           notificar=lambda _t, _c: True) is True
    assert estado.read_text(encoding="utf-8") == '{"kernel": "6.1.0", "frase": "de antes"}'
    _a_pasta_so_tem(estado.parent, estado.name)


def test_a_ficha_e_o_aviso_gravam_inteiros_quando_ha_espaco(tmp_path: Path) -> None:
    guarda = tmp_path / "portal" / "ficha"
    tela_do_jogo.FonteDoPortal(guarda)._guardar("ficha-nova")
    assert guarda.read_text(encoding="utf-8") == "ficha-nova"
    estado = tmp_path / "estado" / curas.ARQUIVO_DO_AVISO
    caiu, maq = _cura_que_caiu()
    avisar = lambda: curas.avisar_uma_vez_por_kernel(  # noqa: E731
        [caiu], maquina=maq, estado=estado, notificar=lambda _t, _c: True)
    assert avisar() is True
    assert '"kernel": "7.0.0"' in estado.read_text(encoding="utf-8")
    assert avisar() is None


@pytest.fixture
def chave_no_estado(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    estado = tmp_path / "estado"
    estado.mkdir()
    monkeypatch.setattr(xdg_paths, "state_dir", lambda ensure=False: estado)
    return estado / bt._NOME_DA_CHAVE_GUARDADA


def test_quem_perde_a_corrida_da_chave_fica_com_a_do_vencedor(
    monkeypatch: pytest.MonkeyPatch, chave_no_estado: Path
) -> None:
    vencedora = bytes(range(32))
    real = secrets.token_bytes

    def sorteia_com_o_vencedor_no_meio(n: int = 32) -> bytes:
        chave_no_estado.write_text(vencedora.hex() + "\n", encoding="ascii")
        chave_no_estado.chmod(0o600)
        return real(n)

    monkeypatch.setattr(secrets, "token_bytes", sorteia_com_o_vencedor_no_meio)
    assert bt._chave_guardada() == vencedora, "o perdedor ficou com a chave própria"
    assert chave_no_estado.read_text(encoding="ascii") == vencedora.hex() + "\n"
    _a_pasta_so_tem(chave_no_estado.parent, chave_no_estado.name)


def test_dois_fios_sem_machine_id_leem_a_mesma_chave_e_o_arquivo_nasce_0600(
    monkeypatch: pytest.MonkeyPatch, chave_no_estado: Path
) -> None:
    portao = threading.Barrier(2, timeout=10)
    sorteadas: list[bytes] = []
    real = secrets.token_bytes

    def sorteia_juntos(n: int = 32) -> bytes:
        portao.wait()
        chave = real(n)
        sorteadas.append(chave)
        return chave

    monkeypatch.setattr(secrets, "token_bytes", sorteia_juntos)
    lidas: list[bytes] = []
    erros: list[BaseException] = []

    def ler() -> None:
        try:
            lidas.append(bt._chave_guardada())
        except BaseException as erro:
            erros.append(erro)

    fios = [threading.Thread(target=ler) for _ in range(2)]
    for fio in fios:
        fio.start()
    for fio in fios:
        fio.join(20)
    assert not erros, erros
    assert len(lidas) == 2 and lidas[0] == lidas[1], "daemon e tela discordam da chave"
    assert len(set(sorteadas)) == 2, "o ensaio não sorteou duas chaves: a corrida não houve"
    assert lidas[0] in sorteadas
    assert bytes.fromhex(chave_no_estado.read_text(encoding="ascii").strip()) == lidas[0]
    assert chave_no_estado.stat().st_mode & 0o777 == 0o600
    _a_pasta_so_tem(chave_no_estado.parent, chave_no_estado.name)


@pytest.mark.parametrize("texto_do_arquivo", ["", "metade-da-chave\n", "ab\n"])
def test_a_chave_ilegivel_vai_para_o_lado_e_a_nova_fica_guardada(
    chave_no_estado: Path, texto_do_arquivo: str
) -> None:
    chave_no_estado.write_text(texto_do_arquivo, encoding="ascii")
    chave = bt._chave_guardada()
    assert len(chave) == 32
    assert bt._chave_guardada() == chave, "a chave mudou na segunda leitura"
    assert bytes.fromhex(chave_no_estado.read_text(encoding="ascii").strip()) == chave
    assert chave_no_estado.stat().st_mode & 0o777 == 0o600
    do_lado = [p for p in chave_no_estado.parent.iterdir() if ".ilegivel." in p.name]
    assert len(do_lado) == 1 and do_lado[0].read_text(encoding="ascii") == texto_do_arquivo


def test_sem_disco_a_chave_fica_so_na_memoria(monkeypatch: pytest.MonkeyPatch, chave_no_estado: Path) -> None:
    def sem_espaco(*_a: Any, **_k: Any) -> Any:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(tempfile, "mkstemp", sem_espaco)
    assert len(bt._chave_guardada()) == 32
    assert not chave_no_estado.exists()


CHIPSET = "1022:43d5"
PROCESSADOR = "1022:149c"
INTEL = "8086:a36d"
DEPOIS = {"0000:01:00.0": CHIPSET, "0000:0b:00.3": PROCESSADOR}
DA_PLACA = ("0000:02:00.0",) * 4 + ("0000:0c:00.3",) * 11
QUATRO = {f"aabbcc00000{n}": {"nome": nome} for n, nome in enumerate(("Azul", "Rosa", "Verde", "Roxo"), 1)}


def _placa() -> dict[str, Any]:
    return {"fabricante": {"de_onde_sei": "lido-do-firmware", "valor": "Fabricante R"},
            "modelo": {"de_onde_sei": "lido-do-firmware", "valor": "Placa R"}}


def _nesta_maquina(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, usb: dict[str, str]) -> None:
    raiz = tmp_path / "sys"
    dmi = raiz / "class" / "dmi" / "id"
    dmi.mkdir(parents=True)
    (dmi / "board_vendor").write_text("Fabricante R\n", encoding="utf-8")
    (dmi / "board_name").write_text("Placa R\n", encoding="utf-8")
    for endereco, vendor_device in usb.items():
        pasta = raiz / "bus" / "pci" / "devices" / endereco
        pasta.mkdir(parents=True)
        (pasta / "class").write_text("0x0c0330\n", encoding="utf-8")
        vendor, _, device = vendor_device.partition(":")
        (pasta / "vendor").write_text(f"0x{vendor}\n", encoding="utf-8")
        (pasta / "device").write_text(f"0x{device}\n", encoding="utf-8")
    monkeypatch.setenv(maquina.RAIZ_DO_SYS_ENV, str(raiz))


def _secoes(*controladores: str, nome: str) -> dict[str, Any]:
    portas = {str(n): {"lugar": f"pci-{pci}-usb-0:{n}"} for n, pci in enumerate(controladores, start=1)}
    return {
        "mapa": {"faces": [{"nome": nome, "portas": sorted(portas, key=int)}], "portas": portas},
        "mesa": {"altura_da_antena": "acima", "radios": {"0bda:8771": {"tipo": "wifi"}}},
        "adaptadores": {"aabbcc0000ff": {"nome": nome, "ordem": 0}},
    }


@pytest.fixture
def casa_da_maquina(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    pasta = tmp_path / "config"
    pasta.mkdir()
    monkeypatch.setattr(xdg_paths, "config_dir", lambda ensure=False: pasta)
    return pasta


def _gravar(casa: Path, documento: dict[str, Any], nome: str = "maquina.json") -> None:
    (casa / nome).write_text(json.dumps(documento), encoding="utf-8")


def _guardas(casa: Path) -> list[str]:
    return sorted(p.name for p in casa.iterdir() if p.name not in {"maquina.json", "maquina.json.lock"})


@pytest.mark.parametrize("secao", maquina.SECOES_DESTE_COMPUTADOR)
def test_a_secao_esvaziada_segue_vazia_e_a_guarda_velha_nao_a_ressuscita(
    casa_da_maquina: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, secao: str
) -> None:
    casa = casa_da_maquina
    _gravar(casa, {"version": 1, "placa": _placa(), **_secoes("0000:01:00.0", "0000:0b:00.3", nome="Nova"),
                   "controles": QUATRO})
    _gravar(casa, {"version": 1, **_secoes(*DA_PLACA, nome="Velha")}, "maquina.json.de-outra-placa")
    _nesta_maquina(tmp_path, monkeypatch, DEPOIS)
    lida = maquina.carregar_maquina()
    assert lida.mapa.faces[0].nome == "Nova"
    vizinhas = {v: lida.model_dump(mode="json")[v] for v in set(maquina.SECOES_DESTE_COMPUTADOR) - {secao}}
    assert maquina.gravar_maquina_com_descartes({secao: {}}, substituir=(secao,)).gravou
    for _ in range(2):
        relida = maquina.carregar_maquina().model_dump(mode="json")
        disco = json.loads((casa / "maquina.json").read_text(encoding="utf-8"))
        assert not disco.get(secao)
        assert {v: relida[v] for v in vizinhas} == vizinhas
        assert {k: v["nome"] for k, v in disco["controles"].items()} == {k: v["nome"] for k, v in QUATRO.items()}
    assert _guardas(casa) == ["maquina.json.de-outra-placa.aposentada"]


def test_a_guarda_que_nao_se_reconhece_aqui_fica(
    casa_da_maquina: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    casa = casa_da_maquina
    _gravar(casa, {"version": 1, "placa": _placa(), **_secoes("0000:01:00.0", nome="Nova"), "controles": QUATRO})
    antes = {"0000:02:00.0": CHIPSET, "0000:0c:00.3": PROCESSADOR}
    _gravar(casa, {"version": 1, **_secoes(*DA_PLACA, nome="Velha"), maquina.CONTROLADORES_USB_FIELD: antes},
            "maquina.json.de-outra-placa")
    _nesta_maquina(tmp_path, monkeypatch, {"0000:01:00.0": INTEL, "0000:0b:00.3": INTEL})
    assert maquina.carregar_maquina().mapa.faces[0].nome == "Nova"
    assert maquina.gravar_maquina_com_descartes({"mapa": {}}, substituir=("mapa",)).gravou
    assert _guardas(casa) == ["maquina.json.de-outra-placa"]


def _gi() -> SimpleNamespace:
    from tests.conftest import exigir_gi_real

    exigir_gi_real("o cliente quieto que não custa o laço")
    from gi.repository import GLib

    from hefesto_dualsense4unix.app import ipc_bridge
    from hefesto_dualsense4unix.app import tray

    return SimpleNamespace(GLib=GLib, ipc_bridge=ipc_bridge, tray=tray)


class _Relogio:
    def __init__(self) -> None:
        self.agora = 0.0
        self.tarefas: list[list[Any]] = []

    def timeout_add_seconds(self, segundos: float, funcao: Any, *_a: Any) -> int:
        self.tarefas.append([self.agora + segundos, segundos, funcao])
        return len(self.tarefas)

    def timeout_add(self, ms: float, funcao: Any, *_a: Any) -> int:
        self.tarefas.append([self.agora + ms / 1000.0, None, funcao])
        return len(self.tarefas)

    def avancar(self, segundos: float) -> None:
        fim = self.agora + segundos
        while prontas := [t for t in self.tarefas if t[0] <= fim]:
            tarefa = min(prontas, key=lambda t: t[0])
            self.agora = tarefa[0]
            if tarefa[2]() and tarefa[1] is not None:
                tarefa[0] = self.agora + tarefa[1]
            else:
                self.tarefas.remove(tarefa)
        self.agora = fim


class _Bandeja:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        gi = _gi()
        self.GLib = gi.GLib
        for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_RUNTIME_DIR", "runtime"),
                         ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("XDG_STATE_HOME", "state")):
            monkeypatch.setenv(var, str(tmp_path / sub))
        (tmp_path / "config").mkdir()
        (tmp_path / "runtime").mkdir()
        self.perfis = _pasta(xdg_paths.profiles_dir())
        self.config = _pasta(xdg_paths.config_dir())
        self.runtime = _pasta(xdg_paths.runtime_dir())
        self.relogio = _Relogio()
        monkeypatch.setattr(gi.tray, "GLib", SimpleNamespace(
            timeout_add_seconds=self.relogio.timeout_add_seconds,
            timeout_add=self.relogio.timeout_add, Error=gi.GLib.Error))

        def _direto(funcao: Any, ok: Any, falha: Any = None) -> None:
            try:
                resultado = funcao()
            except Exception as erro:
                if falha is not None:
                    falha(erro)
                return
            ok(resultado)

        monkeypatch.setattr(gi.ipc_bridge, "run_in_thread", _direto)
        self.perguntas = {"profile.list": 0, "state_full": 0}
        self.bandeja = gi.tray.AppTray(
            on_show_window=lambda: None, on_quit=lambda: None, on_list_profiles=self._listar,
            on_switch_profile=lambda _n: True, on_state=self._estado)
        monkeypatch.setattr(gi.tray.AppTray, "_render_profiles", lambda self, _p: None)
        monkeypatch.setattr(gi.tray.AppTray, "_pintar_o_estado_dos_atos", lambda self, _s: None)

    def _listar(self) -> list[dict[str, Any]]:
        self.perguntas["profile.list"] += 1
        return []

    def _estado(self) -> dict[str, Any]:
        self.perguntas["state_full"] += 1
        return {}

    def total(self) -> int:
        return sum(self.perguntas.values())

    def bombear(self, quando_pronto: Any, prazo_s: float = 3.0) -> None:
        contexto = self.GLib.MainContext.default()
        limite = time.monotonic() + prazo_s
        while time.monotonic() < limite and not quando_pronto():
            contexto.iteration(False)
            time.sleep(0.01)

    def tocar(self, caminho: Path) -> None:
        caminho.write_text(str(time.monotonic()), encoding="utf-8")

    def esperar_a_conferencia(self) -> None:
        self.bombear(lambda: self.bandeja._conferencia_agendada)


def _pasta(caminho: Path) -> Path:
    caminho.mkdir(parents=True, exist_ok=True)
    return caminho


@pytest.fixture
def quieta(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    mesa = _Bandeja(monkeypatch, tmp_path)
    yield mesa
    mesa.bandeja.stop()


def test_a_bandeja_parada_trinta_segundos_nao_pergunta_ao_servico(quieta: _Bandeja) -> None:
    quieta.bandeja._armar_a_atualizacao()
    assert quieta.total() == 2
    quieta.relogio.avancar(30.0)
    assert quieta.total() == 2, quieta.perguntas


def test_a_rede_de_seguranca_da_bandeja_pergunta_uma_vez_por_minuto(quieta: _Bandeja) -> None:
    quieta.bandeja._armar_a_atualizacao()
    ao_armar = quieta.total()
    quieta.relogio.avancar(_gi().tray.REDE_DA_BANDEJA_SEC + 1)
    assert quieta.total() == ao_armar + 2, quieta.perguntas


def test_tocar_um_arquivo_de_perfil_pergunta_uma_vez(quieta: _Bandeja) -> None:
    quieta.bandeja._armar_a_atualizacao()
    ao_armar = quieta.total()
    for volta in range(20):
        quieta.tocar(quieta.perfis / "novo.json")
        quieta.tocar(quieta.perfis / f"outro{volta}.json")
    quieta.esperar_a_conferencia()
    quieta.relogio.avancar(1.0)
    assert quieta.total() == ao_armar + 2, quieta.perguntas
    assert quieta.bandeja._conferencia_agendada is False


@pytest.mark.parametrize("pasta,nome", [
    ("config", "session.json"), ("config", "active_profile.txt"), ("config", "native_mode.flag"),
    ("runtime", "SOQUETE"),
])
def test_a_marca_da_sessao_e_o_soquete_tambem_acordam_a_bandeja(quieta: _Bandeja, pasta: str, nome: str) -> None:
    nome = xdg_paths.ipc_socket_name() if nome == "SOQUETE" else nome
    quieta.bandeja._armar_a_atualizacao()
    ao_armar = quieta.total()
    quieta.tocar(getattr(quieta, pasta) / nome)
    quieta.esperar_a_conferencia()
    quieta.relogio.avancar(1.0)
    assert quieta.total() == ao_armar + 2, (nome, quieta.perguntas)


def test_a_pasta_do_soquete_que_nasce_depois_da_bandeja_tambem_a_acorda(quieta: _Bandeja) -> None:
    quieta.runtime.rmdir()
    quieta.bandeja._armar_a_atualizacao()
    ao_armar = quieta.total()
    quieta.runtime.mkdir()
    quieta.tocar(quieta.runtime / xdg_paths.ipc_socket_name())
    quieta.bombear(lambda: quieta.bandeja._conferencia_agendada, prazo_s=10.0)
    quieta.relogio.avancar(1.0)
    assert quieta.total() == ao_armar + 2, quieta.perguntas


def test_arquivo_que_nao_muda_o_menu_nao_acorda_a_bandeja(quieta: _Bandeja) -> None:
    quieta.bandeja._armar_a_atualizacao()
    ao_armar = quieta.total()
    quieta.tocar(quieta.perfis / "rascunho.tmp")
    quieta.tocar(quieta.config / "notas.txt")
    quieta.tocar(quieta.runtime / "outro-soquete.sock")
    quieta.bombear(lambda: quieta.bandeja._conferencia_agendada, prazo_s=0.5)
    quieta.relogio.avancar(5.0)
    assert quieta.total() == ao_armar, quieta.perguntas


def test_abrir_o_menu_da_bandeja_pergunta(quieta: _Bandeja) -> None:
    quieta.bandeja._armar_a_atualizacao()
    ao_armar = quieta.total()
    quieta.bandeja._ao_abrir_o_menu()
    assert quieta.total() == ao_armar + 2


def test_a_mudanca_no_meio_da_pergunta_nao_se_perde(quieta: _Bandeja) -> None:
    quieta.bandeja._refresh_inflight = True
    quieta.bandeja._tick_refresh()
    assert quieta.total() == 0
    quieta.bandeja._refresh_inflight = False
    quieta.bandeja._on_refresh_done(([], None))
    assert quieta.total() == 2


def test_o_menu_de_verdade_pergunta_quando_o_hospedeiro_o_abre(monkeypatch: pytest.MonkeyPatch) -> None:
    mod = _gi().tray
    from tests.unit import apoio_a_bandeja_de_mentira as base

    class _Indicador:
        _hefesto_ns = SimpleNamespace(IndicatorStatus=SimpleNamespace(ACTIVE=1, PASSIVE=0))

        @staticmethod
        def new(*_a: Any) -> Any:
            return _Indicador()

        def set_status(self, _s: Any) -> None:
            pass

        def set_title(self, _t: str) -> None:
            pass

        def set_menu(self, _m: Any) -> None:
            pass

    perguntas: list[str] = []
    monkeypatch.setattr(mod, "Gtk", base._GtkDeMentira)
    monkeypatch.setattr(mod, "Gdk", base._GdkDeMentira(base._Tela(1)))
    monkeypatch.setattr(base._Item, "set_submenu", lambda self, _m: None, raising=False)
    monkeypatch.setattr(mod, "GLib", SimpleNamespace(timeout_add_seconds=lambda *_a: 0, timeout_add=lambda *_a: 0))
    monkeypatch.setattr(mod.AppTray, "_resolve_indicator", staticmethod(lambda _gi: (_Indicador, "cat")))
    monkeypatch.setattr(mod.AppTray, "_preferred_icon", staticmethod(lambda: "x"))
    monkeypatch.setattr(mod.AppTray, "_ensinar_o_caminho_do_icone", lambda self, _i: None)
    monkeypatch.setattr(mod.AppTray, "_vigiar_o_que_muda", lambda self: None)
    monkeypatch.setattr(mod.AppTray, "_tick_refresh", lambda self: perguntas.append("p") or True)
    bandeja_real = mod.AppTray(on_show_window=lambda: None, on_quit=lambda: None,
                               on_list_profiles=lambda: [], on_switch_profile=lambda _n: True)
    assert bandeja_real._start_deferred() is True
    ao_subir = len(perguntas)
    bandeja_real._profiles_item.emitir("activate")
    assert len(perguntas) == ao_subir + 1
    bandeja_real._profiles_submenu.emitir("show")
    assert len(perguntas) == ao_subir + 2
    bandeja_real._menu.emitir("show")
    assert len(perguntas) == ao_subir + 3
    bandeja_real._refresh_inflight = True
    bandeja_real._profiles_submenu.emitir("show")
    assert len(perguntas) == ao_subir + 3


class _Janelas:
    def __init__(self) -> None:
        self.agora = 1000.0
        self.diario: list[tuple[str, dict[str, Any]]] = []
        self.agendados: list[tuple[Any, Any]] = []
        self.agregado = lc.AgregadoDoDiario(relogio=lambda: self.agora)
        anotar = lambda evento, **campos: self.diario.append((evento, campos))  # noqa: E731
        self.agregado.diario = SimpleNamespace(warning=anotar, info=anotar)
        self.agregado._agendar = (  # type: ignore[method-assign]
            lambda chave, janela, _s: self.agendados.append((chave, janela)))

    def dizer(self, evento: str, **campos: Any) -> None:
        try:
            corpo = dict(self.agregado(None, "warning", {"event": evento, **campos}))
        except structlog.DropEvent:
            return
        corpo.pop("event", None)
        self.diario.append((evento, corpo))

    def fim(self) -> None:
        self.agora += lc.JANELA_DO_AGREGADO_S
        agendados, self.agendados = self.agendados, []
        for chave, janela in agendados:
            self.agregado._fechar(chave, janela)

    def linhas(self, evento: str) -> list[dict[str, Any]]:
        return [c for e, c in self.diario if e == evento]


def test_duzentas_voltas_lentas_em_um_minuto_dao_uma_linha_com_a_conta() -> None:
    janelas = _Janelas()
    vigia_do_laco = vl.VigiaDoLaco(avisar=janelas.dizer)
    for volta in range(200):
        comeco = float(volta)
        pior = volta == 77
        vigia_do_laco._amostra = (comeco + 0.01, "laco" if not pior else "poll", "x.py:1" if pior else "")
        vigia_do_laco._voltas.append((comeco, comeco + (0.777 if pior else 0.12)))
        vigia_do_laco._dizer_as_voltas()
    janelas.fim()
    linhas = janelas.linhas("laco_lento")
    assert len(linhas) == 2, linhas
    resumo = linhas[1]
    assert linhas[0]["ms"] == 120
    assert resumo["vezes"] + 1 == 200, resumo
    assert resumo["pior_ms"] == 777 and resumo["mediana_ms"] == 120, resumo
    assert resumo["tarefa"] == "poll" and resumo["onde"] == "x.py:1", resumo


def test_trezentos_pedidos_lentos_em_um_minuto_dao_uma_linha_com_a_conta() -> None:
    janelas = _Janelas()
    for pedido in range(300):
        janelas.dizer("ipc_lento", metodo="profile.list", ms=900 if pedido == 150 else 110)
    janelas.fim()
    linhas = janelas.linhas("ipc_lento")
    assert len(linhas) == 2, linhas
    assert linhas[1]["vezes"] + 1 == 300, linhas[1]
    assert linhas[1]["pior_ms"] == 900 and linhas[1]["mediana_ms"] == 110, linhas[1]
    assert linhas[1]["metodo"] == "profile.list"


def test_a_linha_que_fecha_a_janela_da_ponte_soma_os_contadores_das_saidas_que_ela_representa() -> None:
    assert "OS-SILENCIOS-REPOSTOS-DO-RADIO-TEM-TETO-ZERO-COM-SOM-TOCANDO-01"
    janelas = _Janelas()
    for repostos, quadros, segundos in ((0, 0, 1.25), (2, 900, 9.6), (5, 0, 0.5)):
        janelas.dizer("som_radio_ponte_saiu", uniq="02:fe:00:00:00:01", por_que="fim",
                      repostos=repostos, quadros_de_som=quadros, segundos_de_pe=segundos,
                      leituras_por_segundo=float(quadros))
        janelas.dizer("som_radio_sem_ponte", uniq="02:fe:00:00:00:01", tentativas=repostos)
        janelas.dizer("som_radio_pausa_reposta", uniq="02:fe:00:00:00:01", quadros=repostos, folga_ms=segundos)
        janelas.dizer("som_radio_ponte_saiu", uniq="02:fe:00:00:00:03", repostos=1, quadros_de_som=10)
    janelas.fim()
    outro = [c for c in janelas.linhas("som_radio_ponte_saiu") if c["uniq"] == "02:fe:00:00:00:03"]
    assert [(c["repostos"], c["quadros_de_som"]) for c in outro] == [(1, 10), (2, 20)], outro
    primeira, fecho = [
        c for c in janelas.linhas("som_radio_ponte_saiu") if c["uniq"] == "02:fe:00:00:00:01"]
    assert primeira["repostos"] == 0 and primeira["quadros_de_som"] == 0, primeira
    assert fecho["repostos"] == 7 and fecho["quadros_de_som"] == 900 and fecho["vezes"] == 2, fecho
    assert fecho["segundos_de_pe"] == 10.1 and fecho["leituras_por_segundo"] == 0.0, fecho
    assert janelas.linhas("som_radio_sem_ponte")[-1]["tentativas"] == 5
    assert [(c["quadros"], c.get("vezes")) for c in janelas.linhas("som_radio_pausa_reposta")] == [(0, None), (7, 2)]
    herdeira = _Janelas()
    for repostos, quadros in ((0, 0), (2, 900)):
        herdeira.dizer("som_radio_ponte_saiu", uniq="02:fe:00:00:00:02",
                       repostos=repostos, quadros_de_som=quadros)
    herdeira.agora += lc.JANELA_DO_AGREGADO_S
    herdeira.dizer("som_radio_ponte_saiu", uniq="02:fe:00:00:00:02", repostos=5, quadros_de_som=0)
    linhas = herdeira.linhas("som_radio_ponte_saiu")
    assert len(linhas) == 2, linhas
    assert linhas[1]["repostos"] == 7 and linhas[1]["quadros_de_som"] == 900, linhas[1]
    assert linhas[1]["vezes"] == 2, linhas[1]


def test_a_primeira_volta_lenta_depois_de_uma_janela_limpa_sai_na_hora() -> None:
    janelas = _Janelas()
    janelas.dizer("laco_lento", ms=150, tarefa="laco", onde="")
    assert len(janelas.linhas("laco_lento")) == 1
    janelas.dizer("laco_lento", ms=160, tarefa="laco", onde="")
    assert len(janelas.linhas("laco_lento")) == 1
    janelas.fim()
    janelas.agora += lc.JANELA_DO_AGREGADO_S * 10
    janelas.dizer("laco_lento", ms=170, tarefa="laco", onde="")
    assert len(janelas.linhas("laco_lento")) == 3


def test_o_diario_e_o_resumo_do_agregado_vao_ao_stderr_e_nada_ao_stdout(
        capsys: pytest.CaptureFixture[str]) -> None:
    lc.get_logger("regua").warning("linha_da_regua_do_stderr")
    janela = lc._Janela(0.0, 1.0)
    janela.contagem, janela.nivel = 1, "warning"
    janela.recente = {"event": "resumo_da_regua_do_stderr"}
    lc.AgregadoDoDiario(eventos={})._escrever(janela)
    saida = capsys.readouterr()
    assert saida.out == ""
    assert "linha_da_regua_do_stderr" in saida.err and "resumo_da_regua_do_stderr" in saida.err


def test_a_janela_esquecida_entre_os_testes_nao_escreve_depois(
        monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    from tests.conftest import _esquecer_as_janelas_do_diario

    armados: list[tuple[Any, Any]] = []
    monkeypatch.setattr(lc._AGREGADO, "_agendar",
                        lambda chave, janela, _s: armados.append((chave, janela)))
    for _ in range(2):
        lc.get_logger("regua").info(
            "evdev_ressincronizado", path="/regua/janela-que-atravessa", botoes=0, mudou=True)
    assert len(armados) == 1
    capsys.readouterr()
    _esquecer_as_janelas_do_diario()
    lc._AGREGADO._fechar(*armados[0])
    assert "janela-que-atravessa" not in capsys.readouterr().err
    assert armados[0][0] not in lc._AGREGADO._ultimas


def _os_comandos_de_json() -> list[str]:
    import typer

    from hefesto_dualsense4unix.cli.app import app

    def andar(comando: Any, caminho: list[str]) -> Any:
        if hasattr(comando, "commands"):
            for nome, sub in comando.commands.items():
                yield from andar(sub, [*caminho, nome])
        elif any("--json" in getattr(p, "opts", ()) for p in comando.params):
            yield " ".join(caminho)

    return sorted(c for c in andar(typer.main.get_command(app), []) if c != "doctor")


class _SemHidraw:
    def connect(self) -> None:
        raise OSError(errno.ENODEV, "sem controle de mentira")

    def disconnect(self) -> None:
        return None


def _o_servico(resposta: str) -> Any:
    from hefesto_dualsense4unix.cli.ipc_client import IpcError

    erros = {
        "parado": ConnectionRefusedError(errno.ECONNREFUSED, "serviço de mentira parado"),
        "mudo": OSError(errno.EIO, "serviço de mentira mudo"),
        "recusou": IpcError(-32603, "serviço de mentira recusou"),
    }

    def chamar(*_a: Any, **_k: Any) -> Any:
        if resposta in erros:
            raise erros[resposta]
        return {}

    return chamar


@pytest.mark.parametrize("resposta", ["parado", "mudo", "recusou", "sem-dado"])
@pytest.mark.parametrize("comando", _os_comandos_de_json())
def test_a_saida_json_e_so_json_no_stdout_e_o_erro_vai_ao_stderr(
        monkeypatch: pytest.MonkeyPatch, comando: str, resposta: str) -> None:
    from typer.testing import CliRunner

    from hefesto_dualsense4unix.app import ipc_bridge
    from hefesto_dualsense4unix.cli.app import app
    from hefesto_dualsense4unix.core import backend_pydualsense

    monkeypatch.setattr(ipc_bridge, "_run_call", _o_servico(resposta))
    monkeypatch.setattr(backend_pydualsense, "PyDualSenseController", _SemHidraw)
    feito = CliRunner().invoke(app, [*comando.split(), "--json"])
    assert feito.exception is None or isinstance(feito.exception, SystemExit), feito.exception
    if feito.exit_code:
        assert feito.stdout == "" and feito.stderr.strip(), (feito.stdout, feito.stderr)
    else:
        json.loads(feito.stdout)


def _leituras_de_json_do_output(texto: str) -> list[int]:
    import ast

    achadas = []
    for no in ast.walk(ast.parse(texto)):
        if (isinstance(no, ast.Call) and isinstance(no.func, ast.Attribute) and no.func.attr == "loads"
                and isinstance(no.func.value, ast.Name) and no.func.value.id == "json"
                and any(isinstance(dentro, ast.Attribute) and dentro.attr == "output"
                        for argumento in no.args for dentro in ast.walk(argumento))):
            achadas.append(no.lineno)
    return achadas


def test_nenhum_teste_le_json_do_output_que_junta_o_stderr() -> None:
    import subprocess

    raiz = Path(__file__).resolve().parents[2]
    assert _leituras_de_json_do_output("json.loads(r.output)\njson.loads(r.stdout)\n") == [1]
    rastreados = subprocess.run(["git", "ls-files", "tests/*.py"], cwd=raiz, capture_output=True,
                                text=True, check=True).stdout.split()
    assert rastreados
    lidas = {caminho: _leituras_de_json_do_output((raiz / caminho).read_text(encoding="utf-8"))
             for caminho in rastreados}
    assert {caminho: linhas for caminho, linhas in lidas.items() if linhas} == {}, (
        "A-SAIDA-DE-MAQUINA-SE-LE-SO-DO-STDOUT-01: o JSON do CliRunner se lê do .stdout")


_FILHO_QUE_MARTELA_O_UDEV = """
import os, resource, sys, threading, time
from pathlib import Path
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
from hefesto_dualsense4unix.core import banco_do_udev as banco
from hefesto_dualsense4unix.integrations import audio_ks_dualsense as ks
perguntar = {"banco": lambda c: banco.propriedade_do_syspath(c, "ID_MODEL"),
             "ks": lambda c: ks._usec_do_udev(Path(c))}[sys.argv[1]]
assert banco._biblioteca() is not None, "sem a libudev"
caminhos = [os.path.realpath(f"/sys/class/{classe}/{nome}")
            for classe in sorted(os.listdir("/sys/class"))[:40]
            for nome in sorted(os.listdir(f"/sys/class/{classe}"))[:5]]
fim = time.monotonic() + float(sys.argv[2])
def martelar():
    while time.monotonic() < fim:
        for caminho in caminhos:
            perguntar(caminho)
fios = [threading.Thread(target=martelar, daemon=True) for _ in range(4)]
for fio in fios:
    fio.start()
voltas = 0
while time.monotonic() < fim:
    for i in range(256):
        os.environ[f"HEFESTO_FIO_{i}"] = "x" * (400 + (voltas + i) * 8 % 4000)
    for i in range(256):
        del os.environ[f"HEFESTO_FIO_{i}"]
    voltas += 1
for fio in fios:
    fio.join()
print(f"inteiro {len(caminhos)} {voltas}")
"""


@pytest.mark.parametrize("porta", ["banco", "ks"])
def test_a_libudev_nao_derruba_o_processo_que_troca_o_ambiente(porta: str) -> None:
    import subprocess
    import sys

    raiz = Path(__file__).resolve().parents[2]
    feito = subprocess.run(
        [sys.executable, "-X", "faulthandler", "-c", _FILHO_QUE_MARTELA_O_UDEV, porta, "3"],
        capture_output=True, text=True, timeout=60, check=False, cwd=raiz,
        env={**os.environ, "PYTHONPATH": str(raiz / "src")})
    assert feito.returncode == 0 and feito.stdout.startswith("inteiro "), (
        "O-BANCO-DO-UDEV-NAO-DERRUBA-O-PROCESSO-01: a libudev lê o environ com o GIL solto",
        feito.returncode, feito.stderr[-2000:])


def test_toda_porta_da_libudev_segura_o_gil() -> None:
    import re

    src = Path(__file__).resolve().parents[2] / "src"
    portas = {str(arquivo.relative_to(src)): set(re.findall(r"\b(CDLL|PyDLL|LoadLibrary|cdll|pydll)\b", texto))
              for arquivo in src.rglob("*.py")
              if re.search(r"[\"'](?:lib)?udev(?:\.so[\d.]*)?[\"']",
                           texto := arquivo.read_text(encoding="utf-8"))}
    assert len(portas) >= 2 and all(tipos == {"PyDLL"} for tipos in portas.values()), (
        "O-BANCO-DO-UDEV-NAO-DERRUBA-O-PROCESSO-01: a libudev se abre por PyDLL", portas)


class _DiscoPreso(SimpleNamespace):
    solto: threading.Event
    no_laco: list[str]
    gravados: list[str]
    fsync_fora: list[str]


@pytest.fixture
def disco_preso(monkeypatch: pytest.MonkeyPatch) -> _DiscoPreso:
    preso = _DiscoPreso(solto=threading.Event(), no_laco=[], gravados=[], fsync_fora=[])
    real, apagar = os, Path.unlink

    def no_disco(nome: str) -> None:
        if escrita_inteira.no_fio_do_laco():
            preso.no_laco.append(nome)
        preso.solto.wait(0.5)

    def trocar(origem: Any, destino: Any) -> None:
        no_disco(Path(destino).name)
        preso.gravados.append(Path(destino).name)
        real.replace(origem, destino)

    def tirar(caminho: Path, missing_ok: bool = False) -> None:
        if caminho.name.endswith((".flag", ".txt", ".json")):
            no_disco(caminho.name)
        apagar(caminho, missing_ok=missing_ok)

    def firmar(fd: int) -> None:
        if threading.current_thread().name != escrita_inteira.FIO_DA_DURABILIDADE:
            preso.fsync_fora.append(threading.current_thread().name)
        real.fsync(fd)

    monkeypatch.setattr(escrita_inteira, "os", SimpleNamespace(
        **{**vars(real), "replace": trocar, "fsync": firmar}))
    monkeypatch.setattr(Path, "unlink", tirar)
    monkeypatch.setattr(escrita_inteira, "_ESCRITAS_NO_FIO_DO_LACO", set(), raising=False)
    return preso


GESTOS_QUE_GRAVAM_O_MODO = (
    lambda: session_mod.save_gamepad_emulation(True, "dualsense"),
    lambda: session_mod.save_gamepad_caminho("xbox", origem=session_mod.ORIGEM_DO_GESTO_FORA_DO_JOGO),
    lambda: session_mod.save_gamepad_emulation(True, "xbox"),
    lambda: session_mod.save_mouse_emulation(True, 7, 3),
    lambda: session_mod.save_keyboard_emulation(True),
    lambda: session_mod.save_native_mode(True, emu_stash={"mouse": [True, 7, 3]}),
    lambda: session_mod.save_paused_state(True),
    lambda: session_mod.save_navegacao_interna(True, "computador"),
    lambda: session_mod.save_big_picture(True),
    lambda: session_mod.save_arranjo_do_desktop(session_mod.ARRANJO_NAVEGACAO),
    lambda: session_mod.save_coop_enabled(True),
)
O_QUE_A_TROCA_DEIXA = (
    (True, "xbox"), ("xbox", "gesto_fora_do_jogo"), (True, 7, 3), True, (True, {"mouse": [True, 7, 3]}),
    True, (True, "computador"), True, session_mod.ARRANJO_NAVEGACAO,
)


def _o_que_se_le() -> tuple[Any, ...]:
    return (
        session_mod.load_gamepad_preference(), session_mod.load_gamepad_caminho_com_origem(),
        session_mod.load_mouse_preference(), session_mod.load_keyboard_preference(),
        session_mod.load_native_mode(), session_mod.load_paused_state(),
        session_mod.load_navegacao_interna(), session_mod.load_big_picture(),
        session_mod.load_arranjo_do_desktop(),
    )


def test_a_troca_de_modo_nao_espera_o_disco_no_fio_do_laco(
    casa_das_mascaras: Path, disco_preso: _DiscoPreso
) -> None:
    async def trocar() -> tuple[float, list[bool], tuple[Any, ...]]:
        inicio = time.monotonic()
        gravou = [gesto() for gesto in GESTOS_QUE_GRAVAM_O_MODO]
        return time.monotonic() - inicio, gravou, _o_que_se_le()

    espera, gravou, lido = asyncio.run(trocar())
    assert disco_preso.no_laco == [], (
        "A-TROCA-DE-MODO-NAO-GRAVA-NO-DISCO-DENTRO-DO-LACO-01: o laço esperou o disco",
        len(disco_preso.no_laco), disco_preso.no_laco, round(espera, 2))
    assert all(gravou) and lido == O_QUE_A_TROCA_DEIXA, "quem lê no laço vê a troca antes do disco"
    disco_preso.solto.set()
    assert escrita_inteira.esperar_a_fila(10.0), "o desligar do serviço espera a última gravação"
    assert _o_que_se_le() == O_QUE_A_TROCA_DEIXA
    assert not escrita_inteira._ESCRITAS_NO_FIO_DO_LACO
    assert disco_preso.fsync_fora == [], "o fsync da troca vai ao fio da durabilidade"


def test_a_ultima_troca_vence_e_a_falha_adiada_vai_ao_diario(
    casa_das_mascaras: Path, disco_preso: _DiscoPreso, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def alternar() -> None:
        for modo in ("dualsense", "xbox", "dualsense", None, "xbox"):
            session_mod.save_gamepad_emulation(modo is not None, modo)

    asyncio.run(alternar())
    disco_preso.solto.set()
    assert escrita_inteira.esperar_a_fila(10.0)
    assert (casa_das_mascaras / "gamepad_emulation.flag").read_text(encoding="utf-8") == "xbox\n"
    assert not (casa_das_mascaras / "gamepad_disabled.flag").exists()
    assert disco_preso.gravados.count("gamepad_emulation.flag") <= 2, disco_preso.gravados

    def recusa(*_a: Any, **_k: Any) -> None:
        raise OSError(errno.EIO, "Input/output error")

    monkeypatch.setattr(escrita_inteira, "escrever_inteiro", recusa)
    monkeypatch.setattr(session_mod, "escrever_inteiro", recusa)
    async def recusada() -> bool:
        return session_mod.save_gamepad_emulation(True, "dualsense")

    with structlog.testing.capture_logs() as diario:
        assert asyncio.run(recusada())
        assert escrita_inteira.esperar_a_fila(10.0)
    assert session_mod.load_gamepad_preference() == (True, "xbox"), "a recusa adiada não mente"
    assert any(r["event"] == "bandeira_nao_gravada" and r["log_level"] == "warning" for r in diario)


def test_a_escolha_do_perfil_nao_espera_o_disco_no_fio_do_laco(
    casa_das_mascaras: Path, disco_preso: _DiscoPreso
) -> None:
    async def escolher() -> tuple[Any, ...]:
        gravou = [session_mod.save_freestyle_ligado(True), session_mod.save_last_profile("Perfil A"),
                  session_mod.save_active_marker("Perfil A")]
        lido = (session_mod.load_freestyle_ligado(), session_mod.load_last_profile(),
                session_mod.read_active_marker())
        migrou = [session_mod.migracao_ainda_nao_feita(".marca"), session_mod.migracao_ainda_nao_feita(".marca"),
                  session_mod.migrate_coop_optout(), session_mod.migrate_coop_optout()]
        session_mod.save_freestyle_ligado(False)
        session_mod.esquecer_a_escolha()
        return gravou, lido, migrou, (session_mod.load_last_profile(), session_mod.read_active_marker())

    gravou, lido, migrou, esquecido = asyncio.run(escolher())
    assert disco_preso.no_laco == [], (
        "A-TROCA-DE-MODO-NAO-GRAVA-NO-DISCO-DENTRO-DO-LACO-01: a escolha do perfil esperou o disco",
        disco_preso.no_laco)
    assert gravou == [True] * 3 and lido == (True, "Perfil A", "Perfil A")
    assert migrou == [True, False, False, False] and esquecido == (None, None)
    disco_preso.solto.set()
    assert escrita_inteira.esperar_a_fila(10.0)
    assert (casa_das_mascaras / "session.json").read_text(encoding="utf-8") == "{}"
    assert not (casa_das_mascaras / "active_profile.txt").exists()
    assert {".marca", ".coop_optout_migrated"} <= {a.name for a in casa_das_mascaras.iterdir()}
    assert disco_preso.fsync_fora == [], "o fsync da escolha vai ao fio da durabilidade"


@pytest.fixture
def pasta_dos_perfis(casa_das_mascaras: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    pasta = casa_das_mascaras / "profiles"
    pasta.mkdir(parents=True)
    monkeypatch.setattr(loader, "profiles_dir", lambda ensure=False: pasta)
    monkeypatch.setattr(loader, "_maybe_seed_presets", lambda: None)
    monkeypatch.setattr(loader, "_talvez_semear_jogos", lambda: None)
    return pasta


def _perfil(prioridade: int, nome: str = "Perfil A") -> Profile:
    return Profile(name=nome, match=MatchAny(), priority=prioridade)


def test_o_perfil_gravado_no_laco_nao_espera_o_disco(
    pasta_dos_perfis: Path, disco_preso: _DiscoPreso
) -> None:
    arquivo = pasta_dos_perfis / "perfil_a.json"
    loader.save_profile(_perfil(1))
    disco_preso.gravados.clear()

    async def gravar() -> tuple[Any, ...]:
        loader.save_profile(_perfil(2))
        loader.save_profile(_perfil(5, "Perfil B"))
        lido = loader.load_profile("Perfil A")
        loader.mudar_o_perfil("Perfil A", lambda p: (p.model_copy(update={"priority": p.priority + 1}), None))
        return lido.priority, [(p.name, p.priority) for p in loader.load_all_profiles()], arquivo.read_text()

    lido, todos, no_disco = asyncio.run(gravar())
    assert disco_preso.no_laco == [], "o laço esperou o disco para gravar o perfil"
    assert lido == 2 and todos == [("Perfil A", 3), ("Perfil B", 5)], "quem lê vê a troca antes do disco"
    assert json.loads(no_disco)["priority"] == 1
    disco_preso.solto.set()
    assert escrita_inteira.esperar_a_fila(10.0), "o desligar do serviço espera a última gravação"
    assert not loader._PERFIS_PROMETIDOS
    assert [p.priority for p in loader.load_all_profiles()] == [3, 5], "a última gravação fica no disco"
    assert disco_preso.fsync_fora == []


def test_o_perfil_que_o_laco_adia_nao_pisa_quem_gravou_no_meio(
    pasta_dos_perfis: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    arquivo = pasta_dos_perfis / "perfil_a.json"
    loader.save_profile(_perfil(1))

    async def gravar(prioridade: int) -> None:
        perfil = loader.load_profile("Perfil A")
        loader.save_profile(perfil.model_copy(update={"priority": prioridade}))

    with loader._trava_do_perfil(arquivo):
        asyncio.run(gravar(7))
        arquivo.write_text(json.dumps({**json.loads(arquivo.read_text()), "teclado_emulado": True}))
    assert escrita_inteira.esperar_a_fila(10.0)
    lido = loader.load_profile("Perfil A")
    assert (lido.priority, lido.teclado_emulado) == (7, True)

    async def duas_seguidas() -> None:
        await gravar(8)
        loader.mudar_o_perfil("Perfil A", lambda p: (p.model_copy(update={"teclado_emulado": False}), None))

    with loader._trava_do_perfil(arquivo):
        asyncio.run(duas_seguidas())
    assert escrita_inteira.esperar_a_fila(10.0)
    lido = loader.load_profile("Perfil A")
    assert (lido.priority, lido.teclado_emulado) == (8, False)

    def recusa(*_a: Any, **_k: Any) -> None:
        raise OSError(errno.EIO, "Input/output error")

    monkeypatch.setattr(loader, "escrever_inteiro", recusa)
    with structlog.testing.capture_logs() as diario:
        asyncio.run(gravar(9))
        assert escrita_inteira.esperar_a_fila(10.0)
    assert loader.load_profile("Perfil A").priority == 8, "a recusa adiada não mente"
    assert [r["arquivo"] for r in diario if r["event"] == "perfil_nao_gravado"] == ["perfil_a.json"]


def test_o_freestyle_que_falta_renasce_fora_do_fio_do_laco(
    pasta_dos_perfis: Path, disco_preso: _DiscoPreso, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(loader, "_maybe_seed_presets", loader._o_freestyle_renasce_se_faltar)

    async def pedir() -> tuple[Any, ...]:
        return loader.load_profile("Freestyle"), loader.load_all_profiles(), loader.perfil_em_disco("freestyle")

    lido, todos, em_disco = asyncio.run(pedir())
    assert disco_preso.no_laco == [], "o laço esperou o disco para o Freestyle renascer"
    disco_preso.solto.set()
    assert escrita_inteira.esperar_a_fila(10.0)
    assert (pasta_dos_perfis / loader.ARQUIVO_DO_PADRAO).is_file() and not loader._FREESTYLE_PROMETIDO
    assert [lido] == todos == [em_disco] == loader.load_all_profiles(), "o primeiro pedido já é o Freestyle"


def test_a_declaracao_da_maquina_no_laco_nao_espera_o_disco(
    casa_das_mascaras: Path, disco_preso: _DiscoPreso, monkeypatch: pytest.MonkeyPatch
) -> None:
    arquivo = maquina.caminho_da_maquina()
    velho = {maquina.VERSION_FIELD: maquina.MAQUINA_SCHEMA_VERSION, "luz": {}, "perfil_por_jogo": {"steam": True}}
    arquivo.write_text(json.dumps(velho))
    chaves = [maquina.chave_do_controle(mac) for mac in MACS[:2]]

    async def declarar() -> tuple[dict[str, bool], dict[str, str], str]:
        escolha = maquina.carregar_maquina().perfil_por_jogo
        for nome in ("Azul", "Verde"):
            assert maquina.gravar_o_nome_do_controle(MACS[0], nome)
        assert maquina.gravar_o_nome_do_controle(MACS[1], "Rosa")
        return escolha, maquina.nomes_dos_controles(maquina.carregar_maquina()), arquivo.read_text()

    escolha, nomes, no_disco = asyncio.run(declarar())
    assert disco_preso.no_laco == [], "o laço esperou o disco para gravar a declaração da máquina"
    assert escolha == {"steam": True} and nomes == dict(zip(chaves, ("Verde", "Rosa"), strict=True))
    assert json.loads(no_disco) == velho
    disco_preso.solto.set()
    assert escrita_inteira.esperar_a_fila(10.0)
    assert not maquina._O_QUE_VAI_AO_DISCO
    gravado = json.loads(arquivo.read_text())
    assert "luz" not in gravado and maquina.nomes_dos_controles(maquina.carregar_maquina()) == nomes

    def recusa(*_a: Any, **_k: Any) -> None:
        raise OSError(errno.EIO, "Input/output error")

    monkeypatch.setattr(maquina, "escrever_inteiro", recusa)

    async def recusada() -> bool:
        return maquina.gravar_o_nome_do_controle(MACS[0], "Preto")

    with structlog.testing.capture_logs() as diario:
        assert asyncio.run(recusada())
        assert escrita_inteira.esperar_a_fila(10.0)
    assert maquina.nomes_dos_controles(maquina.carregar_maquina()) == nomes
    assert any(r["event"] == "maquina_nao_gravada" for r in diario)


def test_quem_ainda_escreve_no_fio_do_laco_vai_ao_diario(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(escrita_inteira, "_ESCRITAS_NO_FIO_DO_LACO", set(), raising=False)

    async def escrever() -> None:
        for vez in range(3):
            escrita_inteira.escrever_inteiro(tmp_path / "x.json", str(vez))

    with structlog.testing.capture_logs() as diario:
        asyncio.run(escrever())
    avisos = [r for r in diario if r["event"] == "escrita_no_fio_do_laco"]
    assert [(r["log_level"], r["alvo"]) for r in avisos] == [("warning", "x.json")]
    assert avisos[0]["onde"].startswith("unit/test_memoria_e_utilitarios.py:")


ENDERECOS = ("aa:bb:cc:12:34:01", "aa:bb:cc:12:34:02", "aa:bb:cc:12:34:03", "aa:bb:cc:12:34:04")
HORA_DOS_ESTIMULOS = 1_800_000_000.0
TODA_TROCA_DE_MODO = "D-2812-O-REGISTRO-DE-ESTIMULOS-GUARDA-TODA-TROCA-DE-MODO"
VIVE_SETE_DIAS = "D-2812-O-REGISTRO-DE-ESTIMULOS-VIVE-SETE-DIAS"
O_LUGAR_DE_QUEM_SAIU = "D-2812-O-QUINTO-CONTROLE-TOMA-O-LUGAR-DE-QUEM-SAIU-HA-MAIS-TEMPO"


class _Estimulos:
    def __init__(self, pasta: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.arquivo = pasta / "estado" / estimulos.NOME_DOS_ESTIMULOS
        self.mono = 100.0
        monkeypatch.setattr(estimulos.REGISTRO, "relogio", lambda: HORA_DOS_ESTIMULOS)
        monkeypatch.setattr(estimulos.REGISTRO, "mono", lambda: self.mono)
        lc.reset_for_tests()
        lc.configure_logging(level="INFO", stream=io.StringIO())
        self.logger = lc.get_logger("t")

    def ligar(self) -> None:
        lc.guardar_o_registro_do_servico(self.arquivo.with_name(lc.NOME_DO_REGISTRO))

    def chegou(self, n: int, fio: str) -> None:
        self.logger.info("controller_connected", transport=fio, uniq=lc.mascarar_a_linha(ENDERECOS[n - 1]))

    def texto(self) -> str:
        assert estimulos.REGISTRO.arquivo.escoar(5.0)
        return self.arquivo.read_text(encoding="utf-8") if self.arquivo.exists() else ""

    def linhas(self) -> list[dict[str, Any]]:
        return [json.loads(x) for x in self.texto().splitlines()]

    def bordas(self) -> list[tuple[Any, ...]]:
        return [(x["estimulo"], x["em"], x["valores"]) for x in self.linhas()]


@pytest.fixture
def do_servico(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    registro = _Estimulos(tmp_path, monkeypatch)
    registro.ligar()
    yield registro
    lc.reset_for_tests()


def test_cada_controle_vira_estimulo_com_o_mesmo_lugar_e_sem_endereco(do_servico: _Estimulos) -> None:
    do_servico.logger.info("daemon_starting", poll_hz=60, paused=False)
    for n, fio in enumerate(("usb", "bt", "usb", "bt"), start=1):
        do_servico.chegou(n, fio)
    do_servico.logger.info("controller_disconnected", reason="alvo_sumiu", uniq=ENDERECOS[1].replace(":", ""))
    do_servico.chegou(2, "usb")
    do_servico.logger.info("troca_de_transporte_concluida", uniq=ENDERECOS[0].replace(":", ""), transporte="bt")
    do_servico.logger.info("controller_disconnected", reason="alvo_sumiu", uniq=ENDERECOS[2])
    do_servico.logger.info("controller_disconnected", reason="probe_offline")
    do_servico.logger.info("linha_de_fora_da_tabela", uniq=ENDERECOS[0], transporte="usb")

    cabo, radio = {"transporte": "cabo"}, {"transporte": "radio"}
    assert do_servico.bordas() == [
        ("servico.sobe", None, {}),
        ("controle.volta", 1, cabo), ("controle.volta", 2, radio),
        ("controle.volta", 3, cabo), ("controle.volta", 4, radio),
        ("controle.sai", 2, {}), ("controle.volta", 2, cabo), ("controle.volta", 1, radio),
        ("controle.sai", 3, {}),
        ("controle.sai", 1, {}), ("controle.sai", 2, {}), ("controle.sai", 4, {}),
    ]
    linhas = do_servico.linhas()
    assert list(linhas[1]) == ["v", "tipo", "n", "mono", "quando", "estimulo", "em", "jogador", "valores",
                               "origem", "evento"]
    assert [x["n"] for x in linhas] == list(range(1, 13))
    assert linhas[1]["evento"] == "controller_connected" and linhas[1]["origem"] == "fora"
    fio = estimulos.REGISTRO.arquivo._fio
    assert fio is not None and lifecycle.dono_do_fio(nome_do_fio.nome_curto(fio.name).decode()) is not None
    texto = do_servico.texto()
    assert "bb" not in texto and lc.mascarar_a_linha(texto) == texto
    assert do_servico.arquivo.stat().st_mode & 0o777 == 0o600


def test_o_quinto_controle_toma_o_lugar_de_quem_saiu_ha_mais_tempo(do_servico: _Estimulos) -> None:
    assert O_LUGAR_DE_QUEM_SAIU
    for n in range(1, 5):
        do_servico.chegou(n, "usb")
    quinto = "aa:bb:cc:12:34:05"
    do_servico.logger.info("controller_connected", transport="bt", uniq=quinto)
    do_servico.logger.info("controller_disconnected", uniq=quinto)
    do_servico.logger.info("controller_disconnected", uniq=ENDERECOS[2])
    do_servico.logger.info("controller_disconnected", uniq=ENDERECOS[0])
    do_servico.logger.info("controller_connected", transport="bt", uniq=quinto)
    do_servico.logger.info("controller_connected", transport="usb", uniq="None")
    do_servico.logger.info("controller_connected", transport="usb", uniq=ENDERECOS[2])
    sexto = "aa:bb:cc:00:00:06"
    do_servico.logger.info("controller_connected", transport="bt", uniq=sexto)
    do_servico.logger.info("controller_disconnected", uniq=ENDERECOS[1])
    do_servico.logger.info("controller_disconnected", uniq=sexto)
    do_servico.chegou(2, "usb")
    assert [em for _gesto, em, _v in do_servico.bordas()] == [
        1, 2, 3, 4, None, None, 3, 1, 3, None, 1, None, 2, None, 2]


def test_a_perda_sem_ninguem_visto_diz_que_nao_sabe_quem_saiu(do_servico: _Estimulos) -> None:
    do_servico.logger.info("controller_disconnected", reason="probe_offline")
    assert do_servico.bordas() == [("controle.sai", None, {})]


def test_o_evento_que_o_diario_corta_ainda_entra_no_registro(
    do_servico: _Estimulos, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(estimulos.ESTIMULOS_DO_EVENTO, "som_do_sistema_mudou", ("som.saida_some",))
    do_servico.logger.info("som_do_sistema_mudou", saida="alsa_output.usb-Sony-00", fonte="x")
    do_servico.logger.info("luz_do_mic_escrita", estimulo="som.saida_volta", tipo="hdmi", origem="servico",
                           nome="Zelda", jogador=2, modo="Zelda", transporte="alsa_output.usb-Sony-00")
    do_servico.logger.info("evento_novo", estimulo="Texto livre: Zelda")
    do_servico.logger.info("evento_novo", estimulo="som.saida_volta", tipo="aabbccddeeff")
    assert [(x["estimulo"], x["valores"], x["origem"], x["jogador"]) for x in do_servico.linhas()] == [
        ("som.saida_some", {}, "fora", None),
        ("som.saida_volta", {"tipo": "hdmi"}, "servico", 2),
        ("som.saida_volta", {}, "fora", None),
    ]


def test_o_resumo_do_agregado_nao_conta_o_estimulo_duas_vezes(do_servico: _Estimulos) -> None:
    lc._AGREGADO._escrever(_janela_com({"event": "daemon_starting"}))
    assert do_servico.linhas() == []


def _janela_com(evento: dict[str, Any]) -> lc._Janela:
    janela = lc._Janela(0.0, 60.0)
    janela.contagem, janela.recente = 3, evento
    return janela


def test_o_jogo_e_o_modo_viram_estimulo_so_quando_mudam_de_verdade(do_servico: _Estimulos) -> None:
    assert TODA_TROCA_DE_MODO
    for de, para in (("unknown", "daemon"), ("daemon", "game"), ("game", "unknown"), ("unknown", "game"),
                     ("game", "unknown"), ("unknown", "daemon"), ("daemon", "unknown")):
        do_servico.logger.info("game_signal_transition", de=de, para=para, evidencia="x", processo="Zelda.exe")
    assert do_servico.bordas() == [("jogo.abre", None, {}), ("jogo.fecha", None, {})]

    do_servico.logger.info("modo_unico_pedido", modo="xbox", porta="ipc")
    do_servico.logger.info("ponte_troca_pedida_por_gesto", de="xbox", para="dualsense")
    do_servico.logger.info("ponte_troca_pedida_por_gesto", de="dualsense", para="mouse_teclado")
    do_servico.logger.info("arranjo_do_desktop_aplicado", profile="Zelda", arranjo="navegacao", origin="manual")
    do_servico.logger.info("native_mode_changed", native=True, origin="profile")
    do_servico.logger.info("native_mode_changed", native=False, origin="manual")
    do_servico.logger.info("modo_unico_pedido", modo="Zelda", porta="ipc")
    assert [(x["estimulo"], x["valores"]["modo"], x["origem"]) for x in do_servico.linhas()[2:]] == [
        ("servico.modo", "xbox", "fora"), ("servico.modo", "dualsense", "fora"),
        ("servico.modo", "mouse_teclado", "fora"), ("servico.modo", "nativo", "servico"),
    ]
    assert "Zelda" not in do_servico.texto()


def test_o_teto_por_minuto_conta_o_que_passou(do_servico: _Estimulos) -> None:
    for _ in range(estimulos.TETO_POR_MINUTO + 5):
        do_servico.chegou(1, "usb")
    do_servico.logger.info("controller_disconnected", uniq=ENDERECOS[0])
    do_servico.mono += 60.0
    do_servico.chegou(1, "bt")
    do_servico.chegou(1, "bt")
    linhas = do_servico.linhas()
    assert len(linhas) == estimulos.TETO_POR_MINUTO + 3
    assert [x["n"] for x in linhas[-3:]] == [36, 37, 38], "o salto no número diz que linhas passaram"
    assert [x.get("passaram") for x in linhas[-3:]] == [None, 5, None]


def test_o_registro_de_estimulos_gira_no_teto_e_o_que_se_perde_nao_suja_o_arquivo(
    do_servico: _Estimulos, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(estimulos, "TETO_DOS_ESTIMULOS", 2048)
    estimulos.REGISTRO.arquivo._perdidas = 3
    do_servico.chegou(1, "usb")
    assert [x["n"] for x in do_servico.linhas()] == [1]
    for _ in range(40):
        do_servico.mono += 60.0
        do_servico.chegou(1, "usb")
        assert estimulos.REGISTRO.arquivo.escoar(5.0)
    geracoes = estimulos.geracoes_dos_estimulos(do_servico.arquivo)
    assert len(geracoes) == 2 and all(0 < g.stat().st_size <= 2048 for g in geracoes)
    assert sorted(p.name for p in do_servico.arquivo.parent.iterdir()) == sorted(
        [lc.NOME_DO_REGISTRO, *(g.name for g in geracoes)])
    numeros = [json.loads(x)["n"] for g in reversed(geracoes) for x in g.read_text().splitlines()]
    assert numeros == list(range(numeros[0], 42))


A_FOTO_DO_SOM = "D-2812-A-FOTO-DA-MESA-DIZ-O-SOM-POR-TIPO-E-O-PERFIL-POR-ROTULO"


def _visto() -> dict[str, Any]:
    return {
        "controles": [
            {"uniq": ENDERECOS[1].replace(":", ""), "transporte": "usb", "modelo": "edge", "jogador": 2},
            {"uniq": ENDERECOS[0], "transporte": "bt", "modelo": "Zelda", "jogador": "Zelda"},
            {"uniq": ENDERECOS[3], "transporte": "usb", "modelo": "dualsense", "jogador": 4}],
        "de_fora": 1, "modo": "xbox", "perfil": "Zelda", "saida": "hdmi", "fonte": ENDERECOS[0],
        "escolhas": ["usb", ENDERECOS[0], "hdmi"], "versao": "1.2.3",
    }


def test_a_foto_abre_a_partida_e_cada_giro_sem_endereco_nem_nome(
    do_servico: _Estimulos, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert A_FOTO_DO_SOM
    monkeypatch.setattr(estimulos, "TETO_DOS_ESTIMULOS", 2048)
    monkeypatch.setattr(estimulos.REGISTRO, "fotografo", _visto)
    do_servico.logger.info("game_signal_transition", de="unknown", para="game")
    do_servico.logger.info("daemon_starting")
    assert [x["tipo"] for x in do_servico.linhas()] == ["borda", "borda", "foto"]
    do_servico.logger.info("last_profile_restored", name="Zelda")
    assert [x["tipo"] for x in do_servico.linhas()] == ["borda", "borda", "foto", "foto"]
    do_servico.chegou(1, "usb")
    do_servico.logger.info("controller_connected", transport="unknown", uniq=ENDERECOS[1])
    do_servico.chegou(3, "bt")
    do_servico.logger.info("controller_disconnected", uniq=ENDERECOS[2])
    do_servico.logger.info("controller_connected", transport="unknown", uniq=None)
    for _ in range(30):
        do_servico.mono += 60.0
        do_servico.chegou(1, "usb")
        assert estimulos.REGISTRO.arquivo.escoar(5.0)
    for geracao in estimulos.geracoes_dos_estimulos(do_servico.arquivo):
        texto = geracao.read_text()
        foto, *bordas = [json.loads(x) for x in texto.splitlines()]
        assert len(texto) <= 2048 and {x["tipo"] for x in bordas} <= {"borda", "lugares"}
        assert {k: v for k, v in foto.items() if k not in ("n", "mono", "quando")} == {
            "v": 1, "tipo": "foto", "aparelhos": [
                {"em": 1, "transporte": "cabo", "modelo": "nao_lido", "jogador": None},
                {"em": 2, "transporte": "cabo", "modelo": "edge", "jogador": 2},
                {"em": None, "transporte": "nao_lido", "modelo": "nao_lido", "jogador": None}],
            "jogo": True, "de_fora": 1, "modo": "xbox", "perfil": "nao_lido",
            "som": {"saida": "hdmi", "fonte": "nao_lido", "escolhas": ["usb", "nao_lido", "hdmi"]},
            "versao": "1.2.3"}
        assert "Zelda" not in texto and lc.mascarar_a_linha(texto) == texto and "bb" not in texto


def test_a_partida_com_o_perfil_do_jogo_ja_posto_tambem_tira_a_foto(
    do_servico: _Estimulos, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(estimulos.REGISTRO, "fotografo", _visto)
    monkeypatch.setattr(connection, "logger", do_servico.logger)
    monkeypatch.setattr(connection, "_o_nome_que_o_boot_restaura", lambda _store, **_mais: "Freestyle")
    monkeypatch.setattr("hefesto_dualsense4unix.profiles.manager.o_freestyle_manda", lambda _store: False)
    asyncio.run(connection.restore_last_profile(
        SimpleNamespace(store=SimpleNamespace(active_profile="Zelda"), appid_em_cena=620)))
    assert [x["tipo"] for x in do_servico.linhas()] == ["foto"]


def test_a_foto_que_o_servico_nao_consegue_tirar_diz_que_nao_leu(
    do_servico: _Estimulos, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(estimulos.REGISTRO, "fotografo", lambda: {}["nada"])
    do_servico.logger.info("daemon_starting")
    foto = do_servico.linhas()[1]
    assert (foto["modo"], foto["perfil"], foto["versao"], foto["de_fora"]) == ("nao_lido",) * 4
    assert foto["som"] == {"saida": "nao_lido", "fonte": "nao_lido", "escolhas": "nao_lido"}


@pytest.mark.parametrize(("pad", "ligado", "nativo", "modo"), [
    (None, False, False, "mouse_teclado"), (None, True, False, "xbox"),
    (SimpleNamespace(flavor="dualsense"), True, False, "dualsense"), (None, True, True, "nativo")])
def test_o_servico_diz_a_foto_a_mesa_o_modo_e_as_escolhas_antigas_do_som(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pad: Any, ligado: bool, nativo: bool, modo: str
) -> None:
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    (tmp_path / "wireplumber").mkdir()
    (tmp_path / "wireplumber/default-nodes").write_text(
        "[default-nodes]\ndefault.configured.audio.sink=x\n" + "".join(
            f"default.configured.audio.sink.{n}={nome}\n" for n, nome in (
                (0, "alsa_output.pci-1.hdmi-stereo"), (10, "bluez_output.x"), (2, "alsa_output.usb-Sony-00"))))
    monkeypatch.setattr(retrato_do_som.RETRATO, "padrao", lambda _de: None)
    monkeypatch.setattr(retrato_do_som, "ler_do_servidor", lambda _argv: (
        "Default Sink: alsa_output.pci-1.pro-output-3\nDefault Source: alsa_input.usb-Sony-00.mono"))
    monkeypatch.setattr(retrato_do_som.RETRATO, "nos", lambda _tipo: (
        NoDeSom(1, "alsa_output.pci-1.pro-output-3", propriedades={"alsa.id": "HDMI 0"}),))
    monkeypatch.setattr(loader, "load_profile", lambda nome: Profile(name=nome, match=MatchAny()))
    escolhido = getattr(pad, "flavor", "xbox")
    servico = SimpleNamespace(
        controller=SimpleNamespace(describe_controllers=lambda: [
            {"connected": True, "uniq": "x", "transport": "bt", "edge": True}]),
        store=SimpleNamespace(active_profile="Zelda", native_mode_active=nativo), _gamepad_device=pad,
        config=SimpleNamespace(gamepad_emulation_enabled=ligado, gamepad_caminho=escolhido,
                               gamepad_flavor="dualsense", coop_enabled=False))
    visto = daemon_main.o_que_a_foto_ve(servico)
    assert visto.pop("versao")
    assert visto == {
        "controles": [{"uniq": "x", "transporte": "bt", "jogador": 1 if pad else None, "modelo": "edge"}],
        "modo": modo, "perfil": "geral", "saida": "hdmi", "fonte": "usb",
        "escolhas": ["hdmi", "usb", "bluetooth"]}


@pytest.mark.parametrize("instancia", ["daemon", "daemon-de-teste"])
def test_so_o_servico_de_producao_entrega_quem_tira_a_foto(
    monkeypatch: pytest.MonkeyPatch, instancia: str
) -> None:
    monkeypatch.setattr(estimulos.REGISTRO, "fotografo", None)
    monkeypatch.setattr("hefesto_dualsense4unix.utils.single_instance.acquire_or_takeover", lambda _nome: None)
    monkeypatch.setattr("hefesto_dualsense4unix.daemon.laco_do_servico.rodar_no_laco_do_servico",
                        lambda coro: coro.close())
    monkeypatch.setattr(vl, "vigiado", lambda coro: coro)
    monkeypatch.setattr(nome_do_fio, "instalar", lambda: None)
    monkeypatch.setattr(daemon_main, "ajustar_a_vez_do_gil", lambda: None)
    monkeypatch.setattr(daemon_main, "single_instance_name", lambda: instancia)
    monkeypatch.setattr(daemon_main, "guardar_o_registro_do_servico", lambda: None)
    monkeypatch.setattr(daemon_main, "build_controller", FakeController)
    assert daemon_main.run_daemon() == 0
    fotografo = estimulos.REGISTRO.fotografo
    assert (fotografo is not None) == (instancia == "daemon")
    if fotografo is not None:
        assert fotografo.func is daemon_main.o_que_a_foto_ve and fotografo.args[0].controller


O_PREPARO_DO_ROTEIRO = "D-2812-O-REPETIDOR-DESFAZ-A-MESA-ANTES-DE-O-SERVICO-SUBIR"


A_PARTIDA = datetime.fromisoformat("2026-12-28T10:00:00+05:30")


def _registro_de_mentira(arquivo: Path, *linhas: tuple[float, str, dict[str, Any]]) -> Path:
    arquivo.write_text("".join(json.dumps({
        "v": 1, "tipo": "foto" if gesto == "foto" else "borda", "n": n, "mono": s,
        "quando": _ate(s).isoformat(), "estimulo": gesto, "em": None,
        "valores": {}, "origem": "fora", "evento": "evento_da_borda", **mais}) + "\n"
        for n, (s, gesto, mais) in enumerate(linhas, 1)))
    return arquivo


def _ate(s: float) -> datetime:
    return A_PARTIDA + timedelta(seconds=s)


A_FOTO_DE_MENTIRA: dict[str, Any] = {
    "aparelhos": [{"em": 1, "transporte": "cabo", "modelo": "edge", "jogador": 1},
                  {"em": 3, "transporte": "radio", "modelo": "nao_lido", "jogador": 2},
                  {"em": None, "transporte": "nao_lido", "modelo": "nao_lido", "jogador": None}],
    "jogo": True, "modo": "xbox", "perfil": ENDERECOS[0], "de_fora": 1, "versao": "1.2.3",
    "som": {"saida": "hdmi", "fonte": "usb", "escolhas": "nao_lido"}}


def test_o_trecho_do_registro_vira_roteiro_sem_espera(tmp_path: Path) -> None:
    assert O_PREPARO_DO_ROTEIRO
    arquivo = _registro_de_mentira(
        tmp_path / estimulos.NOME_DOS_ESTIMULOS,
        (0, "foto", {"aparelhos": [], "modo": "dualsense"}),
        (1, "controle.volta", {"em": 4, "valores": {"transporte": "cabo"}}),
        (9, "controle.volta", {"n": 9, "em": 1, "valores": {"transporte": "radio"}}),
        (10, "foto", {**A_FOTO_DE_MENTIRA, "n": 10}),
        (10.5, "controle.sai", {"n": 8, "em": 3}),
        (12, "controle.volta", {"n": 11, "em": 2, "valores": {"transporte": "radio", "uniq": ENDERECOS[1]}}),
        (13, "servico.modo", {"n": 12, "origem": "servico", "valores": {"modo": "nativo"}}),
        (3612, "controle.volta", {"n": 13, "em": 1, "valores": {"transporte": "radio"}}),
        (3612, "controle.sai", {"n": 14, "passaram": 7}),
        (3614, "som.saida_some", {"n": 15, "em": "x", "valores": {"tipo": "hdmi"}}),
        (3700, "jogo.fecha", {"n": 16}))
    with arquivo.open("a") as aberto:
        aberto.write("{quebrada\n")
    diario = tmp_path / lc.NOME_DO_REGISTRO
    diario.write_text("2026-12-28T10:00:11: solta\n" + "".join(
        f"{_ate(s).replace(tzinfo=None).isoformat()} [info     ] {evento}\n" for s, evento in (
        (5, "antes"), (11, f"luz_apagou uniq={ENDERECOS[0]}"), (12, "controller_connected"),
        (13, "luz_apagou"), (14, "evento_da_borda"), (3650, "depois"), (3700, "daemon_starting"), (3701, "outra_vida"))))
    rascunho = repetidor.repetir(arquivo, _ate(3616), diario)
    assert rascunho.roteiro == {
        "mesa": [{"lugar": 1, "transporte": "cabo", "modelo": "edge"},
                 {"lugar": 2, "transporte": "radio"}, {"lugar": 3, "transporte": "radio"}],
        "roteiro": [
            {"faz": "controle.sai", "em": 2}, {"faz": "servico.sobe"},
            {"faz": "servico.modo", "valores": {"modo": "xbox"}}, {"faz": "jogo.abre"},
            {"faz": "tempo.passa", "por_s": 2.0, "valores": {"intervalo_s": 2.0}},
            {"faz": "controle.volta", "em": 2, "valores": {"transporte": "radio"}},
            {"faz": "tempo.passa", "por_s": 10.0, "valores": {"intervalo_s": 3600.0}},
            {"faz": "controle.sai", "em": 1},
            {"faz": "controle.volta", "em": 1, "valores": {"transporte": "radio"}},
            {"faz": "tempo.passa", "por_s": 2.0, "valores": {"intervalo_s": 2.0}},
            {"faz": "som.saida_some", "valores": {"tipo": "hdmi"}},
            {"faz": "tempo.passa", "por_s": 2.0, "valores": {"intervalo_s": 2.0}}]}
    (candidata,) = rascunho.candidatas
    assert candidata.endswith(" luz_apagou (2)") and datetime.fromisoformat(candidata.split()[0]) == _ate(11)
    assert rascunho.avisos == [
        "linhas do registro que não se leem: 1", "controle.sai sem lugar conhecido ficou de fora",
        "controle da foto sem lugar conhecido ficou de fora",
        *(f"o modelo do controle {n} não está no registro" for n in (2, 3)),
        "o roteiro não põe: jogador 1 no controle 1, 2 no controle 3, perfil não lido, saída hdmi, fonte usb, "
        "escolhas antigas de saída não lido, controles de outra marca 1, versão 1.2.3",
        "bordas de controle.sai que passaram do teto, fora do registro: 7"]
    dito = str(rascunho)
    assert lc.mascarar_a_linha(dito) == dito and "bb" not in dito.lower()


def test_sem_foto_o_trecho_comeca_na_subida_e_sem_as_duas_recusa(tmp_path: Path) -> None:
    arquivo = tmp_path / estimulos.NOME_DOS_ESTIMULOS
    with pytest.raises(repetidor.SemRoteiro, match="não tem a mesa"):
        repetidor.repetir(arquivo)
    _registro_de_mentira(arquivo.with_name(f"{arquivo.name}.1"),
                         (0, "foto", A_FOTO_DE_MENTIRA), (5, "servico.sobe", {}))
    _registro_de_mentira(arquivo, (6, "controle.sai", {"n": 6, "em": 2}), (6, "jogo.fecha", {"n": 7}))
    rascunho = repetidor.repetir(arquivo)
    assert rascunho.roteiro == {"mesa": [{"lugar": 2}], "roteiro": [
        {"faz": "servico.sobe"}, {"faz": "jogo.abre"},
        {"faz": "tempo.passa", "por_s": 1.0, "valores": {"intervalo_s": 1.0}},
        {"faz": "controle.sai", "em": 2}, {"faz": "jogo.fecha"}]}
    assert "o modo da partida não está no registro" in rascunho.avisos
    with pytest.raises(repetidor.SemRoteiro, match="não tem a mesa"):
        repetidor.repetir(arquivo, _ate(-1))
    _registro_de_mentira(arquivo, (6, "controle.voa", {"n": 6}))
    with pytest.raises(repetidor.SemRoteiro, match=r"controle\.voa"):
        repetidor.repetir(arquivo)
    _registro_de_mentira(arquivo, (6, "jogo.abre", {"v": 2}))
    with pytest.raises(repetidor.SemRoteiro, match="outra versão"):
        repetidor.repetir(arquivo)


def _o_trecho_dito(arquivo: Path) -> list[tuple[Any, ...]]:
    return [(a.que, a.valor, a.quem.numero, a.quem.fio)
            for a in ultimos_minutos.ler_o_trecho(arquivo).acontecimentos]


def test_quem_chega_ganha_numero_e_quem_sai_guarda_o_que_tinha(
    do_servico: _Estimulos, monkeypatch: pytest.MonkeyPatch
) -> None:
    na_mesa: dict[int, int | None] = {}
    monkeypatch.setattr(estimulos, "OLHADA_DOS_LUGARES_S", 0.01)
    monkeypatch.setattr(estimulos.REGISTRO, "fotografo", lambda: {"controles": [
        {"uniq": ENDERECOS[em - 1], "transporte": "bt", "modelo": "edge", "jogador": jogador}
        for em, jogador in na_mesa.items()], "perfil": "Zelda"})

    def lugares(vezes: int) -> list[Any]:
        ate = time.monotonic() + 5.0
        while time.monotonic() < ate:
            ditos = [x["aparelhos"] for x in do_servico.linhas() if x["tipo"] == "lugares"]
            if len(ditos) >= vezes:
                return [[(a["em"], a["jogador"]) for a in d] for d in ditos]
            time.sleep(0.01)
        return []

    do_servico.logger.info("daemon_starting")
    assert [x["tipo"] for x in do_servico.linhas()] == ["borda", "foto"]
    na_mesa.update({1: None, 2: None})
    do_servico.chegou(1, "bt")
    do_servico.chegou(2, "bt")
    time.sleep(0.1)
    assert [x["em"] for x in do_servico.linhas() if x["tipo"] == "lugares"] == []
    na_mesa.update({1: 2, 2: 1})
    assert lugares(1) == [[(1, 2), (2, 1)]]
    del na_mesa[1]
    do_servico.logger.info("controller_disconnected", uniq=ENDERECOS[0])
    assert lugares(2)[1:] == [[(2, 1)]]
    na_mesa[3] = None
    do_servico.chegou(3, "usb")
    do_servico.mono += estimulos.ESPERA_DOS_LUGARES_S
    assert lugares(3)[2:] == [[(2, 1), (3, None)]]
    assert _o_trecho_dito(do_servico.arquivo)[0] == ("chegou", "", None, "cabo")
    na_mesa[3] = 3
    assert lugares(4)[3:] == [[(2, 1), (3, 3)]], "o número que demora chega depois"
    assert _o_trecho_dito(do_servico.arquivo) == [
        ("chegou", "", 3, "cabo"), ("saiu", "", 2, "radio"),
        ("chegou", "", 1, "radio"), ("chegou", "", 2, "radio")]
    roteiro = repetidor.repetir(do_servico.arquivo).roteiro["roteiro"]
    feitos = [(x["faz"], x["em"]) for x in roteiro[roteiro.index({"faz": "servico.sobe"}):] if "em" in x]
    assert feitos == [("controle.volta", 1), ("controle.volta", 2), ("controle.sai", 1), ("controle.volta", 3)]
    texto = do_servico.texto()
    assert "Zelda" not in texto and lc.mascarar_a_linha(texto) == texto and "bb" not in texto


def _aparelhos(*quais: tuple[int, str, int]) -> dict[str, Any]:
    return {"aparelhos": [{"em": em, "transporte": fio, "modelo": "dualsense", "jogador": n} for em, fio, n in quais]}


def test_os_ultimos_minutos_sao_o_trecho_que_o_repetidor_leva(tmp_path: Path) -> None:
    arquivo = tmp_path / estimulos.NOME_DOS_ESTIMULOS
    assert ultimos_minutos.NOME_DO_ARQUIVO == estimulos.NOME_DOS_ESTIMULOS
    assert ultimos_minutos.geracoes(arquivo) == estimulos.geracoes_dos_estimulos(arquivo)
    assert ultimos_minutos.FORMATO == estimulos.VERSAO_DO_FORMATO
    assert ultimos_minutos.trecho_em_dia(arquivo) == ultimos_minutos.Trecho()
    cabo, radio = {"valores": {"transporte": "cabo"}}, {"valores": {"transporte": "radio"}}
    _registro_de_mentira(arquivo.with_name(f"{arquivo.name}.1"), (0, "jogo.abre", {}),
                         (1, "foto", _aparelhos((1, "cabo", 1), (4, "radio", 4))), (2, "controle.sai", {"em": 4}))
    _registro_de_mentira(
        arquivo, (3, "lugares", {"n": 4, "tipo": "lugares", **_aparelhos((1, "cabo", 1))}),
        (4, "servico.modo", {"n": 5, "valores": {"modo": "xbox"}}), (5, "servico.modo", {"n": 6, "origem": "servico"}),
        (6, "controle.volta", {"n": 7, "em": 1, **radio}),
        (8, "lugares", {"n": 9, "tipo": "lugares", **_aparelhos((1, "radio", 1), (4, "cabo", 3))}),
        (7, "controle.volta", {"n": 8, "em": 4, **cabo}), (9, "controle.volta", {"n": 10}),
        (9, "controle.sai", {"n": 11, "em": 1}))
    with arquivo.open("a") as aberto:
        aberto.write('{"v": 1, "tipo": "bor')
    assert _o_trecho_dito(arquivo) == [
        ("saiu", "", 1, "radio"), ("voltou", "", 3, "cabo"), ("trocou", "", 1, "radio"),
        ("servico.modo", "xbox", None, ""), ("saiu", "", 4, "radio")]
    trecho = ultimos_minutos.trecho_em_dia(arquivo)
    assert [a.quem.numero for a in trecho.ausentes] == [1] and trecho.acontecimentos[-1].quando == _ate(2)
    assert ultimos_minutos.trecho_em_dia(arquivo) is trecho
    with arquivo.open("a") as aberto:
        aberto.write("\n")
    _registro_de_mentira(arquivo, (20, "servico.sobe", {}))
    assert ultimos_minutos.trecho_em_dia(arquivo) == ultimos_minutos.Trecho()


A_SEGUNDA_FOTO = "D-2812-A-FOTO-DA-MESA-SE-REPETE-QUANDO-O-PERFIL-DA-PARTIDA-SE-RESOLVE"


def test_a_tabela_dos_estimulos_tem_todo_gesto_que_o_servico_dita() -> None:
    pacote = Path(estimulos.__file__).parents[1]
    ditados = {gesto for fonte in pacote.rglob("*.py")
               for gesto in re.findall(r"estimulo=\"([^\"]+)\"", fonte.read_text())}
    assert ditados and ditados <= estimulos.ESTIMULOS
    da_partida = "".join((pacote / "daemon" / x).read_text() for x in ("lifecycle.py", "connection.py"))
    assert [x for x in estimulos.PEDEM_A_FOTO if f'"{x}"' not in da_partida] == [], A_SEGUNDA_FOTO


def test_a_linha_de_oito_dias_sai_na_partida_e_a_de_seis_fica(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert VIVE_SETE_DIAS
    registro = _Estimulos(tmp_path, monkeypatch)
    registro.arquivo.parent.mkdir(parents=True)

    def de(dias: float) -> str:
        quando = datetime.fromtimestamp(HORA_DOS_ESTIMULOS - dias * 86400).astimezone()
        return json.dumps({"n": dias, "quando": quando.isoformat(timespec="milliseconds")}) + "\n"

    anterior = estimulos.geracoes_dos_estimulos(registro.arquivo)[1]
    anterior.write_text(de(9) + de(8))
    registro.arquivo.write_text(de(8) + "linha quebrada\n[]\n" + de(6) + '{"n": 1, "qua')
    try:
        registro.ligar()
        registro.logger.info("daemon_starting")
        assert [x["n"] for x in registro.linhas()] == [6, 1]
        assert not anterior.exists()
    finally:
        lc.reset_for_tests()


def test_quem_nao_e_o_servico_nao_guarda_estimulo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    registro = _Estimulos(tmp_path, monkeypatch)
    registro.logger.info("daemon_starting")
    assert estimulos.REGISTRO.arquivo._linhas == type(estimulos.REGISTRO.arquivo._linhas)()
    assert not registro.arquivo.parent.exists() and lc._ESTIMULOS is None
    lc.reset_for_tests()


def test_o_estimulo_escrito_sob_trava_nao_espera_o_disco(
    do_servico: _Estimulos, monkeypatch: pytest.MonkeyPatch
) -> None:
    solto, escreveram, real = threading.Event(), [], os.write

    def preso(fd: int, dados: Any) -> int:
        if fd == estimulos.REGISTRO.arquivo._arquivo:
            escreveram.append(threading.get_ident())
            solto.wait(10.0)
        return real(fd, dados)

    monkeypatch.setattr(lc.os, "write", preso)
    comeco = time.monotonic()
    for n in range(1, 5):
        do_servico.chegou(n, "bt")
    gasto = time.monotonic() - comeco
    solto.set()
    assert len(do_servico.linhas()) == 4 and gasto < 5.0
    assert escreveram and threading.get_ident() not in escreveram


def test_so_o_servico_carrega_o_registro_de_estimulos() -> None:
    prova = ("import sys; from hefesto_dualsense4unix.utils import logging_config as lc;"
             "lc.get_logger('t').info('daemon_starting');"
             "print('CARREGOU', 'hefesto_dualsense4unix.utils.estimulos' in sys.modules)")
    dito = subprocess.run([sys.executable, "-c", prova], capture_output=True, text=True, timeout=60, check=True)
    assert "CARREGOU False" in dito.stdout


@pytest.mark.parametrize("formato", ["console", "json"])
def test_o_diario_lido_da_os_campos_e_conta_pelas_vezes(tmp_path: Path, formato: str) -> None:
    arquivo = tmp_path / lc.NOME_DO_REGISTRO
    lc.reset_for_tests()
    lc.configure_logging(level="INFO", fmt=formato, stream=io.StringIO())
    lc.guardar_o_registro_do_servico(arquivo)
    try:
        logger = lc.get_logger("t")
        logger.info("daemon_starting", poll_hz=30)
        logger.info("daemon_starting", poll_hz=60)
        logger.warning("evento_novo", uniq="1" * 12, relatorio="0x36", path=b"/dev/x", par=("a b=2", 1.5),
                       dica="o 'ar' [x", objeto=SimpleNamespace(a=1, b=2), nada=None, ligado=True)
        lc._AGREGADO._escrever(_janela_com({"event": "trabalho_lento", "trabalho": "x("}))
        logging.getLogger("t").warning("canal_do_mic_rotulo_envelheceu")
        assert lc._REGISTRO.escoar(5.0)
    finally:
        lc.reset_for_tests()

    vida = leitura.ler_o_diario(arquivo)
    assert all(datetime.fromisoformat(x.quando) for x in vida)
    assert [(x.nivel, x.evento, x.campos, x.vezes) for x in vida] == [
        ("info", "daemon_starting", {"poll_hz": 60}, 1),
        ("warning", "evento_novo", {
            "uniq": lc.mascarar_a_linha("1" * 12), "relatorio": "0x36", "path": "b'/dev/x'",
            "par": ["a b=2", 1.5], "dica": "o 'ar' [x", "objeto": "namespace(a=1, b=2)", "nada": None,
            "ligado": True}, 1),
        ("info", "trabalho_lento", {"trabalho": "x(", "vezes": 3, "janela_s": 60.0}, 3),
        (None, "canal_do_mic_rotulo_envelheceu", {}, 1),
    ]


A_SUBIDA_NAS_GERACOES = "D-2812-O-LEITOR-DO-DIARIO-PROCURA-A-ULTIMA-SUBIDA-NAS-GERACOES"


def test_o_diario_lido_e_so_o_da_ultima_vida_do_servico(tmp_path: Path) -> None:
    assert A_SUBIDA_NAS_GERACOES
    arquivo = tmp_path / lc.NOME_DO_REGISTRO
    with pytest.raises(FileNotFoundError):
        leitura.ler_o_diario(arquivo)

    def gravar(caminho: Path, *eventos: str) -> None:
        caminho.write_text("".join(f"2026-12-28T10:00:00 [info     ] {e}\n" for e in eventos))

    def lidos() -> list[str]:
        return [x.evento for x in leitura.ler_o_diario(arquivo)]

    gravar(arquivo, "c", "d de=daemon_starting\n  File daemon_starting")
    assert lidos() == ["c", "d"], "sem a subida guardada, tudo é da vida que segue"
    gravar(arquivo.with_name(f"{arquivo.name}.1"), "daemon_starting", "a", "daemon_starting", "b")
    assert lidos() == ["daemon_starting", "b", "c", "d"], "a subida ficou na geração de antes"
    gravar(arquivo, "c", "daemon_starting", "d", "daemon_starting", "e")
    assert lidos() == ["daemon_starting", "e"]
    arquivo.write_text(arquivo.read_text().replace("\n2026", "\n\x00\x002026"))
    assert lidos() == ["daemon_starting", "e"], "a queda de energia deixa zeros colados na linha de depois"
