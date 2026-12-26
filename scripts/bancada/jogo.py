from __future__ import annotations

import argparse
import contextlib
import ctypes
import fcntl
import json
import math
import os
import pwd
import re
import selectors
import signal
import struct
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterable, Iterator, Mapping
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from bancada import olhos
from bancada.contrato import RAIZ, Cenario, Passo

from hefesto_dualsense4unix.core import ds_output_report as rep
from hefesto_dualsense4unix.core.physical_report_reader import BATTERY_STATUS_OFFSET

APPID = "9912345"
JEITOS = ("evdev", "hidraw", "sdl", "sdl-evdev", "tela")
SONY, MICROSOFT = 0x054C, 0x045E
GRAUS_POR_S = 1024.0
GIRO_DE_FABRICA = (2000 / 32767,) * 3
_PEDE_A_CALIBRACAO = 0xC0294807
REVISTA_S = 0.5
PISO_DO_EIXO = 0.02
_MARCA = re.compile(r"(?:\(Hefesto P|hefesto-pad-)(\d+)")
_TIPOS = (("DualSense", "dualsense"), ("X-Box", "xbox"), ("Nintendo", "nintendo"))
_TOQUES = (32, 36)
_RELOGIO_MONOTONICO = (0x400445A0, struct.pack("i", 1))
_BOTOES_0 = {0x10: "square", 0x20: "cross", 0x40: "circle", 0x80: "triangle"}
_BOTOES_1 = dict(zip((1, 2, 4, 8, 16, 32, 64, 128), ("l1", "r1", "l2_btn", "r2_btn", "create", "options", "l3", "r3"), strict=True))
_BOTOES_2 = {0x01: "ps", 0x02: "touchpad", 0x04: "mic_btn"}
_HAT = (("dpad_up",), ("dpad_up", "dpad_right"), ("dpad_right",), ("dpad_right", "dpad_down"), ("dpad_down",),
        ("dpad_down", "dpad_left"), ("dpad_left",), ("dpad_left", "dpad_up"), ())
_TECLAS_DO_PAD = {0x130: "cross", 0x131: "circle", 0x133: "triangle", 0x134: "square", 0x136: "l1", 0x137: "r1",
                  0x138: "l2_btn", 0x139: "r2_btn", 0x13A: "create", 0x13B: "options", 0x13C: "ps", 0x13D: "l3",
                  0x13E: "r3"}
_TECLAS_DO_XBOX = {**_TECLAS_DO_PAD, 0x133: "square", 0x134: "triangle"}
_EIXOS = {0: "lx", 1: "ly", 2: "l2", 3: "rx", 4: "ry", 5: "r2"}
_DEDOS = {0x145: 1, 0x14D: 2}
_SDL_BOTOES = ("cross", "circle", "square", "triangle", "create", "ps", "options", "l3", "r3", "l1", "r1", "dpad_up",
               "dpad_down", "dpad_left", "dpad_right", "mic_btn", "paddle1", "paddle2", "paddle3", "paddle4", "touchpad")
_SDL_EIXOS = ("lx", "ly", "rx", "ry", "l2", "r2")

Diz = Callable[..., None]


def por_ultimo(nome: str) -> bool:
    return "hefesto" not in nome.lower()


def numero_do_nome(nome: str) -> int | None:
    marca = _MARCA.search(nome)
    return int(marca.group(1)) if marca else None


def dizer(tipo: str, *, jogador: int | None = None, nome: str = "", valor: Any = None, no: str = "",
          t: float | None = None) -> None:
    linha = {"t": time.monotonic() if t is None else t, "tipo": tipo, "jogador": jogador, "nome": nome,
             "valor": valor, "no": no}
    sys.stdout.write(json.dumps(linha) + "\n")
    sys.stdout.flush()


def do_common(*, vibra: tuple[int, int] | None = None, cor: tuple[int, int, int] | None = None,
              gatilho: tuple[str, bytes] | None = None) -> bytes:
    c = bytearray(rep.COMMON_LEN)
    if vibra is not None:
        c[0] |= rep.VALID_FLAG0_COMPATIBLE_VIBRATION | rep.VALID_FLAG0_HAPTICS_SELECT
        c[3], c[2] = vibra
    if cor is not None:
        c[1] |= rep.VALID_FLAG1_LIGHTBAR_CONTROL_ENABLE
        c[44:47] = bytes(cor)
    if gatilho is not None:
        lado, bloco = gatilho
        onde = 10 if lado == "direito" else 21
        c[0] |= rep.VALID_FLAG0_RIGHT_TRIGGER_FFB if lado == "direito" else rep.VALID_FLAG0_LEFT_TRIGGER_FFB
        c[onde : onde + 11] = bloco
    return bytes(c)


