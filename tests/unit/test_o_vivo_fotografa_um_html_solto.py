from __future__ import annotations

import os
import pathlib
import subprocess
import sys

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
VIVO = RAIZ / "src/hefesto_dualsense4unix/interface/hefesto_vivo.py"

VERDE = (10, 200, 30)
VERMELHO = (200, 10, 30)
AZUL = (0, 0, 255)

HTML = """<!doctype html><html><head><meta charset="utf-8"><title>Ficha de mentira</title>
<style>
body{margin:0;background:#fff}
#alvo{position:absolute;left:100px;top:80px;width:200px;height:50px;background:rgb(10,200,30)}
#dica{display:none;position:absolute;left:100px;top:140px;width:60px;height:20px;
      background:rgb(200,10,30)}
#alvo.aberto + #dica{display:block}
#ponta{position:absolute;left:400px;top:80px;width:30px;height:30px;background:#000}
#ponta:target{background:rgb(0,0,255)}
#paira{position:absolute;left:500px;top:80px;width:30px;height:30px;background:#000}
#paira.pairado{background:rgb(200,10,30)}
#tarde{position:absolute;left:600px;top:80px;width:40px;height:40px;background:#000}
#tarde.chegou{background:rgb(0,0,255)}
.tela-nova{position:absolute;left:700px;top:80px;width:40px;height:40px}
.tela-nova > .tn-cx{width:40px;height:40px;background:rgb(0,0,255)}
#ordem{position:absolute;left:700px;top:140px;margin:0;padding:0;list-style:none}
#ordem li{width:40px;height:20px;background:rgb(200,10,30)}
</style></head>
<body><div id="alvo" onclick="this.classList.add('aberto')"></div><div id="dica"></div>
<div id="ponta"></div><div id="paira"></div>
<div id="tarde" onclick="setTimeout(() => this.classList.add('chegou'), 600)"></div>
<div class="tela-nova"><div class="tn-cx" id="cx"></div></div>
<ol id="ordem" data-hef="editor.ordem"><li></li></ol>
<script>
document.getElementById('paira')
  .addEventListener('mouseover', e => e.target.classList.add('pairado'));
</script></body></html>
"""


@pytest.fixture
def ficha(tmp_path: pathlib.Path) -> pathlib.Path:
    pasta = tmp_path / "ficha"
    pasta.mkdir()
    (pasta / "f.html").write_text(HTML, encoding="utf-8")
    return pasta / "f.html"


def _vivo(tmp_path: pathlib.Path, *args: str) -> subprocess.CompletedProcess[str]:
    lar = tmp_path / "lar"
    pastas = {"HOME": lar, "XDG_CONFIG_HOME": lar / ".config",
              "XDG_DATA_HOME": lar / ".local/share", "XDG_STATE_HOME": lar / ".local/state",
              "XDG_CACHE_HOME": lar / ".cache", "XDG_RUNTIME_DIR": lar / "run"}
    for pasta in pastas.values():
        pasta.mkdir(parents=True, exist_ok=True)
    (lar / "run").chmod(0o700)
    ambiente = {**os.environ, **{k: str(v) for k, v in pastas.items()},
                "PYTHONPATH": str(RAIZ / "src"), "PYTHONDONTWRITEBYTECODE": "1",
                "NO_AT_BRIDGE": "1"}
    ambiente.pop("DBUS_SESSION_BUS_ADDRESS", None)
    assert pathlib.Path(ambiente["HOME"]).resolve() != pathlib.Path.home().resolve()
    filho = subprocess.run([sys.executable, str(VIVO), "--oculta", "--segundos", "15", *args],
                           capture_output=True, text=True, timeout=60, env=ambiente,
                           cwd=str(tmp_path))
    if "No module named 'gi'" in filho.stderr and not os.environ.get("HEFESTO_EXIGE_GTK_REAL"):
        pytest.skip("a janela precisa do PyGObject do sistema")
    return filho


def _tamanho(foto: pathlib.Path) -> tuple[int, int]:
    import cairo

    img = cairo.ImageSurface.create_from_png(str(foto))
    return img.get_width(), img.get_height()


