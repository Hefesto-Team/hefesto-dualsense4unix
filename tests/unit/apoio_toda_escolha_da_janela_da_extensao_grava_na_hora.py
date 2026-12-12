from __future__ import annotations

import re
from typing import Any

from hefesto_dualsense4unix.interface.desenho_da_experimental import janela_pintada
from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import (  # noqa: F401
    ctx,
    lar,
)
from tests.unit.test_a_janela_da_extensao_age_e_gere_os_aparelhos import (  # noqa: F401
    VIVO,
    _Ponte,
    janela,
)

MOD = "toque"
FORMAS = {"Pulso": [[1.0, 0.2], [0.0, 0.2]], "Onda": [[0.5, 0.3]], "Nenhum": []}
PADRAO, MINIMO, MAXIMO = "padrao", "minimo", "maximo"


def _opcao(id_: str, rotulo: str, tipo: str, grupo: str, de_fabrica: Any,
           **extra: Any) -> dict[str, Any]:
    return {"id": id_, "rotulo": rotulo, "tipo": tipo, "grupo": grupo, PADRAO: de_fabrica, **extra}


SUAVE = {"escolhas": ["Nenhum", "Direto", "Suave"]}
OPCOES = [
    _opcao("ligar", "Ligar", "ligado", "Aparelhos", True),
    _opcao("servidor", "Servidor", "escolha", "Ligação", "Adaptador USB",
           escolhas=["Adaptador USB", "servidor de aparelhos"]),
    _opcao("endereco", "Endereço", "endereco", "Ligação", "127.0.0.1:12345",
           aparece_com={"servidor": "servidor de aparelhos"}),
    _opcao("toques", "Toque de cada botão", "por_botao", "Toques", {"cross": "Pulso"},
           botoes=["cross", "circle"], formas=FORMAS),
    _opcao("touchpad", "Touchpad", "escolha", "Toques", "Nenhum", **SUAVE),
    _opcao("sacudir", "Sacudir", "escolha", "Toques", "Nenhum", **SUAVE),
    _opcao("forca", "Força", "deslizante", "Toques", 100, passo=5, unidade="%",
           **{MINIMO: 0, MAXIMO: 100}),
    _opcao("teto", "Teto", "numero", "Força", 3),
    _opcao("cor", "Cor", "cor", "Luz", "#ff0000"),
    {"id": "ao-vivo", "rotulo": "Ao vivo", "tipo": "livre", "modos": True},
]
CONTROLE = re.compile(
    r'<(select|input|span)\b([^>]*\bdata-gesto="guardar-opcao-da-modificacao"[^>]*)>')


def _atributo(atributos: str, nome: str) -> str | None:
    achado = re.search(rf'\b{nome}="([^"]*)"', atributos)
    return achado.group(1) if achado else None


def _controles(html: str) -> dict[str, tuple[str, str, str]]:
    return {str(_atributo(m.group(2), "data-v")): (
        m.group(1), m.group(2),
        html[m.end():html.index("</select>", m.end())] if m.group(1) == "select" else "")
        for m in CONTROLE.finditer(html)}


def _gesto(tag: str, atributos: str, miolo: str) -> tuple[dict[str, Any], Any]:
    if tag == "span":
        return {"evento": "click"}, "inverte"
    if tag == "select":
        escolhas = re.findall(r"<option( selected)?>([^<]*)</option>", miolo)
        nova = next(nome for marcada, nome in escolhas if not marcada)
        return {"evento": "change", "valor": nova}, nova
    tipo = _atributo(atributos, "type")
    if tipo == "range":
        atual = float(_atributo(atributos, "value") or 0)
        minimo = float(_atributo(atributos, "min") or 0)
        novo = minimo + 5 if atual != minimo + 5 else minimo + 10
        return {"evento": "change", "valor": f"{novo:g}"}, novo
    if tipo == "color":
        return {"evento": "change", "valor": "#123456"}, "#123456"
    if "ext-end" in atributos:
        return {"evento": "change", "valor": "10.0.0.2:4321"}, "10.0.0.2:4321"
    return {"evento": "change", "valor": "7"}, 7.0


def _janela(abrir: Any, ponte: _Ponte) -> str:
    return janela_pintada(abrir(ponte)["blocos"])


