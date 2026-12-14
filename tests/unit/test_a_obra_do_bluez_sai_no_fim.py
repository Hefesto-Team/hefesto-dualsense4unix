import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
ROTEIRO = RAIZ / "scripts" / "enxugar_a_obra.sh"


def test_sobra_so_o_pacote(tmp_path):
    obra = tmp_path / "bluez-obra"
    (obra / "bluez-5.80" / "src").mkdir(parents=True)
    (obra / "bluez-5.80" / "src" / "main.c").write_text("x", encoding="utf-8")
    (obra / "libbluetooth-dev_5.80_amd64.deb").write_text("pacote", encoding="utf-8")
    subprocess.run(["bash", str(ROTEIRO), str(obra)], check=True)
    assert sorted(p.name for p in obra.iterdir()) == ["libbluetooth-dev_5.80_amd64.deb"]


def test_recusa_pasta_com_outro_nome(tmp_path):
    outra = tmp_path / "documentos"
    outra.mkdir()
    (outra / "a.txt").write_text("x", encoding="utf-8")
    feito = subprocess.run(["bash", str(ROTEIRO), str(outra)], check=False)
    assert feito.returncode == 2
    assert (outra / "a.txt").exists()


def test_a_compilacao_chama_o_enxugo():
    assert "enxugar_a_obra.sh" in (RAIZ / "scripts" / "construir_bluez_backport.sh").read_text(
        encoding="utf-8")


def test_as_receitas_do_atualizador_levam_o_enxugo():
    camada = (RAIZ / "scripts" / "lib" / "camada_de_maquina.sh").read_text(encoding="utf-8")
    inicio = camada.index("_instalar_as_receitas_do_atualizador() {")
    copia = camada[inicio:camada.index("\n}\n", inicio)]
    assert "enxugar_a_obra.sh" in copia
