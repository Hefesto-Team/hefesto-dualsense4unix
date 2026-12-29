#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import os
import selectors
import statistics
import struct
import sys
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

_SCRIPTS = Path(__file__).resolve().parents[1]
for _pasta in (_SCRIPTS / "ensaios", _SCRIPTS, _SCRIPTS.parent / "src"):
    if str(_pasta) not in sys.path:
        sys.path.insert(0, str(_pasta))

import comum
from bancada.contrato import Cenario, Leitura, Passo
from bancada.olhos import Caderno, norm_mac, perguntar_ao_servico
from imu_no_cabo import DS_ACC_RES_PER_G, OFFSET_ACEL_NO_CORPO, PERFIL_DO_TRANSPORTE
from taxa_no_hidraw import apelido_mascarado

from hefesto_dualsense4unix.core.physical_report_reader import extract_estado_do_gatilho
from hefesto_dualsense4unix.utils.xdg_paths import ipc_socket_path

DESCANSO_S = 2.0
JANELA_S = 0.25
AMOSTRAS_POR_JANELA = 4
VEZES_O_DESCANSO = 4.0
PISO_DA_AGITACAO_G = 0.002
FOLGA_DA_GRAVIDADE_G = 0.1
TAXA_DO_CABO_HZ = 250.0
FOLGA_DA_TAXA = 0.02
PISO_DO_RADIO_HZ = 38.0
BURACO_MS = {comum.CABO: 50.0, comum.RADIO: 187.0}
POSICAO_DIREITA, POSICAO_ESQUERDA, EFEITO = 41, 42, 47
LADOS = ("esquerdo", "direito")
APROVADO, REPROVADO, NAO_MEDIDO = "aprovado", "reprovado", "não medido"
SAIDA = {APROVADO: 0, REPROVADO: 1, NAO_MEDIDO: 2}
ORIGEM = {
    "taxa": "cabo 250,0 Hz (medido, 2501 relatórios em 10,000 s) e rádio de 38 Hz para cima (medido, a pior janela), "
            "em docs/protocol/driver-hid-playstation.md; buraco do cabo: 50 ms, o piso do produto; do rádio só se conta",
    "vibracao": f"{VEZES_O_DESCANSO:g} vezes a agitação do descanso: suposta, não há medida publicada; "
                "8192 LSB por g é do driver do kernel",
    "gatilho": "meio byte do efeito (cabo 48, rádio 49) e do estado (cabo 42 e 43, rádio 43 e 44): estrutura publicada "
               "por engenharia reversa (USBGetStateData), confiança média; o valor de cada efeito é suposto",
}


