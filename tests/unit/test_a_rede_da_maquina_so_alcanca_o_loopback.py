"""A extensão com ``rede:maquina`` fala só com o loopback desta máquina (05/12/2026).

O menor alcance com rede: entre o ``pasta`` e o ``bwrap``, a caixa tira toda rota de fora e não
põe nenhuma de volta; do ``127.0.0.1`` da casa, só as ``portas`` declaradas. Sem o ``pasta``, a
caixa fica sem rede (``--unshare-net``) e o «sim» não promete rede nenhuma
(D-0512-A-REDE-DA-MAQUINA-SO-ALCANCA-O-LOOPBACK).

MORDIDA (05/12/2026, md5 conferido): sem o filtro da ``rede:maquina`` na linha da caixa, o endereço
de fora deixa de cair na hora e o teste do ``pasta`` real reprova. Sem o IPv6 no filtro, o
``fe80::1`` atende e o ``2001:db8::1`` espera o prazo (05/12/2026, md5 conferido).
"""
from __future__ import annotations

import shutil
import socket
import subprocess
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.mods import supervisor as sup
from hefesto_dualsense4unix.mods.manifesto import Manifesto, o_que_a_permissao_deixa
from tests.unit.test_a_caixa_com_rede_abre_so_as_portas_declaradas import _caixa, _o_pasta
from tests.unit.test_as_modificacoes_rodam_fora_do_daemon import curto  # noqa: F401

_PASTA_DE_MENTIRA = "/usr/bin/pasta"


def _maquina(portas: dict[str, Any] | None = None) -> Manifesto:
    bruto: dict[str, Any] = {
        "id": "exemplo", "nome": "Exemplo", "versao": "0.1.0", "api": ">=1,<3",  # (noqa-acento)
        "licenca": "MIT", "tipos": ["processo"], "processo": {"executar": ["python3", "m.py"]},
        "permissoes": ["rede:maquina"],  # (noqa-acento)
    }
    if portas is not None:
        bruto["portas"] = portas
    return Manifesto.model_validate(bruto)


def test_a_linha_da_rede_da_maquina_leva_o_filtro_e_sem_o_pasta_fica_sem_rede(
        curto: Path) -> None:  # noqa: F811
    """D-0512-A-REDE-DA-MAQUINA-SO-ALCANCA-O-LOOPBACK."""
    linha = _caixa(curto, _maquina(), ["true"], pasta=_PASTA_DE_MENTIRA)
    fim_do_pasta = linha.index("--")
    assert linha[fim_do_pasta + 1:fim_do_pasta + 5] == sup.linha_so_da_maquina()
    assert "--unshare-net" not in linha and "/run/systemd/resolve" not in linha
    sem_pasta = _caixa(curto, _maquina(), ["true"], pasta=None)
    assert "--unshare-net" in sem_pasta and sup.SO_A_MAQUINA not in sem_pasta


def test_o_sim_da_rede_da_maquina_nao_promete_a_internet(
        monkeypatch: pytest.MonkeyPatch) -> None:
    assert o_que_a_permissao_deixa("rede:maquina") == "Falar só com programas desta máquina."
    monkeypatch.setattr(sup, "rede_propria_da_caixa", lambda: _PASTA_DE_MENTIRA)
    assert sup.frase_da_rede(_maquina()) == ""
    monkeypatch.setattr(sup, "rede_propria_da_caixa", lambda: None)
    assert sup.frase_da_rede(_maquina()) == ""


_SONDA = """
import errno, socket, sys
def tenta(onde, familia=socket.AF_INET):
    s = socket.socket(familia); s.settimeout(1.5)
    try:
        s.connect(onde); return "atende"
    except OSError as exc:
        return errno.errorcode.get(exc.errno, type(exc).__name__)
rotas = [l.split()[1] for l in open("/proc/net/route").read().splitlines()[1:]]
print("rotas", len(rotas))
print("declarada", tenta(("127.0.0.1", int(sys.argv[1]))))
for nome, alvo in (("fora", "192.0.2.1"), ("casa", "10.255.255.1"), ("vizinho", "192.168.255.1")):
    print(nome, tenta((alvo, 443)))
print("fora6", tenta(("2001:db8::1", 443), socket.AF_INET6))
enlace = {tenta(("fe80::1", 443, 0, i), socket.AF_INET6)
          for i, n in socket.if_nameindex() if n != "lo"}
print("enlace6", "atende" if "atende" in enlace else "ENETUNREACH")
"""


def test_com_o_pasta_real_a_caixa_da_maquina_nao_tem_rota_para_fora(curto: Path) -> None:  # noqa: F811
    """Os endereços de fora são de documentação, de faixa privada e de enlace, no IPv4 e no IPv6:
    com rota, o ``connect`` esperaria o prazo; sem rota, cai na hora com ``ENETUNREACH``."""
    pasta = _o_pasta()
    if shutil.which("ip") is None:
        pytest.skip("sem o ip, que a caixa da rede:maquina usa, nesta máquina")
    servico = socket.socket()
    try:
        servico.bind(("127.0.0.1", 0))
        servico.listen(4)
        declarada = servico.getsockname()[1]
        manifesto = _maquina({"da_casa": [{"porta": declarada, "nome": "o programa da máquina"}]})
        argv = _caixa(curto, manifesto, ["/usr/bin/python3", "-c", _SONDA, str(declarada)],
                      pasta=pasta)
        feito = subprocess.run(argv, capture_output=True, text=True, timeout=60, check=False)
        assert feito.returncode == 0, feito.stderr
        visto = dict(linha.split(" ", 1) for linha in feito.stdout.splitlines())
    finally:
        servico.close()
    assert visto == {"rotas": "0", "declarada": "atende", "fora": "ENETUNREACH",
                     "casa": "ENETUNREACH", "vizinho": "ENETUNREACH", "fora6": "ENETUNREACH",
                     "enlace6": "ENETUNREACH"}, visto
