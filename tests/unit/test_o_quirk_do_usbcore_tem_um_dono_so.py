"""O quirk do usbcore tem um dono só: `integrations/kernel_cmdline`.

`HEFESTO_QUIRK_IDS` (o de hoje) e `HEFESTO_QUIRK_IDS_VELHOS` (o `0df2`, que o instalador troca)
são o único registro. Quem lê a linha do kernel (o uninstall, o doctor da tempestade) deriva
dele; a cópia morta que a aba de emulação guardava (só o `0ce6:gn`, sem leitor desde a saída
da janela GTK) saiu.

MORDIDA: escrever um id à mão em `memoria_dos_controles`, `storm_doctor` ou
`emulation_actions` reprova `test_nenhum_leitor_escreve_o_id_a_mao`; tirar o velho da
derivação reprova `test_o_uninstall_reconhece_o_quirk_velho_e_o_de_hoje`.
"""
from __future__ import annotations

import ast
import pathlib
import re

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
SRC = RAIZ / "src" / "hefesto_dualsense4unix"
LEITORES = (
    SRC / "utils" / "memoria_dos_controles.py",
    SRC / "integrations" / "storm_doctor.py",
    SRC / "app" / "actions" / "emulation_actions.py",
)


def _atribuicoes_de_topo(arquivo: pathlib.Path, nomes: set[str] | None) -> list[str]:
    achados = []
    for no in ast.parse(arquivo.read_text(encoding="utf-8")).body:
        alvos = no.targets if isinstance(no, ast.Assign) else []
        if nomes is not None and not any(
                isinstance(a, ast.Name) and a.id in nomes for a in alvos):
            continue
        achados += re.findall(r"054c:0[0-9a-f]{3}", ast.unparse(no))
    return achados


def test_nenhum_leitor_escreve_o_id_a_mao() -> None:
    assert _atribuicoes_de_topo(LEITORES[0], None) == []
    assert _atribuicoes_de_topo(LEITORES[1], {"_QUIRK_RE", "_QUIRK_DO_PAD_VIRTUAL_RE"}) == []
    assert re.findall(r"054c:0[0-9a-f]{3}", LEITORES[2].read_text(encoding="utf-8")) == []


def test_a_derivacao_traz_o_de_hoje_e_o_velho() -> None:
    from hefesto_dualsense4unix.integrations.kernel_cmdline import (
        HEFESTO_QUIRK_IDS,
        HEFESTO_QUIRK_IDS_VELHOS,
    )
    from hefesto_dualsense4unix.utils.memoria_dos_controles import _quirks_do_usbcore

    assert _quirks_do_usbcore() == HEFESTO_QUIRK_IDS + HEFESTO_QUIRK_IDS_VELHOS
    assert "054c:0df2:gn" in HEFESTO_QUIRK_IDS_VELHOS


@pytest.mark.parametrize("linha", ["054c:0ce6:gn", "054c:0df2:gn"])
def test_o_uninstall_reconhece_o_quirk_velho_e_o_de_hoje(
    tmp_path: pathlib.Path, linha: str
) -> None:
    from hefesto_dualsense4unix.utils import memoria_dos_controles as m

    lar = tmp_path / "lar"
    raizes = m.Raizes(
        lar=lar, config=lar / ".config", estado=lar / ".local/state", dados=lar / ".local/share",
        cache=lar / ".cache", execucao=tmp_path / "run", bluez=tmp_path / "bluez",
        varlib=tmp_path / "varlib", guardado_do_root=tmp_path / "guardado",
        sistema=tmp_path / "sistema", repositorio=RAIZ,
    )
    (raizes.sistema / "etc/kernelstub").mkdir(parents=True)
    (raizes.sistema / "etc/kernelstub/configuration").write_text(
        f'{{"user": {{"kernel_options": ["usbcore.quirks={linha}"]}}}}', encoding="utf-8")
    rastros = m._rastros_do_sistema(raizes)
    assert [r for r in rastros if "quirk usbcore" in r.o_que], rastros


def test_o_doctor_da_tempestade_deriva_do_dono() -> None:
    from hefesto_dualsense4unix.integrations.storm_doctor import check_quirk

    assert "OK" in check_quirk("054c:0ce6:gn")[0]
    assert "WARN" in check_quirk("054c:0df2:gn")[0]
