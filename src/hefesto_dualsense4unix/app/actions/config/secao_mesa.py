from __future__ import annotations

from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

TITULO = "Conexões"

DICA: str | None = (
    "O Hefesto enxerga os adaptadores, mas não enxerga onde eles estão. Cabo, "
    "hub e altura mudam o alcance e não aparecem em lugar nenhum do sistema."
)

_TIPOS_DE_RADIO: tuple[tuple[str, str], ...] = (
    ("wifi", "Wi-Fi"),
    ("teclado", "Teclado"),
    ("mouse", "Mouse"),
    ("webcam", "Webcam"),
    ("caixa_de_som", "Caixa de som"),
    ("outro", "Outro"),
    ("nao_sei", "Não sei"),
)


_PERGUNTA_DA_ALTURA = "O dongle fica acima da cabeça de quem joga sentado?"

_DICA_DA_ALTURA = (
    "Corpo humano absorve 2,4 GHz. Um dongle acima da linha das cabeças rende "
    "mais que um dongle perto. Isto nenhum sistema sabe — só você."
)

_PERGUNTA_DA_VISADA = "Tem gente sentada entre o dongle e o sofá?"

_DICA_DA_VISADA = (
    "Gente no caminho entre o dongle e quem joga custa alcance, e também não "
    "há como medir daqui."
)


