"""O perfil para compartilhar sai sem o endereço dos controles.

A sprint: O-PERFIL-PARA-COMPARTILHAR-SAI-SEM-O-ENDERECO-DOS-CONTROLES-01.
Decisão: D-2911-O-EXPORTAR-PARA-COMPARTILHAR-SAI-SEM-O-ENDERECO-DOS-CONTROLES. Desenho escolhido: a
opção A, um menu pequeno acima do Exportar, com as duas saídas.

MEDIDO EM 29/11/2026, antes da cura: o Exportar copiava o arquivo do perfil, e a seção
`controllers`, chaveada pelo endereço de cada controle, ia junto com a `ponte` e os carimbos.
A cura: `perfil_para_compartilhar` (`profiles/schema.py`) é o dono único da limpeza; o rodapé
a chama quando o gesto `exportar` vem com `v` igual a «compartilhar». A seção do i-ésimo
controle passa à chave do jogador i (`02fe0000000i`), sem endereço nenhum. No Importar, a seção
de um endereço que esta máquina não conhece vai ao controle daqui do mesmo jogador, ou sai.

MORDIDAS: o exportar que ignora o `v` reprova o teste do arquivo; o importar sem o remapeamento
reprova o do disco; a chave pela ordem do arquivo, e não pelo número do jogador, reprova os dois
do jogador; esquecer os controles que a pasta conhece reprova o do controle desligado.

CONFERIDO EM 29/11/2026: as entradas de `ctx.conectados` são as do serviço (`uniq`,
`player_slot`, `player`), sem `pref`; o dublê de antes trazia `pref` e a ordem do jogador saía da
ordem da lista do serviço.
"""
from __future__ import annotations

import json
import pathlib
import re
import sys
from typing import Any

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
for _caminho in (str(RAIZ / "src"), str(RAIZ / "src" / "hefesto_dualsense4unix" / "interface")):
    if _caminho not in sys.path:
        sys.path.insert(0, _caminho)

from hefesto_dualsense4unix.interface.pacotes import Contexto, rodape
from hefesto_dualsense4unix.profiles import schema
from hefesto_dualsense4unix.profiles.loader import load_profile, save_profile
from hefesto_dualsense4unix.profiles.schema import Profile
from hefesto_dualsense4unix.utils import session as sessao
from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir

NOME = "ensaio"
ENDERECOS = [f"aabbcc00000{n}" for n in range(1, 6)]
DOZE_HEX = re.compile(r'"([0-9a-f]{12})"')


def _dados(com_comando: bool = True) -> dict[str, Any]:
    dados: dict[str, Any] = {
        "name": NOME, "version": 1, "match": {"type": "manual"},
        "controllers": {mac: {"leds": {"lightbar": [n, 2, 3]}}
                        for n, mac in enumerate(ENDERECOS, start=1)},
        "criado_em": "2026-11-01T10:00:00+00:00",
        "modificado_em": "2026-11-02T10:00:00+00:00",
        "ponte": {"kind": "gamepad", "confirmada_em": "2026-11-03T10:00:00+00:00"},
    }
    if com_comando:
        dados[schema.CHAVE_DO_COMANDO_NO_ARQUIVO] = "echo oi"
    return dados


def test_a_limpeza_tira_o_endereco_a_ponte_e_os_carimbos() -> None:
    """Prova da D-2911-O-EXPORTAR-PARA-COMPARTILHAR-SAI-SEM-O-ENDERECO-DOS-CONTROLES."""
    dados = _dados()
    antes = json.dumps(dados, sort_keys=True)
    saida = schema.perfil_para_compartilhar(dados)
    assert json.dumps(dados, sort_keys=True) == antes, "a limpeza mexeu nos dados de entrada"
    for chave in ("ponte", "criado_em", "modificado_em", schema.CHAVE_DO_COMANDO_NO_ARQUIVO):
        assert chave not in saida, chave
    assert list(saida["controllers"]) == [schema.chave_do_jogador(n) for n in (1, 2, 3, 4)]
    assert [c["leds"]["lightbar"][0] for c in saida["controllers"].values()] == [1, 2, 3, 4]
    texto = json.dumps(saida)
    assert not set(DOZE_HEX.findall(texto)) & set(ENDERECOS), texto
    assert set(DOZE_HEX.findall(texto)) == {schema.chave_do_jogador(n) for n in (1, 2, 3, 4)}
    assert Profile.model_validate(saida).name == NOME, "o perfil limpo deixou de carregar"


def test_sem_controles_por_endereco_nada_a_rebater() -> None:
    assert "controllers" not in schema.perfil_para_compartilhar(
        {"name": NOME, "match": {"type": "manual"}})


def test_a_chave_do_jogador_vai_e_volta() -> None:
    assert [schema.jogador_da_chave(schema.chave_do_jogador(n)) for n in (1, 2, 3, 4)] == [
        1, 2, 3, 4]
    assert schema.jogador_da_chave(ENDERECOS[0]) is None
    assert schema.jogador_da_chave("02fe000000050") is None


@pytest.fixture
def a_maquina() -> pathlib.Path:
    save_profile(Profile.model_validate(_dados(com_comando=False)), origem="regua")
    sessao.save_last_profile(NOME)
    sessao.save_active_marker(NOME)
    arquivo = profiles_dir() / f"{NOME}.json"
    assert arquivo.exists()
    return arquivo


