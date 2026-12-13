from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo
from hefesto_dualsense4unix.integrations import proton_pin as pp
from tests.unit import test_o_pin_do_proton_alcanca_todo_jogo as irmao
from tests.unit.apoio_o_pino_chega_a_qualquer_computador import (  # noqa: F401
    PINO,
    _pino_na,
    _steam_de_verdade,
    trava_da_rede,
)
from tests.unit.test_o_proton_novo_so_entra_se_passar import _proton_de_mentira

lar = irmao.lar
conf = irmao.conf
_apontar = irmao._apontar
NATIVO = ".local/share/bottles"
FLATPAK = ".var/app/com.usebottles.bottles/data/bottles"
VELHO = "GE-Proton9-20"
SODA = "soda-7.0-9"
ABERTO = "o Bottles está aberto: o Proton fixado entra quando ele fechar"
(DE_FABRICA,) = (f for f in censo.SEM_CARTAO if f.bloco.chave == "bottles")


def _runners(casa: Path) -> Path:
    _proton_de_mentira(casa / "runners" / VELHO)
    (casa / "runners" / SODA / "bin").mkdir(parents=True)
    (casa / "runners" / SODA / "bin" / "wine").write_text("#!/bin/sh\n", encoding="utf-8")
    return casa / "runners"


def _garrafa(casa: Path, pasta: str, runner: str, nome: str = "") -> Path:
    arquivo = casa / "bottles" / pasta / "bottle.yml"
    arquivo.parent.mkdir(parents=True)
    arquivo.write_text(
        "Arch: win64\nDXVK: dxvk-2.3\nEnvironment: Gaming\n"
        f"Name: {nome or pasta}\nPath: {pasta}\nRunner: {runner}\nWindows: win10\n",
        encoding="utf-8")
    return arquivo


def _runner(arquivo: Path) -> str:
    return next(linha.split(":", 1)[1].strip()
                for linha in arquivo.read_text(encoding="utf-8").splitlines()
                if linha.startswith("Runner:"))


@pytest.mark.parametrize("rel", [NATIVO, FLATPAK], ids=["nativo", "flatpak"])
def test_a_garrafa_pelo_proton_vai_ao_pino_na_runners_da_casa(
        lar: Path, conf: dict[str, str], rel: str) -> None:
    _pino_na(_steam_de_verdade(lar))
    casa = lar / rel
    runners = _runners(casa)
    arquivo = _garrafa(casa, "Jogo-Velho", VELHO, "Jogo Velho")
    antes = arquivo.read_text(encoding="utf-8")

    feito = _apontar(lar, conf)

    assert _runner(arquivo) == PINO
    assert pp.pinned_proton_installed(PINO, runners), "o pino não chegou à runners/ da casa"
    assert arquivo.read_text(encoding="utf-8") == antes.replace(f"Runner: {VELHO}",
                                                               f"Runner: {PINO}")
    assert feito.reescritas == 1 and feito.fora == ()
    assert list(arquivo.parent.glob("bottle.yml.bak.hefesto-proton-*"))
    assert "Bottles" in pp.quem_usa_o_proton(lar)


def test_a_garrafa_pelo_wine_fica_e_e_dita_sem_extrair_o_pino(
        lar: Path, conf: dict[str, str]) -> None:
    _pino_na(_steam_de_verdade(lar))
    casa = lar / NATIVO
    runners = _runners(casa)
    arquivo = _garrafa(casa, "Pelo-Wine", SODA, "Um Programa")
    sistema = _garrafa(casa, "Do-Sistema", "sys-wine-9.0")
    antes = (arquivo.read_bytes(), sistema.read_bytes())

    feito = _apontar(lar, conf)

    assert (arquivo.read_bytes(), sistema.read_bytes()) == antes
    assert feito.reescritas == 0
    assert feito.fora == (censo.ForaDoPino("bottles", "Do-Sistema", censo.PORQUE_PELO_WINE),
                          censo.ForaDoPino("bottles", "Um Programa", censo.PORQUE_PELO_WINE))
    assert not pp.pinned_proton_installed(PINO, runners), (
        "a casa só com garrafa do Wine ganhou o Proton inteiro no disco")


@pytest.mark.parametrize(("nome", "dito"), [
    ("Meu\u00a0Jogo", "Meu Jogo"), ("Dois \U0001f3ae\u200d\U0001f579", "Dois \U0001f3ae \U0001f579"),
    ("L" * 230, "L" * 200)], ids=["espaco-duro", "emoji-composto", "longo"])
