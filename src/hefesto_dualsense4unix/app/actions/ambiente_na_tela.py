from __future__ import annotations


def _escapar_markup(texto: str) -> str:
    return texto.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def descrever_display_grafico(state: object) -> str:
    if not isinstance(state, dict) or "window_detect_backend" not in state:
        return "Detector de janela: não consegui ler — o serviço pode estar desligado."
    backend = state.get("window_detect_backend")
    if not isinstance(backend, str) or backend in ("", "null"):
        return (
            "Detector de janela: nenhum caminho disponível nesta sessão "
            "gráfica."
        )
    seeing = bool(state.get("window_detect_seeing"))
    if seeing:
        return "Detector de janela: enxergando — o Hefesto vê qual programa está na frente."
    motivo = state.get("window_detect_reason")
    if isinstance(motivo, str) and motivo:
        return f"Detector de janela: sem ver nada agora ({_escapar_markup(motivo)})."
    return "Detector de janela: sem ver nada agora."


