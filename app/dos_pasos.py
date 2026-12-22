"""Doble verificación opcional: códigos de 6 cifras de Google Authenticator, Authy, 1Password… (TOTP, RFC 6238).

El QR se dibuja aquí: la clave no sale del NAS."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
import urllib.parse

PASO = 30


def nuevo_secreto() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def codigo(secreto: str, cuenta: int) -> str:
    h = hmac.new(base64.b32decode(secreto), struct.pack(">Q", cuenta), hashlib.sha1).digest()
    i = h[-1] & 15
    return f"{(struct.unpack('>I', h[i:i + 4])[0] & 0x7FFFFFFF) % 1_000_000:06d}"


def comprobar(secreto: str, escrito: str, ultima: int = 0, ahora: float | None = None) -> int:
    """La cuenta del código si vale (se admite el anterior y el siguiente), o 0. Uno ya usado no vale otra vez."""
    escrito, base = "".join(c for c in str(escrito) if c.isdigit()), int((ahora if ahora is not None else time.time()) // PASO)
    if len(escrito) != 6:
        return 0
    return next((c for c in (base, base - 1, base + 1) if c > ultima and hmac.compare_digest(codigo(secreto, c), escrito)), 0)


def nuevos_de_repuesto(cuantos: int = 8) -> list[str]:
    letras = "abcdefghjkmnpqrstuvwxyz23456789"
    return ["-".join("".join(secrets.choice(letras) for _ in range(5)) for _ in range(2)) for _ in range(cuantos)]


def huella(texto: str) -> str:
    return hashlib.sha256("".join(c for c in str(texto).lower() if c.isalnum()).encode()).hexdigest()


def direccion(secreto: str) -> str:
    q = urllib.parse.urlencode({"secret": secreto, "issuer": "Organizador"})
    return f"otpauth://totp/Organizador:NAS?{q}"


# ---- QR (modo byte, corrección L, versiones 1 a 6) ------------------------------------------
_BLOQUES = {1: (19, 7, 1), 2: (34, 10, 1), 3: (55, 15, 1), 4: (80, 20, 1), 5: (108, 26, 1), 6: (68, 18, 2)}      # datos por bloque, corrección, bloques
_EXP, _LOG = [1] * 512, [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i], _LOG[_x] = _x, _i
    _x = _x << 1 ^ (0x11D if _x & 128 else 0)
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _correccion(datos: list[int], n: int) -> list[int]:
    gen = [1]
    for i in range(n):
        gen = [a ^ b for a, b in zip([*gen, 0], [0, *(_EXP[_LOG[g] + i] for g in gen)], strict=True)]
    resto = [*datos, *[0] * n]
    for i in range(len(datos)):
        if c := resto[i]:
            for j, g in enumerate(gen):
                resto[i + j] ^= _EXP[_LOG[g] + _LOG[c]]
    return resto[-n:]


def qr(texto: str) -> list[list[bool]]:
    datos = texto.encode()
    version = next((v for v, (d, _, b) in _BLOQUES.items() if len(datos) + 2 <= d * b), None)
    if not version:
        raise ValueError("Demasiado largo para el QR.")
    por, ec, bloques = _BLOQUES[version]
    bits = "0100" + f"{len(datos):08b}" + "".join(f"{b:08b}" for b in datos)
    bits += "0" * min(4, por * bloques * 8 - len(bits))
    bits += "0" * (-len(bits) % 8)
    palabras = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    palabras += [(0xEC, 0x11)[i % 2] for i in range(por * bloques - len(palabras))]
    trozos = [palabras[i * por:(i + 1) * por] for i in range(bloques)]
    final = [p for fila in zip(*trozos, strict=True) for p in fila] + [p for fila in zip(*(_correccion(t, ec) for t in trozos), strict=True) for p in fila]
    flujo = "".join(f"{p:08b}" for p in final)

    lado = 17 + 4 * version
    m: list[list[bool | None]] = [[None] * lado for _ in range(lado)]

    def poner(f: int, c: int, v) -> None:
        if 0 <= f < lado and 0 <= c < lado:
            m[f][c] = bool(v)
    for f0, c0 in ((0, 0), (0, lado - 7), (lado - 7, 0)):
        for f in range(-1, 8):
            for c in range(-1, 8):
                borde = max(abs(f - 3), abs(c - 3))
                poner(f0 + f, c0 + c, borde in (0, 1, 3))
    if version > 1:
        e = lado - 7
        for f in range(-2, 3):
            for c in range(-2, 3):
                poner(e + f, e + c, max(abs(f), abs(c)) != 1)
    for i in range(8, lado - 8):
        m[6][i] = m[i][6] = i % 2 == 0
    formato = 0b01000                                     # corrección L, máscara 0
    resto = formato << 10
    for i in range(14, 9, -1):
        if resto >> i & 1:
            resto ^= 0b10100110111 << (i - 10)
    formato = (formato << 10 | resto) ^ 0b101010000010010
    b = [bool(formato >> i & 1) for i in range(15)]       # b[0]: el menos significativo
    for i in range(6):
        m[i][8] = b[i]
        m[8][5 - i] = b[9 + i]
    m[7][8], m[8][8], m[8][7] = b[6], b[7], b[8]
    for i in range(8):
        m[8][lado - 1 - i] = b[i]
    for i in range(7):
        m[lado - 7 + i][8] = b[8 + i]
    m[lado - 8][8] = True
    k, sube, c = 0, True, lado - 1
    while c > 0:
        c -= c == 6
        for f in range(lado - 1, -1, -1) if sube else range(lado):
            for x in (c, c - 1):
                if m[f][x] is None:
                    v = flujo[k] == "1" if k < len(flujo) else False
                    k += 1
                    m[f][x] = v ^ ((f + x) % 2 == 0)
        sube, c = not sube, c - 2
    return [[bool(v) for v in fila] for fila in m]


def qr_svg(texto: str) -> str:
    m = qr(texto)
    lado = len(m) + 8
    camino = "".join(f"M{c + 4} {f + 4}h1v1h-1z" for f, fila in enumerate(m) for c, v in enumerate(fila) if v)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {lado} {lado}" shape-rendering="crispEdges"><path fill="#fff" d="M0 0h{lado}v{lado}H0z"/><path d="{camino}"/></svg>'
