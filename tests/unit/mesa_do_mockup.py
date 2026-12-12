from __future__ import annotations


from hefesto_dualsense4unix.integrations.arranjo_da_mesa import (
    Aparelho,
    Entrada,
    Face,
    Leitura,
    Mapa,
    Mesa,
)

APARELHOS: tuple[Aparelho, ...] = (
    Aparelho("bt-a", "Bluetooth", "TP-Link UB500", "bt", usb=2),
    Aparelho("bt-b", "Bluetooth", "TP-Link UB500", "bt", usb=2),
    Aparelho("bt-c", "Bluetooth", "TP-Link UB500", "bt", usb=2),
    Aparelho("wifi", "Wi-Fi", "Archer T3U", "wifi", usb=3),
    Aparelho("webcam", "Webcam", "Logitech C920", "webcam", usb=2),
    Aparelho("teclado", "Teclado", "Receptor 2,4 GHz", "teclado", usb=2),
    Aparelho("mouse", "Mouse", "Receptor 2,4 GHz", "mouse", usb=2),
    Aparelho("hub", "Hub", "TP-Link UH700", "hub", usb=3),
)

ALTURA_DO_EXEMPLO = "abaixo"

FACES: tuple[Face, ...] = (
    Face(
        nome="Frente do gabinete", regiao="pc", perto=True,
        entradas=(
            Entrada("1", usb=2, onde="pc", par="2"),
            Entrada("2", usb=2, onde="pc", par="1"),
        ),
    ),
    Face(
        nome="Traseira", regiao="pc",
        entradas=(
            Entrada("3", usb=3, onde="pc", par="4"),
            Entrada("4", usb=3, onde="pc", par="3"),
            Entrada("5", usb=3, onde="pc", par="6"),
            Entrada("6", usb=3, onde="pc", par="5"),
            Entrada("7", usb=2, onde="pc", par="8"),
            Entrada("8", usb=2, onde="pc", par="7"),
        ),
    ),
    Face(
        nome="Hub na Entrada 4", regiao="hub", alto=True,
        entradas=(
            Entrada("9", usb=3, onde="hub", pos=1, par="10"),
            Entrada("10", usb=3, onde="hub", pos=2, par="9"),
            Entrada("11", usb=3, onde="hub", pos=3, par="12"),
            Entrada("12", usb=3, onde="hub", pos=4, par="11"),
            Entrada("13", usb=3, onde="hub", pos=5, par="14"),
            Entrada("14", usb=3, onde="hub", pos=6, par="13"),
            Entrada("15", usb=3, onde="hub", pos=7,
                    filho=Entrada("15a", usb=3, onde="hub", pos=9, esticada=True)),
        ),
    ),
)


MAPA: Mapa = {
    "1": "1-3", "4": "3-1", "5": "3-3", "6": "3-4",
    "9": "3-1.2", "11": "4-1.1.2", "13": "3-1.4", "15a": "3-1.1.4",
}


LEITURA_AGORA: Leitura = {
    "teclado": "1-3", "webcam": "1-4", "mouse": "1-6", "hub": "3-1",
    "bt-c": "3-1.1.1", "bt-b": "3-1.1.4", "bt-a": "3-1.2", "wifi": "4-2",
}


def mesa(
    mapa: Mapa | None = None,
    leitura: Leitura | None = None,
    aparelhos: tuple[Aparelho, ...] | None = None,
    faces: tuple[Face, ...] | None = None,
    altura: str | None = ALTURA_DO_EXEMPLO,
) -> Mesa:
    return Mesa(
        aparelhos=APARELHOS if aparelhos is None else aparelhos,
        faces=FACES if faces is None else faces,
        mapa=MAPA if mapa is None else mapa,
        leitura=LEITURA_AGORA if leitura is None else leitura,
        altura=altura,
    )


