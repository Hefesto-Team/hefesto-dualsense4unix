from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.subsystems import ouvido_do_usb as ou
from hefesto_dualsense4unix.integrations import diario_do_usb as du
from hefesto_dualsense4unix.integrations.censo_do_barramento import ler_o_barramento
from hefesto_dualsense4unix.interface import (
    arranjo_desta_maquina,
    dados_do_mapa,
    onde,
    pagina_do_mapa,
)
from hefesto_dualsense4unix.utils.maquina import (
    FaceDeclarada,
    MapaDaMesa,
    MaquinaConfig,
    PortaDeclarada,
    RadioDeclarado,
)
from tests.fixtures.cadeia_usb.montar import SysDeMentira, carregar

BASE_DO_RELOGIO = 1_700_000_000.0
ADAPTADOR = "3-1.1.3"
RECEPTOR = "3-1.1.2"
WIFI = "3-1.4"
ENTRADA_DO_WIFI = "5"


class Relogio:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


@pytest.fixture
def sys_usb(tmp_path: Path) -> SysDeMentira:
    return SysDeMentira(tmp_path / "sys")


@pytest.fixture
def relogio() -> Relogio:
    return Relogio()


def _documento(**radios: RadioDeclarado) -> MaquinaConfig:
    mapa = MapaDaMesa(
        faces=[FaceDeclarada(nome="Traseira", portas=["1", ENTRADA_DO_WIFI])],
        portas={"1": PortaDeclarada(nos=["usb3-port1"]),
                ENTRADA_DO_WIFI: PortaDeclarada.model_validate({"caminho": WIFI})},
    )
    documento = MaquinaConfig(mapa=mapa)
    documento.mesa.radios.update(radios)
    return documento


def _arranjo(
    sys_usb: SysDeMentira, *, documento: MaquinaConfig | None = None,
    diario: list[dict[str, Any]] | None = None, boot: str = "boot-b",
    agora: float = BASE_DO_RELOGIO + 200,
) -> dict[str, Any]:
    dado = arranjo_desta_maquina.arranjo(
        agora=_dt.datetime.fromtimestamp(agora),
        carregar=lambda: documento or _documento(),
        ler_o_barramento=lambda: ler_o_barramento(**sys_usb.fontes()),
        ler_o_diario=lambda: [] if diario is None else diario,
        boot_id=lambda: boot,
    )
    assert dado is not None
    return dado


