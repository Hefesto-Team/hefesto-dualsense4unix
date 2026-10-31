"""PONTE-STEAM-INPUT-01 (19/08/2026) — a lista de exceções passa a LIGAR."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import steam_input_ponte as ponte
from hefesto_dualsense4unix.integrations.prontuario_dos_jogos import (
    _CURAS,
    _ESTORVOS,
    CURA_FEITA,
    EXCECAO_INERTE,
    Cura,
    Estorvo,
    Prontuario,
    curar_o_que_e_automatico,
)

_FICTICIO04 = "9949958"
_FICTICIO07 = "9931993"
_MMJ = "9942223"


def _vdf(
    *,
    canonica: dict[str, str] | None = None,
    viva: dict[str, str | None] | None = None,
    ps_support: str | None = "0",
) -> str:
    """Um `localconfig.vdf` com o layout REAL: duas árvores `apps` distintas.

    A de cima é a canônica das `LaunchOptions`
    (`Software/Valve/Steam/apps`); a de baixo é a que guarda o
    `UseSteamControllerConfig` (`UserLocalConfigStore/apps`), com o
    `SteamController_PSSupport` como IRMÃ logo depois — exatamente a ordem
    medida no arquivo da máquina de teste em 19/08/2026, inclusive o detalhe de a irmã vir
    DEPOIS do `}` que fecha a árvore.

    Em `viva`, o valor `None` significa "o bloco do app existe, mas sem a
    chave" — o caso do jogo que a Steam nunca tocou em Propriedades > Controle.
    """
    linhas = ['"UserLocalConfigStore"', "{"]
    linhas += ['\t"Software"', "\t{", '\t\t"Valve"', "\t\t{", '\t\t\t"Steam"', "\t\t\t{"]
    linhas += ['\t\t\t\t"apps"', "\t\t\t\t{"]
    for appid, opcoes in (canonica or {}).items():
        linhas += [f'\t\t\t\t\t"{appid}"', "\t\t\t\t\t{",
                   f'\t\t\t\t\t\t"LaunchOptions"\t\t"{opcoes}"', "\t\t\t\t\t}"]
    linhas += ["\t\t\t\t}", "\t\t\t}", "\t\t}", "\t}"]
    linhas += ['\t"apps"', "\t{"]
    for appid, valor in (viva or {}).items():
        linhas += [f'\t\t"{appid}"', "\t\t{"]
        if valor is not None:
            linhas.append(f'\t\t\t"UseSteamControllerConfig"\t\t"{valor}"')
        linhas.append('\t\t\t"SteamControllerRumble"\t\t"-1"')
        linhas.append("\t\t}")
    linhas += ["\t}"]
    if ps_support is not None:
        linhas.append(f'\t"SteamController_PSSupport"\t\t"{ps_support}"')
    linhas += ["}", ""]
    return "\n".join(linhas)


def _valor(texto: str, appid: str) -> str | None:
    """O `UseSteamControllerConfig` do appid na árvore VIVA, relido do zero."""
    viva = ponte.arvore_viva(ponte.ler_arvores(texto))
    if viva is None:
        return None
    achado = viva.chaves.get(appid)
    return achado[0] if achado is not None else None


class TestAListaLiga:
    def test_o_jogo_da_lista_desligado_passa_a_ligado(self) -> None:
        """A MORDIDA. Antes desta leva o valor continuava `"0"` para sempre."""
        texto = _vdf(viva={_FICTICIO07: "0", _MMJ: "2"})
        assert _valor(texto, _FICTICIO07) == "0"
        novo, ligados, pulados = ponte.ligar_no_texto(texto, [_FICTICIO07, _MMJ])
        assert ligados == [_FICTICIO07]
        assert pulados == [(_MMJ, ponte.JA_LIGADO)]
        assert _valor(novo, _FICTICIO07) == "2"

    def test_o_jogo_sem_a_chave_ganha_a_chave(self) -> None:
        """Bloco do app existe e a Steam nunca escreveu a chave nele."""
        texto = _vdf(viva={_FICTICIO04: None})
        assert _valor(texto, _FICTICIO04) is None
        novo, ligados, _ = ponte.ligar_no_texto(texto, [_FICTICIO04])
        assert ligados == [_FICTICIO04]
        assert _valor(novo, _FICTICIO04) == "2"
        assert ponte.contar_chave_cru(novo) == ponte.contar_chave_cru(texto) + 1

    def test_o_jogo_sem_bloco_na_arvore_viva_ganha_o_bloco(self) -> None:
        """Jogo instalado que a Steam nunca abriu em Propriedades > Controle."""
        texto = _vdf(canonica={_FICTICIO04: "%command%"}, viva={_MMJ: "2"})
        novo, ligados, _ = ponte.ligar_no_texto(texto, [_FICTICIO04])
        assert ligados == [_FICTICIO04]
        assert _valor(novo, _FICTICIO04) == "2"
        assert _valor(novo, _MMJ) == "2"

    def test_appid_que_o_arquivo_desconhece_nao_vira_bloco_fantasma(self) -> None:
        """Número errado na lista, ou jogo de outra conta."""
        texto = _vdf(viva={_MMJ: "2"})
        novo, ligados, pulados = ponte.ligar_no_texto(texto, ["404404"])
        assert novo == texto
        assert ligados == []
        assert pulados == [("404404", ponte.JOGO_DESCONHECIDO)]

    def test_rodar_duas_vezes_nao_muda_nada(self) -> None:
        texto = _vdf(viva={_FICTICIO07: "0"})
        uma, _, _ = ponte.ligar_no_texto(texto, [_FICTICIO07])
        duas, ligados, pulados = ponte.ligar_no_texto(uma, [_FICTICIO07])
        assert duas == uma
        assert ligados == []
        assert pulados == [(_FICTICIO07, ponte.JA_LIGADO)]

    def test_nada_alem_do_alvo_e_tocado(self) -> None:
        """O `localconfig.vdf` guarda a biblioteca inteira do usuário."""
        texto = _vdf(
            canonica={"999": "sh -c foo %command%"},
            viva={_FICTICIO07: "0", "888": "0"},
        )
        novo, _, _ = ponte.ligar_no_texto(texto, [_FICTICIO07])
        assert _valor(novo, "888") == "0"
        assert 'sh -c foo %command%' in novo
        assert len(novo.splitlines()) == len(texto.splitlines())


class TestAArvoreViva:
    def test_a_chave_mora_na_outra_arvore(self) -> None:
        """Medido em 19/08/2026 no `localconfig.vdf` da máquina de teste.

        As três árvores `apps` do arquivo, e onde cada chave estava::

            .../Software/Valve/Steam/apps   63 apps   LaunchOptions 63   UseSteamControllerConfig 0
            .../WebStorage/apps              3 apps   LaunchOptions  3   UseSteamControllerConfig 0
            UserLocalConfigStore/apps       11 apps   LaunchOptions 11   UseSteamControllerConfig 11

        Aplicar aqui a âncora do `ARVORE-ERRADA-01` (que é a certa para as
        `LaunchOptions`) seria escrever num lugar que a Steam não lê.
        """
        texto = _vdf(canonica={_FICTICIO07: "%command%"}, viva={_FICTICIO07: "0"})
        arvores = ponte.ler_arvores(texto)
        assert [a.caminho for a in arvores] == [
            "UserLocalConfigStore/Software/Valve/Steam/apps",
            "UserLocalConfigStore/apps",
        ]
        viva = ponte.arvore_viva(arvores)
        assert viva is not None
        assert viva.caminho == "UserLocalConfigStore/apps"

    def test_a_escrita_cai_na_arvore_viva_e_so_no_usuario(self) -> None:
        texto = _vdf(canonica={_FICTICIO07: "%command%"}, viva={_FICTICIO07: "0"})
        novo, _, _ = ponte.ligar_no_texto(texto, [_FICTICIO07])
        canonica, viva = ponte.ler_arvores(novo)
        assert canonica.chaves == {}
        assert viva.chaves[_FICTICIO07][0] == "2"

    def test_a_irma_global_acha_a_arvore_num_arquivo_sem_a_chave(self) -> None:
        """Perfil recém-criado: nenhum jogo tem a chave ainda."""
        texto = _vdf(canonica={_FICTICIO07: "%command%"}, viva={_FICTICIO07: None})
        viva = ponte.arvore_viva(ponte.ler_arvores(texto))
        assert viva is not None
        assert viva.caminho == "UserLocalConfigStore/apps"
        assert viva.irma_do_pssupport

    def test_sem_ancora_nenhuma_o_produto_recusa_escrever(self) -> None:
        """Nem a chave, nem a irmã. Escrever no escuro é o que não se faz."""
        texto = _vdf(canonica={_FICTICIO07: "%command%"}, viva={}, ps_support=None)
        novo, ligados, pulados = ponte.ligar_no_texto(texto, [_FICTICIO07])
        assert novo == texto
        assert ligados == []
        assert pulados == [(_FICTICIO07, ponte.ARVORE_DESCONHECIDA)]


class TestAsDuasReguas:
    def test_a_regua_bruta_e_a_estrutural_batem_no_layout_real(self) -> None:
        texto = _vdf(viva={_FICTICIO07: "0", _MMJ: "2", "888": "0"})
        arvores = ponte.ler_arvores(texto)
        assert ponte.contar_chave_cru(texto) == sum(len(a.chaves) for a in arvores)
        assert ponte.conferir_reguas(texto, arvores) is None

    def test_chave_fora_de_bloco_de_app_derruba_a_escrita(self) -> None:
        """Uma ocorrência que a navegação não sabe atribuir = recusa."""
        texto = _vdf(viva={_FICTICIO07: "0"}).replace(
            '\t"SteamController_PSSupport"',
            '\t"UseSteamControllerConfig"\t\t"1"\n\t"SteamController_PSSupport"',
        )
        arvores = ponte.ler_arvores(texto)
        assert ponte.contar_chave_cru(texto) == 2
        assert sum(len(a.chaves) for a in arvores) == 1
        novo, _ligados, pulados = ponte.ligar_no_texto(texto, [_FICTICIO07])
        assert novo == texto
        assert pulados == [(_FICTICIO07, ponte.REGUAS_DIVERGEM)]

    def test_duas_arvores_com_a_chave_e_ambiguidade_declarada(self) -> None:
        """O appid nas duas: daqui não dá para saber qual a Steam lê."""
        texto = _vdf(viva={_FICTICIO07: "0"}).replace(
            '\t\t\t\t"apps"\n\t\t\t\t{',
            '\t\t\t\t"apps"\n\t\t\t\t{\n'
            f'\t\t\t\t\t"{_FICTICIO07}"\n\t\t\t\t\t{{\n'
            '\t\t\t\t\t\t"UseSteamControllerConfig"\t\t"0"\n'
            "\t\t\t\t\t}",
        )
        assert ponte.arvore_viva(ponte.ler_arvores(texto)) is None
        novo, _, pulados = ponte.ligar_no_texto(texto, [_FICTICIO07])
        assert novo == texto
        assert pulados == [(_FICTICIO07, ponte.ARVORE_DESCONHECIDA)]

    def test_a_conferencia_da_escrita_e_uma_segunda_passada(self) -> None:
        """Escrever e acreditar no próprio relatório é o defeito da casa."""
        texto = _vdf(viva={_FICTICIO07: "0"})
        novo, ligados, _ = ponte.ligar_no_texto(texto, [_FICTICIO07])
        assert ponte.conferir_escrita(texto, novo, ligados) is None
        assert ponte.conferir_escrita(texto, texto, [_FICTICIO07]) == f"nao_ligou:{_FICTICIO07}"


class TestOEstadoEOsPortoes:
    @pytest.fixture()
    def casa(self, tmp_path: Path) -> Path:
        config = tmp_path / ".steam/steam/userdata/1/config"
        config.mkdir(parents=True)
        (config / "localconfig.vdf").write_text(
            _vdf(viva={_FICTICIO07: "0", _MMJ: "2"}), encoding="utf-8"
        )
        return tmp_path

    def _vdf_de(self, casa: Path) -> Path:
        return casa / ".steam/steam/userdata/1/config/localconfig.vdf"

    def test_o_estado_nomeia_o_jogo_pendente(self, casa: Path) -> None:
        estado = ponte.estado_da_ponte(casa, allowlist=[_FICTICIO07, _MMJ])
        assert [p.appid for p in estado.pendentes] == [_FICTICIO07]
        assert estado.ligados == [_MMJ]
        assert _FICTICIO07 in estado.frase()

    def test_com_a_steam_viva_adia_e_diz_que_adiou(
        self, casa: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A promessa honesta: a escrita só sobrevive com a Steam FECHADA."""
        monkeypatch.setattr(ponte, "steam_running", lambda: True)
        monkeypatch.setattr(ponte, "steam_game_running", lambda: False)
        antes = self._vdf_de(casa).read_text(encoding="utf-8")
        status, estado, _ = ponte.garantir_ponte(casa, allowlist=[_FICTICIO07])
        assert status == ponte.PONTE_ADIADA_STEAM
        assert self._vdf_de(casa).read_text(encoding="utf-8") == antes
        assert "assim que a Steam fechar" in estado.frase()

    def test_com_jogo_aberto_nem_cogita(
        self, casa: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Fechar a Steam com jogo aberto MATA o jogo. Este portão vem antes."""
        monkeypatch.setattr(ponte, "steam_running", lambda: True)
        monkeypatch.setattr(ponte, "steam_game_running", lambda: True)
        status, _, _ = ponte.garantir_ponte(casa, allowlist=[_FICTICIO07])
        assert status == ponte.PONTE_ADIADA_JOGO

    def test_com_a_steam_fechada_escreve_e_guarda_backup(
        self, casa: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(ponte, "steam_running", lambda: False)
        monkeypatch.setattr(ponte, "steam_game_running", lambda: False)
        status, _, detalhe = ponte.garantir_ponte(casa, allowlist=[_FICTICIO07])
        assert status == ponte.PONTE_LIGADA
        assert _valor(self._vdf_de(casa).read_text(encoding="utf-8"), _FICTICIO07) == "2"
        assert [d["appid"] for d in detalhe if d["desfecho"] == ponte.PONTE_LIGADA] == [
            _FICTICIO07
        ]
        backups = list(self._vdf_de(casa).parent.glob("*.bak.steam-input-ponte-*"))
        assert len(backups) == 1
        assert _valor(backups[0].read_text(encoding="utf-8"), _FICTICIO07) == "0"

    def test_dry_run_nao_escreve_com_a_steam_viva(
        self, casa: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(ponte, "steam_running", lambda: True)
        monkeypatch.setattr(ponte, "steam_game_running", lambda: False)
        antes = self._vdf_de(casa).read_text(encoding="utf-8")
        status, _, _ = ponte.garantir_ponte(
            casa, allowlist=[_FICTICIO07], dry_run=True
        )
        assert status == ponte.PONTE_LIGADA
        assert self._vdf_de(casa).read_text(encoding="utf-8") == antes

    def test_lista_vazia_nao_inventa_trabalho(
        self, casa: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(ponte, "steam_running", lambda: False)
        monkeypatch.setattr(ponte, "steam_game_running", lambda: False)
        status, _, _ = ponte.garantir_ponte(casa, allowlist=[])
        assert status == ponte.PONTE_NADA


class TestOProntuarioLigado:
    def test_todo_estorvo_automatico_tem_quem_o_cure(self) -> None:
        """A MORDIDA do item 2 da frente."""
        automaticos = {chave for chave, dados in _ESTORVOS.items() if dados[2]}
        assert automaticos, "nenhum estorvo automático — o modelo esvaziou"
        assert automaticos <= set(_CURAS), (
            f"estorvo automático sem cura ligada: {sorted(automaticos - set(_CURAS))}"
        )

    def test_a_excecao_inerte_deixou_de_ser_manual(self) -> None:
        """Era `automatica=False` com a cura mandando O USUÁRIO clicar na Steam."""
        estorvo = Estorvo(EXCECAO_INERTE)
        assert estorvo.automatica
        assert "Ligue o Steam Input" not in estorvo.a_cura
        assert "sozinho" in estorvo.a_cura
        assert "Steam fechar" in estorvo.a_cura

    def test_a_cura_automatica_liga_de_verdade(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """O fio inteiro: censo -> estorvo automático -> ponte -> vdf escrito."""
        steamapps = tmp_path / ".steam/steam/steamapps"
        (steamapps / "common/Ficticio07").mkdir(parents=True)
        (steamapps / f"appmanifest_{_FICTICIO07}.acf").write_text(
            '"AppState"\n{\n'
            f'\t"appid"\t\t"{_FICTICIO07}"\n'
            '\t"name"\t\t"Ficticio07"\n'
            '\t"installdir"\t\t"Ficticio07"\n}\n',
            encoding="utf-8",
        )
        config = tmp_path / ".steam/steam/userdata/1/config"
        config.mkdir(parents=True)
        vdf = config / "localconfig.vdf"
        vdf.write_text(
            _vdf(
                canonica={_FICTICIO07: "sh -c 'x' hefesto-launch %command%"},
                viva={_FICTICIO07: "0"},
            ),
            encoding="utf-8",
        )
        lista = tmp_path / ".config/hefesto-dualsense4unix/steam_input_apps.txt"
        lista.parent.mkdir(parents=True)
        lista.write_text(f"# ensaio\n{_FICTICIO07}\n", encoding="utf-8")
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / ".config"))
        monkeypatch.setattr(ponte, "steam_running", lambda: False)
        monkeypatch.setattr(ponte, "steam_game_running", lambda: False)

        cura = curar_o_que_e_automatico(tmp_path)

        assert cura.desfechos[EXCECAO_INERTE] == ponte.PONTE_LIGADA
        assert cura.tocados[EXCECAO_INERTE] == [_FICTICIO07]
        assert _valor(vdf.read_text(encoding="utf-8"), _FICTICIO07) == "2"

    def test_a_simulacao_nao_diz_consertei(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """HONESTIDADE-STEAM-01 aplicada aqui: no-op não vira anúncio de sucesso."""
        cura = Cura(
            status=CURA_FEITA,
            tocados={EXCECAO_INERTE: [_FICTICIO07]},
            simulacao=True,
        )
        assert "Consertaria" in cura.frase()
        assert "nada foi escrito" in cura.frase()
        assert "Consertei" not in cura.frase()

    def test_o_estorvo_continua_sendo_nomeado_enquanto_pendente(self) -> None:
        """Curar sozinho não é motivo para calar: enquanto a Steam está viva o"""
        ficha = Prontuario(
            appid=_FICTICIO07, nome="Ficticio07", raiz=Path("/jogo"),
            linha="sh -c 'x' hefesto-launch %command%",
            steam_input="0", na_allowlist=True,
        )
        assert EXCECAO_INERTE in [e.chave for e in ficha.estorvos]


_BASH = shutil.which("bash") or "/bin/bash"
_RAIZ = Path(__file__).resolve().parents[2]
_GUARDA = _RAIZ / "scripts" / "disable_steam_input.sh"
_DONO_DA_PONTE = _RAIZ / "src" / "hefesto_dualsense4unix" / "integrations"

_PONTE_DO_ENSAIO = """\
import runpy
import sys

DONO = {dono!r}
sys.path.insert(0, DONO)
import steam_launch_options as slo

_ler = slo.cmdline_de_pid


def _sem_o_jogo_da_maquina(pid):
    cmd = _ler(pid)
    return "" if slo._STEAM_LAUNCH_RE.search(cmd) else cmd


slo._cmdline_of = _sem_o_jogo_da_maquina
sys.argv[0] = DONO + "/steam_input_ponte.py"
runpy.run_path(sys.argv[0], run_name="__main__")
"""


class TestOGuardaConstroiAPonte:
    """O gatilho já existia: o `hefesto-steam-input-guard` acorda quando o"""

    @pytest.fixture()
    def ensaio(self, tmp_path: Path) -> dict[str, Any]:
        home = tmp_path / "home"
        vdf = home / ".steam/steam/userdata/1/config/localconfig.vdf"
        vdf.parent.mkdir(parents=True)
        vdf.write_text(
            _vdf(viva={_FICTICIO07: "0", _FICTICIO04: "2"}, ps_support="2"),
            encoding="utf-8",
        )
        lista = home / ".config/hefesto-dualsense4unix/steam_input_apps.txt"
        lista.parent.mkdir(parents=True)
        lista.write_text(f"# ensaio\n{_FICTICIO07}\n", encoding="utf-8")

        stubs = tmp_path / "stubs"
        stubs.mkdir()
        for nome, corpo in (
            ("pgrep", "exit 1"),
            ("steam", "exit 0"),
            ("sleep", "exit 0"),
        ):
            alvo = stubs / nome
            alvo.write_text(f"#!/bin/sh\n{corpo}\n", encoding="utf-8")
            alvo.chmod(0o755)
        ponte_py = tmp_path / "ponte_do_ensaio.py"
        ponte_py.write_text(
            _PONTE_DO_ENSAIO.format(dono=str(_DONO_DA_PONTE)), encoding="utf-8"
        )
        return {"home": home, "vdf": vdf, "stubs": stubs, "ponte_py": ponte_py}

    def _roda(
        self, ensaio: dict[str, Any], *args: str
    ) -> subprocess.CompletedProcess[str]:
        env = dict(os.environ)
        env["HOME"] = str(ensaio["home"])
        env["XDG_CONFIG_HOME"] = str(ensaio["home"] / ".config")
        env["PATH"] = f"{ensaio['stubs']}:/usr/bin:/bin"
        env["PONTE_PY"] = str(ensaio["ponte_py"])
        return subprocess.run(
            [_BASH, str(_GUARDA), *args],
            capture_output=True, text=True, check=False, env=env, timeout=120,
        )

    def test_bash_n_limpo(self) -> None:
        proc = subprocess.run(
            ["bash", "-n", str(_GUARDA)], capture_output=True, text=True, check=False
        )
        assert proc.returncode == 0, proc.stderr

    def test_o_guarda_desliga_o_de_fora_e_liga_o_da_lista(
        self, ensaio: dict[str, Any]
    ) -> None:
        """A MORDIDA no shell, e as duas metades no mesmo arquivo."""
        proc = self._roda(ensaio, "--apply-quiet")
        assert proc.returncode == 0, proc.stdout + proc.stderr
        texto = ensaio["vdf"].read_text(encoding="utf-8")
        assert _valor(texto, _FICTICIO07) == "2", proc.stdout
        assert _valor(texto, _FICTICIO04) == "0", proc.stdout
        assert '"SteamController_PSSupport"\t\t"0"' in texto

    def test_segunda_rodada_nao_mexe_em_nada(self, ensaio: dict[str, Any]) -> None:
        self._roda(ensaio, "--apply-quiet")
        depois_da_primeira = ensaio["vdf"].read_text(encoding="utf-8")
        backups_antes = len(list(ensaio["vdf"].parent.glob("*.bak.*")))

        proc = self._roda(ensaio, "--apply-quiet")

        assert proc.returncode == 0
        assert ensaio["vdf"].read_text(encoding="utf-8") == depois_da_primeira
        assert len(list(ensaio["vdf"].parent.glob("*.bak.*"))) == backups_antes
        assert "resultado=nada-a-fazer" in proc.stdout

    def test_o_status_nao_diz_tudo_limpo_com_a_excecao_inerte(
        self, ensaio: dict[str, Any]
    ) -> None:
        """O portão que olha para o lugar errado encerra a busca."""
        original = ensaio["vdf"].read_text(encoding="utf-8")

        proc = self._roda(ensaio, "--status")

        assert "resultado=precisa-corrigir" in proc.stdout
        assert "ponte pendente" in proc.stdout
        assert ensaio["vdf"].read_text(encoding="utf-8") == original

    def test_com_a_ponte_de_pe_o_status_fica_limpo(
        self, ensaio: dict[str, Any]
    ) -> None:
        """Contraprova: sem esta metade, um `precisa-corrigir` fixo passaria."""
        self._roda(ensaio, "--apply-quiet")

        proc = self._roda(ensaio, "--status")

        assert "resultado=nada-a-fazer" in proc.stdout
        assert "ponte pendente" not in proc.stdout
