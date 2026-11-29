"""O kit de quem faz extensão (29/11/2026).

A sprint O-KIT-DE-QUEM-FAZ-EXTENSAO-01. Num lar de mentira, só com o kit: ``mod novo`` cria a
pasta, ``mod validar`` a confere, ``mod instalar`` e ``mod ligar`` a põem no registro,
``mod diario`` mostra o que a extensão escreveu. O exemplo que o ``mod novo`` escreve pisca a luz
de cada controle da lista, um por um, no cabo e no rádio, de P1 a P4, em qualquer ordem de
chegada, com o processo de verdade aberto contra a porta de mentira do kit.

MORDIDAS: manifesto com erro reprova o ``validar``; sem o arquivo do processo reprova; kit velho na
pasta reprova; sem o laço do ``piscar_todos`` só o primeiro controle pisca; sem o ``try`` da recusa
um controle recusado derruba os outros; sem o teto de bytes, de entradas ou de tempo o leitor passa
do teto.
"""
from __future__ import annotations

import ast
import asyncio
import hashlib
import importlib.util
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from typer.testing import CliRunner

from hefesto_dualsense4unix.cli.cmd_mod import app
from hefesto_dualsense4unix.mods.instalador import Lugares, ler_registro
from hefesto_dualsense4unix.mods.kit import ARQUIVO_DO_KIT


def _carregar(caminho: Path, nome: str) -> ModuleType:
    especificacao = importlib.util.spec_from_file_location(nome, caminho)
    assert especificacao is not None and especificacao.loader is not None
    modulo = importlib.util.module_from_spec(especificacao)
    sys.modules[nome] = modulo
    especificacao.loader.exec_module(modulo)
    return modulo


kit = _carregar(ARQUIVO_DO_KIT, "hefesto_mod")


@pytest.fixture
def lar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Lugares:
    casa = tmp_path / "casa"
    for nome, valor in (("HOME", casa), ("XDG_CONFIG_HOME", casa / "c"),
                        ("XDG_DATA_HOME", casa / "d"), ("XDG_STATE_HOME", casa / "s"),
                        ("XDG_CACHE_HOME", casa / "k"), ("XDG_RUNTIME_DIR", casa / "r")):
        valor.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(nome, str(valor))
    return Lugares.do_xdg()


def _rodar(*args: str) -> Any:
    return CliRunner().invoke(app, list(args))


def _nova(tmp_path: Path, mod_id: str = "minha-luz") -> Path:
    pasta = tmp_path / "obra" / f"hefesto-mod-{mod_id}"
    resultado = _rodar("novo", mod_id, "--em", str(pasta))
    assert resultado.exit_code == 0, resultado.output
    return pasta


def _md5(caminho: Path) -> str:
    return hashlib.md5(caminho.read_bytes()).hexdigest()


class TestONovoCriaAPastaQueAbre:
    def test_a_pasta_nasce_com_o_que_o_guia_promete(self, tmp_path: Path) -> None:
        pasta = _nova(tmp_path)
        for arquivo in ("hefesto-mod.json", "servidor.py", "hefesto_mod.py", "README.md", "LICENSE",
                        "pytest.ini", ".gitignore", "testes/test_servidor.py",
                        ".github/workflows/ci.yml"):
            assert (pasta / arquivo).is_file(), arquivo
        assert _md5(pasta / "hefesto_mod.py") == _md5(ARQUIVO_DO_KIT)
        assert json.loads((pasta / "hefesto-mod.json").read_text(encoding="utf-8"))["id"] == (
            "minha-luz")
        assert "{{" not in (pasta / "servidor.py").read_text(encoding="utf-8")

    def test_id_que_nao_serve_recusa_e_nada_e_escrito(self, tmp_path: Path) -> None:
        pasta = tmp_path / "x"
        resultado = _rodar("novo", "Minha Luz", "--em", str(pasta))
        assert resultado.exit_code == 1 and "não serve" in resultado.output
        assert not pasta.exists()

    def test_pasta_que_ja_tem_coisa_nao_e_sobrescrita(self, tmp_path: Path) -> None:
        pasta = tmp_path / "x"
        pasta.mkdir()
        (pasta / "meu.txt").write_text("meu", encoding="utf-8")
        resultado = _rodar("novo", "minha-luz", "--em", str(pasta))
        assert resultado.exit_code == 1
        assert [p.name for p in pasta.iterdir()] == ["meu.txt"]

    def test_o_kit_so_importa_a_biblioteca_padrao(self) -> None:
        arvore = ast.parse(ARQUIVO_DO_KIT.read_text(encoding="utf-8"))
        usados: set[str] = set()
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                usados |= {a.name.split(".")[0] for a in no.names}
            elif isinstance(no, ast.ImportFrom):
                usados.add((no.module or "").split(".")[0])
        assert usados <= set(sys.stdlib_module_names), usados - set(sys.stdlib_module_names)

    def test_a_versao_do_kit_esta_no_topo_e_o_arquivo_a_diz(self) -> None:
        topo = ARQUIVO_DO_KIT.read_text(encoding="utf-8").splitlines()[:40]
        assert any(re.fullmatch(r"VERSAO_DO_KIT = \d+", linha) for linha in topo)
        argv = [sys.executable, "-I", str(ARQUIVO_DO_KIT), "versao"]  # (noqa-acento)
        saida = subprocess.run(argv, capture_output=True, text=True, check=True).stdout.strip()
        assert saida == str(kit.VERSAO_DO_KIT)


