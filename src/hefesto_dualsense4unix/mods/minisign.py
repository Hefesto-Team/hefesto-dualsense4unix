"""A conferência de um arquivo assinado no formato do minisign, em Python puro.

O formato é o do minisign: Ed25519 sobre o BLAKE2b-512 do arquivo, com o comentário de confiança
assinado junto. A conferência do Ed25519 é a da RFC 8032 e só usa ``hashlib``: o produto não
carrega biblioteca de criptografia para conferir um catálogo. Quem assina é o fecho do
repositório que publica o arquivo, nunca o produto; por isso este módulo só confere.
"""
from __future__ import annotations

import base64
import hashlib

_P = 2**255 - 19
_L = 2**252 + 27742317777372353535851937790883648493
_D = -121665 * pow(121666, _P - 2, _P) % _P
_RAIZ_DE_MENOS_UM = pow(2, (_P - 1) // 4, _P)
Ponto = tuple[int, int, int, int]

_PREFIXO_DA_CONFIANCA = "trusted comment: "


class AssinaturaRecusadaError(ValueError):
    """A assinatura não fecha com a chave pública, ou não está no formato."""


def somar(a: Ponto, b: Ponto) -> Ponto:
    x1, y1, z1, t1 = a
    x2, y2, z2, t2 = b
    pa = (y1 - x1) * (y2 - x2) % _P
    pb = (y1 + x1) * (y2 + x2) % _P
    pc = t1 * 2 * _D * t2 % _P
    pd = z1 * 2 * z2 % _P
    e, f, g, h = pb - pa, pd - pc, pd + pc, pb + pa
    return (e * f % _P, g * h % _P, f * g % _P, e * h % _P)


def vezes(escalar: int, ponto: Ponto) -> Ponto:
    saida: Ponto = (0, 1, 1, 0)
    while escalar > 0:
        if escalar & 1:
            saida = somar(saida, ponto)
        ponto = somar(ponto, ponto)
        escalar >>= 1
    return saida


def _iguais(a: Ponto, b: Ponto) -> bool:
    return ((a[0] * b[2] - b[0] * a[2]) % _P == 0) and ((a[1] * b[2] - b[1] * a[2]) % _P == 0)


def _x_de(y: int, sinal: int) -> int | None:
    if y >= _P:
        return None
    x2 = (y * y - 1) * pow(_D * y * y + 1, _P - 2, _P) % _P
    if x2 == 0:
        return None if sinal else 0
    x = pow(x2, (_P + 3) // 8, _P)
    if (x * x - x2) % _P != 0:
        x = x * _RAIZ_DE_MENOS_UM % _P
    if (x * x - x2) % _P != 0:
        return None
    if (x & 1) != sinal:
        x = _P - x
    return x


_BY = 4 * pow(5, _P - 2, _P) % _P
_BX = _x_de(_BY, 0) or 0
BASE: Ponto = (_BX, _BY, 1, _BX * _BY % _P)
ORDEM = _L


def _descomprimir(bruto: bytes) -> Ponto | None:
    if len(bruto) != 32:
        return None
    y = int.from_bytes(bruto, "little")
    sinal = y >> 255
    y &= (1 << 255) - 1
    x = _x_de(y, sinal)
    if x is None:
        return None
    return (x, y, 1, x * y % _P)


def resumo(*partes: bytes) -> int:
    return int.from_bytes(hashlib.sha512(b"".join(partes)).digest(), "little")


def conferir_ed25519(publica: bytes, mensagem: bytes, assinatura: bytes) -> bool:
    """Se a assinatura Ed25519 fecha com a chave pública, pela RFC 8032."""
    if len(publica) != 32 or len(assinatura) != 64:
        return False
    ponto_a = _descomprimir(publica)
    ponto_r = _descomprimir(assinatura[:32])
    if ponto_a is None or ponto_r is None:
        return False
    s = int.from_bytes(assinatura[32:], "little")
    if s >= _L:
        return False
    h = resumo(assinatura[:32], publica, mensagem) % _L
    return _iguais(vezes(s, BASE), somar(ponto_r, vezes(h, ponto_a)))


def conferir_minisign(mensagem: bytes, minisig: bytes, chave_publica: str) -> str:
    """O comentário de confiança, quando a assinatura fecha; senão, ``AssinaturaRecusadaError``."""
    try:
        publica = base64.b64decode(chave_publica, validate=True)
        linhas = minisig.decode("utf-8").splitlines()
        assinada = base64.b64decode(linhas[1], validate=True)
        global_ = base64.b64decode(linhas[3], validate=True)
    except (ValueError, IndexError, UnicodeDecodeError) as exc:
        raise AssinaturaRecusadaError("a assinatura não está no formato") from exc
    if len(publica) != 42 or publica[:2] != b"Ed":
        raise AssinaturaRecusadaError("a chave pública não está no formato")
    if len(assinada) != 74 or assinada[:2] != b"ED":
        raise AssinaturaRecusadaError("a assinatura não é do BLAKE2b-512 do arquivo")
    if assinada[2:10] != publica[2:10]:
        raise AssinaturaRecusadaError("a assinatura é de outra chave")
    if not linhas[2].startswith(_PREFIXO_DA_CONFIANCA):
        raise AssinaturaRecusadaError("falta o comentário de confiança")
    confianca = linhas[2][len(_PREFIXO_DA_CONFIANCA):]
    digesto = hashlib.blake2b(mensagem, digest_size=64).digest()
    if not conferir_ed25519(publica[10:], digesto, assinada[10:]):
        raise AssinaturaRecusadaError("a assinatura não fecha com o arquivo")
    if not conferir_ed25519(publica[10:], assinada[10:] + confianca.encode("utf-8"), global_):
        raise AssinaturaRecusadaError("o comentário de confiança foi trocado")
    return confianca
