from __future__ import annotations

import csv
import io
import json
import sys
from dataclasses import replace
from pathlib import Path

import pytest

CASA_RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CASA_RAIZ / "scripts"))

from bancada import contrato, defeitos, mapa
from bancada.contrato import Aparelho, Cenario, Espera, MAPA, Passo, ler_cenario


MAPA_CRUZ = mapa.Coisa("botao.cross", "entrada", "x.py", ("cabo", "radio"), ("dualsense", "xbox"))
MAPA_TUDO = mapa.Pecas(frozenset({"controle.botao", "servico.modo"}), frozenset({"jogo.botao", "ipc.modo"}))
MAPA_XBOX = (Passo("servico.modo", None, {"modo": "xbox"}), Espera("ipc.modo", None, "xbox"))
MAPA_MESA = (Aparelho(1), Aparelho(2, "radio"))


@pytest.fixture(scope="module")
def mapa_coisas() -> list[mapa.Coisa]:
    return mapa.fonte()


def _mapa_aperta(em: int | None = 1, botao: str = "cross") -> Passo:
    return Passo("controle.botao", em, {"botao": botao})


def _mapa_cenario(*roteiro: Passo | Espera, nivel: str = "kernel", prova: tuple[str, ...] = ("botao.cross",)) -> Cenario:
    return Cenario("um", prova, nivel, MAPA_MESA, roteiro)


def _mapa_provados(*roteiro: Passo | Espera, **mais: str) -> set[tuple[str, str]]:
    regra = mapa.regra_de(MAPA_CRUZ)
    assert regra is not None
    return mapa.pares_provados(MAPA_CRUZ, regra, _mapa_cenario(*roteiro, **mais))


def test_mapa_o_da_arvore_e_o_da_fonte(mapa_coisas: list[mapa.Coisa]) -> None:
    assert mapa.conferir(mapa_coisas)[0] == []


def test_mapa_cada_lista_do_produto_chega_ao_mapa(mapa_coisas: list[mapa.Coisa]) -> None:
    from hefesto_dualsense4unix.core.evdev_reader import BOTOES_DO_EDGE, BOTOES_DO_LEITOR
    from hefesto_dualsense4unix.core.modos import MODOS
    from hefesto_dualsense4unix.core.trigger_effects import PRESET_FACTORIES
    from hefesto_dualsense4unix.mods.porta import METODOS_DA_PORTA

    chaves = {c.chave for c in mapa_coisas}
    pedidas = {*(f"botao.{b}" for b in (*BOTOES_DO_LEITOR.values(), *BOTOES_DO_EDGE.values())),
               *(f"modo.{m.chave}" for m in MODOS), *(f"efeito.gatilho.{g}" for g in PRESET_FACTORIES),
               *(f"porta.{m}" for m in METODOS_DA_PORTA), "ipc.daemon.state_full", "tela.05-vibracao.parar",
               "tela.todas.menu-desligar", "bandeja.sair", "cli.daemon.start", "maquina.suspende"}
    assert pedidas <= chaves
    assert {c.classe for c in mapa_coisas} == set(mapa.ORDEM)


def test_mapa_o_que_nasce_sem_regra_ou_some_da_fonte_reprova() -> None:
    nova = mapa.Coisa("coisa.nova", "entrada", "x.py")
    linhas, descoberto, sem_corrida = mapa.montar([MAPA_CRUZ, nova], [], MAPA_TUDO)
    assert descoberto == sem_corrida == 5
    assert [r.split(":")[0] for r in mapa.ruins_das_linhas(linhas)] == ["coisa.nova"]
    velho = mapa.em_csv(linhas)
    assert mapa.ruins_do_arquivo(linhas, velho) == []
    assert "botao.cross: está no mapa e saiu da fonte" in mapa.ruins_do_arquivo(linhas[1:], velho)
    assert "coisa.nova: está na fonte e não no mapa" in mapa.ruins_do_arquivo(linhas, mapa.em_csv(linhas[:1]))


def test_mapa_o_evento_sem_a_ancora_para_o_gerador(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mapa, "EVENTOS_DA_MAQUINA", (("x", "core/events.py", "trecho que nunca existiu"),))
    with pytest.raises(SystemExit, match="perdeu a âncora"):
        list(mapa._da_maquina())


def test_mapa_a_conta_dos_controles_se_le_depois_da_troca_de_modo() -> None:
    velhas, trocas = [], 0
    for cenario in (ler_cenario(a) for a in sorted((CASA_RAIZ / "scripts/bancada/cenarios").glob("*.json"))):
        aberto = trocou = False
        for item in cenario.roteiro:
            if isinstance(item, Passo):
                aberto = item.faz == "jogo.abre" or (aberto and item.faz != "jogo.fecha")
                trocas += item.faz == "servico.modo" and aberto
                trocou = item.faz == "servico.modo" and aberto
            elif trocou and item.canal == "jogo.le":
                velhas.append(cenario.id)
    assert trocas and not velhas, f"a espera aceita a conta de antes da troca: {sorted(set(velhas))}"


