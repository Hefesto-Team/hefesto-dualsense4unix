#!/usr/bin/env python3
from __future__ import annotations

import contextlib
import re
import threading
from collections.abc import Callable, Iterator
from typing import Any

from hefesto_dualsense4unix.app.actions.home_actions import palavra_do_transporte
from hefesto_dualsense4unix.app.ipc_bridge import (
    alvo_honrado,
    frase_do_ato_do_microfone,
    frase_do_interruptor_de_sensor,
)
from hefesto_dualsense4unix.core.speaker_scale import (
    percentual_do_volume,
    volume_do_percentual,
)
from hefesto_dualsense4unix.interface.cartao_do_controle import (
    ALL_BUTTONS,
    CANAL_NADA_NO_CONTROLE,
    CANAL_SONS_DO_JOGO,
    CANAL_TODO_O_PC,
    DICA_AUDIO_SEM_ENDERECO,
    ROTA_DO_CANAL,
    TEXTO_SELO_SAIDA_MUDA,
    _markup_xy,
    acao_mic,
    dedos_do_inputs,
    dica_do_titulo,
    frase_do_alvo_do_mic,
    rotulo_lightbar,
    saida_muda_do_entry,
    speaker_do_entry,
    uniq_do_entry,
)
from hefesto_dualsense4unix.interface.monta import dono_na_linha, lampadas_do_jogador
from hefesto_dualsense4unix.interface.sensores import (
    ESCALA_ACCEL_G,
    ESCALA_GYRO_GRAUS_S,
    texto_eixo,
    texto_eixo_g,
    texto_toques,
    texto_volume,
)

from . import (
    LUGAR_VAZIO,
    NOME_SEM_LEITURA,
    TRAVESSAO,
    Contexto,
    fios,
    identidade_de,
    poda,
    registrar,
)
from .camada import PAGINAS_DA_SECAO_DOS_CONTROLES


def dedos_do_controle(
    inputs: Any,
) -> tuple[str, tuple[tuple[str, tuple[float, float] | None], ...]]:
    dedos = dedos_do_inputs(inputs)
    if dedos is None:
        import mesa_viva

        return (str(mesa_viva.SEM_LEITOR),
                tuple(("", None) for _ in range(MAX_DEDOS)))
    saida: list[tuple[str, tuple[float, float] | None]] = []
    for indice in range(MAX_DEDOS):
        if indice < len(dedos):
            fx, fy = dedos[indice]
            saida.append(("sim", (round(fx * 100, 1), round(fy * 100, 1))))
        else:
            saida.append(("", None))
    return (texto_toques(len(dedos)), tuple(saida))


def meias_da_barra(estilo: Any) -> tuple[str, str, str]:
    if isinstance(estilo, str):
        estilo = dict(
            p.split(":", 1) for p in estilo.split(";") if ":" in p
        )
    largura = str(estilo.get("width", "0%")).strip().removesuffix("%")
    esquerda = str(estilo.get("left", "50%")).strip().removesuffix("%")
    cor = str(estilo.get("background", ""))
    negativa = float(esquerda or 50) < 50.0
    return (largura if negativa else "0", "0" if negativa else largura, cor)


def texto_do_xy(x: Any, y: Any) -> str:
    return _markup_xy(int(x), int(y)).replace("\n", "<br>")


CURSO_DO_ANALOGICO = 255
REPOUSO_DO_ANALOGICO = 128


def pos_do_analogico(v: Any) -> float:
    return round(int(v) / CURSO_DO_ANALOGICO * 100, 1)


MAX_DEDOS: int = 2

CAMPOS_DA_POSICAO: dict[str, str] = {
    "touch": "pos-touch",
    "touch2": "pos-touch-2",
    "ana-e": "pos-ana-e",
    "ana-d": "pos-ana-d",
}

REPOUSO_DA_POSICAO = pos_do_analogico(REPOUSO_DO_ANALOGICO)

REGRA_DAS_POSICOES = (
    f".ctl .touch .ponto,.ctl .stick .p,.ctl .stick .pj"
    f"{{left:var(--hef-x,{REPOUSO_DA_POSICAO}%);"
    f"top:var(--hef-y,{REPOUSO_DA_POSICAO}%)}}"
)


def texto_da_posicao(xy: tuple[float, float] | None) -> str:
    if xy is None:
        return ""
    return f"{xy[0]},{xy[1]}"


def posicoes_do_controle(
    inputs: Any,
    tem_leitor: bool,
    onde_o_dedo: tuple[float, float] | None,
    onde_o_dedo2: tuple[float, float] | None = None,
) -> dict[str, tuple[float, float] | None]:
    import mesa_viva

    e: dict[str, Any] = inputs if isinstance(inputs, dict) else {}
    return {
        "touch": onde_o_dedo,
        "touch2": onde_o_dedo2,
        **{
            alvo: (
                (pos_do_analogico(mesa_viva._eixo_do_analogico(e, cx)),
                 pos_do_analogico(mesa_viva._eixo_do_analogico(e, cy)))
                if tem_leitor else None
            )
            for alvo, (cx, cy) in (("ana-e", ("lx", "ly")), ("ana-d", ("rx", "ry")))
        },
    }


CAMPOS_DO_JOGO: dict[str, str] = {"ana-e": "pos-ana-e-jogo", "ana-d": "pos-ana-d-jogo"}
ACENDE_O_JOGO: dict[str, str] = {"ana-e": "ana-e-jogo", "ana-d": "ana-d-jogo"}
DICA_DO_PONTO_DO_JOGO = "O que o jogo recebe."
_O_ANALOGICO_DO_ANEL: dict[str, tuple[str, tuple[str, str]]] = {
    "ana-e": ("analogico_esquerdo", ("lx", "ly")),
    "ana-d": ("analogico_direito", ("rx", "ry")),
}


def posicoes_do_jogo(
    entrada: dict[str, Any], nativo: bool, navegacao: bool
) -> dict[str, tuple[float, float] | None]:
    saida: dict[str, tuple[float, float] | None] = dict.fromkeys(CAMPOS_DO_JOGO)
    no_jogo = entrada.get("no_jogo")
    if nativo or navegacao or not isinstance(no_jogo, dict):
        return saida
    mira = _mira_ligada(entrada) is True
    destino = _destino_da_mira(entrada, "destino")
    for alvo, (analogico, eixos) in _O_ANALOGICO_DO_ANEL.items():
        if not (mira and destino == analogico):
            continue
        x, y = (no_jogo.get(eixo) for eixo in eixos)
        if all(isinstance(v, int) and not isinstance(v, bool) for v in (x, y)):
            saida[alvo] = (pos_do_analogico(x), pos_do_analogico(y))
    return saida


def _eixos_do_sensor(
    familia: str, lido: tuple[float, float, float] | None, escala: float, grafia: Any
) -> dict[str, Any]:
    import mesa_viva

    campos: dict[str, Any] = {}
    for i, eixo in enumerate(("x", "y", "z")):
        valor = lido[i] if lido is not None else None
        chave = f"{familia}-{eixo}"
        neg, pos, cor = meias_da_barra(mesa_viva._barra_bipolar(valor, escala))
        campos[chave] = grafia(valor) if valor is not None else str(mesa_viva.SEM_LEITOR)
        campos[f"{chave}-neg"] = neg
        campos[f"{chave}-pos"] = pos
        campos[f"{chave}-cor"] = cor
    return campos


def leitura_viva(
    entrada: dict[str, Any], estado: dict[str, Any] | None = None
) -> dict[str, Any]:
    import mesa_viva

    if estado is None:
        estado = mesa_viva.estado_do_card(entrada)
    aceso = {n: n in estado["glifos_on"] for n in ALL_BUTTONS}

    campos: dict[str, Any] = {f"glifo-{n}": ("sim" if aceso[n] else "") for n in aceso}
    for nome in ("l2", "r2"):
        cru = estado[nome]
        campos[f"{nome}-num"] = f"{cru} / 255"
        campos[f"{nome}-barra"] = cru * 100 // 255
    lx, ly, rx, ry = estado["sticks"]
    campos["xy-l"] = texto_do_xy(lx, ly)
    campos["xy-r"] = texto_do_xy(rx, ry)
    campos.update(_eixos_do_sensor("giro", estado["giro_lido"], ESCALA_GYRO_GRAUS_S, texto_eixo))
    campos.update(
        _eixos_do_sensor("accel", estado["accel_lido"], ESCALA_ACCEL_G, texto_eixo_g)
    )
    return campos


BORDA_SEM_COR = "var(--border-forte)"

TINTA_CLARA = "#f8f8f2"

TINTA_ESCURA = "#1e1f29"

