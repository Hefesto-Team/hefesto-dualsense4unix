"""O AppImage da release se monta só com peças fixadas pelo SHA256, sem a API anônima do GitHub.

O `python-appimage build app` sem `--base-image` lê a lista de releases em `api.github.com` sem
token e cai no `HTTP Error 403: rate limit exceeded` quando o runner compartilhado esgota a cota
(release v0.9.5.4). Com a imagem base, o appimagetool, o patchelf e a lista de exclusão fixados
pelo hash e trazidos do endereço de arquivo, o script não pergunta nada à API e não usa o canal
móvel `continuous`.

Prova D-2911-O-APPIMAGE-SE-MONTA-DE-PECAS-FIXADAS-PELO-HASH.
"""

from __future__ import annotations

import hashlib
import io
import os
import re
import shutil
import stat
import subprocess
import tarfile
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "build_appimage.sh"
HEX64 = re.compile(r"\|([0-9a-f]{64})\"$")
PEDIDO = re.compile(r"^\s*HOME=\"\$PA_HOME\" python-appimage .*?(?=\n\n)", re.MULTILINE | re.DOTALL)


def _texto() -> str:
    return SCRIPT.read_text(encoding="utf-8")


def _fontes(texto: str) -> list[tuple[str, str, str]]:
    bloco = texto[
        texto.index("FONTES_FIXADAS=(") : texto.index("\n)\n", texto.index("FONTES_FIXADAS=(")) + 3
    ]
    valores: dict[str, str] = {}
    for var, valor in re.findall(
        r'^([A-Z_]+)="([^"$]*(?:\$\{[A-Z_]+\}[^"$]*)*)"$', texto, re.MULTILINE
    ):
        valores[var] = re.sub(
            r"\$\{([A-Z_]+)\}", lambda m: valores.get(m.group(1), m.group(0)), valor
        )
    achados = re.findall(r'^\s*"([^|"]+)\|([^|"]+)\|([^|"]+)"$', bloco, re.MULTILINE)

    def expandir(s: str) -> str:
        return re.sub(r"\$\{([A-Z_]+)\}", lambda m: valores.get(m.group(1), m.group(0)), s)

    return [(expandir(n), expandir(u), s) for n, u, s in achados]


def a_chamada_do_build(texto: str) -> str:
    achado = PEDIDO.search(texto)
    assert achado is not None, "o script não chama o python-appimage com a casa semeada"
    return achado.group(0)


def a_chamada_dispensa_a_api(texto: str) -> bool:
    chamada = a_chamada_do_build(texto)
    return (
        "--base-image" in chamada
        and '-a "$APPIMAGETOOL_VERSAO"' in chamada
        and "--python-version" not in chamada
        and "continuous" not in texto
    )


def test_a_chamada_do_build_traz_a_imagem_base_e_o_appimagetool_fixados() -> None:
    """D-2911-O-APPIMAGE-SE-MONTA-DE-PECAS-FIXADAS-PELO-HASH."""
    assert a_chamada_dispensa_a_api(_texto())


def test_sem_a_imagem_base_a_regua_reprova() -> None:
    """Mordida: arrancar o `--base-image` (a cura) devolve a ida à API anônima, e a régua aponta."""
    texto = _texto()
    sem = texto.replace('    --base-image "$FONTES_DIR/$BASE_NOME" \\\n', "")
    assert sem != texto
    assert not a_chamada_dispensa_a_api(sem)


def test_o_canal_movel_volta_e_a_regua_reprova() -> None:
    """Mordida: o appimagetool pelo `continuous` reprova."""
    texto = _texto()
    movel = texto.replace('APPIMAGETOOL_VERSAO="1.9.1"', 'APPIMAGETOOL_VERSAO="continuous"')
    assert movel != texto
    assert not a_chamada_dispensa_a_api(movel + "\n# continuous")


def test_cada_fonte_tem_hash_inteiro_e_endereco_de_arquivo_fixo() -> None:
    fontes = _fontes(_texto())
    assert [n.split("-")[0] for n, _, _ in fontes][1:] == [
        "appimagetool",
        "patchelf",
        "excludelist",
    ]
    assert len(fontes) == 4
    for nome, url, sha in fontes:
        assert re.fullmatch(r"[0-9a-f]{64}", sha), nome
        assert "api.github.com" not in url, nome
        assert not re.search(r"/(continuous|latest|master|main)(/|$)", url), (
            f"{nome}: endereço móvel {url}"
        )
        assert url.startswith("https://github.com/") or re.match(
            r"https://raw\.githubusercontent\.com/[^/]+/[^/]+/[0-9a-f]{40}/", url
        )


