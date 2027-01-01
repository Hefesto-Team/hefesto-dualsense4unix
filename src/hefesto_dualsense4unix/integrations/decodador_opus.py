from __future__ import annotations

import contextlib
import ctypes
import threading

from hefesto_dualsense4unix.integrations.storm_doctor import gesto_de_instalar

MIC_TAXA_HZ = 48000
MIC_CANAIS = 1
MIC_AMOSTRAS_POR_QUADRO = 480

_SONAMES_OPUS = ("libopus.so.0", "libopus.so")

OPUS_OK = 0

_OPUS_ESQUECER = 4028


class DecodadorOpus:
    def __init__(self, *, taxa_hz: int = MIC_TAXA_HZ, canais: int = MIC_CANAIS) -> None:
        self._lib = _carregar_libopus()
        erro = ctypes.c_int(0)
        ponteiro = self._lib.opus_decoder_create(taxa_hz, canais, ctypes.byref(erro))
        if not ponteiro or erro.value != OPUS_OK:
            raise OpusIndisponivelError(f"opus_decoder_create falhou: {erro.value}")
        self._dec: int | None = ponteiro
        self._canais = canais
        self._pcm = (ctypes.c_int16 * (MIC_AMOSTRAS_POR_QUADRO * canais))()

    def decodificar(self, quadro: bytes) -> bytes | None:
        if self._dec is None:
            return None
        n = self._lib.opus_decode(
            self._dec,
            quadro,
            len(quadro),
            self._pcm,
            MIC_AMOSTRAS_POR_QUADRO,
            0,
        )
        if n <= 0:
            return None
        return bytes(memoryview(self._pcm).cast("B")[: n * self._canais * 2])

    def esquecer(self) -> None:
        if self._dec is not None:
            self._lib.opus_decoder_ctl(self._dec, _OPUS_ESQUECER)

    def close(self) -> None:
        if self._dec is not None:
            with contextlib.suppress(Exception):
                self._lib.opus_decoder_destroy(self._dec)
            self._dec = None

    def __enter__(self) -> DecodadorOpus:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


class OpusIndisponivelError(RuntimeError):
    ...


_LIB_OPUS: ctypes.CDLL | None = None
_LOCK_OPUS = threading.Lock()


def _carregar_libopus() -> ctypes.CDLL:
    global _LIB_OPUS
    if _LIB_OPUS is not None:
        return _LIB_OPUS
    with _LOCK_OPUS:
        if _LIB_OPUS is not None:
            return _LIB_OPUS
        lib: ctypes.CDLL | None = None
        for soname in _SONAMES_OPUS:
            try:
                lib = ctypes.CDLL(soname)
                break
            except OSError:
                continue
        if lib is None:
            raise OpusIndisponivelError(
                f"libopus não encontrada ({gesto_de_instalar('opus')})"
            )
        lib.opus_decoder_create.restype = ctypes.c_void_p
        lib.opus_decoder_create.argtypes = [
            ctypes.c_int32,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_int),
        ]
        lib.opus_decoder_ctl.restype = ctypes.c_int
        lib.opus_decoder_ctl.argtypes = [ctypes.c_void_p, ctypes.c_int]
        lib.opus_decoder_destroy.restype = None
        lib.opus_decoder_destroy.argtypes = [ctypes.c_void_p]
        lib.opus_decode.restype = ctypes.c_int
        lib.opus_decode.argtypes = [
            ctypes.c_void_p,
            ctypes.c_char_p,
            ctypes.c_int32,
            ctypes.POINTER(ctypes.c_int16),
            ctypes.c_int,
            ctypes.c_int,
        ]
        lib.opus_get_version_string.restype = ctypes.c_char_p
        lib.opus_get_version_string.argtypes = []
        _LIB_OPUS = lib
        return lib


def versao_libopus() -> str | None:
    try:
        bruto = _carregar_libopus().opus_get_version_string()
        return str(bytes(bruto).decode("utf-8", "replace"))
    except Exception:
        return None


__all__ = [
    "MIC_AMOSTRAS_POR_QUADRO", "MIC_CANAIS", "MIC_TAXA_HZ", "DecodadorOpus",
    "OpusIndisponivelError", "versao_libopus",
]