class Pad:
    def __init__(self, no: str, jogador: int, diz: Diz) -> None:
        self.no, self.jogador, self.diz = no, jogador, diz
        self.nosso = False
        self.no_nome: int | None = None
        self.valores: dict[str, Any] = {}
        self.botoes: frozenset[str] = frozenset()
        self.eixos: dict[str, float] = {}
        self.giro = 0.0

    def viu_botoes(self, agora: Iterable[str], t: float | None = None) -> None:
        novos = frozenset(agora)
        for nome in sorted(novos - self.botoes):
            self.diz("botao", jogador=self.jogador, nome=nome, no=self.no, t=t)
        for nome in sorted(self.botoes - novos):
            self.diz("solto", jogador=self.jogador, nome=nome, no=self.no, t=t)
        self.botoes = novos

    def viu_eixo(self, nome: str, valor: float, t: float | None = None) -> None:
        antes = self.eixos.get(nome)
        if antes is None and abs(valor) < PISO_DO_EIXO:
            self.eixos[nome] = 0.0
        elif antes is None or abs(valor - antes) >= PISO_DO_EIXO or (valor == 0.0) != (antes == 0.0):
            self.eixos[nome] = valor
            self.diz("eixo", jogador=self.jogador, nome=nome, valor=round(valor, 3), no=self.no, t=t)

    def viu_giro(self, graus_por_s: float, t: float | None = None) -> None:
        if abs(graus_por_s - self.giro) >= 2.0:
            self.giro = graus_por_s
            self.diz("giro", jogador=self.jogador, valor=round(graus_por_s, 1), no=self.no, t=t)

    def viu(self, tipo: str, valor: Any, t: float | None = None) -> None:
        if valor != self.valores.get(tipo, 0):
            self.valores[tipo] = valor
            self.diz(tipo, jogador=self.jogador, valor=valor, no=self.no, t=t)


def do_toque_e_da_bateria(dados: bytes) -> tuple[int, int] | None:
    inicio = 1 if dados[0] == 0x01 else 2
    if len(dados) <= inicio + BATTERY_STATUS_OFFSET:
        return None
    dedos = sum(not dados[inicio + onde] & 0x80 for onde in _TOQUES)
    return dedos, min((dados[inicio + BATTERY_STATUS_OFFSET] & 0x0F) * 10 + 5, 100)


def tipo_do_pad(nome: str) -> str:
    return next((tipo for trecho, tipo in _TIPOS if trecho in nome), nome)


def giro_da_calibracao(dados: bytes) -> tuple[float, ...]:
    if len(dados) < 23 or dados[0] != 0x05:
        return GIRO_DE_FABRICA
    zero, pontas, anda = (struct.unpack_from(f, dados, onde) for f, onde in (("<3h", 1), ("<6h", 7), ("<2h", 19)))
    larguras = [abs(pontas[2 * i] - zero[i]) + abs(pontas[2 * i + 1] - zero[i]) for i in range(3)]
    return tuple(sum(anda) / x for x in larguras) if all(larguras) and sum(anda) > 0 else GIRO_DE_FABRICA


def ler_a_calibracao(fd: int) -> tuple[float, ...]:
    dados = bytearray(41)
    dados[0] = 0x05
    try:
        fcntl.ioctl(fd, _PEDE_A_CALIBRACAO, dados)
    except OSError:
        return GIRO_DE_FABRICA
    return giro_da_calibracao(bytes(dados))


def decodificar_entrada(dados: bytes, escala: tuple[float, ...] = GIRO_DE_FABRICA) -> tuple[set[str], dict[str, float], float] | None:
    inicio = {0x01: 1, rep.BT_REPORT_ID: 2}.get(dados[0]) if dados else None
    if inicio is None or len(dados) < inicio + 27 or (inicio == 2 and dados[1] & 0x02):
        return None
    c = dados[inicio:]
    botoes = set(_HAT[min(c[7] & 0x0F, 8)])
    for byte, tabela in ((c[7], _BOTOES_0), (c[8], _BOTOES_1), (c[9], _BOTOES_2)):
        botoes |= {nome for bit, nome in tabela.items() if byte & bit}
    eixos = {nome: _do_analogico(c[i]) for i, nome in enumerate(("lx", "ly", "rx", "ry"))}
    eixos |= {"l2": c[4] / 255.0, "r2": c[5] / 255.0}
    giro = math.sqrt(sum((v * e) ** 2 for v, e in zip(struct.unpack_from("<3h", c, 15), escala, strict=True)))
    return botoes, eixos, giro