PISO_DA_FOLHA = (".ctl[data-controle],.fita .chip[for],.aba-ctl[data-controle]"
                 "{--plastico:var(--border-forte);--tinta:var(--fg)}")


def seletor_do_plastico(pref: str) -> str:
    return (f'.ctl[data-controle="{pref}"],.fita .chip[for="c-{pref}"],'
            f'.aba-ctl[data-controle="{pref}"]')


def tinta_sobre(borda: str) -> str:
    from hefesto_dualsense4unix.utils.color_contrast import razao_contraste

    bruto = (borda or "").strip().lstrip("#")
    if not borda.startswith("#") or len(bruto) != 6:
        return "var(--fg)"
    rgb = tuple(int(bruto[i:i + 2], 16) for i in (0, 2, 4))

    def _rgb(hexa: str) -> tuple[int, ...]:
        return tuple(int(hexa[i:i + 2], 16) for i in (1, 3, 5))

    clara = razao_contraste(rgb, _rgb(TINTA_CLARA))
    escura = razao_contraste(rgb, _rgb(TINTA_ESCURA))
    return TINTA_CLARA if clara >= escura else TINTA_ESCURA


def regra_do_plastico(pref: str, borda: str) -> str:
    return f"{seletor_do_plastico(pref)}{{--plastico:{borda};--tinta:{tinta_sobre(borda)}}}"


def _monta() -> Any:
    import monta

    return monta


def cor_da_borda(slug: str) -> str:
    from hefesto_dualsense4unix.integrations.cor_do_plastico import tom_para_a_borda

    if not slug:
        return BORDA_SEM_COR
    try:
        do_mapa = str(_monta().cor_da_zona(slug))
    except (Exception, SystemExit):
        return BORDA_SEM_COR
    return tom_para_a_borda(do_mapa) or BORDA_SEM_COR


def folha_do_plastico(mesa: list[dict[str, Any]]) -> str:
    return "\n".join([PISO_DA_FOLHA] + [
        regra_do_plastico(str(c.get("pref")), cor_da_borda(str(c.get("cor") or "")))
        for c in mesa
        if c.get("pref")
    ])


ROTULO_DO_CLIQUE = {"l": "L3", "r": "R3"}
CLICADO = "[%s]"

ROTULO_DA_LUZ_APAGADA = rotulo_lightbar(
    {"lightbar_rgb": [0, 0, 255], "lightbar_source": "sysfs", "lightbar_on": False}, {}
)[0]

HEX_DA_LUZ_APAGADA = "#000000"


def luz_hex(rotulo: str | None, base: tuple[int, ...] | None) -> str:
    import mesa_viva

    if rotulo is None and base is not None:
        return "#{:02X}{:02X}{:02X}".format(*base[:3])
    if rotulo == ROTULO_DA_LUZ_APAGADA:
        return HEX_DA_LUZ_APAGADA
    return str(mesa_viva.SEM_LEITOR)


def _cor_da_barra(rotulo: str | None, base: tuple[int, ...] | None) -> str:
    hex_ = luz_hex(rotulo, base)
    return hex_ if hex_.startswith("#") else ""


ROTULO_DA_LUZ_SEGURADA = rotulo_lightbar({"lightbar_disputada": True}, {})[0]

ROTULO_DA_LUZ_DESCONHECIDA = rotulo_lightbar({}, {})[0]

PALAVRA_DA_LUZ: dict[str | None, str] = {
    ROTULO_DA_LUZ_SEGURADA: "Steam",
    ROTULO_DA_LUZ_DESCONHECIDA: NOME_SEM_LEITURA,
    ROTULO_DA_LUZ_APAGADA: "Apagada",
}

DICA_DA_LUZ = ("Este é o código da cor do jogador, não a cor do controle. "
               "Quem a escolhe é o Hefesto, pela mesma tabela que acende as "
               "cinco lâmpadas.")


def luz_palavra(rotulo: str | None, base: tuple[int, ...] | None) -> str:
    if rotulo in PALAVRA_DA_LUZ:
        return PALAVRA_DA_LUZ[rotulo]
    return luz_hex(rotulo, base)


def luz_porque(rotulo: str | None, base: tuple[int, ...] | None) -> str:
    return DICA_DA_LUZ if rotulo is None and base is not None else str(rotulo or "")


def _bloco_do_speaker(entry: Any) -> dict[str, Any] | None:
    if not isinstance(entry, dict):
        return None
    bloco = entry.get("speaker")
    if not isinstance(bloco, dict):
        dentro = entry.get("inputs")
        bloco = dentro.get("speaker") if isinstance(dentro, dict) else None
    return bloco if isinstance(bloco, dict) else None


NOME_DO_BOTAO_DA_ROTA: dict[int, str] = {
    ROTA_DO_CANAL[CANAL_SONS_DO_JOGO]: "jogo",
    ROTA_DO_CANAL[CANAL_TODO_O_PC]: "pc",
    ROTA_DO_CANAL[CANAL_NADA_NO_CONTROLE]: "nada",
}


def rota_na_tela(entry: Any) -> str:
    bloco = _bloco_do_speaker(entry)
    if bloco is None:
        return ""
    rota = bloco.get("rota")
    if isinstance(rota, bool) or not isinstance(rota, int):
        return ""
    return NOME_DO_BOTAO_DA_ROTA.get(rota, "")


def _byte_da_rota(entry: Any) -> int | None:
    bloco = _bloco_do_speaker(entry)
    if bloco is None:
        return None
    rota = bloco.get("rota")
    return None if isinstance(rota, bool) or not isinstance(rota, int) else rota


_CAMADA_1: dict[str, Any] = {}
_CAMADA_1_QUANDO = [0.0]
_CAMADA_1_LIDA_DE: list[Any] = [None]
_CAMADA_1_EM_VOO = [False]

_CAMADA_1_SELO = [0]


_MEMORIA_DA_VOLTA = threading.local()


@contextlib.contextmanager
def _uma_leitura_por_volta() -> Iterator[None]:
    from hefesto_dualsense4unix.integrations import eleicao_de_microfone

    antes = getattr(_MEMORIA_DA_VOLTA, "lidos", None)
    _MEMORIA_DA_VOLTA.lidos = {}
    try:
        with eleicao_de_microfone.uma_leitura_por_volta():
            yield
    finally:
        _MEMORIA_DA_VOLTA.lidos = antes


def _ler_pelo_dono(argv: list[str]) -> str:
    lidos: dict[tuple[str, ...], str] | None = getattr(_MEMORIA_DA_VOLTA, "lidos", None)
    if lidos is None:
        return audio_saida.rodar_leitura(argv)
    chave = tuple(argv)
    if chave not in lidos:
        lidos[chave] = audio_saida.rodar_leitura(argv)
    return lidos[chave]


def _ler_a_camada_1(entradas: tuple[tuple[str, int | None], ...],
                    na_mesa: tuple[str, ...]) -> dict[str, Any]:
    lido: dict[str, Any] = {}
    for uniq, byte in entradas:
        if not uniq:
            continue
        try:
            lido[uniq] = audio_saida.ler_as_duas_camadas(
                uniq, byte, list(na_mesa), runner=_ler_pelo_dono)
        except Exception:
            continue
    return lido


_SONO: dict[str, str] = {}

_REGRA_DO_SONO: list[bool | None] = [None]


def _ler_o_sono(lido: dict[str, Any]) -> dict[str, str]:
    if not lido:
        return {}
    try:
        saida = _ler_pelo_dono(["pactl", "list", "sinks", "short"])
    except Exception:
        return {}
    fora: dict[str, str] = {}
    for uniq, rota in lido.items():
        sink = getattr(rota, "sink_do_controle", "")
        if sink:
            fora[uniq] = audio_saida.estado_do_canal(saida, sink)
    return fora


def sono_do_canal(uniq: str) -> str:
    return _SONO.get(uniq, "") if uniq else ""


def avisos_do_som(estado: Any) -> int | None:
    bloco = estado.get("som_do_sistema") if isinstance(estado, dict) else None
    avisos = bloco.get("avisos") if isinstance(bloco, dict) else None
    return avisos if isinstance(avisos, int) and not isinstance(avisos, bool) else None


def reler_o_som_na_proxima_pintura() -> None:
    _CAMADA_1_QUANDO[0] = 0.0


