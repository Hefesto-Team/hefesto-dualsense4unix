"""O daemon do Flatpak alcança o que o install cria em /run — O-FLATPAK-ALCANCA-O-BROKER-01."""

from __future__ import annotations

import ast
import errno
import os
import re
from pathlib import Path, PurePosixPath
from typing import Any

import pytest
import yaml

RAIZ = Path(__file__).resolve().parents[2]
PACOTE = RAIZ / "src" / "hefesto_dualsense4unix"
MANIFESTO = RAIZ / "flatpak" / "io.github.hefesto_team.hefesto_dualsense4unix.yml"
PAGINA = RAIZ / "docs" / "usage" / "flatpak.md"

FORA_DO_SANDBOX = ("broker",)

NAO_SE_EXPOE: dict[str, str] = {
    "/run/dbus": (
        "o código não o abre: o nome está ali para a caixa do `bwrap` o COBRIR com "
        "um tmpfs vazio (o leitor da modificação e a modificação, que com "
        "`bluetooth` só recebe o soquete do proxy); o barramento do sistema chega ao sandbox pelo "
        "`--system-talk-name`, nunca pelo arquivo do socket"
    ),
    "/run/media": (
        "o código não o abre: o nome está ali para a caixa do `bwrap` do leitor o devolver só de "
        "leitura, depois do tmpfs do `/run`, quando o sandbox o tem; o disco removível chega ao "
        "sandbox pelo que o Flatpak monta, nunca por esta linha"
    ),
    "/run/systemd": (
        "é a sonda de «há systemd?» do `daemon_actions`; dentro do sandbox a "
        "resposta certa é não, e o FLATPAK_ID já decide antes da pergunta"
    ),
    "/run/user": (
        "é o XDG_RUNTIME_DIR, e o que o produto usa dele vem pela linha "
        "`xdg-run/hefesto-dualsense4unix`"
    ),
}

PASTA_DO_FLATPAK = "/run/host"

MONTADO_PELO_FLATPAK: dict[str, str] = {
    "/run/host/os-release": (
        "o próprio Flatpak o monta, com o os-release do host, desde o 1.10 (medido no 1.18.1: "
        "a lista de `/run/host` do libflatpak traz `os-release`); num Flatpak mais velho o "
        "arquivo falta, o `/etc/os-release` de dentro é o do runtime, e a linha só perde o "
        "comando de pacote"
    ),
}

LIDOS_PELA_BIBLIOTECA: dict[str, str] = {
    "/run/udev/data": "libudev.so.1",
}

COBERTAS_PELA_CAIXA = frozenset({
    "ESCONDIDAS_NA_CAIXA", "ESCONDIDAS_NA_CAIXA_DO_LEITOR",
    "DEVOLVIDO_COM_A_PERMISSAO", "DEVOLVIDO_COM_A_REDE",
})

_RE_RUN = re.compile(r"(?<![\w:/])/run/[A-Za-z0-9_.@-]+(?:/[A-Za-z0-9_.@-]+)*")


def _docstrings(arvore: ast.AST) -> set[int]:
    ids: set[int] = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Expr) and isinstance(no.value, ast.Constant):
            ids.add(id(no.value))
    return ids


def _cobertas(arvore: ast.AST) -> set[int]:
    """As constantes das listas que a caixa do ``bwrap`` cobre ou devolve: ninguém as abre."""
    ids: set[int] = set()
    for no in ast.walk(arvore):
        alvos = (no.targets if isinstance(no, ast.Assign)
                 else [no.target] if isinstance(no, ast.AnnAssign) else [])
        if any(isinstance(a, ast.Name) and a.id in COBERTAS_PELA_CAIXA for a in alvos):
            ids |= {id(c) for c in ast.walk(no) if isinstance(c, ast.Constant)}
    return ids


