from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from email.utils import parsedate_to_datetime
from importlib import metadata
from pathlib import Path

import pytest

tomllib = pytest.importorskip("tomllib")

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "lista_do_que_o_produto_usa.py"
FONTE = RAIZ / "scripts" / "check_a_fonte_gera_a_tela.py"


def test_o_pacote_fonte_leva_tudo_o_que_a_roda_instala() -> None:
    alvos = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["hatch"]["build"]["targets"]

    def coberto(arquivo: str, lista: list[str]) -> bool:
        return any(arquivo == c or arquivo.startswith(f"{c}/") for c in lista)

    versionados = subprocess.run(["git", "ls-files", "-z"], cwd=RAIZ, capture_output=True, text=True,
                                 check=True).stdout.split("\0")
    pedidos = list(alvos["wheel"]["shared-data"])
    da_roda = [a for a in versionados if coberto(a, pedidos)]
    assert [c for c in pedidos if not any(coberto(a, [c]) for a in da_roda)] == []
    assert [a for a in da_roda if not coberto(a, alvos["sdist"]["only-include"])] == []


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
COM_ROTEIRO_ROOT = {
    REGRA_DO_RADIO: {"bt_active_mode.sh", "bt_nosniff_now.sh"},
    "assets/83-hefesto-bond-snapshot.rules": {"bt_bonds_snapshot.sh"},
    "assets/systemd/hefesto-bt-bonds-snapshot.service": {"bt_bonds_snapshot.sh"},
}
CAMINHO_DO_INSTALL = "/usr/local/lib/hefesto-dualsense4unix/"
RECEITAS = {
    "deb": "scripts/build_deb.sh",
    "arch": "packaging/arch/PKGBUILD",
    "fedora": "packaging/fedora/hefesto-dualsense4unix.spec",
    "nix": "packaging/nix/package.nix",
}
_PREFIXOS = (("${STAGING}", ""), ("$pkgdir", ""), ("%{buildroot}", ""), ("$out", ""),
             ("%{_datadir}", "/usr/share"), ("%{app_id}", "hefesto-dualsense4unix"),
             ("%{_udevrulesdir}", "/usr/lib/udev/rules.d"), ("%{_unitdir}", "/usr/lib/systemd/system"))
_FIM_DO_COMANDO = {"&&", "||", ";", "|"}


def _no_disco(caminho: str) -> str:
    for de, para in _PREFIXOS:
        caminho = caminho.replace(de, para)
    return caminho.rstrip("/") or "/"


def _alvos_da_regra(arquivo: str = REGRA_DO_RADIO) -> set[str]:
    texto = (RAIZ / arquivo).read_text(encoding="utf-8")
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


def _a_receita(receita: str, arquivo: str) -> tuple[list[str], int, set[str], int]:
    chamadas, instalados, escritas = [], set(), []
    for indice, comando in enumerate(_comandos(receita)):
        if "scripts/regra_do_pacote.sh" in comando:
            posicao = comando.index("scripts/regra_do_pacote.sh")
            if comando[posicao + 1] == arquivo:
                chamadas.append((indice, comando[posicao + 1:posicao + 4]))
            continue
        for gravado in _o_que_grava(comando):
            instalados.add(gravado)
            escritas.append((indice, gravado))
    assert len(chamadas) == 1, (receita, chamadas)
    indice, argumentos = chamadas[0]
    pasta, nome = _no_disco(argumentos[1]), Path(argumentos[0]).name
    ultima = max([i for i, escrito in escritas
                  if escrito.rsplit("/", 1)[0] == pasta and escrito.rsplit("/", 1)[1] in {nome, "$rules_file"}],
                 default=-1)
    return argumentos, indice, instalados, ultima


