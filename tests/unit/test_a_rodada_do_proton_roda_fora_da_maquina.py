"""A rodada do Proton roda fora da máquina de quem joga: a matriz, o runtime e a perna não medida.

A-RODADA-DO-PROTON-RODA-FORA-DA-MAQUINA-DE-QUEM-JOGA-01. A rodada roda a matriz com um ensaio de
mentira, escreve a linha do recibo com o buildid do runtime e julga as três provas; a perna que
o runner não sustenta sai «não medida». Nada aqui roda Proton, Steam ou rede.

AS MORDIDAS: o endpoint sem os canais 3-4, o vpad sem o report 0x02 e a fonte calada reprovam
`test_cada_prova_estragada_reprova_a_rodada`; tirar o `sustenta` da `rodada` (montar toda perna)
reprova `test_a_perna_nao_medida_nunca_vira_passou`; tirar a coluna `runtime` da
`linha_do_recibo` reprova `test_a_linha_leva_o_runtime_da_rodada`. Na montagem vestida do
`EnsaioDaVm`: o endpoint sem os canais 3-4, o plástico sem o report 0x02 e a fonte calada reprovam
`test_a_montagem_estragada_reprova_pela_medida_e_nunca_passa` e
`test_a_peca_que_nao_sobe_aborta_a_rodada_dizendo_qual_foi`.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

from hefesto_dualsense4unix.integrations import qualificar_proton as qp

RAIZ = Path(__file__).resolve().parents[2]
ENSAIOS = RAIZ / "scripts" / "ensaios"
FLUXO = RAIZ / ".github" / "workflows" / "rodada-do-proton.yml"

SONDA_QUE_PASSA = "\n".join([
    '{"prova":"contagem","hid_sony":1,"vagas_xinput":1,"ordem_xinput":"0",'
    '"ks_por_container":{"c1":1}}',
    '{"prova":"haptica","achou":true,"canais":4,"tocou":true}',
    '{"prova":"gatilho","escreveu":true,"bytes":"0204"}',
    '{"prova":"microfone","achou":true,"fracao_no_tom":0.9}',
    '{"prova":"fim","container_sony":"c1"}',
])


def _carregar(nome: str) -> ModuleType:
    if str(ENSAIOS) not in sys.path:
        sys.path.insert(0, str(ENSAIOS))
    spec = importlib.util.spec_from_file_location(nome, ENSAIOS / f"{nome}.py")
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[nome] = modulo
    spec.loader.exec_module(modulo)
    return modulo


@pytest.fixture()
def r() -> ModuleType:
    return _carregar("a_rodada_do_proton_candidato")


class _Ensaio:
    def __init__(self, r: ModuleType, *, eco: float = 0.9, bytes_no_uhid: str = "0204",
                 tom: bool = True, fora: frozenset[str] = frozenset()) -> None:
        self.r = r
        self.lado = r.MedidaDoOutroLado(eco, bytes_no_uhid, tom)
        self.fora = fora
        self.montados: list[str] = []

    def sustenta(self, caso: Any) -> str | None:
        return "sem o cabo no runner" if caso.transporte in self.fora else None

    def montar(self, caso: Any) -> dict[str, str]:
        self.montados.append(caso.nome())
        return {}

    def medir(self) -> Any:
        return self.lado

    def desmontar(self) -> None:
        return None


def _so_dualsense(r: ModuleType) -> list[Any]:
    return [c for c in r.matriz() if c.mascara == "dualsense" and c.vpads == 1]


def test_a_matriz_inteira_com_tudo_de_pe_passa(
    r: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(r, "rodar_a_sonda", lambda *_a, **_k: SONDA_QUE_PASSA)
    ensaio = _Ensaio(r)
    resultado = r.rodada(Path("/nada"), Path("/nada"), ensaio, _so_dualsense(r))
    assert resultado.estado() == qp.VEREDITO_PASSOU
    assert len(ensaio.montados) == len(_so_dualsense(r))
    caso_b = next(iter(resultado.relato.values()))
    assert caso_b["b_so_xinput_ve_o_controle"] is True
    assert str(caso_b["a_le_o_nativo"]).startswith("não medido")


@pytest.mark.parametrize(
    ("estrago", "prova"),
    [
        ({"eco": 0.1}, "canais 3-4"),
        ({"bytes_no_uhid": "0205"}, "chegou diferente"),
        ({"tom": False}, "microfone"),
    ],
)
def test_cada_prova_estragada_reprova_a_rodada(
    r: ModuleType, monkeypatch: pytest.MonkeyPatch, estrago: dict[str, Any], prova: str
) -> None:
    monkeypatch.setattr(r, "rodar_a_sonda", lambda *_a, **_k: SONDA_QUE_PASSA)
    resultado = r.rodada(Path("/nada"), Path("/nada"), _Ensaio(r, **estrago), _so_dualsense(r))
    assert resultado.estado() != qp.VEREDITO_PASSOU
    assert prova in resultado.estado(), resultado.estado()


def test_a_perna_nao_medida_nunca_vira_passou(
    r: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D-0811-A-RODADA-DO-PROTON-RODA-NO-RUNNER-DO-GITHUB."""
    monkeypatch.setattr(r, "rodar_a_sonda", lambda *_a, **_k: SONDA_QUE_PASSA)
    ensaio = _Ensaio(r, fora=frozenset({"cabo"}))
    resultado = r.rodada(Path("/nada"), Path("/nada"), ensaio, _so_dualsense(r))
    assert not any("cabo" in nome for nome in ensaio.montados)
    estado = resultado.estado()
    assert estado.startswith(qp.RODADA_NAO_MEDIDA) and "sem o cabo no runner" in estado
    linha = qp.linha_do_recibo(qp.Ficha(versao="GE-Proton11-12-x86_64"), "a" * 64, estado,
                               "2026-11-08", "26116036")
    (lida,) = qp.ler_recibo(",".join(qp.CAMPOS_DO_RECIBO) + "\n" + linha)
    assert lida["veredito"] == qp.RODADA_NAO_MEDIDA
    pino = {"name": "GE-Proton11-12-x86_64", "sha256": "a" * 64}
    assert qp.o_pino_sem_recibo(pino, [lida]) != []


