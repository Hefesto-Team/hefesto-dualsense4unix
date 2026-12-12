#!/usr/bin/env python3
from __future__ import annotations

import json
import socket
import time
from typing import Any

HEFESTO_HOST = "127.0.0.1"
HEFESTO_PORT = 6969


def send(envelope: dict[str, Any]) -> None:
    payload = json.dumps(envelope).encode("utf-8")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.sendto(payload, (HEFESTO_HOST, HEFESTO_PORT))


def trigger_update(side: str, mode: str, *params: int) -> dict[str, Any]:
    return {
        "version": 1,
        "instructions": [
            {
                "type": "TriggerUpdate",
                "parameters": [side, mode, *params],
            }
        ],
    }


def rgb_update(idx: int, r: int, g: int, b: int) -> dict[str, Any]:
    return {
        "version": 1,
        "instructions": [
            {
                "type": "RGBUpdate",
                "parameters": [idx, r, g, b],
            }
        ],
    }


def player_led(idx: int, bitmask: int) -> dict[str, Any]:
    return {
        "version": 1,
        "instructions": [
            {
                "type": "PlayerLED",
                "parameters": [idx, bitmask],
            }
        ],
    }


def mic_led(state: int) -> dict[str, Any]:
    return {
        "version": 1,
        "instructions": [
            {
                "type": "MicLED",
                "parameters": [state],
            }
        ],
    }


def reset_to_user_settings() -> dict[str, Any]:
    return {
        "version": 1,
        "instructions": [
            {
                "type": "ResetToUserSettings",
                "parameters": [],
            }
        ],
    }


def main() -> int:
    print("Exemplo de integração UDP UDP-compativel — Hefesto-Dualsense4Unix")
    print(f"Enviando para {HEFESTO_HOST}:{HEFESTO_PORT}")
    print()

    print("1) Gatilho R2: Rigid posição 5, força 200")
    send(trigger_update("right", "Rigid", 5, 200))
    time.sleep(1.5)

    print("2) Lightbar magenta (255, 0, 255)")
    send(rgb_update(0, 255, 0, 255))
    time.sleep(1.5)

    print("3) Player LED bitmask 0b10101 (LEDs 1, 3, 5 acesos)")
    send(player_led(0, 0b10101))
    time.sleep(1.5)

    print("4) Mic LED on")
    send(mic_led(1))
    time.sleep(1.5)

    print("5) Reset ao perfil do usuário")
    send(reset_to_user_settings())
    time.sleep(0.5)

    print()
    print("Pronto. Se nenhum efeito foi visível, confirme que o daemon está")
    print("rodando: hefesto-dualsense4unix daemon start --foreground")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