def _do_analogico(byte: int) -> float:
    return 0.0 if byte in (127, 128) else max(-1.0, (byte - 128) / 127.0)


class Leitor:
    da_tela = 0

    def __init__(self, diz: Diz = dizer) -> None:
        self.diz = diz
        self.pads: dict[str, Pad] = {}
        self.chegadas = 0

    def abrir_pad(self, no: str, nome: str) -> Pad:
        numero, nosso = numero_do_nome(nome), not por_ultimo(nome)
        pad = Pad(no, self._livre(so_nossos=nosso) if numero is None else numero, self.diz)
        pad.nosso, pad.no_nome = nosso, numero
        for outro in self.pads.values():
            if nosso and not outro.nosso and outro.jogador == pad.jogador:
                outro.jogador = self._livre(pad.jogador)
        self.pads[no] = pad
        self.chegadas += 1
        self.diz("controle", jogador=pad.jogador, valor=tipo_do_pad(nome), no=no)
        return pad

    def _livre(self, tomado: int = 0, *, so_nossos: bool = False) -> int:
        usados = {tomado, *(p.jogador for p in self.pads.values() if p.nosso or not so_nossos)}
        return next(n for n in range(1, 99) if n not in usados)

    def fechar_pad(self, no: str) -> None:
        pad = self.pads.pop(no, None)
        if pad is not None:
            pad.viu_botoes(())
            self.diz("controle", jogador=pad.jogador, valor="saiu", no=no)

    def a_ordem(self) -> list[int | None]:
        return [pad.no_nome for pad in self.pads.values()]

    def escolhidos(self, jogador: int | None) -> list[str]:
        return [no for no, p in self.pads.items() if jogador is None or p.jogador == jogador]

    def revistar(self) -> None:
        raise NotImplementedError

    def fds(self) -> list[int]:
        return []

    def ler(self, fd: int) -> None:
        return None

    def bater(self) -> None:
        return None

    def vibrar(self, jogador: int | None, forte: int, fraca: int, por_ms: int) -> None:
        self.diz("recusa", jogador=jogador, valor="vibra")

    def acender(self, jogador: int | None, cor: tuple[int, int, int]) -> None:
        self.diz("recusa", jogador=jogador, valor="luz")

    def endurecer(self, jogador: int | None, lado: str, bloco: bytes) -> None:
        self.diz("recusa", jogador=jogador, valor="gatilho")

    def fechar(self) -> None:
        return None


class LeitorHidraw(Leitor):
    def __init__(self, diz: Diz = dizer) -> None:
        super().__init__(diz)
        self._no_do_fd: dict[int, str] = {}
        self._radio: dict[str, bool] = {}
        self._escala: dict[int, tuple[float, ...]] = {}
        self._parar_em: dict[str, float] = {}

    def revistar(self) -> None:
        novos = []
        for pasta in sorted(Path("/sys/class/hidraw").glob("hidraw*"), key=lambda p: int(p.name.removeprefix("hidraw"))):
            if f"/dev/{pasta.name}" not in self.pads:
                with contextlib.suppress(OSError):
                    linhas = (pasta / "device/uevent").read_text().splitlines()
                    campos = dict(linha.split("=", 1) for linha in linhas if "=" in linha)
                    novos.append((f"/dev/{pasta.name}", campos["HID_ID"].split(":"), nome_do_no(pasta.name)))
        for no, (bus, vendor, _), nome in sorted(novos, key=lambda n: por_ultimo(n[2])):
            if int(vendor, 16) == SONY:
                with contextlib.suppress(OSError):
                    fd = os.open(no, os.O_RDWR | os.O_NONBLOCK)
                    self._no_do_fd[fd], self._escala[fd] = no, ler_a_calibracao(fd)
                    self._radio[no] = int(bus, 16) == 5
                    self.abrir_pad(no, nome)

    def fds(self) -> list[int]:
        return list(self._no_do_fd)

    def ler(self, fd: int) -> None:
        no = self._no_do_fd[fd]
        try:
            dados = os.read(fd, 1024)
        except BlockingIOError:
            return
        except OSError:
            dados = b""
        if not dados:
            os.close(fd)
            del self._no_do_fd[fd]
            self.fechar_pad(no)
            return
        visto = decodificar_entrada(dados, self._escala.get(fd, GIRO_DE_FABRICA))
        if visto is not None:
            botoes, eixos, giro = visto
            pad = self.pads[no]
            pad.viu_botoes(botoes)
            for nome, valor in eixos.items():
                pad.viu_eixo(nome, valor)
            pad.viu_giro(giro)
            mais = do_toque_e_da_bateria(dados)
            if mais is not None:
                pad.viu("toque", mais[0])
                pad.viu("bateria", mais[1])

    def _escrever(self, no: str, common: bytes) -> None:
        dados = rep.build_bt_report(common, seq=0) if self._radio[no] else rep.build_usb_report(common)
        fd = next(f for f, n in self._no_do_fd.items() if n == no)
        try:
            os.write(fd, dados)
        except OSError as erro:
            self.diz("recusa", jogador=self.pads[no].jogador, valor=f"escrita {erro.errno}")

    def vibrar(self, jogador: int | None, forte: int, fraca: int, por_ms: int) -> None:
        for no in self.escolhidos(jogador):
            self._escrever(no, do_common(vibra=(forte, fraca)))
            self._parar_em.pop(no, None)
            if por_ms and (forte or fraca):
                self._parar_em[no] = time.monotonic() + por_ms / 1000.0

    def bater(self) -> None:
        for no, quando in list(self._parar_em.items()):
            if time.monotonic() >= quando:
                del self._parar_em[no]
                if no in self.pads:
                    self._escrever(no, do_common(vibra=(0, 0)))

    def acender(self, jogador: int | None, cor: tuple[int, int, int]) -> None:
        for no in self.escolhidos(jogador):
            self._escrever(no, do_common(cor=cor))

    def endurecer(self, jogador: int | None, lado: str, bloco: bytes) -> None:
        for no in self.escolhidos(jogador):
            self._escrever(no, do_common(gatilho=(lado, bloco)))

    def fechar(self) -> None:
        self.vibrar(None, 0, 0, 0)


