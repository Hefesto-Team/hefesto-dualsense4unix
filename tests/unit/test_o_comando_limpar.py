from pathlib import Path

import pytest

from hefesto_dualsense4unix.cli import cmd_limpar
from hefesto_dualsense4unix.utils import o_que_se_baixa as tabela


@pytest.fixture(autouse=True)
def lar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    casa = tmp_path / "casa"
    for var, sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_STATE_HOME", ".local/state"),
                     ("XDG_CACHE_HOME", ".cache"), ("XDG_DATA_HOME", ".local/share")):
        (casa / sub).mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(var, str(casa / sub))
    monkeypatch.setenv("HOME", str(casa))
    (tmp_path / "proc").mkdir()
    monkeypatch.setenv("HEFESTO_RAIZ_PROC", str(tmp_path / "proc"))
    return casa


def _cache(lar: Path) -> Path:
    return lar / ".cache" / "hefesto-dualsense4unix"


def _sobra() -> str:
    return next(b.caminho for b in tabela.BAIXADOS if b.raiz == "cache" and b.sobra)


def _fica() -> str:
    return next(b.caminho for b in tabela.BAIXADOS
                if b.raiz == "cache" and not b.sobra and b.caminho.endswith("-backport"))


def _montar(lar: Path) -> tuple[Path, Path]:
    sobra, fica = _cache(lar) / _sobra(), _cache(lar) / _fica()
    for pasta in (sobra, fica):
        pasta.mkdir(parents=True)
        (pasta / "arquivo").write_bytes(b"x" * 2_097_152)
    return sobra, fica


def test_o_seco_mostra_o_tamanho_e_nao_apaga(lar: Path, capsys: pytest.CaptureFixture[str]) -> None:
    sobra, fica = _montar(lar)
    cmd_limpar.limpar_cmd(seco=True)
    saida = capsys.readouterr().out
    assert str(sobra) in saida and "2 MB" in saida and str(fica) not in saida
    assert (sobra / "arquivo").is_file() and (fica / "arquivo").is_file()


def test_o_limpar_apaga_a_sobra_e_deixa_o_que_o_produto_le(lar: Path) -> None:
    sobra, fica = _montar(lar)
    cmd_limpar.limpar_cmd(seco=False)
    assert not sobra.exists()
    assert (fica / "arquivo").is_file()


def test_o_atalho_para_fora_do_cache_nao_se_segue(lar: Path, tmp_path: Path,
                                                  capsys: pytest.CaptureFixture[str]) -> None:
    fora = tmp_path / "documentos"
    fora.mkdir()
    (fora / "carta.txt").write_text("x", encoding="utf-8")
    fica = _cache(lar) / _fica()
    fica.mkdir(parents=True)
    (fica / "arquivo").write_bytes(b"x")
    sobras = [b.caminho for b in tabela.BAIXADOS if b.raiz == "cache" and b.sobra]
    (_cache(lar) / sobras[0]).symlink_to(fora)
    (_cache(lar) / sobras[1]).symlink_to(fica)
    cmd_limpar.limpar_cmd(seco=False)
    assert (fora / "carta.txt").is_file() and (fica / "arquivo").is_file()
    assert "Nada a limpar." in capsys.readouterr().out


def test_a_sobra_vazia_tambem_sai(lar: Path, capsys: pytest.CaptureFixture[str]) -> None:
    sobra = _cache(lar) / _sobra()
    sobra.mkdir(parents=True)
    cmd_limpar.limpar_cmd(seco=False)
    assert not sobra.exists()
    assert "Nada a limpar." not in capsys.readouterr().out


def test_sem_sobra_o_comando_diz_que_nao_ha_nada(capsys: pytest.CaptureFixture[str]) -> None:
    cmd_limpar.limpar_cmd(seco=False)
    assert "Nada a limpar." in capsys.readouterr().out


def _processo(proc: Path, pid: int, *, cwd: Path | None = None, args: tuple[str, ...] = ()) -> None:
    pasta = proc / str(pid)
    pasta.mkdir()
    (pasta / "cmdline").write_bytes("\0".join(args).encode() + b"\0")
    if cwd is not None:
        (pasta / "cwd").symlink_to(cwd)


@pytest.mark.parametrize("como", ["cwd", "citada", "construtor"])
def test_a_obra_que_uma_compilacao_usa_fica_e_o_comando_diz(
        lar: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], como: str) -> None:
    obra = next(b for b in tabela.BAIXADOS if b.raiz == "cache" and b.sobra and b.caminho.endswith("-obra"))
    alvo = _cache(lar) / obra.caminho
    (alvo / "build").mkdir(parents=True)
    (alvo / "build" / "x.o").write_bytes(b"x")
    outra = next(_cache(lar) / b.caminho for b in tabela.BAIXADOS
                 if b.raiz == "cache" and b.sobra and Path(b.baixa[0]).name != Path(obra.baixa[0]).name)
    outra.mkdir(parents=True)
    proc = tmp_path / "proc"
    _processo(proc, 1, cwd=tmp_path, args=("ls", f"{outra.resolve()}-vizinha"))
    if como == "cwd":
        _processo(proc, 4242, cwd=alvo.resolve() / "build", args=("ninja",))
    elif como == "citada":
        _processo(proc, 4242, cwd=tmp_path, args=("meson", "setup", f"--prefix={alvo.resolve()}/destino"))
        _processo(proc, 4243, cwd=tmp_path, args=("tar", "-xf", "x.tar", "-C", str(alvo.resolve())))
    else:
        _processo(proc, 4242, args=("bash", obra.baixa[0], "--revisao", "3"))
    cmd_limpar.limpar_cmd(seco=False)
    saida = capsys.readouterr().out
    assert (alvo / "build" / "x.o").is_file()
    assert f"{alvo.resolve()} fica: uma compilação está usando a pasta." in saida
    assert not outra.exists()