@pytest.mark.parametrize("arquivo", sorted(COM_ROTEIRO_ROOT))
@pytest.mark.parametrize("formato", sorted(RECEITAS))
def test_a_regra_do_radio_acha_os_roteiros_em_todo_pacote(formato: str, arquivo: str, tmp_path: Path) -> None:
    (fonte, destino, roteiros), chamada, instalados, ultima_escrita = _a_receita(RECEITAS[formato], arquivo)
    assert fonte == arquivo
    assert ultima_escrita < chamada, f"{formato}: o arquivo do pacote é sobrescrito depois de gerado"
    vivo = "/lib/udev/rules.d" if arquivo.endswith(".rules") else "/lib/systemd/system"
    assert _no_disco(destino) == (vivo if formato == "nix" else f"/usr{vivo}")
    alvos = _alvos_da_regra(arquivo)
    assert alvos == COM_ROTEIRO_ROOT[arquivo]
    assert {a for a in alvos if f"{_no_disco(roteiros)}/{a}" not in instalados} == set(), formato
    no_disco = roteiros.replace("$out", "/nix/store/aaaa-hefesto").replace("%{_datadir}", "/usr/share").replace(
        "%{app_id}", "hefesto-dualsense4unix")
    feito = subprocess.run(["bash", str(RAIZ / "scripts" / "regra_do_pacote.sh"), str(RAIZ / arquivo),
                            str(tmp_path), no_disco], capture_output=True, text=True, timeout=30, check=False)
    assert feito.returncode == 0, feito.stderr
    gerada = (tmp_path / Path(arquivo).name).read_text(encoding="utf-8")
    chamados = set(re.findall(r'(?:TEST=="|ExecStart=)(/[^"\s]+)', gerada))
    assert chamados == {f"{no_disco}/{a}" for a in alvos}
    assert CAMINHO_DO_INSTALL not in gerada
    escreve = {p for linha in re.findall(r"^ReadWritePaths=(.+)$", gerada, re.MULTILINE) for p in linha.split()}
    criadas = {f"/var/lib/{p}" for linha in re.findall(r"^StateDirectory=(.+)$", gerada, re.MULTILINE)
               for p in linha.split()}
    assert {p for p in escreve if not p.startswith("-")} <= criadas, f"{arquivo}: a unit falha sem a pasta no PC"
    if formato == "fedora":
        arquivos = (RAIZ / RECEITAS[formato]).read_text(encoding="utf-8").split("%files", 1)[1].splitlines()
        assert f"{destino.replace('%{buildroot}', '').rstrip('/')}/{Path(arquivo).name}" in arquivos


@pytest.mark.parametrize("unit", sorted(str(u.relative_to(RAIZ)) for u in [
    *(RAIZ / "assets").rglob("*.service"), *(RAIZ / "assets" / "systemd").glob("*-dropin-*.conf")]))
def test_toda_unit_cria_a_pasta_de_estado_em_que_escreve(unit: str) -> None:
    texto = (RAIZ / unit).read_text(encoding="utf-8")
    escreve = {p for linha in re.findall(r"^ReadWritePaths=(.+)$", texto, re.MULTILINE) for p in linha.split()}
    criadas = set() if unit.endswith(".conf") else {
        f"/var/lib/{p}" for linha in re.findall(r"^StateDirectory=(.+)$", texto, re.MULTILINE) for p in linha.split()}
    assert {p for p in escreve if p.startswith("/var/lib/")} <= criadas, f"{unit}: a unit falha sem a pasta no PC"


@pytest.mark.parametrize("formato", ["arch", "fedora"])
def test_o_espelho_das_regras_vai_cru_em_todo_pacote(formato: str) -> None:
    comandos = _comandos(RECEITAS[formato])
    espelho = [i for i, c in enumerate(comandos) if c[0] == "install" and any(
        _no_disco(p) == "/usr/share/hefesto-dualsense4unix/udev-rules" for p in c)]
    gerada = min(i for i, c in enumerate(comandos) if "scripts/regra_do_pacote.sh" in c)
    assert espelho and espelho[0] < gerada, formato
    assert _no_disco(comandos[espelho[0]][-1]) == "/usr/lib/udev/rules.d/*.rules"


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


