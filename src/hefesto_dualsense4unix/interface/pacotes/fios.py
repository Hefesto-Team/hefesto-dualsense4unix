"""Os fios da interface nascem aqui, com nome (O-FIO-DA-JANELA-NUNCA-ESPERA-01).

O fio da janela é o do GTK: o que espera ali (subprocesso, `/sys`, IPC) congela a
janela inteira. O trabalho que espera vem para um fio daqui, e a resposta volta pelo
escaninho de quem pediu (o tique seguinte a lê) ou por `GLib.idle_add`.

Os dois fios com o endereço no nome (`mesa_viva`, `a05_vibracao`) e o do diário (`abrir.py`)
montam o próprio `Thread` e o registram em `registro_dos_fios`, que este pacote usa: a régua 4
de `test_o_registro_copiado_nao_entrega_o_endereco.py` os lê por `Thread(name=mascarar(…))`, e o
diário nasce antes da janela, sem importar as abas.
"""
from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

from hefesto_dualsense4unix.interface import registro_dos_fios as registro_dos_fios


def soltar(nome: str, alvo: Callable[..., Any], *args: Any) -> threading.Thread:
    """Roda `alvo(*args)` num fio `daemon` chamado `nome`, já de pé.

    O alvo vai como veio, sem embrulho: a régua que troca `threading.Thread`
    por um fio na hora (ou o anota) continua vendo o `target` de quem pediu.
    """
    if not nome:
        raise ValueError("fio sem nome: diga o que ele faz")
    fio = registro_dos_fios.registrar(
        threading.Thread(target=alvo, args=args, name=nome, daemon=True))
    fio.start()
    return fio


def ao_mesmo_tempo(nome: str, *leituras: Callable[[], Any]) -> tuple[Any, ...]:
    """As `leituras` ao mesmo tempo, a primeira no fio de quem chama e cada outra num fio `nome-N`.

    Volta quando todas voltarem, com os resultados na ordem; a exceção da primeira que falhou,
    na ordem, sobe a quem chamou. A espera é a da leitura mais lenta, e não a soma.
    """
    resultados: list[Any] = [None] * len(leituras)
    erros: list[BaseException | None] = [None] * len(leituras)

    def ler(i: int) -> None:
        try:
            resultados[i] = leituras[i]()
        except BaseException as erro:
            erros[i] = erro

    outros = [registro_dos_fios.registrar(
        threading.Thread(target=ler, args=(i,), name=f"{nome}-{i}", daemon=True))
        for i in range(1, len(leituras))]
    for fio in outros:
        fio.start()
    if leituras:
        ler(0)
    for fio in outros:
        fio.join()
    for erro in erros:
        if erro is not None:
            raise erro
    return tuple(resultados)


def vivos() -> list[threading.Thread]:
    """Os fios registrados que ainda correm; a suíte os pergunta ao fim de cada teste."""
    return registro_dos_fios.vivos()


class AindaNaoChegou(BaseException):
    """A leitura cara saiu para um fio e não voltou: este tique não pinta a aba.

    Quem levanta é o pacote, no fio da janela; quem pega é o `Piloto._tique`, que devolve
    `True` e deixa a pintura para o tique seguinte. A página fica como estava, que é o que
    a tela já mostrava enquanto a janela esperava a leitura, só que sem congelar.

    Herda de `BaseException` de propósito: os pacotes embrulham a leitura num
    `except Exception` que pinta «não deu», e a primeira leitura ainda no ar não é falha.
    """


_NA_JANELA = [False]


def ligar_a_janela(ligada: bool = True) -> None:
    """O processo da janela liga ao subir e desliga ao sair."""
    _NA_JANELA[0] = ligada


def no_fio_da_janela() -> bool:
    """`True` se quem chama é o fio do GTK do processo da janela, que nunca espera."""
    return _NA_JANELA[0] and threading.current_thread() is threading.main_thread()
