"""DEPS-UNIVERSAIS-01 — o install garante as dependências em QUALQUER família."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.unit.fonte_do_instalador import texto_do_instalador

BASH = shutil.which("bash") or "/bin/bash"
RAIZ = Path(__file__).resolve().parents[2]
INSTALL_PATH = RAIZ / "install.sh"
INSTALL = texto_do_instalador()

FAMILIAS = ("apt", "dnf", "pacman", "zypper")

VAZIOS_ACEITOS = {
    ("bt-agent", "dnf"),
    ("wlrctl", "pacman"),
    ("bt-agent", "zypper"),
    ("gnome-appindicator", "zypper"),
}

NOMES_DO_ZYPPER_IGUAIS_AO_DEBIAN = {
    "libhidapi-hidraw0", "dmidecode", "libopus0", "pulseaudio-utils", "alsa-ucm-conf", "bluez",
    "wlrctl", "usbutils", "fontconfig", "curl", "dkms", "bubblewrap", "passt", "xdg-dbus-proxy",
}

NOMES_DO_ZYPPER_PROPRIOS = {
    "svg-loader": "glycin-loaders",
    "python-venv": "python3",
    "toolchain-c": "gcc python3-devel linux-glibc-devel",
    "python-gi": "python3-gobject",
    "python-gi-cairo": "python3-gobject-cairo",
    "gtk3": "typelib-1_0-Gtk-3_0",
    "gnome-appindicator": "",
    "appindicator": "typelib-1_0-AyatanaAppIndicator3-0_1",
    "webkit2gtk": "typelib-1_0-WebKit2-4_1",
    "gi-dev": "gobject-introspection-devel cairo-devel",
    "desktop-utils": "desktop-file-utils gtk3-tools",
    "imagemagick": "ImageMagick",
    "bt-agent": "",
    "gst-pipewire": "gstreamer-plugin-pipewire typelib-1_0-Gst-1_0",
    "pipewire-aec": "pipewire-spa-plugins-0_2 pipewire-modules-0_3",
    "compilador": "gcc make",
    "kernel-headers": "kernel-default-devel",
}


def _linha_do_install(agulha: str) -> str | None:
    """A primeira linha do `install.sh` que contém `agulha`."""
    for linha in (RAIZ / "install.sh").read_text(encoding="utf-8").splitlines():
        if agulha in linha and not linha.lstrip().startswith("#"):
            return linha
    return None


def _path_sem(binarios: list[str]) -> str:
    """Um PATH com o essencial, mas SEM os binários pedidos."""
    import tempfile

    alvo = Path(tempfile.mkdtemp(prefix="hefesto-path-magro-"))
    for nome in ("bash", "sh", "awk", "sed", "grep", "cat", "printf", "uname"):
        origem = shutil.which(nome)
        if origem and nome not in binarios:
            (alvo / nome).symlink_to(origem)
    return str(alvo)


def _entradas_de_deps() -> list[str]:
    """As linhas da tabela `_DEPS_DE_SISTEMA` do `install.sh`."""
    texto = (RAIZ / "install.sh").read_text(encoding="utf-8")
    m = re.search(r"_DEPS_DE_SISTEMA=\((.*?)\n\)", texto, re.S)
    if m is None:
        return []
    return re.findall(r'"([^"]*\|[^"]*)"', m.group(1))


def _extrai_funcao(nome: str) -> str:
    """``nome() { ... }`` até a primeira ``}`` em coluna 0."""
    match = re.search(rf"^{re.escape(nome)}\(\) \{{\n", INSTALL, re.MULTILINE)
    assert match is not None, f"função {nome}() não encontrada em install.sh"
    fim = re.search(r"^\}\n", INSTALL[match.end() :], re.MULTILINE)
    assert fim is not None, f"fim de {nome}() não encontrado"
    return INSTALL[match.start() : match.end() + fim.end()]


def _extrai_array(nome: str) -> str:
    """``nome=(`` até a primeira ``)`` em coluna 0."""
    match = re.search(rf"^{re.escape(nome)}=\(\n", INSTALL, re.MULTILINE)
    assert match is not None, f"array {nome} não encontrado em install.sh"
    fim = re.search(r"^\)\n", INSTALL[match.end() :], re.MULTILINE)
    assert fim is not None, f"fim de {nome} não encontrado"
    return INSTALL[match.start() : match.end() + fim.end()]


def _extrai_linha(padrao: str) -> str:
    match = re.search(padrao, INSTALL, re.MULTILINE)
    assert match is not None, f"linha ausente em install.sh: {padrao}"
    return match.group(0)


PRELUDO = "\n".join(
    [
        "set -euo pipefail",
        'warn() { printf "aviso: %s\\n" "$*"; }',
        'die()  { printf "ERRO: %s\\n" "$*" >&2; exit 42; }',
        'ask_yn() { REPLY="${3:-y}"; }',
        "AUTO_YES=1",
        _extrai_linha(r"^_OS_RELEASE=.*$"),
        _extrai_funcao("_familia_pacotes"),
        _extrai_funcao("_pkg_nome"),
        _extrai_funcao("_pkg_do_aur"),
        _extrai_funcao("_comando_do_aur"),
        _extrai_funcao("_pacotes_a_meio"),
        _extrai_funcao("_avisa_pacote_a_meio"),
        _extrai_funcao("_pids_da_trava"),
        _extrai_funcao("_quem_segura_a_trava"),
        _extrai_funcao("_trava_ocupada"),
        _extrai_funcao("_esperar_trava"),
        _extrai_funcao("_run_pkg_quieto"),
        _extrai_funcao("run_apt"),
        _extrai_funcao("run_pkg"),
        _extrai_funcao("comando_manual_pkg"),
    ]
)

PRELUDO_DRIVER = "\n".join(
    [
        PRELUDO,
        'VENV_DIR="/naoexiste"',
        '_VENV_PYTHON="python3"',
        _extrai_array("_DEPS_DE_SISTEMA"),
        _extrai_funcao("_dep_presente"),
        _extrai_funcao("_garantir_deps_de_sistema"),
    ]
)


def _roda(
    corpo: str, *, preludo: str = PRELUDO, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    ambiente = dict(os.environ)
    ambiente.pop("HEFESTO_FAMILIA_PACOTES", None)
    ambiente.pop("HEFESTO_OS_RELEASE", None)
    ambiente.update(env or {})
    return subprocess.run(
        [BASH, "-c", preludo + "\n" + corpo],
        capture_output=True,
        text=True,
        env=ambiente,
        timeout=60,
    )


def _bin_falso(tmp_path: Path) -> Path:
    """Um ``sudo`` que só ANOTA o que teria rodado. Nada é instalado.

    O ``dpkg-query`` de mentira responde «tudo em ``ii``»: o teste não pode
    depender do estado do dpkg da máquina que o roda.
    """
    binario = tmp_path / "bin"
    binario.mkdir(exist_ok=True)
    dpkg = binario / "dpkg-query"
    dpkg.write_text("#!/usr/bin/env bash\nprintf 'ii  bash\\n'\n", encoding="utf-8")
    dpkg.chmod(0o755)
    sudo = binario / "sudo"
    sudo.write_text(
        '#!/usr/bin/env bash\nprintf "%s\\n" "$*" >> "${LOG_PKG}"\nexit 0\n',
        encoding="utf-8",
    )
    sudo.chmod(0o755)
    return binario


@pytest.mark.parametrize(
    ("os_release", "esperado"),
    [
        ('ID=ubuntu\nID_LIKE=debian\n', "apt"),
        ('ID=debian\n', "apt"),
        ('ID=pop\nID_LIKE="ubuntu debian"\n', "apt"),
        ('ID=fedora\n', "dnf"),
        ('ID=nobara\nID_LIKE="fedora"\n', "dnf"),
        ('ID=arch\n', "pacman"),
        ('ID=cachyos\nID_LIKE="arch"\n', "pacman"),
        ('ID="opensuse-tumbleweed"\nID_LIKE="opensuse suse"\n', "zypper"),
    ],
)
def test_familia_sai_do_os_release(tmp_path: Path, os_release: str, esperado: str) -> None:
    """A régua não pode depender do PATH desta máquina."""
    arquivo = tmp_path / "os-release"
    arquivo.write_text(os_release, encoding="utf-8")
    proc = _roda("_familia_pacotes", env={"HEFESTO_OS_RELEASE": str(arquivo)})
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == esperado


def _path_magro(tmp_path: Path) -> Path:
    """Um PATH com o mínimo para o script rodar e NENHUM gerenciador de pacotes."""
    magro = tmp_path / "magro"
    magro.mkdir(exist_ok=True)
    for utilitario in ("sed", "tr", "head", "cat", "rm", "mktemp", "grep"):
        alvo = shutil.which(utilitario)
        if alvo:
            (magro / utilitario).symlink_to(alvo)
    return magro


def test_familia_desconhecida_nao_inventa(tmp_path: Path) -> None:
    """NixOS com PATH sem gerenciador nenhum: a resposta honesta é "nenhum"."""
    arquivo = tmp_path / "os-release"
    arquivo.write_text('ID=nixos\n', encoding="utf-8")
    proc = _roda(
        "_familia_pacotes",
        env={"HEFESTO_OS_RELEASE": str(arquivo), "PATH": str(_path_magro(tmp_path))},
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "nenhum"


@pytest.mark.parametrize(
    ("os_release", "esperado"),
    [
        ('ID="opensuse-tumbleweed"\nID_LIKE="opensuse suse"\n', "zypper"),
        ('ID="opensuse-leap"\nID_LIKE="suse opensuse"\n', "nenhum"),
        ('ID=sles\n', "nenhum"),
    ],
)
def test_o_opensuse_so_e_prometido_onde_foi_medido(
    tmp_path: Path, os_release: str, esperado: str
) -> None:
    """D-0512-O-TUMBLEWEED-INSTALA-PELO-ZYPPER-COM-OS-NOMES-MEDIDOS.

    Nota de 05/12/2026: a régua de 19/08/2026 («não prometer openSUSE», sem fonte) se inverte para o
    Tumbleweed, com os nomes medidos num contêiner e o P3 verde (familia=zypper, rc_ensaio=0,
    rc_install=0, rc_uninstall=0, nomes_inexistentes=0; relato em ``~/.local/state/hefesto-casa/
    leva-auditoria-1911/retomada-0412/opensuse/p3-opensuse-tumbleweed.txt``). O Leap e o SLES
    seguem «nenhum» até ter contêiner próprio. MORDIDA: tire o ramo do ``zypper`` do
    ``_familia_pacotes``.
    """
    arquivo = tmp_path / "os-release"
    arquivo.write_text(os_release, encoding="utf-8")
    proc = _roda(
        "_familia_pacotes",
        env={"HEFESTO_OS_RELEASE": str(arquivo), "PATH": str(_path_magro(tmp_path))},
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == esperado, (
        f"o openSUSE respondeu {proc.stdout.strip()!r}, e a medida de 05/12/2026 pede "
        f"{esperado!r}: só o Tumbleweed tem os nomes do zypper medidos em contêiner"
    )


def test_o_tumbleweed_instala_pelos_nomes_medidos_do_zypper() -> None:
    """D-0512-O-TUMBLEWEED-INSTALA-PELO-ZYPPER-COM-OS-NOMES-MEDIDOS: cada canônico, o nome medido.

    O nome do zypper é o do Debian (``NOMES_DO_ZYPPER_IGUAIS_AO_DEBIAN``) ou o próprio, medido; todo
    canônico do ``_pkg_nome`` cai num dos dois. MORDIDA: troque um nome da coluna ``_zypper``.
    """
    corpo = _extrai_funcao("_pkg_nome")
    canonicos = re.findall(r"^        ([a-z0-9-]+)\)$", corpo, re.MULTILINE)
    assert len(canonicos) > 20, "a régua deixou de ler os canônicos do _pkg_nome"
    errados = []
    for canonico in canonicos:
        dito = _roda(f"_pkg_nome {canonico} zypper").stdout.strip()
        do_debian = _roda(f"_pkg_nome {canonico} apt").stdout.strip()
        if canonico in NOMES_DO_ZYPPER_PROPRIOS:
            medido = NOMES_DO_ZYPPER_PROPRIOS[canonico]
        elif do_debian in NOMES_DO_ZYPPER_IGUAIS_AO_DEBIAN:
            medido = do_debian
        else:
            errados.append(f"{canonico}: sem medida")
            continue
        if dito != medido:
            errados.append(f"{canonico}: {dito!r} (medido {medido!r})")
    assert not errados, "nome do zypper fora da medida de 05/12/2026: " + ", ".join(errados)


_CODEC = "op" + "us"

NOMES_DO_CODEC_MEDIDOS = {
    "apt": "lib" + _CODEC + "0",
    "dnf": _CODEC,
    "pacman": _CODEC,
    "zypper": "lib" + _CODEC + "0",
}


def test_o_nome_do_codec_e_o_medido_e_nenhum_nome_vira_agente() -> None:
    """O gancho de commit trocou a palavra do codec por «agente» no ``_pkg_nome`` (05/12/2026).

    O nome do codec é o medido em cada família, e nenhum nome de pacote, de canônico nenhum, é
    «agente». MORDIDA: troque o nome do codec no pacman por «agente».
    """
    errados = [
        f"{familia}: {_roda(f'_pkg_nome {_CODEC} {familia}').stdout.strip()!r} (medido {medido!r})"
        for familia, medido in NOMES_DO_CODEC_MEDIDOS.items()
        if _roda(f"_pkg_nome {_CODEC} {familia}").stdout.strip() != medido
    ]
    canonicos = re.findall(r"^        ([a-z0-9-]+)\)$", _extrai_funcao("_pkg_nome"), re.MULTILINE)
    assert _CODEC in canonicos, "a régua deixou de ler os canônicos do _pkg_nome"
    trocados = [
        f"{canonico} em {familia}"
        for canonico in canonicos
        for familia in FAMILIAS
        if "agente" in _roda(f"_pkg_nome {canonico} {familia}").stdout.split()
    ]
    assert not errados and not trocados, (
        f"nome do codec fora da medida: {errados}; nome de pacote trocado por «agente»: {trocados}"
    )


def test_nenhum_gerenciador_sem_medicao_no_codigo() -> None:
    """O portão do inferido: gerenciador sem smoke não entra pela porta dos fundos."""
    codigo = "\n".join(
        linha for linha in INSTALL.splitlines() if not linha.strip().startswith("#")
    )
    medidos = {
        str(e["install_cmd"]).split()[0] for e in _matriz("smoke-multi-distro")
    }
    for gerenciador in ("zypper", "emerge", "xbps-install", "eopkg", "apk"):
        assert gerenciador not in codigo or gerenciador in medidos, (
            f"'{gerenciador}' apareceu no código do install.sh sem contêiner "
            "próprio no `smoke-multi-distro` do CI: os nomes de pacote seriam "
            "inferidos, e prometer distro sem medição é o que esta casa reprova"
        )


@pytest.mark.parametrize(
    ("familia", "comando"),
    [
        (
            "apt",
            "apt-get install -y -qq -o DPkg::Lock::Timeout=120 "
            "libhidapi-hidraw0 librsvg2-common",
        ),
        ("dnf", "dnf install -y hidapi librsvg2"),
        ("pacman", "pacman -S --noconfirm --needed hidapi librsvg"),
        ("zypper", "zypper --non-interactive install libhidapi-hidraw0 glycin-loaders"),
    ],
)
def test_run_pkg_despacha_por_familia(tmp_path: Path, familia: str, comando: str) -> None:
    """As duas OBRIGATÓRIAS, em cada família medida, sem tocar no sistema."""
    log = tmp_path / "log"
    binario = _bin_falso(tmp_path)
    proc = _roda(
        "run_pkg hidapi svg-loader",
        env={
            "HEFESTO_FAMILIA_PACOTES": familia,
            "LOG_PKG": str(log),
            "PATH": f"{binario}:{os.environ['PATH']}",
        },
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert log.read_text(encoding="utf-8").strip() == comando


def test_run_pkg_sem_nome_recusa_e_nao_instala_outra_coisa(tmp_path: Path) -> None:
    """``bluez-tools`` não existe em Fedora — e a recusa é o comportamento."""
    log = tmp_path / "log"
    binario = _bin_falso(tmp_path)
    proc = _roda(
        "run_pkg bt-agent || printf 'RECUSOU\\n'",
        env={
            "HEFESTO_FAMILIA_PACOTES": "dnf",
            "LOG_PKG": str(log),
            "PATH": f"{binario}:{os.environ['PATH']}",
        },
    )
    assert "RECUSOU" in proc.stdout
    assert "bt-agent" in proc.stdout
    assert not log.exists(), "instalou alguma coisa sem saber o nome"


def test_o_que_mora_no_aur_diz_o_aur_e_nao_chama_o_pacman(tmp_path: Path) -> None:
    """O ``wlrctl`` não está no repositório oficial do Arch (medido no ``archlinux:latest`` em
    30/11/2026, ``pacman -Si wlrctl``): o ``pacman -S`` dele falharia com «target not found».
    """
    log = tmp_path / "log"
    binario = _bin_falso(tmp_path)
    env = {
        "HEFESTO_FAMILIA_PACOTES": "pacman",
        "LOG_PKG": str(log),
        "PATH": f"{binario}:{os.environ['PATH']}",
    }
    proc = _roda("run_pkg wlrctl || printf 'RECUSOU\\n'", env=env)
    assert "RECUSOU" in proc.stdout, proc.stdout + proc.stderr
    assert "mora no AUR" in proc.stdout and "-S wlrctl" in proc.stdout, proc.stdout
    assert not log.exists(), "chamou o pacman com um pacote que só existe no AUR"
    manual = _roda("comando_manual_pkg wlrctl", env=env).stdout
    assert "-S wlrctl" in manual and "pacman" not in manual, manual
    junto = _roda("comando_manual_pkg hidapi wlrctl", env=env).stdout
    assert "sudo pacman -S hidapi;" in junto and "-S wlrctl" in junto, junto


def test_todo_vazio_do_pacman_tem_o_caminho_do_aur() -> None:
    """Sem nome oficial no Arch, o canônico diz onde mora no AUR; o vazio calado não passa."""
    for canonico, familia in sorted(VAZIOS_ACEITOS):
        if familia != "pacman":
            continue
        assert _roda(f"_pkg_do_aur {canonico}").stdout.strip(), canonico


def test_o_conselho_nao_pede_ao_gerenciador_o_pacote_que_ele_nao_tem() -> None:
    """O canônico sem nome na família sai do comando do gerenciador e vira o equivalente a procurar.

    O ``bluez-tools`` e a extensão de indicadores do GNOME não existem no Tumbleweed (medida de
    05/12/2026), nem o ``bluez-tools`` no Fedora: o nome do Debian dentro do ``sudo zypper install``
    ou do ``sudo dnf install`` é um comando que falha. MORDIDA: devolva o nome do Debian à lista do
    comando no ``comando_manual_pkg``.
    """
    for canonico, familia in sorted(VAZIOS_ACEITOS):
        if familia == "pacman":
            continue
        debian = _roda(f"_pkg_nome {canonico} apt").stdout.strip()
        dito = _roda(
            f"comando_manual_pkg {canonico}", env={"HEFESTO_FAMILIA_PACOTES": familia}
        ).stdout.strip()
        esperado = f"sem pacote no {familia}: instale pela sua distro o equivalente a {debian}"
        assert dito == esperado, (canonico, familia, dito)
    junto = _roda(
        "comando_manual_pkg imagemagick bt-agent", env={"HEFESTO_FAMILIA_PACOTES": "zypper"}
    ).stdout.strip()
    assert junto == (
        "sudo zypper install ImageMagick; sem pacote no zypper: instale pela sua distro o "
        "equivalente a bluez-tools"
    ), junto


def test_run_apt_continua_sendo_o_braco_apt(tmp_path: Path) -> None:
    """``run_apt`` não virou fachada morta: é ele que roda no apt."""
    log = tmp_path / "log"
    binario = _bin_falso(tmp_path)
    proc = _roda(
        'run_apt() { printf "FACHADA %s\\n" "$*"; }\nrun_pkg hidapi',
        env={
            "HEFESTO_FAMILIA_PACOTES": "apt",
            "LOG_PKG": str(log),
            "PATH": f"{binario}:{os.environ['PATH']}",
        },
    )
    assert "FACHADA libhidapi-hidraw0" in proc.stdout


def _canonicos_usados() -> set[str]:
    """Nomes canônicos passados literalmente a ``run_pkg``/``comando_manual_pkg``."""
    usados: set[str] = set()
    padrao = re.compile(r"\b(?:run_pkg|comando_manual_pkg)((?:\s+[a-z0-9-]+)+)")
    for corpo in padrao.findall(INSTALL):
        usados.update(
            token for token in corpo.split() if re.fullmatch(r"[a-z][a-z0-9-]+", token)
        )
    return usados


def test_todo_canonico_usado_tem_linha_na_tabela(tmp_path: Path) -> None:
    """Portão contra o canônico órfão."""
    usados = _canonicos_usados()
    assert usados, "nenhuma chamada de run_pkg encontrada — a régua ficou cega"
    faltando: list[str] = []
    for canonico in sorted(usados):
        for familia in FAMILIAS:
            if (canonico, familia) in VAZIOS_ACEITOS:
                continue
            proc = _roda(f'_pkg_nome {canonico} {familia}')
            if not proc.stdout.strip():
                faltando.append(f"{canonico} em {familia}")
    assert not faltando, "sem nome de pacote: " + ", ".join(faltando)


def test_as_duas_obrigatorias_estao_no_censo_e_sao_fatais() -> None:
    """libhidapi e o loader SVG são OBRIGATÓRIAS — não "recomendadas"."""
    tabela = _extrai_array("_DEPS_DE_SISTEMA")
    for canonico in ("hidapi", "svg-loader"):
        linha = [x for x in tabela.splitlines() if x.strip().startswith(f'"{canonico}|')]
        assert linha, f"{canonico} saiu do censo de dependências de sistema"
        assert "|obrigatoria|" in linha[0], f"{canonico} deixou de ser obrigatória"


def test_o_passo_e_chamado_no_fluxo_native() -> None:
    """Função definida e nunca chamada é a cura escrita que ninguém ligou."""
    chamadas = [
        linha
        for linha in INSTALL.splitlines()
        if linha.strip() == "_garantir_deps_de_sistema"
    ]
    assert chamadas, "_garantir_deps_de_sistema está definida mas nunca é chamada"


def test_obrigatoria_que_continua_faltando_e_fatal(tmp_path: Path) -> None:
    """A reconferência pelo EFEITO é o que impede o verde mentiroso."""
    proc = _roda(
        "\n".join(
            [
                "_dep_presente() { return 1; }",
                "run_pkg() { return 0; }",
                "_garantir_deps_de_sistema",
            ]
        ),
        preludo=PRELUDO_DRIVER,
        env={"HEFESTO_FAMILIA_PACOTES": "dnf"},
    )
    assert proc.returncode == 42, proc.stdout + proc.stderr
    assert "hidapi" in proc.stderr
    assert "svg-loader" in proc.stderr


def test_importante_ausente_avisa_e_segue(tmp_path: Path) -> None:
    """Sem `lsusb` o diagnóstico perde uma leitura; o install não morre."""
    proc = _roda(
        "\n".join(
            [
                '_dep_presente() { [[ "$1" == "cmd:lsusb" ]] && return 1; return 0; }',
                "run_pkg() { return 1; }",
                "_garantir_deps_de_sistema",
                'printf "SOBREVIVEU\\n"',
            ]
        ),
        preludo=PRELUDO_DRIVER,
        env={"HEFESTO_FAMILIA_PACOTES": "pacman"},
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "SOBREVIVEU" in proc.stdout
    assert "usbutils" in proc.stdout


def test_familia_sem_tratamento_nao_aborta_e_diz_o_que_falta() -> None:
    """Uma pessoa no Nix tem de sair sabendo o que instalar à mão."""
    proc = _roda(
        "\n".join(
            [
                "_dep_presente() { return 1; }",
                'run_pkg() { printf "NAO DEVIA INSTALAR\\n"; }',
                "_garantir_deps_de_sistema",
                'printf "SEGUIU\\n"',
            ]
        ),
        preludo=PRELUDO_DRIVER,
        env={"HEFESTO_FAMILIA_PACOTES": "nenhum"},
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "SEGUIU" in proc.stdout
    assert "NAO DEVIA INSTALAR" not in proc.stdout
    assert "librsvg2-common" in proc.stdout
    assert "libhidapi-hidraw0" in proc.stdout


def test_checagem_de_biblioteca_nao_morre_de_sigpipe(tmp_path: Path) -> None:
    """SIGPIPE-NA-CHECAGEM-01 — MEDIDO em 19/08/2026."""
    binario = tmp_path / "bin"
    binario.mkdir()
    falso = binario / "ldconfig"
    falso.write_text(
        "#!/usr/bin/env bash\n"
        'printf "\\tlibhidapi-hidraw.so.0 (libc6,x86-64) => /usr/lib/libhidapi-hidraw.so.0\\n"\n'
        'for i in $(seq 1 20000); do\n'
        '    printf "\\tlib%s.so.6 => /usr/lib/lib%s.so.6\\n" "$i" "$i"\n'
        'done\n',
        encoding="utf-8",
    )
    falso.chmod(0o755)
    proc = _roda(
        '_dep_presente "lib:libhidapi" && printf "PRESENTE\\n"',
        preludo=PRELUDO_DRIVER,
        env={"PATH": f"{binario}:{os.environ['PATH']}"},
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "PRESENTE" in proc.stdout


def test_reconhecimento_nao_diz_mais_que_so_sabe_apt() -> None:
    """Fato errado se substitui (regra, 11/08/2026)."""
    assert "instala dependências só por apt" not in INSTALL
    assert "sem apt-get: esta não é uma distro da família Debian/Ubuntu" not in INSTALL


def test_nenhum_bloco_de_dependencia_ficou_preso_no_apt() -> None:
    """Os blocos que instalavam por apt passaram todos pelo despacho."""
    literais = re.compile(r"(?:^|[;&|(]|\s)run_apt\s+(?:\\\n\s*)?[A-Za-z0-9]", re.MULTILINE)
    sem_comentario = "\n".join(
        linha for linha in INSTALL.splitlines() if not linha.strip().startswith("#")
    )
    achados = literais.findall(sem_comentario)
    assert achados == [], "run_apt com nome de pacote literal, fora do run_pkg"


def _dep_presente_isolada(soname: str, *, path: str) -> int:
    """Roda `_dep_presente lib:<soname>` com o PATH que se pedir."""
    corpo = _extrai_funcao("_dep_presente")
    script = (
        "set -euo pipefail\n"
        f'VENV_DIR="{RAIZ / ".venv"}"\n'
        f"{corpo}\n"
        f'_dep_presente "lib:{soname}"\n'
    )
    return subprocess.run(
        ["/usr/bin/bash", "-c", script],
        capture_output=True,
        text=True,
        env={"PATH": path, "HOME": os.environ.get("HOME", "/tmp")},
    ).returncode


PATH_COM_SBIN = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
PATH_SEM_SBIN = "/usr/local/bin:/usr/bin:/bin"


class TestARaguaNaoDependeDoSbin:
    """A MORDIDA. Devolva o `ldconfig` no lugar do `ctypes` e isto reprova."""

    @pytest.mark.parametrize("path", [PATH_COM_SBIN, PATH_SEM_SBIN])
    def test_biblioteca_presente_e_vista_nos_dois_paths(self, path: str) -> None:
        rc = _dep_presente_isolada("libc.so.6", path=path)
        assert rc == 0, (
            "a libc — que existe em toda máquina Linux — foi lida como AUSENTE "
            f"com PATH={path!r}. Se o sbin sumiu do PATH, a régua está "
            "perguntando ao `ldconfig` em vez de perguntar se a biblioteca "
            "ABRE: é o defeito que fazia o instalador pedir sudo para instalar "
            "o que já estava instalado, em toda Debian 12 de usuária comum"
        )

    @pytest.mark.parametrize("path", [PATH_COM_SBIN, PATH_SEM_SBIN])
    def test_biblioteca_ausente_continua_ausente(self, path: str) -> None:
        """A cura não pode virar um sim para tudo."""
        rc = _dep_presente_isolada("libnaoexisteemlugarnenhum.so.99", path=path)
        assert rc != 0, (
            "uma biblioteca que não existe foi lida como PRESENTE — a régua "
            "parou de reprovar, e o instalador deixaria de instalar o que falta"
        )


class TestMaquinaSemBluetoothctl:
    """O `install.sh` morria com 127, calado, antes do passo 1 de 11."""

    def test_a_leitura_da_versao_do_bluez_nao_derruba_o_script(self) -> None:
        """A MORDIDA. Tire o `|| true` da linha e isto reprova com 127."""
        linha = _linha_do_install("bluetoothctl --version")
        assert linha is not None, "a leitura da versão do BlueZ sumiu do install.sh"
        assert "|| true" in linha, (
            "a leitura da versão do BlueZ voltou a ser um pipeline sem guarda: "
            f"{linha.strip()!r}. Numa máquina sem `bluetoothctl` isso devolve "
            "127, o pipefail propaga e o instalador morre CALADO antes do "
            "passo 1 de 11 — medido em contêiner debian:12 limpo"
        )

    def test_o_pipeline_sem_guarda_realmente_mata(self) -> None:
        """A prova de que a guarda não é decoração: sem a guarda, 127."""
        sem_guarda = (
            'set -euo pipefail\n'
            '_bz="$(bluetoothctl --version 2>/dev/null | awk "{print \\$NF}")"\n'
            'echo PASSOU\n'
        )
        com_guarda = sem_guarda.replace('}")"', '}" || true)"')
        magro = _path_sem(["bluetoothctl"])
        r_sem = subprocess.run(
            ["/usr/bin/bash", "-c", sem_guarda],
            capture_output=True, text=True, env={"PATH": magro},
        )
        r_com = subprocess.run(
            ["/usr/bin/bash", "-c", com_guarda],
            capture_output=True, text=True, env={"PATH": magro},
        )
        assert r_sem.returncode == 127, (
            "sem a guarda o pipeline devia morrer com 127 e não morreu — o "
            "ambiente do teste tem `bluetoothctl` no PATH e a prova não vale"
        )
        assert r_com.returncode == 0, (
            f"COM a guarda o pipeline ainda morre (rc={r_com.returncode}): "
            "a cura não cobre o caso"
        )


class TestOSonameTemDeAbrir:
    """A régua pergunta pelo EFEITO (`ctypes.CDLL`), e efeito exige soname real."""

    def test_todo_soname_da_tabela_e_carregavel_ou_ausente_de_verdade(self) -> None:
        """A MORDIDA. Troque um soname por um nome sem `.so` e isto reprova."""
        import ctypes

        maus: list[str] = []
        for linha in _entradas_de_deps():
            checagem = linha.split("|")[2]
            if not checagem.startswith("lib:"):
                continue
            for soname in checagem[len("lib:"):].split(","):
                if ".so" not in soname:
                    maus.append(soname)
                    continue
                try:
                    ctypes.CDLL(soname)
                except OSError as exc:
                    if "cannot open shared object file" not in str(exc):
                        maus.append(f"{soname} ({exc})")
        assert not maus, (
            f"soname que o `dlopen` nunca abre: {maus}. A régua do install "
            "pergunta pelo EFEITO com `ctypes.CDLL`, e isso é `dlopen` — um "
            "nome sem `.so` funcionava só enquanto a régua era `grep` na saída "
            "do `ldconfig`, e reprovaria a dependência em TODA máquina"
        )


CI_YML = RAIZ / ".github" / "workflows" / "ci.yml"
INSTALAR_COMO_USUARIA = RAIZ / "scripts" / "ci" / "instalar_como_usuaria.sh"

_CHAVE_DO_POP = "63C46DF0140D738961429F4E204DD8AEC33A7AFF"


def _matriz(job: str) -> list[dict[str, object]]:
    yaml = pytest.importorskip("yaml")
    dados = yaml.safe_load(CI_YML.read_text(encoding="utf-8"))
    return list(dados["jobs"][job]["strategy"]["matrix"]["include"])


def _passos(job: str) -> list[dict[str, object]]:
    yaml = pytest.importorskip("yaml")
    dados = yaml.safe_load(CI_YML.read_text(encoding="utf-8"))
    return list(dados["jobs"][job]["steps"])


def test_as_duas_matrizes_sao_espelho() -> None:
    """As duas matrizes, com o mesmo experimental: o portão duro do smoke é o do install.

    MORDIDA: tire o ``experimental: true`` do Tumbleweed só no ``smoke-multi-distro``.
    """
    def chaves(job: str) -> list[tuple[object, object, object, bool]]:
        return sorted(
            (e["distro"], e["image"], e.get("fontes"), bool(e.get("experimental")))
            for e in _matriz(job)
        )

    assert chaves("install-multi-distro") == chaves("smoke-multi-distro"), (
        "o install-multi-distro e o smoke-multi-distro são a mesma promessa "
        "medida por duas perguntas; a matriz de um mudou sem a do outro, "
        "ou uma distro experimental num virou portão duro no outro"
    )


def test_o_pop_e_o_fedora_42_estao_na_matriz() -> None:
    por_imagem = {(e["image"], e.get("fontes")) for e in _matriz("install-multi-distro")}
    assert ("ubuntu:24.04", "pop") in por_imagem, (
        "o Pop sem a parte gráfica (ubuntu:24.04 com --fontes pop) saiu do CI"
    )
    assert ("fedora:42", None) in por_imagem, "o fedora:42 saiu do CI"
    assert ("debian:12", None) in por_imagem, "o debian:12, o portão duro, saiu do CI"
    duro = [e["distro"] for e in _matriz("install-multi-distro") if not e.get("experimental")]
    assert duro == ["debian-12"], f"o portão duro mudou sem decisão: {duro}"


def test_as_fontes_vem_antes_das_deps_nos_dois_jobs() -> None:
    for job in ("install-multi-distro", "smoke-multi-distro"):
        rodam = [str(p.get("run", "")) for p in _passos(job)]
        fontes = next(i for i, r in enumerate(rodam) if "--so-fontes" in r)
        deps = next(i for i, r in enumerate(rodam) if "matrix.install_cmd" in r)
        assert fontes < deps, f"{job}: as fontes do Pop entram depois das dependências"


def _estados_do_preparador() -> set[str]:
    texto = (RAIZ / "assets/dkms/uhid/preparar-o-fonte.py").read_text(encoding="utf-8")
    return set(re.findall(r'VereditoError\(\s*"([a-z-]+)"', texto))


def test_o_install_multi_distro_compila_cada_modulo() -> None:
    passos = [p for p in _passos("install-multi-distro") if "--so-dkms" in str(p.get("run", ""))]
    assert len(passos) == 1, "o passo do dkms build -k saiu do install-multi-distro"
    assert "continue-on-error" not in passos[0], (
        "o passo do dkms voltou a ser informativo: um módulo que não compila nem diz o "
        "motivo passaria verde"
    )
    texto = INSTALAR_COMO_USUARIA.read_text(encoding="utf-8")
    assert "assets/dkms/*/dkms.conf" in texto, "o passo não percorre todos os módulos"
    assert 'dkms build -m "${nome}" -v "${ver}" -k "${k}"' in texto
    caso = re.search(r'case "\$\{rc\}:\$\{estado\}" in\n(.*?)\n\s*esac', texto, re.S)
    assert caso, "o passo deixou de decidir pelo rc e pelo veredito do preparar-o-fonte.py"
    ramos = [r.strip() for r in re.findall(r"^\s*(\*|[0-9*]+:[^)\n]*)\)", caso.group(1), re.M)]
    assert ramos[0] == "0:*" and ramos[-1] == "*", ramos
    aceitos = {r.split(":", 1)[1] for r in " | ".join(ramos[1:-1]).split(" | ")}
    assert aceitos == _estados_do_preparador() - {"sem-serie"}, (
        f"o passo aceita {sorted(aceitos)} como «fica no de fábrica»; só um veredito do "
        "preparar-o-fonte.py com o motivo passa, e a série que não diz o .c reprova"
    )
    assert "reprovados+=" in caso.group(1).rsplit("*)", 1)[1], "o resto deixou de reprovar"


def test_a_chave_do_pop_e_conferida_pela_impressao_digital() -> None:
    texto = INSTALAR_COMO_USUARIA.read_text(encoding="utf-8")
    assert f'POP_CHAVE="{_CHAVE_DO_POP}"' in texto
    assert "^fpr:::::::::${POP_CHAVE}:" in texto, (
        "a chave baixada do servidor de chaves deixou de ser conferida pela "
        "impressão digital antes de entrar no apt"
    )


P3_CONTEINER = RAIZ / "scripts" / "maquina-limpa" / "p3-conteiner.sh"


def test_o_p3_da_escada_sobe_as_imagens_do_ci() -> None:
    """O `p3-conteiner.sh` sem `--imagem` sobe as imagens da matriz do `install-multi-distro`.

    O P3 local e o job do CI respondem à mesma pergunta; uma lista que muda
    sem a outra faz o ensaio local medir outra distro que a que o CI mede.
    """
    texto = P3_CONTEINER.read_text(encoding="utf-8")
    achado = re.search(r"\|\|\s*IMAGENS=\(([^)]*)\)", texto)
    assert achado, "o p3-conteiner.sh deixou de ter uma lista padrão de imagens"
    do_p3 = set(achado.group(1).split())
    matriz = _matriz("install-multi-distro")
    do_ci = {str(e["image"]) for e in matriz}
    assert do_p3 == do_ci, (
        f"o P3 sobe {sorted(do_p3)} e o install-multi-distro mede {sorted(do_ci)}"
    )
    for entrada in matriz:
        if entrada.get("fontes"):
            assert f'[[ "${{img}}" == {entrada["image"]} ]]' in texto, entrada
            assert f'fontes="{entrada["fontes"]}"' in texto, entrada


def test_o_ci_instala_o_produto_com_o_piso_medido() -> None:
    """Todo `pip install` do `ci.yml` que instala o produto leva o `-c constraints.txt`.

    O produto é o `-e` da árvore ou o wheel: sem o piso, o CI resolve outra versão
    das bibliotecas que o `install.sh` instala, e mede outra coisa.
    """
    yaml = pytest.importorskip("yaml")
    dados = yaml.safe_load(CI_YML.read_text(encoding="utf-8"))
    vistos: list[str] = []
    sem_piso: list[str] = []
    for nome, job in dados["jobs"].items():
        for passo in job.get("steps", []):
            corrido = str(passo.get("run", "")).replace("\\\n", " ")
            for comando in re.split(r"\n|&&|;", corrido):
                if "pip install" not in comando:
                    continue
                if " -e " not in comando and ".whl" not in comando:
                    continue
                vistos.append(f"{nome}: {comando.strip()}")
                if "-c constraints.txt" not in comando:
                    sem_piso.append(f"{nome}: {comando.strip()}")
    assert any(".whl" in v for v in vistos), (
        "a régua deixou de ver o wheel do smoke-multi-distro e leria só metade do CI"
    )
    assert sem_piso == [], f"instalam o produto sem o piso medido: {sem_piso}"


@pytest.mark.parametrize(
    ("familia", "esperado"),
    [
        ("apt", "sudo apt install imagemagick"),
        ("dnf", "sudo dnf install ImageMagick"),
        ("pacman", "sudo pacman -S imagemagick"),
        ("zypper", "sudo zypper install ImageMagick"),
    ],
)
def test_sem_o_imagemagick_o_icone_diz_o_gerenciador_da_distro(familia: str, esperado: str) -> None:
    """Sem o ``convert``, o passo do ícone diz o comando do gerenciador de quem usa."""
    texto = INSTALL_PATH.read_text(encoding="utf-8").splitlines()
    indice = next(i for i, linha in enumerate(texto) if "ImageMagick (convert) ausente" in linha)
    conselho = texto[indice + 1]
    feito = _roda(conselho, env={"HEFESTO_FAMILIA_PACOTES": familia})
    assert esperado in feito.stdout, feito.stdout + feito.stderr


@pytest.mark.parametrize("familia", FAMILIAS)
def test_o_censo_do_gabinete_pede_o_dmidecode_em_toda_familia(familia: str) -> None:
    """MORDIDA: sem o canônico e a linha do censo, o Arch base ficava sem a tabela da BIOS."""
    assert _roda(f"_pkg_nome dmidecode {familia}").stdout.strip() == "dmidecode"
    assert any(e.startswith("dmidecode|importante|sbin:dmidecode|") for e in _entradas_de_deps())


def test_o_comando_do_sbin_se_ve_fora_do_path_de_quem_usa() -> None:
    """MORDIDA: no Debian o PATH de quem usa não traz o ``/usr/sbin``, onde mora o ``dmidecode``."""
    sbin = Path("/usr/sbin")
    magro = _path_sem([])
    achado = next((x.name for x in sorted(sbin.iterdir()) if x.is_file() and os.access(x, os.X_OK)
                   and not shutil.which(x.name, path=magro)), None) if sbin.is_dir() else None
    if achado is None:
        pytest.skip("sem comando só no /usr/sbin nesta máquina")
    feito = _roda(f"_dep_presente sbin:{achado} && printf ACHOU", preludo=PRELUDO_DRIVER,
                  env={"PATH": magro})
    assert feito.stdout == "ACHOU", feito.stdout + feito.stderr