class Pousada:
    def __init__(self, transporte: str) -> None:
        self.transporte = transporte
        self.corpo = PERFIL_DO_TRANSPORTE[transporte]["corpo"]
        self.descanso: list[float] = []
        self.modulos: list[float] = []
        self.base = 0.0
        self._janela: list[tuple[int, int, int]] = []
        self._inicio = self._janela_de = self._ultimo = self._segundo_de = -1.0
        self._no_segundo = 0
        self._gatilhos: dict[str, int] = {}

    def receber(self, dados: bytes, agora: float) -> list[tuple[str, Any]]:
        estado = extract_estado_do_gatilho(dados)
        if estado is None:
            return []
        if self._inicio < 0:
            self._inicio = self._janela_de = self._ultimo = self._segundo_de = agora
        return [*self._do_ritmo(agora), *self._do_gatilho(dados, estado), *self._da_agitacao(dados, agora)]

    def _do_ritmo(self, agora: float) -> list[tuple[str, Any]]:
        visto: list[tuple[str, Any]] = []
        vao = (agora - self._ultimo) * 1000.0
        self._ultimo = agora
        if vao > BURACO_MS[self.transporte]:
            visto.append(("entrada.buraco", round(vao, 1)))
        passou = agora - self._segundo_de
        if passou >= 1.0:
            visto.append(("entrada.taxa", round(self._no_segundo / passou, 1)))
            self._segundo_de, self._no_segundo = agora, 0
        self._no_segundo += 1
        return visto

    def _do_gatilho(self, dados: bytes, estado: tuple[int, int]) -> list[tuple[str, Any]]:
        efeito = dados[self.corpo + EFEITO]
        agora = {
            "pousado.gatilho.esquerdo.estado": estado[0], "pousado.gatilho.direito.estado": estado[1],
            "pousado.gatilho.esquerdo.posicao": dados[self.corpo + POSICAO_ESQUERDA] & 0x0F,
            "pousado.gatilho.direito.posicao": dados[self.corpo + POSICAO_DIREITA] & 0x0F,
            "pousado.gatilho.esquerdo.efeito": efeito >> 4, "pousado.gatilho.direito.efeito": efeito & 0x0F}
        mudou = [(canal, valor) for canal, valor in agora.items() if self._gatilhos.get(canal) != valor]
        self._gatilhos = agora
        return mudou

    def _da_agitacao(self, dados: bytes, agora: float) -> list[tuple[str, Any]]:
        visto: list[tuple[str, Any]] = []
        if agora - self._janela_de >= JANELA_S:
            if len(self._janela) >= AMOSTRAS_POR_JANELA:
                visto = self._fechar_a_janela(agora)
            self._janela, self._janela_de = [], agora
        self._janela.append(struct.unpack_from("<3h", dados, self.corpo + OFFSET_ACEL_NO_CORPO))
        return visto

    def _fechar_a_janela(self, agora: float) -> list[tuple[str, Any]]:
        eixos = list(zip(*self._janela, strict=True))
        agitacao = math.sqrt(sum(statistics.pvariance(e) for e in eixos)) / DS_ACC_RES_PER_G
        if agora - self._inicio <= DESCANSO_S:
            self.descanso.append(agitacao)
            self.modulos.append(math.sqrt(sum(statistics.fmean(e) ** 2 for e in eixos)) / DS_ACC_RES_PER_G)
            return []
        if not self.base:
            self.base = max(statistics.median(self.descanso or [0.0]), PISO_DA_AGITACAO_G)
        return [("pousado.vibracao", round(agitacao / self.base, 2))]

    def por_que_nao_descansou(self) -> str:
        if len(self.descanso) < 3:
            return "faltou amostra no descanso"
        if abs(statistics.median(self.modulos) - 1.0) > FOLGA_DA_GRAVIDADE_G:
            return f"o acelerômetro parado diz {statistics.median(self.modulos):.3f} g, e não 1 g"
        if max(self.descanso) > VEZES_O_DESCANSO * max(statistics.median(self.descanso), PISO_DA_AGITACAO_G):
            return "o controle se mexeu durante o descanso"
        return ""


