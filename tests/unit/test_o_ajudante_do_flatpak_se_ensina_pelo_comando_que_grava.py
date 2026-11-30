"""O ajudante do Flatpak se ensina pelo comando que grava, em todo texto que o menciona.

A sprint O-AJUDANTE-DO-FLATPAK-SE-ENSINA-PELO-COMANDO-QUE-GRAVA-01, 30/11/2026. A fonte viva é o
ramo do sandbox do `scripts/install-host-udev.sh`, que imprime o comando que grava (`sudo bash
"$(flatpak info --show-location <id>)/files/bin/install-host-udev.sh"`). Toda linha de
`docs/usage/*.md`, do `README.md` e do `scripts/build_flatpak.sh` que mostra o ajudante do Flatpak
tem de trazer esse comando, e nenhuma usa `flatpak run --command=`, que roda o ajudante dentro do
sandbox, onde ele não grava.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

_RAIZ = Path(__file__).resolve().parents[2]
_AJUDANTE = _RAIZ / "scripts" / "install-host-udev.sh"
_CONSTRUTOR = _RAIZ / "scripts" / "build_flatpak.sh"
_FOLHAS_DE_TEXTO = [
    *sorted((_RAIZ / "docs" / "usage").glob("*.md")),
    _RAIZ / "README.md",
]
_FOLHAS_QUE_ENSINAM = [
    "docs/usage/troubleshooting.md",
    "docs/usage/flatpak.md",
    "docs/usage/instalacao.md",
    "scripts/build_flatpak.sh",
]

_ID_DO_APP = re.compile(r'^APP_ID="([^"]+)"', re.MULTILINE)


def _sem_o_escape_do_shell(linha: str, id_do_app: str | None) -> str:
    miolo = linha.strip()
    if miolo.startswith('echo "') and miolo.endswith('"'):
        linha = miolo[len('echo "'):-1]
    texto = linha.replace('\\"', '"').replace("\\$", "$")
    if id_do_app:
        texto = texto.replace("${APP_ID}", id_do_app)
    return texto


def o_comando_que_o_ajudante_imprime(script: str) -> str:
    """O comando do ramo do sandbox, sem o escape do shell e sem a opção do fim."""
    candidatas = [
        linha.strip()
        for linha in script.splitlines()
        if linha.strip().startswith("echo") and "flatpak info --show-location" in linha
    ]
    assert len(candidatas) == 1, f"o ajudante imprime {len(candidatas)} comandos do Flatpak"
    corpo = candidatas[0][len('echo "'):-1]
    corpo = re.sub(r"\$\{FLATPAK_ID:-([^}]+)\}", r"\1", corpo)
    corpo = corpo.replace("${_opcao}", "")
    return _sem_o_escape_do_shell(corpo, None).strip()


def as_mencoes_ao_ajudante(texto: str) -> list[tuple[int, str]]:
    """As linhas que mostram o ajudante do Flatpak, normalizadas, com o número da linha."""
    achado = _ID_DO_APP.search(texto)
    id_do_app = achado.group(1) if achado else None
    achadas = []
    for numero, linha in enumerate(texto.splitlines(), start=1):
        if "install-host-udev" not in linha:
            continue
        normal = _sem_o_escape_do_shell(linha, id_do_app)
        if "flatpak" in normal.lower():
            achadas.append((numero, normal))
    return achadas


def as_falhas(texto: str, comando: str) -> list[str]:
    falhas = []
    for numero, linha in as_mencoes_ao_ajudante(texto):
        if comando not in linha:
            falhas.append(f"linha {numero}: não traz o comando que grava: {linha.strip()}")
    for numero, linha in enumerate(texto.splitlines(), start=1):
        if "--command=install-host-udev" in linha:
            falhas.append(f"linha {numero}: roda o ajudante dentro do sandbox: {linha.strip()}")
    return falhas


def _comando_vivo() -> str:
    return o_comando_que_o_ajudante_imprime(_AJUDANTE.read_text(encoding="utf-8"))


def test_o_ajudante_imprime_o_comando_com_sudo_e_o_caminho_do_pacote() -> None:
    comando = _comando_vivo()
    assert comando.startswith('sudo bash "$(flatpak info --show-location ')
    assert comando.endswith('/files/bin/install-host-udev.sh"'), comando


@pytest.mark.parametrize("folha", _FOLHAS_DE_TEXTO, ids=lambda p: p.name)
def test_o_texto_mostra_o_comando_que_grava(folha: Path) -> None:
    falhas = as_falhas(folha.read_text(encoding="utf-8"), _comando_vivo())
    assert not falhas, f"{folha.relative_to(_RAIZ)}: " + "; ".join(falhas)


def test_o_construtor_diz_o_comando_e_o_que_o_desfaz() -> None:
    texto = _CONSTRUTOR.read_text(encoding="utf-8")
    assert not as_falhas(texto, _comando_vivo())
    mencoes = [linha for _, linha in as_mencoes_ao_ajudante(texto)]
    assert any(linha.rstrip().endswith('install-host-udev.sh"') for linha in mencoes)
    assert any(linha.rstrip().endswith('install-host-udev.sh" --remover') for linha in mencoes)


@pytest.mark.parametrize("caminho", _FOLHAS_QUE_ENSINAM)
def test_a_regua_enxerga_o_ajudante_nas_folhas_que_o_ensinam(caminho: str) -> None:
    texto = (_RAIZ / caminho).read_text(encoding="utf-8")
    assert as_mencoes_ao_ajudante(texto), f"{caminho}: a régua não achou menção e passaria vazia"


@pytest.mark.parametrize("caminho", _FOLHAS_QUE_ENSINAM)
def test_a_regua_le_o_ajudante_e_nao_as_folhas(caminho: str) -> None:
    script = _AJUDANTE.read_text(encoding="utf-8")
    de_mentira = script.replace("/files/bin/install-host-udev.sh", "/files/sbin/de-mentira.sh")
    assert de_mentira != script
    comando = o_comando_que_o_ajudante_imprime(de_mentira)
    texto = (_RAIZ / caminho).read_text(encoding="utf-8")
    assert as_falhas(texto, comando), f"{caminho}: o comando de mentira passou"


def test_o_conselho_antigo_reprova() -> None:
    antigo = (
        "```bash\n"
        "flatpak run --command=install-host-udev.sh io.github.hefesto_team.hefesto_dualsense4unix\n"
        "```\n"
    )
    assert len(as_falhas(antigo, _comando_vivo())) == 2
