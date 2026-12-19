import os
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "rodar-a-suite.sh"


def _pasta(raiz: Path, nome: str, horas: float) -> Path:
    pasta = raiz / nome
    (pasta / "dentro").mkdir(parents=True)
    (pasta / "dentro" / "lote-000.log").write_text("FAILED x\n")
    quando = time.time() - horas * 3600
    os.utime(pasta, (quando, quando))
    return pasta


def _rodar(raiz: Path, usuario: str) -> None:
    ambiente = {**os.environ, "RAIZ_DO_TMP": str(raiz), "LISTAR_O_WEBKIT": "1", "USER": usuario}
    feito = subprocess.run(
        ["bash", str(SCRIPT), "tests/conftest.py"],
        cwd=RAIZ, env=ambiente, capture_output=True, text=True, timeout=60,
    )
    assert feito.returncode == 0, feito.stderr


def test_a_pasta_de_mais_de_um_dia_some_e_a_de_hoje_fica(tmp_path):
    tmp_path = tmp_path / "tmp"
    tmp_path.mkdir()
    velha = _pasta(tmp_path, "suite-velha1", 30)
    nova = _pasta(tmp_path, "suite-nova01", 2)
    outra = _pasta(tmp_path, "outra-coisa", 30)
    _rodar(tmp_path, os.environ.get("USER") or subprocess.run(
        ["id", "-un"], capture_output=True, text=True).stdout.strip())
    assert not velha.exists()
    assert nova.exists()
    assert outra.exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["outra-coisa", "suite-nova01"]


def test_a_pasta_velha_de_outro_usuario_fica(tmp_path):
    velha = _pasta(tmp_path, "suite-velha2", 30)
    _rodar(tmp_path, "root")
    assert velha.exists()


def test_o_lote_em_pasta_comprida_liga_o_socket_e_apaga_o_tmp(tmp_path):
    marca = tmp_path / "tmp-visto.txt"
    teste = tmp_path / "test_liga_o_socket.py"
    teste.write_text(
        "import os\nimport socket\nfrom pathlib import Path\n\n\n"
        "def test_liga(tmp_path):\n"
        f"    Path({str(marca)!r}).write_text(os.environ['TMPDIR'])\n"
        "    with socket.socket(socket.AF_UNIX) as s:\n"
        "        s.bind(str(tmp_path / 'hefesto-dualsense4unix.sock'))\n"
    )
    funda = tmp_path / ("corridas-" + "x" * 70) / "arquivos"
    funda.mkdir(parents=True)
    lote = funda / "4294967295-documentos-lote-3.txt"
    lote.write_text(f"{teste}\n")
    feito = subprocess.run(
        ["bash", str(SCRIPT), "--lote", str(lote)],
        cwd=RAIZ, env={**os.environ, "HEFESTO_PY": sys.executable},
        capture_output=True, text=True, timeout=120,
    )
    log = Path(f"{lote}.log").read_text()
    assert feito.returncode == 0, feito.stdout + log
    visto = marca.read_text()
    assert len(visto) <= 20, visto
    assert not Path(visto).exists()
    assert not (funda / "4294967295-documentos-t3.txt").exists()


def _lote_lento(tmp_path: Path, teto: str | None) -> subprocess.CompletedProcess:
    teste = tmp_path / "test_demora.py"
    teste.write_text(
        "import time\n\n\ndef test_reprova():\n    assert False\n\n\n"
        "def test_demora():\n    time.sleep(8)\n"
    )
    lote = tmp_path / "lote-1"
    lote.write_text(f"{teste}\n")
    ambiente = {**os.environ, "HEFESTO_PY": sys.executable}
    ambiente.pop("HEFESTO_TETO_DO_LOTE_S", None)
    if teto is not None:
        ambiente["HEFESTO_TETO_DO_LOTE_S"] = teto
    return subprocess.run(
        ["bash", str(SCRIPT), "--lote", str(lote)],
        cwd=RAIZ, env=ambiente, capture_output=True, text=True, timeout=120,
    )


def test_o_lote_cortado_pelo_teto_diz_o_corte_e_quantos_reprovaram(tmp_path):
    feito = _lote_lento(tmp_path, "3")
    assert feito.returncode == 1, feito.stdout
    assert "CORTADO pelo teto de 3 s" in feito.stdout, feito.stdout
    assert "testes reprovados até o corte: 1" in feito.stdout, feito.stdout
    assert not (tmp_path / "t1").exists()


def test_o_teto_do_lote_vem_de_quem_chama_e_o_lote_que_cabe_diz_o_nome(tmp_path):
    feito = _lote_lento(tmp_path, "60")
    assert feito.returncode == 1, feito.stdout
    assert "CORTADO" not in feito.stdout, feito.stdout
    assert "test_reprova" in feito.stdout, feito.stdout


def _com_jogo_de_mentira(
    tmp_path: Path, args: list[str], listar: bool, script: Path = SCRIPT
) -> subprocess.CompletedProcess:
    marca = f"jogo-de-mentira-{os.getpid()}-{tmp_path.name}"
    jogo = subprocess.Popen(["bash", "-c", f"exec -a {marca} sleep 60"])
    try:
        time.sleep(0.3)
        ambiente = {**os.environ, "RAIZ_DO_TMP": str(tmp_path), "JOGO_ABERTO": marca}
        ambiente.pop("LISTAR_O_WEBKIT", None)
        if listar:
            ambiente["LISTAR_O_WEBKIT"] = "1"
        return subprocess.run(
            ["bash", str(script), *args], cwd=RAIZ, env=ambiente, capture_output=True, text=True, timeout=60,
        )
    finally:
        jogo.kill()
        jogo.wait()


def test_a_suite_inteira_espera_o_jogo_fechar(tmp_path):
    arvore = tmp_path / "arvore"
    (arvore / "scripts").mkdir(parents=True)
    (arvore / "tests").mkdir()
    copia = arvore / "scripts" / SCRIPT.name
    copia.write_text(SCRIPT.read_text())
    feito = _com_jogo_de_mentira(tmp_path, [], listar=False, script=copia)
    assert feito.returncode == 3, feito.stderr
    assert "jogo aberto" in feito.stderr
    assert list(tmp_path.glob("suite-*")) == []


def test_com_jogo_aberto_o_arquivo_pedido_e_a_lista_da_janela_seguem(tmp_path):
    assert _com_jogo_de_mentira(tmp_path, ["tests/conftest.py"], listar=True).returncode == 0
    assert _com_jogo_de_mentira(tmp_path, [], listar=True).returncode == 0