class OlhoPousado:
    canais = frozenset({"entrada.taxa", "entrada.buraco", "pousado.vibracao",
                        *(f"pousado.gatilho.{lado}.{o}" for lado in LADOS for o in ("estado", "posicao", "efeito"))})

    def __init__(self) -> None:
        self.caderno = Caderno()
        self.pousadas: dict[int, Pousada] = {}
        self.nomes: dict[int, str] = {}
        self.erros: dict[int, str] = {}
        self._pare = threading.Event()
        self._fio: threading.Thread | None = None

    def comecar(self, cenario: Cenario) -> None:
        self.caderno.limpar()
        if cenario.nivel == "pousado":
            self.abrir(comum.fisicos(comum.descobrir_aparelhos()))
            time.sleep(DESCANSO_S + JANELA_S)

    def abrir(self, aparelhos: Sequence[Any], abre: Callable[..., Any] = comum.abrir_no_hidraw) -> None:
        nos: dict[int, tuple[int, Any]] = {}
        self._pare.clear()
        for lugar, aparelho in enumerate(aparelhos, 1):
            self.nomes[lugar] = f"{apelido_mascarado(aparelho)} ({aparelho.transporte})"
            try:
                no = abre(aparelho.caminho_hidraw, escrita=False)
            except (OSError, comum.PortaFechadaError) as erro:
                self.erros[lugar] = str(erro)
                continue
            os.set_blocking(no.fd, False)
            nos[no.fd] = (lugar, no)
            self.pousadas[lugar] = Pousada(aparelho.transporte)
        self._fio = threading.Thread(target=self._ouvir, args=(nos,), name="olho-pousado", daemon=True)
        self._fio.start()

    def _ouvir(self, nos: dict[int, tuple[int, Any]]) -> None:
        with selectors.DefaultSelector() as seletor:
            for fd in nos:
                seletor.register(fd, selectors.EVENT_READ)
            while nos and not self._pare.is_set():
                for chave, _ in seletor.select(0.1):
                    lugar, no = nos[chave.fd]
                    try:
                        self.recebeu(lugar, os.read(chave.fd, 1024), time.monotonic())
                    except BlockingIOError:
                        continue
                    except OSError as erro:
                        self.erros[lugar] = f"o controle saiu no meio: {erro.strerror}"
                        seletor.unregister(chave.fd)
                        nos.pop(chave.fd)
                        no.fechar()
        for _, no in nos.values():
            no.fechar()

    def recebeu(self, lugar: int, dados: bytes, agora: float) -> None:
        for canal, valor in self.pousadas[lugar].receber(dados, agora):
            self.caderno.anotar(canal, lugar, valor, agora)

    def ler(self, canal: str, em: int | None, desde: float) -> Sequence[Leitura]:
        if not self.pousadas or em in self.erros or em not in (None, *self.pousadas):
            raise RuntimeError(self.erros.get(em or 1, "nenhum DualSense aberto para medir"))
        return self.caderno.ler(canal, em, desde)

    def parar(self) -> None:
        self._pare.set()
        if self._fio is not None:
            self._fio.join(timeout=5)
            self._fio = None


FILME: list[tuple[float, int, str, Any]] = []


def pedir_ao_servico_de_pe(metodo: str, **params: Any) -> dict[str, Any]:
    return perguntar_ao_servico(str(ipc_socket_path()), metodo, **params)


