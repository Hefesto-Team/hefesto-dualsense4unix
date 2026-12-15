import json
import re
import shlex
import subprocess
import sys
from importlib import metadata
from pathlib import Path

import pytest

pytest.importorskip("tomllib")

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "lista_do_que_o_produto_usa.py"


def _rodar(tmp_path: Path, trava: str) -> tuple[int, dict]:
    arquivo = tmp_path / "travas.txt"
    arquivo.write_text(trava, encoding="utf-8")
    saida = tmp_path / "fora" / "lista.json"
    feito = subprocess.run(
        [sys.executable, str(SCRIPT), "--trava", str(arquivo), "--saida", str(saida)],
        capture_output=True, text=True, timeout=60, check=False)
    return feito.returncode, json.loads(saida.read_text(encoding="utf-8")) if saida.exists() else {}


def _por_nome(lista: dict) -> dict[str, list[dict]]:
    achados: dict[str, list[dict]] = {}
    for componente in lista["components"]:
        achados.setdefault(componente["name"], []).append(componente)
    return achados


def test_a_dependencia_a_mais_na_trava_aparece_na_lista(tmp_path: Path) -> None:
    rc, lista = _rodar(tmp_path, "rich==15.0.0\n"
                                 "numpy==2.2.6 ; python_full_version < '3.11'\n"
                                 "numpy==2.5.5 ; python_full_version >= '3.11'\n"
                                 "Pacote_De.Mentira==1.2.3\n")
    assert rc == 0
    assert lista["bomFormat"] == "CycloneDX" and lista["specVersion"] == "1.5"
    assert lista["metadata"]["component"]["name"] == "hefesto-dualsense4unix"
    componentes = _por_nome(lista)
    assert sorted(componentes) == ["numpy", "pacote-de-mentira", "rich"]
    assert [c["properties"] for c in componentes["numpy"]] == [
        [{"name": "python:marcador", "value": f"python_full_version {faixa} '3.11'"}] for faixa in ("<", ">=")]
    mentira = componentes["pacote-de-mentira"][0]
    assert mentira["version"] == "1.2.3"
    assert mentira["purl"] == "pkg:pypi/pacote-de-mentira@1.2.3"
    assert "licenses" not in mentira and "properties" not in mentira
    assert len({c["bom-ref"] for c in lista["components"]}) == 4


def test_a_licenca_vem_do_metadado_instalado_na_mesma_versao(tmp_path: Path) -> None:
    versao = metadata.version("packaging")
    rc, lista = _rodar(tmp_path, f"packaging=={versao}\npackaging=={versao}.post999\n")
    assert rc == 0
    instalada, outra = _por_nome(lista)["packaging"]
    assert instalada.get("licenses") and "licenses" not in outra


def test_a_trava_vazia_nao_grava_lista(tmp_path: Path) -> None:
    rc, lista = _rodar(tmp_path, "# nada travado\n")
    assert rc == 2 and lista == {}


REGRA_DO_RADIO = "assets/82-nintendo-pro-nosniff.rules"
CAMINHO_DO_INSTALL = "/usr/local/lib/hefesto-dualsense4unix/"
RECEITAS = {
    "deb": "scripts/build_deb.sh",
    "arch": "packaging/arch/PKGBUILD",
    "fedora": "packaging/fedora/hefesto-dualsense4unix.spec",
    "nix": "packaging/nix/package.nix",
}
_PREFIXOS = (("${STAGING}", ""), ("$pkgdir", ""), ("%{buildroot}", ""), ("$out", ""),
             ("%{_datadir}", "/usr/share"), ("%{app_id}", "hefesto-dualsense4unix"),
             ("%{_udevrulesdir}", "/usr/lib/udev/rules.d"))
_FIM_DO_COMANDO = {"&&", "||", ";", "|"}


def _no_disco(caminho: str) -> str:
    for de, para in _PREFIXOS:
        caminho = caminho.replace(de, para)
    return caminho.rstrip("/") or "/"


def _alvos_da_regra() -> set[str]:
    texto = (RAIZ / REGRA_DO_RADIO).read_text(encoding="utf-8")
    return set(re.findall(rf"{re.escape(CAMINHO_DO_INSTALL)}([\w.-]+)", texto))


def _comandos(receita: str) -> list[list[str]]:
    texto = (RAIZ / receita).read_text(encoding="utf-8").replace("\\\n", " ")
    comandos = []
    for linha in texto.splitlines():
        try:
            palavras = shlex.split(linha, comments=True)
        except ValueError:
            continue
        atual: list[str] = []
        for palavra in palavras:
            if palavra in _FIM_DO_COMANDO:
                comandos.append(atual)
                atual = []
            else:
                atual.append(palavra)
        comandos.append(atual)
    return [c for c in comandos if c]


