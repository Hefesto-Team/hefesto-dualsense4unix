"""O quadro e a taxa da háptica, o ritmo do fio e os jogadores da mesa têm um dono só (01/12/2026).

A régua lê a árvore (`src/`) por sintaxe e reprova a constante escrita à mão fora do dono; a
mordida roda sobre uma árvore de mentira em `tmp_path`. Nenhum aparelho, nenhum daemon.
"""
from __future__ import annotations

import ast
import csv
import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
BASE = "src/hefesto_dualsense4unix/"

HAPTICA = BASE + "integrations/haptica_bt.py"
RITMO = BASE + "core/ritmo_do_fio.py"


def _numero(no: ast.AST) -> float | None:
    if isinstance(no, ast.Constant) and isinstance(no.value, int | float):
        return None if isinstance(no.value, bool) else float(no.value)
    return None


def _constante(valor: float):
    return lambda no: _numero(no) == valor


def _razao(numerador: float, denominador: float):
    def casa(no: ast.AST) -> bool:
        return (
            isinstance(no, ast.BinOp)
            and isinstance(no.op, ast.Div)
            and _numero(no.left) == numerador
            and _numero(no.right) == denominador
        )

    return casa


def _inteiro(no: ast.AST) -> int | None:
    valor = _numero(no)
    return int(valor) if valor is not None and valor == int(valor) else None


def _a_mesa_escrita_a_mao(no: ast.AST) -> bool:
    if isinstance(no, ast.Tuple):
        return [_inteiro(e) for e in no.elts] == [1, 2, 3, 4]
    if isinstance(no, ast.Compare):
        return (
            len(no.ops) == 2
            and _inteiro(no.left) == 1
            and _inteiro(no.comparators[1]) == 4
        )
    if isinstance(no, ast.Call):
        return (
            isinstance(no.func, ast.Name)
            and no.func.id == "range"
            and len(no.args) == 1
            and _inteiro(no.args[0]) == 4
        )
    if isinstance(no, ast.Assign | ast.AnnAssign):
        alvos = [no.target] if isinstance(no, ast.AnnAssign) else no.targets
        return any(
            isinstance(a, ast.Name)
            and a.id in {"SLOTS", "INDICES_DE_JOGADOR", "NUMEROS"}
            and _inteiro(no.value) == 4
            for a in alvos
        )
    return False


def _as_vagas_do_gadget_escritas_a_mao(no: ast.AST) -> bool:
    if not isinstance(no, ast.Assign | ast.AnnAssign):
        return False
    alvos = [no.target] if isinstance(no, ast.AnnAssign) else no.targets
    return any(
        isinstance(a, ast.Name) and a.id == "MAX_PADS_USB" and _inteiro(no.value) == 8
        for a in alvos
    )


REGRAS = {
    "taxa-da-haptica": (
        frozenset({HAPTICA, BASE + "integrations/dualsense_bt_audio.py"}),
        _constante(48000),
    ),
    "hz-da-ponte": (frozenset({HAPTICA}), _constante(93.75)),
    "teto-da-vibracao": (
        frozenset({RITMO, BASE + "daemon/subsystems/tato_vivo.py"}),
        _razao(1, 60),
    ),
    "teto-do-gatilho-e-da-haptica": (frozenset({RITMO}), _razao(1, 50)),
    "jogadores-na-mesa": (
        frozenset(
            {
                BASE + "core/jogadores_na_mesa.py",
                BASE + "core/ds_output_report.py",
                BASE + "mods/kit/hefesto_mod.py",
            }
        ),
        _a_mesa_escrita_a_mao,
    ),
    "vagas-do-gadget-usb": (
        frozenset({BASE + "core/jogadores_na_mesa.py"}),
        _as_vagas_do_gadget_escritas_a_mao,
    ),
    "piso-da-volta": (frozenset({RITMO}), lambda no: _constante(0.004)(no) or _razao(1, 250)(no)),
}