def _cor(foto: pathlib.Path, x: int, y: int) -> tuple[int, int, int]:
    import cairo

    img = cairo.ImageSurface.create_from_png(str(foto))
    ponto = y * img.get_stride() + x * 4
    azul, verde, vermelho = bytes(img.get_data()[ponto:ponto + 3])
    return vermelho, verde, azul


def test_o_caminho_com_barra_e_um_html_solto(ficha: pathlib.Path) -> None:
    from hefesto_dualsense4unix.interface import hefesto_vivo, onde

    assert hefesto_vivo.o_html_solto(f"{ficha}#janela") == (ficha.resolve(), "janela")
    assert hefesto_vivo.o_html_solto(str(ficha)) == (ficha.resolve(), "")
    publicada = onde.pagina("10-perfis.html", publicado=True)
    for pedido in ("10", "10-perfis", "10-perfis.html", str(publicada),
                   str(ficha.parent / "nao-existe.html"), str(ficha.parent)):
        assert hefesto_vivo.o_html_solto(pedido) is None, pedido


def test_o_recorte_tem_o_respiro_o_zoom_e_fica_na_vista() -> None:
    from hefesto_dualsense4unix.interface.hefesto_vivo import RESPIRO_DA_FOTO_PX, recorte_da_foto

    r = RESPIRO_DA_FOTO_PX
    caixa = {"x0": 100.0, "y0": 80.0, "x1": 300.0, "y1": 160.0}
    assert recorte_da_foto(caixa, 1.0, 1212, 809) == (100 - r, 80 - r, 200 + 2 * r, 80 + 2 * r)
    assert recorte_da_foto(caixa, 1.5, 1212, 809) == (
        round((100 - r) * 1.5), round((80 - r) * 1.5), round(200 * 1.5 + 2 * r * 1.5),
        round(80 * 1.5 + 2 * r * 1.5))
    no_canto = {"x0": 4.0, "y0": 0.0, "x1": 50.0, "y1": 10.0}
    assert recorte_da_foto(no_canto, 1.0, 1212, 809) == (0, 0, 46 + 2 * r, 10 + 2 * r)
    assert recorte_da_foto({"x0": 1300.0, "y0": 0.0, "x1": 1400.0, "y1": 9.0},
                           1.0, 1212, 809) is None
    assert recorte_da_foto({"x0": 1200.0, "y0": 0.0, "x1": 1400.0, "y1": 9.0},
                           1.0, 1212, 809) == (1200 - r, 0, 1212 - 1200 + r, 9 + 2 * r)


def test_o_vivo_fotografa_o_recorte_do_html_solto_no_webkit(
        tmp_path: pathlib.Path, ficha: pathlib.Path) -> None:
    from tests.conftest import a_sonda_do_webkit_subiu

    foto = tmp_path / "recorte.png"
    filho = _vivo(tmp_path, "--abre", str(ficha), "--foto", str(foto), "--recorte", "#alvo",
                  "--uniao", "#dica", "--clicar", "#alvo", "--pairar", "#paira")
    a_sonda_do_webkit_subiu(filho)
    assert f"foto: {foto}" in filho.stdout, filho.stdout + filho.stderr[-800:]
    assert _tamanho(foto) == (224, 104)
    assert _cor(foto, 12, 12) == VERDE
    assert _cor(foto, 211, 61) == VERDE
    assert _cor(foto, 20, 75) == VERMELHO
    assert _cor(foto, 100, 75) == (255, 255, 255)
    assert _cor(foto, 5, 5) == (255, 255, 255)


def test_o_vivo_fotografa_a_janela_inteira_com_a_ancora(
        tmp_path: pathlib.Path, ficha: pathlib.Path) -> None:
    from hefesto_dualsense4unix.interface.janela import TAMANHO_OCULTA
    from tests.conftest import a_sonda_do_webkit_subiu

    foto = tmp_path / "inteira.png"
    filho = _vivo(tmp_path, "--abre", f"{ficha}#ponta", "--foto", str(foto),
                  "--pairar", "#paira")
    a_sonda_do_webkit_subiu(filho)
    assert f"foto: {foto}" in filho.stdout, filho.stdout + filho.stderr[-800:]
    assert _tamanho(foto) == TAMANHO_OCULTA
    assert _cor(foto, 415, 95) == AZUL
    assert _cor(foto, 515, 95) == VERMELHO