def test_as_fontes_chegam_antes_do_build_e_o_hash_vale_antes_de_usar() -> None:
    texto = _texto()
    guarda = texto.index("\nconferir_que_o_python_appimage_le_a_casa\n")
    assert texto.index("\nbuscar_as_fontes\n") < guarda
    assert guarda < texto.index('"$APPIMAGETOOL_VERSAO" build app')
    assert "sha256sum" in texto and "exit 6" in texto


def _tarball_do_patchelf() -> bytes:
    bruto = io.BytesIO()
    with tarfile.open(fileobj=bruto, mode="w:gz") as tar:
        dados = b"#!/bin/sh\necho patchelf de mentira\n"
        info = tarfile.TarInfo("./bin/patchelf")
        info.size = len(dados)
        info.mode = 0o755
        tar.addfile(info, io.BytesIO(dados))
    return bruto.getvalue()


APPIMAGETOOL_DE_MENTIRA = b"""#!/bin/sh
if [ "$1" = "--appimage-extract" ]; then
    mkdir -p squashfs-root
    printf '#!/bin/sh\\n' > squashfs-root/AppRun
    chmod +x squashfs-root/AppRun
fi
"""


class Mundo:
    def __init__(self, tmp: Path) -> None:
        self.raiz = tmp / "arvore"
        (self.raiz / "scripts").mkdir(parents=True)
        self.servido = tmp / "servido"
        self.servido.mkdir()
        self.fontes = tmp / "fontes"
        self.bin = tmp / "bin"
        self.bin.mkdir()
        self.conteudos = {
            "base": b"imagem base de mentira",
            "appimagetool": APPIMAGETOOL_DE_MENTIRA,
            "patchelf": _tarball_do_patchelf(),
            "excludelist": b"libc.so.6\n",
        }
        texto = _texto()
        for (_nome, url, sha), chave in zip(_fontes(texto), self.conteudos, strict=True):
            novo = hashlib.sha256(self.conteudos[chave]).hexdigest()
            texto = texto.replace(sha, novo)
            (self.servido / Path(url).name).write_bytes(self.conteudos[chave])
        self.script = self.raiz / "scripts" / "build_appimage.sh"
        self.script.write_text(texto, encoding="utf-8")
        self._curl()

    def _curl(self, falha: bool = False) -> None:
        corpo = (
            "exit 1\n"
            if falha
            else (
                'saida=""; url=""\n'
                'while [ $# -gt 0 ]; do case "$1" in --output) saida="$2"; shift;;'
                ' http*) url="$1";; esac; shift; done\n'
                f'cp "{self.servido}/$(basename "$url")" "$saida"\n'
            )
        )
        curl = self.bin / "curl"
        curl.write_text("#!/bin/sh\n" + corpo, encoding="utf-8")
        curl.chmod(curl.stat().st_mode | stat.S_IXUSR)

    def sem_rede(self) -> None:
        self._curl(falha=True)

    def adulterar(self, nome_do_servido: str) -> None:
        arq = self.servido / nome_do_servido
        arq.write_bytes(arq.read_bytes() + b"x")

    def python_appimage(self, cache: str) -> None:
        """Um `python-appimage` de mentira que responde ao `which` como o real: o caminho no
        cache dele sob o `HOME`, e só quando o arquivo existe; `cache` é onde ele procura."""
        (self.raiz / "assets" / "appimage").mkdir(parents=True, exist_ok=True)
        (self.raiz / "assets" / "appimage" / "Hefesto-Dualsense4Unix.png").write_bytes(b"png")
        pa = self.bin / "python-appimage"
        pa.write_text(
            "#!/bin/sh\n"
            'versao=continuous; [ "$1" = "-a" ] && versao="$2" && shift 2\n'
            '[ "$1" = "which" ] || exit 9\n'
            f'base="$HOME/{cache}"\n'
            'case "$2" in\n'
            '  appimagetool) alvo="$base/bin/.appimagetool-$versao.appdir.x86_64/AppRun";;\n'
            '  *) alvo="$base/bin/$2";;\n'
            "esac\n"
            '[ -e "$alvo" ] && echo "$alvo"\n'
            "exit 0\n",
            encoding="utf-8",
        )
        pa.chmod(pa.stat().st_mode | stat.S_IXUSR)

    def rodar(self, so_as_fontes: bool = True) -> subprocess.CompletedProcess[str]:
        env = {
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "HOME": str(self.raiz.parent / "casa"),
            "HEFESTO_APPIMAGE_FONTES": str(self.fontes),
        }
        return subprocess.run(
            ["bash", str(self.script), *(["--so-as-fontes"] if so_as_fontes else [])],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )

    @property
    def casa(self) -> Path:
        return self.raiz / "build" / "appimage-home" / ".cache" / "python-appimage"