def ocorrencias(raiz: Path) -> list[tuple[str, int, str]]:
    achados: list[tuple[str, int, str]] = []
    for arquivo in sorted((raiz / "src").rglob("*.py")):
        relativo = arquivo.relative_to(raiz).as_posix()
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        for no in ast.walk(arvore):
            for regra, (donos, casa) in REGRAS.items():
                if relativo not in donos and casa(no):
                    achados.append((relativo, no.lineno, regra))
    return sorted(achados)


def _arvore(tmp_path: Path, **arquivos: str) -> Path:
    base = tmp_path / "src" / "hefesto_dualsense4unix"
    base.mkdir(parents=True)
    for nome, texto in arquivos.items():
        (base / f"{nome}.py").write_text(texto, encoding="utf-8")
    return tmp_path


def test_a_regua_acha_o_numero_do_fio_escrito_fora_do_dono(tmp_path: Path) -> None:
    raiz = _arvore(
        tmp_path,
        modulo=(
            "TAXA = 48_000\nHZ = 93.75\nOK = 4800\nA = 1.0 / 60.0\nB = 1.0 / 50.0\n"
            "C = 0.004\nD = 1.0 / 250.0\nE = 1.0 / 30.0\n"
            "SLOTS = 4\nX = (1, 2, 3, 4)\nOK = 1 <= n <= 5\nY = range(4)\n"
            "Z = 1 <= n <= 4\nMAX_PADS_USB = 8\n"
        ),
    )

    assert [(linha, regra) for _, linha, regra in ocorrencias(raiz)] == [
        (1, "taxa-da-haptica"),
        (2, "hz-da-ponte"),
        (4, "teto-da-vibracao"),
        (5, "teto-do-gatilho-e-da-haptica"),
        (6, "piso-da-volta"),
        (7, "piso-da-volta"),
        (9, "jogadores-na-mesa"),
        (10, "jogadores-na-mesa"),
        (12, "jogadores-na-mesa"),
        (13, "jogadores-na-mesa"),
        (14, "vagas-do-gadget-usb"),
    ]


def test_a_arvore_nao_escreve_os_numeros_do_fio_fora_do_dono() -> None:
    assert ocorrencias(RAIZ) == []


def test_o_hz_da_ponte_deriva_do_quadro_e_da_taxa_do_dono() -> None:
    from hefesto_dualsense4unix.integrations import haptica_bt, radio_da_mesa

    assert haptica_bt.HZ_DA_PONTE == haptica_bt.TAXA_DE_ENTRADA / haptica_bt.QUADROS_POR_BLOCO
    assert radio_da_mesa.HZ_DA_PONTE is haptica_bt.HZ_DA_PONTE
    assert haptica_bt.HZ_DA_PONTE == 93.75


def test_o_quadro_e_a_taxa_chegam_ao_alto_falante_e_ao_tato_vivo_pelo_dono() -> None:
    from hefesto_dualsense4unix.daemon.subsystems import tato_vivo
    from hefesto_dualsense4unix.integrations import (
        alto_falante_bt,
        endpoint_de_haptica,
        haptica_bt,
        transiente_do_jogo,
    )
    from hefesto_dualsense4unix.profiles import formas_de_haptica

    taxa = haptica_bt.TAXA_DE_ENTRADA
    assert alto_falante_bt.QUADROS_POR_BLOCO_HAPTICO == haptica_bt.QUADROS_POR_BLOCO
    assert alto_falante_bt.AMOSTRAS_POR_QUADRO is haptica_bt.QUADROS_DA_FRENTE_NO_SOM
    assert haptica_bt.QUADROS_POR_BLOCO / taxa == alto_falante_bt.INTERVALO_DE_ENVIO_035
    assert taxa == alto_falante_bt.TAXA_DA_CAIXA_NO_CABO
    assert taxa == transiente_do_jogo.TAXA
    assert taxa == endpoint_de_haptica.TAXA_DO_ENDPOINT
    assert taxa == tato_vivo.TAXA_DE_FORA
    assert taxa == formas_de_haptica.TAXA