def test_a_garrafa_de_nome_incomum_e_dita_pelo_nome_e_nao_vira_o_lancador_inteiro(
        lar: Path, conf: dict[str, str], nome: str, dito: str) -> None:
    _runners(lar / NATIVO)
    _garrafa(lar / NATIVO, "Incomum", SODA, nome)

    assert _apontar(lar, conf).fora == (
        censo.ForaDoPino("bottles", dito, censo.PORQUE_PELO_WINE),)


def test_o_runner_que_nao_se_olha_nao_segura_as_outras_garrafas(
        lar: Path, conf: dict[str, str]) -> None:
    for rel in (FLATPAK, NATIVO):
        _runners(lar / rel)
    torta = _garrafa(lar / FLATPAK, "Torta", "r" * 300)
    arquivos = [_garrafa(lar / rel, "Jogo-Velho", VELHO) for rel in (FLATPAK, NATIVO)]
    antes = torta.read_bytes()

    assert _apontar(lar, conf) == censo.FixadoNoLancador(
        2, (censo.ForaDoPino("bottles", "Torta", censo.PORQUE_ILEGIVEL),))
    assert [_runner(a) for a in arquivos] == [PINO, PINO] and torta.read_bytes() == antes


def test_o_segundo_lancadores_nao_reescreve_nada(
        lar: Path, conf: dict[str, str], tmp_path: Path) -> None:
    casa = lar / FLATPAK
    _runners(casa)
    arquivo = _garrafa(casa, "Jogo-Velho", VELHO)
    arquivo_conf = tmp_path / "proton-pin.conf"
    arquivo_conf.write_text("".join(f"{k}={v}\n" for k, v in conf.items()), encoding="utf-8")
    argv = ["--lancadores", "--conf", str(arquivo_conf)]

    assert pp.main(argv) == 0
    depois_da_primeira = arquivo.read_bytes(), arquivo.stat().st_ino
    copias = sorted(arquivo.parent.glob("bottle.yml.bak.*"))
    assert _runner(arquivo) == PINO

    assert pp.main(argv) == 0
    assert (arquivo.read_bytes(), arquivo.stat().st_ino) == depois_da_primeira
    assert sorted(arquivo.parent.glob("bottle.yml.bak.*")) == copias
    assert _apontar(lar, conf).reescritas == 0