def _ler_o_codigo() -> tuple[dict[str, list[str]], list[str], list[str]]:
    """Uma volta pelo pacote: ``(caminhos, partes, barramento de sistema)``."""
    caminhos: dict[str, list[str]] = {}
    partes: list[str] = []
    barramento: list[str] = []
    for arquivo in sorted(PACOTE.rglob("*.py")):
        relativo = arquivo.relative_to(PACOTE)
        if relativo.parts[0] in FORA_DO_SANDBOX:
            continue
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        docs = _docstrings(arvore) | _cobertas(arvore)
        for no in ast.walk(arvore):
            if (
                isinstance(no, ast.Attribute)
                and no.attr == "SYSTEM"
                and (
                    (isinstance(no.value, ast.Attribute) and no.value.attr == "BusType")
                    or (isinstance(no.value, ast.Name) and no.value.id == "BusType")
                )
            ):
                barramento.append(f"{relativo}:{no.lineno}")
                continue
            if not (isinstance(no, ast.Constant) and isinstance(no.value, str)):
                continue
            if id(no) in docs:
                continue
            if no.value.strip() in ("/run", "/run/"):
                partes.append(f"{relativo}:{no.lineno}")
            for casado in _RE_RUN.finditer(no.value):
                caminhos.setdefault(casado.group(0).rstrip("/"), []).append(
                    f"{relativo}:{no.lineno}"
                )
    return caminhos, partes, barramento


def linhas_de_run_do_manifesto() -> dict[str, str]:
    """``{caminho: modo}`` de cada ``--filesystem=/run/…`` do ``finish-args``."""
    args = yaml.safe_load(MANIFESTO.read_text(encoding="utf-8"))["finish-args"]
    linhas: dict[str, str] = {}
    for arg in args:
        if not arg.startswith("--filesystem=/run/"):
            continue
        caminho, _, modo = arg.removeprefix("--filesystem=").partition(":")
        linhas[caminho.rstrip("/")] = modo or "rw"
    return linhas


def expostos() -> dict[str, str]:
    """O que o Flatpak monta, e com que modo — o caminho vem do DONO de cada um."""
    from hefesto_dualsense4unix.app.actions.pecas_do_atualizador import MARCA_DO_OSTREE
    from hefesto_dualsense4unix.integrations.diario_do_radio import TRAVA_COMUM
    from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
        DEFAULT_SOCKET_PATH,
    )

    return {
        str(MARCA_DO_OSTREE): "ro",
        str(PurePosixPath(DEFAULT_SOCKET_PATH).parent): "ro",
        str(TRAVA_COMUM.parent): "rw",
        **dict.fromkeys(LIDOS_PELA_BIBLIOTECA, "ro"),
    }


def _debaixo_de(caminho: str, pasta: str) -> bool:
    return caminho == pasta or caminho.startswith(pasta + "/")


CAMINHOS, PARTES, BARRAMENTO_DE_SISTEMA = _ler_o_codigo()


def test_a_leitura_do_codigo_enxerga_os_tres_donos() -> None:
    """Controle: o varredor acha o socket e a trava; a base do udev é da biblioteca."""
    from hefesto_dualsense4unix.integrations.diario_do_radio import TRAVA_COMUM
    from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
        DEFAULT_SOCKET_PATH,
    )

    for dono in (DEFAULT_SOCKET_PATH, str(TRAVA_COMUM)):
        assert dono in CAMINHOS, f"o varredor não achou {dono}: a régua ficou cega"
    fonte = (PACOTE / "core" / "banco_do_udev.py").read_text(encoding="utf-8")
    for caminho, biblioteca in LIDOS_PELA_BIBLIOTECA.items():
        assert biblioteca in fonte, (
            f"{caminho} está no manifesto por causa da {biblioteca}, e o código não a chama mais"
        )
        assert caminho not in CAMINHOS, (
            f"o código voltou a citar {caminho}: o dono da leitura é a biblioteca, não o texto"
        )