class LuzPousada:
    gestos = frozenset({"pousado.luz"})

    def __init__(self, pedir: Callable[..., Mapping[str, Any]] = pedir_ao_servico_de_pe,
                 descobrir: Callable[[], Sequence[Any]] = lambda: comum.fisicos(comum.descobrir_aparelhos()),
                 dormir: Callable[[float], None] = time.sleep, relogio: Callable[[], float] = time.monotonic) -> None:
        self.pedir, self.descobrir, self.dormir, self.relogio = pedir, descobrir, dormir, relogio
        self.uniqs: dict[int, str] = {}
        self._desfazer: dict[tuple[str, str], tuple[str, dict[str, Any]]] = {}

    def montar(self, cenario: Cenario) -> None:
        FILME.clear()
        self.uniqs = {lugar: norm_mac(aparelho.mac) or "" for lugar, aparelho in enumerate(self.descobrir(), 1)}

    def fazer(self, passo: Passo) -> None:
        lugares = sorted(self.uniqs) if passo.em is None else [passo.em]
        if not lugares or not set(lugares) <= set(self.uniqs):
            raise RuntimeError(f"nenhum DualSense no lugar {passo.em or 1}")
        if not passo.valores or not set(passo.valores) <= {"barra", "brilho", "jogador", "microfone"}:
            raise ValueError(f"pousado.luz não entende {passo.valores}")
        if "barra" in passo.valores:
            self._na_barra(lugares, list(passo.valores["barra"]), float(passo.valores.get("brilho", 1.0)))
        if "jogador" in passo.valores:
            self._no_jogador(lugares, [bool(x) for x in passo.valores["jogador"]])
        if "microfone" in passo.valores:
            self._no_microfone(lugares, bool(passo.valores["microfone"]))
        self.dormir(passo.por_s)

    def _pedir(self, lugar: int, luz: str, valor: Any, metodo: str, **params: Any) -> Mapping[str, Any]:
        quando = self.relogio()
        resposta = self.pedir(metodo, uniq=self.uniqs[lugar], **params)
        FILME.append((quando, lugar, luz, valor))
        return resposta

    def _na_barra(self, lugares: Sequence[int], cor: list[int], brilho: float) -> None:
        for lugar in lugares:
            self._desfazer[self.uniqs[lugar], "barra"] = ("led.set", {"camada": "extensao", "soltar": True})
            feito = self._pedir(lugar, "barra", [*cor, brilho], "led.set", rgb=cor, brightness=brilho, camada="extensao")
            if not feito.get("aplicado_em"):
                raise RuntimeError(f"a barra do controle {lugar} não acendeu: no Modo Nativo o serviço não a escreve")

    def _numeros(self) -> dict[str, list[bool] | None]:
        return {norm_mac(c.get("uniq")) or "": c.get("luzes_do_numero")
                for c in self.pedir("daemon.state_full").get("controllers") or ()}

    def _no_jogador(self, lugares: Sequence[int], luzes: list[bool]) -> None:
        uniqs = [self.uniqs[lugar] for lugar in lugares]
        if any((uniq, "jogador") not in self._desfazer for uniq in uniqs):
            havia = self._numeros()
            for uniq in uniqs:
                if not (bits := havia.get(uniq)):
                    raise RuntimeError("o serviço não diz as luzes de jogador de antes, e sem elas não há o que repor")
                self._desfazer.setdefault((uniq, "jogador"), ("led.player_set", {"bits": list(bits)}))
        for lugar in lugares:
            self._pedir(lugar, "jogador", luzes, "led.player_set", bits=luzes)
        ficou = self._numeros()
        if any(ficou.get(uniq) != luzes for uniq in uniqs):
            raise RuntimeError("as luzes de jogador não ficaram como pedidas: com dois controles ou mais, o número da "
                               "partida manda nelas; ponha o modo Navegação")

    def _no_microfone(self, lugares: Sequence[int], aceso: bool) -> None:
        for lugar in lugares:
            self._desfazer[self.uniqs[lugar], "microfone"] = ("mic.led.set", {"aceso": None, "de_fora": True})
            feito = self._pedir(lugar, "microfone", aceso, "mic.led.set", aceso=aceso, de_fora=True)
            if feito.get("status") != "ok":
                raise RuntimeError(f"a luz do microfone do controle {lugar} não obedeceu ({feito.get('status')}): "
                                   "com o microfone aberto ela não se apaga; deixe-o mudo")

    def desmontar(self) -> None:
        erros = []
        while self._desfazer:
            (uniq, luz), (metodo, params) = self._desfazer.popitem()
            try:
                self.pedir(metodo, uniq=uniq, **params)
            except (OSError, ValueError) as erro:
                erros.append(f"{luz}: {erro}")
        if erros:
            raise RuntimeError(f"a luz de antes não voltou inteira: {'; '.join(erros)}")


class OlhoDoFilme:
    canais = frozenset({"pousado.luz.filme"})

    def comecar(self, cenario: Cenario) -> None:
        return None

    def ler(self, canal: str, em: int | None, desde: float) -> Sequence[Leitura]:
        meus = [x for x in FILME if em in (None, x[1])]
        if not meus:
            return []
        return [Leitura(canal, em, [[round(quando - FILME[0][0], 4), *resto] for quando, *resto in meus], meus[-1][0])]

    def parar(self) -> None:
        return None


def _valores(olho: OlhoPousado, canal: str, lugar: int) -> list[Any]:
    return [x.valor for x in olho.ler(canal, lugar, 0.0)]


def julgar_taxa(olho: OlhoPousado, lugar: int) -> tuple[str, str]:
    taxas, buracos = _valores(olho, "entrada.taxa", lugar), _valores(olho, "entrada.buraco", lugar)
    if len(taxas) < 3:
        return NAO_MEDIDO, "menos de 3 s de entrada"
    hz, transporte = statistics.fmean(taxas), olho.pousadas[lugar].transporte
    conta = f"{hz:.1f} Hz, {len(buracos)} buraco(s) acima de {BURACO_MS[transporte]:g} ms, o maior {max(buracos, default=0):g} ms"
    if transporte == comum.CABO:
        bom = abs(hz - TAXA_DO_CABO_HZ) <= TAXA_DO_CABO_HZ * FOLGA_DA_TAXA and not buracos
    else:
        bom = hz >= PISO_DO_RADIO_HZ
    return (APROVADO if bom else REPROVADO), conta


