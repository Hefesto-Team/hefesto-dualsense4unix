"""PINO-QUE-SOBE-01 — subir o pino tem de ALCANÇAR os jogos."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import proton_pin as pp


@pytest.fixture(autouse=True)
def _sem_o_portao_da_steam(monkeypatch: pytest.MonkeyPatch) -> None:
    """Neutraliza o gate de "Steam fechada" — ele não é o que estes casos medem."""
    monkeypatch.setattr(pp, "_steam_gate", lambda: None)

PINO_VELHO = "GE-Proton10-34"
PINO_NOVO = "GE-Proton11-6-x86_64"
ESCOLHA_DO_USUARIO = "proton_11"


def _config_vdf(entradas: dict[str, str]) -> str:
    """`config.vdf` mínimo, no formato que o parser do produto lê."""
    corpo = ""
    for appid, tool in entradas.items():
        corpo += (
            f'\t\t\t\t\t"{appid}"\n'
            f"\t\t\t\t\t{{\n"
            f'\t\t\t\t\t\t"name"\t\t"{tool}"\n'
            f'\t\t\t\t\t\t"config"\t\t""\n'
            f'\t\t\t\t\t\t"priority"\t\t"250"\n'
            f"\t\t\t\t\t}}\n"
        )
    return (
        '"InstallConfigStore"\n{\n\t"Software"\n\t{\n\t\t"Valve"\n\t\t{\n'
        '\t\t\t"Steam"\n\t\t\t{\n\t\t\t\t"CompatToolMapping"\n\t\t\t\t{\n'
        f"{corpo}"
        "\t\t\t\t}\n\t\t\t}\n\t\t}\n\t}\n}\n"
    )


def _acoes(mudancas: dict[str, dict[str, str]]) -> dict[str, str]:
    return {appid: c["action"] for appid, c in mudancas.items()}


class TestOPinoVelhoNaoEEscolhaDoUsuario:
    def test_a_entrada_do_pino_nosso_migra(self) -> None:
        """A MORDIDA: sem `pinos_nossos`, isto volta a ser `preservado`."""
        texto = _config_vdf({"0": PINO_VELHO, "9931993": PINO_VELHO})

        novo, mudancas = pp.build_compat_tool_mapping(
            texto, tool_name=PINO_NOVO, appids=["9931993"],
            pinos_nossos=[PINO_VELHO],
        )

        assert _acoes(mudancas)["9931993"] == "migrado"
        assert f'"name"\t\t"{PINO_NOVO}"' in novo
        assert PINO_VELHO not in novo

    def test_a_escolha_do_usuario_continua_preservada(self) -> None:
        """O dano de 14/08 segue impossível: só o que é NOSSO migra."""
        texto = _config_vdf({"0": PINO_VELHO, "9949958": ESCOLHA_DO_USUARIO})

        novo, mudancas = pp.build_compat_tool_mapping(
            texto, tool_name=PINO_NOVO, appids=["9949958"],
            pinos_nossos=[PINO_VELHO],
        )

        assert _acoes(mudancas)["9949958"] == "preservado"
        assert ESCOLHA_DO_USUARIO in novo

    def test_sem_historico_nada_migra(self) -> None:
        """Sem saber o que é nosso, o produto não adivinha — preserva."""
        texto = _config_vdf({"0": PINO_VELHO, "9931993": PINO_VELHO})

        _novo, mudancas = pp.build_compat_tool_mapping(
            texto, tool_name=PINO_NOVO, appids=["9931993"],
        )

        assert _acoes(mudancas)["9931993"] == "preservado"

    def test_o_global_muda_como_sempre_mudou(self) -> None:
        """A entrada `"0"` nunca esteve sob a guarda: é a função do recurso."""
        texto = _config_vdf({"0": PINO_VELHO})

        _novo, mudancas = pp.build_compat_tool_mapping(
            texto, tool_name=PINO_NOVO, appids=[],
        )

        assert _acoes(mudancas)["0"] == "replaced"


class TestOHistoricoDePinosCresceSozinho:
    def test_o_lock_grava_o_pino_de_hoje_no_historico(self, tmp_path: Path) -> None:
        vdf = tmp_path / "config.vdf"
        vdf.write_text(_config_vdf({"0": PINO_VELHO, "9931993": PINO_VELHO}))
        estado = tmp_path / "lock.json"

        pp.lock_games_to_pinned_proton(
            tool_name=PINO_NOVO, appids=["9931993"], config_vdf=vdf,
            state_path=estado, migrar_de=[PINO_VELHO],
        )

        gravado = json.loads(estado.read_text(encoding="utf-8"))
        assert PINO_VELHO in gravado["pinos_do_hefesto"]
        assert PINO_NOVO in gravado["pinos_do_hefesto"]

    def test_a_segunda_subida_nao_precisa_de_semente(self, tmp_path: Path) -> None:
        """É isto que impede o defeito de 16/09 de voltar na próxima subida."""
        vdf = tmp_path / "config.vdf"
        vdf.write_text(_config_vdf({"0": PINO_VELHO, "9931993": PINO_VELHO}))
        estado = tmp_path / "lock.json"
        pp.lock_games_to_pinned_proton(
            tool_name=PINO_NOVO, appids=["9931993"], config_vdf=vdf,
            state_path=estado, migrar_de=[PINO_VELHO],
        )

        mais_novo = "GE-Proton12-1-x86_64"
        resultado = pp.lock_games_to_pinned_proton(
            tool_name=mais_novo, appids=["9931993"], config_vdf=vdf,
            state_path=estado,
        )

        mudancas = resultado["changes"]
        assert isinstance(mudancas, dict)
        assert _acoes(mudancas)["9931993"] == "migrado"
        assert f'"name"\t\t"{mais_novo}"' in vdf.read_text(encoding="utf-8")

    def test_registro_antigo_sem_a_chave_conta_o_tool_name(
        self, tmp_path: Path
    ) -> None:
        """Quem já tinha registro (todo mundo) não fica de fora da cura."""
        estado = tmp_path / "lock.json"
        estado.write_text(json.dumps({
            "tool_name": PINO_VELHO,
            "changes": {"9931993": {"action": "added", "previous_name": ""}},
        }), encoding="utf-8")

        assert PINO_VELHO in pp._pinos_ja_usados(estado)

    def test_registro_ilegivel_nao_derruba_o_lock(self, tmp_path: Path) -> None:
        """Falha para o lado seguro: sem histórico, preserva tudo."""
        estado = tmp_path / "lock.json"
        estado.write_text("{isto não é json", encoding="utf-8")

        assert pp._pinos_ja_usados(estado) == ()


class TestOsBaldesSaoContadosSeparados:
    def test_migrado_nao_entra_no_locked(self, tmp_path: Path) -> None:
        """Somar esconderia o número que prova que a subida chegou aos jogos."""
        vdf = tmp_path / "config.vdf"
        vdf.write_text(_config_vdf({
            "0": PINO_VELHO,
            "9931993": PINO_VELHO,
            "9949958": ESCOLHA_DO_USUARIO,
        }))
        steamapps = pp.default_steam_root(tmp_path) / "steamapps"
        steamapps.mkdir(parents=True, exist_ok=True)
        for appid, nome in (("9931993", "Ficticio07"), ("9949958", "FICTICIO04")):
            (steamapps / f"appmanifest_{appid}.acf").write_text(
                f'"AppState"\n{{\n\t"appid"\t\t"{appid}"\n\t"name"\t\t"{nome}"\n}}\n',
                encoding="utf-8",
            )

        resultado = pp.lock_proton_for_all_games(
            conf={"name": PINO_NOVO, "url": "http://exemplo.invalido",
                  "sha256": "ab" * 32},
            config_vdf=vdf,
            state_path=tmp_path / "lock.json",
            home=tmp_path,
            dry_run=True,
            migrar_de=[PINO_VELHO],
        )

        assert resultado["migrated"] == 1
        assert resultado["skipped"] == 1
        assert resultado["locked"] == 1


class TestORegistroDizOQueAconteceu:
    """O registro do lock tem de descrever a corrida que ACONTECEU."""

    def _lock(self, tmp_path: Path, *, tool: str, migrar_de: list[str]) -> Path:
        vdf = tmp_path / "config.vdf"
        estado = tmp_path / "lock.json"
        pp.lock_games_to_pinned_proton(
            tool_name=tool, appids=["9931993"], config_vdf=vdf,
            state_path=estado, migrar_de=migrar_de,
        )
        return estado

    def test_a_acao_de_agora_vence_a_da_corrida_anterior(self, tmp_path: Path) -> None:
        """A MORDIDA: com a fusão por entrada, isto volta a dizer `preservado`."""
        vdf = tmp_path / "config.vdf"
        vdf.write_text(_config_vdf({"0": PINO_VELHO, "9931993": PINO_VELHO}))
        estado = tmp_path / "lock.json"

        pp.lock_games_to_pinned_proton(
            tool_name=PINO_NOVO, appids=["9931993"], config_vdf=vdf,
            state_path=estado,
        )
        assert json.loads(estado.read_text())["changes"]["9931993"]["action"] == (
            "preservado"
        )

        pp.lock_games_to_pinned_proton(
            tool_name=PINO_NOVO, appids=["9931993"], config_vdf=vdf,
            state_path=estado, migrar_de=[PINO_VELHO],
        )

        gravado = json.loads(estado.read_text())["changes"]["9931993"]
        assert gravado["action"] == "migrado"
        assert f'"name"\t\t"{PINO_NOVO}"' in vdf.read_text(encoding="utf-8")

    def test_o_veio_de_desfaz_uma_subida(self, tmp_path: Path) -> None:
        vdf = tmp_path / "config.vdf"
        vdf.write_text(_config_vdf({"0": PINO_VELHO, "9931993": PINO_VELHO}))
        estado = tmp_path / "lock.json"

        pp.lock_games_to_pinned_proton(
            tool_name=PINO_NOVO, appids=["9931993"], config_vdf=vdf,
            state_path=estado, migrar_de=[PINO_VELHO],
        )

        assert json.loads(estado.read_text())["changes"]["9931993"]["veio_de"] == (
            PINO_VELHO
        )

    def test_o_previous_name_do_usuario_sobrevive_a_subida_de_pino(
        self, tmp_path: Path
    ) -> None:
        """A MORDIDA: exigir `tool_name` igual apaga isto a cada subida."""
        vdf = tmp_path / "config.vdf"
        vdf.write_text(_config_vdf({"0": ESCOLHA_DO_USUARIO, "9931993": ESCOLHA_DO_USUARIO}))
        estado = tmp_path / "lock.json"

        pp.lock_games_to_pinned_proton(
            tool_name=PINO_VELHO, appids=["9931993"], config_vdf=vdf,
            state_path=estado, migrar_de=[ESCOLHA_DO_USUARIO],
        )
        assert json.loads(estado.read_text())["changes"]["9931993"][
            "previous_name"
        ] == ESCOLHA_DO_USUARIO

        pp.lock_games_to_pinned_proton(
            tool_name=PINO_NOVO, appids=["9931993"], config_vdf=vdf,
            state_path=estado, migrar_de=[PINO_VELHO],
        )

        gravado = json.loads(estado.read_text())["changes"]["9931993"]
        assert gravado["previous_name"] == ESCOLHA_DO_USUARIO
        assert gravado["veio_de"] == PINO_VELHO

    def test_preservado_nao_promete_desfazer_o_que_nao_fez(
        self, tmp_path: Path
    ) -> None:
        """Sem `veio_de`, quem lê sabe que esta corrida não mexeu no appid."""
        vdf = tmp_path / "config.vdf"
        vdf.write_text(_config_vdf({"0": PINO_VELHO, "9949958": ESCOLHA_DO_USUARIO}))
        estado = tmp_path / "lock.json"

        pp.lock_games_to_pinned_proton(
            tool_name=PINO_NOVO, appids=["9949958"], config_vdf=vdf,
            state_path=estado, migrar_de=[PINO_VELHO],
        )

        gravado = json.loads(estado.read_text())["changes"]["9949958"]
        assert gravado["action"] == "preservado"
        assert "veio_de" not in gravado