def test_a_linha_leva_o_runtime_da_rodada() -> None:
    """D-0811-A-RODADA-DO-PROTON-RODA-NO-RUNNER-DO-GITHUB."""
    linha = qp.linha_do_recibo(qp.Ficha(versao="GE-Proton11-12-x86_64"), "a" * 64,
                               qp.VEREDITO_PASSOU, "2026-11-08", "26116036")
    (lida,) = qp.ler_recibo(",".join(qp.CAMPOS_DO_RECIBO) + "\n" + linha)
    assert lida["runtime"] == "26116036" and lida["veredito"] == qp.VEREDITO_PASSOU
    pino = {"name": "GE-Proton11-12-x86_64", "sha256": "a" * 64}
    assert qp.o_pino_sem_recibo(pino, [lida]) == []


def test_o_recibo_velho_sem_a_coluna_ainda_se_le() -> None:
    velho = (
        "versão,sha256,ficha,rodada,veredito,prova,data\n"
        "GE-Proton11-7,b,passou,herdada,passou,,d\n"
    )
    (lida,) = qp.ler_recibo(velho)
    assert lida["runtime"] == ""


def test_o_recibo_do_repositorio_tem_a_coluna_runtime() -> None:
    texto = (RAIZ / qp.CAMINHO_DO_RECIBO).read_text(encoding="utf-8")
    cabecalho = next(linha for linha in texto.splitlines() if not linha.startswith("#"))
    assert tuple(cabecalho.split(",")) == qp.CAMPOS_DO_RECIBO


def test_o_buildid_do_runtime_sai_do_versions_da_imagem(r: ModuleType, tmp_path: Path) -> None:
    (tmp_path / "VERSIONS.txt").write_text(
        "#Name\tVersion\t\tRuntime\tRuntime_Version\tComment\n"
        "depot\t4.0.20261021.265997\t\t\t# Overall version number\n"
        "pressure-vessel\t0.20261021.0\t\t\t\n",
        encoding="utf-8",
    )
    assert r.buildid_do_runtime(tmp_path) == "4.0.20261021.265997"
    assert r.buildid_do_runtime(tmp_path / "outra") == ""
    assert r.buildid_do_runtime(None) == ""
    assert not hasattr(r, "APPID_DO_RUNTIME"), "o runtime não se pede mais ao steamcmd"


def _rodar_o_main(
    r: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *extra: str
) -> tuple[str, dict[str, Any]]:
    pino = (RAIZ / "assets" / "sonda-proton" / "pino.txt").read_text(encoding="utf-8")
    sha = next(x.split("=", 1)[1] for x in pino.splitlines() if x.startswith("sha256="))
    monkeypatch.setattr(r, "na_vm_ou_no_ci", lambda *_a, **_k: True)
    monkeypatch.setattr(r, "sha256", lambda _c: sha)
    monkeypatch.setattr(qp, "ficha", lambda *_a, **_k: qp.Ficha(versao="GE-Proton11-12-x86_64"))
    monkeypatch.setattr(r, "rodada", lambda *_a, **_k: r.Resultado([], {}, {}, 0))
    slr = tmp_path / "slr"
    slr.mkdir()
    (slr / "VERSIONS.txt").write_text("depot\t4.0.20261021.265997\t\t\t#\n", encoding="utf-8")
    saida, relato = tmp_path / "linha.csv", tmp_path / "relato.json"
    argv = [str(tmp_path), "--sonda", str(tmp_path / "s.exe"), "--tarball-sha256", "a" * 64,
            "--runtime", str(slr), "--saida", str(saida), "--relato", str(relato), *extra]
    assert r.main(argv) == 0
    return saida.read_text(encoding="utf-8"), json.loads(relato.read_text(encoding="utf-8"))