class LeitorEvdev(Leitor):
    def __init__(self, diz: Diz = dizer, *, tela: bool = False) -> None:
        super().__init__(diz)
        import evdev

        self._evdev = evdev
        self._tela = tela
        self._abertos: dict[int, tuple[Any, str]] = {}
        self._efeitos: dict[str, int] = {}
        self._giro: dict[int, dict[int, float]] = {}
        self._giros: dict[str, Pad] = {}
        self._hat: dict[str, set[str]] = {}
        self._teclas: dict[str, set[str]] = {}

    def _papel(self, aparelho: Any) -> str:
        tem = aparelho.capabilities(absinfo=False)
        teclas, eixos = tem.get(1, []), tem.get(3, [])
        if self._tela:
            return "tela" if 2 in tem or 30 in teclas else ""
        if aparelho.name.endswith("Motion Sensors"):
            return "giro"
        if aparelho.name.endswith("Touchpad"):
            return "toque"
        return "pad" if 0x130 in teclas and 0 in eixos else ""

    def revistar(self) -> None:
        for aparelho, papel in self.os_novos({a.path for a, _ in self._abertos.values()}):
            self.entrar(aparelho, papel)

    def os_novos(self, conhecidos: set[str]) -> Iterator[tuple[Any, str]]:
        novos = [no for no in self._evdev.list_devices() if no not in conhecidos]
        for no in sorted(novos, key=lambda n: (por_ultimo(nome_do_no(n)), int(re.sub(r"\D", "", n) or 0))):
            with contextlib.suppress(OSError):
                aparelho = self._evdev.InputDevice(no)
                papel = self._papel(aparelho)
                if not papel:
                    aparelho.close()
                    continue
                fcntl.ioctl(aparelho.fd, *_RELOGIO_MONOTONICO)
                yield aparelho, papel

    def entrar(self, aparelho: Any, papel: str) -> None:
        with contextlib.suppress(OSError):
            self._abertos[aparelho.fd] = (aparelho, papel)
            if papel == "pad":
                self._ja_apertado(aparelho, self.abrir_pad(aparelho.path, nome_do_no(aparelho.path)))
        self.da_tela = sum(p == "tela" for _, p in self._abertos.values())

    def fds(self) -> list[int]:
        return list(self._abertos)

    def ler(self, fd: int) -> None:
        aparelho, papel = self._abertos[fd]
        try:
            eventos = list(aparelho.read())
        except BlockingIOError:
            return
        except OSError:
            del self._abertos[fd]
            with contextlib.suppress(OSError):
                aparelho.close()
            self.fechar_pad(aparelho.path)
            return
        for e in eventos:
            self._evento(aparelho, papel, e, e.sec + e.usec / 1e6)

    def _evento(self, aparelho: Any, papel: str, e: Any, t: float) -> None:
        no = aparelho.path
        if e.type == 0 and e.code == 3:
            self.diz("recusa", valor="o kernel jogou eventos fora", no=no, t=t)
        elif papel == "tela":
            if e.type == 1 and e.value != 2:
                nome = self._evdev.ecodes.bytype[1].get(e.code, str(e.code))
                self.diz("tecla", nome=nome if isinstance(nome, str) else nome[0], valor=e.value, no=no, t=t)
            elif e.type == 2 and e.code in (0, 1):
                self.diz("cursor", nome="xy"[e.code], valor=e.value, no=no, t=t)
        elif papel == "toque":
            if e.type == 1 and e.code == 0x110:
                self.diz("botao" if e.value else "solto", jogador=self._do_giro_ou_toque(aparelho).jogador,
                         nome="touchpad", no=no, t=t)
            elif e.type == 1 and e.code in _DEDOS:
                self._do_giro_ou_toque(aparelho).viu("toque", _DEDOS[e.code] if e.value else 0, t)
        elif papel == "giro":
            self._do_giro(aparelho, e, t)
        else:
            self._do_pad(aparelho, self.pads[no], e, t)

    def _ja_apertado(self, aparelho: Any, pad: Pad) -> None:
        agora = time.monotonic()
        estados = [(1, codigo, 1) for codigo in aparelho.active_keys()]
        estados += [(3, codigo, faixa.value) for codigo, faixa in aparelho.capabilities().get(3, [])]
        for tipo, codigo, valor in estados:
            self._do_pad(aparelho, pad, SimpleNamespace(type=tipo, code=codigo, value=valor), agora)

    def _do_giro(self, aparelho: Any, e: Any, t: float) -> None:
        visto = self._giro.setdefault(aparelho.fd, {})
        if e.type == 3 and e.code in (3, 4, 5):
            visto[e.code] = e.value / (aparelho.absinfo(e.code).resolution or GRAUS_POR_S)
        elif e.type == 0 and visto:
            self._do_giro_ou_toque(aparelho).viu_giro(math.sqrt(sum(v * v for v in visto.values())), t)

    def _do_giro_ou_toque(self, aparelho: Any) -> Pad:
        numero = numero_do_nome(nome_do_no(aparelho.path))
        return self._giros.setdefault(aparelho.path, Pad(aparelho.path, numero or 0, self.diz))

    def _do_pad(self, aparelho: Any, pad: Pad, e: Any, t: float) -> None:
        no = aparelho.path
        teclas, hat = self._teclas.setdefault(no, set()), self._hat.setdefault(no, set())
        if e.type == 1 and e.value != 2:
            tabela = _TECLAS_DO_XBOX if aparelho.info.vendor == MICROSOFT else _TECLAS_DO_PAD
            nome = tabela.get(e.code, f"tecla-0x{e.code:x}")
            (teclas.add if e.value else teclas.discard)(nome)
        elif e.type == 3 and e.code in (16, 17):
            menos, mais = ("dpad_left", "dpad_right") if e.code == 16 else ("dpad_up", "dpad_down")
            hat -= {menos, mais}
            if e.value:
                hat.add(mais if e.value > 0 else menos)
        elif e.type == 3 and e.code in _EIXOS:
            faixa = aparelho.absinfo(e.code)
            nome, largura = _EIXOS[e.code], (faixa.max - faixa.min) or 1
            fracao = (e.value - faixa.min) / largura
            valor = fracao if nome in ("l2", "r2") else round(2.0 * fracao - 1.0, 2)
            pad.viu_eixo(nome, 0.0 if abs(valor) < 0.01 else valor, t)
            return
        pad.viu_botoes(teclas | hat, t)

    def vibrar(self, jogador: int | None, forte: int, fraca: int, por_ms: int) -> None:
        ff, ec = self._evdev.ff, self._evdev.ecodes
        for aparelho, papel in list(self._abertos.values()):
            if papel != "pad" or aparelho.path not in self.escolhidos(jogador):
                continue
            try:
                if aparelho.path in self._efeitos:
                    aparelho.erase_effect(self._efeitos.pop(aparelho.path))
                if forte or fraca:
                    efeito = ff.Effect(ec.FF_RUMBLE, -1, 0, ff.Trigger(0, 0), ff.Replay(por_ms, 0), ff.EffectType(
                        ff_rumble_effect=ff.Rumble(strong_magnitude=forte * 257, weak_magnitude=fraca * 257)))
                    self._efeitos[aparelho.path] = aparelho.upload_effect(efeito)
                    aparelho.write(ec.EV_FF, self._efeitos[aparelho.path], 1)
            except OSError as erro:
                self.diz("recusa", jogador=jogador, valor=f"vibra {erro.errno}")

    def fechar(self) -> None:
        self.vibrar(None, 0, 0, 0)