@pytest.mark.parametrize("caminho", sorted(CAMINHOS))
def test_cada_caminho_de_run_do_daemon_tem_a_sua_linha(caminho: str) -> None:
    if any(_debaixo_de(caminho, pasta) for pasta in (*NAO_SE_EXPOE, *MONTADO_PELO_FLATPAK)):
        return
    linhas = linhas_de_run_do_manifesto()
    cobre = [linha for linha in linhas if _debaixo_de(caminho, linha)]
    assert cobre, (
        f"o daemon abre {caminho} ({', '.join(CAMINHOS[caminho])}) e o finish-args "
        "não o monta: dentro do sandbox ele responde ENOENT. Acrescente a linha "
        "`--filesystem=` ao manifesto, ou a razão de não expor em NAO_SE_EXPOE, ou, se o "
        "Flatpak já o monta, em MONTADO_PELO_FLATPAK"
    )


def test_cada_linha_de_run_do_manifesto_tem_o_modo_decidido() -> None:
    linhas = linhas_de_run_do_manifesto()
    decididos = expostos()
    assert linhas == decididos, (
        f"o manifesto monta {linhas} e o decidido é {decididos}. Um `:ro` na trava "
        "volta EROFS no O_RDWR; escrita no broker ou no udev é dar mais do que o "
        "código usa; a montagem do arquivo do socket fica presa ao socket velho"
    )
    for linha in linhas:
        assert linha in LIDOS_PELA_BIBLIOTECA or any(
            _debaixo_de(caminho, linha) for caminho in CAMINHOS
        ), (
            f"o manifesto monta {linha} e nenhum caminho do código mora ali"
        )


def test_o_que_nao_se_expoe_fica_fora_do_sandbox() -> None:
    linhas = linhas_de_run_do_manifesto()
    for pasta, porque in NAO_SE_EXPOE.items():
        assert not [linha for linha in linhas if _debaixo_de(linha, pasta)], (
            f"{pasta} não se monta no sandbox: {porque}"
        )
    args = yaml.safe_load(MANIFESTO.read_text(encoding="utf-8"))["finish-args"]
    assert any(a.startswith("--filesystem=xdg-run/hefesto-dualsense4unix") for a in args), (
        "sem a linha xdg-run, o /run/user que o código cita não chega ao sandbox"
    )