class _Ponte:
    def __init__(self, caminho: pathlib.Path | None) -> None:
        self.caminho = caminho
        self.chamadas: list[tuple[str, tuple[Any, ...]]] = []

    def salvar_arquivo(self, titulo: str, sugestao: str = "") -> str | None:
        self.chamadas.append(("salvar_arquivo", (titulo, sugestao)))
        return str(self.caminho) if self.caminho else None

    def escolher_arquivo(self, titulo: str, padrao: str = "*", **_: Any) -> str | None:
        self.chamadas.append(("escolher_arquivo", (titulo,)))
        return str(self.caminho) if self.caminho else None

    def chamar(self, metodo: str, timeout: float | None = None, **params: Any) -> bool:
        self.chamadas.append(("chamar", (metodo,)))
        return True

    def resultado(self, metodo: str, timeout: float | None = None, **params: Any) -> Any:
        self.chamadas.append(("resultado", (metodo,)))
        return {"status": "ok"}

    def profile_reaplicar(self, nome: str, *, prender: bool = False) -> dict[str, Any]:
        return {"active_profile": nome, "mode_aplicado": True, "secoes": {}}


def _ctx(conectados: list[dict[str, Any]] | None = None) -> Contexto:
    return Contexto(state={"connected": True}, mesa=[], conectados=conectados or [], estados={})


def test_o_exportar_para_compartilhar_sai_sem_o_endereco(
        a_maquina: pathlib.Path, tmp_path: pathlib.Path) -> None:
    destino = tmp_path / "para-os-outros.json"
    rodape.exportar(_ctx(), {"v": "compartilhar"}, _Ponte(destino))
    texto = destino.read_text(encoding="utf-8")
    achadas = set(DOZE_HEX.findall(texto))
    assert not achadas & set(ENDERECOS), f"o arquivo levou o endereço dos controles: {achadas}"
    assert '"ponte"' not in texto and "criado_em" not in texto and "modificado_em" not in texto
    assert achadas == {schema.chave_do_jogador(n) for n in (1, 2, 3, 4)}


def test_o_exportar_para_outro_computador_meu_leva_o_arquivo_como_esta(
        a_maquina: pathlib.Path, tmp_path: pathlib.Path) -> None:
    destino = tmp_path / "para-mim.json"
    rodape.exportar(_ctx(), {"v": "meu"}, _Ponte(destino))
    assert set(ENDERECOS) <= set(DOZE_HEX.findall(destino.read_text(encoding="utf-8")))


def _arquivo_de_outra_maquina(tmp_path: pathlib.Path) -> pathlib.Path:
    arquivo = tmp_path / "recebido.json"
    arquivo.write_text(json.dumps(schema.perfil_para_compartilhar(_dados())), encoding="utf-8")
    return arquivo


def test_o_importar_leva_cada_secao_ao_controle_daqui_do_mesmo_jogador(
        a_maquina: pathlib.Path, tmp_path: pathlib.Path,
        capsys: pytest.CaptureFixture[str]) -> None:
    daqui = [{"uniq": "aa:bb:cc:00:00:0b", "player_slot": 2},
             {"uniq": "aa:bb:cc:00:00:0a", "player_slot": 1}]
    rodape.importar(_ctx(daqui), {}, _Ponte(_arquivo_de_outra_maquina(tmp_path)))
    novo = load_profile("ensaio 2")
    assert set(novo.controllers or {}) == {"aabbcc00000a", "aabbcc00000b"}, (
        f"seção morta no disco: {sorted(novo.controllers or {})}")
    assert (novo.controllers or {})["aabbcc00000a"].leds.lightbar == (1, 2, 3)
    assert (novo.controllers or {})["aabbcc00000b"].leds.lightbar == (2, 2, 3)
    relato = capsys.readouterr().err
    assert "2 seção(ões) por controle foram aos controles daqui, 2 saíram" in relato, relato


def test_o_importar_sem_controle_daqui_nao_deixa_secao_morta(
        a_maquina: pathlib.Path, tmp_path: pathlib.Path) -> None:
    rodape.importar(_ctx(), {}, _Ponte(_arquivo_de_outra_maquina(tmp_path)))
    assert not (load_profile("ensaio 2").controllers or {})


def test_o_controle_que_esta_maquina_conhece_fica_onde_esta() -> None:
    levadas, foram, saiu = schema.controles_de_fora_nos_daqui(
        {"aabbcc00000a": "A", "aabbcc00000f": "F"}, ["aabbcc00000a", "aabbcc00000b"])
    assert levadas == {"aabbcc00000a": "A", "aabbcc00000b": "F"} and (foram, saiu) == (2, 0)


def test_o_exportar_para_compartilhar_segue_o_numero_do_jogador(
        a_maquina: pathlib.Path, tmp_path: pathlib.Path) -> None:
    destino = tmp_path / "pelo-jogador.json"
    ligados = [{"uniq": "aa:bb:cc:00:00:03", "player_slot": 1},
               {"uniq": "aa:bb:cc:00:00:01", "player_slot": 3}]
    rodape.exportar(_ctx(ligados), {"v": "compartilhar"}, _Ponte(destino))
    controles = json.loads(destino.read_text(encoding="utf-8"))["controllers"]
    luz = {schema.jogador_da_chave(k): v["leds"]["lightbar"][0] for k, v in controles.items()}
    assert luz == {1: 3, 3: 1, 2: 2, 4: 4}, luz


def test_o_controle_que_a_pasta_conhece_fica_mesmo_desligado(
        a_maquina: pathlib.Path, tmp_path: pathlib.Path) -> None:
    arquivo = tmp_path / "meu.json"
    dados = _dados(com_comando=False)
    dados["name"] = "backup"
    arquivo.write_text(json.dumps(dados), encoding="utf-8")
    daqui = [{"uniq": "aa:bb:cc:00:00:01", "player_slot": 1}]
    rodape.importar(_ctx(daqui), {}, _Ponte(arquivo))
    assert set(load_profile("backup").controllers or {}) == set(ENDERECOS)
