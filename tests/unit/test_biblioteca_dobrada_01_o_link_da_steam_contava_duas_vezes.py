"""BIBLIOTECA-DOBRADA-01 (16/08/2026) — o link da Steam contava tudo em dobro."""
from __future__ import annotations

from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations.jogos_locais import jogos_da_biblioteca_steam
from hefesto_dualsense4unix.integrations.steam_launch_options import (
    nome_do_appid,
    pastas_steamapps,
)


def _manifest(steamapps: Path, appid: str, nome: str) -> None:
    """O `appmanifest_<appid>.acf` como a Steam o escreve (tabs literais)."""
    steamapps.mkdir(parents=True, exist_ok=True)
    (steamapps / f"appmanifest_{appid}.acf").write_text(
        '"AppState"\n{\n'
        f'\t"appid"\t\t"{appid}"\n'
        f'\t"name"\t\t"{nome}"\n'
        f'\t"installdir"\t\t"{nome.replace(" ", "")}"\n'
        "}\n",
        encoding="utf-8",
    )


def _libraryfolders(steamapps: Path, caminhos: list[Path]) -> None:
    """O `libraryfolders.vdf`, cujo `path` aponta a RAIZ (sem `steamapps`)."""
    blocos = "".join(
        f'\t"{i}"\n\t{{\n\t\t"path"\t\t"{p}"\n\t}}\n'
        for i, p in enumerate(caminhos)
    )
    (steamapps / "libraryfolders.vdf").write_text(
        f'"libraryfolders"\n{{\n{blocos}}}\n', encoding="utf-8"
    )


@pytest.fixture()
def casa_com_link(tmp_path: Path) -> Path:
    """A forma REAL da máquina do usuário: `.steam/steam` é link, e o vdf cita o alvo."""
    real = tmp_path / ".steam/debian-installation"
    (real / "steamapps").mkdir(parents=True)
    (tmp_path / ".steam/steam").symlink_to(real, target_is_directory=True)

    steamapps = tmp_path / ".steam/steam/steamapps"
    _manifest(steamapps, "9950840", "Jogo Fictício B")
    _manifest(steamapps, "9949958", "FICTICIO04")
    _libraryfolders(steamapps, [real])
    return tmp_path


class TestAPastaNaoSaiRepetida:
    def test_o_link_e_o_alvo_valem_por_uma_pasta_so(self, casa_com_link: Path) -> None:
        """A MORDIDA. Sem a comparação por diretório real, aqui saem 2."""
        pastas = pastas_steamapps(casa_com_link)
        assert len(pastas) == 1, [str(p) for p in pastas]

    def test_o_caminho_devolvido_e_o_primeiro_visto_nao_o_resolvido(
        self, casa_com_link: Path
    ) -> None:
        """O texto que aparece na mensagem de erro continua o do link."""
        (pasta,) = pastas_steamapps(casa_com_link)
        assert pasta == casa_com_link / ".steam/steam/steamapps"

    def test_biblioteca_de_verdade_em_outro_disco_continua_entrando(
        self, casa_com_link: Path
    ) -> None:
        """Deduplicar não pode virar "só a primeira pasta"."""
        outro = casa_com_link / "mnt/Disco2"
        (outro / "steamapps").mkdir(parents=True)
        _manifest(outro / "steamapps", "9967153", "FICTICIO03")
        _libraryfolders(
            casa_com_link / ".steam/steam/steamapps",
            [casa_com_link / ".steam/debian-installation", outro],
        )

        pastas = pastas_steamapps(casa_com_link)
        assert len(pastas) == 2, [str(p) for p in pastas]
        assert outro / "steamapps" in pastas

    def test_biblioteca_inexistente_no_vdf_e_pulada(self, casa_com_link: Path) -> None:
        """Disco desmontado é comum, e não pode derrubar nem duplicar nada."""
        _libraryfolders(
            casa_com_link / ".steam/steam/steamapps",
            [casa_com_link / ".steam/debian-installation", Path("/mnt/nao-montado")],
        )
        assert len(pastas_steamapps(casa_com_link)) == 1


class TestQuemContaNaoContaEmDobro:
    def test_o_catalogo_lista_cada_jogo_uma_vez(self, casa_com_link: Path) -> None:
        jogos = jogos_da_biblioteca_steam(casa_com_link)
        assert [j.appid for j in jogos] == sorted({j.appid for j in jogos})
        assert len(jogos) == 2

    def test_varrer_as_pastas_a_mao_ve_cada_manifest_uma_vez(
        self, casa_com_link: Path
    ) -> None:
        """O gesto que ERROU: iterar as pastas e ler os `.acf` sem deduplicar."""
        vistos = [
            acf.name
            for pasta in pastas_steamapps(casa_com_link)
            for acf in sorted(pasta.glob("appmanifest_*.acf"))
        ]
        assert sorted(vistos) == [
            "appmanifest_9949958.acf",
            "appmanifest_9950840.acf",
        ]


class TestOQueJaFuncionavaContinua:
    def test_traducao_de_appid_em_nome(self, casa_com_link: Path) -> None:
        assert nome_do_appid("9950840", casa_com_link) == "Jogo Fictício B"

    def test_jogo_ausente_continua_devolvendo_none(self, casa_com_link: Path) -> None:
        assert nome_do_appid("9999999", casa_com_link) is None

    def test_casa_sem_steam_nenhuma_nao_levanta(self, tmp_path: Path) -> None:
        """Máquina sem Steam: uma pasta inexistente, e silêncio."""
        assert len(pastas_steamapps(tmp_path)) == 1
        assert nome_do_appid("9950840", tmp_path) is None