def test_as_regras_do_wireplumber_viajam_com_o_script_que_as_poe(tmp_path: Path) -> None:
    script = "scripts/fix_wireplumber_default_source.sh"
    (lida,) = set(re.findall(r'_SRC="\$\{ROOT_DIR\}/(.+)/\$', (RAIZ / script).read_text(encoding="utf-8")))
    pasta = f"share/hefesto-dualsense4unix/{lida}"
    projeto = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))
    assert projeto["tool"]["hatch"]["build"]["targets"]["wheel"]["shared-data"][lida] == pasta
    assert "%{_datadir}/%{app_id}/assets/\n" in (RAIZ / RECEITAS["fedora"]).read_text(encoding="utf-8")
    assert "git ls-files -z -- assets" in (RAIZ / RECEITAS["deb"]).read_text(encoding="utf-8")
    assert any(c[0] == "install" and f"$WORK_DIR/usr/{pasta}/" in c and c[-1] == f"$HERE/{lida}/*"
               for c in _comandos("scripts/build_appimage.sh"))
    lar = tmp_path / "lar-na-caixa"
    lar.mkdir()
    ambiente = {"HOME": str(lar), "PATH": "/usr/bin:/bin", "HEFESTO_MARCA_SANDBOX": str(RAIZ / script)}
    pelo_doctor = f'source "{RAIZ}/scripts/doctor.sh"; fix_audio_do_wireplumber; exit 1'
    for gesto, modo in (([str(RAIZ / script), "--nunca-dorme"], "--nunca-dorme"), (["-c", pelo_doctor], "--install")):
        feito = subprocess.run(["bash", *gesto], capture_output=True, text=True, timeout=30, check=False, env=ambiente)
        assert feito.returncode == 1
        assert f"/files/share/hefesto-dualsense4unix/{script}\" {modo}" in feito.stdout + feito.stderr
    assert not list(lar.iterdir())


@pytest.mark.parametrize("gancho", ["uninstall.sh", "packaging/debian/prerm", "packaging/arch/hefesto-dualsense4unix.install",
                                    "packaging/fedora/hefesto-dualsense4unix.spec"])
def test_quem_desinstala_devolve_a_busca_le_ao_adaptador(gancho: str) -> None:
    texto = (RAIZ / gancho).read_text(encoding="utf-8")
    assert re.search(r"bt_active_mode\.sh['\"]? --devolver-le", texto), gancho
    for resto in ("le-desligado", "trava-na-busca-le.tsv.novo"):
        assert f"/var/lib/hefesto-dualsense4unix/{resto}" in texto, (gancho, resto)


DKMS = RAIZ / "assets" / "dkms"
SERIES = sorted(p for p in DKMS.rglob("patch") if p.is_dir())
MUDADO = re.compile(r"^\+\+\+ b/(\S+)", re.MULTILINE)


def _soma(arquivo: Path) -> str:
    return hashlib.sha256(arquivo.read_bytes()).hexdigest()


def _aviso_de_mudanca(fonte: Path) -> str:
    spdx, resto = fonte.read_text(encoding="utf-8").split("\n", 1)
    assert "SPDX-License-Identifier: GPL-2.0" in spdx, fonte
    assert resto.startswith("/*\n * Modified by the Hefesto - DualSense4Unix project\n"), fonte
    return resto.partition("*/")[0]


@pytest.mark.parametrize("serie", [str(s.relative_to(DKMS)) for s in SERIES])
def test_o_fonte_do_kernel_mudado_diz_o_que_mudou_e_quando(serie: str, tmp_path: Path) -> None:
    pasta = (DKMS / serie).parent
    modulo = DKMS / serie.split("/", 1)[0]
    baseline = (modulo / "patch" / "BASELINE").read_text(encoding="utf-8")
    patches = {p: p.read_text(encoding="utf-8") for p in sorted((DKMS / serie).glob("*.patch"))}
    if pasta == modulo:
        assert re.findall(r"^PATCH(?:_\d+)?=(\S+)$", baseline, re.MULTILINE) == [p.name for p in patches]
    alvos = sorted({a for t in patches.values() for a in MUDADO.findall(t)})
    assert alvos
    for alvo in alvos:
        nome = Path(alvo).name
        fonte = pasta / nome if (pasta / nome).is_file() else modulo / nome
        ditos = dict(re.findall(r"^ \*   (\d{4}) \(([\d, -]+)\): \S", _aviso_de_mudanca(fonte), re.MULTILINE))
        assert sorted(ditos) == [p.name[:4] for p, t in patches.items() if alvo in MUDADO.findall(t)], nome
        for patch, texto in patches.items():
            nasceu = re.search(r"^Date: (.+)$", texto, re.MULTILINE)
            assert nasceu, patch.name
            if patch.name[:4] in ditos:
                datas = ditos[patch.name[:4]].split(", ")
                assert max(datas) >= parsedate_to_datetime(nasceu[1]).date().isoformat(), patch.name
        assert _soma(fonte) in re.findall(r"SHA256_PATCHED_\w+=(\w+)", baseline), nome
        (tmp_path / alvo).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(fonte, tmp_path / alvo)
    if not shutil.which("patch"):
        pytest.skip("sem o patch(1) neste PC")
    for patch in reversed(patches):
        volta = subprocess.run(["patch", "-R", "-p1", "-F0", "-i", str(patch)], cwd=tmp_path,
                               capture_output=True, text=True, timeout=30, check=False)
        assert volta.returncode == 0, (patch.name, volta.stdout)
    de_fabrica = set(re.findall(r"SHA256_VANILLA_\w+=(\w+)", baseline))
    assert {a for a in alvos if _soma(tmp_path / a) not in de_fabrica} == set()


