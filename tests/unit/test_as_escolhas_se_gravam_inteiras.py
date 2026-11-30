"""As escolhas desligadas se gravam inteiras e a chave da marca tem um vencedor só.

A-ESCOLHA-DESLIGADA-SE-GRAVA-INTEIRA-E-NUNCA-VOLTA-LIGADA-01, sobre a
D-1911-O-ESTADO-SE-GRAVA-INTEIRO: o interruptor do guarda do jogo novo, o autostart da bandeja,
a ficha do portal, o aviso do kernel e a chave da marca passam por `escrever_inteiro` (ou pela
criação exclusiva). Mordida: o `write_text` de volta em cada escritor reprova o caso do escritor; o
`os.link` trocado por escrita direta em `_criar_a_chave_sem_vencedor` reprova os casos 5 e 6.
"""
from __future__ import annotations

import errno
import os
import secrets
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.app.actions import atos_da_bandeja as bandeja
from hefesto_dualsense4unix.integrations import curas_da_casa as curas
from hefesto_dualsense4unix.integrations import dualsense_bt_audio as bt
from hefesto_dualsense4unix.integrations import tela_do_jogo
from hefesto_dualsense4unix.integrations import vigia_do_jogo_novo as vigia
from hefesto_dualsense4unix.utils import escrita_inteira


@pytest.fixture
def disco_cheio(monkeypatch: pytest.MonkeyPatch) -> None:
    """O `os` do dono da escrita grava dois bytes do temporário e falha com ENOSPC."""
    real = os

    def escreve_a_metade(fd: int, dados: Any) -> int:
        real.write(fd, bytes(dados)[:2])
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(
        escrita_inteira, "os", SimpleNamespace(**{**vars(real), "write": escreve_a_metade})
    )


def _a_pasta_so_tem(pasta: Path, *nomes: str) -> None:
    assert sorted(p.name for p in pasta.iterdir()) == sorted(nomes), "sobrou temporário"