def test_o_ritmo_do_fio_chega_a_cada_modulo_pelo_dono() -> None:
    from hefesto_dualsense4unix.core import ritmo_do_fio
    from hefesto_dualsense4unix.core.backend_pydualsense import PISO_DE_ESCRITA_DO_CABO_SEC
    from hefesto_dualsense4unix.daemon import lifecycle, servidor_dsu
    from hefesto_dualsense4unix.daemon.subsystems import gatilho_do_jogo, vibracao_do_jogo
    from hefesto_dualsense4unix.integrations import envelope_da_haptica, uhid_gamepad

    assert ritmo_do_fio.TETO_DA_VIBRACAO_S == 1.0 / 60.0
    assert ritmo_do_fio.TETO_DO_GATILHO_E_DA_HAPTICA_S == 1.0 / 50.0
    assert ritmo_do_fio.PISO_DA_VOLTA_S == 0.004
    assert vibracao_do_jogo.INTERVALO_MINIMO_S == ritmo_do_fio.TETO_DA_VIBRACAO_S
    assert gatilho_do_jogo.INTERVALO_MINIMO_S == ritmo_do_fio.TETO_DO_GATILHO_E_DA_HAPTICA_S
    assert envelope_da_haptica.INTERVALO_MINIMO_S == ritmo_do_fio.TETO_DO_GATILHO_E_DA_HAPTICA_S
    assert servidor_dsu.INTERVALO_MINIMO_S == ritmo_do_fio.PISO_DA_VOLTA_S
    assert lifecycle.INTERVALO_MINIMO_DA_VOLTA_S == ritmo_do_fio.PISO_DA_VOLTA_S
    assert PISO_DE_ESCRITA_DO_CABO_SEC == ritmo_do_fio.PISO_DA_VOLTA_S
    assert uhid_gamepad._REPLICA_MIN_INTERVAL_S == ritmo_do_fio.PISO_DA_VOLTA_S


def test_a_mesa_chega_a_cada_modulo_pelo_dono() -> None:
    from hefesto_dualsense4unix.core import jogadores_na_mesa, protocolo_dsu
    from hefesto_dualsense4unix.daemon import udp_server
    from hefesto_dualsense4unix.daemon.subsystems import dsu
    from hefesto_dualsense4unix.integrations import pad_usb
    from hefesto_dualsense4unix.interface.pacotes import a04_iluminacao
    from hefesto_dualsense4unix.profiles import estilos_de_jogo, schema

    mesa = jogadores_na_mesa.JOGADORES_NA_MESA
    assert mesa == 4
    assert jogadores_na_mesa.NUMEROS_DOS_JOGADORES == (1, 2, 3, 4)
    assert protocolo_dsu.SLOTS == dsu.SLOTS == mesa
    assert list(udp_server.INDICES_DE_JOGADOR) == list(range(mesa))
    assert a04_iluminacao.NUMEROS == jogadores_na_mesa.NUMEROS_DOS_JOGADORES
    assert schema.DIGITOS_DOS_JOGADORES == "1234"
    assert schema.jogador_da_chave(schema.chave_do_jogador(mesa)) == mesa
    assert schema.jogador_da_chave(schema.chave_do_jogador(mesa + 1)) is None
    pinta = next(e for e in estilos_de_jogo.ESTILOS if e.chave not in estilos_de_jogo.SEM_COR)
    assert len(estilos_de_jogo.as_quatro(pinta)) == mesa
    with pytest.raises(ValueError, match=f"1..{mesa}"):
        estilos_de_jogo.cor_da_unidade(pinta, mesa + 1)
    assert pad_usb.MAX_PADS_USB == jogadores_na_mesa.VAGAS_DO_GADGET_USB == 8
    assert mesa < jogadores_na_mesa.VAGAS_DO_GADGET_USB


