from __future__ import annotations

import io
from typing import Any

import pytest
from rich.console import Console
from typer.testing import CliRunner

from hefesto_dualsense4unix.cli import cmd_coop
from hefesto_dualsense4unix.cli.app import app

runner = CliRunner()


def _texto(players: Any, externals: Any) -> str:
    return "\n".join(cmd_coop.linhas_de_contagem(players, externals))


class TestOsDoisNumerosNomeados:
    def test_a_mesa_do_usuario_de_06_08_diz_um_e_tres(self) -> None:
        linhas = cmd_coop.linhas_de_contagem(1, 2)
        assert linhas[0] == "jogadores pelo Hefesto: 1"
        assert linhas[1] == "controles conectados: 3, sendo 2 externos"

    def test_os_dois_rotulos_sao_distintos(self) -> None:
        texto = _texto(1, 2)
        assert "jogadores pelo Hefesto" in texto
        assert "controles conectados" in texto
        assert "jogadores ativos" not in texto, (
            "o rótulo antigo não pode voltar: ele era a pergunta sem nome"
        )

    def test_um_externo_so_fala_no_singular(self) -> None:
        assert "sendo 1 externo" in _texto(2, 1)
        assert "sendo 1 externos" not in _texto(2, 1)

    def test_a_ressalva_de_quem_numera_acompanha_o_numero(self) -> None:
        assert cmd_coop.NOTA_QUEM_NUMERA in _texto(1, 2)

    def test_sem_externo_nenhum_nao_inventa_soma(self) -> None:
        linhas = cmd_coop.linhas_de_contagem(2, 0)
        assert linhas[1] == "controles conectados: 2 (nenhum externo)"


class TestDaemonAntigoImprimeTravessao:
    def test_sem_a_chave_externals_a_mesa_e_travessao(self) -> None:
        linhas = cmd_coop.linhas_de_contagem(1, None)
        assert linhas[1] == f"controles conectados: {cmd_coop.SEM_DADO}"

    @pytest.mark.parametrize("ausente", [None, "3", 1.5, True, -1])
    def test_nenhum_valor_invalido_vira_zero(self, ausente: Any) -> None:
        texto = _texto(1, ausente)
        assert cmd_coop.SEM_DADO in texto
        assert "controles conectados: 0" not in texto
        assert "0 externos" not in texto

    def test_players_ausente_tambem_e_travessao(self) -> None:
        texto = _texto(None, 2)
        assert f"jogadores pelo Hefesto: {cmd_coop.SEM_DADO}" in texto
        assert "controles conectados: 2" not in texto, (
            "sem `players` não há soma: 2 seria a contagem de externos "
            "posando de contagem da mesa"
        )


class TestABocaDeVerdade:
    def _rodar(
        self, monkeypatch: pytest.MonkeyPatch, coop: dict[str, Any]
    ) -> str:
        buffer = io.StringIO()
        monkeypatch.setattr(
            cmd_coop, "console", Console(file=buffer, width=200, no_color=True)
        )

        def fake_run_call(
            method: str,
            params: dict[str, Any] | None = None,
            timeout: float | None = None,
        ) -> Any:
            assert method == "daemon.state_full"
            return {"coop": coop}

        monkeypatch.setattr(
            "hefesto_dualsense4unix.app.ipc_bridge._run_call", fake_run_call
        )
        resultado = runner.invoke(app, ["coop", "status"])
        assert resultado.exit_code == 0, resultado.output
        return buffer.getvalue()

    def test_status_imprime_as_duas_linhas(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        saida = self._rodar(
            monkeypatch, {"enabled": True, "players": 1, "externals": 2}
        )
        assert "jogadores pelo Hefesto: 1" in saida
        assert "controles conectados: 3, sendo 2 externos" in saida

    def test_status_com_daemon_antigo_nao_imprime_zero(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        saida = self._rodar(monkeypatch, {"enabled": True, "players": 1})
        assert f"controles conectados: {cmd_coop.SEM_DADO}" in saida
        assert "controles conectados: 1" not in saida
        assert "0 externos" not in saida
