"""Os dados do mapa das entradas que o produto e a página dividem.

O produto lê estas constantes (as cores por espécie, as frases de «sem leitura», os campos que a
página exige do arranjo) sem importar o gerador da página; o gerador as põe no molde
(`mockup/moldes/mapa-das-portas.html`), e um teste confere que a página gerada as leva.
"""

from __future__ import annotations

from typing import Any

QUANDO_DO_EXEMPLO = "leitura de exemplo · 24/08/2026"

ALTURA_DO_EXEMPLO = "abaixo"

CENSO_DE_EXEMPLO: dict[str, Any] = {
    "quando": QUANDO_DO_EXEMPLO,
    "altura": ALTURA_DO_EXEMPLO,
    "aparelhos": [
        {"id": "bt-a", "tipo": "Bluetooth", "nome": "Adaptador Bluetooth",
         "sementeDoCaminho": "3-1.2", "cor": "#bd93f9", "classe": "bt", "usb": 2, "mA": 500},
        {"id": "bt-b", "tipo": "Bluetooth", "nome": "Adaptador Bluetooth",
         "sementeDoCaminho": "3-1.1.4", "cor": "#bd93f9", "classe": "bt", "usb": 2, "mA": 500},
        {"id": "bt-c", "tipo": "Bluetooth", "nome": "Adaptador Bluetooth",
         "sementeDoCaminho": "3-3", "cor": "#bd93f9", "classe": "bt", "usb": 2, "mA": 500},
        {"id": "wifi", "tipo": "Wi-Fi", "nome": "Adaptador Wi-Fi",
         "sementeDoCaminho": "4-1.1.2", "cor": "#ff5555", "classe": "wifi", "usb": 3, "mA": 504},
        {"id": "webcam", "tipo": "Webcam", "nome": "Webcam USB",
         "sementeDoCaminho": "3-4", "cor": "#8be9fd", "classe": "webcam", "usb": 2, "mA": 500},
        {"id": "teclado", "tipo": "Teclado", "nome": "Receptor 2,4 GHz",
         "sementeDoCaminho": "3-1.4", "cor": "#ffb86c", "classe": "teclado", "usb": 2, "mA": 100},
        {"id": "mouse", "tipo": "Mouse", "nome": "Receptor 2,4 GHz",
         "sementeDoCaminho": "1-3", "cor": "#f1fa8c", "classe": "mouse", "usb": 2, "mA": 98},
        {"id": "hub", "tipo": "Hub", "nome": "Hub USB",
         "sementeDoCaminho": "3-1", "cor": "#6272a4", "classe": "hub", "usb": 3, "mA": 100},
    ],
    "faces": [
        {"nome": "Frente do gabinete", "forma": "coluna", "perto": True, "regiao": "pc",
         "portas": [{"n": "1", "usb": 3, "onde": "pc", "par": "2"},
                    {"n": "2", "usb": 3, "onde": "pc", "par": "1"}]},
        {"nome": "Traseira", "forma": "grade-tras", "regiao": "pc", "donaDaFaixaPc": True,
         "portas": [{"n": "3", "usb": 3, "onde": "pc", "par": "4"},
                    {"n": "4", "usb": 3, "onde": "pc", "par": "3"},
                    {"n": "5", "usb": 3, "onde": "pc", "par": "6"},
                    {"n": "6", "usb": 3, "onde": "pc", "par": "5"},
                    {"n": "7", "usb": 2, "onde": "pc", "par": "8"},
                    {"n": "8", "usb": 2, "onde": "pc", "par": "7"}]},
        {"nome": "Hub na Entrada 4", "forma": "fileira", "alto": True, "regiao": "hub",
         "portas": [{"n": "9", "usb": 3, "onde": "hub", "pos": 1, "par": "10"},
                    {"n": "10", "usb": 3, "onde": "hub", "pos": 2, "par": "9"},
                    {"n": "11", "usb": 3, "onde": "hub", "pos": 3, "par": "12"},
                    {"n": "12", "usb": 3, "onde": "hub", "pos": 4, "par": "11"},
                    {"n": "13", "usb": 3, "onde": "hub", "pos": 5, "par": "14"},
                    {"n": "14", "usb": 3, "onde": "hub", "pos": 6, "par": "13"},
                    {"n": "15", "usb": 3, "onde": "hub", "pos": 7,
                     "filho": {"n": "15a", "usb": 3, "onde": "hub", "pos": 9,
                               "esticada": True,
                               "cabo": "Extensor de 1 m"}}]},
        {"nome": "Sem Lugar", "titulo": "Sem Lugar", "forma": "coluna", "regiao": "pc",
         "semLugar": True, "portas": [{"n": "16", "usb": 3, "onde": "pc"}]},
    ],
    "mapa": {"1": "1-3", "4": "3-1", "5": "3-3", "6": "3-4",
             "9": "3-1.2", "11": "4-1.1.2", "13": "3-1.4", "15a": "3-1.1.4"},
    "leituras": {
        "antes": {"rotulo": "20h15 — antes de você mexer",
                  "caminho": {"mouse": "1-3", "hub": "3-1", "bt-c": "3-3", "webcam": "3-4",
                              "bt-a": "3-1.2", "wifi": "4-1.1.2", "teclado": "3-1.4",
                              "bt-b": "3-1.1.4"}},
        "agora": {"rotulo": "22h50 — depois dos seus movimentos",
                  "caminho": {"teclado": "1-3", "webcam": "1-4", "mouse": "1-6", "hub": "3-1",
                              "bt-c": "3-1.1.1", "bt-b": "3-1.1.4", "bt-a": "3-1.2",
                              "wifi": "4-2"}},
    },
    "controles": [
        {"nome": "Jogador 1", "mic": True, "onde": "bt-a"},
        {"nome": "Jogador 2", "mic": True, "onde": "bt-a"},
        {"nome": "Jogador 3", "mic": True, "onde": "bt-b"},
        {"nome": "Jogador 4", "mic": True, "onde": "bt-b"},
    ],
}