class TestOValidarMorde:
    def test_a_pasta_nova_confere_e_diz_o_que_pede(self, tmp_path: Path) -> None:
        resultado = _rodar("validar", str(_nova(tmp_path)))
        assert resultado.exit_code == 0, resultado.output
        assert "confere" in resultado.output and "escrever:luz" in resultado.output

    def test_manifesto_com_erro_reprova(self, tmp_path: Path) -> None:
        pasta = _nova(tmp_path)
        bruto = json.loads((pasta / "hefesto-mod.json").read_text(encoding="utf-8"))
        bruto["api"] = ">=9,<10"
        (pasta / "hefesto-mod.json").write_text(json.dumps(bruto), encoding="utf-8")
        resultado = _rodar("validar", str(pasta))
        assert resultado.exit_code == 1 and "confere" not in resultado.output

    def test_pasta_sem_manifesto_reprova_com_frase(self, tmp_path: Path) -> None:
        resultado = _rodar("validar", str(tmp_path))
        assert resultado.exit_code == 1 and "hefesto-mod.json" in resultado.output

    def test_processo_que_abre_arquivo_que_nao_existe_reprova(self, tmp_path: Path) -> None:
        pasta = _nova(tmp_path)
        (pasta / "servidor.py").unlink()
        resultado = _rodar("validar", str(pasta))
        assert resultado.exit_code == 1 and "servidor.py" in resultado.output

    def test_kit_velho_na_pasta_reprova_e_o_novo_passa(self, tmp_path: Path) -> None:
        pasta = _nova(tmp_path)
        velho = (pasta / "hefesto_mod.py").read_text(encoding="utf-8").replace(
            f"VERSAO_DO_KIT = {kit.VERSAO_DO_KIT}\n", "VERSAO_DO_KIT = 0\n")
        (pasta / "hefesto_mod.py").write_text(velho, encoding="utf-8")
        resultado = _rodar("validar", str(pasta))
        assert resultado.exit_code == 1 and "kit" in resultado.output
        (pasta / "hefesto_mod.py").write_bytes(ARQUIVO_DO_KIT.read_bytes())
        assert _rodar("validar", str(pasta)).exit_code == 0


class TestInstalarLigarEODiario:
    def test_novo_validar_instalar_ligar_e_diario_num_lar_de_mentira(
            self, lar: Lugares, tmp_path: Path) -> None:
        pasta = _nova(tmp_path)
        assert _rodar("validar", str(pasta)).exit_code == 0
        instalada = _rodar("instalar", str(pasta))
        assert instalada.exit_code == 0 and "instalada" in instalada.output, instalada.output
        assert "minha-luz" in ler_registro(lar.registro)
        ligada = _rodar("ligar", "minha-luz", "--sim")
        assert ligada.exit_code == 0 and "ligada" in ligada.output, ligada.output
        assert ler_registro(lar.registro)["minha-luz"].ligada
        diario = lar.pasta_do_diario("minha-luz")
        diario.mkdir(parents=True)
        (diario / "diario.log").write_text(
            "2026-11-29 10:00:01 a luz do controle 3 foi recusada: sem a permissão\n",
            encoding="utf-8")
        lido = _rodar("diario", "minha-luz")
        assert lido.exit_code == 0 and "a luz do controle 3 foi recusada" in lido.output

    def test_diario_vazio_diz_que_esta_vazio(self, lar: Lugares) -> None:
        resultado = _rodar("diario", "nao-existe")
        assert resultado.exit_code == 0 and "vazio" in resultado.output

    def test_diario_de_id_que_nao_e_de_extensao_recusa(self, lar: Lugares) -> None:
        resultado = _rodar("diario", "../x")
        assert resultado.exit_code == 1


