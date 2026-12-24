from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import threading
from pathlib import Path
from types import ModuleType

import pytest

from hefesto_dualsense4unix.core.backend_pydualsense import PyDualSenseController
from hefesto_dualsense4unix.core.faixa_sintetica import (
    FAIXAS_SINTETICAS,
    e_endereco_sintetico,
)
from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
from hefesto_dualsense4unix.daemon.subsystems.identity import (
    KIND_DUALSENSE,
    ORDER_FIELD,
    merged_order_payload,
    order_entries,
)
from tests.unit.apoio_docs_mac_anonimato import _OUIS_COLADOS

RAIZ = Path(__file__).resolve().parents[2]
REAL = "02001a0000"
JOGADORES = (1, 2, 3, 4)
TRANSPORTES = ("usb", "bt", "misturada")

MESA = (
    (f"{REAL}01", 0, 2),
    (f"{REAL}02", 1, 1),
    (f"{REAL}03", 2, 3),
    (f"{REAL}04", 3, 4),
)

FILA_PODRE = {
    "version": 3,
    ORDER_FIELD: [
        {"addr": f"{REAL}01", "kind": KIND_DUALSENSE, "rank": 1},
        {"addr": f"{REAL}02", "kind": KIND_DUALSENSE, "rank": 2},
        {"addr": f"{REAL}03", "kind": KIND_DUALSENSE, "rank": 3},
        {"addr": "aabbcc000001", "kind": KIND_DUALSENSE, "rank": 4},
        {"addr": "aabbcc000002", "kind": KIND_DUALSENSE, "rank": 5},
        {"addr": "aabbcc000003", "kind": KIND_DUALSENSE, "rank": 6},
        {"addr": "aabbcc000004", "kind": KIND_DUALSENSE, "rank": 7},
        {"addr": f"{REAL}04", "kind": KIND_DUALSENSE, "rank": 8},
    ],
}


def _portao() -> ModuleType:
    molde = importlib.util.spec_from_file_location("check_faixa_sintetica", RAIZ / "scripts" / "check_faixa_sintetica.py")
    modulo = importlib.util.module_from_spec(molde)
    molde.loader.exec_module(modulo)
    return modulo


@pytest.fixture
def limpar():
    return _portao().limpar


def _transporte(transporte: str, indice: int) -> str:
    if transporte == "misturada":
        return ("usb", "bt")[indice % 2]
    return transporte


class _Mesa:
    def __init__(self, transporte: str) -> None:
        self.transporte = transporte
        self.alvo: int | None = None

    def describe_controllers(self) -> list[dict[str, object]]:
        return [
            {"index": i, "uniq": u, "connected": True, "transport": _transporte(self.transporte, i)}
            for u, i, _ in MESA
        ]

    def set_output_target(self, index: int | None) -> int | None:
        self.alvo = index
        return index


class _Fila:
    def slot_for(self, uniq: str, *, assign: bool = True) -> int | None:
        return next((slot for u, _, slot in MESA if u == uniq), None)


class _Daemon:
    identity_registry = _Fila()


class _Handlers(IpcHandlersMixin):
    def __init__(self, transporte: str) -> None:
        self.controller = _Mesa(transporte)
        self.daemon = _Daemon()


@pytest.fixture(params=TRANSPORTES)
def handlers(request) -> _Handlers:
    return _Handlers(request.param)


class _BackendDeMentira:
    def __init__(self) -> None:
        self._io_lock = threading.Lock()
        self._handles = {"k1": "handle-do-1", "k2": "handle-do-2"}
        self._primary_key = "k1"
        self._output_target_key: str | None = None
        self._handle_for = PyDualSenseController._handle_for.__get__(self)

    def _key_to_uniq(self, key: str) -> str:
        return {"k1": f"{REAL}01", "k2": f"{REAL}02"}[key]


def test_o_dono_conhece_as_faixas_locais_nas_duas_grafias() -> None:
    assert FAIXAS_SINTETICAS == ("aabbcc", "02fe00", "e8473a")
    for faixa in ("aabbcc", "02fe00"):
        colada = f"{faixa}000001"
        separada = ":".join(colada[i : i + 2] for i in range(0, 12, 2))
        assert e_endereco_sintetico(colada), colada
        assert e_endereco_sintetico(separada.upper()), separada
    assert not e_endereco_sintetico("e8473a000001")
    assert not e_endereco_sintetico("E8:47:3A:00:00:01")


