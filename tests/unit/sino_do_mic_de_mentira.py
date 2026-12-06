"""O sino do microfone (``IController.ouvir_o_mic``) num backend dublado.

O laço das bordas só lê depois do sino (O-BOTAO-DO-MIC-AVISA-NINGUEM-PERGUNTA-01): o dublê que
move o contador do aperto toca o sino, como o fio do report toca no aparelho.
"""

from __future__ import annotations

from collections.abc import Callable


class ComSinoDoMic:
    def ouvir_o_mic(self, aviso: Callable[[], object]) -> Callable[[], None]:
        avisos: list[Callable[[], object]] = self.__dict__.setdefault("_avisos_do_mic", [])
        avisos.append(aviso)

        def _desfazer() -> None:
            if aviso in avisos:
                avisos.remove(aviso)

        return _desfazer

    def tocar_o_sino_do_mic(self) -> None:
        for aviso in list(self.__dict__.get("_avisos_do_mic", [])):
            aviso()