class LeitorSdl(Leitor):
    def __init__(self, diz: Diz = dizer, *, hidraw: bool = True) -> None:
        super().__init__(diz)
        os.environ |= {"SDL_JOYSTICK_HIDAPI": str(int(hidraw)), "SDL_VIDEODRIVER": "dummy", "SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS": "1",
                       "SDL_JOYSTICK_HIDAPI_PS5_RUMBLE": "1"}
        s = ctypes.CDLL("libSDL2-2.0.so.0")
        for nome, volta in (("SDL_GameControllerOpen", ctypes.c_void_p), ("SDL_GameControllerPath", ctypes.c_char_p),
                            ("SDL_GameControllerGetAxis", ctypes.c_int16), ("SDL_GetError", ctypes.c_char_p)):
            getattr(s, nome).restype = volta
        if s.SDL_Init(0x2000 | 0x8000):
            raise OSError((s.SDL_GetError() or b"").decode())
        self._s = s
        self._abertos: dict[str, Any] = {}

    def revistar(self) -> None:
        s = self._s
        s.SDL_GameControllerUpdate()
        for no, gc in list(self._abertos.items()):
            if not s.SDL_GameControllerGetAttached(gc):
                s.SDL_GameControllerClose(gc)
                del self._abertos[no]
                self.fechar_pad(no)
        novos = []
        for i in filter(s.SDL_IsGameController, range(s.SDL_NumJoysticks())):
            gc = ctypes.c_void_p(s.SDL_GameControllerOpen(i))
            no = (s.SDL_GameControllerPath(gc) or b"").decode() if gc else ""
            if gc and no in self._abertos:
                s.SDL_GameControllerClose(gc)
            elif gc:
                novos.append((no, gc))
        for no, gc in sorted(novos, key=lambda n: por_ultimo(nome_do_no(n[0]))):
            self._abertos[no] = gc
            s.SDL_GameControllerSetSensorEnabled(gc, 2, 1)
            self.abrir_pad(no, nome_do_no(no))

    def bater(self) -> None:
        s = self._s
        s.SDL_GameControllerUpdate()
        for no, gc in self._abertos.items():
            pad = self.pads[no]
            pad.viu_botoes(n for i, n in enumerate(_SDL_BOTOES) if s.SDL_GameControllerGetButton(gc, i))
            for i, nome in enumerate(_SDL_EIXOS):
                valor = s.SDL_GameControllerGetAxis(gc, i) / 32767.0
                pad.viu_eixo(nome, 0.0 if abs(valor) < 0.01 else max(-1.0, valor))
            xyz = (ctypes.c_float * 3)()
            if s.SDL_GameControllerGetSensorData(gc, 2, xyz, 3) == 0:
                pad.viu_giro(math.degrees(math.sqrt(sum(v * v for v in xyz))))
            pad.viu("toque", sum(self._dedo(gc, dedo) for dedo in (0, 1)))

    def _dedo(self, gc: Any, dedo: int) -> bool:
        toca, x, y, forca = ctypes.c_uint8(), ctypes.c_float(), ctypes.c_float(), ctypes.c_float()
        return not self._s.SDL_GameControllerGetTouchpadFinger(
            gc, 0, dedo, ctypes.byref(toca), ctypes.byref(x), ctypes.byref(y), ctypes.byref(forca)) and bool(toca.value)

    def _pedir(self, jogador: int | None, oque: str, chamada: Callable[[Any], int]) -> None:
        for no in self.escolhidos(jogador):
            if chamada(self._abertos[no]):
                self.diz("recusa", jogador=self.pads[no].jogador, valor=oque)

    def vibrar(self, jogador: int | None, forte: int, fraca: int, por_ms: int) -> None:
        self._pedir(jogador, "vibra", lambda gc: int(self._s.SDL_GameControllerRumble(
            gc, ctypes.c_uint16(forte * 257), ctypes.c_uint16(fraca * 257), ctypes.c_uint32(por_ms or 0xFFFFFFFF))))

    def acender(self, jogador: int | None, cor: tuple[int, int, int]) -> None:
        self._pedir(jogador, "luz", lambda gc: int(self._s.SDL_GameControllerSetLED(gc, *(ctypes.c_uint8(v) for v in cor))))

    def endurecer(self, jogador: int | None, lado: str, bloco: bytes) -> None:
        dados = do_common(gatilho=(lado, bloco))
        self._pedir(jogador, "gatilho", lambda gc: int(self._s.SDL_GameControllerSendEffect(gc, dados, len(dados))))

    def fechar(self) -> None:
        for gc in self._abertos.values():
            self._s.SDL_GameControllerClose(gc)
        self._s.SDL_Quit()


