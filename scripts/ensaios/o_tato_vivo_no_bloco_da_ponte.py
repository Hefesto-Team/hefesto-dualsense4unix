#!/usr/bin/env python3
"""o_tato_vivo_no_bloco_da_ponte.py — o firmware obedece ao R2 dentro do 0x10 de um 0x36?

A PERGUNTA (O-TATO-VIVO-CABE-NO-RADIO-01, item 2)
-------------------------------------------------
A ponte do som manda um ``0x36`` por quadro, com o bloco ``0x10`` (o ``common``). Se o firmware
aceitar o efeito do gatilho DENTRO desse ``0x10``, o tiro e a luz podem ir no ``0x36`` que já
está no ar, a custo zero em fatias, e o motor do tato vivo deixa de escrever o ``0x31`` dele. Que
o firmware aceite é SUPOSIÇÃO: este instrumento mede.

O DESENHO
---------
Quem diz se o quadro valeu é o próprio aparelho, no byte 47 do corpo do report de entrada (o
efeito ativo do R2, bits 0-3)::

    assentar            0x31, R2 desligado                     a base
    controle positivo   0x31, R2 em modo arma                  o byte 47 tem de mudar
                        0x31, R2 desligado                     volta à base
    controle negativo   0x36, R2 em arma, CRC ERRADO           o byte 47 NÃO pode mudar
    o caso              0x36, R2 em arma, CRC certo, no 0x10   mudou: obedece · igual: não obedece
    fim                 0x31, R2 desligado

O ``0x36`` leva o ``0x11``, o ``0x10`` com o R2 e o ``0x12`` de silêncio, a forma que a ponte
manda sem o som. Se o controle positivo não mudar o byte, ou o negativo mudar, o instrumento não
separa aceito de descartado e o veredito é ``inconclusivo``.

Porta: o broker (``comum.abrir_no_hidraw``). RECUSA com o daemon no ar: o laço dele escreve
``0x31`` com o contador dele no mesmo enlace. Escreve no aparelho? SIM, só o bloco do R2.
Só pelo rádio, sem jogo aberto. Em seco (``--em-seco``) monta e descreve os quadros, sem aparelho.

USO
    o_tato_vivo_no_bloco_da_ponte.py --listar
    o_tato_vivo_no_bloco_da_ponte.py --em-seco
    o_tato_vivo_no_bloco_da_ponte.py --alvo <MAC>
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass

_AQUI = os.path.dirname(os.path.abspath(__file__))
if _AQUI not in sys.path:
    sys.path.insert(0, _AQUI)

from a_sequencia_do_radio import (
    Porta,
    PortaDoHidraw,
    common_do_r2,
    crc_confere,
)
from a_sequencia_do_radio import quadro as quadro_0x31
from comum import RADIO, abrir_no_hidraw, cabecalho_do_instrumento, estado_do_daemon, resumo
from escrita_pelo_broker import (
    alvos_da_mesa,
    escolher_alvo,
    linha_do_caderno,
    listar,
    mascarar,
)

from hefesto_dualsense4unix.core.ds_output_report import BT_CRC_SEED, bt_crc32
from hefesto_dualsense4unix.integrations import alto_falante_bt as af
from hefesto_dualsense4unix.integrations import haptica_bt

LINHA_DO_MAPA = "plataforma.escrita_crua@dualsense"
FONTE = "scripts/ensaios/o_tato_vivo_no_bloco_da_ponte.py"
ID_DO_VEREDITO = "tato-vivo-no-bloco-da-ponte-veredito"
SUSPEITO = "o firmware obedece ao efeito do R2 dentro do 0x10 de um 0x36"
ESPERA_S = 0.25

OBEDECE = "obedece"
NAO_OBEDECE = "não obedece"
INCONCLUSIVO = "inconclusivo"


def quadro_0x36(armado: bool, numero: int, *, crc_valido: bool = True) -> bytes:
    """O ``0x36`` com o ``0x10`` do R2 e a háptica de silêncio; ``crc_valido=False`` estraga o CRC."""
    pkt = bytearray(
        af.montar_relatorio_combinado(
            seq=numero & 0x0F,
            controle=af.controle_de_audio_035(
                contador_de_quadros=numero & 0xFF, com_microfone=False
            ),
            common=bytes(common_do_r2(armado)),
            haptico=haptica_bt.bloco_de_silencio(),
            quadro_de_som=None,
        )
    )
    if not crc_valido:
        pkt[-1] ^= 0xFF
    return bytes(pkt)


def crc_do_0x36_confere(quadro: bytes) -> bool:
    """O CRC-32 do ``0x36`` (semente de saída) bate com o corpo."""
    return bt_crc32(quadro[:-4], seed=BT_CRC_SEED) == int.from_bytes(quadro[-4:], "little")


@dataclass(frozen=True)
class Medida:
    base: int | None
    positivo: int | None
    de_volta: int | None
    negativo: int | None
    caso: int | None
    crc_do_negativo_errado: bool
    crc_do_caso_certo: bool

    @property
    def instrumento_vale(self) -> bool:
        """O positivo mexeu o byte, a base voltou e o negativo não o mexeu."""
        if None in (self.base, self.positivo, self.de_volta, self.negativo):
            return False
        return (
            self.positivo != self.base
            and self.de_volta == self.base
            and self.negativo == self.base
            and self.crc_do_negativo_errado
            and self.crc_do_caso_certo
        )

    @property
    def veredito(self) -> str:
        if not self.instrumento_vale or self.caso is None:
            return INCONCLUSIVO
        return OBEDECE if self.caso != self.base else NAO_OBEDECE


def medir(porta: Porta, *, n: int = 7, espera: float = ESPERA_S) -> Medida:
    """A sequência inteira; o gatilho termina desligado, aconteça o que acontecer."""
    negativo_enviado = quadro_0x36(True, n + 4, crc_valido=False)
    caso_enviado = quadro_0x36(True, n + 5)
    try:
        porta.escrever(quadro_0x31(False, n))
        base = porta.ler_efeito(espera)
        porta.escrever(quadro_0x31(True, n + 1))
        positivo = porta.ler_efeito(espera)
        porta.escrever(quadro_0x31(False, n + 2))
        de_volta = porta.ler_efeito(espera)
        porta.escrever(negativo_enviado)
        negativo = porta.ler_efeito(espera)
        porta.escrever(quadro_0x31(False, n + 3))
        porta.ler_efeito(espera)
        porta.escrever(caso_enviado)
        caso = porta.ler_efeito(espera)
    finally:
        porta.escrever(quadro_0x31(False, n + 6))
    return Medida(
        base=base,
        positivo=positivo,
        de_volta=de_volta,
        negativo=negativo,
        caso=caso,
        crc_do_negativo_errado=not crc_do_0x36_confere(negativo_enviado),
        crc_do_caso_certo=crc_do_0x36_confere(caso_enviado),
    )


def linhas_do_caderno(medida: Medida, transporte: str = "radio") -> list[str]:
    """A linha do veredito, na ordem do caderno. Só proposta: quem roda escreve."""
    return [linha_do_caderno(
        id=ID_DO_VEREDITO,
        linha_id=LINHA_DO_MAPA,
        transporte=transporte,
        suspeito=SUSPEITO,
        presente="sim",
        resultado=medida.veredito,
        observado_por="aparelho",
        fonte=FONTE,
        nota=(f"byte 47 do R2: base {medida.base}, positivo {medida.positivo}, "
              f"de volta {medida.de_volta}, negativo {medida.negativo}, caso {medida.caso}"),
    )]


def descrever(quadros: Sequence[tuple[str, bytes]]) -> list[str]:
    """Uma linha por quadro: o nome, o tamanho, o id e o CRC conferido."""
    linhas = []
    for nome, q in quadros:
        crc = crc_do_0x36_confere(q) if q[0] == af.DEGRAU_COMBINADO else crc_confere(q)
        linhas.append(f"  {nome:<26} id 0x{q[0]:02x}  {len(q):3d} B  CRC {'certo' if crc else 'ERRADO'}")
    return linhas


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--listar", action="store_true")
    ap.add_argument("--em-seco", action="store_true", help="monta e descreve os quadros; nada vai ao aparelho")
    ap.add_argument("--alvo", help="MAC (inteira ou mascarada) ou nome do hidraw")
    ap.add_argument("--espera", type=float, default=ESPERA_S, help="a janela de leitura de cada quadro")
    args = ap.parse_args()

    if args.em_seco:
        print("EM SECO: nada é escrito. Os quadros da medida:\n")
        for linha in descrever([
            ("0x31 R2 desligado", quadro_0x31(False, 7)),
            ("0x31 R2 em arma", quadro_0x31(True, 8)),
            ("0x36 R2 em arma, CRC errado", quadro_0x36(True, 11, crc_valido=False)),
            ("0x36 R2 em arma, CRC certo", quadro_0x36(True, 12)),
        ]):
            print(linha)
        return 0
    pergunta = "o firmware obedece ao efeito do R2 dentro do 0x10 de um 0x36?"
    print(cabecalho_do_instrumento(
        "o_tato_vivo_no_bloco_da_ponte", pergunta,
        bibliotecas=["hefesto_dualsense4unix.integrations.alto_falante_bt"],
        escreve_no_aparelho=True, daemon_precisa_parar=True))
    aparelhos = alvos_da_mesa()
    if args.listar or not args.alvo:
        print("\ncontroles físicos pelo rádio:")
        print(listar(aparelhos, so_transporte=RADIO))
        return 0
    if estado_do_daemon().rodando:
        print("\nRECUSO: o daemon está no ar e escreve 0x31 com o contador dele no mesmo enlace.")
        return 2
    alvo = escolher_alvo(aparelhos, args.alvo)
    if alvo is None or alvo.transporte != RADIO:
        print(f"alvo {args.alvo!r} não está na mesa pelo rádio.")
        return 1

    no = abrir_no_hidraw(alvo.caminho_hidraw, escrita=True)
    print(f"\nalvo ....... {mascarar(alvo.mac)}  ({alvo.caminho_hidraw})")
    print(f"porta ...... {getattr(no, 'linha_de_relatorio', 'broker')}")
    porta = PortaDoHidraw(no.fd)
    try:
        medida = medir(porta, espera=args.espera)
    finally:
        porta.escrever(quadro_0x31(False, 0))
        no.fechar()
    print(f"  byte 47 do R2: base {medida.base}  positivo {medida.positivo}  "
          f"de volta {medida.de_volta}  negativo {medida.negativo}  caso {medida.caso}")
    print(f"  o instrumento separa aceito de descartado: {'sim' if medida.instrumento_vale else 'NÃO'}")
    print("\nLINHA PROPOSTA PARA O CADERNO (docs/data/ensaios.csv — quem roda escreve):")
    for linha in linhas_do_caderno(medida):
        print(linha)
    print(resumo(f"o firmware {medida.veredito} ao R2 dentro do 0x10 do 0x36."))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