@pytest.mark.parametrize("ordem", ["conferir", "gerar"])
@pytest.mark.parametrize("passo", [-1, 0, 1])
def test_mapa_a_catraca_so_desce(
        ordem: str, passo: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    um = _mapa_cenario(_mapa_aperta(), Espera("jogo.botao", 1, "cross"))
    linhas, descoberto, sem_corrida = mapa.montar([MAPA_CRUZ], [um], MAPA_TUDO, {})
    assert (descoberto, sem_corrida) == (3, 4)
    (tmp_path / "mapa.csv").write_text(mapa.em_csv(linhas), encoding="utf-8")
    for nome, vale in {"MAPA": tmp_path / "mapa.csv", "PASSOS": tmp_path / "sem-passos.csv", "RECIBOS": tmp_path / "recibos",
                       "ROTULOS": tmp_path / "sem-rotulos.csv", "TETO_DESCOBERTO": 3 - passo, "TETO_SEM_CORRIDA": 4 - passo}.items():
        monkeypatch.setattr(mapa, nome, vale)
    for nome, faz in {"fonte": lambda: [MAPA_CRUZ], "ler_cenarios": lambda: ([um], []), "pecas": lambda: MAPA_TUDO,
                      "ler_recibos": lambda _: {}, "somas_dos_cenarios": lambda: {"um": "hoje"}, "ruins_dos_estimulos": lambda _: []}.items():
        monkeypatch.setattr(mapa, nome, faz)
    rc, dito = mapa.main([ordem]), capsys.readouterr().out
    assert rc == int(ordem == "conferir" and passo > 0)
    assert ("3 descobertos, o teto é 2" in dito, "4 sem corrida, o teto é 3" in dito) == (passo > 0, passo > 0)
    folgas = ["o TETO_DESCOBERTO pode descer de 4 para 3", "o TETO_SEM_CORRIDA pode descer de 5 para 4"]
    assert [linha for linha in dito.splitlines() if "pode descer" in linha] == (folgas if passo < 0 else [])


@pytest.mark.parametrize("estado, soma, falta, sem_corrida", [
    ("", "", "sem corrida em dualsense cabo", 4), ("reprovou", "hoje", "sem corrida em dualsense cabo", 4),
    ("passou", "ontem", "a corrida é de outro conteúdo em dualsense cabo", 4), ("passou", "hoje", "", 3)])
def test_mapa_so_a_corrida_que_passou_com_o_conteudo_de_hoje_conta(
        estado: str, soma: str, falta: str, sem_corrida: int) -> None:
    um = _mapa_cenario(_mapa_aperta(), Espera("jogo.botao", 1, "cross"))
    recibo = {"estado": estado, "soma": soma, "onde": "simulado"}
    recibos = {("um", "depois"): recibo, ("um", "antes"): {**recibo, "estado": "passou", "soma": "hoje"}} if estado else {}
    corridas = mapa.corridas_de(recibos, {"um": "hoje"})
    linhas, descoberto, sem = mapa.montar([MAPA_CRUZ], [um], MAPA_TUDO, corridas)
    assert (descoberto, sem) == (3, sem_corrida)
    assert linhas[0]["falta"].split("; ")[1:] == ([falta] if falta else [])


MAPA_DEPOIS = {"soma": "hoje", "estado": "passou", "voltas": "3", "data": "2026-12-29", "onde": "simulado", "kernel": "7.2.15-a"}
MAPA_APARELHO = {**MAPA_DEPOIS, "produto": "modelo", "data": "2026-12-20", "onde": "gravador", "firmware": "0x0630",
                 "kernel": "7.2.9-b"}


def _mapa_feitos(*recibos: tuple[str, str, dict[str, str]]) -> contrato.Recibos:
    return {(nome, lado): {**dict.fromkeys(contrato.COLUNAS_DO_RECIBO, ""), **recibo, "cenario": nome, "lado": lado}
            for nome, lado, recibo in recibos}


def _mapa_estados(monkeypatch: pytest.MonkeyPatch, *recibos: tuple[str, str, dict[str, str]],
                  coisa: mapa.Coisa = MAPA_CRUZ) -> tuple[str, str, str]:
    monkeypatch.setattr(mapa, "soma_do_modelo", lambda: "modelo")
    ve = Espera("jogo.botao", 1, "cross")
    um = _mapa_cenario(_mapa_aperta(), ve, *MAPA_XBOX, _mapa_aperta(), ve)
    todos = [um, replace(um, id="dois", prova=("X-01",)),
             replace(um, id="edge", prova=("X-01",), mesa=(Aparelho(1, modelo="edge"),))]
    feitos = _mapa_feitos(*recibos)
    somas = dict.fromkeys(("um", "dois", "edge"), "hoje")
    linhas, _, sem = mapa.montar([coisa], todos, MAPA_TUDO, mapa.corridas_de(feitos, somas),
                                 mapa.conferencias_de(feitos, somas, todos))
    assert (f"Falta {sem}" if sem else "") in linhas[0]["pares"]
    return linhas[0]["estado"], linhas[0]["pares"], linhas[0]["conferida"]


def test_mapa_o_par_e_falta_pronto_ou_fiel(monkeypatch: pytest.MonkeyPatch) -> None:
    pronto, fiel = ("um", "depois", MAPA_DEPOIS), ("um", "aparelho", MAPA_APARELHO)
    so_no_cabo, sem_fio = replace(MAPA_CRUZ, transportes=("cabo",)), replace(MAPA_CRUZ, transportes=())
    dita = "cabo: 2026-12-20, gravador, 0x0630, 7.2.9-b"
    assert _mapa_estados(monkeypatch) == ("Falta", "Falta 4", "")
    assert _mapa_estados(monkeypatch, pronto) == ("Falta", "Falta 2; Pronto 2", "")
    assert _mapa_estados(monkeypatch, fiel) == ("Falta", "Falta 4", dita)
    assert _mapa_estados(monkeypatch, pronto, fiel) == ("Falta", "Falta 2; Fiel 2", dita)
    assert _mapa_estados(monkeypatch, pronto, coisa=so_no_cabo) == ("Pronto", "Pronto 2", "")
    assert _mapa_estados(monkeypatch, pronto, fiel, coisa=so_no_cabo) == ("Fiel", "Fiel 2", dita)
    assert _mapa_estados(monkeypatch, pronto, fiel, coisa=sem_fio) == ("Pronto", "Pronto 2", "")


@pytest.mark.parametrize("nome, lado, muda, estado", [
    ("um", "aparelho", {"estado": "reprovou"}, "Pronto"), ("um", "aparelho", {"produto": "outro"}, "Pronto"),
    ("um", "aparelho", {"voltas": "2"}, "Pronto"),
    ("um", "aparelho", {"soma": "ontem"}, "Pronto"), ("um", "aparelho", {"kernel": "7.1.15-a"}, "Pronto"),
    ("um", "aparelho", {"firmware": ""}, "Pronto"), ("um", "depois", {"kernel": ""}, "Pronto"),
    ("dois", "aparelho", {"data": "2026-12-21", "firmware": "0x0640", "estado": "reprovou"}, "Pronto"),
    ("dois", "aparelho", {"data": "2026-12-19", "firmware": "0x0620"}, "Fiel"),
    ("edge", "aparelho", {"data": "2026-12-21", "firmware": "0x0640"}, "Fiel"),
    ("dois", "depois", {"data": "2026-12-30", "kernel": "7.3.0-a"}, "Pronto"),
    ("dois", "depois", {"data": "2026-12-28", "kernel": "7.3.0-a"}, "Fiel"),
], ids=["reprovou", "modelo", "voltas", "conteudo", "kernel", "sem-firmware", "sem-kernel", "firmware-novo", "firmware-velho",
        "outro-modelo", "kernel-novo", "kernel-velho"])
def test_mapa_o_fiel_volta_a_pronto_quando_a_referencia_muda(
        nome: str, lado: str, muda: dict[str, str], estado: str, monkeypatch: pytest.MonkeyPatch) -> None:
    recibos = {("um", "depois"): MAPA_DEPOIS, ("um", "aparelho"): MAPA_APARELHO}
    recibos[nome, lado] = {**(MAPA_DEPOIS if lado == "depois" else MAPA_APARELHO), **muda}
    visto = _mapa_estados(monkeypatch, *((*chave, recibo) for chave, recibo in recibos.items()),
                          coisa=replace(MAPA_CRUZ, transportes=("cabo",)))
    assert visto[0] == estado


def test_mapa_o_gerar_e_o_conferir_usam_os_recibos_e_o_conferir_cobra_os_estimulos(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    um = _mapa_cenario(_mapa_aperta(), Espera("jogo.botao", 1, "cross"))
    feitos = _mapa_feitos(("um", "depois", MAPA_DEPOIS), ("um", "aparelho", MAPA_APARELHO))
    for nome in ("MAPA", "PASSOS", "RECIBOS", "ROTULOS"):
        monkeypatch.setattr(mapa, nome, tmp_path / nome)
    for nome, faz in {"fonte": lambda: [replace(MAPA_CRUZ, transportes=("cabo",), modos=("dualsense",))],
                      "ler_cenarios": lambda: ([um], []), "pecas": lambda: MAPA_TUDO, "ler_recibos": lambda _: feitos,
                      "somas_dos_cenarios": lambda: {"um": "hoje"}, "soma_do_modelo": lambda: "modelo",
                      "ruins_dos_estimulos": lambda gestos: [f"o nome solto, de {len(gestos)} gestos"]}.items():
        monkeypatch.setattr(mapa, nome, faz)
    assert mapa.main(["gerar"]) == 0
    assert ",Fiel,Fiel 1," in (tmp_path / "MAPA").read_text(encoding="utf-8")
    capsys.readouterr()
    assert mapa.main(["conferir"]) == 1
    assert [x for x in capsys.readouterr().out.splitlines() if "pode descer" not in x] == ["o nome solto, de 2 gestos"]


def test_mapa_toda_chave_tem_grupo_nome_que_cabe_e_quadro(mapa_coisas: list[mapa.Coisa]) -> None:
    rotulos = mapa.ler_rotulos(mapa.ROTULOS)
    linhas = mapa.montar(mapa_coisas, [], mapa.Pecas(), rotulos=rotulos)[0]
    assert mapa.ruins_dos_rotulos(linhas, rotulos) == []
    assert {x["grupo"] for x in linhas} == {*mapa.GRUPO_DO_RECURSO.values(), *mapa.GRUPO_DA_CLASSE.values()}
    a_mao = {x["chave"] for x in linhas if x["classe"] in ("recurso", "entrada", "maquina", "aba", "bandeja", "modo")}
    assert a_mao <= set(rotulos)
    formas = {tuple(casa.partition("=")[0] for casa in x["quadro"].split()) for x in linhas}
    seis = tuple(f"{m}/{t}" for m in ("dualsense", "xbox", "navegacao") for t in ("cabo", "radio"))
    assert formas == {(), ("/cabo", "/radio"), seis, seis[::2], seis[1::2]}


def test_mapa_o_nome_escrito_vence_e_o_que_nao_cabe_se_repete_ou_sobra_reprova() -> None:
    chaves = (("luz.nova", "recurso"), ("cor.nova", "recurso"), ("tela.01-jogar.abrir", "tela"),
              ("tela.09-sistema.abrir", "tela"), ("ipc.led.brilho_de_cada_jogador", "ipc"))
    linhas = mapa.montar([mapa.Coisa(c, classe, "x.py") for c, classe in chaves], [], MAPA_TUDO,
                         rotulos={"luz.nova": "Luz nova"})[0]
    assert [(x["grupo"], x["rotulo"]) for x in linhas] == [
        ("Luz", "Luz nova"), ("", "nova"), ("Janela", "abrir"), ("Janela", "abrir"),
        ("Serviço", "led.brilho_de_cada_jogador")]
    ditos = mapa.ruins_dos_rotulos(linhas, ["luz.nova", "luz.velha"])
    assert [d.split(":")[0] for d in ditos] == [
        "cor.nova", "ipc.led.brilho_de_cada_jogador", "tela.01-jogar.abrir e tela.09-sistema.abrir", "luz.velha"]
    assert "tem 26 letras e cabem 22" in ditos[1]


def test_mapa_o_quadro_diz_o_estado_de_cada_par(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mapa, "soma_do_modelo", lambda: "modelo")
    um = _mapa_cenario(_mapa_aperta(), Espera("jogo.botao", 1, "cross"))
    feitos = _mapa_feitos(("um", "depois", MAPA_DEPOIS), ("um", "aparelho", MAPA_APARELHO))
    linhas = mapa.montar([MAPA_CRUZ, replace(MAPA_CRUZ, modos=()), replace(MAPA_CRUZ, modos=(), transportes=())], [um],
                         MAPA_TUDO, mapa.corridas_de(feitos, {"um": "hoje"}),
                         mapa.conferencias_de(feitos, {"um": "hoje"}, [um]))[0]
    assert [x["quadro"] for x in linhas] == [
        "dualsense/cabo=Fiel dualsense/radio=Falta xbox/cabo=Falta xbox/radio=Falta", "/cabo=Fiel /radio=Falta", ""]
    for x in csv.DictReader(io.StringIO(MAPA.read_text(encoding="utf-8"))):
        casas = {casa.partition("=")[2] for casa in x["quadro"].split()}
        assert not casas or x["estado"] == next(e for e in mapa.DO_PIOR_AO_MELHOR if e in casas), x["chave"]


def test_mapa_o_recibo_do_aparelho_sobe_a_arvore_pela_soma_do_modelo(monkeypatch: pytest.MonkeyPatch) -> None:
    mudou: set[str] = set()

    def git(*pede: str) -> str:
        nome = pede[-1].removeprefix("abc:")
        if pede[0] != "show":
            return "abc" if pede[0] == "rev-parse" else ""
        return "outro" if nome in mudou else contrato.da_arvore_de_agora(nome)

    monkeypatch.setattr(contrato, "git", git)
    conferido = _mapa_feitos(("um", "aparelho", {**MAPA_APARELHO, "produto": mapa.soma_do_modelo(), "commit": "abc"}))
    assert contrato.a_promover(conferido, {}, {"um": "hoje"}, contrato.Produto()) == conferido
    for nome in ("corpo.py", "controle.py", "gravacoes/corpos.json"):
        mudou = {f"scripts/bancada/{nome}"}
        assert contrato.a_promover(conferido, {}, {"um": "hoje"}, contrato.Produto()) == {}, nome


def test_mapa_o_recibo_sem_cenario_reprova_e_sai_no_gerar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    vivo = min(contrato.somas_dos_cenarios())
    recibos = {(nome, lado): {**dict.fromkeys(contrato.COLUNAS_DO_RECIBO, "x"), "cenario": nome, "lado": lado}
               for nome in ("sumido", vivo) for lado in contrato.LADOS}
    assert "gerar" in mapa.ruins_dos_recibos(["sumido", "um"], ["um"])[0]
    for nome, vale in (("RECIBOS", tmp_path / "r.csv"), ("MAPA", tmp_path / "m.csv")):
        monkeypatch.setattr(mapa, nome, vale)
    contrato.gravar_recibos(recibos, tmp_path / "r.csv")
    assert contrato.ler_recibos(tmp_path / "r.csv") == recibos
    monkeypatch.setattr(mapa, "fonte", lambda: [MAPA_CRUZ])
    assert mapa.main(["gerar"]) == 0
    assert set(contrato.ler_recibos(tmp_path / "r.csv")) == {(vivo, lado) for lado in contrato.LADOS}


def test_mapa_o_coberto_se_conta_por_modo_transporte_e_lugar() -> None:
    ve = Espera("jogo.botao", 1, "cross")
    assert _mapa_provados(_mapa_aperta(), ve) == {("dualsense", "cabo")}
    assert _mapa_provados(_mapa_aperta(2), replace(ve, em=2)) == {("dualsense", "radio")}
    assert _mapa_provados(*MAPA_XBOX, _mapa_aperta(), ve) == {("xbox", "cabo")}
    assert _mapa_provados(MAPA_XBOX[0], _mapa_aperta(), ve) == set()
    assert _mapa_provados(_mapa_aperta(), *MAPA_XBOX, ve) == set()
    assert _mapa_provados(_mapa_aperta(None), replace(ve, em=None)) == set()
    assert _mapa_provados(_mapa_aperta(1), _mapa_aperta(2), replace(ve, em=None)) == {("dualsense", "radio")}


@pytest.mark.parametrize(("chave", "faz", "valores"), [
    ("vibracao.haptics_vcm", "haptica.do_jogo", {}),
    ("vibracao.rumble", "jogo.vibra", {}),
    ("combinacao.duas_saida", "jogo.vibra", {}),
    ("ipc.rumble.set", "ipc.pede", {"metodo": "rumble.set"}),
    ("ipc.haptica.set", "ipc.pede", {"metodo": "haptica.set"}),
    ("efeito.motor.pulso", "ipc.pede", {"padrao": "pulso"}),
    ("efeito.haptica.pulso", "ipc.pede", {"forma": "pulso"}),
])
def test_mapa_o_que_o_controle_sente_prova_a_vibracao(chave: str, faz: str, valores: dict[str, str]) -> None:
    coisa = replace(MAPA_CRUZ, chave=chave)
    regra = mapa.regra_de(coisa)
    assert regra is not None
    um = _mapa_cenario(Passo(faz, 2, valores), Espera("sente.vibra", 2, True), prova=(chave,))
    assert mapa.pares_provados(coisa, regra, um) == {("dualsense", "radio")}


@pytest.mark.parametrize("roteiro", [
    (Espera("jogo.botao", 1, "cross"), _mapa_aperta()),
    (_mapa_aperta(botao="circle"), Espera("jogo.botao", 1, "cross")),
    (_mapa_aperta(), _mapa_aperta(botao="circle"), Espera("jogo.botao", 1, "circle")),
    (_mapa_aperta(), Espera("luz.barra", 1, "cross")),
    (_mapa_aperta(), Espera("jogo.botao", 1)),
    (_mapa_aperta(), Espera("jogo.botao", 1, "cross", ausente=True)),
    (_mapa_aperta(), Espera("jogo.botao", 2, "cross")),
], ids=["antes", "outro-botao", "outro-depois", "outro-olho", "sem-valor", "ausente", "outro-lugar"])
def test_mapa_citar_a_chave_sem_prova_la_reprova(roteiro: tuple[Passo | Espera, ...]) -> None:
    assert _mapa_provados(*roteiro) == set()
    assert "e não a prova" in mapa.ruins_dos_cenarios([MAPA_CRUZ], [_mapa_cenario(*roteiro)])[0]


def test_mapa_o_cenario_cita_chave_do_mapa_e_o_de_cura_arrancada_nao_cobre() -> None:
    bom = (_mapa_aperta(), Espera("jogo.botao", 1, "cross"))
    diz = mapa.ruins_dos_cenarios([MAPA_CRUZ], [_mapa_cenario(*bom, prova=("botao.cross", "UMA-SPRINT-01"))])
    assert diz == []
    assert "não está no mapa" in mapa.ruins_dos_cenarios([MAPA_CRUZ], [_mapa_cenario(*bom, prova=("botao.nenhum",))])[0]
    assert "nenhuma chave" in mapa.ruins_dos_cenarios([MAPA_CRUZ], [_mapa_cenario(*bom, prova=("UMA-SPRINT-01",))])[0]
    assert mapa.ruins_dos_cenarios([MAPA_CRUZ], [_mapa_cenario(*bom, prova=("roteiro-3",))]) == []
    arrancado = _mapa_cenario(Passo("casa.arranca"), *bom)
    assert mapa.ruins_dos_cenarios([MAPA_CRUZ], [arrancado]) == []
    assert _mapa_provados(Passo("casa.arranca"), *bom) == _mapa_provados(*bom, nivel="simulado") == set()


def test_mapa_o_defeito_aberto_nao_cobre_e_o_nome_que_ninguem_tem_reprova() -> None:
    bom = (_mapa_aperta(), Espera("jogo.botao", 1, "cross", morde=True))
    aberto = replace(_mapa_cenario(*bom), reproduz="UMA-SPRINT-01")
    assert _mapa_provados(*bom) == set() and mapa.ruins_dos_cenarios([MAPA_CRUZ], [aberto]) == []
    falta = mapa.ruins_das_pecas([_mapa_cenario(Passo("servico.pula"), Espera("servico.modo", None, "x"))], MAPA_TUDO)
    assert falta == ["um: nenhuma peça faz servico.pula", "um: nenhuma peça vê servico.modo"]
    assert mapa.ruins_das_pecas([_mapa_cenario(Passo("mao.liga"), nivel="humano")], MAPA_TUDO) == []


def test_mapa_o_estimulo_do_servico_e_gesto_da_bancada_e_o_evento_da_tabela_se_escreve(tmp_path: Path) -> None:
    utils = tmp_path / mapa.TRADUCAO
    utils.parent.mkdir(parents=True)
    tabela = 'ESTIMULOS_DO_EVENTO: dict = {"chegou": ("controle.volta",), "saiu": ("controle.%s", "jogo.abre")}\n'
    utils.write_text(tabela % "sai", encoding="utf-8")
    fala = utils.with_name("fala.py")
    escreve = 'log.info("chegou", uniq=1)\nlog.warning(\n    "saiu", estimulo="som.%s")\nx(estimulo=str(y["som.z"]))\n'
    fala.write_text(escreve % "toca", encoding="utf-8")
    gestos = frozenset({"controle.volta", "controle.sai", "jogo.abre", "som.toca"})
    assert mapa.ruins_dos_estimulos(gestos, tmp_path) == []
    fala.write_text(escreve % "inventado", encoding="utf-8")
    assert mapa.ruins_dos_estimulos(gestos, tmp_path) == [
        f"{mapa.PRODUTO}/utils/fala.py:2: o estímulo som.inventado não é gesto de nenhuma peça da bancada"]
    fala.write_text(escreve % "toca" + 'log.info("tocou", estimulo=qual)\n', encoding="utf-8")
    assert mapa.ruins_dos_estimulos(gestos, tmp_path) == [
        f"{mapa.PRODUTO}/utils/fala.py:5: o estímulo calculado na hora não é gesto de nenhuma peça da bancada"]
    utils.write_text(tabela % "some", encoding="utf-8")
    fala.write_text('log.info("chegou")\nle.le("saiu")\n', encoding="utf-8")
    assert mapa.ruins_dos_estimulos(gestos, tmp_path) == [
        f"{mapa.TRADUCAO}, em saiu: o estímulo controle.some não é gesto de nenhuma peça da bancada",
        f"{mapa.TRADUCAO}: o evento saiu está na tabela e ninguém o escreve em src/"]
    utils.write_text("OUTRA = 1\n", encoding="utf-8")
    assert "a tabela ESTIMULOS_DO_EVENTO saiu" in mapa.ruins_dos_estimulos(gestos, tmp_path)[0]


def test_mapa_a_falta_diz_a_peca_a_combinacao_e_o_suposto() -> None:
    um = _mapa_cenario(_mapa_aperta(), Espera("jogo.botao", 1, "cross"))
    linhas, descoberto, _ = mapa.montar([MAPA_CRUZ], [um], MAPA_TUDO, {"um": mapa.VALE})
    assert (descoberto, linhas[0]["cenarios"]) == (3, "um")
    assert linhas[0]["falta"] == "sem cenário em dualsense radio e xbox cabo e xbox radio"
    assert "nenhuma peça faz" in mapa.montar([MAPA_CRUZ], [um], mapa.Pecas())[0][0]["falta"]
    edge = replace(MAPA_CRUZ, chave="botao.fn_direito")
    dito = replace(um, prova=(edge.chave,), roteiro=(_mapa_aperta(botao="fn_direito"), Espera("jogo.botao", 1, "x")))
    assert mapa.montar([edge], [dito], MAPA_TUDO)[1] == 4
    assert "a resposta do aparelho é suposta" in mapa.montar([edge], [], MAPA_TUDO)[0][0]["falta"]


def test_mapa_as_pecas_saem_dos_modulos_vizinhos(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "dublada.py").write_text(
        "class E:\n    gestos = frozenset({'a.faz'})\n\n\nclass O:\n    canais = frozenset({'a.ve'})\n\n\n"
        "ESTIMULOS = (E,)\nOBSERVADORES: tuple = (O,)\n", encoding="utf-8")
    (tmp_path / "outra.py").write_text("raise RuntimeError\n", encoding="utf-8")
    monkeypatch.setattr("bancada.__path__", [str(tmp_path)])
    assert mapa.pecas(tmp_path) == mapa.Pecas(frozenset({"a.faz"}), frozenset({"a.ve"}))


def test_mapa_o_proximo_da_um_esqueleto_que_preenchido_cobre(mapa_coisas: list[mapa.Coisa], tmp_path: Path) -> None:
    coisa, regra, faltam, _ = mapa.proximos(mapa_coisas, [], MAPA_TUDO)[0]
    assert coisa.chave == "botao.cross"
    vazio = tmp_path / "botao-cross.json"
    vazio.write_text(json.dumps(mapa.esqueleto(coisa, regra, faltam)), encoding="utf-8")
    assert mapa.ler_cenarios(tmp_path)[1] == [f"botao-cross.json: ainda tem {mapa.PREENCHER}"]
    vazio.write_text(vazio.read_text(encoding="utf-8").replace(mapa.PREENCHER, "cross"), encoding="utf-8")
    cheio = ler_cenario(vazio)
    assert mapa.pares_provados(coisa, regra, cheio) == faltam == mapa.pares_de(coisa)
    assert mapa.ruins_dos_cenarios(mapa_coisas, [cheio]) == []
    assert mapa.proximos(mapa_coisas, [cheio], MAPA_TUDO)[0][0].chave != "botao.cross"


def test_mapa_o_esqueleto_espera_o_servico_e_os_pads(mapa_coisas: list[mapa.Coisa]) -> None:
    coisa, regra, faltam, _ = mapa.proximos(mapa_coisas, [], MAPA_TUDO)[0]
    roteiro = mapa.esqueleto(coisa, regra, faltam)["roteiro"]
    assert [i.get("faz", i.get("canal")) for i in roteiro[:5]] == [
        "servico.sobe", "unidade.controles", "jogo.abre", "jogo.le", "controle.botao"]
    assert (roteiro[1]["igual"], roteiro[3]["minimo"]) == (2, 2)


def test_mapa_todo_esqueleto_cobre_o_que_promete(mapa_coisas: list[mapa.Coisa], tmp_path: Path) -> None:
    um = tmp_path / "um.json"
    for coisa in mapa_coisas:
        regra = mapa.regra_de(coisa)
        assert regra is not None, coisa.chave
        if regra.nivel == "humano":
            continue
        um.write_text(json.dumps(mapa.esqueleto(coisa, regra, mapa.pares_de(coisa))), encoding="utf-8")
        assert mapa.pares_provados(coisa, regra, ler_cenario(um)) == mapa.pares_de(coisa)


def test_mapa_os_passos_tem_nivel_medida_e_o_porque() -> None:
    texto = mapa.PASSOS.read_text(encoding="utf-8")
    chaves = [linha.split(",")[0] for linha in MAPA.read_text(encoding="utf-8").splitlines()[1:]]
    assert mapa.ruins_dos_passos(texto, chaves) == []
    linhas = texto.splitlines()
    assert len(linhas) == 74
    assert "passos: a numeração pulou" in mapa.ruins_dos_passos("\n".join(linhas[:5] + linhas[6:]), chaves)
    cru = "2,M0,1,mão,humano,botao.nenhum,,,"
    diz = " ".join(mapa.ruins_dos_passos("\n".join([*linhas[:2], cru]), chaves))
    assert all(x in diz for x in ("sem a medida", "sem dizer o que e por quê", "botao.nenhum, que não está"))


PEDIDOS_XBOX = (Passo("servico.modo", None, {"modo": "xbox"}), Espera("ipc.modo", None, "xbox"))


def _pedidos_provam(chave: str, *roteiro: Passo | Espera) -> set[tuple[str, str]]:
    coisa = mapa.Coisa(chave, chave.split(".")[0], "x.py")
    regra = mapa.regra_de(coisa)
    assert regra is not None
    return mapa.pares_provados(coisa, regra, Cenario("um", (chave,), "kernel", (Aparelho(1),), roteiro))


def test_pedidos_o_modo_se_prova_trocando_e_a_janela_pela_varredura_inteira() -> None:
    assert _pedidos_provam("modo.xbox", *PEDIDOS_XBOX) == {("", "")}
    assert _pedidos_provam("modo.xbox", *PEDIDOS_XBOX, Passo("servico.modo", None, {"modo": "nintendo"})) == {("", "")}
    fica = (Passo("servico.modo", None, {"modo": "dualsense"}), Espera("ipc.modo", None, "dualsense"))
    assert _pedidos_provam("modo.dualsense", *fica) == _pedidos_provam("modo.nintendo", *PEDIDOS_XBOX) == set()
    rato = (Passo("servico.modo", None, {"modo": "mouse_teclado"}), Espera("ipc.modo", None, "mouse_teclado"))
    assert _pedidos_provam("modo.navegacao", *rato) == {("", "")}
    fim = Espera("tela.reprova", None, "nada a reprovar")
    assert _pedidos_provam("tela.05-vibracao.parar", Passo("tela.tudo"), fim) == {("", "")}
    assert _pedidos_provam("tela.05-vibracao.parar", fim, Passo("tela.tudo")) == set()
    assert _pedidos_provam("tela.05-vibracao.parar", Passo("tela.tudo"), Espera("tela.pecas", None, None, 1)) == set()


def test_pedidos_a_resposta_suposta_do_aparelho_nao_cobre(monkeypatch: pytest.MonkeyPatch) -> None:
    coisa = mapa.Coisa("modo.xbox", "modo", "x.py")
    regra = mapa.regra_de(coisa)
    assert regra is not None
    um = Cenario("um", (coisa.chave,), "kernel", (Aparelho(1),), PEDIDOS_XBOX)
    for origem, sobra in ((regra.origem, 0), (mapa.SUPOSTA, 1)):
        monkeypatch.setattr(mapa, "regra_de", lambda _, origem=origem: replace(regra, origem=origem))
        assert mapa.montar([coisa], [um], mapa.Pecas(frozenset(), frozenset()))[1] == sobra


DEFEITO_CURA = {"arquivo": "src/x.py", "de": "cura()", "para": ""}
DEFEITO_CITADA = {"ficha": "f", "o_que": "a cura"}


def _defeitos_de(cura: dict[str, str] | None, *mais: Cenario, **recibos: str) -> dict[str, str]:
    vale = {"soma": "hoje", "voltas": "3"}
    quebrado = replace(_mapa_cenario(*([Passo("casa.arranca", valores=cura)] if cura else []), _mapa_aperta(),
                                     Espera("jogo.botao", 1, "cross", morde=True)), id="um-sem-a-cura", reproduz="O-DEFEITO-01")
    feitos = {chave: {**vale, "lado": chave[1], **dict(zip(("estado", "soma"), dito.split(), strict=False))}
              for chave, dito in ((tuple(nome.replace("_", "-").split("--")), dito) for nome, dito in recibos.items())}
    somas = dict.fromkeys(("um-sem-a-cura", *(c.id for c in mais)), "hoje")
    (linha,) = defeitos.montar([quebrado, *mais], feitos, somas, {"O-DEFEITO-01": "Um nome"})
    assert (linha["defeito"], linha["nome"], linha["cenario"]) == ("O-DEFEITO-01", "Um nome", "um-sem-a-cura")
    return {passo: linha[passo] for passo in defeitos.PASSOS if linha[passo]}


def test_defeitos_cada_passo_acende_so_com_a_prova_dele(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for modulo in (contrato, defeitos):
        monkeypatch.setattr(modulo, "RAIZ", tmp_path)
    for nome, texto in (("src/x.py", "cura()"), ("tests/mordidas/f.json", json.dumps({"mordidas": [{**DEFEITO_CURA, "o_que": "a cura"}]}))):
        (tmp_path / nome).parent.mkdir(parents=True)
        (tmp_path / nome).write_text(texto, encoding="utf-8")
    inteiro = replace(_mapa_cenario(_mapa_aperta(), Espera("jogo.botao", 1, "cross"), Espera("ipc.modo", None, "xbox")), id="outro")
    alheio = replace(inteiro, roteiro=(_mapa_aperta(),))
    sim = defeitos.SIM
    assert _defeitos_de(None, inteiro) == {}
    assert _defeitos_de(DEFEITO_CURA, inteiro) == {"curado": sim}
    assert _defeitos_de(DEFEITO_CITADA, inteiro) == {"curado": sim, "guardado": sim}
    assert _defeitos_de({**DEFEITO_CITADA, "o_que": "outra"}, inteiro) == {}
    assert _defeitos_de(None, um_sem_a_cura__antes="mordeu") == {"repete": sim}
    assert _defeitos_de(None, um_sem_a_cura__antes="mordeu velha") == _defeitos_de(None, um_sem_a_cura__antes="nao_reproduz") == {}
    assert _defeitos_de(None, inteiro, outro__depois="passou") == {"provado": sim}
    assert _defeitos_de(None, inteiro, outro__depois="passou velha") == _defeitos_de(None, alheio, outro__depois="passou") == {}
    assert _defeitos_de(None, replace(alheio, id="um"), um__depois="passou") == {"provado": sim}
    (tmp_path / "src/x.py").write_text("", encoding="utf-8")
    assert _defeitos_de(DEFEITO_CITADA) == {"guardado": sim}


def test_defeitos_o_gerar_conserva_o_nome_e_o_que_nao_tem_reprova(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    da_arvore = defeitos.DEFEITOS.read_text(encoding="utf-8")
    assert defeitos.main(["conferir"]) == 0, capsys.readouterr().out
    linhas = list(csv.DictReader(io.StringIO(da_arvore)))
    assert {x["defeito"] for x in linhas} == {c.reproduz for c in mapa.ler_cenarios()[0]} - {""}
    pacote = (CASA_RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    onde = "docs/data/defeitos-da-bancada.csv"
    assert f'"{onde}" = "share/hefesto-dualsense4unix/{onde}"' in pacote and f'"{onde}"]' in pacote
    monkeypatch.setattr(defeitos, "DEFEITOS", tmp_path / "d.csv")
    (tmp_path / "d.csv").write_text(da_arvore, encoding="utf-8")
    for _ in range(2):
        assert defeitos.main(["gerar"]) == 0
        assert (tmp_path / "d.csv").read_text(encoding="utf-8") == da_arvore
    (tmp_path / "d.csv").write_text(defeitos.em_csv(linhas[1:]), encoding="utf-8")
    capsys.readouterr()
    assert (defeitos.main(["conferir"]), defeitos.main(["gerar"])) == (1, 1)
    dito = capsys.readouterr().out
    assert f"{linhas[0]['defeito']}: sem nome curto" in dito and "defasada" in dito
    repetido = [{**x, "nome": "Um nome comprido demais aqui"} for x in linhas[:2]]
    assert len(defeitos.ruins_dos_nomes(repetido)) == 3