def julgar_vibracao(olho: OlhoPousado, lugar: int) -> tuple[str, str]:
    porque = olho.pousadas[lugar].por_que_nao_descansou()
    vezes = _valores(olho, "pousado.vibracao", lugar)
    if porque or not vezes:
        return NAO_MEDIDO, porque or "nada chegou depois do descanso"
    fortes = [v >= VEZES_O_DESCANSO for v in vezes]
    conta = (f"pico de {max(vezes):.1f} vezes o descanso ({olho.pousadas[lugar].base:.4f} g), "
             f"{sum(fortes) * JANELA_S:.2f} s vibrando, {'ainda vibrava no fim' if fortes[-1] else 'parado no fim'}")
    return (APROVADO if any(fortes) and not fortes[-1] else REPROVADO), conta


def julgar_gatilho(olho: OlhoPousado, lugar: int) -> tuple[str, str]:
    contas, armou, ja_estava = [], False, False
    for lado in LADOS:
        efeito = _valores(olho, f"pousado.gatilho.{lado}.efeito", lugar)
        if not efeito:
            return NAO_MEDIDO, "nada chegou do controle"
        estado = _valores(olho, f"pousado.gatilho.{lado}.estado", lugar)
        ja_estava = ja_estava or efeito[0] != 0
        armou = armou or (efeito[0] == 0 and any(efeito[1:]))
        contas.append(f"{lado}: efeito {efeito}, estado {estado}")
    conta = "; ".join(contas)
    if armou:
        return APROVADO, conta
    return (NAO_MEDIDO, f"o efeito já estava armado no começo; {conta}") if ja_estava else (REPROVADO, conta)


MEDIDAS: dict[str, tuple[Callable[[OlhoPousado, int], tuple[str, str]], str]] = {
    "taxa": (julgar_taxa, "não encoste no controle"),
    "vibracao": (julgar_vibracao, "mande agora uma vibração de 2 s e espere ela acabar"),
    "gatilho": (julgar_gatilho, "arme agora um efeito num gatilho, sem apertar"),
}


def main(argumentos: Sequence[str] | None = None) -> int:
    ler = argparse.ArgumentParser(prog="pousado.py")
    ler.add_argument("medida", choices=tuple(MEDIDAS))
    ler.add_argument("--segundos", type=float, default=10.0)
    ler.add_argument("--json", action="store_true")
    opcoes = ler.parse_args(argumentos)
    julgar, gesto = MEDIDAS[opcoes.medida]
    olho = OlhoPousado()
    olho.abrir(comum.fisicos(comum.descobrir_aparelhos()))
    print(f"Descanso de {DESCANSO_S:g} s com o controle parado na mesa", file=sys.stderr, flush=True)
    time.sleep(DESCANSO_S + JANELA_S)
    print(f"Já: {gesto}", file=sys.stderr, flush=True)
    time.sleep(opcoes.segundos)
    olho.parar()
    linhas = []
    for lugar, nome in sorted(olho.nomes.items()):
        veredito, conta = (NAO_MEDIDO, olho.erros[lugar]) if lugar in olho.erros else julgar(olho, lugar)
        linhas.append({"lugar": lugar, "controle": nome, "medida": opcoes.medida, "veredito": veredito,
                       "visto": conta, "origem": ORIGEM[opcoes.medida]})
    if not linhas:
        linhas.append({"lugar": 0, "controle": "", "medida": opcoes.medida, "veredito": NAO_MEDIDO,
                       "visto": "nenhum DualSense ligado", "origem": ORIGEM[opcoes.medida]})
    for linha in linhas:
        print(json.dumps(linha, ensure_ascii=False) if opcoes.json else
              f"{linha['lugar']}  {linha['controle']}  {linha['veredito']}: {linha['visto']}\n   faixa: {linha['origem']}")
    return max(SAIDA[str(x["veredito"])] for x in linhas)


ESTIMULOS: tuple[Callable[[], Any], ...] = (LuzPousada,)
OBSERVADORES: tuple[Callable[[], Any], ...] = (OlhoPousado, OlhoDoFilme)

if __name__ == "__main__":
    raise SystemExit(main())
