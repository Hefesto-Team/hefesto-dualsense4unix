"""Os primeiros passos: a janela abre uma vez, a faixa lembra depois, a página guarda tudo.

A janela abre na primeira vez em que o registro da instalação aparece e, de novo, só com regra sem
senha nova ou reinício novo pendente; «Fazer depois» liga a faixa, que some quando os passos
acabam ou no fechar da faixa; a linha «Versão» grava pelo ``mudar_a_escolha`` do ``--canal``. O
lar é o ``tmp_path`` com os ``XDG_*`` desviados, e o Mapear da Conexões é dublado.
"""
from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.app.actions import atualizador as at
from hefesto_dualsense4unix.integrations import entrada_a_entrada as ee
from hefesto_dualsense4unix.integrations import registro_da_instalacao as rdi
from hefesto_dualsense4unix.interface import frases_banidas, onde, pacotes
from hefesto_dualsense4unix.interface import primeiros_passos as tela
from hefesto_dualsense4unix.interface.pacotes import a08_conexoes
from hefesto_dualsense4unix.interface.pacotes import primeiros_passos as pp

RAIZ = Path(__file__).resolve().parents[2]
PONTE = "/etc/sudoers.d/49-hefesto-bt-ponte: mover controle"
PLACA = "/etc/sudoers.d/49-hefesto-placa: a placa acordada"
GRUPO = "o grupo hefesto (o acesso ao controle virtual)"


@pytest.fixture(autouse=True)
def lar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    casa = tmp_path / "casa"
    for var, sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_STATE_HOME", ".local/state"),
                     ("XDG_CACHE_HOME", ".cache"), ("XDG_DATA_HOME", ".local/share")):
        (casa / sub).mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(var, str(casa / sub))
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.setattr(pp, "TELA", {**pp.TELA, "aberta": False, "decidido": False, "passo": 1,
                                     "calada": False, "entradas": False, "mapeando": False,
                                     "enviado": "", "aba": "", "lido_em": 0.0, "vez": 0,
                                     "calculado": None, "calculando": False})
    monkeypatch.setattr(rdi, "boot_de_agora", lambda raiz=None: "boot-a")
    monkeypatch.setattr(a08_conexoes, "campos_do_mapear", lambda foto=None: {
        "mapear-estado": "parado", "mapear-porta": "", "mapear-lista": "", "mapear-conta": ""})
    return casa


class MapaDeMentira:
    """O dono do Mapear dublado: guarda o que os gestos pediram e devolve a foto que se pôs."""

    def __init__(self, chamados: list[str]) -> None:
        self.chamados = chamados
        self.foto: dict[str, Any] = {"estado": "esperando", "porta": None, "portas": None,
                                     "calada": False,
                                     "ultima": {"gravou": True}}  # (noqa-acento)
        self.gravou_a_anotada = True

    def foto_sem_esperar(self) -> dict[str, Any]:
        return self.foto

    def esperar_de_novo(self) -> None:
        self.chamados.append("esperar-de-novo")

    def anotar_sem_resposta(self, *, nome: str | None = None, lugar: str | None = None) -> Any:
        self.chamados.append(f"anotar {nome!r} {lugar!r}")
        return ee.Gravacao("", "7", lugar or "", self.gravou_a_anotada)