def test_o_piso_de_4_ms_e_o_periodo_do_cabo_de_250_hz() -> None:
    from hefesto_dualsense4unix.core import physical_report_reader, ritmo_do_fio

    assert ritmo_do_fio.PISO_DA_VOLTA_S == 1.0 / physical_report_reader.HZ_DO_CABO


@pytest.mark.parametrize("regra", sorted(REGRAS))
def test_cada_regra_tem_ao_menos_o_dono_que_existe(regra: str) -> None:
    donos, _ = REGRAS[regra]
    for dono in donos:
        assert (RAIZ / dono).is_file(), dono


AMOSTRAS = {
    "fio.identidade_numerica_da_sony": "DUALSENSE_VENDOR = 0x054C",
    "fio.identidade_em_texto_da_sony": 'ROUPA_DO_EDGE = "0df2"',
    "fio.par_do_xbox_e_do_nintendo": '    "xbox": (0x045E, 0x028E),',
    "fio.identidade_do_pad_nosso": '_VPAD_MAC_PREFIX = "02fe"',
    "fio.reports_de_saida": "AUDIO_OUTPUT_REPORT_LEN = 142",
    "fio.reports_de_entrada_e_features": "INPUT_REPORT_BT_SIZE = 78",
    "fio.taxa_da_haptica": "TAXA = 48_000",
    "fio.hz_da_ponte": "HZ_DA_PONTE = 93.75",
    "fio.teto_da_vibracao_e_do_gatilho": "INTERVALO_MINIMO_S = 1.0 / 60.0",
    "fio.piso_da_volta": "INTERVALO_MINIMO_DA_VOLTA_S = 0.004",
    "fio.quadro_do_som": "AMOSTRAS_POR_QUADRO = 480",
    "mesa.jogadores": "SLOTS: Final = 4",
    "mesa.vagas_do_gadget_usb": "MAX_PADS_USB = 8",
}


def _linhas_do_registro() -> list[dict[str, str]]:
    with (RAIZ / "docs" / "data" / "donos.csv").open(encoding="utf-8", newline="") as arq:
        leitor = csv.DictReader(arq)
        assert leitor.fieldnames == ["conceito", "dono", "padrao_de_copia"]
        prefixos = ("fio.", "mesa.")
        return [registro for registro in leitor if registro["conceito"].startswith(prefixos)]


def test_o_registro_tem_uma_linha_por_conceito_do_fio_e_da_mesa() -> None:
    conceitos = [registro["conceito"] for registro in _linhas_do_registro()]
    assert sorted(conceitos) == sorted(AMOSTRAS)
    assert len(set(conceitos)) == len(conceitos)


@pytest.mark.parametrize("conceito", sorted(AMOSTRAS))
def test_o_dono_do_registro_existe_e_define_o_simbolo(conceito: str) -> None:
    linha = next(registro for registro in _linhas_do_registro() if registro["conceito"] == conceito)
    caminho, simbolo = linha["dono"].split(":")
    texto = (RAIZ / caminho).read_text(encoding="utf-8")
    assert re.search(rf"^{re.escape(simbolo)}\b", texto, re.MULTILINE), linha["dono"]


@pytest.mark.parametrize("conceito", sorted(AMOSTRAS))
def test_o_padrao_de_copia_morde_a_copia_e_a_arvore_nao_tem_nenhuma(conceito: str) -> None:
    linha = next(registro for registro in _linhas_do_registro() if registro["conceito"] == conceito)
    padrao = re.compile(linha["padrao_de_copia"])
    assert padrao.search(AMOSTRAS[conceito]), "o padrão não pega a cópia que ele existe para pegar"
    dono = linha["dono"].split(":")[0]
    fora = [
        f"{arquivo.relative_to(RAIZ).as_posix()}:{numero}"
        for arquivo in sorted((RAIZ / "src").rglob("*.py"))
        if arquivo.relative_to(RAIZ).as_posix() != dono
        for numero, texto in enumerate(arquivo.read_text(encoding="utf-8").splitlines(), 1)
        if padrao.search(texto)
    ]
    assert fora == [], fora
