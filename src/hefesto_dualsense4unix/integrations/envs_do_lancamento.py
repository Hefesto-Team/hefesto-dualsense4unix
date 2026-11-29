"""As variáveis de ambiente que o lançamento do jogo leva, num módulo sem dependência.

O ``daemon/launch_env`` materializa estas variáveis para o wrapper, e a ficha de qualificação do
Proton (``qualificar_proton``) confere o script do Proton contra esta lista, que mora aqui porque
a ficha roda também pelo Python do sistema (o doctor, o install), onde o daemon não importa: ele
puxa o ``structlog`` e o resto da pilha do serviço.
"""
from __future__ import annotations

ENV_ALLOWLIST = (
    "SDL_GAMECONTROLLER_IGNORE_DEVICES",
    "SDL_JOYSTICK_HIDAPI",
    "SDL_GAMECONTROLLER_USE_BUTTON_LABELS",
    "PROTON_DISABLE_HIDRAW",
    "__GL_SHADER_DISK_CACHE",
    "__GL_SHADER_DISK_CACHE_SKIP_CLEANUP",
    "SDL_ACCELEROMETER_AS_JOYSTICK",
    "PROTON_KEEP_SONY_AUDIO_ENDPOINT_VISIBLE",
    "PROTON_ENABLE_MHWILDS_USB_AUDIO",
)

__all__ = ["ENV_ALLOWLIST"]
