"""HAPTICA-POR-RADIO-01 (P3) — o endpoint que o produto publica por LUGAR.

O nó é o que fez o FICTICIO03 aceitar mandar a vibração pelo rádio, medido em
18/09/2026: com ele, o jogo abriu `HiFi__Speaker__sink (float32le 4ch)`; a
mesma passada, com o `sysfs.path` errado por UM NÍVEL da árvore do USB, não
abriu nada.

Nenhuma régua daqui toca o servidor de som: o `pactl` é dublê e o sysfs é de
mentira.

**POR LUGAR DESDE 28/09/2026** (A-HAPTICA-CHEGA-A-QUEM-ENTRA-DEPOIS-01): o nó
era um por controle no rádio, com o nome pelo rabo do endereço; passou a ser um
por lugar (P1 a P4), com o nome pelo lugar. As agulhas, o formato, a âncora e
as aspas são os mesmos.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import endpoint_de_haptica as eh

_LUGAR = 3


def _runner_que_grava(saida: str = "42\n"):
    chamadas: list[list[str]] = []

    def correr(argv: list[str]) -> str | None:
        chamadas.append(argv)
        return saida

    return correr, chamadas


@pytest.fixture
def ancora(tmp_path: Path) -> eh.Ancora:
    return eh.Ancora(
        syspath="/devices/pci0000:00/usb3/3-4",
        declarado="/devices/pci0000:00/usb3/3-4/3-4:1.0",
        nome="USB2.1 Hub",
    )


@pytest.fixture
def sysfs(tmp_path: Path) -> Path:
    """Um sysfs de mentira: um hub com interface, um sem, e um com placa de som."""
    raiz = tmp_path / "sys"
    devs = raiz / "bus" / "usb" / "devices"
    for nome, tem_interface, tem_som in (
        ("3-4", True, False),
        ("3-5", False, False),
        ("3-6", True, True),
    ):
        d = devs / nome
        d.mkdir(parents=True)
        (d / "busnum").write_text("3\n")
        (d / "devnum").write_text("2\n")
        (d / "product").write_text(f"aparelho {nome}\n")
        if tem_interface:
            iface = d / f"{nome}:1.0"
            iface.mkdir()
            (iface / "uevent").write_text("DEVTYPE=usb_interface\n")
            if tem_som:
                (iface / "sound" / "card3").mkdir(parents=True)
    return raiz


# -- o nome --------------------------------------------------------------------


def test_o_nome_tem_as_tres_agulhas_que_o_ge_procura() -> None:
    nome = eh.nome_do_endpoint(_LUGAR)
    for agulha in eh.AGULHAS:
        assert agulha in nome, agulha


def test_o_nome_cabe_no_limite_do_servidor() -> None:
    """`PA_NAME_MAX` é 128 com o `\\0`; acima disso o servidor recusa o nó."""
    assert all(0 < len(eh.nome_do_endpoint(n)) <= eh.MAX_NOME for n in eh.LUGARES)


def test_dois_lugares_nao_dividem_o_mesmo_nome() -> None:
    """Nome igual vira UM endpoint só (patch 0186) e a háptica troca de dono."""
    assert len({eh.nome_do_endpoint(n) for n in eh.LUGARES}) == len(eh.LUGARES)


def test_o_que_nao_e_lugar_nao_vira_no_anonimo() -> None:
    """Sem lugar, dois nós disputariam o mesmo endpoint — e ``True`` não é o lugar 1."""
    for fora in (0, 5, -1, True, None, "1", "aa:bb:cc:00:00:d8"):
        assert eh.nome_do_endpoint(fora) == "", fora  # type: ignore[arg-type]


# -- as propriedades -----------------------------------------------------------


def test_as_propriedades_sao_as_que_o_ge_le(ancora: eh.Ancora) -> None:
    props = eh.propriedades_do_endpoint(_LUGAR, ancora)
    assert "device.bus=usb" in props
    assert f"device.vendor.id={eh.VID_SONY}" in props
    assert f"device.product.id={eh.PID_DUALSENSE}" in props
    assert f"sysfs.path={ancora.declarado}" in props


def test_as_propriedades_vao_entre_aspas_duplas(ancora: eh.Ancora) -> None:
    """Sem as aspas o parser corta no primeiro ESPAÇO e só a primeira chega."""
    props = eh.propriedades_do_endpoint(_LUGAR, ancora)
    assert props.startswith('sink_properties="')
    assert props.endswith('"')
    assert " " in props[len('sink_properties="') : -1], "há mais de uma propriedade"


def test_o_no_nao_vira_a_saida_padrao_da_maquina(ancora: eh.Ancora) -> None:
    props = eh.propriedades_do_endpoint(_LUGAR, ancora)
    assert f"priority.session={eh.PRIORIDADE_DA_SESSAO}" in props
    assert eh.PRIORIDADE_DA_SESSAO == 0


def test_o_sysfs_path_declarado_e_o_filho_nao_a_ancora(ancora: eh.Ancora) -> None:
    """O Wine sobe ao PAI do caminho: declarar a âncora nua dá o hub raiz.

    Medido no FICTICIO03 em 18/09/2026 às 03h40 — o jogo gravou
    `ContainerId={00021d6b-0003-0001-…}`, o 1d6b:0002, e nunca casou.
    """
    props = eh.propriedades_do_endpoint(_LUGAR, ancora)
    assert f"sysfs.path={ancora.syspath}\"" not in props
    assert ancora.declarado.startswith(ancora.syspath + "/")


# -- o nó ----------------------------------------------------------------------


def _o_load(chamadas: list[list[str]]) -> list[str]:
    """O `load-module` entre as chamadas — a consulta ao servidor vem antes.

    Desde 18/09/2026 o `iniciar()` pergunta ao servidor quem já está de pé
    (`endpoints_de_pe`) antes de carregar: a idempotência deixou de ser da
    memória do processo, porque o servidor de som sobrevive ao restart do
    daemon e a mesa dela acumulou VINTE E DOIS módulos onde cabiam quatro.
    Estas réguas medem o que o nó VIRA, não em que posição o comando saiu.
    """
    return next(a for a in chamadas if a[:2] == ["pactl", "load-module"])


def test_o_no_sobe_com_quatro_canais_em_float32(ancora: eh.Ancora) -> None:
    correr, chamadas = _runner_que_grava()
    no = eh.EndpointDeHaptica(lugar=_LUGAR, ancora=ancora, runner=correr)
    assert no.iniciar() is True
    argv = _o_load(chamadas)
    assert "channels=4" in argv
    assert "format=float32le" in argv
    assert "rate=48000" in argv
    assert no.module_id == "42"


def test_subir_duas_vezes_nao_publica_dois(ancora: eh.Ancora) -> None:
    correr, chamadas = _runner_que_grava()
    no = eh.EndpointDeHaptica(lugar=_LUGAR, ancora=ancora, runner=correr)
    no.iniciar()
    no.iniciar()
    cargas = [a for a in chamadas if a[:2] == ["pactl", "load-module"]]
    assert len(cargas) == 1


def test_o_no_desce_pelo_id_que_ele_subiu(ancora: eh.Ancora) -> None:
    correr, chamadas = _runner_que_grava()
    no = eh.EndpointDeHaptica(lugar=_LUGAR, ancora=ancora, runner=correr)
    no.iniciar()
    no.parar()
    assert chamadas[-1] == ["pactl", "unload-module", "42"]
    assert no.module_id is None


def test_servidor_que_nao_responde_nao_vira_no_de_mentira(ancora: eh.Ancora) -> None:
    no = eh.EndpointDeHaptica(lugar=_LUGAR, ancora=ancora, runner=lambda _a: None)
    assert no.iniciar() is False
    assert no.module_id is None


def test_o_monitor_e_de_onde_a_ponte_le(ancora: eh.Ancora) -> None:
    no = eh.EndpointDeHaptica(lugar=_LUGAR, ancora=ancora, runner=lambda _a: "1\n")
    assert no.monitor == no.nome + ".monitor"


# -- as âncoras ----------------------------------------------------------------


def test_ancora_precisa_de_interface_para_declarar(sysfs: Path) -> None:
    achadas = {a.syspath.rsplit("/", 1)[-1] for a in eh.ancoras(sysfs)}
    assert "3-4" in achadas
    assert "3-5" not in achadas, "sem interface, o GUID subiria ao hub raiz"


def test_aparelho_com_placa_de_som_nao_e_ancora(sysfs: Path) -> None:
    """O ContainerId dele já é o de um endpoint de verdade."""
    achadas = {a.syspath.rsplit("/", 1)[-1] for a in eh.ancoras(sysfs)}
    assert "3-6" not in achadas


def test_cada_lugar_ganha_uma_ancora_diferente() -> None:
    """Âncoras iguais são ContainerIds iguais: a háptica do 2 iria para o 1."""
    lista = [eh.Ancora(syspath=f"/d/{i}", declarado=f"/d/{i}/i:1.0") for i in range(4)]
    posto = eh.distribuir_ancoras([4, 1, 3, 2], lista)
    assert len(posto) == 4
    assert len({a.syspath for a in posto.values()}) == 4


def test_a_distribuicao_nao_depende_da_ordem_dos_lugares() -> None:
    lista = [eh.Ancora(syspath=f"/d/{i}", declarado=f"/d/{i}/i:1.0") for i in range(4)]
    assert eh.distribuir_ancoras([1, 2], lista) == eh.distribuir_ancoras([2, 1], lista)


def test_mais_lugares_que_ancoras_nao_repete_ancora() -> None:
    """Repetir seria pior que faltar: dois endpoints com o mesmo container.

    E quem fica de fora é o lugar de número MAIOR: o P1 é quem mais joga.
    """
    lista = [eh.Ancora(syspath="/d/0", declarado="/d/0/i:1.0")]
    posto = eh.distribuir_ancoras([2, 1], lista)
    assert list(posto) == [1]