def test_a_pagina_do_driver_da_nintendo_cita_as_linhas_do_fonte_de_hoje() -> None:
    fonte = DKMS / "hid-nintendo" / "hid-nintendo.c"
    linhas = fonte.read_text(encoding="utf-8").splitlines()
    pagina = (RAIZ / "docs/protocol/driver-hid-nintendo.md").read_text(encoding="utf-8")
    assert _soma(fonte) in pagina
    assert set(re.findall(r"(\d{4}) linhas", pagina)) == {str(len(linhas))}
    citadas = re.findall(r"`(\w+)`\s+\(`hid-nintendo\.c:(\d+)`", pagina)
    assert len(citadas) > 5
    assert [c for c in citadas if c[0] not in linhas[int(c[1]) - 1]] == []


def test_a_regra_derivada_do_pydualsense_diz_a_licenca_na_linha_2() -> None:
    linha = (RAIZ / "assets" / "73-hefesto-ps5-controller.rules").read_text(encoding="utf-8").splitlines()[1]
    assert linha.startswith("# ") and all(p in linha for p in ("pydualsense", "MIT", "Copyright (c) 2020", "NOTICE"))


@pytest.mark.parametrize("pasta", ["bluez-5.87", "bluez-5.88/recorte", "bluez-5.88/recorte-r7", "udev/de-terceiros",
                                   "systemd/de-terceiros"])
def test_a_copia_de_terceiro_nos_testes_diz_a_origem_e_a_licenca(pasta: str) -> None:
    raiz = RAIZ / "tests" / "fixtures" / pasta
    leia = (raiz / "LEIA.md").read_text(encoding="utf-8")
    copias = {str(f.relative_to(raiz)) for f in raiz.rglob("*") if f.is_file() and f.name != "LEIA.md"}
    assert copias and {c for c in copias if f"`{c}`" not in leia} == set()
    assert "https://" in leia and "Copyright" in leia
    if "GPL" in leia:
        textos = re.findall(r"LICENSES/[\w.-]+\.txt", leia)
        assert textos and all((RAIZ / t).is_file() for t in textos)


RELEASE = RAIZ / "scripts" / "release"
FONTES = "FONTES-DE-TERCEIROS.txt"
PECAS = json.loads((RAIZ / "packaging/terceiros/pecas.json").read_text(encoding="utf-8"))


def _release(roteiro: str, *args: object) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(RELEASE / roteiro), *map(str, args)], capture_output=True, text=True,
                          check=False)


def test_o_deb_leva_o_copyright_gerado_do_notice(tmp_path: Path) -> None:
    saida = tmp_path / "doc" / "copyright"
    r = _release("copyright_do_pacote.py", saida)
    assert r.returncode == 0, r.stderr
    texto = saida.read_text(encoding="utf-8")
    linhas = {ln.strip() for ln in texto.splitlines()}
    assert {ln.strip() for ln in (RAIZ / "NOTICE").read_text(encoding="utf-8").splitlines() if ln.strip()} <= linhas
    blocos = {m[1]: m[2] for m in re.finditer(r"^Files: \*/dkms/([\w-]+)/\*\n(?:.+\n)+?License: (.+)$", texto, re.M)}
    assert set(blocos) == {p.name for p in DKMS.iterdir() if p.is_dir()}
    for curta in {c for x in blocos.values() for c in re.split(r" and | or ", x)} | {"GPL-3+"}:
        assert re.search(rf"^License: {re.escape(curta)}\n .+", texto, re.M), curta
    assert blocos["rtw88-usb"] == "GPL-2 or BSD-3-clause"
    assert re.search(r'copyright_do_pacote\.py "\$\{STAGING\}/usr/share/doc/hefesto-dualsense4unix/copyright"',
                     (RAIZ / "scripts/build_deb.sh").read_text(encoding="utf-8"))