def _a_mesa(transportes: list[str]) -> list[dict[str, Any]]:
    return [{"uniq": f"ctl-{i:020x}", "jogador": i + 1, "transporte": t}
            for i, t in enumerate(transportes)]


MESAS = {
    "p1-cabo": ["usb"],
    "p1-radio": ["bt"],
    "quatro-mista": ["usb", "bt", "usb", "bt"],
    "quatro-radio-primeiro": ["bt", "bt", "usb", "usb"],
    "quatro-cabo": ["usb"] * 4,
    "quatro-radio": ["bt"] * 4,
    "p2-e-p4": ["bt", "usb"],
}


def _servidor_da_pasta(pasta: Path) -> ModuleType:
    sys.path.insert(0, str(pasta))
    try:
        return _carregar(pasta / "servidor.py", f"servidor_{abs(hash(str(pasta)))}")
    finally:
        sys.path.remove(str(pasta))


class TestOExemploPiscaOsControlesUmPorUm:
    @pytest.mark.parametrize("mesa", list(MESAS))
    def test_cada_controle_da_lista_pisca_uma_vez_na_ordem(
            self, tmp_path: Path, mesa: str) -> None:
        servidor = _servidor_da_pasta(_nova(tmp_path))
        controles = _a_mesa(MESAS[mesa])

        async def cena() -> tuple[list[str], list[dict[str, Any]]]:
            async with kit.PortaDeMentira(controles) as mentira:
                porta = await kit.abrir_a_porta(kit.ambiente_do_hefesto(mentira.ambiente()))
                piscaram = await servidor.piscar_todos(porta, espera_s=0)
                porta.fechar()
                return piscaram, mentira.pedidos_de("luz.set")

        piscaram, pedidos = asyncio.run(cena())
        esperado = [c["uniq"] for c in controles]
        assert piscaram == esperado
        assert [p["uniq"] for p in pedidos] == esperado
        assert all(p["rgb"] and p["ate_ms"] > 0 for p in pedidos)

    def test_o_controle_recusado_nao_derruba_os_outros(self, tmp_path: Path) -> None:
        servidor = _servidor_da_pasta(_nova(tmp_path))
        controles = _a_mesa(MESAS["quatro-mista"])
        vez = {"n": 0}

        def luz(params: dict[str, Any]) -> dict[str, Any]:
            vez["n"] += 1
            if vez["n"] == 2:
                raise kit.RecusaDaPorta("teto de efeitos cheio", -32014)
            return {}

        async def cena() -> tuple[list[str], int]:
            async with kit.PortaDeMentira(controles) as mentira:
                mentira.respostas["luz.set"] = luz
                porta = await kit.abrir_a_porta(kit.ambiente_do_hefesto(mentira.ambiente()))
                piscaram = await servidor.piscar_todos(porta, espera_s=0)
                porta.fechar()
                return piscaram, len(mentira.pedidos_de("luz.set"))

        piscaram, pedidos = asyncio.run(cena())
        assert pedidos == 4
        assert piscaram == [controles[i]["uniq"] for i in (0, 2, 3)]

    def test_a_recusa_em_todo_pedido_deixa_a_lista_toda_tentada(self, tmp_path: Path) -> None:
        servidor = _servidor_da_pasta(_nova(tmp_path))

        async def cena() -> tuple[list[str], int]:
            async with kit.PortaDeMentira() as mentira:
                mentira.recusas["luz.set"] = (-32010, "sem a permissão")
                porta = await kit.abrir_a_porta(kit.ambiente_do_hefesto(mentira.ambiente()))
                piscaram = await servidor.piscar_todos(porta, espera_s=0)
                porta.fechar()
                return piscaram, len(mentira.pedidos_de("luz.set"))

        assert asyncio.run(cena()) == ([], 4)

    def test_o_processo_de_verdade_pisca_os_quatro_e_sai_no_sigterm(
            self, tmp_path: Path) -> None:
        pasta = _nova(tmp_path)

        async def cena() -> list[str]:
            async with kit.PortaDeMentira(_a_mesa(MESAS["quatro-mista"])) as mentira:
                env = {"PATH": os.environ.get("PATH", ""), **mentira.ambiente("minha-luz")}
                processo = await asyncio.create_subprocess_exec(
                    sys.executable, "-I", "servidor.py", cwd=str(pasta), env=env,
                    stderr=asyncio.subprocess.PIPE)
                limite = time.monotonic() + 20
                while len(mentira.pedidos_de("luz.set")) < 4 and time.monotonic() < limite:
                    await asyncio.sleep(0.1)
                pedidos = [p["uniq"] for p in mentira.pedidos_de("luz.set")]
                processo.send_signal(signal.SIGTERM)
                _, erro = await asyncio.wait_for(processo.communicate(), 10)
                assert processo.returncode == 0, erro.decode()
                return pedidos

        assert asyncio.run(cena()) == [c["uniq"] for c in _a_mesa(MESAS["quatro-mista"])]

    def test_fora_do_hefesto_o_exemplo_sai_com_a_frase_no_diario(self, tmp_path: Path) -> None:
        pasta = _nova(tmp_path)
        proc = subprocess.run([sys.executable, "-I", "servidor.py"], cwd=pasta, env={},
                              capture_output=True, text=True, timeout=20)
        assert proc.returncode == 2 and "quem abre esta extensão é o Hefesto" in proc.stderr

    def test_os_testes_que_o_molde_traz_passam_na_pasta_nova(self, tmp_path: Path) -> None:
        pasta = _nova(tmp_path)
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-c",
             str(pasta / "pytest.ini"), "--rootdir", str(pasta)],
            cwd=pasta, capture_output=True, text=True, timeout=120,
            env={"PATH": os.environ.get("PATH", ""), "PYTHONPATH": "",
                 "TMPDIR": os.environ.get("TMPDIR", "/tmp")})
        assert proc.returncode == 0, proc.stdout + proc.stderr