def test_a_vista_da_o_tamanho_da_janela_e_a_ficha_mostra_o_que_a_folha_da_casa_esconde(
        tmp_path: pathlib.Path, ficha: pathlib.Path) -> None:
    from tests.conftest import a_sonda_do_webkit_subiu

    foto = tmp_path / "vista.png"
    filho = _vivo(tmp_path, "--abre", str(ficha), "--foto", str(foto), "--vista", "1400x900")
    a_sonda_do_webkit_subiu(filho)
    assert f"foto: {foto}" in filho.stdout, filho.stdout + filho.stderr[-800:]
    assert _tamanho(foto) == (1400, 900)
    assert _cor(foto, 720, 100) == AZUL
    assert _cor(foto, 720, 150) == VERMELHO


@pytest.mark.parametrize("pedido", [
    ("--abre", "10", "--recorte", "#alvo"),
    ("--recorte", "#alvo"),
    ("--abre", "10-perfis", "--clicar", "#alvo", "--vista", "800x600"),
])
def test_as_opcoes_do_html_solto_sem_o_html_solto_reprovam_antes_da_janela(
        tmp_path: pathlib.Path, pedido: tuple[str, ...]) -> None:
    filho = _vivo(tmp_path, "--foto", str(tmp_path / "x.png"), *pedido)
    assert filho.returncode == 2, filho.stdout + filho.stderr[-800:]
    assert "só vale com o `--abre` de um HTML solto" in filho.stderr, filho.stderr[-800:]
    assert not (tmp_path / "x.png").exists()


def test_a_vista_fora_do_formato_reprova_antes_da_janela(
        tmp_path: pathlib.Path, ficha: pathlib.Path) -> None:
    filho = _vivo(tmp_path, "--abre", str(ficha), "--foto", str(tmp_path / "x.png"),
                  "--vista", "1400")
    assert filho.returncode == 2, filho.stdout + filho.stderr[-800:]
    assert "o --vista é LARGxALT" in filho.stderr, filho.stderr[-800:]


def test_a_foto_espera_a_pintura_que_chega_depois_do_clique(
        tmp_path: pathlib.Path, ficha: pathlib.Path) -> None:
    from tests.conftest import a_sonda_do_webkit_subiu

    foto = tmp_path / "tarde.png"
    filho = _vivo(tmp_path, "--abre", str(ficha), "--foto", str(foto), "--recorte", "#tarde",
                  "--clicar", "#tarde")
    a_sonda_do_webkit_subiu(filho)
    assert f"foto: {foto}" in filho.stdout, filho.stdout + filho.stderr[-800:]
    assert _cor(foto, 32, 32) == AZUL


def test_o_seletor_que_nao_casa_reprova_e_nao_deixa_foto(
        tmp_path: pathlib.Path, ficha: pathlib.Path) -> None:
    from tests.conftest import a_sonda_do_webkit_subiu

    foto = tmp_path / "nada.png"
    filho = _vivo(tmp_path, "--abre", str(ficha), "--foto", str(foto), "--recorte", "#sumiu")
    if filho.returncode == 0:
        pytest.fail(f"o seletor que não casa aprovou: {filho.stdout}")
    if "REPROVA: o seletor não casou com nada: #sumiu" not in filho.stderr:
        a_sonda_do_webkit_subiu(filho)
    assert not foto.exists()


def test_o_html_solto_sem_oculta_nao_abre_janela(tmp_path: pathlib.Path,
                                                ficha: pathlib.Path) -> None:
    from hefesto_dualsense4unix.interface import hefesto_vivo

    class Args:
        oculta = False
        foto = str(tmp_path / "x.png")

    assert hefesto_vivo.fotografar_o_html_solto(Args(), ficha, "") == 2  # type: ignore[arg-type]
    assert not (tmp_path / "x.png").exists()
