"""D-2911-O-FONTE-DE-KERNEL-IGUAL-MORA-UMA-VEZ-SO: o fonte de kernel igual mora uma vez só.

A pasta de cada kernel em `fonte-por-kernel/` guarda só o que difere da raiz do módulo e do kernel
de que herda (`herda.txt`); os cinco `preparar-o-fonte.py` seguem um por módulo, iguais byte a byte.
"""

from __future__ import annotations

import hashlib
import importlib.util
import shutil
from pathlib import Path
from types import ModuleType

import pytest

RAIZ = Path(__file__).resolve().parents[2]
DKMS = RAIZ / "assets" / "dkms"
COM_PASTA = ("hid-playstation", "hid-nintendo", "rtw88-usb")
ANTIGO = "7.2.6-76070206"
NOVO = "7.2.15-76070215"
NAO_E_FONTE = ("raiz.txt", "herda.txt")


def _sha(caminho: Path) -> str:
    return hashlib.sha256(caminho.read_bytes()).hexdigest()


def _da_raiz(modulo: Path) -> dict[str, Path]:
    arquivos = {p.name: p for p in modulo.iterdir() if p.is_file()}
    arquivos.update({f"patch/{p.name}": p for p in (modulo / "patch").glob("*.patch")})
    return arquivos


def _das_pastas(modulo: Path) -> dict[str, dict[str, Path]]:
    saida: dict[str, dict[str, Path]] = {}
    for pasta in sorted((modulo / "fonte-por-kernel").iterdir()):
        if pasta.is_dir():
            saida[pasta.name] = {
                str(p.relative_to(pasta)): p
                for p in pasta.rglob("*")
                if p.is_file() and p.name not in NAO_E_FONTE
            }
    return saida


def repeticoes(dkms: Path) -> list[str]:
    """Cada arquivo de pasta por kernel que repete o sha da raiz do módulo ou o de outra pasta."""
    achados: list[str] = []
    for modulo in sorted(p.parent for p in dkms.glob("*/fonte-por-kernel")):
        shas_da_raiz = {_sha(p): nome for nome, p in _da_raiz(modulo).items()}
        pastas = _das_pastas(modulo)
        for versao, arquivos in pastas.items():
            for nome, caminho in arquivos.items():
                sha = _sha(caminho)
                if sha in shas_da_raiz:
                    achados.append(
                        f"{modulo.name}/{versao}/{nome} repete {shas_da_raiz[sha]} da raiz"
                    )
                for outra, da_outra in pastas.items():
                    if outra != versao:
                        for nome_la, caminho_la in da_outra.items():
                            if _sha(caminho_la) == sha:
                                achados.append(
                                    f"{modulo.name}/{versao}/{nome} repete {outra}/{nome_la}"
                                )
    return achados


def herancas_quebradas(dkms: Path) -> list[str]:
    achados: list[str] = []
    for herda in sorted(dkms.glob("*/fonte-por-kernel/*/herda.txt")):
        pasta = herda.parent
        alvo = pasta.parent / herda.read_text(encoding="utf-8").strip()
        if not alvo.is_dir() or alvo == pasta:
            achados.append(f"{pasta.parent.parent.name}/{pasta.name} herda de pasta que não existe")
        elif (alvo / "herda.txt").is_file():
            achados.append(f"{pasta.parent.parent.name}/{pasta.name} herda de quem também herda")
    return achados


def _preparador(modulo: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        f"preparar_{modulo.name.replace('-', '_')}_d2911", modulo / "preparar-o-fonte.py"
    )
    assert spec and spec.loader
    carregado = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(carregado)
    return carregado


def test_nenhum_arquivo_de_fonte_por_kernel_repete_a_raiz_nem_outra_versao() -> None:
    """Prova da D-2911-O-FONTE-DE-KERNEL-IGUAL-MORA-UMA-VEZ-SO."""
    assert repeticoes(DKMS) == []


