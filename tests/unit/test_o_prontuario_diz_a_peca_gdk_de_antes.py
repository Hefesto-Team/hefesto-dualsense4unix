"""A `xgameruntime.dll` de antes mantém a receita do jogo GDK e o doctor diz que é a de antes.

D-2811-A-PECA-GDK-DE-ANTES-MANTEM-A-RECEITA: o pino guarda em `sha256_anteriores` os sha da
`xgameruntime.dll` que a casa já pinou e que ainda servem, com a regra de
`gameinput_sha256_anteriores`. A DLL de antes, posta por um install, não vira «falta a peça» (o
prontuário e a receita seguem com a DLL até o install pôr a do pino) e o doctor diz numa linha
que o install põe a nova. A DLL estranha ou ausente tira a receita, como antes. A receita é do
processo do jogo, igual para os quatro jogadores, cabo e rádio; a tela não ganha nada.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import receitas_de_ambiente as rda
from tests.unit.test_o_jogo_gdk_vibra_pelo_gameinput import _TRIO, _jogo, _por

_PINO_DA_CASA = Path(__file__).resolve().parents[2] / "assets" / "gdk-runtime" / "pino.txt"
_XGR_NOVA = b"MZ a xgameruntime de mentira do pino"
_XGR_ANTES = b"MZ a xgameruntime de mentira de antes"
_GI_NOVO = b"MZ o gameinput de mentira do pino"
_GI_ANTES = b"MZ o gameinput de mentira de antes"
_LINHA_DE_ANTES = "a peça GDK do Hefesto é a de antes"


def _sha(conteudo: bytes) -> str:
    return hashlib.sha256(conteudo).hexdigest()


@pytest.fixture
def lar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Biblioteca Steam num HOME de mentira, o GameInput do pino no lugar e um pino de mentira que
    pina a xgameruntime nova e aceita a de antes."""
    casa = tmp_path / "casa"
    biblioteca = casa / ".local" / "share" / "Steam"
    (biblioteca / "steamapps").mkdir(parents=True)
    assert not str(casa).startswith("/home/"), "o lar de mentira caiu numa casa de verdade"
    monkeypatch.setenv("HOME", str(casa))
    pino = tmp_path / "pino.txt"
    pino.write_text(
        f"sha256={_sha(_XGR_NOVA)}\n"
        f"sha256_anteriores={'0' * 64} {_sha(_XGR_ANTES)}\n"
        f"gameinput_sha256={_sha(_GI_NOVO)}\n"
        f"gameinput_sha256_anteriores={_sha(_GI_ANTES)}\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(rda, "PINO_DA_PECA", pino)
    _por(casa, "nativa/gameinput.dll", _GI_NOVO)
    return biblioteca


def _casa(biblioteca: Path) -> Path:
    return biblioteca.parents[2]


def _avisos_de_antes(casa: Path) -> list[str]:
    return [t for _tag, t in rda.linhas_do_doctor(home=casa) if t.startswith(_LINHA_DE_ANTES)]


def test_a_peca_do_pino_leva_a_receita_e_o_doctor_nao_diz_de_antes(lar: Path) -> None:
    _por(_casa(lar), "x86_64-windows/xgameruntime.dll", _XGR_NOVA)
    raiz = _jogo(lar, "730001")
    assert rda.ambiente_do_jogo(raiz) == _TRIO
    assert rda.peca_do_hefesto_instalada() and not rda.peca_do_hefesto_de_antes()
    assert _avisos_de_antes(_casa(lar)) == []


def test_a_peca_de_antes_mantem_a_receita_e_nao_vira_falta(lar: Path) -> None:
    """D-2811-A-PECA-GDK-DE-ANTES-MANTEM-A-RECEITA:
    A DLL de antes segue com a receita e o prontuário (`pecas_que_faltam`) não a dá por falta."""
    _por(_casa(lar), "x86_64-windows/xgameruntime.dll", _XGR_ANTES)
    raiz = _jogo(lar, "730002")
    assert rda.ambiente_do_jogo(raiz) == _TRIO, "a DLL de antes tira o jogo GDK da receita"
    assert rda.pecas_que_faltam(raiz) == ()
    assert rda.peca_do_hefesto_de_antes() and not rda.peca_do_hefesto_instalada()


@pytest.mark.parametrize("como", ["ausente", "estranha", "pino-sem-a-lista"])
def test_a_peca_estranha_ou_ausente_tira_a_receita_e_vira_falta(lar: Path, como: str) -> None:
    dll = rda.pasta_da_peca(_casa(lar)) / "x86_64-windows" / "xgameruntime.dll"
    if como == "estranha":
        _por(_casa(lar), "x86_64-windows/xgameruntime.dll", b"MZ uma xgameruntime de outra origem")
    elif como == "pino-sem-a-lista":
        _por(_casa(lar), "x86_64-windows/xgameruntime.dll", _XGR_ANTES)
        rda.PINO_DA_PECA.write_text(f"sha256={_sha(_XGR_NOVA)}\n", encoding="utf-8")
    assert como != "ausente" or not dll.exists()
    raiz = _jogo(lar, "730003")
    assert rda.ambiente_do_jogo(raiz) == {}
    assert rda.pecas_que_faltam(raiz) == (rda.NOME_DA_PECA_DO_HEFESTO,)
    assert not rda.peca_do_hefesto_de_antes()
    assert _avisos_de_antes(_casa(lar)) == []


def test_o_doctor_diz_que_a_peca_e_a_de_antes_e_nomeia_a_dll(lar: Path) -> None:
    _por(_casa(lar), "x86_64-windows/xgameruntime.dll", _XGR_ANTES)
    linhas = rda.linhas_do_doctor(home=_casa(lar))
    achadas = [(tag, t) for tag, t in linhas if t.startswith(_LINHA_DE_ANTES)]
    assert len(achadas) == 1, linhas
    tag, texto = achadas[0]
    assert tag == "[INFO]", "peça de antes que funciona não é aviso nem falha"
    assert "xgameruntime.dll" in texto and "gameinput.dll" not in texto
    assert texto.endswith("o install põe a nova")


def test_o_doctor_diz_de_antes_tambem_para_o_gameinput_de_antes(lar: Path) -> None:
    _por(_casa(lar), "x86_64-windows/xgameruntime.dll", _XGR_NOVA)
    _por(_casa(lar), "nativa/gameinput.dll", _GI_ANTES)
    texto = _avisos_de_antes(_casa(lar))
    assert len(texto) == 1 and "gameinput.dll" in texto[0] and "xgameruntime.dll" not in texto[0]


def test_as_duas_de_antes_saem_numa_linha_so(lar: Path) -> None:
    _por(_casa(lar), "x86_64-windows/xgameruntime.dll", _XGR_ANTES)
    _por(_casa(lar), "nativa/gameinput.dll", _GI_ANTES)
    texto = _avisos_de_antes(_casa(lar))
    assert len(texto) == 1 and "xgameruntime.dll, gameinput.dll" in texto[0]


def test_a_lista_de_antes_da_peca_no_pino_da_casa_e_bem_formada() -> None:
    """A chave existe, cada sha tem 64 dígitos hex e nenhum é o de hoje."""
    linhas = dict(
        ln.split("=", 1) for ln in _PINO_DA_CASA.read_text(encoding="utf-8").splitlines()
        if ln and not ln.startswith("#") and "=" in ln
    )
    assert "sha256_anteriores" in linhas, "o pino perdeu a lista das xgameruntime de antes"
    anteriores = linhas["sha256_anteriores"].split()
    assert rda._shas_anteriores_do_pino(_PINO_DA_CASA, "sha256") == set(anteriores)
    assert linhas["sha256"] not in anteriores