def _camada_1(entradas: tuple[tuple[str, int | None], ...],
              na_mesa: tuple[str, ...], avisos: int | None = None) -> dict[str, Any]:
    import time

    if not na_mesa or _CAMADA_1_EM_VOO[0]:
        return _CAMADA_1
    de_quem = (avisos, entradas, na_mesa)
    if _CAMADA_1_QUANDO[0] and de_quem == _CAMADA_1_LIDA_DE[0]:
        return _CAMADA_1
    _CAMADA_1_EM_VOO[0] = True
    _CAMADA_1_QUANDO[0] = time.monotonic()
    _CAMADA_1_LIDA_DE[0] = de_quem
    selo = _CAMADA_1_SELO[0]

    def renovar() -> None:
        try:
            with _uma_leitura_por_volta():
                novo, sono, regra = _ler_a_volta()
            if _CAMADA_1_SELO[0] != selo:
                return
            _CAMADA_1.clear()
            _CAMADA_1.update(novo)
            _SONO.clear()
            _SONO.update(sono)
            _REGRA_DO_SONO[0] = regra
        finally:
            _CAMADA_1_EM_VOO[0] = False

    def _ler_a_volta() -> tuple[dict[str, Any], dict[str, str], bool | None]:
        novo = _ler_a_camada_1(entradas, na_mesa)
        sono = _ler_o_sono(novo)
        try:
            regra = audio_saida.regra_nunca_dorme_instalada()
        except Exception:
            regra = None
        return novo, sono, regra

    fios.soltar("hefesto-rota-camada-1", renovar)
    return _CAMADA_1


_POR_CONTROLE: tuple[dict[str, Any], ...] = (_CAMADA_1, _SONO)


@poda
def _esquecer_o_som_de_quem_saiu(na_mesa: frozenset[str]) -> None:
    for cache in _POR_CONTROLE:
        for uniq in [u for u in cache if u not in na_mesa]:
            cache.pop(uniq, None)
    _CAMADA_1_QUANDO[0] = 0.0
    _CAMADA_1_SELO[0] += 1


LADO_MIC = "mic"
LADO_ALTO = "alto"


def no_do_microfone(entry: Any) -> str:
    if isinstance(entry, dict):
        bloco = entry.get("audio")
        if isinstance(bloco, dict):
            fonte = bloco.get("canal_fonte")
            if isinstance(fonte, str) and fonte:
                return fonte
    recuo = _bloco_do_speaker(entry) or {}
    fonte = recuo.get("canal_fonte")
    return str(fonte) if isinstance(fonte, str) and fonte else ""


def no_do_nivel(entry: Any) -> str:
    from hefesto_dualsense4unix.integrations.fontes_de_captura import fonte_crua_da_voz

    return fonte_crua_da_voz(no_do_microfone(entry))


MIC_SEM_ALVO = "sem-alvo"
MIC_SEM_FONTE = "sem-fonte"


def microfone_apagado(entry: Any) -> str:
    if uniq_do_entry(entry) is None:
        return MIC_SEM_ALVO
    if no_do_microfone(entry):
        return ""
    blocos = (entry.get("audio") if isinstance(entry, dict) else None,
              _bloco_do_speaker(entry))
    disse = any(isinstance(b, dict) and "canal_fonte" in b for b in blocos)
    return MIC_SEM_FONTE if disse else ""


def sink_do_cache(uniq: str) -> str:
    lida = _CAMADA_1.get(uniq)
    return str(getattr(lida, "sink_do_controle", "") or "") if lida else ""


def volume_do_microfone(audio: Any) -> int | None:
    if not isinstance(audio, dict):
        return None
    lido = audio.get("volume_captura")
    if not isinstance(lido, int) or isinstance(lido, bool):
        return None
    return max(0, min(100, lido))


def no_do_alto_falante(uniq: str) -> str:
    sink = sink_do_cache(uniq)
    return f"{sink}.monitor" if sink else ""


def _seguir_as_ondas(alvos: dict[str, str]) -> None:
    try:
        from hefesto_dualsense4unix.integrations import ondas_de_som

        ondas_de_som.o_de_sempre().seguir(alvos)
    except Exception:  # pragma: no cover
        return


def alturas_do_no(no: str) -> tuple[int, ...] | None:
    if not no:
        return None
    try:
        from hefesto_dualsense4unix.integrations import ondas_de_som

        return ondas_de_som.o_de_sempre().alturas(no)
    except Exception:  # pragma: no cover
        return None


def campo_da_onda_calada(lado: str) -> str:
    return f"{lado}-onda-calada"


def campos_da_onda(lado: str, alturas: tuple[int, ...] | None,
                   *, mudo: bool = False) -> dict[str, Any]:
    if mudo and alturas is not None:
        alturas = tuple([_piso_da_onda()] * len(alturas))
    piso = _piso_da_onda()
    fora: dict[str, Any] = {
        f"{lado}-onda-lida": "sim" if alturas else "nao"}
    for i in range(ondas_barras()):
        fora[f"{lado}-onda-{i}"] = (
            alturas[i] if alturas and i < len(alturas) else piso
        )
    return fora


def _piso_da_onda() -> int:
    try:
        from hefesto_dualsense4unix.integrations import ondas_de_som

        return int(ondas_de_som.PISO_PCT)
    except Exception:  # pragma: no cover
        return 16


def ondas_barras() -> int:
    try:
        from hefesto_dualsense4unix.integrations import ondas_de_som

        return int(ondas_de_som.BARRAS)
    except Exception:  # pragma: no cover
        return 14


def aceso_da_rota(uniq: str, entry: Any) -> str:
    lida = _CAMADA_1.get(uniq)
    if lida is None:
        return rota_na_tela(entry)
    return str(lida.botao_aceso)


ROTA_NADA_NO_CONTROLE = "nada"

ROTA_TUDO_NO_CONTROLE = "pc"

BOTOES_DA_FILEIRA_DO_SOM = ("jogo", ROTA_NADA_NO_CONTROLE, ROTA_TUDO_NO_CONTROLE)


def fonte_do_controle(entry: Any) -> str:
    bloco = _bloco_do_speaker(entry) or {}
    fonte = bloco.get("fonte")
    return str(fonte) if fonte in ("mix", "sfx") else ""


def aceso_da_fileira(uniq: str, entry: Any) -> str:
    return aceso_da_rota(uniq, entry)


def junto_na_tela(uniq: str, entry: Any) -> str:
    if aceso_da_fileira(uniq, entry) != "jogo":
        return ""
    return "sim" if fonte_do_controle(entry) == "mix" else ""


def _faces_do_microfone(a: dict[str, Any]) -> tuple[bool, bool]:
    calado = False
    nao_sei = False

    firmware = a.get("mic_mudo")
    if isinstance(firmware, bool):
        calado = calado or firmware
    else:
        nao_sei = True

    desejado = a.get("mic_mudo_desejado")
    if isinstance(desejado, bool):
        calado = calado or desejado

    canal = a.get("canal_ativo")
    if isinstance(canal, bool):
        calado = calado or not canal
    else:
        nao_sei = True

    mudo_do_canal = a.get("canal_mudo")
    if isinstance(mudo_do_canal, bool):
        calado = calado or mudo_do_canal
    elif "canal_mudo" in a:
        nao_sei = True
    else:
        nao_sei = True

    return calado, nao_sei


def selo_composto(a: dict[str, Any]) -> str:
    import mesa_viva

    calado, nao_sei = _faces_do_microfone(a)
    if calado:
        return str(mesa_viva.selo_do_mic(True, True))
    if nao_sei:
        return str(mesa_viva.selo_do_mic(False, False))
    return str(mesa_viva.selo_do_mic(False, True))


NADA_A_DIZER = '<i class="nada"></i>'


def porques_do_som(entry: Any) -> dict[str, str]:
    if uniq_do_entry(entry) is None:
        return {"mic-porque": DICA_AUDIO_SEM_ENDERECO,
                "alto-porque": DICA_AUDIO_SEM_ENDERECO}
    do_mic = acao_mic(entry)
    return {
        "mic-porque": "" if do_mic.sensivel else str(do_mic.dica),
        "alto-porque": "",
    }


def selo_do_som(saida_muda: bool | None) -> str:
    return TEXTO_SELO_SAIDA_MUDA if saida_muda is True else ""


PAGINA = PAGINAS_DA_SECAO_DOS_CONTROLES[0]


def texto_da_bateria(pct: int | None) -> str:
    from hefesto_dualsense4unix.app.actions.status_actions import StatusActionsMixin

    return StatusActionsMixin._bateria_da_mesa(
        {} if pct is None else {"battery_pct": pct})[1]


_NA_TELA_POR_CARGA: dict[str, str] = {
    "descarregando": "",
    "carregando": "Carregando",
    "cheio": "Cheio",
    "fora_de_faixa": "Fora de faixa",
    "erro": "Erro de carga",
}

_ESTADOS_DO_DONO: frozenset[str] | None = None


def estados_de_carga() -> frozenset[str]:
    global _ESTADOS_DO_DONO
    if _ESTADOS_DO_DONO is None:
        from hefesto_dualsense4unix.core.numeros_da_sony import ESTADO_DE_CARGA

        _ESTADOS_DO_DONO = frozenset(ESTADO_DE_CARGA.values())
    return _ESTADOS_DO_DONO


