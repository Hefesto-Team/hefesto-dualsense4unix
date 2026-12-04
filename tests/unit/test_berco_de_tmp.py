"""BERCO-DE-TMP-01 — a suíte devolve o ``/tmp`` como encontrou?"""

from __future__ import annotations

import errno
import os
import re
import socket
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import pytest

from tests import conftest as berco_mod


class _SessaoFalsa:
    """O mínimo que os hooks tocam numa Session."""

    def __init__(self, exitstatus: int = 0) -> None:
        self.exitstatus = exitstatus
        self.config = None


@pytest.fixture
def sessao() -> _SessaoFalsa:
    """A MESMA Session arma e varre — é o que acontece numa sessão de verdade,"""
    return _SessaoFalsa()


@pytest.fixture
def tmp_falso(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Um ``/tmp`` de mentira, com o estado do berço zerado e restaurável."""
    falso = tmp_path / "tmp"
    falso.mkdir()
    monkeypatch.setattr(berco_mod, "_BERCO", [])
    monkeypatch.setattr(berco_mod, "_TMP_REAL", [])
    monkeypatch.setattr(berco_mod, "_TMP_ANTES", set())
    monkeypatch.setattr(berco_mod, "_SESSAO_REAL", [])
    monkeypatch.setattr(tempfile, "tempdir", str(falso))
    for var in ("TMPDIR", "TMP", "TEMP"):
        if var in os.environ:
            monkeypatch.setenv(var, os.environ[var])
        else:
            monkeypatch.delenv(var, raising=False)
    monkeypatch.delenv(berco_mod._BERCO_DESLIGADO_ENV, raising=False)
    return falso


def _pid_morto() -> int:
    """Um pid que existiu e já foi ceifado."""
    proc = subprocess.Popen([sys.executable, "-c", ""])
    proc.wait()
    return proc.pid


def test_o_berco_leva_o_pid_da_sessao_no_nome(tmp_falso: Path) -> None:
    """O pid no nome é o que torna a varredura POSITIVA: 'foi esta sessão'."""
    berco_mod._armar_berco(_SessaoFalsa())
    nosso = berco_mod.berco()
    assert nosso is not None
    assert nosso.name == f"hefesto-berco-{os.getpid()}"
    assert nosso.parent == tmp_falso
    assert oct(nosso.stat().st_mode)[-3:] == "700"


def test_tempfile_passa_a_nascer_dentro_do_berco(tmp_falso: Path) -> None:
    """A MORDIDA: arranque o `tempfile.tempdir = ...` de `_armar_berco` e o"""
    berco_mod._armar_berco(_SessaoFalsa())
    nosso = berco_mod.berco()
    assert nosso is not None

    criado = Path(tempfile.mkdtemp())

    assert criado.parent == nosso, "mkdtemp() nasceu FORA do berço"
    assert criado.parent != tmp_falso


def test_o_tmpdir_do_ambiente_tambem_aponta_para_o_berco(tmp_falso: Path) -> None:
    """Os 6 `tmp.<10>` medidos vieram de `mktemp` de SHELL, num subprocesso —"""
    berco_mod._armar_berco(_SessaoFalsa())
    nosso = berco_mod.berco()
    assert nosso is not None
    for var in ("TMPDIR", "TMP", "TEMP"):
        assert os.environ[var] == str(nosso)


def test_a_varredura_leva_o_berco_inteiro(
    tmp_falso: Path, sessao: _SessaoFalsa
) -> None:
    berco_mod._armar_berco(sessao)
    nosso = berco_mod.berco()
    assert nosso is not None
    (nosso / "lixo.json").write_text("{}", encoding="utf-8")
    (nosso / "sub").mkdir()
    (nosso / "sub" / "mais-lixo").write_text("x", encoding="utf-8")

    berco_mod._varrer_berco(sessao, 0)

    assert not nosso.exists()
    assert berco_mod.berco() is None


def test_arquivo_real_do_usuario_ao_lado_do_berco_nao_e_tocado(
    tmp_falso: Path, sessao: _SessaoFalsa
) -> None:
    """O CASO PERIGOSO, e o que decide se este mecanismo pode existir."""
    berco_mod._armar_berco(sessao)
    nosso = berco_mod.berco()
    assert nosso is not None

    do_usuario = tmp_falso / "Screenshot_2026-08-07_15-49-08.png"
    do_usuario.write_bytes(b"PNG-de-mentira-mas-do-usuario")
    outra = tmp_falso / "tmpzzzzzzzz"
    outra.mkdir()
    (outra / "perfil-do-usuario.json").write_text('{"name": "viajante"}', encoding="utf-8")
    parecido = tmp_falso / "hefesto-berco-de-outra-coisa"
    parecido.mkdir()
    (parecido / "importante.txt").write_text("não apague", encoding="utf-8")

    (nosso / "lixo").write_text("x", encoding="utf-8")
    berco_mod._varrer_berco(sessao, 0)

    assert not nosso.exists()
    assert do_usuario.read_bytes() == b"PNG-de-mentira-mas-do-usuario"
    assert (outra / "perfil-do-usuario.json").read_text(encoding="utf-8") == (
        '{"name": "viajante"}'
    )
    assert (parecido / "importante.txt").read_text(encoding="utf-8") == "não apague"


def test_sessao_verde_e_sem_resto_nao_imprime_nada(
    tmp_falso: Path, sessao: _SessaoFalsa, capsys: pytest.CaptureFixture[str]
) -> None:
    """Instrumento calado quando não há o que dizer — senão vira ruído."""
    berco_mod._armar_berco(sessao)
    capsys.readouterr()

    berco_mod._varrer_berco(sessao, 0)

    assert capsys.readouterr().out == ""


def test_sessao_vermelha_preserva_o_berco(
    tmp_falso: Path, sessao: _SessaoFalsa, capsys: pytest.CaptureFixture[str]
) -> None:
    """Quando a suíte cai, o que deixou pode ser prova. Guardar é barato:"""
    berco_mod._armar_berco(sessao)
    nosso = berco_mod.berco()
    assert nosso is not None
    (nosso / "pista.txt").write_text("o que sobrou", encoding="utf-8")

    sessao.exitstatus = 1
    berco_mod._varrer_berco(sessao, 1)

    assert nosso.exists()
    assert (nosso / "pista.txt").read_text(encoding="utf-8") == "o que sobrou"
    assert "o berço FICA" in capsys.readouterr().out


def test_a_conta_do_que_a_suite_deixaria_sai_no_relato(
    tmp_falso: Path, sessao: _SessaoFalsa, capsys: pytest.CaptureFixture[str]
) -> None:
    """Varrer em silêncio esconderia o defeito de origem. O relato é o que"""
    berco_mod._armar_berco(sessao)
    nosso = berco_mod.berco()
    assert nosso is not None
    for i in range(3):
        (nosso / f"vazamento{i}").mkdir()
    capsys.readouterr()

    berco_mod._varrer_berco(sessao, 0)

    saida = capsys.readouterr().out
    assert "3 entrada(s)" in saida
    assert "vazamento0" in saida


def test_pid_vivo_responde_a_verdade() -> None:
    assert berco_mod._pid_vivo(os.getpid())
    morto = _pid_morto()
    assert not berco_mod._pid_vivo(morto), "pid reciclado no meio do teste"


def test_berco_de_sessao_viva_nunca_entra_na_varredura(tmp_falso: Path) -> None:
    """A regra que impede o pior acidente possível: duas suítes rodam ao mesmo"""
    vivo = tmp_falso / f"hefesto-berco-{os.getpid()}"
    vivo.mkdir()

    assert berco_mod._bercos_orfaos(tmp_falso) == []


def test_berco_de_sessao_morta_e_varrido_na_proxima(tmp_falso: Path) -> None:
    """Sessão morta a `kill` não roda `sessionfinish` — sem esta regra o berço"""
    morto = _pid_morto()
    orfao = tmp_falso / f"hefesto-berco-{morto}"
    orfao.mkdir()
    (orfao / "resto").write_text("x", encoding="utf-8")
    vivo = tmp_falso / f"hefesto-berco-{os.getpid()}"
    vivo.mkdir()

    assert berco_mod._bercos_orfaos(tmp_falso) == [orfao]

    berco_mod._armar_berco(_SessaoFalsa())

    assert not orfao.exists()
    assert berco_mod.berco() is not None


@pytest.mark.parametrize(
    "nome",
    [
        "hefesto-berco",
        "hefesto-berco-",
        "hefesto-berco-abc",
        "hefesto-berco-12a",
        "hefesto-berco-de-outra-coisa",
        "hefesto-berco--1",
        "outra-coisa-qualquer",
    ],
)
def test_nome_que_nao_e_berco_nunca_e_alvo(tmp_falso: Path, nome: str) -> None:
    """O sufixo tem de ser dígito PURO. Um `hefesto-berco-de-outra-coisa` é"""
    assert berco_mod._pid_do_berco(nome) is None
    (tmp_falso / nome).mkdir()
    assert berco_mod._bercos_orfaos(tmp_falso) == []


def test_link_simbolico_nunca_e_seguido(tmp_falso: Path, tmp_path: Path) -> None:
    """Um link chamado `hefesto-berco-<pid morto>` apontando para a config de quem usa"""
    de_verdade = tmp_path / "config-do-usuario"
    de_verdade.mkdir()
    (de_verdade / "perfil.json").write_text("{}", encoding="utf-8")
    morto = _pid_morto()
    (tmp_falso / f"hefesto-berco-{morto}").symlink_to(de_verdade)

    assert berco_mod._bercos_orfaos(tmp_falso) == []

    berco_mod._armar_berco(_SessaoFalsa())

    assert (de_verdade / "perfil.json").exists()


def test_escotilha_desliga_o_berco(
    tmp_falso: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(berco_mod._BERCO_DESLIGADO_ENV, "1")

    berco_mod._armar_berco(_SessaoFalsa())

    assert berco_mod.berco() is None
    assert list(tmp_falso.iterdir()) == []


def test_aviso_do_que_nasceu_fora_do_berco(
    tmp_falso: Path, sessao: _SessaoFalsa, capsys: pytest.CaptureFixture[str]
) -> None:
    """A classe que o berço NÃO alcança: caminho fixo escrito à mão num teste,"""
    berco_mod._armar_berco(sessao)
    (tmp_falso / "hefesto_teste_caminho_fixo.txt").write_text("x", encoding="utf-8")
    capsys.readouterr()

    berco_mod._varrer_berco(sessao, 0)

    saida = capsys.readouterr().out
    assert "hefesto_teste_caminho_fixo.txt" in saida
    assert "não é portão" in saida
    assert sessao.exitstatus == 0, "aviso não pode reprovar a sessão"
    assert (tmp_falso / "hefesto_teste_caminho_fixo.txt").exists(), (
        "o aviso RELATA; quem apaga fora do berço é a faxina, com prova"
    )


def _berco_vivo() -> Path:
    nosso = berco_mod.berco()
    if nosso is None:
        pytest.skip(f"berço desarmado ({berco_mod._BERCO_DESLIGADO_ENV}=1)")
    return nosso


def test_o_tmp_path_do_caso_mora_na_raiz_curta(
    tmp_path: Path, request: pytest.FixtureRequest
) -> None:
    """O contrato de 03/12/2026: o `tmp_path` é `<TMPDIR da sessão>/hr-<pid>/t<N>`, irmão do
    runtime do caso e fora do berço e do basetemp do pytest, sem o nome de quem roda nem o do caso.
    MORDIDA: tire a redefinição do `tmp_path` do `tests/conftest.py`."""
    nosso = _berco_vivo()
    raiz = berco_mod._raiz_do_runtime()
    assert tmp_path.parent == raiz and re.fullmatch(r"t\d+", tmp_path.name), tmp_path
    assert raiz.name == f"{berco_mod._RUNTIME_PREFIXO}{os.getpid()}"
    assert raiz.parent == nosso.parent, "a raiz curta é irmã do berço, no TMPDIR de quem roda"
    assert nosso not in tmp_path.parents
    assert Path(os.environ["XDG_RUNTIME_DIR"]).parent == raiz
    assert tmp_path.is_dir() and tmp_path.stat().st_mode & 0o777 == 0o700
    assert request.node.name not in str(tmp_path)
    porta_da_caixa = raiz / "t99999" / "caixa" / "hefesto-dualsense4unix.sock"
    total, conta = berco_mod._GUARDA_DO_SOCKET[0].conta(str(porta_da_caixa))
    assert total <= berco_mod.TETO_DO_SOCKET - 20, conta


def test_o_tmp_path_de_cada_caso_e_novo_e_o_do_caso_de_antes_fica_ate_o_fim_da_sessao() -> None:
    um, outro = berco_mod._tmp_do_caso(), berco_mod._tmp_do_caso()
    assert um != outro and um.parent == outro.parent == berco_mod._raiz_do_runtime()
    assert um.is_dir() and outro.is_dir()


def test_a_raiz_curta_sai_inteira_mesmo_com_a_pasta_que_o_caso_fechou(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """O fim da sessão volta o `chmod` antes do `rmtree`, sem atravessar atalho. MORDIDA: troque o
    `_apagar_a_raiz_curta` do `_fechar_o_runtime` por `shutil.rmtree(raiz, ignore_errors=True)`."""
    raiz = tmp_path / "hr-1"
    fechada = raiz / "t0" / "fechada"
    (fechada / "dentro").mkdir(parents=True)
    (fechada / "dentro" / "x").write_text("x", encoding="utf-8")
    de_fora = tmp_path / "de-fora"
    de_fora.mkdir(mode=0o500)
    (raiz / "c0").mkdir()
    (raiz / "c0" / "atalho").symlink_to(de_fora)
    os.chmod(fechada / "dentro", 0o000)
    os.chmod(fechada, 0o000)
    monkeypatch.setattr(berco_mod, "_RAIZ_DO_RUNTIME", [raiz])
    berco_mod._fechar_o_runtime()
    assert not raiz.exists()
    assert de_fora.is_dir() and de_fora.stat().st_mode & 0o777 == 0o500


def _guarda_de_mentira(raiz: str, pid: int) -> Any:
    return berco_mod.GuardaDoSocketCurto(Path(raiz), pid)


def test_a_conta_do_pior_arranjo_estica_o_pid_e_usa_o_tmpdir_de_vinte() -> None:
    """MORDIDA: baixe o `PID_ESTICADO` para o tamanho do PID real, ou o `TMPDIR_DO_PIOR_ARRANJO`
    para o do `TMPDIR` de quem roda."""
    assert (berco_mod.TETO_DO_SOCKET, berco_mod.TMPDIR_DO_PIOR_ARRANJO, berco_mod.PID_ESTICADO) == (
        107, 20, 7)
    guarda = _guarda_de_mentira("/tmp/vz.abcdef", 4321)
    resto = "/hr-4321/t0/caixa/hefesto-dualsense4unix.sock"
    total, conta = guarda.conta("/tmp/vz.abcdef" + resto)
    assert total == 20 + len(resto) + 3, conta
    assert "20 do TMPDIR" in conta and "3 do PID esticado a 7 dígitos" in conta

    sem_pid = "/pytest-of-alguem/pytest-0/caso0/x.sock"
    assert guarda.conta("/tmp/vz.abcdef" + sem_pid)[0] == 20 + len(sem_pid)
    assert guarda.conta(("/tmp/vz.abcdef" + resto).encode())[0] == total, "bytes contam igual"

    comprido = "/var/tmp/uma-raiz-bem-mais-comprida"
    assert len(comprido) > 20
    assert _guarda_de_mentira(comprido, 1234567).conta(comprido + "/hr-1234567/t0/x.sock") == (
        len(comprido + "/hr-1234567/t0/x.sock"),
        f"{len(comprido)} do TMPDIR + 21 do caminho + 0 do PID esticado a 7 dígitos = "
        f"{len(comprido) + 21} bytes")

    de_fora = "/run/user/1000/outro/x.sock"
    assert guarda.conta(de_fora) == (
        len(de_fora), f"{len(de_fora)} bytes, fora do TMPDIR da sessão")
    assert guarda.conta("relativo.sock")[0] == len("relativo.sock")


def test_a_ligacao_que_passa_do_teto_no_pior_arranjo_reprova_com_o_nome_do_caso(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ligação de verdade, pela auditoria da sessão, com uma guarda própria: o caminho cabe no
    arranjo desta corrida (104 bytes) e não cabe com o PID esticado. MORDIDA: tire o `raise` da
    `GuardaDoSocketCurto` ou a contagem do PID esticado."""
    guarda = berco_mod.GuardaDoSocketCurto(tmp_path, 7)
    monkeypatch.setattr(berco_mod, "_GUARDAS", [guarda])
    pasta = tmp_path / "p-7"
    pasta.mkdir()
    longo = pasta / ("s" * (104 - len(os.fsencode(pasta)) - 1))
    assert len(os.fsencode(longo)) == 104
    curto = pasta / "c.sock"

    with socket.socket(socket.AF_UNIX) as porta:
        with pytest.raises(OSError) as recusa:
            porta.bind(str(longo))
        assert recusa.value.errno == errno.ENAMETOOLONG
        assert not longo.exists(), "a recusa veio depois de o socket nascer"
    assert len(guarda.recusas) == 1
    anotada = guarda.recusas[0]
    assert str(longo) in anotada and "6 do PID esticado a 7 dígitos" in anotada
    assert "e o teto é 107" in anotada
    assert "test_a_ligacao_que_passa_do_teto_no_pior_arranjo_reprova_com_o_nome_do_caso" in anotada

    with socket.socket(socket.AF_UNIX) as porta:
        porta.bind(str(curto))
    with socket.socket(socket.AF_UNIX) as porta:
        porta.bind("\0" + "a" * 100)
    with socket.socket(socket.AF_INET) as porta:
        porta.bind(("127.0.0.1", 0))
    assert curto.exists() and len(guarda.recusas) == 1


def test_a_guarda_do_socket_esta_armada_e_o_caso_que_a_dispara_reprova(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A guarda da sessão mora na `_GUARDAS`; o caso que a dispara reprova no fim dele (mesmo se o
    produto engoliu o `OSError`) e a recusa fora de um caso reprova a sessão. MORDIDA: tire a
    guarda do socket da `_GUARDAS` no `_armar_a_guarda_do_real`."""
    da_sessao = berco_mod._GUARDA_DO_SOCKET[0]
    assert da_sessao in berco_mod._GUARDAS and berco_mod._AUDITORIA_ARMADA
    assert da_sessao.recusas == [], da_sessao.recusas
    assert "_o_socket_do_caso_cabe_no_pior_arranjo" in request.fixturenames

    guarda = _guarda_de_mentira("/tmp/vz.abcdef", 4321)
    antes = [(guarda, len(guarda.recusas))]
    assert berco_mod._recusas_do_caso(antes) == []
    with pytest.raises(OSError):
        guarda("socket.bind", (None, "/tmp/vz.abcdef/hr-4321/t0/" + "s" * 80))
    guarda("socket.connect", (None, "/tmp/vz.abcdef/hr-4321/t0/" + "s" * 80))
    assert len(guarda.recusas) == 1
    do_caso = berco_mod._recusas_do_caso(antes)
    assert len(do_caso) == 1 and guarda.recusas == [], "a recusa do caso ficou para o fim da sessão"
    with pytest.raises(OSError):
        guarda("socket.bind", (None, "/tmp/vz.abcdef/hr-4321/t0/" + "s" * 80))

    sessao = _SessaoFalsa()
    monkeypatch.setattr(berco_mod, "_GUARDA_DO_SOCKET", [berco_mod.GuardaDoSocketCurto()])
    berco_mod._socket_no_fim_da_sessao(sessao)
    assert sessao.exitstatus == 0
    monkeypatch.setattr(berco_mod, "_GUARDA_DO_SOCKET", [guarda])
    berco_mod._socket_no_fim_da_sessao(sessao)
    assert sessao.exitstatus == 1
    saida = capsys.readouterr().out
    assert berco_mod._SOCKET_PORTAO in saida and "/tmp/vz.abcdef/hr-4321/t0/" in saida


def test_a_arvore_congelada_nasce_dentro_do_berco() -> None:
    """Os 3 `hefesto-arvore-congelada-*` achados no `/tmp` da máquina de teste em 07/08 são"""
    nosso = _berco_vivo()
    congelada = berco_mod.arvore_congelada()
    assert nosso in congelada.parents


def test_sessao_de_mentira_nao_varre_o_berco_da_sessao_viva() -> None:
    """O defeito medido em 07/08, na primeira integração deste berço."""
    nosso = _berco_vivo()

    berco_mod.pytest_sessionfinish(_SessaoFalsa(), 0)

    assert nosso.exists(), "uma Session de mentira varreu o berço da sessão viva"
    assert berco_mod.berco() == nosso
    assert tempfile.gettempdir() == str(nosso)


def test_o_home_do_usuario_nao_e_assunto_deste_mecanismo() -> None:
    """Contrato declarado: o berço mexe em `/tmp`, e o `$HOME` fica com o"""
    nosso = _berco_vivo()
    lar = Path(os.path.expanduser("~")).resolve()
    assert lar not in nosso.parents
    assert nosso.resolve() != lar


def test_a_suite_viva_nao_deixou_alvo_de_faxina_no_tmp_real() -> None:
    """O portão de verdade desta leva: com o berço armado, uma sessão desta"""
    nosso = _berco_vivo()
    faxina = _carregar_faxina()
    raiz = nosso.parent
    nascimento = nosso.stat().st_mtime

    alvos, _recusas, _relato = faxina.recolher(raiz, 3600.0, nascimento)
    recentes = [a.caminho.name for a in alvos if a.caminho.stat().st_mtime > nascimento]

    assert recentes == [], (
        "esta sessão criou lixo de teste FORA do berço: " f"{recentes}"
    )


def _carregar_faxina() -> Any:
    """Importa `scripts/faxina-de-testes.py`, que tem hífen no nome."""
    import importlib.util

    ja = sys.modules.get("faxina_de_testes")
    if ja is not None:
        return ja
    raiz = Path(__file__).resolve().parents[2]
    caminho = raiz / "scripts" / "faxina-de-testes.py"
    spec = importlib.util.spec_from_file_location("faxina_de_testes", caminho)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["faxina_de_testes"] = modulo
    spec.loader.exec_module(modulo)
    return modulo