@pytest.mark.parametrize("arquivo", ["packaging/arch/PKGBUILD", "packaging/fedora/hefesto-dualsense4unix.spec",
                                     "flatpak/io.github.hefesto_team.hefesto_dualsense4unix.metainfo.xml"])
def test_o_campo_de_licenca_do_pacote_com_modulo_de_kernel_diz_as_tres_licencas(arquivo: str) -> None:
    campo = re.search(r"^(?:license=|License: |\s*<project_license>).+$", (RAIZ / arquivo).read_text(encoding="utf-8"), re.M)
    assert campo and all(x in campo[0] for x in ("GPL-3.0-or-later", "GPL-2.0-or-later", "(GPL-2.0-only OR BSD-3-Clause)"))


@pytest.mark.parametrize("receita", ["scripts/build_deb.sh", "packaging/arch/PKGBUILD", "packaging/fedora/hefesto-dualsense4unix.spec",
                                     "flatpak/io.github.hefesto_team.hefesto_dualsense4unix.yml"])
def test_o_pacote_com_modulo_de_kernel_leva_os_textos_das_licencas(receita: str) -> None:
    assert re.search(r"^\s*(?:- )?cp -a LICENSES\b", (RAIZ / receita).read_text(encoding="utf-8"), re.M)


def test_o_aviso_do_mingw_vai_ao_lado_das_dll() -> None:
    aviso = (RAIZ / "assets/gdk-runtime/LICENCA-DA-ORIGEM.txt").read_text(encoding="utf-8")
    for trecho in ("the mingw-w64 project", "Redistributions in binary form must reproduce", "Lucent Technologies"):
        assert trecho in aviso


def _pacote_python(site: Path, nome: str, versao: str = "1.0", com_texto: bool = True) -> None:
    info = site / f"{nome}-{versao}.dist-info"
    info.mkdir(parents=True)
    (info / "METADATA").write_text(f"Name: {nome}\nVersion: {versao}\nLicense-Expression: MIT\n", encoding="utf-8")
    if com_texto:
        (info / "LICENSE").write_text("MIT", encoding="utf-8")


def _appdir(raiz: Path) -> tuple[Path, Path]:
    pecas = PECAS["appimage"]
    lib = raiz / "opt/python3.12/lib/python3.12"
    for modulo in [*pecas["modulos_fora"], "_ssl"]:
        alvo = lib / "lib-dynload" / f"{modulo}.cpython-312-x86_64-linux-gnu.so"
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.touch()
    (lib / "tkinter").mkdir()
    (raiz / "usr/lib").mkdir(parents=True)
    for so in [*pecas["bibliotecas_fora"], *(a for b in pecas["bibliotecas"] for a in b["arquivos"])]:
        (raiz / "usr/lib" / so).touch()
    _pacote_python(lib / "site-packages", "peca")
    return raiz, lib


def test_o_appimage_so_leva_biblioteca_com_licenca_e_endereco_do_fonte(tmp_path: Path) -> None:
    appdir, lib = _appdir(tmp_path / "certo")
    r = _release("fontes_de_terceiros.py", "appimage", appdir)
    assert r.returncode == 0, r.stderr
    levadas = {p.name for p in (appdir / "usr/lib").iterdir()}
    assert levadas == {a for b in PECAS["appimage"]["bibliotecas"] for a in b["arquivos"]}
    assert not {x for x in levadas if re.search("readline|gdbm|tcl|tk8|ncurses", x)}
    assert [p.name.split(".")[0] for p in (lib / "lib-dynload").iterdir()] == ["_ssl"] and not (lib / "tkinter").exists()
    doc = appdir / "usr/share/doc/hefesto-dualsense4unix"
    lista = (doc / FONTES).read_text(encoding="utf-8")
    for b in PECAS["appimage"]["bibliotecas"]:
        assert f"{b['nome']} {b['versao']}\n  licença: {b['licenca']}\n  fonte: https://" in lista
        assert not b.get("texto") or (doc / "licencas" / b["texto"]).stat().st_size > 500
    assert "https://pypi.org/project/peca/1.0/" in lista

    estranha, _ = _appdir(tmp_path / "estranha")
    (estranha / "usr/lib/libnova.so.1").touch()
    r = _release("fontes_de_terceiros.py", "appimage", estranha)
    assert r.returncode and "libnova.so.1" in r.stderr

    usa, lib_usa = _appdir(tmp_path / "usa")
    (lib_usa / "site-packages/quem_usa.py").write_text("import readline\n", encoding="utf-8")
    r = _release("fontes_de_terceiros.py", "appimage", usa)
    assert r.returncode and "quem_usa.py" in r.stderr

    receita = (RAIZ / "scripts/build_appimage.sh").read_text(encoding="utf-8")
    assert receita.index("--no-packaging") < receita.index("fontes_de_terceiros.py appimage") < receita.index("--runtime-file")