def carga_na_tela(estado: object) -> str:
    if not isinstance(estado, str):
        return ""
    if estado not in estados_de_carga():
        return ""
    return _NA_TELA_POR_CARGA.get(estado, "")


_ENDERECOS: frozenset[str] | None = None

_GESTOS_PUBLICADOS: dict[str, frozenset[str]] = {}


def _publicada(pagina: str) -> str:
    from hefesto_dualsense4unix.interface import onde

    try:
        return onde.pagina(pagina, publicado=True).read_text(encoding="utf-8")
    except OSError:
        return ""


def _enderecos_da_pagina() -> frozenset[str]:
    global _ENDERECOS
    if _ENDERECOS is None:
        doc = "".join(_publicada(pagina) for pagina in PAGINAS_DA_SECAO_DOS_CONTROLES)
        _ENDERECOS = frozenset(re.findall(r'data-campo="([^"]+)"', doc))
    return _ENDERECOS


def a_secao_esta_na_pagina(pagina: str) -> bool:
    if pagina not in _GESTOS_PUBLICADOS:
        _GESTOS_PUBLICADOS[pagina] = frozenset(
            re.findall(r'data-gesto="([^"]+)"', _publicada(pagina)))
    from . import GESTOS

    da_secao = {nome for (_pg, nome), fn in GESTOS.items() if fn.__module__ == __name__}
    return bool(da_secao & _GESTOS_PUBLICADOS[pagina])


PALAVRA_DO_PADRAO = "Padrão"


def volume_em_padrao(ctx: Contexto, uniq: str, lido: tuple[int, bool | None] | None) -> bool:
    secao = _o_som_do_alto_falante(ctx, uniq)
    if isinstance(secao, dict):
        return secao.get("volume_padrao") is True
    return lido is not None and percentual_do_volume(lido[0]) >= 100


def _o_som_do_alto_falante(ctx: Contexto, uniq: str) -> dict[str, Any] | None:
    chave = norm_mac(str(uniq or "").strip()) or ""
    nome = _perfil.nome_do_ativo(getattr(ctx, "state", None)).strip()
    perfil = _perfil.ativo_que_vale(nome) if nome else _o_computador_sem_perfil()
    secao = ((perfil.get("controllers") or {}).get(chave) or {}).get("speaker") \
        or perfil.get("speaker")
    return secao if isinstance(secao, dict) else None


def _o_computador_sem_perfil() -> dict[str, Any]:
    from hefesto_dualsense4unix.profiles import o_padrao_do_computador as opc

    try:
        vista = opc.o_perfil_sem_perfil_ativo()
        return dict(vista.model_dump(mode="json", exclude_unset=True))
    except Exception:
        return {}


def nomes_de_quem_joga() -> dict[str, str]:
    from .nome_do_jogador import nomes_dos_donos

    return nomes_dos_donos()


def _so_se_a_pagina_tiver(campos: dict[str, Any]) -> dict[str, Any]:
    tem = _enderecos_da_pagina()
    return {k: v for k, v in campos.items() if k in tem}


def _quem_joga(nomes: dict[str, str], uniq: str, jogador: Any) -> dict[str, Any]:
    numero = jogador if isinstance(jogador, int) and not isinstance(jogador, bool) else None
    campos: dict[str, Any] = {}
    if numero and numero > 0:
        campos["jogador"] = str(numero)
    quem = dono_na_linha(nomes, uniq, numero if numero and numero > 0 else None, em_html=True)
    if quem:
        campos["quem-joga"] = quem
    return campos


VIAS_DA_ABA = {"USB": "usb", "BT": "bt"}

ABA_DO_LUGAR_VAZIO: dict[str, str] = {"aba-nome": "", "aba-via": "", "aba-dica": ""}


def campos_da_aba(
    nomes: dict[str, str], uniq: str, casa: dict[str, Any], via_na_tela: str
) -> dict[str, str]:
    plastico = str(casa.get("nome") or "")
    nome = dono_na_linha(nomes, uniq, casa.get("jogador"), plastico)
    return {
        "aba-nome": dono_na_linha(nomes, uniq, casa.get("jogador"), plastico, em_html=True),
        "aba-via": VIAS_DA_ABA.get(via_na_tela, ""),
        "aba-dica": f"{nome} · {via_na_tela}" if nome else via_na_tela,
    }