CORES_POR_CLASSE: dict[str, str] = {
    str(a["classe"]): str(a["cor"]) for a in CENSO_DE_EXEMPLO["aparelhos"]
}

TIPO_DO_ACESSORIO = "acessorio"

COR_NA_REGUA: dict[str, str] = {
    "controle": "#7eb8d4", "wifi": "#d4d7e0", "teclado": "#ffb86c", "mouse": "#f1fa8c",
    "celular": "#f78c6c", "relogio": "#82aaff", "ruido": "#8a8fa8", "fone": "#8be9fd",
    "caixa": "#bd93f9", "outro": "#9a9eb8", TIPO_DO_ACESSORIO: "#ff79c6",
}

COR_NA_SALA: dict[str, str] = {
    "teclado": "#8b8fa8", "mouse": "#6d7186", "webcam": "#a8a08c", "caixa": "#8c8299",
    "fone": "#7e9aa8", "outro": "#606062", "celular": "#a89a96", "relogio": "#8a9aa8",
    "gamepad": "#7e8fa8", TIPO_DO_ACESSORIO: "#a8919f",
}

TIPO_DA_REGUA_DO_DECLARADO: dict[str, str] = {
    "teclado": "teclado", "mouse": "mouse", "wifi": "wifi", "caixa_de_som": "caixa",
    "outro": "outro",
}

COR_POR_TIPO_DECLARADO: dict[str, str] = {
    declarado: COR_NA_REGUA[tipo] for declarado, tipo in TIPO_DA_REGUA_DO_DECLARADO.items()
}

COR_SEM_CLASSE = CORES_POR_CLASSE["hub"]

CAMPOS_DO_ARRANJO = ("quando", "aparelhos", "faces", "mapa", "leituras")

FRASES_DA_ORIGEM_DA_VELOCIDADE = {
    "placa": "É o que a placa-mãe diz.",
    "declarada": "É o que você disse.",
    "aparelho": "Um aparelho está nesta entrada a 5 Gbps.",
    "": "A placa-mãe não diz. Diga você.",
}

TIPOS_DO_APARELHO_NA_PAGINA: tuple[tuple[str, str], ...] = (
    ("teclado", "Teclado"), ("mouse", "Mouse"), ("wifi", "Wi-Fi"), ("webcam", "Webcam"),
    ("caixa_de_som", "Caixa de som"), ("outro", "Outro"),
)

SEM_MAPA = "sem-mapa"
SEM_LEITURA = "sem-leitura"

FRASES_SEM_LEITURA: dict[str, str] = {
    SEM_MAPA: "Entradas ainda não mapeadas",
    SEM_LEITURA: "Não deu para ler as entradas deste computador",
}

NADA_A_SUGERIR = "Nada a sugerir"

DICA_DO_ENLACE = "Pode ser a entrada, o hub, o cabo, o extensor ou o próprio aparelho."