def test_endereco_real_nunca_e_lixo() -> None:
    for real in (f"{REAL}01", f"{REAL}fe", f"{REAL}aa", f"{REAL}bb"):
        assert not e_endereco_sintetico(real), real
    assert not e_endereco_sintetico("")
    assert not e_endereco_sintetico(None)


def test_o_produto_nao_expurga_a_faixa_na_leitura_da_fila() -> None:
    assert len(order_entries(FILA_PODRE)) == 8
    payload = merged_order_payload(FILA_PODRE, "external", {f"{REAL}e1": 1})
    assert len([e for e in payload if e["kind"] == KIND_DUALSENSE]) == 8


def test_o_gesto_nao_tira_da_fila_o_endereco_universal(tmp_path, limpar) -> None:
    fila = {
        "version": 3,
        ORDER_FIELD: [
            {"addr": f"{REAL}01", "kind": KIND_DUALSENSE, "rank": 1},
            {"addr": "e8:47:3a:00:00:07", "kind": KIND_DUALSENSE, "rank": 2},
            {"addr": "aabbcc000001", "kind": KIND_DUALSENSE, "rank": 3},
        ],
    }
    alvo = tmp_path / "controllers.json"
    alvo.write_text(json.dumps(fila), encoding="utf-8")
    relato = limpar(tmp_path)
    enderecos = [e["addr"] for e in json.loads(alvo.read_text(encoding="utf-8"))[ORDER_FIELD]]
    assert relato == ["  tirado da fila: aabbcc000001"], relato
    assert enderecos == [f"{REAL}01", "e8:47:3a:00:00:07"], enderecos


def test_o_gesto_do_portao_tira_a_fixture_e_preserva_o_resto(tmp_path, limpar) -> None:
    alvo = tmp_path / "controllers.json"
    alvo.write_text(json.dumps(FILA_PODRE), encoding="utf-8")
    relato = limpar(tmp_path)
    gravado = json.loads(alvo.read_text(encoding="utf-8"))
    assert len(relato) == 4, relato
    assert len(gravado[ORDER_FIELD]) == 4
    assert not any(e_endereco_sintetico(e["addr"]) for e in gravado[ORDER_FIELD])
    assert gravado["version"] == FILA_PODRE["version"], "o resto do documento mudou"


def test_o_gesto_nao_toca_arquivo_limpo(tmp_path, limpar) -> None:
    limpo = {
        "version": 3,
        ORDER_FIELD: [{"addr": f"{REAL}0{n}", "kind": KIND_DUALSENSE, "rank": n} for n in (1, 2, 3)],
    }
    alvo = tmp_path / "controllers.json"
    alvo.write_text(json.dumps(limpo), encoding="utf-8")
    antes = alvo.stat().st_mtime_ns
    assert limpar(tmp_path) == []
    assert alvo.stat().st_mtime_ns == antes


def test_a_fila_podre_desta_regua_e_a_fila_medida() -> None:
    bruto = json.dumps(FILA_PODRE).lower()
    for oui in _OUIS_COLADOS:
        assert oui not in bruto, f"OUI desta máquina de teste na prova: {oui}"
    assert bruto.count("aabbcc") == 4, "os quatro fantasmas medidos, e só eles"
    assert bruto.count(REAL) == 4, "os quatro reais, na faixa que não identifica"