def _o_que_grava(comando: list[str]) -> set[str]:
    if comando[0] not in {"install", "cp"}:
        return set()
    if comando[0] == "install" and any(
            re.fullmatch(r"-[A-Za-z]*d[A-Za-z]*(m\d+)?", o) for o in comando[1:]):
        return set()
    soltas, pasta, i = [], None, 1
    while i < len(comando):
        if comando[i] == "-t":
            pasta, i = _no_disco(comando[i + 1]), i + 2
            continue
        if not comando[i].startswith("-"):
            soltas.append(comando[i])
        i += 1
    if pasta is None and len(soltas) >= 2:
        destino = soltas.pop()
        if not destino.endswith("/") and len(soltas) == 1:
            return {_no_disco(destino)}
        pasta = _no_disco(destino)
    if pasta is None:
        return set()
    return {f"{pasta}/{Path(s).name}" for s in soltas}


def _a_receita(receita: str) -> tuple[list[str], int, set[str], int]:
    chamadas, instalados, escritas = [], set(), []
    for indice, comando in enumerate(_comandos(receita)):
        if "scripts/regra_do_pacote.sh" in comando:
            posicao = comando.index("scripts/regra_do_pacote.sh")
            chamadas.append((indice, comando[posicao + 1:posicao + 4]))
            continue
        for arquivo in _o_que_grava(comando):
            instalados.add(arquivo)
            escritas.append((indice, arquivo))
    assert len(chamadas) == 1, (receita, chamadas)
    indice, argumentos = chamadas[0]
    pasta, nome = _no_disco(argumentos[1]), Path(argumentos[0]).name
    ultima = max([i for i, arquivo in escritas
                  if arquivo.rsplit("/", 1)[0] == pasta and arquivo.rsplit("/", 1)[1] in {nome, "$rules_file"}],
                 default=-1)
    return argumentos, indice, instalados, ultima


@pytest.mark.parametrize("formato", sorted(RECEITAS))
def test_a_regra_do_radio_acha_os_roteiros_em_todo_pacote(formato: str, tmp_path: Path) -> None:
    (regra, destino, roteiros), chamada, instalados, ultima_escrita = _a_receita(RECEITAS[formato])
    assert regra == REGRA_DO_RADIO
    assert ultima_escrita < chamada, f"{formato}: a regra do pacote é sobrescrita depois de gerada"
    assert _no_disco(destino) == ("/lib/udev/rules.d" if formato == "nix" else "/usr/lib/udev/rules.d")
    alvos = _alvos_da_regra()
    assert alvos == {"bt_active_mode.sh", "bt_nosniff_now.sh"}
    assert {a for a in alvos if f"{_no_disco(roteiros)}/{a}" not in instalados} == set(), formato
    no_disco = roteiros.replace("$out", "/nix/store/aaaa-hefesto").replace("%{_datadir}", "/usr/share").replace(
        "%{app_id}", "hefesto-dualsense4unix")
    feito = subprocess.run(["bash", str(RAIZ / "scripts" / "regra_do_pacote.sh"), str(RAIZ / regra),
                            str(tmp_path), no_disco], capture_output=True, text=True, timeout=30, check=False)
    assert feito.returncode == 0, feito.stderr
    gerada = (tmp_path / Path(regra).name).read_text(encoding="utf-8")
    testados = set(re.findall(r'TEST=="([^"]+)"', gerada))
    assert testados == {f"{no_disco}/{a}" for a in alvos}
    assert CAMINHO_DO_INSTALL not in gerada


def test_o_install_e_o_ajudante_do_host_poem_os_roteiros_onde_a_regra_crua_procura() -> None:
    alvos = _alvos_da_regra()
    camada = (RAIZ / "scripts" / "lib" / "camada_de_maquina.sh").read_text(encoding="utf-8")
    lista = re.search(r"for _btres_s in ([^;]+); do", camada)
    assert lista and alvos <= set(lista.group(1).split())
    ajudante = (RAIZ / "scripts" / "install-host-udev.sh").read_text(encoding="utf-8")
    for alvo in alvos:
        assert re.search(rf"\{{BTRES_SCRIPTS_SRC\}}/{re.escape(alvo)}' \"\n\s*cmd\+=\"{re.escape(CAMINHO_DO_INSTALL + alvo)};",
                         ajudante), alvo
    assert ".rules" not in (RAIZ / "scripts" / "build_appimage.sh").read_text(encoding="utf-8")


@pytest.mark.parametrize("gancho", ["uninstall.sh", "packaging/debian/prerm", "packaging/arch/hefesto-dualsense4unix.install",
                                    "packaging/fedora/hefesto-dualsense4unix.spec"])
def test_quem_desinstala_devolve_a_busca_le_ao_adaptador(gancho: str) -> None:
    texto = (RAIZ / gancho).read_text(encoding="utf-8")
    assert re.search(r"bt_active_mode\.sh['\"]? --devolver-le", texto), gancho
    for resto in ("le-desligado", "trava-na-busca-le.tsv.novo"):
        assert f"/var/lib/hefesto-dualsense4unix/{resto}" in texto, (gancho, resto)