@pytest.fixture
def mundo(tmp_path: Path) -> Mundo:
    return Mundo(tmp_path)


def test_fontes_que_conferem_semeiam_a_casa_do_python_appimage(mundo: Mundo) -> None:
    r = mundo.rodar()
    assert r.returncode == 0, r.stderr
    assert "[ok]" in r.stdout
    assert (mundo.casa / "bin" / ".appimagetool-1.9.1.appdir.x86_64" / "AppRun").is_file()
    assert os.access(mundo.casa / "bin" / "patchelf", os.X_OK)
    assert (mundo.casa / "share" / "excludelist").read_bytes() == b"libc.so.6\n"
    assert os.access(
        mundo.fontes / next(p for p in os.listdir(mundo.fontes) if p.startswith("python3.12")),
        os.X_OK,
    )


def test_um_byte_trocado_reprova_antes_de_semear(mundo: Mundo) -> None:
    """Mordida: a cópia com um byte a mais não passa, e nada fica no cache nem na casa."""
    mundo.adulterar(next(p for p in os.listdir(mundo.servido) if p.startswith("appimagetool")))
    r = mundo.rodar()
    assert r.returncode == 6
    assert "SHA256" in r.stderr
    assert not any(p.startswith("appimagetool") for p in os.listdir(mundo.fontes))
    assert not mundo.casa.exists()


def test_o_hash_fixado_trocado_reprova(mundo: Mundo) -> None:
    """Mordida: um dígito do hash fixado trocado no script reprova a peça que estava certa."""
    texto = mundo.script.read_text(encoding="utf-8")
    sha = _fontes(texto)[0][2]
    mundo.script.write_text(
        texto.replace(sha, ("0" if sha[0] != "0" else "1") + sha[1:]), encoding="utf-8"
    )
    r = mundo.rodar()
    assert r.returncode == 6 and "SHA256" in r.stderr


def test_cache_que_confere_dispensa_a_rede(mundo: Mundo) -> None:
    assert mundo.rodar().returncode == 0
    mundo.sem_rede()
    r = mundo.rodar()
    assert r.returncode == 0, r.stderr


def test_sem_rede_e_sem_cache_diz_qual_peca_faltou(mundo: Mundo) -> None:
    mundo.sem_rede()
    r = mundo.rodar()
    assert r.returncode == 6
    assert "não consegui baixar" in r.stderr
    assert "FONTES_FIXADAS" in r.stderr


def test_o_python_appimage_que_le_a_casa_semeada_passa_pela_guarda(mundo: Mundo) -> None:
    mundo.python_appimage(".cache/python-appimage")
    r = mundo.rodar(so_as_fontes=False)
    assert "[ok] o python-appimage lê as peças fixadas" in r.stdout, r.stdout + r.stderr


def test_o_python_appimage_que_procura_em_outro_lugar_reprova_antes_do_build(mundo: Mundo) -> None:
    """Mordida: uma versão do `python-appimage` com outro cache ignoraria a casa semeada e iria
    buscar as peças na rede; a guarda para antes do `build app`."""
    mundo.python_appimage(".local/share/python-appimage")
    r = mundo.rodar(so_as_fontes=False)
    assert r.returncode == 7, r.stdout + r.stderr
    assert "não lê as peças fixadas" in r.stderr
    assert "python-appimage==1.4.7" in r.stderr
    assert "[3/4]" not in r.stdout


def test_a_release_instala_o_python_appimage_com_que_o_script_foi_medido() -> None:
    versao = re.search(r'^PYTHON_APPIMAGE_VERSAO="([^"]+)"$', _texto(), re.MULTILINE)
    assert versao is not None
    release = (RAIZ / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert f'pip install "python-appimage=={versao.group(1)}" build' in release


@pytest.mark.skipif(shutil.which("shellcheck") is None, reason="sem shellcheck")
def test_o_script_passa_no_shellcheck_sem_aviso_novo() -> None:
    r = subprocess.run(
        ["shellcheck", "-S", "warning", str(SCRIPT)], capture_output=True, text=True, check=False
    )
    assert r.returncode == 0, r.stdout