def test_o_recibo_leva_o_buildid_da_imagem_e_o_relato_o_digest(
    r: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """D-2911-O-RUNTIME-DA-RODADA-VEM-DA-IMAGEM-PUBLICA."""
    linha, relato = _rodar_o_main(r, monkeypatch, tmp_path, "--runtime-digest", "d" * 64)
    (lida,) = qp.ler_recibo(",".join(qp.CAMPOS_DO_RECIBO) + "\n" + linha)
    assert lida["runtime"] == "4.0.20261021.265997" and lida["veredito"] == qp.VEREDITO_PASSOU
    assert relato["runtime"] == {"buildid": "4.0.20261021.265997", "sha256": "d" * 64}


def test_o_buildid_lido_do_os_release_da_imagem_vence_o_versions(
    r: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    linha, relato = _rodar_o_main(r, monkeypatch, tmp_path, "--runtime-buildid", "4.0.20261110.1")
    assert linha.strip().endswith(",4.0.20261110.1")
    assert relato["runtime"]["buildid"] == "4.0.20261110.1"


def test_o_runtime_entra_no_comando_da_sonda(r: ModuleType) -> None:
    sem = r.comando_da_sonda(Path("/ge"), Path("/s.exe"), None)
    com = r.comando_da_sonda(Path("/ge"), Path("/s.exe"), Path("/slr"))
    assert sem == ["/ge/proton", "run", "/s.exe"]
    assert com[0] == "/slr/_v2-entry-point" and com[-3:] == ["/ge/proton", "waitforexitandrun",
                                                            "/s.exe"]


def test_o_sonda_exe_fora_do_pino_e_recusado(
    r: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(r, "na_vm_ou_no_ci", lambda *_a, **_k: True)
    sonda = tmp_path / "sonda.exe"
    sonda.write_bytes(b"MZ outro")
    argv = [str(tmp_path), "--sonda", str(sonda), "--tarball-sha256", "a" * 64]
    assert r.main(argv) == r.RC_SONDA_SEM_PINO


def test_o_ensaio_do_runner_diz_a_peca_que_falta(tmp_path: Path) -> None:
    _carregar("a_rodada_do_proton_candidato")
    ensaio_da_vm = _carregar("ensaio_da_vm")
    r = sys.modules["a_rodada_do_proton_candidato"]
    radio, cabo = r.Caso(1, "radio", "dualsense", False), r.Caso(1, "cabo", "dualsense", False)

    sem_medida = ensaio_da_vm.EnsaioDaVm(None, rodar=lambda _a: 0)
    assert "não foi medido" in str(sem_medida.sustenta(radio))

    medida = tmp_path / "sonda.txt"
    medida.write_text("casa_radio=no_runner\ncasa_cabo=so_da_mao\n", encoding="utf-8")
    sem_som = ensaio_da_vm.EnsaioDaVm(medida, rodar=lambda _a: 1)
    assert "servidor de som" in str(sem_som.sustenta(radio))
    com_som = ensaio_da_vm.EnsaioDaVm(medida, rodar=lambda _a: 0)
    assert "casa_cabo=so_da_mao" in str(com_som.sustenta(cabo))
    assert com_som.sustenta(radio) is None
    sem_parec = ensaio_da_vm.EnsaioDaVm(
        medida, rodar=lambda argv: 1 if argv[:2] == ("which", "parec") else 0)
    assert "sem parec" in str(sem_parec.sustenta(radio))


def test_o_fluxo_so_roda_a_mao_e_leva_o_runtime_ao_recibo() -> None:
    fluxo = yaml.safe_load(FLUXO.read_text(encoding="utf-8"))
    gatilhos = fluxo.get("on", fluxo.get(True))
    assert set(gatilhos) == {"workflow_dispatch"}
    (job,) = fluxo["jobs"].values()
    assert job["timeout-minutes"] <= 120
    texto = FLUXO.read_text(encoding="utf-8")
    assert "s/^compilar=//p' pino.txt" in texto
    assert "--runtime slr" in texto and "--runtime-buildid" in texto and "--runtime-digest" in texto
    assert texto.index("80-prazo") < texto.index("apt-get")


def test_o_fluxo_traz_o_runtime_da_imagem_publica_e_nao_depende_do_steamcmd() -> None:
    """D-2911-O-RUNTIME-DA-RODADA-VEM-DA-IMAGEM-PUBLICA: o `steamcmd` anônimo não baixa o appid
    4183110 («Missing configuration»); o runtime vem da imagem pública, conferido pelo SHA256SUMS,
    e a rodada sem ele reprova em vez de rodar o Proton fora do container."""
    texto = FLUXO.read_text(encoding="utf-8")
    codigo = "\n".join(x for x in texto.splitlines() if not x.lstrip().startswith("#"))
    for proibido in ("steamcmd", "SLR_APPID", "app_update", "appmanifest_", "lib32gcc"):
        assert proibido not in codigo, proibido
    assert "repo.steampowered.com/steamrt4/images/" in codigo
    assert "SteamLinuxRuntime_4.tar.xz" in codigo and "SHA256SUMS" in codigo
    assert "/usr/lib/os-release" in codigo and "BUILD_ID" in codigo
    assert "slr_digest=" in codigo and "slr_buildid=" in codigo
    fluxo = yaml.safe_load(texto)
    (job,) = fluxo["jobs"].values()
    (passo,) = [p for p in job["steps"] if "SteamLinuxRuntime_4.tar.xz" in str(p.get("run", ""))]
    assert passo["continue-on-error"] == "${{ inputs.passo == 'medir' }}"
    matriz = next(p for p in job["steps"] if p.get("name") == "A matriz da rodada")
    assert "slr/_v2-entry-point ] ||" in matriz["run"] and "exit 1" in matriz["run"]


def test_a_sonda_so_usa_a_chave_que_o_mingw_do_runner_declara() -> None:
    """D-0811-A-RODADA-DO-PROTON-RODA-NO-RUNNER-DO-GITHUB: o mingw do ubuntu-24.04 não declara
    ``PKEY_Device_ContainerId`` (a rodada de 09/11 parou na compilação); a chave é a mesma da
    ``DEVPKEY_Device_ContainerId``, que ele declara."""
    fonte = (RAIZ / "assets" / "sonda-proton" / "sonda.c").read_text(encoding="utf-8")
    assert "PKEY_Device_ContainerId" not in fonte.replace("DEVPKEY_Device_ContainerId", "")



def test_a_linha_do_pino_liga_os_guids_do_ks_que_a_sonda_usa() -> None:
    """D-0811-A-RODADA-DO-PROTON-RODA-NO-RUNNER-DO-GITHUB: no mingw o ``KSCATEGORY_*`` é um
    símbolo da ``libksguid``; sem a biblioteca na linha do pino, a rodada de 11/11 parou
    no ``ld``."""
    fonte = (RAIZ / "assets" / "sonda-proton" / "sonda.c").read_text(encoding="utf-8")
    pino = (RAIZ / "assets" / "sonda-proton" / "pino.txt").read_text(encoding="utf-8")
    (linha,) = [x for x in pino.splitlines() if x.startswith("compilar=")]
    assert "KSCATEGORY_" not in fonte or "-lksguid" in linha.split()

def test_o_resumo_da_rodada_nao_quebra_pelo_arquivo_que_falta() -> None:
    """D-0811-A-RODADA-DO-PROTON-RODA-NO-RUNNER-DO-GITHUB: o resumo roda sempre e com ``-e``;
    leitura de arquivo que o passo anterior não deixou não derruba o job."""
    fluxo = yaml.safe_load((RAIZ / ".github" / "workflows" / "rodada-do-proton.yml")
                           .read_text(encoding="utf-8"))
    passo = next(p for p in fluxo["jobs"]["rodada"]["steps"] if p.get("name") == "O resumo")
    leituras = [linha.strip() for linha in passo["run"].splitlines()
                if linha.strip().startswith(("cat ", "grep "))]
    assert leituras and all(linha.endswith("|| true") for linha in leituras)


class _Runner:
    """O runner de mentira da montagem: registra o que subiu e deixa os arquivos da peça real."""

    def __init__(self, *, eco: bytes, output: str = "", sink: str = "hefesto-haptica\t4ch",
                 tom: str = "27", gamepad_rc: int = 0, daemon_de_pe: bool = True,
                 plastico: str = "") -> None:
        self.eco, self.output, self.sink = eco, output, sink
        self.tom, self.gamepad_rc = tom, gamepad_rc
        self.daemon_de_pe, self.plastico = daemon_de_pe, plastico
        self.lancados: list[list[str]] = []
        self.terminados: list[str] = []
        self.rodados: list[tuple[str, ...]] = []

    def rodar(self, argv: Any) -> int:
        argv = tuple(argv)
        self.rodados.append(argv)
        if argv[1:2] == ("status",):
            return 0
        if argv[1:2] == ("gamepad",) and not self.daemon_de_pe:
            return 3
        if argv[1:3] == ("gamepad", "on"):
            return self.gamepad_rc
        return 0

    def perguntar(self, argv: Any) -> str:
        argv = tuple(argv)
        if argv[:4] == ("pactl", "list", "short", "sinks"):
            nome, canais = self.sink.split("\t")
            return f"51\t{nome}\tPipeWire\ts16le {canais} 48000Hz\tRUNNING\n"
        if argv[:2] == ("pactl", "load-module"):
            return self.tom
        return ""

    def lancar(self, argv: Any, saida: Path | None) -> Any:
        argv = list(argv)
        self.lancados.append(argv)
        if "--saida" in argv:
            subiu = ("abriu_uhid=sim\nregistrou=sim\n" if "radio" in argv else
                     "abriu_hidg=sim\nfeature_0x05=entregue\nfeature_0x09=entregue\n"
                     "feature_0x20=entregue\n")
            Path(argv[argv.index("--saida") + 1]).write_text(
                self.plastico or subiu, encoding="utf-8")
        if "--gravar-output" in argv and self.output:
            Path(argv[argv.index("--gravar-output") + 1]).write_text(self.output, encoding="utf-8")
        if argv[0] == "parec" and saida is not None:
            saida.write_bytes(self.eco)
        nome = argv[0] if argv[0] != "sudo" else "plastico"
        terminados = self.terminados

        class _Lancado:
            def terminate(self) -> None:
                terminados.append(nome)

            def wait(self, timeout: float | None = None) -> int:
                return 0

        return _Lancado()


def _pcm(canais_com_tom: tuple[int, ...]) -> bytes:
    quadro = [8000 if c in canais_com_tom else 0 for c in range(4)]
    return b"".join(int(v).to_bytes(2, "little", signed=True) for v in quadro * 400)


def _vestido(tmp_path: Path, runner: _Runner) -> Any:
    ensaio_da_vm = _carregar("ensaio_da_vm")
    medida = tmp_path / "sonda.txt"
    medida.write_text("casa_radio=no_runner\ncasa_cabo=no_runner\n", encoding="utf-8")
    return ensaio_da_vm.EnsaioDaVm(
        medida, rodar=runner.rodar, lancar=runner.lancar, perguntar=runner.perguntar,
        pasta=tmp_path / "ensaio", dormir=lambda _s: None, trava_s=1.0)


_OUTPUT_DO_GATILHO = "0204"


def _rodar_a_perna(r: ModuleType, monkeypatch: pytest.MonkeyPatch, ensaio: Any, caso: Any) -> Any:
    monkeypatch.setattr(r, "rodar_a_sonda", lambda *_a, **_k: SONDA_QUE_PASSA)
    return r.rodada(Path("/nada"), Path("/nada"), ensaio, [caso])


def test_a_montagem_vestida_devolve_a_medida_e_a_rodada_julga(
    r: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """D-0811-A-RODADA-DO-PROTON-RODA-NO-RUNNER-DO-GITHUB: a perna que o runner sustenta passa
    pelas três provas com o que a montagem mediu do outro lado."""
    runner = _Runner(eco=_pcm((2, 3)), output=_OUTPUT_DO_GATILHO + "\n")
    ensaio = _vestido(tmp_path, runner)
    caso = r.Caso(1, "radio", "dualsense", False)
    resultado = _rodar_a_perna(r, monkeypatch, ensaio, caso)
    assert resultado.estado() == qp.VEREDITO_PASSOU, resultado.estado()
    assert not resultado.nao_medidas
    assert ("hefesto-dualsense4unix", "gamepad", "on", "--flavor", "dualsense") in runner.rodados
    assert ("pactl", "set-default-source", "hefesto_rodada_tom") in runner.rodados
    assert any(argv[0] == "parec" and "hefesto-haptica.monitor" in argv for argv in runner.lancados)
    assert "plastico" in runner.terminados and ("pactl", "unload-module", "27") in runner.rodados


@pytest.mark.parametrize(
    ("estrago", "prova"),
    [
        ({"eco": _pcm((0, 1))}, "canais 3-4"),
        ({"eco": b""}, "canais 3-4"),
        ({"output": ""}, "chegou diferente"),
        ({"output": "0205\n"}, "chegou diferente"),
    ],
)
def test_a_montagem_estragada_reprova_pela_medida_e_nunca_passa(
    r: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    estrago: dict[str, Any], prova: str,
) -> None:
    """D-0811-A-RODADA-DO-PROTON-RODA-NO-RUNNER-DO-GITHUB. Mordidas: o endpoint sem os canais
    3-4, o plástico que não recebeu o report e o que recebeu outro."""
    base: dict[str, Any] = {"eco": _pcm((2, 3)), "output": _OUTPUT_DO_GATILHO + "\n"}
    runner = _Runner(**{**base, **estrago})
    resultado = _rodar_a_perna(r, monkeypatch, _vestido(tmp_path, runner),
                               r.Caso(1, "radio", "dualsense", False))
    assert resultado.estado() != qp.VEREDITO_PASSOU
    assert prova in resultado.estado(), resultado.estado()


@pytest.mark.parametrize(
    ("estrago", "peca"),
    [
        ({"tom": ""}, "fonte do microfone com o tom"),
        ({"sink": "hefesto-haptica\t2ch"}, "endpoint de háptica"),
        ({"gamepad_rc": 1}, "vpad na máscara"),
    ],
)
def test_a_peca_que_nao_sobe_aborta_a_rodada_dizendo_qual_foi(
    r: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    estrago: dict[str, Any], peca: str,
) -> None:
    """A fonte calada, o endpoint sem os quatro canais e o vpad que não sobe nunca viram
    «passou»: a rodada para dizendo qual peça faltou, e o ensaio se desfaz."""
    runner = _Runner(eco=_pcm((2, 3)), output=_OUTPUT_DO_GATILHO + "\n", **estrago)
    ensaio = _vestido(tmp_path, runner)
    with pytest.raises(RuntimeError, match=peca):
        _rodar_a_perna(r, monkeypatch, ensaio, r.Caso(1, "radio", "dualsense", False))
    assert "plastico" in runner.terminados


def test_cada_vpad_ganha_o_plastico_dele_no_transporte_do_caso(
    r: ModuleType, tmp_path: Path
) -> None:
    runner = _Runner(eco=_pcm((2, 3)), output=_OUTPUT_DO_GATILHO + "\n")
    ensaio = _vestido(tmp_path, runner)
    ensaio.montar(r.Caso(4, "radio", "xbox", True))
    radios = [a for a in runner.lancados if "radio" in a]
    assert [a[a.index("--mac") + 1] for a in radios] == [
        "aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02", "aa:bb:cc:00:00:03", "aa:bb:cc:00:00:04"]
    assert ("hefesto-dualsense4unix", "gamepad", "on", "--flavor", "xbox") in runner.rodados
    ensaio.desmontar()
    assert runner.terminados.count("plastico") == 4

    (tmp_path / "cabo").mkdir()
    cabos = _Runner(eco=b"")
    por_cabo = _vestido(tmp_path / "cabo", cabos)
    por_cabo.montar(r.Caso(2, "cabo", "dualsense", False))
    hidgs = [a[a.index("--hidg") + 1] for a in cabos.lancados if "cabo-features" in a]
    assert hidgs == ["/dev/hidg0", "/dev/hidg1"]


def test_o_eco_so_conta_a_energia_dos_canais_3_e_4() -> None:
    ensaio_da_vm = _carregar("ensaio_da_vm")
    assert ensaio_da_vm.eco_nos_canais_3_4(_pcm((2, 3))) == pytest.approx(1.0)
    assert ensaio_da_vm.eco_nos_canais_3_4(_pcm((0, 1))) == 0.0
    assert ensaio_da_vm.eco_nos_canais_3_4(_pcm((0, 1, 2, 3))) == pytest.approx(0.5)
    assert ensaio_da_vm.eco_nos_canais_3_4(b"") == 0.0
    assert ensaio_da_vm.o_report_0x02("31aa\n" + _OUTPUT_DO_GATILHO + "\n05bb\n") == (
        _OUTPUT_DO_GATILHO)
    assert ensaio_da_vm.o_report_0x02("31aa\n") == ""


def test_o_plastico_grava_o_output_que_chega_ao_uhid(tmp_path: Path) -> None:
    """D-0811-A-RODADA-DO-PROTON-RODA-NO-RUNNER-DO-GITHUB: o plástico que grava o report 0x02.
    Mordida: tirar o ramo do ``UHID_OUTPUT`` do ``_servir`` deixa o arquivo sem a linha."""
    import os
    import struct
    import time

    spec = importlib.util.spec_from_file_location(
        "sonda_plastico_da_rodada", RAIZ / "scripts" / "banco_de_prova" / "sonda_plastico.py")
    assert spec and spec.loader
    plastico = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(plastico)
    report = bytes.fromhex(_OUTPUT_DO_GATILHO)
    evento = (struct.pack("<I", plastico.UHID_OUTPUT) + report.ljust(plastico.HID_MAX, b"\0")
              + struct.pack("<HB", len(report), 1))
    leitura, escrita = os.pipe()
    gravado = tmp_path / "output.hex"
    try:
        os.write(escrita, evento)
        vistos = plastico._servir(leitura, {}, time.monotonic() + 0.6, gravado)
    finally:
        os.close(leitura)
        os.close(escrita)
    assert vistos == ["OUTPUT"]
    assert gravado.read_text(encoding="utf-8") == _OUTPUT_DO_GATILHO + "\n"


def test_a_perna_que_o_runner_nao_sustenta_nunca_se_monta(
    r: ModuleType, tmp_path: Path
) -> None:
    """D-0811-A-RODADA-DO-PROTON-RODA-NO-RUNNER-DO-GITHUB: montar a perna sem peça subiria
    plástico e produto num runner que a medida disse não sustentar."""
    ensaio_da_vm = _carregar("ensaio_da_vm")
    runner = _Runner(eco=b"")
    medida = tmp_path / "sonda.txt"
    medida.write_text("casa_radio=no_runner\ncasa_cabo=so_da_mao\n", encoding="utf-8")
    ensaio = ensaio_da_vm.EnsaioDaVm(
        medida, rodar=runner.rodar, lancar=runner.lancar, perguntar=runner.perguntar,
        pasta=tmp_path / "ensaio", dormir=lambda _s: None, trava_s=1.0)
    with pytest.raises(RuntimeError, match="casa_cabo=so_da_mao"):
        ensaio.montar(r.Caso(1, "cabo", "dualsense", False))
    assert runner.lancados == []


@pytest.mark.parametrize("mascara", ["dualsense", "xbox"])
def test_a_perna_do_cabo_vestida_mede_o_report_que_o_plastico_leu_do_gadget(
    r: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, mascara: str
) -> None:
    """D-0811-A-RODADA-DO-PROTON-RODA-NO-RUNNER-DO-GITHUB: o plástico do cabo fica de pé e grava
    o output que o host escreve no gadget, como o do rádio. Mordida: o plástico do cabo sem o
    ``--gravar-output`` deixa toda perna de cabo vermelha pelo gatilho."""
    runner = _Runner(eco=_pcm((2, 3)), output=_OUTPUT_DO_GATILHO + "\n")
    caso = r.Caso(2, "cabo", mascara, False)
    monkeypatch.setattr(r, "rodar_a_sonda", lambda *_a, **_k: SONDA_QUE_PASSA.replace(
        '"hid_sony":1', '"hid_sony":2'))
    resultado = r.rodada(Path("/nada"), Path("/nada"), _vestido(tmp_path, runner), [caso])
    assert resultado.estado() == qp.VEREDITO_PASSOU, resultado.estado()
    cabos = [a for a in runner.lancados if "cabo-features" in a]
    assert len(cabos) == 2 and all("--fica" in a and "--gravar-output" in a for a in cabos)


@pytest.mark.parametrize(
    ("transporte", "saida", "motivo"),
    [
        ("radio", "abriu_uhid=sim\nregistrou=não\n", "registrou=não"),
        ("radio", "abriu_uhid=não\nmotivo=PermissionError\n", "PermissionError"),
        ("cabo", "abriu_hidg=não\nmotivo=FileNotFoundError\n", "FileNotFoundError"),
        ("cabo", "abriu_hidg=sim\nfeature_0x05=recusado: OSError errno=25\n", "feature_0x05"),
    ],
)
def test_o_plastico_que_escreveu_sem_subir_aborta_dizendo_o_porque(
    r: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    transporte: str, saida: str, motivo: str,
) -> None:
    """O arquivo de saída do plástico existe também quando ele NÃO subiu: o kernel que não
    registrou, o gadget que não abriu, o feature recusado. Mordida: esperar só o arquivo deixa
    a montagem seguir e a perna ficar vermelha sem dizer a peça."""
    runner = _Runner(eco=_pcm((2, 3)), output=_OUTPUT_DO_GATILHO + "\n", plastico=saida)
    with pytest.raises(RuntimeError, match=f"plástico 1 \\({transporte}\\).*{motivo}"):
        _rodar_a_perna(r, monkeypatch, _vestido(tmp_path, runner),
                       r.Caso(1, transporte, "dualsense", False))
    assert "plastico" in runner.terminados
    assert not any(argv[1:3] == ("gamepad", "on") for argv in runner.rodados)


def test_o_produto_que_nao_subiu_aborta_mesmo_com_o_status_respondendo(
    r: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """O ``status`` do produto sai com 0 também fora do ar (lê o aparelho direto); quem diz que o
    serviço está de pé é o ``gamepad status``, que sai com 3 sem ele. Mordida: esperar o
    ``status`` deixa a montagem pedir o vpad a um serviço parado e culpar a peça errada."""
    runner = _Runner(eco=_pcm((2, 3)), output=_OUTPUT_DO_GATILHO + "\n", daemon_de_pe=False)
    with pytest.raises(RuntimeError, match="o produto instalado"):
        _rodar_a_perna(r, monkeypatch, _vestido(tmp_path, runner),
                       r.Caso(1, "radio", "dualsense", False))
    assert "plastico" in runner.terminados


def test_o_plastico_do_cabo_grava_o_output_que_o_host_escreve_no_gadget(tmp_path: Path) -> None:
    """D-0811-A-RODADA-DO-PROTON-RODA-NO-RUNNER-DO-GITHUB: um fifo no lugar do ``/dev/hidgN``.
    Mordida: tirar a gravação do ``_ler_o_hidg`` deixa o arquivo sem a linha."""
    import os
    import time

    spec = importlib.util.spec_from_file_location(
        "sonda_plastico_do_cabo", RAIZ / "scripts" / "banco_de_prova" / "sonda_plastico.py")
    assert spec and spec.loader
    plastico = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(plastico)
    gadget = tmp_path / "hidg0"
    os.mkfifo(gadget)
    fd = os.open(gadget, os.O_RDWR | os.O_NONBLOCK)
    gravado = tmp_path / "output.hex"
    try:
        os.write(fd, bytes.fromhex(_OUTPUT_DO_GATILHO))
        lidos = plastico._ler_o_hidg(fd, time.monotonic() + 0.6, gravado)
    finally:
        os.close(fd)
    assert lidos == 1
    assert gravado.read_text(encoding="utf-8") == _OUTPUT_DO_GATILHO + "\n"


SONDA_FONTE = RAIZ / "assets" / "sonda-proton" / "sonda.c"
PROVA_COM_NATIVO = (
    '{"prova":"contagem-com-nativo","abriu":true,"leu":true,"bytes_lidos":64,'
    '"vagas_xinput":2,"ordem_xinput":"11"}'
)


CONTAGEM_DOS_QUATRO = (
    '{"prova":"contagem","hid_sony":4,"vagas_xinput":4,"ordem_xinput":"1111",'
    '"ks_por_container":{"c1":1}}'
)


def _com_nativo(vagas: int, ordem: str) -> str:
    return (
        '{"prova":"contagem-com-nativo","abriu":true,"leu":true,"bytes_lidos":64,'
        f'"vagas_xinput":{vagas},"ordem_xinput":"{ordem}"}}'
    )


def _sonda_com(*provas: str) -> str:
    return "\n".join([SONDA_QUE_PASSA, *(p for p in provas if p)])


def _relatos_das_pernas(
    r: ModuleType, monkeypatch: pytest.MonkeyPatch, sonda: str, vpads: int = 1
) -> list[dict[str, Any]]:
    monkeypatch.setattr(r, "rodar_a_sonda", lambda *_a, **_k: sonda)
    casos = [c for c in r.matriz() if c.mascara == "dualsense" and c.vpads == vpads]
    resultado = r.rodada(Path("/nada"), Path("/nada"), _Ensaio(r), casos)
    assert resultado.estado() == qp.VEREDITO_PASSOU, resultado.falhas
    assert set(resultado.relato) == {c.nome() for c in casos}
    assert {c.transporte for c in casos} == {"cabo", "radio"}
    json.dumps(resultado.relato)
    return list(resultado.relato.values())


def test_a_rodada_separa_as_vagas_de_antes_e_de_com_o_nativo_aberto(
    r: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D-0811-A-RODADA-DO-PROTON-RODA-NO-RUNNER-DO-GITHUB: cada contagem sai da sua prova, em toda
    perna (cabo e rádio), e os números diferem de propósito para a troca aparecer. Mordidas: ler a
    `contagem-com-nativo` no lugar da `contagem` (ou o contrário) reprova; tirar a prova nova do
    relato reprova."""
    for caso in _relatos_das_pernas(r, monkeypatch, _sonda_com(PROVA_COM_NATIVO)):
        assert caso["vagas_xinput"] == 1 and caso["ordem_xinput"] == "0"
        assert caso["b_so_xinput_ve_o_controle"] is True
        assert caso["a_le_o_nativo"] == "medido"
        assert caso["vagas_xinput_com_nativo"] == 2 and caso["ordem_xinput_com_nativo"] == "11"
        assert caso["a_vaga_dupla_com_o_nativo"] is True


@pytest.mark.parametrize(
    ("com_nativo", "ordem", "dupla"),
    [(0, "0000", False), (1, "1000", True), (4, "1111", True)],
)
def test_a_vaga_dupla_e_qualquer_vaga_xinput_com_o_nativo_aberto_nos_quatro(
    r: ModuleType, monkeypatch: pytest.MonkeyPatch, com_nativo: int, ordem: str, dupla: bool
) -> None:
    """O caso (a) pergunta pela vaga dupla: o jogo que segura o HID nativo já vê o controle por
    ele, e uma vaga XInput a mais é o mesmo controle duas vezes. Com quatro vpads, uma vaga só
    já é dupla, e zero medido sai «medido» com zero, nunca «não medido». Mordida: julgar o caso
    (a) como o (b) (`com_nativo >= caso.vpads`) reprova a linha de uma vaga."""
    sonda = _sonda_com(CONTAGEM_DOS_QUATRO, _com_nativo(com_nativo, ordem))
    for caso in _relatos_das_pernas(r, monkeypatch, sonda, vpads=4):
        assert caso["b_so_xinput_ve_o_controle"] is True
        assert caso["a_le_o_nativo"] == "medido"
        assert caso["vagas_xinput_com_nativo"] == com_nativo
        assert caso["a_vaga_dupla_com_o_nativo"] is dupla


@pytest.mark.parametrize(
    ("prova", "motivo"),
    [
        ("", "não trouxe a prova contagem-com-nativo"),
        (
            '{"prova":"contagem-com-nativo","abriu":false,"leu":false,"bytes_lidos":0,'
            '"vagas_xinput":0,"ordem_xinput":""}',
            "não abriu o HID Sony nativo",
        ),
        (
            '{"prova":"contagem-com-nativo","abriu":true,"leu":false,"bytes_lidos":0,'
            '"vagas_xinput":0,"ordem_xinput":"0000"}',
            "nenhum input report chegou",
        ),
    ],
)
def test_o_caso_a_sem_a_prova_boa_sai_nao_medido_e_nunca_zero_vagas(
    r: ModuleType, monkeypatch: pytest.MonkeyPatch, prova: str, motivo: str
) -> None:
    """Mordida: julgar a prova ausente (ou a que não abriu o HID) como «0 vagas» põe a chave
    `vagas_xinput_com_nativo` no relato com zero e reprova aqui."""
    for caso in _relatos_das_pernas(r, monkeypatch, _sonda_com(prova)):
        assert str(caso["a_le_o_nativo"]).startswith("não medido"), caso
        assert motivo in str(caso["a_le_o_nativo"]), caso
        assert "vagas_xinput_com_nativo" not in caso and "a_vaga_dupla_com_o_nativo" not in caso
        assert caso["vagas_xinput"] == 1 and caso["b_so_xinput_ve_o_controle"] is True


def test_a_mascara_que_nao_e_dualsense_nao_tem_caso_a_nem_b(r: ModuleType) -> None:
    sonda = r.ler_sonda(_sonda_com(PROVA_COM_NATIVO))
    assert r.os_casos_da_mascara(r.Caso(1, "cabo", "xbox", False), sonda) == {}


def test_a_prova_que_a_rodada_le_e_a_que_a_sonda_imprime(r: ModuleType) -> None:
    fonte = SONDA_FONTE.read_text(encoding="utf-8")
    assert f'\\"prova\\":\\"{r.PROVA_COM_NATIVO}\\"' in fonte
    assert r.PROVA_COM_NATIVO in PROVA_COM_NATIVO


def _corpo_da_prova_com_nativo(fonte: str) -> str:
    inicio = fonte.index("static void contar_com_o_nativo_aberto(void)")
    return fonte[inicio : fonte.index("\n}\n", inicio)]


def _a_sonda_conta_com_o_handle_aberto(fonte: str) -> list[str]:
    """As razões de a fonte NÃO contar as vagas com o HID nativo aberto; vazio é «conta»."""
    corpo = _corpo_da_prova_com_nativo(fonte)
    razoes = []
    if "GENERIC_READ | GENERIC_WRITE" not in corpo.split("ReadFile")[0]:
        razoes.append("o HID não abre com leitura e escrita")
    ordem = ("ReadFile(", "contar_vagas(ordem)", "CloseHandle(h)")
    ler, contar, fechar = (corpo.find(x) for x in ordem)
    if min(ler, contar, fechar) < 0:
        razoes.append("falta a leitura, a contagem ou o fechamento")
    elif not ler < contar < fechar:
        razoes.append("a contagem não fica entre a leitura e o fechamento do handle")
    return razoes


def test_a_sonda_conta_as_vagas_depois_de_ler_e_antes_de_fechar_o_hid_nativo() -> None:
    """A fonte da sonda tem a ordem que o jogo de HID nativo faz. Mordida (a de baixo): fechar o
    handle antes de contar, como a `contagem` faz, reprova."""
    fonte = SONDA_FONTE.read_text(encoding="utf-8")
    assert _a_sonda_conta_com_o_handle_aberto(fonte) == []


def test_a_mordida_fechar_o_handle_antes_de_contar_e_a_contagem_de_antes() -> None:
    fonte = SONDA_FONTE.read_text(encoding="utf-8")
    corpo = _corpo_da_prova_com_nativo(fonte)
    recuo = " " * 12
    linhas = ("vagas = contar_vagas(ordem);", "CloseHandle(ov.hEvent);", "CloseHandle(h);")
    velho = "".join(f"{recuo}{x}\n" for x in linhas)
    assert velho in corpo, "a cura que a mordida arranca saiu da sonda"
    mordida = fonte.replace(
        corpo,
        corpo.replace(
            velho,
            "            CloseHandle(ov.hEvent);\n            CloseHandle(h);\n"
            "            vagas = contar_vagas(ordem);\n",
        ),
    )
    assert _a_sonda_conta_com_o_handle_aberto(mordida) != []


def test_o_pino_da_sonda_nomeia_a_mesma_etiqueta_da_url_e_a_prova_nova_pede_a_sonda_2() -> None:
    pino = (RAIZ / "assets" / "sonda-proton" / "pino.txt").read_text(encoding="utf-8")
    conf = dict(x.split("=", 1) for x in pino.splitlines() if "=" in x and not x.startswith("#"))
    assert conf["url"].split("/")[-2] == conf["name"], "a etiqueta da url não é o nome do pino"
    assert conf["name"] != "sonda-proton-1", "a fonte mudou e o pino ainda é o binário da sonda 1"
    assert conf["sha256"] == "a-medir" or len(conf["sha256"]) == 64


_MINGW = "x86_64-w64-mingw32-gcc-posix"


@pytest.mark.skipif(shutil.which(_MINGW) is None, reason="sem o mingw-w64 no PATH")
def test_o_sha256_do_pino_e_o_da_sonda_de_agora(tmp_path: Path) -> None:
    """A-SONDA-CONTA-AS-VAGAS-COM-O-HID-NATIVO-ABERTO-01: a linha `compilar` do pino, com o mingw
    GCC 13-posix do ubuntu-24.04, dá da `sonda.c` de agora o sha256 do pino, byte a byte. Mordida:
    mudar a `sonda.c` sem o pino (ou voltar o pino ao sha256 da sonda-proton-1) reprova aqui, e
    não só no runner (rc 4)."""
    versao = subprocess.run([_MINGW, "--version"], capture_output=True, text=True, check=True)
    primeira = versao.stdout.splitlines()[0]
    if "13-posix" not in primeira:
        pytest.skip(f"o mingw 13-posix do pino não está nesta máquina: {primeira}")
    pino = (RAIZ / "assets" / "sonda-proton" / "pino.txt").read_text(encoding="utf-8")
    conf = dict(x.split("=", 1) for x in pino.splitlines() if "=" in x and not x.startswith("#"))
    assert conf["sha256"] != "a-medir", "a fonte já tem binário medido, e o pino diz «a-medir»"
    shutil.copy2(SONDA_FONTE, tmp_path / "sonda.c")
    feito = subprocess.run(
        shlex.split(conf["compilar"]), cwd=tmp_path, capture_output=True, text=True, timeout=120
    )
    assert feito.returncode == 0, feito.stderr
    assert hashlib.sha256((tmp_path / "sonda.exe").read_bytes()).hexdigest() == conf["sha256"]
