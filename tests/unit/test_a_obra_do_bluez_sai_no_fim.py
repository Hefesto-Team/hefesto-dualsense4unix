import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
ROTEIRO = RAIZ / "scripts" / "enxugar_a_obra.sh"


def test_a_obra_sai_inteira(tmp_path):
    obra = tmp_path / "bluez-obra"
    (obra / "bluez-5.80" / "src").mkdir(parents=True)
    (obra / "bluez-5.80" / "src" / "main.c").write_text("x", encoding="utf-8")
    (obra / "libbluetooth-dev_5.80_amd64.deb").write_text("pacote", encoding="utf-8")
    entrega = tmp_path / "bluez-backport"
    entrega.mkdir()
    (entrega / "libbluetooth-dev_5.80_amd64.deb").write_text("pacote", encoding="utf-8")
    subprocess.run(["bash", str(ROTEIRO), str(obra)], check=True)
    assert not obra.exists()
    assert (entrega / "libbluetooth-dev_5.80_amd64.deb").read_text(encoding="utf-8") == "pacote"


def test_o_aviso_do_pipewire_aponta_a_entrega(tmp_path):
    cache = tmp_path / "cache"
    (cache / "bluez-backport").mkdir(parents=True)
    receita = RAIZ / "scripts" / "construir_pipewire_backport.sh"
    texto = receita.read_text(encoding="utf-8")
    inicio = texto.index("avisar_do_libbluetooth_dev() {")
    funcao = texto[inicio:texto.index("\n}\n", inicio) + 3]
    falsos = tmp_path / "bin"
    falsos.mkdir()
    (falsos / "dpkg").write_text("#!/bin/sh\necho amd64\n", encoding="utf-8")
    (falsos / "dpkg-query").write_text("#!/bin/sh\nprintf '5.88-0ubuntu0.1~hefesto24.04.7'\n",
                                       encoding="utf-8")
    for falso in falsos.iterdir():
        falso.chmod(0o755)
    (cache / "bluez-backport" / "libbluetooth-dev_5.88-0ubuntu0.1~hefesto24.04.7_amd64.deb").write_text(
        "pacote", encoding="utf-8")
    feito = subprocess.run(
        ["bash", "-c", funcao + "\navisar_do_libbluetooth_dev 'falta libbluetooth-dev'"],
        check=True, capture_output=True, text=True, timeout=30,
        env={"PATH": f"{falsos}:/usr/bin:/bin", "HEFESTO_BLUEZ_CACHE": str(cache), "HOME": str(tmp_path)})
    assert f"sudo apt install {cache}/bluez-backport/libbluetooth-dev_" in feito.stderr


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


def test_a_receita_copiada_pelo_atualizador_leva_o_enxugo(tmp_path):
    import importlib.util
    import sys

    spec = importlib.util.spec_from_file_location(
        "receita_nova_da_obra", RAIZ / "scripts" / "hefesto_receita_nova.py")
    rn = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = rn
    spec.loader.exec_module(rn)
    receitas = tmp_path / "receitas"
    (receitas / "scripts").mkdir(parents=True)
    for nome in ("construir_bluez_backport.sh", "enxugar_a_obra.sh"):
        (receitas / "scripts" / nome).write_bytes((RAIZ / "scripts" / nome).read_bytes())
    (receitas / "assets" / "bluez-backport").mkdir(parents=True)
    receita = rn._copiar_a_receita(receitas, tmp_path / "obra", "bluez")
    assert (receita / "scripts" / "enxugar_a_obra.sh").is_file()


def test_o_enxugo_que_falta_nao_derruba_a_compilacao(tmp_path):
    receita = (RAIZ / "scripts" / "construir_bluez_backport.sh").read_text(encoding="utf-8")
    chamadas = [linha.strip() for linha in receita.splitlines() if "enxugar_a_obra.sh" in linha]
    assert len(chamadas) == 2
    obra = tmp_path / "bluez-obra"
    (obra / "bluez-5.80").mkdir(parents=True)
    for chamada in chamadas:
        roteiro = tmp_path / "sem-enxugo" / "construir.sh"
        roteiro.parent.mkdir(exist_ok=True)
        roteiro.write_text(
            'set -euo pipefail\ndiga() { printf "%s\\n" "$*"; }\n'
            f'OBRA="{obra}"\n{chamada}\necho fim\n', encoding="utf-8")
        feito = subprocess.run(["bash", str(roteiro)], capture_output=True, text=True,
                               check=False)
        assert feito.returncode == 0
        assert "aviso:" in feito.stdout and "fim" in feito.stdout