@registrar("02-controles.html")
def pacote(ctx: Contexto) -> dict[str, Any]:
    import mesa_viva

    from hefesto_dualsense4unix.profiles.schema import MODO_AUTOMATICO

    cards = {}
    na_mesa = tuple(str(c.get("uniq") or "") for c in ctx.conectados if c.get("uniq"))
    _camada_1(
        tuple((str(c.get("uniq") or ""), _byte_da_rota(c)) for c in ctx.conectados),
        na_mesa,
        avisos_do_som(getattr(ctx, "state", None)),
    )
    _seguir_o_retorno(ctx.conectados, na_mesa)
    nos_das_ondas: dict[str, str] = {}
    for c in ctx.conectados:
        uniq = str(c.get("uniq") or "")
        if not uniq:
            continue
        for no in (no_do_nivel(c), no_do_alto_falante(uniq)):
            if no:
                nos_das_ondas[no] = uniq
    _seguir_as_ondas(nos_das_ondas)
    nomes = nomes_de_quem_joga()
    for c in ctx.conectados:
        uniq = str(c.get("uniq") or "")
        tem_leitor = isinstance(c.get("inputs"), dict)
        e = c.get("inputs") or {}
        a = c.get("audio") or {}
        mic_volume = volume_do_microfone(a)
        estado = mesa_viva.estado_do_card(c, mic_vol=mic_volume)
        sp_lido = speaker_do_entry(c)
        alto_em_padrao = volume_em_padrao(ctx, uniq, sp_lido)
        selo_do_canal = (mesa_viva.selo_do_alto_falante(
            bool(sp_lido and sp_lido[1]),
            True,
            sem_volume=bool(not alto_em_padrao and estado["alto_pct"] == 0),
        ) if sono_do_canal(uniq) else NADA_A_DIZER)
        rotulo_da_luz, base_da_luz = rotulo_lightbar(c, getattr(ctx, "state", None) or {})
        casa = next((m for m in ctx.mesa if str(m.get("uniq") or "") == uniq), {})

        pct = c.get("battery_pct")
        apertados = estado["glifos_on"]
        _, dedos = dedos_do_controle(e)
        toque_ponto, onde_o_dedo = dedos[0]
        toque_ponto2, onde_o_dedo2 = dedos[1]
        posicoes = posicoes_do_controle(e, tem_leitor, onde_o_dedo, onde_o_dedo2)
        via_na_tela = palavra_do_transporte(c.get("transport"))
        nome_na_tela = identidade_de(c, ctx.mesa)
        ultimo_degrau = identidade_de({"transport": c.get("transport")})
        cards[uniq] = {
            "bateria": texto_da_bateria(pct),
            "bateria-barra": estado["bat"],
            "luz-hex": luz_palavra(rotulo_da_luz, base_da_luz),
            "mic-selo": selo_composto(a),
            "mic-retorno": (mesa_viva.BOTAO_MIC_RETORNO
                            if monitor_do_microfone.esta_ligado(uniq) else ""),
            "mic-num": (
                mic_volume if mic_volume is not None else mesa_viva.SEM_LEITOR
            ),
            "mic-barra": estado["mic_vol"],
            **_so_se_a_pagina_tiver({
                "touchpad": _selo_do_sensor(_toque_ligado(c)),
                "touch-regiao": regiao_do_toque(onde_o_dedo),
            }),
            **{
                campo: (
                    (CLICADO % rot if campo in apertados else rot)
                    if tem_leitor else mesa_viva.SEM_LEITOR
                )
                for campo, rot in (("l3", ROTULO_DO_CLIQUE["l"]),
                                   ("r3", ROTULO_DO_CLIQUE["r"]))
            },
            **_so_se_a_pagina_tiver({
                "mic-ressalva": (
                    mesa_viva.frase_de_quem_te_ouve(a.get("ouvintes_do_mic"))
                    or NADA_A_DIZER
                ),
                "bateria-carga": carga_na_tela(c.get("battery_state")),
                "touch-ponto": toque_ponto,
                "touch-ponto-2": toque_ponto2,
                **_so_se_a_pagina_tiver({
                    CAMPOS_DA_POSICAO[alvo]: texto_da_posicao(xy)
                    for alvo, xy in posicoes.items()
                }),
                **_so_se_a_pagina_tiver({
                    campo: valor
                    for alvo, xy in posicoes_do_jogo(
                        c, _nativo(ctx), _na_navegacao(ctx)).items()
                    for campo, valor in ((CAMPOS_DO_JOGO[alvo], texto_da_posicao(xy)),
                                         (ACENDE_O_JOGO[alvo], "sim" if xy else ""))
                }),
                "alto-estado": (
                    texto_volume(*sp_lido) if sp_lido is not None
                    else mesa_viva.SEM_LEITOR
                ),
                "alto-num": (
                    PALAVRA_DO_PADRAO if alto_em_padrao
                    else estado["alto_pct"] if estado["alto_pct"] is not None
                    else mesa_viva.SEM_LEITOR
                ),
                "alto-barra": (
                    100 if alto_em_padrao
                    else estado["alto_pct"] if estado["alto_pct"] is not None else 0
                ),
                **_so_se_a_pagina_tiver({"alto-padrao": "1" if alto_em_padrao else ""}),
                **campos_da_onda(LADO_MIC, alturas_do_no(no_do_nivel(c))),
                **_so_se_a_pagina_tiver({
                    campo_da_onda_calada(LADO_MIC): (
                        "sim" if _faces_do_microfone(a)[0] else "nao"
                    ),
                }),
                **campos_da_onda(
                    LADO_ALTO,
                    alturas_do_no(no_do_alto_falante(uniq)),
                    mudo=bool(sp_lido is not None and sp_lido[1] is True),
                ),
                **{
                    campo: _selo_do_sensor(_sensor_ligado(c, qual_do_campo))
                    for campo, qual_do_campo in (("giro-ligado", "giroscopio"),
                                                 ("accel-ligado", "acelerometro"))
                },
                "giro-dica": dica_do_giro(c, _nativo(ctx), _na_navegacao(ctx)),
                "mira-fora": mira_fora(_nativo(ctx)),
                **_so_se_a_pagina_tiver({
                    "mira-lado": lado_aceso(c),
                    "inclinacao-parada": _pausa_da_mira(c),
                }),
                "luz-cor": _cor_da_barra(rotulo_da_luz, base_da_luz),
                "lampadas": lampadas_do_jogador(int(casa.get("jogador") or 0) or 1),
                **_so_se_a_pagina_tiver(_quem_joga(nomes, uniq, casa.get("jogador"))),
                **_so_se_a_pagina_tiver(campos_da_aba(nomes, uniq, casa, via_na_tela)),
                "peca": "" if nome_na_tela == ultimo_degrau else nome_na_tela,
                "via": via_na_tela,
                "alto-rota": aceso_da_fileira(uniq, c),
                **_so_se_a_pagina_tiver({"alto-junto": junto_na_tela(uniq, c)}),
                **leitura_viva(c, estado),
                **_so_se_a_pagina_tiver({"botoes": str(casa.get("botoes") or "")}),
                "luz-porque": luz_porque(rotulo_da_luz, base_da_luz),
                **porques_do_som(c),
                "alto-apagado": (
                    "" if uniq_do_entry(c) is not None else MIC_SEM_ALVO
                ),
                "mic-apagado": microfone_apagado(c),
                "card-vpad": dica_do_titulo(c, getattr(ctx, "state", None) or {}) or "",
                "alto-selo": selo_do_som(saida_muda_do_entry(c)) or NADA_A_DIZER,
                "alto-canal": selo_do_canal,
                "alto-canal-corte": ("sim" if mesa_viva.alto_falante_calado(selo_do_canal)
                                     else ""),
                "alto-canal-porque": "",
            }),
        }
    modo_da_aba = _monta().modo_na_tela(modo_dos_controles_do_perfil(_perfil.ativo_que_vale(
        _perfil.nome_do_ativo(getattr(ctx, "state", None)).strip() or None)), ABA_DO_MODO)
    da_pagina = _so_se_a_pagina_tiver({
        "plastico-css": folha_do_plastico(ctx.mesa),
        "fita-peca": [
            "" if str(m.get("nome") or "") == NOME_SEM_LEITURA else str(m.get("nome") or "")
            for m in ctx.mesa
        ],
        "fita-via": [str(m.get("via") or "") for m in ctx.mesa],
        f"{GESTO_DO_MODO}-automatico": "sim" if modo_da_aba == MODO_AUTOMATICO else "",
        **_monta().campo_da_extensao(GESTO_DO_MODO, ABA_DO_MODO, modo_da_aba),
    })
    return {"cards": cards, "mesa": da_pagina, "sem_dono": {},
            LUGAR_VAZIO: {"alto-canal": TRAVESSAO, "alto-canal-corte": "",
                          **_so_se_a_pagina_tiver(ABA_DO_LUGAR_VAZIO)},
            "cobertura": {"pintados": sum(len(v) for v in cards.values()) + len(da_pagina),
                          "sem_dono": 0}}


from hefesto_dualsense4unix.app import audio_saida  # noqa: E402
from hefesto_dualsense4unix.core.ds_output_report import (  # noqa: E402
    SAIDA_L_FONE_R_ALTO_FALANTE,
)
from hefesto_dualsense4unix.core.sysfs_leds import norm_mac  # noqa: E402
from hefesto_dualsense4unix.integrations import (  # noqa: E402
    monitor_do_microfone,
    som_do_controle_na_tv,
    teste_do_microfone,
)

from . import camada as _camada  # noqa: E402
from . import gesto  # noqa: E402
from . import perfil as _perfil  # noqa: E402
from . import ponte as _ponte  # noqa: E402


def _corpo(r: Any) -> dict[str, Any] | None:
    if isinstance(r, dict):
        return r
    return {"status": "ok"} if r else None


def _selo_do_sensor(ligado: bool | None) -> str:
    import mesa_viva

    if ligado is None:
        return str(mesa_viva.SEM_LEITOR)
    return SENSOR_LIGADO if ligado else SENSOR_DESLIGADO


def _sensor_ligado(dele: dict[str, Any], qual: str) -> bool | None:
    bloco = dele.get("sensores")
    if not isinstance(bloco, dict):
        return None
    valor = bloco.get(f"{qual}_ligado")
    return valor if isinstance(valor, bool) else None


def _toque_ligado(dele: dict[str, Any]) -> bool | None:
    bloco = dele.get("sensores")
    if not isinstance(bloco, dict):
        return None
    valor = bloco.get("touchpad")
    return {"ligado": True, "desligado": False}.get(valor) if isinstance(valor, str) else None


def regiao_do_toque(onde: tuple[float, float] | None) -> str:
    if onde is None:
        return ""
    return "esquerda" if onde[0] < 100 / 3 else "direita" if onde[0] >= 200 / 3 else "meio"


def _mira_ligada(dele: dict[str, Any]) -> bool | None:
    bloco = dele.get("mira")
    if not isinstance(bloco, dict):
        return None
    valor = bloco.get("ligada")
    return valor if isinstance(valor, bool) else None


def _analogico_virtual(dele: dict[str, Any]) -> bool | None:
    bloco = dele.get("mira")
    if not isinstance(bloco, dict):
        return None
    valor = bloco.get("virtual")
    return valor if isinstance(valor, bool) else None


def lado_aceso(dele: dict[str, Any]) -> str:
    import mesa_viva

    from hefesto_dualsense4unix.core import roteador_de_movimento as rot

    aceso = _analogico_virtual(dele)
    lado = _destino_da_mira(dele, "lado")
    if aceso is None or lado is None:
        return str(mesa_viva.SEM_LEITOR)
    return lado if aceso else rot.DESTINO_NENHUM


def _destino_da_mira(dele: dict[str, Any], chave: str) -> str | None:
    bloco = dele.get("mira")
    if not isinstance(bloco, dict):
        return None
    valor = bloco.get(chave)
    return valor if isinstance(valor, str) and valor else None


def _pausa_da_mira(dele: dict[str, Any]) -> str:
    bloco = dele.get("mira")
    parada = isinstance(bloco, dict) and bloco.get("parada") is True
    return INCLINACAO_PARADA if parada else "segurada"


DICA_DO_GIRO = "Ligado: o jogo recebe o giro deste controle."

DICA_DO_GIRO_COM_A_MIRA = ("Com o analógico virtual aceso, o giro deste controle vai "
                           "ao jogo pelo analógico direito.")
DICA_DO_GIRO_NO_ESQUERDO = ("Com o analógico virtual aceso, o giro deste controle vai "
                            "ao jogo pelo analógico esquerdo.")
DICA_DO_GIRO_NO_CURSOR = "Com o analógico virtual aceso, o giro deste controle move o cursor."


def _nativo(ctx: Contexto) -> bool:
    estado = getattr(ctx, "state", None) or {}
    return estado.get("native_mode") is True


def _na_navegacao(ctx: Contexto) -> bool:
    from hefesto_dualsense4unix.app.actions.mode_transition import (
        MODE_DESKTOP,
        mode_of_state,
    )

    estado = getattr(ctx, "state", None) or {}
    return bool(estado) and mode_of_state(estado) == MODE_DESKTOP