@pytest.fixture
def mapear(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    chamados: list[str] = []
    mapa = MapaDeMentira(chamados)
    monkeypatch.setattr(ee, "o_mapa", lambda: mapa)
    monkeypatch.setattr(pp, "MAPA_DE_MENTIRA", mapa, raising=False)
    for nome in ("mapear-comecar", "mapear-parar"):
        monkeypatch.setitem(pacotes.GESTOS, ("08-conexoes.html", nome),
                            lambda ctx, o, p, n=nome: chamados.append(n))
    monkeypatch.setattr(a08_conexoes, "mapear_gravar",
                        lambda ctx, o, p: chamados.append(f"gravar {o.get('forma')}"))
    return chamados


def _instalar(regras: list[str], reinicio: list[str], tmp_path: Path, grupo: str = "pronto"
              ) -> rdi.Registro:
    raiz = tmp_path / "raiz"
    (raiz / "etc/udev/rules.d").mkdir(parents=True, exist_ok=True)
    (raiz / rdi.REGRA_DO_CABO).write_text("x")
    (raiz / rdi.REGRA_DO_VIRTUAL).write_text("x")
    registro = rdi.montar(regras, reinicio, [], grupo, raiz=raiz)
    registro.boot = "boot-a"
    rdi.gravar(registro)
    return registro


def _do_zero() -> None:
    pp.TELA.update({"aberta": False, "decidido": False, "passo": 1, "mapeando": False})


def _gesto(nome: str, **o: Any) -> Any:
    fn = pacotes.gesto_da_pagina("01-jogar.html", nome)
    assert fn is not None, nome
    return fn(pacotes.Contexto(state={}), o, None)


def test_sem_registro_nada_abre(tmp_path: Path) -> None:
    assert pp.conteudo("01-jogar.html") == ("", None)
    assert not pp.TELA["aberta"]


def test_a_janela_abre_na_primeira_vez_e_nao_volta_sem_novidade(tmp_path: Path,
                                                               mapear: list[str]) -> None:
    _instalar([PONTE], [GRUPO], tmp_path, grupo="reiniciar")
    caixa, miolo = pp.conteudo("01-jogar.html")
    assert miolo is None and 'data-passo="1"' in caixa and "Primeiros passos" in caixa
    _gesto("bv-seguir")
    _gesto("bv-seguir")
    assert pp.TELA["passo"] == 3 and mapear == ["mapear-comecar"]
    _gesto("bv-seguir")
    assert mapear[-1] == "mapear-parar" and pp.ler_a_marca().entradas
    _gesto("bv-seguir")
    assert not pp.TELA["aberta"]
    marca = pp.ler_a_marca()
    assert marca is not None and not marca.faixa
    assert marca.regras == frozenset({"bt-ponte"}) and marca.reinicios == frozenset({GRUPO})
    _do_zero()
    _instalar([PONTE], [GRUPO], tmp_path, grupo="reiniciar")
    assert pp.conteudo("01-jogar.html") == ("", None)


def test_reabre_com_regra_nova_ou_reinicio_novo(tmp_path: Path) -> None:
    registro = _instalar([PONTE], [], tmp_path)
    marca = pp.Marca(regras=frozenset({"bt-ponte"}))
    assert not pp.deve_abrir(registro, marca, "boot-a")
    assert pp.deve_abrir(_instalar([PONTE, PLACA], [], tmp_path), marca, "boot-a")
    com_reinicio = _instalar([PONTE], ["o driver do DualSense (hid-playstation)"], tmp_path)
    assert pp.deve_abrir(com_reinicio, marca, "boot-a")
    assert not pp.deve_abrir(com_reinicio, marca, "boot-b")
    assert pp.deve_abrir(registro, None, "boot-a")
    assert not pp.deve_abrir(None, None, "boot-a")


def test_fazer_depois_liga_a_faixa_ate_os_passos_acabarem(
        tmp_path: Path, mapear: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    _instalar([PONTE], [GRUPO], tmp_path, grupo="reiniciar")
    pp.conteudo("01-jogar.html")
    _gesto("bv-depois")
    assert not pp.TELA["aberta"]
    caixa, _ = pp.conteudo("05-vibracao.html")
    assert "Faltam 2 passos para terminar a instalação" in caixa
    assert f'href="{tela.PAGINA}"' in caixa
    pp.marcar(entradas=True)
    assert "Falta 1 passo para" in pp.conteudo("01-jogar.html")[0]
    monkeypatch.setattr(rdi, "boot_de_agora", lambda raiz=None: "boot-b")
    assert pp.conteudo("01-jogar.html") == ("", None)


def test_o_fechar_da_faixa_a_esconde(tmp_path: Path, mapear: list[str]) -> None:
    _instalar([PONTE], [GRUPO], tmp_path, grupo="reiniciar")
    pp.conteudo("01-jogar.html")
    _gesto("bv-depois")
    assert "bv-faixa" in pp.conteudo("01-jogar.html")[0]
    _gesto("bv-sem-faixa")
    assert pp.conteudo("01-jogar.html") == ("", None)


def test_a_versao_grava_pelo_caminho_do_terminal(tmp_path: Path) -> None:
    _instalar([PONTE], [], tmp_path)
    assert at.ler_a_escolha().canal == "publicado"
    _gesto("bv-canal", v="dev")
    assert at.ler_a_escolha().canal == "dev"
    pp.TELA["aberta"], pp.TELA["decidido"], pp.TELA["passo"] = True, True, 2
    caixa = pp.conteudo("01-jogar.html")[0]
    assert re.search(r'<button class="on" data-gesto="bv-canal" data-v="dev"', caixa)
    with pytest.raises(ValueError):
        _gesto("bv-canal", v="main")
    assert at.ler_a_escolha().canal == "dev"


def test_a_pagina_mostra_as_tres_partes_e_mede_por_cima(tmp_path: Path,
                                                        mapear: list[str]) -> None:
    _instalar([PONTE], [GRUPO], tmp_path, grupo="reiniciar")
    caixa, miolo = pp.conteudo(tela.PAGINA)
    assert caixa == "" and miolo is not None and not pp.TELA["aberta"]
    assert "Falta reiniciar" in miolo and "Pede a senha" in miolo and "o grupo do Hefesto" in miolo
    _gesto("bv-medir")
    assert "Medir as entradas USB" in pp.conteudo(tela.PAGINA)[0]
    _gesto("bv-gravar-entrada", forma={"nome": "Frente", "lugar": ""})
    _gesto("bv-medi-todas")
    assert mapear == ["mapear-comecar", "gravar {'nome': 'Frente', 'lugar': ''}",
                      "esperar-de-novo", "mapear-parar"]
    assert pp.ler_a_marca().entradas and pp.conteudo(tela.PAGINA)[0] == ""


def test_a_entrada_que_nao_responde_volta_a_esperar(tmp_path: Path, mapear: list[str]) -> None:
    _instalar([PONTE], [], tmp_path)
    pp.conteudo("01-jogar.html")
    _gesto("bv-ir", v="3")
    _gesto("bv-calada")
    assert 'data-entrada="calada"' in pp.conteudo("01-jogar.html")[0]
    _gesto("bv-tentar")
    assert 'data-entrada="esperando"' in pp.conteudo("01-jogar.html")[0]
    assert mapear[-1] == "esperar-de-novo"


def test_sem_a_senha_as_partes_dizem_o_que_falta(tmp_path: Path) -> None:
    registro = rdi.Registro(pulados=["sudo recusado — x", "sudo recusado — y"])
    v = tela.vista_do_registro(registro, "boot-a")
    assert [x.estado for x in v.prontas] == ["Falta", "Falta", "Falta"]
    assert [x.estado for x in v.sem_senha] == ["Pede a senha"] * 3
    assert "deixou 2 passos para depois" in tela.notas(v)
    assert "1 pedem" not in tela.parte_do_fim(v) and "6 pedem a senha" in tela.parte_do_fim(v)


def _frases_do_reinicio() -> set[str]:
    frases: set[str] = set()
    variaveis: dict[str, str] = {}
    for arquivo in (RAIZ / "install.sh", RAIZ / "scripts/lib/camada_de_maquina.sh"):
        texto = arquivo.read_text(encoding="utf-8")
        variaveis.update(dict(re.findall(r'(_PENDENTE_DO_CMDLINE|_pendente)="([^"$]+)"', texto)))
        for dito in re.findall(r'anotar_reinicio_pendente "([^"]+)"', texto):
            frases.add(dito)
    return {variaveis.get(f[2:-1], f) if f.startswith("${") else f for f in frases}


def test_toda_frase_do_reinicio_tem_nome_de_tela() -> None:
    frases = _frases_do_reinicio()
    assert len(frases) >= 10
    sem_nome = sorted(f for f in frases if f not in tela.REINICIO_NA_TELA)
    assert not sem_nome, f"o reinício que a tela diria com nome técnico: {sem_nome}"
    assert tela.reinicio_na_tela(sorted(frases)) == tuple(
        dict.fromkeys(tela.REINICIO_NA_TELA[f] for f in sorted(frases)))


def _textos(doc: str) -> str:
    return re.sub(r"<[^>]+>", " ", re.sub(r"<style[\s\S]*?</style>|<script[\s\S]*?</script>",
                                          " ", doc))


def test_as_telas_sem_vermelho_sem_nome_tecnico_e_sem_frase_banida(tmp_path: Path) -> None:
    registro = rdi.Registro(regras={r: rdi.GRAVADA for r in rdi.REGRAS}, cabo=True,
                            virtual=True, grupo="reiniciar", boot="boot-a",
                            reinicio=list(tela.REINICIO_NA_TELA))
    v = tela.vista_do_registro(registro, "boot-a")
    for passo in (1, 2, 3, 4):
        doc = (tela.janela_passo_a_passo(replace(v, passo=passo)) + tela.faixa(2)
               + tela.pagina_dos_primeiros_passos(v) + tela.janela_das_entradas(v))
        texto = _textos(doc)
        for tecnico in ("hid-", "usb_f_hid", "rtw88", "uhid", "sudoers", "NetworkManager",
                        "kernel (", "boot"):
            assert tecnico not in texto, tecnico
        for frase in frases_banidas.FRASES_BANIDAS:
            assert frase not in texto, frase
        for palavra in frases_banidas.PALAVRAS_BANIDAS:
            assert not re.search(rf"(?<![\wÀ-ÿ]){re.escape(palavra)}(?![\wÀ-ÿ])", texto), palavra
    assert "--red" not in tela.CSS


def test_o_mockup_da_pagina_e_o_que_o_gerador_escreve() -> None:
    from hefesto_dualsense4unix.interface import pagina_dos_primeiros_passos as gerador

    gravado = onde.pagina(tela.PAGINA).read_text(encoding="utf-8")
    novo = "\n".join(linha.rstrip() for linha in gerador.documento().split("\n"))
    assert gravado == novo, ("rode python3 -m "
                             "hefesto_dualsense4unix.interface.pagina_dos_primeiros_passos")


def _maquina_com_duas_entradas(lar: Path) -> None:
    pasta = lar / ".config" / "hefesto-dualsense4unix"
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "maquina.json").write_text(
        '{"version": 1, "mapa": {"faces": [{"nome": "Frente do gabinete", "portas": ["1"]},'
        ' {"nome": "Lateral do gabinete", "portas": ["2"]}],'
        ' "portas": {"1": {"nome": "Frente, a de cima", "usb": 3},'
        ' "2": {"nome": "Lateral, a do leitor", "sem_resposta": true}}}}', encoding="utf-8")


def test_a_lista_das_medidas_vem_do_disco_ate_o_mapear_ler(lar: Path, mapear: list[str]) -> None:
    _maquina_com_duas_entradas(lar)
    pp.TELA["mapeando"] = True
    pp.MAPA_DE_MENTIRA.foto = {"estado": "porta", "calada": False,
                               "porta": {"usb": "3.0", "hub": "", "storm": 0}, "portas": None}
    entradas = pp._entradas()
    assert entradas.estado == "porta" and "<b>Frente, a de cima</b>" in entradas.lista
    assert entradas.conta == "1 medida · 1 sem resposta." and entradas.medidas == 1
    assert "USB 3.0" in entradas.lista and ">Serve</span>" in entradas.lista
    assert '<li class="mudo"' in entradas.lista and "Sem resposta" in entradas.lista
    assert "Para o controle" in entradas.porta and 'class="serve"' in entradas.porta


def test_a_entrada_sem_nome_e_a_conta_da_pagina_seguem_o_dono_e_o_desenho(
        tmp_path: Path, lar: Path, mapear: list[str]) -> None:
    lista = tela.html_da_lista([{"numero": "4", "nome": "", "usb": "2.0"},
                                {"numero": "5", "nome": "Entrada 5", "sem_resposta": True}])
    assert "<b>Entrada 4</b>" in lista and "<b>Entrada 5</b>" in lista
    _maquina_com_duas_entradas(lar)
    _instalar([PONTE], [], tmp_path)
    _caixa, miolo = pp.conteudo(tela.PAGINA)
    assert miolo is not None
    assert '<h2>Entradas USB<span class="e falta">1 medida · 1 sem resposta</span>' in miolo


def test_a_entrada_num_hub_ou_com_queda_vale_evitar(lar: Path, mapear: list[str]) -> None:
    pp.TELA["mapeando"] = True
    pp.MAPA_DE_MENTIRA.foto = {
        "estado": "porta", "calada": False,
        "porta": {"usb": "2.0", "hub": "1-4", "hub_produto": "Hub", "storm": 2},
        "portas": [{"numero": "1", "nome": "Hub da mesa", "usb": "2.0", "hub": "1-4", "storm": 0},
                   {"numero": "2", "nome": "Atrás", "usb": "3.0", "hub": "", "storm": 4},
                   {"numero": "3", "nome": "Frente", "usb": "3.0", "hub": "", "storm": 0}]}
    entradas = pp._entradas()
    assert entradas.lista.count(">Vale evitar</span>") == 2
    assert entradas.lista.count(">Serve</span>") == 1
    assert 'class="evite"' in entradas.porta and "Num hub (Hub)" in entradas.porta


def test_o_aviso_de_meio_minuto_leva_ao_passo_que_nao_responde(
        lar: Path, mapear: list[str]) -> None:
    pp.TELA["mapeando"] = True
    pp.MAPA_DE_MENTIRA.foto = {"estado": "esperando", "porta": None, "portas": [],
                               "calada": True}
    entradas = pp._entradas()
    assert entradas.estado == "calada"
    pp.MAPA_DE_MENTIRA.foto["calada"] = False
    assert pp._entradas().estado == "esperando"
    miolo = tela.miolo_das_entradas(tela.Vista(prontas=(), sem_senha=(), entradas=entradas),
                                    "Continuar")
    assert 'id="bv-forma-calada"' in miolo and 'data-gesto="bv-anotar-entrada"' in miolo
    assert f'maxlength="{tela.MAXIMO_DO_NOME_DA_ENTRADA}"' in miolo


def test_anotar_e_seguir_guarda_a_entrada_sem_resposta(mapear: list[str]) -> None:
    pp.TELA["calada"] = True
    _gesto("bv-anotar-entrada",
           forma={"nome": " Lateral, a do leitor ", "lugar": "Lateral do gabinete"})
    assert mapear == ["anotar 'Lateral, a do leitor' 'Lateral do gabinete'"]
    assert pp.TELA["calada"] is False


def test_anotar_que_nao_gravou_e_recusa(mapear: list[str]) -> None:
    pp.MAPA_DE_MENTIRA.gravou_a_anotada = False
    with pytest.raises(RuntimeError):
        _gesto("bv-anotar-entrada", forma={"nome": "Lateral", "lugar": ""})


def test_salvar_que_nao_gravou_mantem_a_entrada_da_vez(mapear: list[str]) -> None:
    pp.MAPA_DE_MENTIRA.foto = {"estado": "porta", "porta": {},
                               "ultima": {"gravou": False}}  # (noqa-acento)
    with pytest.raises(RuntimeError):
        _gesto("bv-gravar-entrada", forma={"nome": "Frente", "lugar": ""})
    assert "esperar-de-novo" not in mapear
