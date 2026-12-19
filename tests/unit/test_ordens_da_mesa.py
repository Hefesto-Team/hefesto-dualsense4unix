from __future__ import annotations

import ast
from pathlib import Path

from tests.unit import ensaio_das_ordens as ensaio
import pytest

from hefesto_dualsense4unix.integrations import ordens_da_mesa as ordens
from hefesto_dualsense4unix.integrations.censo_do_barramento import Censo


def leitura(**campos: object) -> ordens.Leitura:
    base: dict[str, object] = {
        "censo": ensaio.censo(),
        "entradas": ensaio.entradas(),
    }
    base.update(campos)
    return ordens.Leitura(**base)  # type: ignore[arg-type]


def chaves(catalogo: tuple[ordens.Ordem, ...]) -> tuple[str, ...]:
    return tuple(ordem.chave for ordem in catalogo)


def test_o_catalogo_dispara_exatamente_o_que_foi_medido() -> None:
    achadas = chaves(ordens.catalogo(leitura()))
    assert achadas == (
        ordens.R1_RADIO_LARGO_NO_MESMO_HUB,
        ordens.R3_DONGLE_ATRAS_DE_HUB,
        ordens.R4_TECLADO_SO_NO_HUB,
    )


def test_uma_regra_produz_no_maximo_uma_ordem() -> None:
    achadas = chaves(ordens.catalogo(leitura()))
    assert len(achadas) == len(set(achadas))


def test_r1_ve_atraves_do_busnum() -> None:
    ordem = ordens.radio_largo_no_mesmo_hub(leitura())
    assert ordem is not None
    assert "4-1.1.2" in ordem.arranjo
    assert "3-1.1.4" in ordem.arranjo


def test_r1_ve_o_hub_cujos_dois_lados_tem_numeros_diferentes() -> None:
    censo, entradas = ensaio.ensaio_do_hub_em_numeros_diferentes()
    ordem = ordens.radio_largo_no_mesmo_hub(
        ordens.Leitura(censo=censo, entradas=entradas)
    )
    assert ordem is not None, (
        "R1 ficou cega num hub cujos dois lados têm números diferentes — "
        "a régua voltou a casar os lados por número em vez de pelo `peer`"
    )


def test_r1_cala_quando_o_peer_nao_costura_nada() -> None:
    sem_peer = tuple(
        no_de_entrada
        for no_de_entrada in ensaio.entradas()
        if not no_de_entrada.no.startswith(("3-1", "4-1"))
    )
    assert ordens.radio_largo_no_mesmo_hub(leitura(entradas=sem_peer)) is None


def test_r1_nao_chuta_wifi() -> None:
    ordem = ordens.radio_largo_no_mesmo_hub(leitura())
    assert ordem is not None
    todo_o_texto = " ".join(
        [ordem.acao] + [linha.texto for linha in ordem.linhas]
    ).lower()
    assert "wi-fi" not in todo_o_texto
    assert "wifi" not in todo_o_texto
    assert "802.11" not in todo_o_texto
    assert ordens.SEM_NOME.lower() in todo_o_texto


def test_r1_chama_pelo_nome_que_o_usuario_declarou() -> None:
    ordem = ordens.radio_largo_no_mesmo_hub(
        leitura(nomes_declarados={"2357:012d": "o adaptador de rede"})
    )
    assert ordem is not None
    assert "o adaptador de rede" in ordem.acao


def test_r2_nao_acusa_a_webcam() -> None:
    webcam = ensaio.aparelho(
        "3-3", pai="usb3", busnum=3, devpath="3", pci=ensaio.PCI_DO_HUB,
        classe="0e", subclasse="01", protocolo="00", vid="046d", pid="082d",
        produto="HD Pro Webcam C920",
    )
    ordem = ordens.dois_radios_colados(
        leitura(
            censo=ensaio.censo(mais=(webcam,)),
            vizinhas=(("7", "8"),),
            ocupante_da_entrada={"7": "3-1.2", "8": "3-3"},
        )
    )
    assert ordem is None