def test_a_trava_do_radio_escreve_e_por_isso_a_linha_nao_e_ro(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pergunta ao código: ele escreve na trava? E o que faz numa montagem ro?"""
    from hefesto_dualsense4unix.integrations import diario_do_radio as dr

    alvo = tmp_path / "radio.lock"
    fd, escreve = dr._abrir_a_trava(alvo)
    os.close(fd)
    assert escreve, "controle: numa pasta gravável o daemon escreve o dono da trava"

    real = os.open

    def montagem_so_de_leitura(caminho: Any, bandeiras: int, *args: Any, **kwargs: Any) -> int:
        if bandeiras & (os.O_RDWR | os.O_WRONLY):
            raise OSError(errno.EROFS, "montagem só de leitura", str(caminho))
        return real(caminho, bandeiras, *args, **kwargs)

    monkeypatch.setattr(dr.os, "open", montagem_so_de_leitura)
    try:
        fd_ro, _escreve = dr._abrir_a_trava(alvo)
    except OSError as erro:
        assert erro.errno == errno.EROFS, f"controle: o erro simulado era EROFS, veio {erro}"
    else:
        os.close(fd_ro)
        pytest.fail(
            "o `_abrir_a_trava` passou a recuar no EROFS: o comentário do manifesto "
            "que diz o contrário ficou velho (a linha segue sem `:ro`, porque o "
            "daemon escreve o dono)"
        )
    monkeypatch.undo()

    modo = linhas_de_run_do_manifesto().get(str(dr.TRAVA_COMUM.parent))
    assert modo == "rw", (
        f"a trava está montada como {modo!r}: o daemon abre o radio.lock com O_RDWR, "
        "e numa montagem só de leitura o EROFS derruba a trava inteira"
    )


def test_o_que_o_flatpak_ja_monta_nao_ganha_linha() -> None:
    linhas = linhas_de_run_do_manifesto()
    for pasta, porque in MONTADO_PELO_FLATPAK.items():
        assert _debaixo_de(pasta, PASTA_DO_FLATPAK), (
            f"{pasta} não mora em {PASTA_DO_FLATPAK}, a única pasta de /run que o Flatpak "
            "enche sozinho e que nenhuma linha `--filesystem=` alcança: dê a linha ou a razão "
            "em NAO_SE_EXPOE"
        )
        assert not [linha for linha in linhas if _debaixo_de(pasta, linha) or
                    _debaixo_de(linha, pasta)], (
            f"{pasta} não pede linha, e dar uma é dar mais do que o código usa: {porque}"
        )
        assert pasta in CAMINHOS, (
            f"o código não abre mais {pasta}: tire a razão de MONTADO_PELO_FLATPAK"
        )


def _os_release_de(tmp_path: Path, id_: str) -> Path:
    arquivo = tmp_path / f"os-release-{id_}"
    arquivo.write_text(f'ID={id_}\nPRETTY_NAME="Sistema {id_}"\n', encoding="utf-8")
    return arquivo


def test_dentro_do_sandbox_o_os_release_e_o_do_host_e_o_marcador_decide_o_gesto(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As duas respostas de dentro: o host vem do Flatpak; o marcador, da linha do manifesto.

    D-2111-O-SANDBOX-DO-FLATPAK-VE-O-MARCADOR-DE-IMAGEM-SO-LEITURA: um caminho a mais, só leitura.
    """
    from hefesto_dualsense4unix.app.actions import pecas_do_atualizador as pa

    assert str(pa.OS_RELEASE[0]) in MONTADO_PELO_FLATPAK, (
        "o primeiro os-release lido deixou de ser o que o Flatpak monta"
    )
    marca_do_produto = str(pa.MARCA_DO_OSTREE)
    host = _os_release_de(tmp_path, "fedora")
    runtime = _os_release_de(tmp_path, "freedesktop-sdk")
    monkeypatch.setattr(pa, "OS_RELEASE", (host, runtime))
    assert pa._nome_da_distro() == "Sistema fedora"

    monkeypatch.setattr(pa, "OS_RELEASE", (tmp_path / "ausente", runtime))
    assert pa._nome_da_distro() == "Sistema freedesktop-sdk", (
        "controle: sem o arquivo do host a resposta cai no runtime"
    )

    monkeypatch.setattr(pa, "OS_RELEASE", (host, runtime))
    marcador = tmp_path / "ostree-booted"
    monkeypatch.setattr(pa, "MARCA_DO_OSTREE", marcador)
    assert pa._gesto_do_sistema().endswith("sudo dnf upgrade"), (
        "controle: sem o marcador, o host Fedora recebe o comando do dnf"
    )
    marcador.write_text("", encoding="utf-8")
    assert pa._gesto_do_sistema() == "Atualize pelo gerenciador da distribuição", (
        "com o marcador visível, o sistema de imagem não leva comando de pacote"
    )
    assert linhas_de_run_do_manifesto().get(marca_do_produto) == "ro", (
        "o marcador só chega ao sandbox pela linha `:ro` do manifesto"
    )


def test_nenhum_caminho_de_run_se_monta_por_partes() -> None:
    assert not PARTES, (
        f"um caminho de /run montado por partes ({', '.join(PARTES)}): o varredor só "
        "lê o texto inteiro, e este caminho passaria sem linha no manifesto. Escreva "
        "o caminho inteiro numa constante"
    )


def test_a_pagina_do_flatpak_diz_cada_linha_de_run() -> None:
    """Nos dois sentidos: a linha que a página diz e o manifesto não tem é fato velho."""
    pagina = PAGINA.read_text(encoding="utf-8")
    args = yaml.safe_load(MANIFESTO.read_text(encoding="utf-8"))["finish-args"]
    no_manifesto = {arg for arg in args if arg.startswith("--filesystem=/run/")}
    na_pagina = set(re.findall(r"`(--filesystem=/run/[^`]+)`", pagina))
    assert no_manifesto <= na_pagina, (
        f"{sorted(no_manifesto - na_pagina)} está no manifesto e não na tabela de "
        "permissões de docs/usage/flatpak.md"
    )
    assert na_pagina <= no_manifesto, (
        f"{sorted(na_pagina - no_manifesto)} está na docs/usage/flatpak.md e o manifesto não tem"
    )