def test_caso_1_o_interruptor_desligado_fica_desligado_sem_espaco_em_disco(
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


def test_caso_1b_o_interruptor_grava_inteiro_quando_ha_espaco(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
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
    """O autostart num lar de mentira, sem subir nem fechar bandeja nenhuma."""
    alvo = tmp_path / "autostart" / "hefesto-dualsense4unix-tray.desktop"
    alvo.parent.mkdir()
    monkeypatch.setattr(bandeja, "caminho_do_autostart", lambda: alvo)
    monkeypatch.setattr(bandeja, "garantir_a_bandeja", lambda *_a, **_k: False)
    monkeypatch.setattr(bandeja, "bandejas_da_sessao", lambda: [])
    monkeypatch.setattr(bandeja, "fechar_as_bandejas", lambda *_a, **_k: [])
    monkeypatch.setattr(bandeja, "_o_autostart_de_fabrica", lambda: AUTOSTART_DE_FABRICA)
    return alvo


def test_caso_2_o_autostart_desligado_fica_igual_sem_espaco_em_disco(
    autostart: Path, disco_cheio: None
) -> None:
    autostart.write_text(AUTOSTART_DESLIGADO, encoding="utf-8")
    antes = autostart.read_bytes()
    with pytest.raises(OSError):
        bandeja.escolher_a_bandeja(True)
    assert autostart.read_bytes() == antes
    assert bandeja.bandeja_ligada() is False
    _a_pasta_so_tem(autostart.parent, autostart.name)


@pytest.mark.parametrize("cortado", ["", "X-GNOME-Autostart-enabled=true\n", "[Desktop Entry]\n"])
def test_caso_3_o_autostart_cortado_no_disco_renasce_inteiro_ao_ligar(
    autostart: Path, cortado: str
) -> None:
    autostart.write_text(cortado, encoding="utf-8")
    bandeja.escolher_a_bandeja(True)
    texto = autostart.read_text(encoding="utf-8")
    assert "[Desktop Entry]" in texto
    assert "Exec=/opt/hefesto/run.sh --tray" in texto.splitlines()
    assert "X-GNOME-Autostart-enabled=true" in texto.splitlines()
    assert "Hidden=false" in texto.splitlines()
    assert bandeja.bandeja_ligada() is True


def test_caso_3b_o_autostart_cortado_desligado_tambem_renasce_inteiro(autostart: Path) -> None:
    autostart.write_text("", encoding="utf-8")
    bandeja.escolher_a_bandeja(False)
    linhas = autostart.read_text(encoding="utf-8").splitlines()
    assert "Exec=/opt/hefesto/run.sh --tray" in linhas
    assert "X-GNOME-Autostart-enabled=false" in linhas and "Hidden=true" in linhas
    assert bandeja.bandeja_ligada() is False


def test_caso_3c_o_autostart_inteiro_nao_troca_o_que_quem_usa_escreveu(autostart: Path) -> None:
    proprio = "[Desktop Entry]\nExec=/meu/caminho --tray\nName=Meu\n"
    autostart.write_text(proprio, encoding="utf-8")
    bandeja.escolher_a_bandeja(False)
    linhas = autostart.read_text(encoding="utf-8").splitlines()
    assert "Exec=/meu/caminho --tray" in linhas and "Name=Meu" in linhas
    assert "Exec=/opt/hefesto/run.sh --tray" not in linhas


def test_caso_4_a_ficha_do_portal_e_o_aviso_do_kernel_ficam_os_de_antes(
    tmp_path: Path, disco_cheio: None
) -> None:
    guarda = tmp_path / "portal" / "ficha"
    guarda.parent.mkdir()
    guarda.write_text("ficha-de-antes", encoding="utf-8")
    fonte = tela_do_jogo.FonteDoPortal(guarda)
    fonte._guardar("ficha-nova")
    assert guarda.read_text(encoding="utf-8") == "ficha-de-antes"
    _a_pasta_so_tem(guarda.parent, "ficha")

    estado = tmp_path / "estado" / curas.ARQUIVO_DO_AVISO
    estado.parent.mkdir()
    estado.write_text('{"kernel": "6.1.0", "frase": "de antes"}', encoding="utf-8")
    caiu = curas.Cura("x", "x", curas.CAIU, "a cura caiu", "rode o instalador")
    maquina = curas.Maquina(kernel="7.0.0", comando=lambda _a: None)
    feito = curas.avisar_uma_vez_por_kernel(
        [caiu], maquina=maquina, estado=estado, notificar=lambda _t, _c: True
    )
    assert feito is True
    assert estado.read_text(encoding="utf-8") == '{"kernel": "6.1.0", "frase": "de antes"}'
    _a_pasta_so_tem(estado.parent, estado.name)


def test_caso_4b_a_ficha_e_o_aviso_gravam_inteiros_quando_ha_espaco(tmp_path: Path) -> None:
    guarda = tmp_path / "portal" / "ficha"
    tela_do_jogo.FonteDoPortal(guarda)._guardar("ficha-nova")
    assert guarda.read_text(encoding="utf-8") == "ficha-nova"
    estado = tmp_path / "estado" / curas.ARQUIVO_DO_AVISO
    caiu = curas.Cura("x", "x", curas.CAIU, "a cura caiu", "rode o instalador")
    maquina = curas.Maquina(kernel="7.0.0", comando=lambda _a: None)
    assert curas.avisar_uma_vez_por_kernel(
        [caiu], maquina=maquina, estado=estado, notificar=lambda _t, _c: True
    ) is True
    assert '"kernel": "7.0.0"' in estado.read_text(encoding="utf-8")
    assert curas.avisar_uma_vez_por_kernel(
        [caiu], maquina=maquina, estado=estado, notificar=lambda _t, _c: True
    ) is None


@pytest.fixture
def estado_de_mentira(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    from hefesto_dualsense4unix.utils import xdg_paths

    estado = tmp_path / "estado"
    estado.mkdir()
    monkeypatch.setattr(xdg_paths, "state_dir", lambda ensure=False: estado)
    return estado / bt._NOME_DA_CHAVE_GUARDADA


def test_caso_5_quem_perde_a_corrida_da_chave_fica_com_a_do_vencedor(
    monkeypatch: pytest.MonkeyPatch, estado_de_mentira: Path
) -> None:
    """O vencedor cria o arquivo depois da leitura vazia e antes da criação deste processo."""
    vencedora = bytes(range(32))
    real = secrets.token_bytes

    def sorteia_com_o_vencedor_no_meio(n: int = 32) -> bytes:
        estado_de_mentira.write_text(vencedora.hex() + "\n", encoding="ascii")
        estado_de_mentira.chmod(0o600)
        return real(n)

    monkeypatch.setattr(secrets, "token_bytes", sorteia_com_o_vencedor_no_meio)
    assert bt._chave_guardada() == vencedora, "o perdedor ficou com a chave própria"
    assert estado_de_mentira.read_text(encoding="ascii") == vencedora.hex() + "\n"
    _a_pasta_so_tem(estado_de_mentira.parent, estado_de_mentira.name)


def test_caso_6_dois_fios_sem_machine_id_leem_a_mesma_chave_e_o_arquivo_nasce_0600(
    monkeypatch: pytest.MonkeyPatch, estado_de_mentira: Path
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
    assert bytes.fromhex(estado_de_mentira.read_text(encoding="ascii").strip()) == lidas[0]
    assert estado_de_mentira.stat().st_mode & 0o777 == 0o600
    _a_pasta_so_tem(estado_de_mentira.parent, estado_de_mentira.name)


@pytest.mark.parametrize("texto_do_arquivo", ["", "metade-da-chave\n", "ab\n"])
def test_caso_7_a_chave_ilegivel_vai_para_o_lado_e_a_nova_fica_guardada(
    estado_de_mentira: Path, texto_do_arquivo: str
) -> None:
    estado_de_mentira.write_text(texto_do_arquivo, encoding="ascii")
    chave = bt._chave_guardada()
    assert len(chave) == 32
    assert bt._chave_guardada() == chave, "a chave mudou na segunda leitura"
    assert bytes.fromhex(estado_de_mentira.read_text(encoding="ascii").strip()) == chave
    assert estado_de_mentira.stat().st_mode & 0o777 == 0o600
    do_lado = [p for p in estado_de_mentira.parent.iterdir() if ".ilegivel." in p.name]
    assert len(do_lado) == 1 and do_lado[0].read_text(encoding="ascii") == texto_do_arquivo


def test_caso_7b_sem_disco_a_chave_fica_so_na_memoria(
    monkeypatch: pytest.MonkeyPatch, estado_de_mentira: Path
) -> None:
    def sem_espaco(*_a: Any, **_k: Any) -> Any:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(tempfile, "mkstemp", sem_espaco)
    chave = bt._chave_guardada()
    assert len(chave) == 32
    assert not estado_de_mentira.exists()
