"""OS-CAMPOS-MORTOS-DO-MANIFESTO-SAEM-01: o tipo ``perfil`` sai do manifesto, que nada o lia.

Réguas:

1. ``TIPOS`` e o ``Literal`` de ``tipos`` dizem os mesmos três tipos: ``processo``, ``lancador`` e
   ``tema``;
2. o manifesto que declara ``perfil`` é recusado com a frase que nomeia o tipo e lista os que há;
3. o tipo ``processo`` e o ``tema`` seguem aceitos, e as extensões da casa (as do pacote e as
   irmãs que estiverem no disco) abrem pelo mesmo leitor;
4. a ADR 021 não promete mais o ``perfil``.

MORDIDA: o ``perfil`` de volta no ``Literal`` de ``tipos`` reprova as réguas 1 e 2.
"""

from __future__ import annotations

import json
import typing
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.mods import manifesto as m

RAIZ = Path(__file__).resolve().parents[2]
FABRICA = RAIZ / "src" / "hefesto_dualsense4unix" / "mods" / "de_fabrica"
IRMAS = sorted(RAIZ.parent.glob("hefesto-mod-*"))


def _fonte(pasta: Path, tipos: list[str]) -> Path:
    bruto: dict[str, Any] = {
        "id": "so-um-teste", "nome": "Só um teste", "api": ">=2,<3", "licenca": "MIT",
        "versao": "1.0.0",  # (noqa-acento)
        "tipos": tipos,
    }
    if "processo" in tipos:
        bruto["processo"] = {"executar": ["python3", "x.py"]}
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / m.NOME_DO_MANIFESTO).write_text(json.dumps(bruto), encoding="utf-8")
    return pasta


def test_os_tipos_da_tabela_e_do_esquema_sao_os_mesmos_tres() -> None:
    do_esquema = typing.get_args(typing.get_args(m.Manifesto.model_fields["tipos"].annotation)[0])
    assert set(do_esquema) == set(m.TIPOS) == {"processo", "lancador", "tema"}
    assert "perfil" not in m.TIPOS


def test_o_manifesto_com_o_tipo_perfil_e_recusado_com_a_frase(tmp_path: Path) -> None:
    """Prova da D-2911-O-TIPO-PERFIL-SAI-DO-MANIFESTO."""
    pasta = _fonte(tmp_path / "p", ["processo", "perfil"])
    with pytest.raises(m.ManifestoRecusadoError) as exc:
        m.ler_manifesto(pasta)
    frase = str(exc.value)
    assert "«perfil»" in frase
    assert "processo, lancador, tema" in frase


@pytest.mark.parametrize("tipo", ["processo", "tema"])
def test_cada_tipo_que_fica_segue_aceito(tmp_path: Path, tipo: str) -> None:
    assert m.ler_manifesto(_fonte(tmp_path / tipo, [tipo])).tipos == [tipo]


def test_as_extensoes_da_casa_abrem_sem_o_tipo_perfil() -> None:
    todas = [*sorted(FABRICA.iterdir()), *IRMAS]
    pastas = [p for p in todas if (p / m.NOME_DO_MANIFESTO).is_file()]
    assert len(pastas) >= 3
    for pasta in pastas:
        lido = m.ler_manifesto(pasta, exigir_api=False)
        assert set(lido.tipos) <= set(m.TIPOS), pasta.name


def test_a_adr_nao_promete_mais_o_tipo_perfil() -> None:
    adr = RAIZ / "docs" / "adr" / "021-modificacoes-por-processo.md"
    linhas = adr.read_text(encoding="utf-8").splitlines()
    linha = next(x for x in linhas if x.lstrip("- ").startswith("`tipos` é um ou mais"))
    assert "`lancador` e `tema`" in linha
    assert "e `perfil`" not in linha