def dica_do_giro(dele: dict[str, Any], nativo: bool, navegacao: bool = False) -> str:
    if _mira_ligada(dele) is not True or nativo:
        return DICA_DO_GIRO
    destino = (dele.get("mira") or {}).get("destino")
    if navegacao or destino == "mouse":
        return DICA_DO_GIRO_NO_CURSOR
    if destino == "analogico_esquerdo":
        return DICA_DO_GIRO_NO_ESQUERDO
    return DICA_DO_GIRO_COM_A_MIRA


MIRA_NO_NATIVO = "NATIVO"
INCLINACAO_PARADA = "parada"
ROTULO_DA_INCLINACAO = "Mira virtual"
DICA_DA_INCLINACAO = {
    "analogico_esquerdo": "Girar o controle move o analógico esquerdo",
    "analogico_direito": "Girar o controle move o analógico direito",
}
LADO_NO_BOTAO_DO_EXTERNO = {"analogico_esquerdo": "Esquerdo", "analogico_direito": "Direito"}
AVISO_DA_MIRA_SEM_MEDIDA = "Mira por movimento: sem medida"


def mira_fora(nativo: bool) -> str:
    return MIRA_NO_NATIVO if nativo else ""


def mira_do_externo(entrada: dict[str, Any]) -> tuple[str, str]:
    import html

    from hefesto_dualsense4unix.core import roteador_de_movimento as rot

    uniq = str(entrada.get("uniq") or "")
    bloco = entrada.get("mira")
    motivo = bloco.get("motivo") if isinstance(bloco, dict) else None
    if not uniq or not isinstance(bloco, dict) or motivo == rot.FRASE_SEM_SENSOR:
        return "", ""
    aceso = lado_aceso(entrada)
    dono = html.escape(uniq, quote=True)
    sem_mira = ' class="sw sem-mira" aria-disabled="true"' if motivo else ' class="sw"'
    botoes = "".join(
        f'<span class="chip-virtual{" on" if aceso == lado else ""}"><button{sem_mira} '
        f'data-gesto="analogico-lado" data-lado="{lado}" data-uniq="{dono}" '
        f'data-dica="{html.escape(str(motivo or DICA_DA_INCLINACAO[lado]), quote=True)}">'
        f'<span class="p"></span>{ROTULO_DA_INCLINACAO} · {nome}</button></span>'
        for lado, nome in LADO_NO_BOTAO_DO_EXTERNO.items())
    aviso = (f'<div class="ext-aviso">{AVISO_DA_MIRA_SEM_MEDIDA}</div>'
             if motivo == rot.FRASE_SEM_MEDIDA else "")
    return f'<div class="ext-mira">{botoes}</div>', aviso


def _dele(ctx: Contexto, uniq: str) -> dict[str, Any]:
    return ctx.por_uniq(uniq) or next(
        (e for e in getattr(ctx, "externos", ()) if str(e.get("uniq") or "") == uniq), {})


def _uniq(o: dict[str, Any]) -> str:
    return str(o.get("uniq") or "")


def _volume_conhecido(dele: dict[str, Any]) -> dict[str, Any]:
    lido = speaker_do_entry(dele)
    return {"volume": lido[0]} if lido is not None else {}


SOM_SEM_ENDERECO = (
    "o ajuste chegou ao controle, mas o perfil não consegue guardá-lo só "
    "para este controle: "
)

SOM_SEM_VOLUME_PARA_GUARDAR = (
    "A escolha chegou ao controle, mas o perfil só a lembra junto com o "
    "volume. Arraste o volume deste alto-falante uma vez."
)


def _sink_para_o_som(uniq: str, na_mesa: tuple[str, ...]) -> str:
    do_cache = sink_do_cache(uniq)
    if do_cache:
        return do_cache
    return str(audio_saida.sink_do_controle(uniq, list(na_mesa)) or "")


def _fora_do_voo(fn: Callable[[], None]) -> None:
    if not _ponte.dentro_da_janela():
        return
    fios.soltar("hefesto-som-de-confirmacao", fn)


def _confirmar_com_som(ctx: Contexto, uniq: str) -> None:
    na_mesa = tuple(
        str(c.get("uniq") or "") for c in ctx.conectados if c.get("uniq")
    )
    muda = saida_muda_do_entry(ctx.por_uniq(uniq))

    def tocar() -> None:
        try:
            audio_saida.tocar_confirmacao(
                _sink_para_o_som(uniq, na_mesa), saida_muda=muda)
        except Exception:
            return

    _fora_do_voo(tocar)


def _lembrar_do_som(
    ctx: Contexto,
    uniq: str,
    *,
    mic: dict[str, Any] | None = None,
    speaker: dict[str, Any] | None = None,
) -> None:
    if not mic and not speaker:
        return
    nome = _perfil.nome_do_ativo(getattr(ctx, "state", None)).strip()
    chave = norm_mac(str(uniq or "").strip()) or ""

    loader = _perfil._com_o_src()
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import (
        chave as identidade_do_computador,
    )
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import gravar_pelo_gesto

    if not nome:
        if identidade_do_computador(chave or uniq) is None:
            return
    else:
        try:
            loader.load_profile(nome)
        except Exception as erro:
            raise RuntimeError(
                f"o ajuste chegou ao controle, mas não consegui ler o perfil "
                f"{nome!r} para guardá-lo: {erro}") from erro

    gravar_pelo_gesto("som", nome,
                      lambda prof: _o_som_lembrado(ctx, uniq, chave, prof, mic, speaker,
                                                   sem_jogo=not nome),
                      uniq=chave or uniq, origem="interface-nova")


def _o_som_lembrado(ctx: Contexto, uniq: str, chave: str, prof: Any,
                    mic: dict[str, Any] | None,
                    speaker: dict[str, Any] | None, *, sem_jogo: bool = False) -> Any:
    from hefesto_dualsense4unix.app.draft_config import DraftConfig

    draft = DraftConfig.from_profile(prof)
    novo = draft
    adiante: Any = None
    try:
        if mic:
            novo = novo.with_controller_mic(
                chave, novo.effective_mic_for(chave).model_copy(update=mic))
        if speaker:
            base = novo.effective_speaker_for(chave)
            if base.volume is None:
                lido = speaker_do_entry(ctx.por_uniq(uniq))
                if lido is not None:
                    vivo: dict[str, Any] = {"volume": lido[0]}
                    if lido[1] is not None:
                        vivo["muted"] = lido[1]
                    base = base.model_copy(update=vivo)
            alvo = base.model_copy(update=speaker)
            if alvo.volume is None:
                if sem_jogo:
                    return None
                raise RuntimeError(SOM_SEM_VOLUME_PARA_GUARDAR)
            novo = novo.with_controller_speaker(chave, alvo)
        if novo.source_controllers == draft.source_controllers:
            return None
        adiante = novo.to_profile(prof.name, priority=prof.priority)
    except RuntimeError:
        raise
    except Exception as erro:
        raise RuntimeError(f"{SOM_SEM_ENDERECO}{erro}") from erro
    return adiante