def test_r2_acusa_quando_os_dois_lados_irradiam() -> None:
    ordem = ordens.dois_radios_colados(
        leitura(
            vizinhas=(("7", "8"),),
            ocupante_da_entrada={"7": "3-1.2", "8": "3-1.1.4"},
        )
    )
    assert ordem is not None
    assert ordem.chave == ordens.R2_DOIS_RADIOS_COLADOS


def test_r2_cala_sem_o_desenho_do_usuario() -> None:
    assert ordens.dois_radios_colados(leitura(vizinhas=())) is None


def test_r3_nao_acusa_dongle_de_dongle() -> None:
    ordem = ordens.dongle_atras_de_hub(leitura())
    assert ordem is not None
    texto = " ".join(linha.texto for linha in ordem.linhas).lower()
    assert "um do outro" not in texto
    assert "outro adaptador" not in texto
    assert "hub" in texto


def test_r3_diz_uma_frase_de_portugues_inteira() -> None:
    for quantos, esperada in (
        (3, "2 de 3 adaptadores BT passam por um hub."),
        (1, "1 de 1 adaptador BT passa por um hub."),
    ):
        frase = (
            f"{quantos - 1 or 1} de {quantos} "
            + ordens._plural(quantos, "adaptador BT passa",
                             "adaptadores BT passam")
            + " por um hub."
        )
        assert frase == esperada, (
            f"a frase do R3 saiu {frase!r} e devia ser {esperada!r}. O verbo "
            f"mora num lugar só — o `_plural` conjuga e o sufixo começa na "
            f"preposição. Foi assim que «chegam passam» chegou à tela.")


def test_r3_nao_tem_verbo_dobrado_na_frase_que_vai_para_a_tela() -> None:
    ordem = ordens.dongle_atras_de_hub(leitura())
    assert ordem is not None
    texto = " ".join(linha.texto for linha in ordem.linhas)
    for a in ("chega", "chegam"):
        for b in ("passa", "passam"):
            assert f"{a} {b}" not in texto, (
                f"a frase do R3 tem «{a} {b}» — dois verbos colados, que é o "
                f"defeito lido na tela em 19/09: {texto!r}")
    assert "passa" in texto or "passam" in texto, (
        f"a frase do R3 perdeu o verbo inteiro: {texto!r}")


def test_r3_calada_sem_buraco_livre() -> None:
    ordem = ordens.dongle_atras_de_hub(
        leitura(entradas=ensaio.entradas(sem=ensaio.NOS_LIVRES))
    )
    assert ordem is not None
    assert ordem.destino == ""
    assert ordem.acao == ""
    assert ordem.tem_acao is False
    assert ordens.SEM_DESTINO in ordem.ganho_esperado.texto


def test_r3_nao_oferece_destino_dentro_do_proprio_hub() -> None:
    ordem = ordens.dongle_atras_de_hub(
        leitura(entradas=ensaio.entradas(sem=ensaio.NOS_LIVRES))
    )
    assert ordem is not None
    assert "3-1-port3" not in ordem.acao
    assert ordem.acao == ""