class TestOsLeitoresTemTeto:
    def test_o_arquivo_passa_do_teto_e_o_aviso_diz_em_bytes(self, tmp_path: Path) -> None:
        arquivo = tmp_path / "grande.ini"
        arquivo.write_bytes(b"a" * 100)
        leitura = kit.Leitura()
        assert len(kit.ler_com_teto(arquivo, leitura, teto=40)) == 40
        assert "40 bytes" in leitura.aviso
        sem_corte = kit.Leitura()
        assert len(kit.ler_com_teto(arquivo, sem_corte, teto=100)) == 100 and not sem_corte.aviso

    def test_arquivo_que_nao_abre_devolve_vazio(self, tmp_path: Path) -> None:
        assert kit.ler_com_teto(tmp_path / "nao-existe") == ""

    def test_a_varredura_para_no_teto_de_entradas_e_diz(self, tmp_path: Path) -> None:
        for i in range(30):
            (tmp_path / f"j{i}.txt").write_text("x", encoding="utf-8")
        leitura = kit.Leitura()
        achados = list(kit.varrer([tmp_path], leitura=leitura, teto_de_entradas=10))
        assert len(achados) <= 10 and "10 entradas" in leitura.aviso

    def test_a_varredura_para_no_teto_de_tempo_e_diz(self, tmp_path: Path) -> None:
        for i in range(5):
            (tmp_path / f"j{i}.txt").write_text("x", encoding="utf-8")
        tempos = iter(range(0, 100))
        leitura = kit.Leitura()
        list(kit.varrer([tmp_path], leitura=leitura, teto_de_segundos=2,
                        relogio=lambda: float(next(tempos))))
        assert "2 s" in leitura.aviso

    def test_a_pasta_que_nao_abre_e_pulada_e_as_outras_entram(self, tmp_path: Path) -> None:
        (tmp_path / "boa").mkdir()
        (tmp_path / "boa" / "a.txt").write_text("x", encoding="utf-8")
        leitura = kit.Leitura()
        achados = list(kit.varrer([tmp_path / "nao-existe", tmp_path], leitura=leitura))
        assert [p.name for p in achados] == ["a.txt"]
        assert str(tmp_path / "nao-existe") not in leitura.pastas
        assert str(tmp_path) in leitura.pastas

    def test_a_varredura_nao_desce_alem_do_fundo_nem_segue_link(self, tmp_path: Path) -> None:
        fundo = tmp_path / "a" / "b" / "c"
        fundo.mkdir(parents=True)
        (fundo / "longe.txt").write_text("x", encoding="utf-8")
        (tmp_path / "elo").symlink_to(fundo, target_is_directory=True)
        assert list(kit.varrer([tmp_path], fundo=1)) == []
        assert [p.name for p in kit.varrer([tmp_path], fundo=3)] == ["longe.txt"]

    def test_a_lista_do_qsettings_respeita_as_aspas(self) -> None:
        assert kit.lista_do_qsettings('a, "b, c" ,d,,') == ["a", "b, c", "d"]

    def test_xdg_so_aceita_caminho_absoluto(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("XDG_CONFIG_HOME", "relativo")
        assert kit.xdg("XDG_CONFIG_HOME", Path("/padrao")) == Path("/padrao")
        monkeypatch.setenv("XDG_CONFIG_HOME", "/abs")
        assert kit.xdg("XDG_CONFIG_HOME", Path("/padrao")) == Path("/abs")


class TestAPortaDeMentiraFalaComoAPorta:
    def test_ficha_errada_fecha_a_conexao_e_a_recusa_vira_excecao(self) -> None:
        async def cena() -> tuple[bool, int | None]:
            async with kit.PortaDeMentira() as mentira:
                errada = await kit.Porta.abrir(mentira.caminho)
                with pytest.raises((ConnectionError, asyncio.TimeoutError)):
                    await errada.pedir("mod.ola", {"ficha": "outra"})
                certa = await kit.abrir_a_porta(kit.ambiente_do_hefesto(mentira.ambiente()))
                mentira.recusas["luz.set"] = (-32010, "sem a permissão")
                try:
                    await certa.pedir("luz.set", {"uniq": "x"})
                except kit.RecusaDaPorta as recusa:
                    return True, recusa.codigo
                return False, None

        assert asyncio.run(cena()) == (True, -32010)

    def test_o_evento_empurrado_chega_na_fila(self) -> None:
        async def cena() -> str:
            async with kit.PortaDeMentira() as mentira:
                porta = await kit.abrir_a_porta(kit.ambiente_do_hefesto(mentira.ambiente()))
                await mentira.enviar("perfil.trocou", {"nome": "x"})
                evento = await asyncio.wait_for(porta.eventos.get(), 5)
                porta.fechar()
                return str(evento["method"])

        assert asyncio.run(cena()) == "perfil.trocou"

    def test_sem_socket_e_ficha_o_ambiente_recusa(self) -> None:
        with pytest.raises(kit.SemPortaError):
            kit.ambiente_do_hefesto({})


class TestOGuiaEAsPalavras:
    def test_o_guia_diz_os_tres_comandos_e_o_glossario_tem_a_palavra(self) -> None:
        raiz = Path(__file__).resolve().parents[2]
        guia = (raiz / "docs/usage/sua-primeira-extensao.md").read_text(encoding="utf-8")
        for comando in ("mod novo", "mod validar", "mod instalar", "mod diario"):
            assert comando in guia
        glossario = next(raiz.glob("docs/A-LINGUA-DESTA-CASA-*.md")).read_text(encoding="utf-8")
        assert "hefesto_mod.py" in glossario and "mod novo" in glossario


class _LeitorQueCai:
    """O leitor de um socket que cai no meio: ``readline`` levanta o erro dado."""

    def __init__(self, erro: BaseException) -> None:
        self._erro = erro

    async def readline(self) -> bytes:
        raise self._erro


class _EscritorDeMentira:
    def __init__(self, erro_ao_fechar: BaseException | None = None) -> None:
        self.fechou = False
        self._erro = erro_ao_fechar

    def close(self) -> None:
        self.fechou = True
        if self._erro is not None:
            raise self._erro

    def write(self, _dados: bytes) -> None:
        return None

    async def drain(self) -> None:
        return None


class TestOQueOKitEngoleChegaAQuemFazAExtensao:
    """O-EXCEPT-QUE-ENGOLE-DO-KIT-DO-MICROFONE-E-DO-LAYOUT-DIZ-O-QUE-ENGOLIU-01 (29/11/2026).

    O kit é biblioteca de quem faz extensão: a linha que a porta mandou e ele não entendeu, a
    pasta que a varredura não abriu e a conexão que caiu ficam em ``perdas``, ``puladas``,
    ``descartadas`` e ``quedas`` (e a primeira de cada vai ao diário), nunca somem. O ``validar``
    diz o ``hefesto_mod.py`` que existe e não se lê. MORDIDAS: voltar o ``except ...: continue``
    (ou ``pass``) deixa a lista vazia; a catraca ``remendos-de-sintoma`` conta de novo.
    """

    def test_a_linha_que_a_porta_mandou_e_nao_se_entende_fica_em_perdas_e_no_diario(
            self, capsys: pytest.CaptureFixture[str]) -> None:
        async def cena() -> dict[str, int]:
            async with kit.PortaDeMentira() as mentira:
                porta = await kit.abrir_a_porta(kit.ambiente_do_hefesto(mentira.ambiente()))
                for escritor in mentira._escritores:
                    escritor.write("isto não é json\n[1, 2]\n".encode()
                                   + b"x" * (kit.LIMITE_DA_LINHA + 10) + b"\n")
                    await escritor.drain()
                await mentira.enviar("perfil.trocou", {"nome": "x"})
                evento = await asyncio.wait_for(porta.eventos.get(), 5)
                assert evento["method"] == "perfil.trocou"
                porta.fechar()
                return dict(porta.perdas)

        perdas = asyncio.run(cena())
        assert perdas == {"linha que não é JSON, descartada": 1,
                          "mensagem que não é um objeto, descartada": 1,
                          "linha maior que o limite, descartada": 1}
        diario = capsys.readouterr().err
        for motivo in perdas:
            assert f"a porta: {motivo}" in diario

    def test_a_porta_que_cai_diz_a_conexao_e_acende_porta_fechou(
            self, capsys: pytest.CaptureFixture[str]) -> None:
        async def cena() -> tuple[dict[str, int], str]:
            escritor = _EscritorDeMentira()
            porta = kit.Porta(_LeitorQueCai(ConnectionResetError("caiu")),  # type: ignore[arg-type]
                              escritor)  # type: ignore[arg-type]
            evento = await asyncio.wait_for(porta.eventos.get(), 5)
            return dict(porta.perdas), str(evento["method"])

        perdas, metodo = asyncio.run(cena())
        assert metodo == "porta.fechou"
        assert perdas == {"a conexão caiu (ConnectionResetError)": 1}
        assert "a conexão caiu (ConnectionResetError)" in capsys.readouterr().err

    def test_a_pasta_que_nao_abre_fica_em_puladas_com_o_motivo(
            self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
            capsys: pytest.CaptureFixture[str]) -> None:
        (tmp_path / "boa").mkdir()
        (tmp_path / "boa" / "a.txt").write_text("x", encoding="utf-8")
        trancada = tmp_path / "trancada"
        trancada.mkdir()
        abrir = kit.os.scandir

        def abre(pasta: Any) -> Any:
            if Path(pasta) == trancada:
                raise PermissionError(13, "Permissão negada")
            return abrir(pasta)

        monkeypatch.setattr(kit.os, "scandir", abre)
        leitura = kit.Leitura()
        achados = list(kit.varrer([trancada, tmp_path / "boa"], leitura=leitura))
        assert [p.name for p in achados] == ["a.txt"]
        assert leitura.puladas == [f"{trancada}: Permissão negada"]
        assert f"a varredura pulou {trancada}: Permissão negada" in capsys.readouterr().err

    def test_a_raiz_que_nao_existe_nao_e_pulada_nem_vai_ao_diario(
            self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        (tmp_path / "a.txt").write_text("x", encoding="utf-8")
        leitura = kit.Leitura()
        achados = list(kit.varrer([tmp_path / "nao-existe", tmp_path], leitura=leitura))
        assert [p.name for p in achados] == ["a.txt"]
        assert leitura.puladas == [] and capsys.readouterr().err == ""

    def test_a_entrada_que_nao_se_le_fica_em_puladas(
            self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        class _Entrada:
            path = str(tmp_path / "quebrada")

            def is_dir(self, follow_symlinks: bool = True) -> bool:
                raise PermissionError(13, "Permissão negada")

        monkeypatch.setattr(kit.os, "scandir", lambda _p: [_Entrada()])
        leitura = kit.Leitura()
        assert list(kit.varrer([tmp_path], leitura=leitura)) == []
        assert leitura.puladas == [f"{tmp_path / 'quebrada'}: Permissão negada"]

    def test_as_puladas_tem_teto(self) -> None:
        leitura = kit.Leitura()
        for i in range(kit.TETO_DE_PULADAS + 20):
            leitura.pular(f"p{i}", OSError(5, "erro de entrada e saída"))
        assert len(leitura.puladas) == kit.TETO_DE_PULADAS

    def test_a_linha_que_a_extensao_mandou_e_a_porta_nao_entendeu_fica_na_mentira(self) -> None:
        async def cena() -> list[str]:
            async with kit.PortaDeMentira() as mentira:
                porta = await kit.abrir_a_porta(kit.ambiente_do_hefesto(mentira.ambiente()))
                porta._escritor.write(b"lixo\n[3]\n")
                await porta.pedir("controles.lista")
                porta.fechar()
                return list(mentira.descartadas)

        assert asyncio.run(cena()) == ["lixo", "[3]"]

    @pytest.mark.parametrize("erro", [ConnectionResetError("caiu"),
                                      asyncio.IncompleteReadError(b"", 5)])
    def test_a_conexao_que_cai_no_meio_fica_em_quedas_e_o_socket_fecha(
            self, erro: BaseException) -> None:
        async def cena() -> tuple[list[str], bool]:
            mentira = kit.PortaDeMentira()
            escritor = _EscritorDeMentira()
            await mentira._atender(_LeitorQueCai(erro), escritor)  # type: ignore[arg-type]
            return mentira.quedas, escritor.fechou

        quedas, fechou = asyncio.run(cena())
        assert quedas == [type(erro).__name__] and fechou

    def test_o_fechamento_que_falha_por_oserror_ou_runtime_nao_derruba_e_o_resto_sobe(
            self) -> None:
        async def cena(erro: BaseException) -> bool:
            mentira = kit.PortaDeMentira()
            escritor = _EscritorDeMentira(erro)
            await mentira._atender(_LeitorQueCai(ConnectionResetError("x")),  # type: ignore[arg-type]
                                   escritor)  # type: ignore[arg-type]
            return escritor.fechou

        assert asyncio.run(cena(RuntimeError("Event loop is closed")))
        assert asyncio.run(cena(OSError("já fechado")))
        with pytest.raises(ValueError, match="inesperado"):
            asyncio.run(cena(ValueError("inesperado")))

    def test_o_validar_diz_o_hefesto_mod_que_existe_e_nao_se_le(
            self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        pasta = _nova(tmp_path)
        original = Path.read_text

        def le(self: Path, *a: Any, **k: Any) -> str:
            if self == pasta / "hefesto_mod.py":
                raise PermissionError(13, "Permissão negada")
            return original(self, *a, **k)

        monkeypatch.setattr(Path, "read_text", le)
        resultado = _rodar("validar", str(pasta))
        assert resultado.exit_code == 1
        assert "hefesto_mod.py da pasta não se lê: Permissão negada" in resultado.output

    def test_a_pasta_sem_kit_segue_valida_porque_o_kit_e_opcional(self, tmp_path: Path) -> None:
        pasta = _nova(tmp_path)
        (pasta / "hefesto_mod.py").unlink()
        resultado = _rodar("validar", str(pasta))
        assert "não se lê" not in resultado.output

    def test_a_catraca_nao_conta_remendo_no_kit_nem_no_comando(self) -> None:
        raiz = Path(__file__).resolve().parents[2]
        espec = importlib.util.spec_from_file_location(
            "check_a_origem_do_kit", raiz / "scripts" / "check_a_origem.py")
        assert espec is not None and espec.loader is not None
        regua = importlib.util.module_from_spec(espec)
        espec.loader.exec_module(regua)
        for caminho in (ARQUIVO_DO_KIT, raiz / "src/hefesto_dualsense4unix/cli/cmd_mod.py"):
            achados = [a for a in regua.remendos(caminho.read_text(encoding="utf-8"))
                       if a[1] == "except-que-so-engole"]
            assert achados == [], (caminho.name, achados)