def test_a_heranca_de_cada_pasta_aponta_para_uma_pasta_que_guarda_o_seu() -> None:
    assert herancas_quebradas(DKMS) == []
    for pacote in COM_PASTA:
        assert (
            DKMS / pacote / "fonte-por-kernel" / NOVO / "herda.txt"
        ).read_text().strip() == ANTIGO


def test_os_cinco_preparadores_sao_o_mesmo_arquivo() -> None:
    shas = {p.parent.name: _sha(p) for p in DKMS.glob("*/preparar-o-fonte.py")}
    assert len(shas) == 5, sorted(shas)
    assert len(set(shas.values())) == 1, shas


@pytest.mark.parametrize("pacote", COM_PASTA)
def test_o_kernel_novo_monta_o_mesmo_fonte_que_o_antigo_mais_o_que_difere(
    pacote: str, tmp_path: Path
) -> None:
    montado: dict[str, dict[str, str]] = {}
    for build in (ANTIGO, NOVO):
        destino = tmp_path / build
        shutil.copytree(DKMS / pacote, destino)
        frase = _preparador(destino)._do_cache(f"{build}-generic", pacote, destino)
        assert frase and build in frase, frase
        montado[build] = {p.name: _sha(p) for p in destino.iterdir() if p.is_file()}
        assert "herda.txt" not in montado[build]
    proprios = {p.name for p in (DKMS / pacote / "fonte-por-kernel" / NOVO).iterdir()}
    for nome, sha in montado[NOVO].items():
        if nome in proprios:
            continue
        assert montado[ANTIGO][nome] == sha, nome


@pytest.mark.parametrize("pacote", COM_PASTA)
def test_pasta_que_herda_de_pasta_que_sumiu_nao_serve_de_cache(pacote: str, tmp_path: Path) -> None:
    destino = tmp_path / pacote
    shutil.copytree(DKMS / pacote, destino)
    shutil.rmtree(destino / "fonte-por-kernel" / ANTIGO)
    assert _preparador(destino)._do_cache(f"{NOVO}-generic", pacote, destino / "sobra") is None


def _com_a_copia(tmp_path: Path) -> Path:
    copia = tmp_path / "dkms"
    shutil.copytree(DKMS, copia)
    return copia


def test_mordida_o_fonte_da_raiz_copiado_para_uma_versao_reprova(tmp_path: Path) -> None:
    copia = _com_a_copia(tmp_path)
    assert repeticoes(copia) == []
    shutil.copyfile(
        copia / "hid-nintendo" / "hid-nintendo.c",
        copia / "hid-nintendo" / "fonte-por-kernel" / NOVO / "hid-nintendo.c",
    )
    assert any("repete hid-nintendo.c da raiz" in a for a in repeticoes(copia))


def test_mordida_o_fonte_de_outra_versao_copiado_reprova(tmp_path: Path) -> None:
    copia = _com_a_copia(tmp_path)
    por_kernel = copia / "hid-playstation" / "fonte-por-kernel"
    shutil.copyfile(
        por_kernel / ANTIGO / "hid-playstation.c", por_kernel / NOVO / "hid-playstation.c"
    )
    assert any(f"repete {ANTIGO}/hid-playstation.c" in a for a in repeticoes(copia))


def test_mordida_o_patch_igual_de_outra_versao_reprova(tmp_path: Path) -> None:
    copia = _com_a_copia(tmp_path)
    por_kernel = copia / "rtw88-usb" / "fonte-por-kernel"
    shutil.copytree(por_kernel / ANTIGO / "patch", por_kernel / NOVO / "patch")
    assert any("0002" in a and "repete" in a for a in repeticoes(copia))


def test_mordida_herdar_de_pasta_que_nao_existe_reprova(tmp_path: Path) -> None:
    copia = _com_a_copia(tmp_path)
    (copia / "rtw88-usb" / "fonte-por-kernel" / NOVO / "herda.txt").write_text("9.9.9-1\n")
    assert herancas_quebradas(copia)