def test_a_release_publica_onde_esta_o_fonte_de_terceiros(tmp_path: Path) -> None:
    site, listas = tmp_path / "site", tmp_path / "listas"
    _pacote_python(site, "peca")
    manifesto = RAIZ / "flatpak/io.github.hefesto_team.hefesto_dualsense4unix.yml"
    for args in (("python", site, listas / "deb.txt"), ("flatpak", manifesto, site, listas / "flatpak.txt"),
                 ("juntar", listas, tmp_path / FONTES)):
        r = _release("fontes_de_terceiros.py", *args)
        assert r.returncode == 0, r.stderr
    junta = (tmp_path / FONTES).read_text(encoding="utf-8")
    assert junta.count("peca 1.0") == 1 and "vai em: deb, flatpak" in junta
    texto_do_manifesto = manifesto.read_text(encoding="utf-8")
    for nome in PECAS["flatpak"]:
        assert re.search(rf"^{nome} \d", junta, re.M) and f"/app/share/licenses/{nome}" in texto_do_manifesto

    _pacote_python(site, "sem-texto", com_texto=False)
    r = _release("fontes_de_terceiros.py", "python", site, tmp_path / "x.txt")
    assert r.returncode and "sem-texto" in r.stderr

    fluxo = (RAIZ / ".github/workflows/release.yml").read_text(encoding="utf-8")
    assert fluxo.index("fontes_de_terceiros.py juntar") < fluxo.index("sums.py gerar")
    assert re.search(rf"--exigir .*'{FONTES}'", fluxo)
    assert fluxo.count("name: fontes-") == 3
    assert f"`{FONTES}`" in (RELEASE / "changelog.py").read_text(encoding="utf-8")


def test_as_notas_da_versao_dizem_que_o_appimage_nao_abre_janela() -> None:
    notas = (RELEASE / "changelog.py").read_text(encoding="utf-8")
    pagina = (RAIZ / "docs/usage/instalacao.md").read_text(encoding="utf-8")
    for linha in (re.search(r"^- `\.AppImage`:.*$", notas, re.M), re.search(r"^\| `\*\.AppImage` \|.*$", pagina, re.M)):
        assert linha and "sem a janela" in linha[0] and "rode no terminal" in linha[0], linha


def test_o_fluxo_do_enxuto_baixa_o_roteiro_desta_arvore():
    roteiro = (RAIZ / "scripts/enxuto.py").read_bytes()
    certo = {
        "ENXUTO_BLOB": hashlib.sha1(b"blob %d\0" % len(roteiro) + roteiro, usedforsecurity=False).hexdigest(),
        "ENXUTO_SOMA": hashlib.sha256(roteiro).hexdigest(),
    }
    fluxo = (RAIZ / ".github/workflows/enxuto.yml").read_text(encoding="utf-8")
    fixados = dict(re.findall(r"^ +(ENXUTO_\w+): (\S+)$", fluxo, re.M))
    assert fixados == certo, f"scripts/enxuto.py mudou: no enxuto.yml, no mesmo commit, escreva {certo}"


def _repo_com_tela(pasta: Path, desenho: str = "assets/peca.svg") -> Path:
    gerar = pasta / "src/hefesto_dualsense4unix/interface/gerar.py"
    gerar.parent.mkdir(parents=True)
    gerar.write_text(f"from pathlib import Path\nPath('{desenho}').read_text()\n", encoding="utf-8")
    (pasta / desenho).parent.mkdir(parents=True)
    (pasta / desenho).write_text("<svg/>", encoding="utf-8")
    _git_da_fonte(pasta, "init", "-q")
    return pasta


def _git_da_fonte(pasta: Path, *args: str, quando: str = "2026-12-01T12:00:00Z") -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false",
                    "-c", "core.hooksPath=/dev/null", *args], cwd=pasta, check=True, capture_output=True,
                   env={**os.environ, "GIT_AUTHOR_DATE": quando, "GIT_COMMITTER_DATE": quando})