@gesto(PAGINAS_DA_SECAO_DOS_CONTROLES, "mic-retorno")
def mic_retorno(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    uniq = _uniq(o)
    if not uniq:
        raise ValueError("mic-retorno: o clique não disse em qual controle")

    if monitor_do_microfone.esta_ligado(uniq):
        monitor_do_microfone.desligar(uniq)
        return

    calado, _nao_sei = _faces_do_microfone(
        (ctx.por_uniq(uniq) or {}).get("audio") or {})
    if calado:
        raise RuntimeError(
            "o microfone deste controle está desligado — aperte o botão de "
            "microfone no próprio controle para ligá-lo, e tente de novo")

    fonte = teste_do_microfone.fonte_do_controle(uniq)
    if not fonte:
        raise RuntimeError(
            "não consegui achar o microfone deste controle para ligar o "
            "retorno")
    na_mesa = tuple(str(c.get("uniq") or "") for c in ctx.conectados if c.get("uniq"))
    destino = _destino_do_retorno(uniq, aceso_da_rota(uniq, ctx.por_uniq(uniq)), na_mesa)
    if not monitor_do_microfone.ligar(uniq, fonte, destino=destino):
        raise RuntimeError(
            "não consegui ligar o retorno do microfone deste controle")


def _destino_do_retorno(uniq: str, rota: str, na_mesa: tuple[str, ...]) -> str:
    sink = _sink_para_o_som(uniq, na_mesa) if rota == ROTA_TUDO_NO_CONTROLE else ""
    lista = _ler_pelo_dono(["pactl", "list", "sinks", "short"])
    padrao = audio_saida.sink_padrao_da_saida(_ler_pelo_dono(["pactl", "get-default-sink"]))
    rota_de_saida = audio_saida.RotaDeSaida(runner=_ler_pelo_dono)
    anterior = rota_de_saida.estado(padrao).anterior if padrao else ""
    return monitor_do_microfone.destino_da_rota(
        rota,
        sink_do_controle=sink,
        sink_padrao=padrao,
        anterior=anterior,
        saidas_medidas=_saidas_medidas(lista),
        e_de_controle=lambda nome: audio_saida.e_saida_de_controle(nome, lista),
    )


_ROTA_DO_RETORNO: dict[str, tuple[str, str, str]] = {}


def _seguir_o_retorno(conectados: Any, na_mesa: tuple[str, ...]) -> None:
    for c in conectados:
        uniq = str(c.get("uniq") or "")
        if not uniq:
            continue
        if not monitor_do_microfone.esta_ligado(uniq):
            _ROTA_DO_RETORNO.pop(uniq, None)
            continue
        lida = _CAMADA_1.get(uniq)
        chave = (aceso_da_rota(uniq, c), sink_do_cache(uniq),
                 str(getattr(lida, "sink_padrao", "") or ""))
        if _ROTA_DO_RETORNO.get(uniq) == chave:
            continue
        _ROTA_DO_RETORNO[uniq] = chave
        fios.soltar("hefesto-retorno-segue", _seguir_um, uniq, chave[0], na_mesa)


def _seguir_um(uniq: str, rota: str, na_mesa: tuple[str, ...]) -> None:
    monitor_do_microfone.seguir(uniq, _destino_do_retorno(uniq, rota, na_mesa))


def mudo(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    uniq, qual = _uniq(o), str(o.get("mudo") or "")
    if not uniq:
        raise ValueError("mudo: o clique não disse em qual controle")
    dele = ctx.por_uniq(uniq)

    if qual == "microfone":
        acao = acao_mic(dele)
        if not acao.sensivel:
            raise RuntimeError(acao.dica)
        agora = bool((dele.get("audio") or {}).get("mic_mudo"))
        corpo = _corpo(p.mic_canal_set_detalhado(agora, uniq=uniq))
        if corpo is None:
            raise RuntimeError(
                "o Hefesto não confirmou o mudo do microfone: ou ele parou, "
                "ou este controle se desligou")
        frase = frase_do_ato_do_microfone(corpo)
        if frase:
            raise RuntimeError(frase)
        confissao = frase_do_alvo_do_mic(alvo_honrado(corpo))
        if confissao:
            raise RuntimeError(confissao)
        return

    raise ValueError(f"mudo: não sei calar {qual!r} — a página manda 'microfone'; o "
                     f"alto-falante se cala pelo volume em 0")


def _dizer_a_fonte_ao_daemon(p: Any, uniq: str, fonte: str) -> None:
    with contextlib.suppress(Exception):
        p.speaker_set(uniq=uniq, fonte=fonte)


@gesto(PAGINAS_DA_SECAO_DOS_CONTROLES, "rota", grava="gravar_pelo_gesto")
def rota(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    reler_o_som_na_proxima_pintura()
    uniq, qual = _uniq(o), str(o.get("rota") or "")
    if not uniq:
        raise ValueError("rota: o clique não disse em qual controle")
    if qual not in BOTOES_DA_FILEIRA_DO_SOM:
        raise ValueError(f"rota: não conheço a rota {qual!r} — a página manda "
                         f"'jogo', 'nada' ou 'pc'")
    na_mesa = [str(c.get("uniq") or "") for c in ctx.conectados if c.get("uniq")]

    if qual == ROTA_NADA_NO_CONTROLE:
        audio_saida.devolver_o_som_do_pc(de=uniq, uniqs_na_mesa=na_mesa)
        if fonte_do_controle(ctx.por_uniq(uniq)) == "mix":
            _dizer_a_fonte_ao_daemon(p, uniq, "sfx")
        som_do_controle_na_tv.ligar(uniq)
        byte_calado = ROTA_DO_CANAL[CANAL_NADA_NO_CONTROLE]
        if not p.speaker_set(rota=byte_calado, uniq=uniq,
                             **_volume_conhecido(ctx.por_uniq(uniq))):
            raise RuntimeError(
                "o Hefesto não confirmou a rota do alto-falante: ou ele "
                "parou, ou este controle se desligou")
        _lembrar_do_som(ctx, uniq, speaker={"fonte": "sfx",
                                            "rota": byte_calado})
        return

    if fonte_do_controle(ctx.por_uniq(uniq)) == "mix":
        _dizer_a_fonte_ao_daemon(p, uniq, "sfx")
        _lembrar_do_som(ctx, uniq, speaker={"fonte": "sfx"})

    som_do_controle_na_tv.desligar(uniq)

    desfecho = (
        audio_saida.mandar_o_som_do_pc(uniq, na_mesa)
        if qual == ROTA_TUDO_NO_CONTROLE
        else audio_saida.devolver_o_som_do_pc(de=uniq, uniqs_na_mesa=na_mesa)
    )
    if qual == ROTA_TUDO_NO_CONTROLE and not desfecho.ok:
        raise RuntimeError(desfecho.motivo)

    byte_da_rota = ROTA_DO_CANAL[
        CANAL_TODO_O_PC if qual == ROTA_TUDO_NO_CONTROLE else CANAL_SONS_DO_JOGO]
    if not p.speaker_set(rota=byte_da_rota, uniq=uniq,
                         **_volume_conhecido(ctx.por_uniq(uniq))):
        raise RuntimeError(
            "o Hefesto não confirmou a rota do alto-falante: ou ele parou, ou "
            "este controle se desligou")
    _confirmar_com_som(ctx, uniq)
    _lembrar_do_som(ctx, uniq, speaker={"rota": byte_da_rota})


VOLUME_MIN, VOLUME_MAX = 0, 100

TEXTO_MIC_SEM_FONTE = (
    "O sistema não vê um microfone neste controle. Nada foi mudado."
)

SENSOR_LIGADO, SENSOR_DESLIGADO = "LIGADO", "DESLIGADO"

SEM_LEITURA_DE_SENSOR = (
    "o Hefesto ainda não disse se este sensor está ligado, e o interruptor "
    "não sabe para que lado ir."
)


@gesto(PAGINAS_DA_SECAO_DOS_CONTROLES, "sensor")
def sensor(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    uniq, qual = _uniq(o), str(o.get("sensor") or "")
    if not uniq:
        raise ValueError("sensor: o clique não disse em qual controle")
    if qual not in ("giroscopio", "acelerometro"):
        raise ValueError(f"sensor: não conheço o sensor {qual!r} — a página "
                         f"manda 'giroscopio' ou 'acelerometro'")
    agora = _sensor_ligado(ctx.por_uniq(uniq), qual)
    if agora is None:
        raise RuntimeError(SEM_LEITURA_DE_SENSOR)
    corpo = _corpo(p.sensor_set_detalhado(**{qual: not agora}, uniq=uniq))
    if corpo is None:
        raise RuntimeError(
            "o Hefesto não confirmou o interruptor do sensor: ou ele parou, "
            "ou este controle se desligou")
    frase = frase_do_interruptor_de_sensor(corpo)
    if frase:
        raise RuntimeError(frase)


SEM_LEITURA_DO_TOUCHPAD = (
    "sem a leitura do touchpad deste controle, o interruptor não sabe para que lado ir."
)


@gesto(PAGINAS_DA_SECAO_DOS_CONTROLES, "touchpad",
       grava="grava o toque deste controle no perfil ativo, pelo daemon")
def touchpad(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    uniq = _uniq(o)
    if not uniq:
        raise ValueError("touchpad: o clique não disse em qual controle")
    agora = _toque_ligado(ctx.por_uniq(uniq))
    if agora is None:
        raise RuntimeError(SEM_LEITURA_DO_TOUCHPAD)
    pedido = "desligado" if agora else "ligado"
    corpo = _corpo(p.sensor_set_detalhado(touchpad=pedido, uniq=uniq))
    if corpo is None:
        raise RuntimeError(
            "o Hefesto não confirmou o touchpad: ou ele parou, ou este controle se desligou")
    frase = frase_do_interruptor_de_sensor({**corpo, "ressalva": None})
    if frase:
        raise RuntimeError(frase)
    if corpo.get("touchpad") not in (None, pedido):
        raise RuntimeError(f"o touchpad deste controle seguiu {corpo['touchpad']}")


SEM_LEITURA_DA_MIRA = (
    "a leitura ainda não chegou deste controle, e o botão da mira não sabe "
    "para que lado ir."
)

MIRA_SEM_O_CONTROLE = (
    "este controle não respondeu à mira: conecte-o de novo e tente outra vez."
)

MIRA_CINZA_NO_NATIVO = _camada.MIRA_CINZA_NO_NATIVO


def _recusa_da_mira(corpo: dict[str, Any]) -> None:
    if corpo.get("status") == "nativo":
        raise RuntimeError(MIRA_CINZA_NO_NATIVO)
    if corpo.get("status") == "sem_movimento":
        raise RuntimeError(str(corpo.get("motivo")))
    if corpo.get("status") != "ok":
        raise RuntimeError(MIRA_SEM_O_CONTROLE)


def escolher_o_lado(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    from hefesto_dualsense4unix.core import roteador_de_movimento as rot

    uniq = _uniq(o)
    if not uniq:
        raise ValueError("analogico-lado: o clique não disse em qual controle")
    lado = str(o.get("lado") or "")
    if lado not in rot.LADOS_DO_VIRTUAL:
        raise ValueError(f"analogico-lado: não conheço o lado {lado!r}")
    corpo = _corpo(p.mira_set_detalhado(lado=lado, uniq=uniq))
    if corpo is None:
        raise RuntimeError(
            "o Hefesto não confirmou o lado: ou ele parou, ou este controle se desligou")
    _recusa_da_mira(corpo)


@gesto(PAGINAS_DA_SECAO_DOS_CONTROLES, "analogico-lado", grava="mira_set_detalhado")
def analogico_lado(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    from hefesto_dualsense4unix.core import roteador_de_movimento as rot

    uniq = _uniq(o)
    lado = str(o.get("lado") or "")
    if uniq and lado in rot.LADOS_DO_VIRTUAL and lado == lado_aceso(_dele(ctx, uniq)):
        corpo = _corpo(p.mira_set_detalhado(ligada=False, uniq=uniq))
        if corpo is None:
            raise RuntimeError(
                "o Hefesto não confirmou a mira: ou ele parou, ou este controle se desligou")
        if corpo.get("status") == "nativo":
            raise RuntimeError(MIRA_CINZA_NO_NATIVO)
        if corpo.get("status") != "ok":
            raise RuntimeError(MIRA_SEM_O_CONTROLE)
        return
    escolher_o_lado(ctx, o, p)


@gesto(PAGINAS_DA_SECAO_DOS_CONTROLES, "volume", grava="gravar_pelo_gesto")
def volume(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    reler_o_som_na_proxima_pintura()
    uniq, qual = _uniq(o), str(o.get("volume") or "")
    if not uniq:
        raise ValueError("volume: o clique não disse em qual controle")
    if (str(o.get("tipo") or "").lower() == "input"
            and str(o.get("evento") or "").lower() == "click"):
        return
    cru = str(o.get("valor") or o.get("v") or "").strip()
    try:
        pedido = int(float(cru))
    except (TypeError, ValueError):
        raise ValueError(
            f"volume: o deslizante mandou {cru!r}, que não é um número") from None
    if not VOLUME_MIN <= pedido <= VOLUME_MAX:
        raise ValueError(f"volume: {pedido} está fora de "
                         f"{VOLUME_MIN}-{VOLUME_MAX}")

    if qual == "microfone":
        corpo = _corpo(p.mic_volume_set_detalhado(pedido, uniq=uniq))
        if corpo is not None and corpo.get("status") == "sem_fonte":
            raise RuntimeError(TEXTO_MIC_SEM_FONTE)
        if corpo is None or corpo.get("status") != "ok":
            raise RuntimeError(
                "o Hefesto não confirmou o volume do microfone: ou ele parou, "
                "ou este controle se desligou")
        confissao = frase_do_alvo_do_mic(alvo_honrado(corpo))
        if confissao:
            raise RuntimeError(confissao)
        _lembrar_do_som(ctx, uniq, mic={"volume": pedido})
        return

    if qual == "alto-falante":
        registrador = volume_do_percentual(pedido)
        if not p.speaker_set(volume=registrador, muted=False, uniq=uniq):
            raise RuntimeError(
                "o Hefesto não confirmou o volume do alto-falante: ou ele "
                "parou, ou este controle se desligou")
        _confirmar_com_som(ctx, uniq)
        _lembrar_do_som(ctx, uniq, speaker={"volume": registrador, "muted": False})
        return

    raise ValueError(f"volume: não sei ajustar {qual!r} — a página manda "
                     f"'microfone' ou 'alto-falante'")


@gesto(PAGINAS_DA_SECAO_DOS_CONTROLES, "volume-padrao", grava="gravar_pelo_gesto")
def volume_padrao(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    from hefesto_dualsense4unix.core.speaker_scale import volume_do_percentual as _reg

    reler_o_som_na_proxima_pintura()
    uniq = _uniq(o)
    if not uniq:
        raise ValueError("volume-padrao: o clique não disse em qual controle")
    if (str(o.get("tipo") or "").lower() == "input"
            and str(o.get("evento") or "").lower() == "click"):
        return
    lido = speaker_do_entry(ctx.por_uniq(uniq))
    estava = volume_em_padrao(ctx, uniq, lido)
    padrao = _reg(100)
    secao = _o_som_do_alto_falante(ctx, uniq)
    guardado = (int(secao["volume"]) if secao is not None
                and secao.get("volume") is not None
                else lido[0] if lido is not None else padrao)
    if estava:
        alvo, lembrar = guardado, {"volume_padrao": False, "volume": guardado}
    else:
        alvo, lembrar = padrao, {"volume_padrao": True, "volume": guardado}
    if not p.speaker_set(volume=alvo, uniq=uniq):
        raise RuntimeError(
            "o Hefesto não confirmou o volume do alto-falante: ou ele parou, ou este controle "
            "se desligou")
    _confirmar_com_som(ctx, uniq)
    _lembrar_do_som(ctx, uniq, speaker=lembrar)


GESTO_DO_MODO = "modo-dos-controles"
ABA_DO_MODO = "02"


def modo_dos_controles_do_perfil(p: dict[str, Any] | None) -> str:
    from hefesto_dualsense4unix.profiles.schema import (
        MODO_AUTOMATICO,
        MODO_PERSONALIZADO,
        extensao_do_modo,
    )

    escrito = p.get("controles_modo") if isinstance(p, dict) else None
    if escrito == MODO_AUTOMATICO or extensao_do_modo(escrito) is not None:
        return str(escrito)
    return MODO_PERSONALIZADO


@gesto(PAGINAS_DA_SECAO_DOS_CONTROLES, GESTO_DO_MODO, grava="gravar_pelo_gesto")
def modo_dos_controles(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    _perfil._com_o_src()
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import gravar_pelo_gesto

    pedido = str(o.get("modo") or "")
    if not _monta().pedido_da_aba(pedido, ABA_DO_MODO):
        raise ValueError(
            f"{GESTO_DO_MODO}: o clique não disse qual modo. O botão manda o `data-modo`; "
            f"um pedido sem ele não vem da tela")
    nome = _perfil.nome_do_ativo(getattr(ctx, "state", None)).strip()
    if _monta().modo_na_tela(
            modo_dos_controles_do_perfil(_perfil.ativo_que_vale(nome)), ABA_DO_MODO) == pedido:
        return
    gravar_pelo_gesto(
        "modo_dos_controles", nome,
        lambda prof: prof.model_copy(update={"controles_modo": pedido}),
        origem="interface-nova")


PONTE = {"mic_canal_set_detalhado", "speaker_set",
         "mic_volume_set_detalhado", "sensor_set_detalhado",
         "mira_set_detalhado"}
METODOS: set[str] = set()


PISO_DA_ABA = 8
PROVAS = [
    {"pagina": PAGINA, "gesto": "rota", "clique": {"rota": "jogo"},
     "chama": [("speaker_set", [],
                {"rota": SAIDA_L_FONE_R_ALTO_FALANTE, "uniq": "aa:bb:cc:00:00:01"})]},
    {"pagina": PAGINA, "gesto": "volume",
     "clique": {"volume": "microfone", "v": "80"},
     "chama": [("mic_volume_set_detalhado", [80], {"uniq": "aa:bb:cc:00:00:01"})]},
    {"pagina": PAGINA, "gesto": "volume",
     "clique": {"volume": "alto-falante", "v": "80"},
     "chama": [("speaker_set", [],
                {"volume": volume_do_percentual(80),
                 "uniq": "aa:bb:cc:00:00:01"})]},
]


def _saidas_medidas(lista: str) -> Iterator[str]:
    from hefesto_dualsense4unix.integrations import porta_do_som

    json_dos_sinks = _ler_pelo_dono(porta_do_som.argv_da_lista("sinks"))
    for nome, _por in audio_saida.saidas_de_volta(lista, json_dos_sinks, ""):
        yield nome