def nome_do_no(no: str, raiz: Path = Path("/sys/class")) -> str:
    pasta = raiz / ("hidraw" if "hidraw" in no else "input") / os.path.basename(no) / "device"
    nome = ""
    for arquivo, chave in (("uevent", "HID_NAME="), ("name", "")):
        with contextlib.suppress(OSError):
            linhas = (pasta / arquivo).read_text(encoding="utf-8", errors="replace").splitlines()
            nome = nome or next((linha[len(chave):] for linha in linhas if linha.startswith(chave)), "")
    serie = next((p / "serial" for p in pasta.resolve().parents if (p / "serial").is_file()), None)
    return f"{nome} {serie.read_text(encoding='utf-8', errors='replace').strip()}" if serie else nome


def abrir_leitor(jeito: str) -> Leitor:
    if jeito == "hidraw":
        return LeitorHidraw()
    if jeito.startswith("sdl"):
        return LeitorSdl(hidraw=jeito == "sdl")
    return LeitorEvdev(tela=jeito == "tela")


def obedecer(leitor: Leitor, ordem: Mapping[str, Any]) -> bool:
    faz, jogador = ordem["faz"], ordem.get("em")
    if faz in ("vibra", "luz", "gatilho") and not leitor.escolhidos(jogador):
        leitor.diz("recusa", jogador=jogador, valor=f"{faz}: o jogo não tem este controle")
    elif faz == "vibra":
        leitor.vibrar(jogador, int(ordem.get("forte", 0)), int(ordem.get("fraca", 0)), int(ordem.get("por_ms", 0)))
    elif faz == "luz":
        cor = bytes.fromhex(str(ordem["cor"]).lstrip("#"))
        leitor.acender(jogador, (cor[0], cor[1], cor[2]))
    elif faz == "gatilho":
        leitor.endurecer(jogador, str(ordem["lado"]), bytes.fromhex(ordem["bloco"]))
    elif faz == "fecha":
        leitor.fechar()
        return False
    elif faz == "fecha_mal":
        os._exit(3)
    return True