def _tag(pasta: Path, nome: str, quando: str, assinada: bool = True) -> None:
    selo = "\n-----BEGIN SSH SIGNATURE-----\nAAAA\n-----END SSH SIGNATURE-----\n" if assinada else ""
    _git_da_fonte(pasta, "tag", "-a", "--cleanup=verbatim", nome, "-m", f"{nome}{selo}", quando=quando)


def _conferir_a_fonte(pasta: Path, *args: str) -> tuple[int, str]:
    feito = subprocess.run([sys.executable, str(FONTE), "--raiz", str(pasta), *args], capture_output=True, text=True,
                           check=False, timeout=120)
    return feito.returncode, feito.stdout + feito.stderr


def test_a_tela_sai_so_do_que_o_git_guarda() -> None:
    indice = subprocess.run(["git", "write-tree"], cwd=RAIZ, capture_output=True, text=True, check=True).stdout.strip()
    rc, dito = _conferir_a_fonte(RAIZ, indice)
    assert rc == 0, dito


def test_o_desenho_fora_do_git_reprova_mesmo_estando_no_disco(tmp_path: Path) -> None:
    repo = _repo_com_tela(tmp_path)
    _git_da_fonte(repo, "add", "src")
    _git_da_fonte(repo, "commit", "-q", "-m", "sem o desenho")
    rc, dito = _conferir_a_fonte(repo)
    assert rc == 1 and "peca.svg" in dito, dito
    _git_da_fonte(repo, "add", "assets")
    _git_da_fonte(repo, "commit", "-q", "-m", "com o desenho")
    assert _conferir_a_fonte(repo)[0] == 0


def test_a_receita_da_fonte_e_a_regua_escolhem_a_ultima_publicada(tmp_path: Path) -> None:
    repo = _repo_com_tela(tmp_path)
    _git_da_fonte(repo, "add", "src")
    _git_da_fonte(repo, "commit", "-q", "-m", "publicada sem o desenho")
    assert _conferir_a_fonte(repo, "--publicada")[0] == 75
    _tag(repo, "v0.9.5.9", "2026-12-21T12:00:00Z")
    _git_da_fonte(repo, "add", "assets")
    _git_da_fonte(repo, "commit", "-q", "-m", "com o desenho")
    _tag(repo, "v4.0.0", "2026-07-24T12:00:00Z")
    _tag(repo, "v0.9.6.0", "2026-12-26T12:00:00Z", assinada=False)
    rc, dito = _conferir_a_fonte(repo, "--publicada")
    assert rc == 1 and dito.startswith("v0.9.5.9: "), dito
    for pagina in ("README.md", "docs/usage/instalacao.md"):
        receita = re.search(r'git checkout -B dev "\$\((.*?)\)"\n', (RAIZ / pagina).read_text(encoding="utf-8"), re.S)
        assert receita, pagina
        escolhida = subprocess.run(["bash", "-c", receita[1]], cwd=repo, capture_output=True, text=True, check=True).stdout
        assert escolhida.strip() == "v0.9.5.9", pagina


def test_a_falta_conhecida_da_publicada_e_dita_com_a_cura_e_so_ela_passa(tmp_path: Path) -> None:
    repo = _repo_com_tela(tmp_path, "assets/control-svg/steam.svg")
    _git_da_fonte(repo, "add", "src")
    _git_da_fonte(repo, "commit", "-q", "-m", "publicada sem o desenho")
    _tag(repo, "v0.9.5.9", "2026-12-21T12:00:00Z")
    rc, dito = _conferir_a_fonte(repo, "--publicada")
    assert rc == 0 and "a tela não sai da fonte" in dito and "27/12/2026" in dito and "0.9.6.0" in dito, dito
    assert _conferir_a_fonte(repo, "v0.9.5.9")[0] == 1
    assert _conferir_a_fonte(repo, "--publicada", "HEAD")[0] == 1
    _tag(repo, "v0.9.6.0", "2026-12-28T12:00:00Z")
    rc, dito = _conferir_a_fonte(repo, "--publicada")
    assert rc == 1 and dito.startswith("v0.9.6.0: "), dito


def test_a_semana_confere_a_fonte_da_versao_publicada() -> None:
    semana = (RAIZ / ".github/workflows/semana.yml").read_text(encoding="utf-8")
    assert "scripts/check_a_fonte_gera_a_tela.py --publicada HEAD" in semana and "fetch-depth: 0" in semana
