from __future__ import annotations

import os
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from bancada import ar
from bancada import controle as ct
from bancada.contrato import Aparelho, Cenario, Leitura, Passo

O_AR = ar.Eter()


def _saida() -> Path:
    return Path(os.environ.get("BANCADA_SAIDA", "/tmp"))


class GestosDoAr:
    def __init__(self, eter: ar.Eter = O_AR) -> None:
        self._eter = eter
        self._gestos: dict[str, Callable[[Passo], None]] = {
            "ar.sobe": self._sobe, "ar.pareia": self._pareia, "ar.sai": self._sai, "ar.volta": self._volta,
            "ar.troca_de_adaptador": self._troca, "ar.bluetoothd_reinicia": self._reinicia}
        self.gestos = frozenset(self._gestos)

    def montar(self, cenario: Cenario) -> None:
        return None

    def fazer(self, passo: Passo) -> None:
        self._gestos[passo.faz](passo)

    def desmontar(self) -> None:
        if not self._eter.de_pe:
            return
        mesa = ct.na_mesa()
        try:
            for lugar in self._eter.no_ar:
                controle = mesa.controles.pop(lugar, None) if mesa else None
                if controle is not None and controle.presente:
                    controle.desligar()
        finally:
            self._eter.descer()

    def _mesa(self) -> ct.ControlesVirtuais:
        if (mesa := ct.na_mesa()) is None:
            raise RuntimeError("não há controle virtual na mesa")
        return mesa

    def _quem(self, passo: Passo) -> list[tuple[ar.ControleNoAr, ct.ControleVirtual]]:
        lugares = list(self._eter.no_ar) if passo.em is None else [passo.em]
        return [(self._eter.no_ar[n], self._mesa().controles[n]) for n in lugares]

    def _sobe(self, passo: Passo) -> None:
        self._eter.subir(_saida())

    def _pareia(self, passo: Passo) -> None:
        if passo.em is None:
            raise ValueError("ar.pareia pede o lugar em «em»")
        mesa, modelo = self._mesa(), passo.valores.get("modelo", "dualsense")
        if passo.em in mesa.controles or not 1 <= passo.em <= 4:
            raise ValueError(f"o lugar {passo.em} já tem controle, ou não existe")
        corpo = ct.ler_corpo(modelo, "radio")
        if variante := passo.valores.get("variante"):
            corpo = ar.com_a_variante(corpo, variante)
        no_ar = self._eter.nascer(passo.em, corpo)
        no_ar.adaptador = ar.ADAPTADORES[int(passo.valores.get("adaptador", 0))]
        no_ar.aceita = bool(passo.valores.get("aceita", True))

        def fio(transporte: str) -> ct.Fio:
            return ar.FioDoAr(no_ar) if transporte == "radio" else ct.fio_do_kernel(transporte)

        controle = ct.ControleVirtual(Aparelho(passo.em, "radio", modelo), fio, mesa._escritos.append)
        controle.endereco = no_ar.endereco
        mesa.controles[passo.em] = controle
        self._ligar(controle, no_ar.aceita)

    def _ligar(self, controle: ct.ControleVirtual, tem_de_chegar: bool = True) -> None:
        try:
            self._mesa()._ligar(controle)
        except (ar.RecusadoError, TimeoutError) as erro:
            if tem_de_chegar or not (controle.presente or isinstance(erro, ar.RecusadoError)):
                raise

    def _sai(self, passo: Passo) -> None:
        for no_ar, controle in self._quem(passo):
            no_ar.quem = passo.valores.get("quem", ar.CONTROLE)
            self._mesa()._desligar(controle)
            if passo.valores.get("esquece"):
                no_ar.esquecer()

    def _volta(self, passo: Passo) -> None:
        for no_ar, controle in self._quem(passo):
            no_ar.quem = passo.valores.get("quem", ar.CONTROLE)
            self._ligar(controle, not passo.valores.get("recusada"))

    def _troca(self, passo: Passo) -> None:
        for no_ar, controle in self._quem(passo):
            if controle.presente:
                self._mesa()._desligar(controle)
            no_ar.adaptador = ar.ADAPTADORES[1 - ar.ADAPTADORES.index(no_ar.adaptador)]
            self._mesa()._ligar(controle)

    def _reinicia(self, passo: Passo) -> None:
        self._eter.reiniciar_o_bluetoothd()
        for _no_ar, controle in self._quem(Passo(passo.faz)):
            if controle.presente:
                self._mesa()._desligar(controle)


class OlhoDoAr:
    canais = frozenset({"ar.pareado", "ar.ligado", "ar.adaptador", "ar.no_do_kernel", "ar.vinculos", "ar.sdp"})

    def __init__(self, eter: ar.Eter = O_AR) -> None:
        self._eter = eter

    def comecar(self, cenario: Cenario) -> None:
        return None

    def parar(self) -> None:
        return None

    def ler(self, canal: str, em: int | None, desde: float) -> Sequence[Leitura]:
        if not self._eter.de_pe:
            raise RuntimeError("o ar não subiu")
        quais = self._eter.no_ar if em is None else [n for n in self._eter.no_ar if n == em]
        return [Leitura(canal, n, self._agora(canal, self._eter.no_ar[n]), time.monotonic()) for n in quais]

    def _agora(self, canal: str, no_ar: ar.ControleNoAr) -> Any:
        if canal == "ar.adaptador":
            return no_ar.adaptador
        if canal == "ar.vinculos":
            return no_ar.vinculos
        if canal == "ar.no_do_kernel":
            no = ct.hidraw_do_endereco(no_ar.endereco)
            return no is not None and ct.nos_de_entrada(no) >= ct.NOS_DE_ENTRADA
        if canal == "ar.sdp":
            return no_ar.o_sdp_lido()
        bluez, no = ar._bluez(), no_ar.caminho
        nomes = ("Paired", "Bonded") if canal == "ar.pareado" else ("Connected",)
        return all(bluez.propriedade(no, "org.bluez.Device1", n) is True for n in nomes)


ESTIMULOS = (GestosDoAr,)
OBSERVADORES = (OlhoDoAr,)