@pytest.mark.asyncio
async def test_o_list_publica_o_mesmo_numero_que_a_lampada(handlers) -> None:
    r = await handlers._handle_controller_list({})
    por_indice = {c["index"]: c for c in r["controllers"]}
    assert {i: por_indice[i]["numero"] for i in por_indice} == {i: slot for _, i, slot in MESA}
    assert [c["player_slot"] for c in r["controllers"]] == [2, 1, 3, 4]
    assert [c["index"] + 1 for c in r["controllers"]] != [c["numero"] for c in r["controllers"]], (
        "o índice passou a bater com o jogador: a tradução virou redundância"
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("jogador", JOGADORES)
async def test_o_alvo_aceita_o_numero_que_o_usuario_ve(handlers, jogador: int) -> None:
    esperado = next(i for _, i, slot in MESA if slot == jogador)
    r = await handlers._handle_controller_target_set({"jogador": jogador})
    assert handlers.controller.alvo == esperado
    assert r["target_index"] == esperado


@pytest.mark.asyncio
@pytest.mark.parametrize("jogador", JOGADORES)
async def test_o_alvo_aceita_o_endereco(handlers, jogador: int) -> None:
    uniq, indice = next((u, i) for u, i, slot in MESA if slot == jogador)
    separado = ":".join(uniq[n : n + 2] for n in range(0, 12, 2)).upper()
    await handlers._handle_controller_target_set({"uniq": separado})
    assert handlers.controller.alvo == indice


@pytest.mark.asyncio
async def test_o_indice_continua_valendo_byte_a_byte(handlers) -> None:
    r = await handlers._handle_controller_target_set({"index": 3})
    assert handlers.controller.alvo == 3
    assert r == {"status": "ok", "target_index": 3}
    await handlers._handle_controller_target_set({"index": None})
    assert handlers.controller.alvo is None


@pytest.mark.asyncio
async def test_dois_alvos_juntos_recusam_em_vez_de_escolher(handlers) -> None:
    with pytest.raises(ValueError, match="UM alvo só"):
        await handlers._handle_controller_target_set({"index": 0, "jogador": 1})


@pytest.mark.asyncio
async def test_numero_fora_da_mesa_recusa_e_nao_pinta_os_quatro(handlers) -> None:
    with pytest.raises(ValueError, match="não há Controle 9"):
        await handlers._handle_controller_target_set({"jogador": 9})
    assert handlers.controller.alvo is None, "o alvo não pode ter virado broadcast"


@pytest.mark.asyncio
async def test_endereco_fora_da_mesa_recusa(handlers) -> None:
    with pytest.raises(ValueError, match="não está na mesa"):
        await handlers._handle_controller_target_set({"uniq": f"{REAL}99"})
    assert handlers.controller.alvo is None


def test_sem_endereco_e_sem_alvo_cai_no_primario() -> None:
    assert _BackendDeMentira()._handle_for(None) == "handle-do-1"


def test_sem_endereco_o_alvo_de_saida_ganha_do_primario() -> None:
    b = _BackendDeMentira()
    b._output_target_key = "k2"
    assert b._handle_for(None) == "handle-do-2"


def test_o_endereco_explicito_continua_vencendo_tudo() -> None:
    b = _BackendDeMentira()
    b._output_target_key = "k2"
    assert b._handle_for(f"{REAL}01") == "handle-do-1"
    assert b._handle_for(f"{REAL}02") == "handle-do-2"


def test_alvo_que_saiu_da_mesa_cai_no_primario_em_vez_de_sumir() -> None:
    b = _BackendDeMentira()
    b._output_target_key = "k9-que-nao-existe"
    assert b._handle_for(None) == "handle-do-1"


FRASE_QUE_SAIU = (9, 41, "531b8c0152259292b22307ecb8f2cb7ef012078b7c0987edd3859c2ff149c99e")
IMAGENS_QUE_SAIRAM = {"d4f96145200656d478ea9c8297fcf5dd0c83a950b2c7f71676979242ef85c943"}


def _palavras(texto: str) -> list[str]:
    import re
    import unicodedata
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", texto.lower()) if not unicodedata.combining(c))
    return re.findall(r"[a-z0-9]+", sem_acento)


def _tem_a_frase(texto: str) -> bool:
    import hashlib
    n, tamanho, alvo = FRASE_QUE_SAIU
    palavras = _palavras(texto)
    for i in range(len(palavras) - n + 1):
        janela = palavras[i:i + n]
        if sum(map(len, janela)) + n - 1 == tamanho and \
                hashlib.sha256(" ".join(janela).encode()).hexdigest() == alvo:
            return True
    return False


def test_a_frase_e_a_imagem_que_sairam_nao_voltam_ao_repositorio():
    import hashlib
    import subprocess
    arquivos = subprocess.run(["git", "ls-files", "-z"], cwd=RAIZ, capture_output=True, check=True).stdout
    voltaram = []
    for nome in filter(None, arquivos.decode().split("\0")):
        caminho = RAIZ / nome
        if not caminho.is_file():
            continue
        dados = caminho.read_bytes()
        if hashlib.sha256(dados).hexdigest() in IMAGENS_QUE_SAIRAM or (
                b"\0" not in dados[:4096] and _tem_a_frase(dados.decode("utf-8", "ignore"))):
            voltaram.append(nome)
    assert voltaram == []


CO = "Co-authored" + "-by: "
MENSAGENS = [
    ("Nota.\n", 0, ""),
    (f"{CO}Ana <ana@example.org>\n", 0, ""),
    (f"{CO}Ana <1+ana@users.noreply.github.com>\n", 0, ""),
    (f"{CO}Beto <beto@example.org>\n", 0, "linha 3: crédito a quem ainda não está no .mailmap"),
    (f"{CO}Beto <2+beto@users.noreply.github.com>\n", 0, "linha 3: crédito"),
    (f"{CO}Beto <beto@example.org>\n{CO}Ferramentix <ola@example.org>\n", 1, "linha 4: cita uma ferramenta"),
    (f"{CO}Outra <noreply@example.org>\n", 1, "linha 3: cita uma ferramenta"),
    (f"{CO}robo[bot] <3+robo[bot]@users.noreply.github.com>\n", 1, "linha 3: cita uma ferramenta"),
    ("Assisted" + "-by: Coisa\n", 1, "linha 3: cita uma ferramenta"),
    ("Feito com o Ferramentix\n", 1, "linha 3: cita uma ferramenta"),
    ("# ramo ferramentix\n# ------------------------ >8 ------------------------\n+ferramentix\n", 0, ""),
]


@pytest.mark.parametrize(("corpo", "rc", "aviso"), MENSAGENS)
def test_o_gancho_da_mensagem_recusa_a_ferramenta_e_nunca_tira_o_credito_de_gente(corpo, rc, aviso, tmp_path):
    ambiente = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, "AUTORIA_VEDADOS": "1 ferramentix"}
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True, env=ambiente)
    (tmp_path / "scripts").mkdir()
    shutil.copy(RAIZ / "scripts" / "check_autoria.py", tmp_path / "scripts")
    (tmp_path / ".mailmap").write_text("Ana <ana@example.org>\nAna <ana@example.org> <1+ana@users.noreply.github.com>\n")
    mensagem = tmp_path / "MENSAGEM"
    mensagem.write_text(f"fix(x): y\n\n{corpo}", encoding="utf-8")
    feito = subprocess.run(["bash", str(RAIZ / "scripts" / "hooks" / "commit-msg"), str(mensagem)],
                           cwd=tmp_path, env=ambiente, capture_output=True, text=True, timeout=30, check=False)
    assert feito.returncode == rc, feito.stderr
    assert aviso in feito.stderr if aviso else not feito.stderr
    assert "erramentix" not in feito.stderr
    assert mensagem.read_text(encoding="utf-8") == f"fix(x): y\n\n{corpo}"
    assert "@" not in (RAIZ / "scripts" / "hooks" / "commit-msg").read_text(encoding="utf-8").replace('"$@"', "")


def test_o_commit_sem_editor_confere_tambem_a_linha_com_cerquilha(tmp_path):
    ambiente = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, "AUTORIA_VEDADOS": "1 ferramentix"}
    (tmp_path / "scripts").mkdir()
    shutil.copy(RAIZ / "scripts" / "check_autoria.py", tmp_path / "scripts")
    (tmp_path / ".mailmap").write_text("Ana <ana@example.org>\n")
    (tmp_path / "ganchos").mkdir()
    shutil.copy(RAIZ / "scripts" / "hooks" / "commit-msg", tmp_path / "ganchos")
    git = ["git", "-C", str(tmp_path), "-c", "user.name=Ana", "-c", "user.email=ana@example.org", "-c", "commit.gpgsign=false",
           "-c", f"core.hooksPath={tmp_path / 'ganchos'}"]
    subprocess.run([*git, "init", "-q"], check=True, env=ambiente)
    for corpo, rc in (("# Título", 0), ("# Feito com o Ferramentix", 1)):
        feito = subprocess.run([*git, "commit", "--allow-empty", "-m", "fix(x): y", "-m", corpo], env=ambiente,
                               capture_output=True, text=True, timeout=30, check=False)
        assert feito.returncode == rc, feito.stderr
