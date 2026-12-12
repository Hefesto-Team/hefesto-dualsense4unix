from __future__ import annotations

from tests.conftest import exigir_gi_real

exigir_gi_real("r06 status honesto")

from typing import Any

import pytest

pytest.importorskip("gi")

from hefesto_dualsense4unix.broker import hidraw_broker as hb


class _OpsFalso:
    def __init__(self, expostos: set[str]) -> None:
        self._expostos = expostos

    def is_exposed_to(self, node: str, uid: int) -> bool:
        return node in self._expostos


class TestExposicaoDoFisico:
    def test_lista_so_o_fisico_e_diz_quem_esta_exposto(
        self, tmp_path: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        for base in ("hidraw0", "hidraw1", "hidraw9"):
            (tmp_path / base).mkdir()

        def _validator(node: str) -> str | None:
            base = node.rsplit("/", 1)[-1]
            return base if base in ("hidraw0", "hidraw1") else None

        estado = hb.physical_nodes_exposure(
            1000,
            dev_root="/dev",
            sys_class_hidraw=str(tmp_path),
            ops=_OpsFalso({"/dev/hidraw0"}),
            validator=_validator,
        )

        assert estado == {"/dev/hidraw0": True, "/dev/hidraw1": False}

    def test_sysfs_ilegivel_devolve_vazio(self, tmp_path: Any) -> None:
        assert hb.physical_nodes_exposure(
            1000, sys_class_hidraw=str(tmp_path / "nao-existe")
        ) == {}