def _por_modelo(dado: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    saida: dict[str, list[dict[str, Any]]] = {}
    for aparelho in dado["aparelhos"]:
        saida.setdefault(aparelho["modelo"], []).append(aparelho)
    return saida


def _ouvido(sys_usb: SysDeMentira, tmp_path: Path, relogio: Relogio, boot: str) -> ou.Ouvido:
    return ou.Ouvido(
        ler_censo=lambda: ler_o_barramento(**sys_usb.fontes()),
        diario=tmp_path / "estado" / du.NOME_DO_DIARIO,
        boot_id=boot,
        relogio=relogio,
        agora=lambda: BASE_DO_RELOGIO + relogio.t,
    )


def _hora(carimbo: float) -> str:
    return _dt.datetime.fromtimestamp(carimbo).astimezone().strftime("%H:%M")


def test_o_hub_de_dois_lados_e_um_chip_de_sete_entradas(sys_usb: SysDeMentira) -> None:
    dado = _arranjo(sys_usb)
    hubs = [a for a in dado["aparelhos"] if a["classe"] == "hub"]
    assert len(hubs) == 4, "o /sys de mentira enumera quatro nós para o hub de plástico"

    chips = [a for a in hubs if "hubFisico" in a]
    assert [a["hubFisico"] for a in chips] == ["Hub USB 3 · 7 entradas"], (
        f"o hub tem de ser UM chip com as sete entradas: {[a.get('hubFisico') for a in hubs]}")
    (chip,) = chips
    resto = [a for a in hubs if a is not chip]
    assert all(a.get("parteDe") == chip["id"] for a in resto), (
        "os outros três nós são partes do mesmo hub, e a página não os desenha")

    pendem = [a for a in dado["aparelhos"] if a["classe"] != "hub"]
    assert len(pendem) == 4
    assert all(a.get("dentroDe") == chip["id"] for a in pendem), (
        "todo aparelho de baixo pende do hub físico, não de um dos nós internos")


def test_o_hub_so_com_o_lado_20_diz_usb_2(sys_usb: SysDeMentira) -> None:
    for lado in ("4-1.1", "4-1"):
        sys_usb.tirar(lado)
    (chip,) = [a for a in _arranjo(sys_usb)["aparelhos"] if "hubFisico" in a]
    assert chip["hubFisico"].startswith("Hub USB 2 · "), chip["hubFisico"]


def test_a_marca_do_enlace_so_no_aparelho_que_publica_superspeed(sys_usb: SysDeMentira) -> None:
    dado = _arranjo(sys_usb)
    com_enlace = {a["modelo"]: a["enlace"] for a in dado["aparelhos"] if "enlace" in a}
    assert com_enlace == {"f0e2:0811": "480 Mb/s · Sabe 5 Gb/s"}, (
        "só o Wi-Fi sabe 5 Gb/s e negociou 480 Mb/s; o receptor e o Bluetooth a 12 Mb/s "
        f"não publicam SuperSpeed: {com_enlace}")

    sys_usb.nos[WIFI].pop("bos")
    sys_usb.montar()
    sem_bos = _arranjo(sys_usb)
    assert not [a for a in sem_bos["aparelhos"] if "enlace" in a], (
        "sem o BOS não se sabe que ele sabe 5 Gb/s: sem marca")


@pytest.mark.parametrize(
    ("produto", "e_receptor"),
    [
        ("2.4G Wireless Receiver", True),
        ("USB Receiver", True),
        ("2.4G Dual Mode Mouse", False),
        ("2.4G Tri-Mode Keyboard", False),
    ],
)
def test_o_aparelho_no_cabo_que_diz_os_modos_que_tem_nao_e_receptor(
    sys_usb: SysDeMentira, produto: str, e_receptor: bool
) -> None:
    sys_usb.nos[RECEPTOR]["attrs"]["product"] = produto
    sys_usb.montar()
    (aparelho,) = [
        a for a in ler_o_barramento(**sys_usb.fontes()).aparelhos if a.nome_do_kernel == RECEPTOR
    ]
    assert aparelho.receptor is e_receptor, (
        f"«{produto}» com teclado e mouse de arranque a 12 Mb/s: quem diz os modos que tem é o "
        "próprio aparelho ligado pelo cabo, e no cabo ele não é onda")


def test_o_apelido_do_usuario_vence_o_nome_da_maquina(sys_usb: SysDeMentira) -> None:
    documento = _documento(**{"f0e2:0811": RadioDeclarado(apelido="Minha antena")})
    (wifi,) = _por_modelo(_arranjo(sys_usb, documento=documento))["f0e2:0811"]
    assert wifi["nomeDeclarado"] == "Minha antena"
    assert wifi["nome"] == "Placa de rede sem fio", "o nome da máquina segue na linha de baixo"


def test_o_nome_da_base_so_entra_quando_o_descritor_calou(sys_usb: SysDeMentira) -> None:
    (antes,) = _por_modelo(_arranjo(sys_usb))["f0e4:0b70"]
    assert antes["nome"] == "Adaptador de rádio", "o descritor fala: vale o descritor"

    sys_usb.nos[ADAPTADOR]["attrs"].pop("product")
    sys_usb.dados["base"][ADAPTADOR]["ID_MODEL_FROM_DATABASE"] = "Adaptador da Base"
    sys_usb.montar()
    (depois,) = _por_modelo(_arranjo(sys_usb))["f0e4:0b70"]
    assert depois["nome"] == "Adaptador da Base"


def _uma_noite(sys_usb: SysDeMentira, tmp_path: Path, relogio: Relogio) -> Path:
    _ouvido(sys_usb, tmp_path, relogio, "boot-a").comecar(com_netlink=True)
    adaptador = dict(sys_usb.nos[ADAPTADOR])
    wifi = dict(sys_usb.nos[WIFI])
    sys_usb.tirar(ADAPTADOR)

    relogio.t = 0.0
    ouvido = _ouvido(sys_usb, tmp_path, relogio, "boot-b")
    ouvido.comecar(com_netlink=True)
    relogio.t = 61.0
    ouvido.conferir_ausentes()
    relogio.t = 70.0
    sys_usb.tirar(WIFI)
    ouvido.reler()
    relogio.t = 72.0
    sys_usb.por(WIFI, wifi)
    sys_usb.mudar(WIFI, devnum="31", speed="12")
    ouvido.reler()
    relogio.t = 80.0
    sys_usb.mudar(WIFI, speed="480")
    ouvido.reler()
    relogio.t = 90.0
    sys_usb.por(ADAPTADOR, adaptador)
    ouvido.reler()
    return tmp_path / "estado" / du.NOME_DO_DIARIO


def test_o_registro_tem_as_seis_formas_de_evento_a_mais_nova_em_cima(
        sys_usb: SysDeMentira, tmp_path: Path, relogio: Relogio) -> None:
    arquivo = _uma_noite(sys_usb, tmp_path, relogio)
    dado = _arranjo(sys_usb, diario=du.ler(arquivo), agora=BASE_DO_RELOGIO + 100)

    linhas = dado["registro"]["linhas"]
    assert [(linha["evento"], linha["tipo"], linha["onde"]) for linha in linhas] == [
        ("Entrou", "Bluetooth", "Sem entrada marcada"),
        ("Ficou mais rápido", "Wi-Fi", f"Entrada {ENTRADA_DO_WIFI}"),
        ("Ficou mais lento", "Wi-Fi", f"Entrada {ENTRADA_DO_WIFI}"),
        ("Voltou", "Wi-Fi", f"Entrada {ENTRADA_DO_WIFI}"),
        ("Saiu", "Wi-Fi", f"Entrada {ENTRADA_DO_WIFI}"),
        ("Não apareceu", "Bluetooth", "—"),
    ], [(linha["evento"], linha["tipo"]) for linha in linhas]
    assert {linha["tom"] for linha in linhas} == {"", "sai", "lento", "sumiu"}
    assert linhas[0]["hora"] == _hora(BASE_DO_RELOGIO + 90)
    assert linhas[0]["nome"] == "Adaptador de rádio"
    assert dado["registro"]["ouvindo"] == "Ouvindo desde " + _hora(BASE_DO_RELOGIO)
    assert all("serial" not in linha for linha in linhas) and "no" not in linhas[0], (
        "nenhum endereço nem caminho vai à tela")


def test_o_apelido_vence_tambem_no_registro(
        sys_usb: SysDeMentira, tmp_path: Path, relogio: Relogio) -> None:
    arquivo = _uma_noite(sys_usb, tmp_path, relogio)
    documento = _documento(**{"f0e2:0811": RadioDeclarado(apelido="Minha antena")})
    linhas = _arranjo(sys_usb, documento=documento, diario=du.ler(arquivo))["registro"]["linhas"]
    assert {linha["nome"] for linha in linhas if linha["tipo"] == "Wi-Fi"} == {"Minha antena"}


def test_a_entrada_com_nome_aparece_com_o_nome_do_usuario_no_registro(
        sys_usb: SysDeMentira, tmp_path: Path, relogio: Relogio) -> None:
    arquivo = _uma_noite(sys_usb, tmp_path, relogio)
    documento = _documento()
    documento.mapa.portas[ENTRADA_DO_WIFI] = PortaDeclarada.model_validate(
        {"caminho": WIFI, "nome": "Atrás da TV"})
    linhas = _arranjo(sys_usb, documento=documento, diario=du.ler(arquivo))["registro"]["linhas"]
    assert {linha["onde"] for linha in linhas if linha["tipo"] == "Wi-Fi"} == {"Atrás da TV"}


def test_quem_nao_apareceu_fica_esmaecido_ate_entrar(
        sys_usb: SysDeMentira, tmp_path: Path, relogio: Relogio) -> None:
    arquivo = _uma_noite(sys_usb, tmp_path, relogio)
    todo = du.ler(arquivo)
    ate_o_aviso = [e for e in todo if e["o_que"] != du.ENTROU]

    sys_usb.tirar(ADAPTADOR)
    assert _arranjo(sys_usb, diario=ate_o_aviso)["sumiram"] == [
        {"tipo": "Bluetooth", "nome": "Adaptador de rádio", "cor": "#bd93f9"}]
    assert _arranjo(sys_usb, diario=ate_o_aviso, boot="boot-c")["sumiram"] == [], (
        "o aviso é do início daquele boot: noutro boot ele não vale")
    sem_boot = [{**e, "boot_id": ""} for e in ate_o_aviso]
    assert _arranjo(sys_usb, diario=sem_boot, boot="")["sumiram"] == [], (
        "sem saber o boot não se afirma que algo não apareceu")

    sys_usb.por(ADAPTADOR, carregar()["nos"][ADAPTADOR])
    assert _arranjo(sys_usb, diario=todo)["sumiram"] == [], "quem entrou depois não sumiu"


def test_o_diario_vazio_nao_inventa_linha(sys_usb: SysDeMentira, tmp_path: Path) -> None:
    sem_nada = _arranjo(sys_usb, diario=[])
    assert sem_nada["registro"] == {"ouvindo": "Ainda sem registro", "linhas": []}
    assert sem_nada["sumiram"] == []

    so_comeco = [{
        "quando": "", "carimbo": BASE_DO_RELOGIO, "quem": du.QUEM, "o_que": du.COMECOU_A_OUVIR,
        "boot_id": "boot-b"}]
    assert _arranjo(sys_usb, diario=so_comeco)["registro"] == {
        "ouvindo": "Ouvindo desde " + _hora(BASE_DO_RELOGIO), "linhas": []}


def test_depois_de_parar_o_registro_diz_desde_quando_nao_ouve(sys_usb: SysDeMentira) -> None:
    diario = [
        {"carimbo": BASE_DO_RELOGIO, "quem": du.QUEM, "o_que": du.COMECOU_A_OUVIR},
        {"carimbo": BASE_DO_RELOGIO + 60, "quem": du.QUEM, "o_que": du.PAROU_DE_OUVIR},
    ]
    assert _arranjo(sys_usb, diario=diario)["registro"]["ouvindo"] == (
        "Sem ouvir desde " + _hora(BASE_DO_RELOGIO + 60))


def test_o_registro_leva_no_maximo_trinta_linhas(sys_usb: SysDeMentira) -> None:
    diario = [{"carimbo": BASE_DO_RELOGIO + i, "quem": du.QUEM, "o_que": du.ENTROU,
               "tipo": "Wi-Fi", "vid": "f0e2", "pid": "0811", "no": WIFI, "produto": "Antena"}
              for i in range(45)]
    linhas = _arranjo(sys_usb, diario=diario)["registro"]["linhas"]
    assert len(linhas) == arranjo_desta_maquina.LIMITE_DO_REGISTRO == 30
    assert linhas[0]["hora"] == _hora(BASE_DO_RELOGIO + 44), "a mais nova vem primeiro"


def test_o_hub_que_sai_e_uma_linha_so(
        sys_usb: SysDeMentira, tmp_path: Path, relogio: Relogio) -> None:
    ouvido = _ouvido(sys_usb, tmp_path, relogio, "boot-a")
    ouvido.comecar(com_netlink=True)
    relogio.t = 5.0
    sys_usb.tirar("4-1")
    ouvido.reler()

    saidas = [e for e in du.ler(tmp_path / "estado" / du.NOME_DO_DIARIO)
              if e["o_que"] == du.SAIU and e["tipo"] == "Hub"]
    assert len(saidas) == 2, "o kernel enumerou dois nós do mesmo hub de plástico"
    linhas = _arranjo(
        sys_usb, diario=du.ler(tmp_path / "estado" / du.NOME_DO_DIARIO),
        boot="boot-a")["registro"]["linhas"]
    assert [(linha["evento"], linha["tipo"]) for linha in linhas] == [("Saiu", "Hub")]


def test_a_pagina_do_ensaio_tem_a_cadeia_e_a_quarta_aba() -> None:
    texto = pagina_do_mapa.pagina()
    assert 'data-vista="registro"' in texto and 'id="registro"' in texto
    assert "Conectado agora</h3>" not in texto, "a lista é a cadeia"
    assert ">A cadeia</h3>" in texto
    assert 'id="registro-copiar"' in texto and ">Copiar</button>" in texto
    assert pagina_do_mapa.DICA_DO_ENLACE in texto
    assert "Pode ser a entrada, o hub, o cabo, o extensor ou o próprio aparelho." in texto


def test_a_cadeia_e_o_registro_entraram_na_copia_do_produto() -> None:
    servida = (onde.PUBLICADO / "mapa-das-portas.html").read_text(encoding="utf-8")
    for texto in (pagina_do_mapa.pagina(), servida):
        assert 'data-vista="registro"' in texto and 'id="registro"' in texto
        assert ">A cadeia</h3>" in texto
        assert "Conectado agora</h3>" not in texto, "a lista é a cadeia"


def _a_cadeia_e_o_registro() -> str:
    pagina = pagina_do_mapa.pagina()
    inicio = pagina.index("  var DICA_DO_ENLACE = ")
    return pagina[inicio:pagina.index("  function pintar() {", inicio)]


def test_o_que_a_pagina_le_do_registro_e_o_que_o_produtor_manda(sys_usb: SysDeMentira) -> None:
    dado = _arranjo(sys_usb)
    for chave in ("sumiram", "registro"):
        assert f"fonte.{chave}" in _a_cadeia_e_o_registro()
        assert chave in dado
    for campo in ("hubFisico", "parteDe", "dentroDe", "enlace"):
        assert f"a.{campo}" in _a_cadeia_e_o_registro(), (
            f"o produtor manda `{campo}` e a página não o lê")


O_QUE_SE_VE = r"""
(function(){
  const q = s => document.querySelector(s);
  const visto = el => !!el && el.getClientRects().length > 0;
  const corpo = q('.pagina > .corpo'), convite = q('#convite'), botao = q('#convite a.btn');
  const caixa = el => el.getBoundingClientRect();
  return JSON.stringify({
    convite: visto(convite), abas: visto(q('#modos')), painel: visto(q('#painel')),
    palco: visto(q('.palco')), legenda: visto(q('#legenda')),
    quando: (q('#de-quando') || {textContent: ''}).textContent.trim(),
    frase: q('#convite-frase').textContent, botao: botao.textContent.trim(),
    destino: botao.getAttribute('href'),
    faces: [...document.querySelectorAll('.convite-faces > div')]
      .map(f => [f.querySelector('b').textContent, f.querySelectorAll('i').length]),
    tracejado: [...document.querySelectorAll('.convite-faces i')]
      .every(i => getComputedStyle(i).borderTopStyle === 'dashed'),
    cabe: visto(convite) ? caixa(botao).bottom <= caixa(corpo).bottom + 1 : true,
    rola: corpo.scrollHeight > corpo.clientHeight + 1,
    reexaminar: !!q('#reexaminar'),
  });
})()
"""


def _o_mapa_na_tela(passos: list[str]) -> list[Any]:
    from tests.unit import apoio_o_mapa_das_conexoes_cabe_na_aba as vizinha

    anterior = vizinha.NO_ENSAIO
    vizinha.NO_ENSAIO = True
    try:
        return vizinha._no_webkit("mapa-das-portas.html", (1212, 809), passos)
    finally:
        vizinha.NO_ENSAIO = anterior


def test_o_mapa_sem_entrada_mapeada_convida_a_mapear() -> None:
    frases = dados_do_mapa.FRASES_SEM_LEITURA
    sem_mapa = arranjo_desta_maquina.js_sem_leitura(dados_do_mapa.SEM_MAPA)
    sem_leitura = arranjo_desta_maquina.js_sem_leitura(dados_do_mapa.SEM_LEITURA)
    chegou = json.dumps(dados_do_mapa.CENSO_DE_EXEMPLO, ensure_ascii=False)
    lido = _o_mapa_na_tela([
        sem_mapa, O_QUE_SE_VE, f"window.hefestoArranjo({chegou}, false)", O_QUE_SE_VE,
        sem_leitura, O_QUE_SE_VE,
    ])
    vazio, cheio, ilegivel = lido[1], lido[3], lido[5]
    assert vazio["convite"] and not vazio["abas"], f"o mapa vazio ainda mostra as abas: {vazio}"
    assert not (vazio["painel"] or vazio["palco"] or vazio["legenda"]), vazio
    assert vazio["quando"] == "", f"a frase antiga ficou no cabeçalho: {vazio['quando']!r}"
    assert vazio["frase"] == frases[dados_do_mapa.SEM_MAPA]
    assert vazio["botao"] == dados_do_mapa.MAPEAR_ENTRADAS
    assert vazio["destino"] == "08-conexoes.html#mapear-portas"
    assert vazio["faces"] == [["Frente", 2], ["Atrás", 6], ["Hub", 4]]
    assert vazio["tracejado"], "a entrada do convite é contorno tracejado, não entrada lida"
    assert vazio["cabe"] and not vazio["rola"], f"o convite não cabe na página: {vazio}"
    assert cheio["abas"] and cheio["palco"] and not cheio["convite"], (
        f"com o mapa lido, o convite sai e as abas voltam: {cheio}")
    assert not ilegivel["convite"] and ilegivel["abas"], (
        f"sem leitura da máquina não há o que mapear: {ilegivel}")
    assert ilegivel["quando"] == frases[dados_do_mapa.SEM_LEITURA]


def test_o_botao_do_convite_chega_a_um_mapear_que_ja_comecou() -> None:
    from tests.unit import apoio_o_mapa_das_conexoes_cabe_na_aba as apoio

    ler = """(function(){
      var b = document.getElementById('mp-comecar'), cx = document.querySelector('#mapear-portas .mp-cx');
      return JSON.stringify({ancora: location.hash, aberto: !!cx && cx.getClientRects().length > 0,
        ouvindo: !!(window.__hef && window.__hef.ouvindo),
        comecou: !!b && b.hasAttribute('data-hef-voo'),
        parou: document.getElementById('mp-parar').hasAttribute('data-hef-voo')});
    })()"""
    antes = apoio.NO_ENSAIO
    apoio.NO_ENSAIO = True
    try:
        chegada, _, saida = apoio._no_webkit(
            "08-conexoes.html", (1212, 809),
            [ler, "(function(){ location.hash = ''; return 'fechado'; })()", ler],
            ancora="mapear-portas",
        )
    finally:
        apoio.NO_ENSAIO = antes
    assert chegada["ancora"] == "#mapear-portas" and chegada["aberto"], chegada
    assert chegada["ouvindo"], "a ponte de gestos não instalou no ensaio"
    assert chegada["comecou"], "a página chegou com a âncora e o gesto de começar se perdeu"
    assert not chegada["parou"], chegada
    assert saida["parou"], "fechar o diálogo não mandou parar"


def test_o_convite_do_mapa_tem_uma_fonte_so() -> None:
    molde = pagina_do_mapa.MOLDE.read_text(encoding="utf-8")
    for texto in (*dados_do_mapa.FRASES_SEM_LEITURA.values(), dados_do_mapa.NADA_A_SUGERIR,
                  dados_do_mapa.MAPEAR_ENTRADAS):
        assert texto not in molde, f"«{texto}» escrito à mão no molde: a fonte é o dados_do_mapa"
        assert texto in pagina_do_mapa.pagina()


def test_o_mapa_nao_pinta_de_vermelho() -> None:
    molde = pagina_do_mapa.MOLDE.read_text(encoding="utf-8").lower().replace(" ", "")
    mandado = json.dumps([dados_do_mapa.CENSO_DE_EXEMPLO, dados_do_mapa.CORES_POR_CLASSE,
                          dados_do_mapa.COR_POR_TIPO_DECLARADO, dados_do_mapa.COR_SEM_CLASSE]).lower()
    for vermelho in ("#ff5555", "255,85,85", "var(--red)", "#f55"):
        assert vermelho not in molde, f"o molde do mapa pinta de vermelho: {vermelho}"
        assert vermelho not in mandado, f"o que o mapa recebe traz vermelho: {vermelho}"
    assert "--color-alerta:#ffb86c;" in molde and "--color-lacuna:#f1fa8c;" in molde
    assert dados_do_mapa.CORES_POR_CLASSE["wifi"] == "#ff79c6"


A_MARCA_DO_EXTENSOR = r"""
(function(){
  const marca = n => {
    const s = document.querySelector('.soquete[data-soquete="' + n + '"]');
    const cabo = s && s.querySelector(':scope > .rabicho');
    const linha = s && s.querySelector(':scope > .rotulo > .no-extensor');
    return {
      cabo: !!cabo && cabo.getBoundingClientRect().width > 0
        && getComputedStyle(cabo, '::before').borderTopStyle === 'dashed',
      entre: !!cabo && cabo.previousElementSibling.className === 'num'
        && cabo.nextElementSibling.classList.contains('plug'),
      linha: linha ? linha.textContent : '',
    };
  };
  const corpo = document.querySelector('.pagina > .corpo');
  const chave = document.querySelector('#edita [data-extensor]');
  return JSON.stringify({
    m13: marca('13'), m14: marca('14'), filha: marca('15a'),
    chave: chave ? chave.getAttribute('aria-label') : '',
    alto: corpo.scrollHeight,
    linha: parseFloat(getComputedStyle(document.querySelector('.soquete .rotulo')).lineHeight),
    larga: document.documentElement.scrollWidth > window.innerWidth + 1
      || [...document.querySelectorAll('#faces .rolar')].some(r => r.scrollWidth > r.clientWidth + 1),
  });
})()
"""

ABRIR_A_14 = ("(function(){ document.querySelector('.plug[data-porta=\"14\"]').click();"
              " return 'aberta'; })()")
VIRAR_A_CHAVE = ("(function(){ document.querySelector('#edita [data-extensor]').click();"
                 " return 'virou'; })()")


def test_a_entrada_com_extensor_mostra_a_marca_no_mapa() -> None:
    censo = json.loads(json.dumps(dados_do_mapa.CENSO_DE_EXEMPLO))
    hub = next(f for f in censo["faces"] if any(p["n"] == "13" for p in f["portas"]))
    next(p for p in hub["portas"] if p["n"] == "13").update(
        esticada=True, cabo=arranjo_desta_maquina.CABO_DECLARADO)
    chegou = json.dumps(censo, ensure_ascii=False)
    lido = _o_mapa_na_tela([
        A_MARCA_DO_EXTENSOR, ABRIR_A_14, VIRAR_A_CHAVE, A_MARCA_DO_EXTENSOR,
        VIRAR_A_CHAVE, A_MARCA_DO_EXTENSOR,
        f"window.hefestoArranjo({chegou}, false)", A_MARCA_DO_EXTENSOR,
    ])
    antes, ligada, desligada, lida = lido[0], lido[3], lido[5], lido[7]
    nada = {"cabo": False, "entre": False, "linha": ""}
    assert antes["m13"] == nada and antes["m14"] == nada, (
        f"a entrada sem extensor saiu com a marca: {antes}")
    assert antes["filha"] == nada, (
        f"a entrada-filha já diz o cabo na linha de cima e ganhou a marca de novo: {antes}")
    assert ligada["chave"], f"o balão da entrada 14 não trouxe a chave do extensor: {ligada}"
    com = {"cabo": True, "entre": True, "linha": "↳ " + ligada["chave"]}
    assert ligada["m14"] == com, (
        f"a chave do extensor ligada não pôs o cabo tracejado e a linha na entrada: {ligada}")
    assert not ligada["larga"], f"o cabo tracejado alargou o mapa: {ligada}"
    assert ligada["alto"] - desligada["alto"] <= ligada["linha"] + 1, (
        f"a marca custou mais que a linha dela na altura do mapa: {ligada} e {desligada}")
    assert desligada["m14"] == nada, f"a chave desligada deixou a marca: {desligada}"
    assert lida["m13"] == com and lida["m14"] == nada, (
        f"a entrada que a máquina diz estar no extensor não mostra a marca: {lida}")
    assert not lida["larga"], f"o cabo tracejado alargou o mapa: {lida}"
    assert lida["alto"] - antes["alto"] <= lida["linha"] + 1, (
        f"a marca custou mais que a linha dela na altura do mapa: {lida} e {antes}")
