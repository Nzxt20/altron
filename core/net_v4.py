"""06.12: адреса IPv4 — первыми. Где IPv6 сломан (у хозяина — таймаут), Python ждал ~5 с на каждое новое соединение
(Claude, Groq, Gemini): первое слово чата 6 с вместо 0,6. IPv6 остаётся запасным. Подключается из altron.py."""
import socket

if not getattr(socket.getaddrinfo, "_altron_v4", False):
    _gai = socket.getaddrinfo

    def _v4_first(*a, **kw):
        return sorted(_gai(*a, **kw), key=lambda r: r[0] != socket.AF_INET)
    _v4_first._altron_v4 = True
    socket.getaddrinfo = _v4_first