def test_r3_cala_para_o_adaptador_na_ponta_do_extensor(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.app.actions.config import secao_exame
    from hefesto_dualsense4unix.integrations import (
        bateria_do_computador,
        censo_do_barramento,
        entradas_do_gabinete,
    )
    from hefesto_dualsense4unix.utils import maquina

    monkeypatch.setattr(censo_do_barramento, "ler_o_barramento", ensaio.censo)
    monkeypatch.setattr(entradas_do_gabinete, "listar_entradas", ensaio.entradas)
    monkeypatch.setattr(bateria_do_computador, "tem_bateria", lambda: False)

    def acusados(externo: bool | None = None, interno: bool | None = None) -> str:
        declarada = maquina.MaquinaConfig(mapa=maquina.MapaDaMesa(portas={
            "9": maquina.PortaDeclarada(caminho="3-1.2", extensor=externo),
            "12": maquina.PortaDeclarada(caminho="3-1.1.4", extensor=interno),
        }))
        ordem = ordens.dongle_atras_de_hub(secao_exame.leitura_das_ordens(declarada))
        return "" if ordem is None else ordem.arranjo

    sem_extensor = acusados()
    assert "3-1.2" in sem_extensor and "3-1.1.4" in sem_extensor, (
        f"sem extensor, os dois adaptadores atrás do hub seguem acusados: {sem_extensor!r}")
    so_o_interno = acusados(externo=True)
    assert "3-1.1.4" in so_o_interno and "3-1.2" not in so_o_interno, (
        "o mapa chama de boa a entrada na ponta do extensor e a faixa mandou tirar o "
        f"adaptador dela: {so_o_interno!r}")
    assert acusados(externo=True, interno=True) == "", (
        "com todo adaptador na ponta de um extensor, a ordem do hub se cala")


def test_r4_cala_com_teclado_direto() -> None:
    direto = ensaio.aparelho(
        "1-1", pai="usb1", busnum=1, devpath="1", pci=ensaio.PCI_DA_PLACA,
        classe="03", subclasse="01", protocolo="01", vid="04d9", pid="0169",
    )
    assert ordens.teclado_so_no_hub(
        leitura(censo=ensaio.censo(mais=(direto,)))
    ) is None


def test_r4_nao_promete_radio() -> None:
    ordem = ordens.teclado_so_no_hub(leitura())
    assert ordem is not None
    assert "não muda o rádio" in ordem.ganho_esperado.texto


def test_r4_cala_sem_teclado_nenhum() -> None:
    assert ordens.teclado_so_no_hub(
        leitura(censo=ensaio.censo(sem=("3-1.4",)))
    ) is None


def test_r5_r6_calam_neste_ensaio() -> None:
    assert ordens.dongle_dorme(leitura()) is None
    assert ordens.entrada_reclamou_de_corrente(leitura()) is None


@pytest.mark.parametrize(
    ("regra", "campo", "valor", "chave"),
    [
        (ordens.dongle_dorme, "controle", "auto", ordens.R5_DONGLE_DORME),
        (
            ordens.entrada_reclamou_de_corrente,
            "excesso",
            3,
            ordens.R6_ENTRADA_RECLAMOU_DE_CORRENTE,
        ),
    ],
)
def test_r5_r6_falam_quando_o_numero_muda(
    regra: object, campo: str, valor: object, chave: str
) -> None:
    doente = ensaio.aparelho(
        "3-1.1.4", pai="3-1.1", busnum=3, devpath="1.1.4",
        pci=ensaio.PCI_DO_HUB, atras_de_hub=True, classe="e0", subclasse="01",
        protocolo="01", vid="2357", pid="0604", **{campo: valor},  # type: ignore[arg-type]
    )
    sadios = tuple(
        a for a in ensaio.APARELHOS if a.nome_do_kernel != "3-1.1.4"
    )
    ordem = regra(  # type: ignore[operator]
        leitura(censo=Censo(aparelhos=(*sadios, doente)))
    )
    assert ordem is not None
    assert ordem.chave == chave


def test_nenhuma_ordem_publica_serial() -> None:
    seriais = set(ensaio.SERIAIS.values())
    for ordem in ordens.catalogo(leitura()):
        texto = " ".join([ordem.acao, ordem.arranjo] + [
            linha.texto for linha in ordem.linhas
        ])
        for serial in seriais:
            assert serial.lower() not in texto.lower()


def test_nenhuma_ordem_cita_milimetro_nem_altura() -> None:
    proibidas = ("mm", "milímetro", "centímetro", "altura da antena", "visada")
    for ordem in ordens.catalogo(leitura()):
        texto = " ".join(
            [ordem.acao] + [linha.texto for linha in ordem.linhas]
        ).lower()
        for palavra in proibidas:
            assert palavra not in texto


def test_toda_fonte_que_a_ordem_cita_existe_no_repositorio() -> None:
    raiz = Path(__file__).resolve().parents[2]
    modulo = ast.parse(Path(ordens.__file__).read_text(encoding="utf-8"))
    escritas = {
        chave.value.value
        for no in ast.walk(modulo)
        if isinstance(no, ast.Call)
        for chave in no.keywords
        if chave.arg == "fonte"
        and isinstance(chave.value, ast.Constant)
        and chave.value.value
    }
    assert escritas, "nenhuma fonte escrita nas ordens: a régua ficou sem o que conferir"
    sumidas = sorted(fonte for fonte in escritas if not (raiz / fonte).is_file())
    assert not sumidas, f"a ordem aponta para fonte que não existe no repositório: {sumidas}"
    de_terceiro = [
        linha
        for ordem in ordens.catalogo(leitura())
        for linha in ordem.linhas
        if linha.selo == ordens.ESPECIFICACAO_DE_TERCEIRO
    ]
    assert de_terceiro, "o ensaio deixou de emitir ordem com o selo de terceiro"
    for linha in de_terceiro:
        assert linha.fonte in escritas, (
            f"a linha «{linha.texto}» tem o selo de terceiro e não diz de onde tirou"
        )


def test_nao_medi_e_nao_declarado_sao_frases_diferentes() -> None:
    assert ordens.NAO_MEDI != ordens.NAO_DECLARADO
    assert ordens.NAO_MEDI not in ordens.NAO_DECLARADO
    assert ordens.NAO_DECLARADO not in ordens.NAO_MEDI


def test_sem_desenho_a_acao_diz_o_que_falta_para_apontar() -> None:
    ordem = ordens.radio_largo_no_mesmo_hub(leitura())
    assert ordem is not None
    assert ordens.NAO_DECLARADO in ordem.acao
    assert "há 4 livres" in ordem.acao


def test_com_desenho_a_acao_aponta_o_numero_do_usuario() -> None:
    ordem = ordens.radio_largo_no_mesmo_hub(
        leitura(entradas_livres_declaradas=("4",))
    )
    assert ordem is not None
    assert ordem.destino == "4"
    assert ordem.acao.endswith("para a Entrada 4")
    assert ordens.NAO_DECLARADO not in ordem.acao


def test_a_terceira_linha_existe_sempre() -> None:
    for ordem in ordens.catalogo(leitura()):
        assert ordem.ganho_esperado.texto.strip()
        assert len(ordem.linhas) == 3


def test_o_destino_e_uma_entrada_livre_de_outra_controladora() -> None:
    ordem = ordens.dongle_atras_de_hub(leitura(
        entradas_livres_declaradas=("9", "2"),
        ocupante_da_entrada={"9": "3-1.1.3", "2": "1-2"},
    ))
    assert ordem is not None
    assert ordem.destino == "2"
    assert ordem.acao.endswith("para a Entrada 2")


def test_duas_ordens_nao_mandam_para_a_mesma_entrada() -> None:
    catalogo = ordens.catalogo(leitura(
        entradas_livres_declaradas=("1", "2"),
        ocupante_da_entrada={"1": "1-1", "2": "1-2"},
    ))
    assert [ordem.destino for ordem in catalogo if ordem.destino] == ["1", "2"]


def test_com_desenho_e_sem_numero_que_sirva_a_acao_nao_cobra_o_desenho() -> None:
    ordem = ordens.dongle_atras_de_hub(leitura(
        entradas_livres_declaradas=("9",),
        ocupante_da_entrada={"9": "3-1.1.3"},
    ))
    assert ordem is not None
    assert ordem.destino == ""
    assert ordem.acao == "Leve um dos adaptadores Bluetooth para uma entrada de outra controladora"