def jogar(leitor: Leitor, ordens: int = 0) -> int:
    with contextlib.suppress(OSError):
        Path("/proc/self/comm").write_text("jogomentira", encoding="ascii")
    contados, revista, resto = (-1, 0), 0.0, b""
    while True:
        if time.monotonic() >= revista:
            leitor.revistar()
            revista = time.monotonic() + REVISTA_S
            agora = (len(leitor.pads) + leitor.da_tela, leitor.chegadas)
            if agora != contados:
                contados = agora
                leitor.diz("ordem", valor=leitor.a_ordem())
                leitor.diz("le", valor=agora[0])
        with selectors.DefaultSelector() as olho:
            for fd in (ordens, *leitor.fds()):
                olho.register(fd, selectors.EVENT_READ)
            prontos = [int(chave.fd) for chave, _ in olho.select(0.002 if isinstance(leitor, LeitorSdl) else 0.02)]
        leitor.bater()
        for fd in prontos:
            if fd != ordens:
                leitor.ler(fd)
                continue
            cru = os.read(ordens, 65536)
            if not cru:
                leitor.fechar()
                return 0
            *linhas, resto = (resto + cru).split(b"\n")
            for linha in linhas:
                if not obedecer(leitor, json.loads(linha)):
                    return 0


def bloco_do_efeito(nome: str, parametros: Any) -> bytes:
    from hefesto_dualsense4unix.core.trigger_effects import bloco_do_efeito as do_produto
    from hefesto_dualsense4unix.core.trigger_effects import build_from_name

    return do_produto(build_from_name(nome, parametros))


def de_quem(jeito: str) -> dict[str, Any]:
    quem = os.environ.get("BANCADA_QUEM", "bancada")
    if os.geteuid() or jeito == "tela":
        return {}
    try:
        conta = pwd.getpwnam(quem)
    except KeyError:
        return {}
    return {"user": conta.pw_uid, "group": conta.pw_gid, "extra_groups": os.getgrouplist(quem, conta.pw_gid)}