def test_o_bottles_aberto_nao_e_escrito_e_e_dito(
        lar: Path, conf: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> None:
    _pino_na(_steam_de_verdade(lar))
    casa = lar / NATIVO
    _runners(casa)
    arquivo = _garrafa(casa, "Jogo-Velho", VELHO)
    antes = arquivo.read_bytes()
    monkeypatch.setattr(censo, "programa_aberto", lambda comandos: "bottles" in comandos)

    feito = _apontar(lar, conf)

    assert arquivo.read_bytes() == antes and feito.reescritas == 0
    assert feito.fora == (censo.ForaDoPino("bottles", "", ABERTO),
                          censo.ForaDoPino("bottles", "Jogo-Velho", censo.PORQUE_AINDA_NAO))


def test_so_medir_nao_escreve_nem_extrai(lar: Path, conf: dict[str, str]) -> None:
    casa = lar / NATIVO
    runners = _runners(casa)
    arquivo = _garrafa(casa, "Jogo-Velho", VELHO)
    _garrafa(casa, "Pelo-Wine", SODA)
    antes = arquivo.read_bytes()

    medida = _apontar(lar, conf, escrever=False)

    assert arquivo.read_bytes() == antes
    assert not pp.pinned_proton_installed(PINO, runners)
    assert medida.fora == (censo.ForaDoPino("bottles", "", censo.PORQUE_SEM_O_PINO),
                           censo.ForaDoPino("bottles", "Pelo-Wine", censo.PORQUE_PELO_WINE))

    _proton_de_mentira(runners / PINO)
    medida = _apontar(lar, conf, escrever=False)

    assert arquivo.read_bytes() == antes and medida.reescritas == 0
    assert censo.ForaDoPino("bottles", "Jogo-Velho", censo.PORQUE_AINDA_NAO) in medida.fora


def test_o_runner_entre_aspas_e_o_runner_que_saiu_do_disco(
        lar: Path, conf: dict[str, str]) -> None:
    casa = lar / NATIVO
    _runners(casa)
    aspas = _garrafa(casa, "Aspas", f"'{VELHO}'", "'Com Aspas'")
    sumiu = _garrafa(casa, "Sumiu", "GE-Proton8-1")
    wine_ge = _garrafa(casa, "Wine-GE", "wine-ge-proton8-26")
    antes = wine_ge.read_bytes()
    quebrada = casa / "bottles" / "Quebrada" / "bottle.yml"
    quebrada.parent.mkdir(parents=True)
    quebrada.write_text("Name: Quebrada\nArch: win64\n", encoding="utf-8")

    feito = _apontar(lar, conf)

    assert _runner(aspas) == PINO and _runner(sumiu) == PINO
    assert wine_ge.read_bytes() == antes, "o Wine-GE que saiu do disco virou Proton"
    assert feito.reescritas == 2
    assert feito.fora == (censo.ForaDoPino("bottles", "Quebrada", censo.PORQUE_ILEGIVEL),
                          censo.ForaDoPino("bottles", "Wine-GE", censo.PORQUE_PELO_WINE))


@pytest.mark.parametrize(("argv", "aberto"), [
    (["/usr/bin/bottles"], True),
    (["/usr/bin/python3", "/app/bin/bottles"], True),
    (["/usr/bin/python3", "-sP", "/usr/bin/bottles", "--no-update"], True),
    (["vim", "bottles"], False),
    (["/usr/bin/python3", "-m", "http.server", "bottles"], False),
    (["/usr/bin/bottles-cli", "list"], False),
], ids=["nativo", "script", "script-com-opcao", "outro-programa", "outro-script", "a-cli"])
def test_o_bottles_aberto_e_o_processo_do_bottles(
        tmp_path: Path, argv: list[str], aberto: bool) -> None:
    proc = tmp_path / "proc"
    (proc / "self").mkdir(parents=True)
    (proc / "41").mkdir()
    (proc / "41" / "status").write_text(f"Uid:\t{os.getuid()}\n", encoding="utf-8")
    (proc / "41" / "cmdline").write_bytes(b"\0".join(a.encode() for a in argv) + b"\0")
    assert censo.programa_aberto(DE_FABRICA.bloco.comandos, proc) is aberto


def test_as_duas_casas_com_o_bottles_aberto_ganham_o_proton_e_esperam(
        lar: Path, conf: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> None:
    arquivos = []
    for rel in (FLATPAK, NATIVO):
        _runners(lar / rel)
        arquivos.append(_garrafa(lar / rel, "Jogo-Velho", VELHO))
    monkeypatch.setattr(censo, "programa_aberto", lambda comandos: "bottles" in comandos)

    feito = _apontar(lar, conf)

    assert [_runner(a) for a in arquivos] == [VELHO, VELHO]
    assert all(pp.pinned_proton_installed(PINO, lar / rel / "runners") for rel in (FLATPAK, NATIVO))
    assert feito.fora == (censo.ForaDoPino("bottles", "", ABERTO),
                          censo.ForaDoPino("bottles", "Jogo-Velho", censo.PORQUE_AINDA_NAO)) * 2

    monkeypatch.setattr(censo, "programa_aberto", lambda comandos: False)
    assert _apontar(lar, conf) == censo.FixadoNoLancador(2, ())
    assert [_runner(a) for a in arquivos] == [PINO, PINO]


def test_o_ge_mais_novo_da_runners_e_o_pino_da_casa(lar: Path, conf: dict[str, str]) -> None:
    casa = lar / NATIVO
    _runners(casa)
    _proton_de_mentira(casa / "runners" / irmao.MAIS_NOVO)
    fica = _garrafa(casa, "Fica", irmao.MAIS_NOVO)
    sobe = _garrafa(casa, "Sobe", VELHO)

    feito = _apontar(lar, conf)

    assert (_runner(fica), _runner(sobe)) == (irmao.MAIS_NOVO, irmao.MAIS_NOVO)
    assert feito == censo.FixadoNoLancador(1, ())


def test_sem_python_no_path_e_com_a_casa_noutro_disco_a_garrafa_tambem_vai_ao_pino(
        lar: Path, conf: dict[str, str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    disco = tmp_path / "disco de jogos é meu" / "bottles"
    _runners(disco)
    arquivo = _garrafa(disco, "Jogo é bom", VELHO)
    (lar / NATIVO).parent.mkdir(parents=True)
    (lar / NATIVO).symlink_to(disco)
    monkeypatch.setenv("PATH", str(tmp_path / "vazio"))

    assert _apontar(lar, conf).reescritas == 1
    assert _runner(arquivo) == PINO


def _outro_de_fabrica(raiz: Path) -> tuple[censo.LancadorDeFabrica, ...]:
    pasta = raiz / "mods/de_fabrica/frascos"
    pasta.mkdir(parents=True)
    (raiz / "utils").symlink_to(Path(censo.__file__).resolve().parents[1] / "utils")
    for nome in ("fixador.py", censo.NOME_DO_MANIFESTO):
        texto = (censo.PASTA_DE_FABRICA / "bottles" / nome).read_text(encoding="utf-8")
        (pasta / nome).write_text(texto.replace("bottles", "frascos").replace(
            "Bottles", "Frascos"), encoding="utf-8")
    return censo.lancadores_de_fabrica(pasta.parent)


def test_outro_lancador_de_fabrica_se_fixa_pela_mesma_porta_sem_o_nucleo_saber_o_nome(
        lar: Path, conf: dict[str, str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(censo, "SEM_CARTAO", _outro_de_fabrica(tmp_path / "pacote"))
    _runners(lar / NATIVO)
    do_bottles = _garrafa(lar / NATIVO, "Jogo", VELHO)
    casa = lar / ".local/share/frascos"
    _runners(casa)
    (casa / "bottles").mkdir()
    shutil.move(_garrafa(casa, "Jogo", VELHO).parents[1], casa / "frascos")
    _garrafa(casa, "Programa", SODA)
    shutil.move(casa / "bottles/Programa", casa / "frascos/Programa")

    feito = _apontar(lar, conf)

    assert _runner(casa / "frascos/Jogo/bottle.yml") == PINO
    assert feito == censo.FixadoNoLancador(
        1, (censo.ForaDoPino("frascos", "Programa", censo.PORQUE_PELO_WINE),))
    assert pp.quem_usa_o_proton(lar) == ("Frascos",)
    assert _runner(do_bottles) == VELHO, "o núcleo fixou o Bottles sem a extensão de fábrica dele"


@pytest.mark.parametrize(("campo", "valor"), [
    ("cartao", "sim"), ("proton_em", []), ("proton_em", [".local/share/outra/runners"]),
    ("proton_em", ".local/share/bottles/runners"), ("fixador", None)])
def test_o_manifesto_de_fabrica_torto_se_recusa(campo: str, valor: object) -> None:
    bloco = json.loads((censo.PASTA_DE_FABRICA / "bottles" / censo.NOME_DO_MANIFESTO).read_text(
        encoding="utf-8"))["lancador"]
    censo._lancador_de_fabrica("bottles", bloco, Path("/x"))
    torto = {k: v for k, v in {**bloco, campo: valor}.items() if v is not None}
    with pytest.raises(ValueError, match="cartao" if campo == "cartao" else "proton_em"):
        censo._lancador_de_fabrica("bottles", torto, Path("/x"))


def _atalho(pasta: Path, nome: str, exec_: str, *extra: str) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / f"{nome}.desktop").write_text(
        "\n".join(("[Desktop Entry]", "Type=Application", f"Name={nome.title()}",
                   f"Exec={exec_}", "Categories=Game;", *extra)) + "\n", encoding="utf-8")


def test_o_atalho_do_umu_avulso_e_dito_e_o_de_outro_programa_nao(
        lar: Path, conf: dict[str, str]) -> None:
    _pino_na(_steam_de_verdade(lar))
    meus = lar / ".local/share/applications"
    sistema = lar / "sistema/applications"
    _atalho(meus, "corrida", "env PROTONPATH=GE-Proton WINEPREFIX=/p umu-run /p/corrida.exe")
    _atalho(meus, "pelo-caminho", "/usr/bin/umu-run /p/jogo.exe")
    _atalho(meus, "do-lutris", "lutris lutris:rungameid/7")
    _atalho(meus, "escondido", "umu-run /p/x.exe", "Hidden=true")
    _atalho(sistema, "escondido", "umu-run /p/x.exe")
    _atalho(sistema, "parecido", "meu-umu-runner /p/x.exe")
    _atalho(sistema, "de-fora", "umu-run /p/de-fora.exe")

    feito = _apontar(lar, conf)

    assert feito.fora == (censo.ForaDoPino("umu", "Corrida", censo.PORQUE_UMU_AVULSO),
                          censo.ForaDoPino("umu", "Pelo-Caminho", censo.PORQUE_UMU_AVULSO))
    assert "umu" in pp.quem_usa_o_proton(lar)
    assert censo.atalhos_do_umu_avulso() == ("Corrida", "Pelo-Caminho", "De-Fora"), (
        "sem o lar, as pastas do XDG da máquina contam, e o atalho escondido do usuário vence")


def test_sem_bottles_nem_umu_nada_muda(lar: Path, conf: dict[str, str]) -> None:
    _pino_na(_steam_de_verdade(lar))
    feito = _apontar(lar, conf)
    assert feito == censo.FixadoNoLancador()
    assert pp.quem_usa_o_proton(lar) == ("Steam",)


def test_o_bottles_e_o_umu_sem_cartao_aparecem_na_linha_outros(
        lar: Path, conf: dict[str, str]) -> None:
    from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
    from hefesto_dualsense4unix.interface import desenho_dos_lancadores as desenho
    from hefesto_dualsense4unix.interface.pacotes import a07_lancadores as a07

    _pino_na(_steam_de_verdade(lar))
    casa = lar / NATIVO
    _runners(casa)
    _garrafa(casa, "Pelo-Wine", SODA, "Minha garrafa")
    _atalho(lar / ".local/share/applications", "jogo", "umu-run /p/jogo.exe")

    fora = a07._fora_do_pino()
    lida = desenho.Leitura(do_disco=desenho.DoDisco(fora_do_pino=fora))
    cartoes = desenho.cartoes(lida)
    fila = a07._fila_de(cartoes, outros=desenho.os_outros(lida, cartoes))
    linha = exp.fila_html(fila[-1])
    na_aba = a07._resposta(lida)["blocos"][".lanc-fila"]

    assert {chave for chave, _ in fora} == {"bottles", "umu"}
    assert not {"bottles", "umu"} & {c.chave for c in cartoes}
    assert fila[-1].chave == "outros" and fila[-1].avulsa
    assert 'data-lancador="outros"' in linha and ">2 fora do Proton fixado<" in linha
    assert f"Minha garrafa (Bottles): {censo.PORQUE_PELO_WINE}" in linha
    assert f"Jogo (umu-run): {censo.PORQUE_UMU_AVULSO}" in linha
    assert "btn" not in linha and "data-gesto" not in linha, "a linha «Outros» não tem botões"
    assert 'tabindex="0"' in linha, "sem botões, a dica só se alcança pelo teclado se o selo foca"
    assert linha in na_aba, "a aba não pinta a linha «Outros» que a fila monta"


def test_sem_nada_de_fora_nao_ha_linha_outros_e_o_exemplo_e_o_que_o_produto_pinta() -> None:
    from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
    from hefesto_dualsense4unix.interface import desenho_dos_lancadores as desenho
    from hefesto_dualsense4unix.interface.pacotes import a07_lancadores as a07

    cartoes = desenho.cartoes(None)
    assert desenho.os_outros(None, cartoes) is None
    assert [f.chave for f in a07._fila_de(cartoes)] == [c.chave for c in cartoes]
    exemplo = next(f for f in exp.LANCADORES if f.chave == "outros")
    assert exemplo.fora_do_pino == desenho.fora_do_pino_html(
        (("Minha garrafa (Bottles)", censo.PORQUE_PELO_WINE),
         ("Jogo do atalho (umu-run)", censo.PORQUE_UMU_AVULSO)), avulsa=True)


def test_quem_virou_extensao_sem_te_la_entra_em_outros_pelo_nome_da_fila() -> None:
    from hefesto_dualsense4unix.interface import desenho_dos_lancadores as desenho

    lida = desenho.Leitura(
        do_disco=desenho.DoDisco(fora_do_pino=(("lutris", (("", censo.PORQUE_SEM_A_EXTENSAO),)),)),
        viraram_extensao=(("lutris", "Lutris", "https://example.invalid/hefesto-mod-lutris"),))
    outros = desenho.os_outros(lida, desenho.cartoes(lida))

    assert outros is not None
    assert f"Lutris: {censo.PORQUE_SEM_A_EXTENSAO}" in outros.fora_do_pino
    assert "lutris:" not in outros.fora_do_pino, "a dica não mostra a chave crua do lançador"