class JogoDeMentira:
    gestos = frozenset({"jogo.abre", "jogo.vibra", "jogo.luz", "jogo.gatilho", "jogo.some", "jogo.fecha",
                        "jogo.fecha_mal", "jogo.trava", "jogo.destrava"})

    def __init__(self, comando: tuple[str, ...] = (), recebe: Callable[[Mapping[str, Any]], None] | None = None) -> None:
        self._comando = comando or (sys.executable, "-m", "bancada.jogo", "--dentro")
        self._recebe = recebe or olhos.do_jogo
        self._filho: subprocess.Popen[bytes] | None = None
        self._fio: threading.Thread | None = None

    def montar(self, cenario: Cenario) -> None:
        self.desmontar()

    def fazer(self, passo: Passo) -> None:
        gesto = passo.faz.partition(".")[2]
        if gesto == "abre":
            self._abrir(str(passo.valores.get("le", "evdev")), float(passo.valores.get("ate_s", 10.0)))
            return
        filho = self._vivo()
        if gesto == "some":
            filho.send_signal(signal.SIGKILL)
            filho.wait(timeout=10)
        elif gesto in ("trava", "destrava"):
            filho.send_signal(signal.SIGSTOP if gesto == "trava" else signal.SIGCONT)
        else:
            ordem = {"faz": gesto, "em": passo.em, **passo.valores}
            if gesto == "gatilho":
                ordem["bloco"] = bloco_do_efeito(ordem.pop("efeito"), ordem.pop("parametros", [])).hex()
            assert filho.stdin is not None
            filho.stdin.write(json.dumps(ordem).encode() + b"\n")
            filho.stdin.flush()
            if gesto in ("fecha", "fecha_mal"):
                filho.wait(timeout=10)

    def _vivo(self) -> subprocess.Popen[bytes]:
        if self._filho is None or self._filho.poll() is not None:
            raise RuntimeError("o jogo de mentira não está aberto")
        return self._filho

    def _abrir(self, jeito: str, ate_s: float) -> None:
        if jeito not in JEITOS:
            raise ValueError(f"o jogo não lê por «{jeito}»; lê por {JEITOS}")
        self.desmontar()
        ambiente = {**os.environ, "SteamAppId": APPID, "SteamGameId": APPID, "STEAM_COMPAT_APP_ID": APPID,
                    "PYTHONPATH": os.pathsep.join((str(RAIZ / "src"), str(RAIZ / "scripts"),
                                                   os.environ.get("PYTHONPATH", "")))}
        self._filho = subprocess.Popen([*self._comando, "--le", jeito], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       cwd=RAIZ, env=ambiente, start_new_session=True, **de_quem(jeito))
        abriu = threading.Event()
        self._fio = threading.Thread(target=self._ouvir, args=(self._filho, abriu), name="jogo-ouve", daemon=True)
        self._fio.start()
        if not abriu.wait(ate_s) or self._filho.poll() is not None:
            self.desmontar()
            raise RuntimeError("o jogo de mentira não abriu")

    def _ouvir(self, filho: subprocess.Popen[bytes], abriu: threading.Event) -> None:
        assert filho.stdout is not None
        for cru in filho.stdout:
            linha = json.loads(cru)
            self._recebe(linha)
            if linha["tipo"] == "le":
                abriu.set()
        self._recebe({"tipo": "morreu", "t": time.monotonic(), "valor": filho.wait()})
        abriu.set()

    def desmontar(self) -> None:
        filho, self._filho = self._filho, None
        if filho is None:
            return
        if filho.poll() is None:
            filho.kill()
            filho.wait(timeout=10)
        if self._fio is not None:
            self._fio.join(timeout=10)
        for ponta in (filho.stdin, filho.stdout):
            if ponta is not None:
                with contextlib.suppress(OSError):
                    ponta.close()


ESTIMULOS: tuple[Callable[[], Any], ...] = (JogoDeMentira,)


def main() -> int:
    p = argparse.ArgumentParser(description="O jogo de mentira: abre o controle e pede vibração, luz e gatilho.")
    p.add_argument("--dentro", action="store_true", help="é o processo do jogo")
    p.add_argument("--le", choices=JEITOS, default="evdev")
    a = p.parse_args()
    if not olhos.na_maquina_virtual():
        print("jogo.py: só dentro da máquina virtual", file=sys.stderr)
        return 97
    return jogar(abrir_leitor(a.le))


if __name__ == "__main__":
    raise SystemExit(main())
