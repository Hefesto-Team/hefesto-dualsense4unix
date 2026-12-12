from __future__ import annotations

import os
import pathlib
import shutil
import subprocess
import sys
from typing import Any

import pytest

from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import (  # noqa: F401
    ctx,
    lar,
)
from tests.unit.test_a_janela_da_extensao_age_e_gere_os_aparelhos import (  # noqa: F401
    VIVO,
    _Ponte,
    janela,
)

MOD = "pareado"
BOTOES = ["cross", "circle", "square", "triangle", "l1", "r1", "l3", "r3", "dpad_up",
          "dpad_down", "dpad_left", "dpad_right", "options", "create", "touchpad_left_press",
          "touchpad_middle_press", "touchpad_right_press"]
FORMAS = {"Nenhum": [], "Curto": [[0.6, 0.12]], "Toque": [[1.0, 0.2]],
          "Duplo": [[1.0, 0.12], [0.0, 0.1], [1.0, 0.12]]}
ENTRADAS = [("entrada_l2", "Gatilho esquerdo (L2)"), ("entrada_r2", "Gatilho direito (R2)"),
            ("entrada_analogico_esquerdo", "Analógico esquerdo"),
            ("entrada_analogico_direito", "Analógico direito"), ("entrada_touchpad", "Touchpad"),
            ("entrada_sacudir", "Sacudir"), ("entrada_inclinar", "Inclinar")]


def _deslizante(id_: str, rotulo: str, grupo: str) -> dict[str, Any]:
    return {"id": id_, "rotulo": rotulo, "tipo": "deslizante",
            "minimo": 0, "maximo": 100,
            "passo": 5, "padrao": 50, "grupo": grupo}


def _chave(id_: str, rotulo: str, grupo: str) -> dict[str, Any]:
    return {"id": id_, "rotulo": rotulo, "tipo": "ligado",
            "padrao": True, "grupo": grupo}


def pecas_do_pareado() -> dict[str, Any]:
    escolha = {"tipo": "escolha", "escolhas": ["Nenhum", "Direto", "Suave"],
               "padrao": "Nenhum", "grupo": "Toques"}
    por_botao = {"id": "toques_dos_botoes", "rotulo": "Botões", "tipo": "por_botao",
                 "formas": FORMAS, "botoes": BOTOES, "grupo": "Toques",
                 "padrao": {b: "Toque" for b in BOTOES}}
    lista = [
        _chave("toques", "Toques", "Toques"),
        por_botao,
        *({"id": i, "rotulo": r, **escolha} for i, r in ENTRADAS),
        _deslizante("forca_dos_toques", "Força (%)", "Toques"),
        _deslizante("cena_do_jogo", "Cena do jogo (%)", "Força"),
        _deslizante("teto", "Teto (%)", "Força"),
        _chave("vibrar_os_controles", "Vibrar os controles", "Força"),
        _chave("usar_o_pareado", "Aparelho", "Ligação"),
        _chave("usar_o_telefone", "Telefone", "Ligação"),
        _chave("porta_20010", "Game Mode · 20010", "Ligação"),
        _chave("servidor_de_aparelhos", "DualSense como aparelho", "Ligação"),
        {"id": "ao_vivo", "rotulo": "Ao vivo", "tipo": "livre", "modos": True},
    ]
    parear = {"id": "parear", "rotulo": "Parear", "grupo": "Aparelhos", "icone": "procurar"}
    nos_aparelhos = [{"id": "ligar", "rotulo": "Ligado", "icone": "ligar"},
                     {"id": "testar", "rotulo": "Testar", "icone": "testar"}]
    return {"opcoes": lista, "parar_tudo": True,
            "agora": ["conexoes", "aparelhos"],
            "acoes": [parear],
            "aparelhos_acoes": {"grupo": "Aparelhos",
                                "acoes": nos_aparelhos},
            "aparelhos_controles": {"grupo": "Luz"}}


VISTAS = ((1918, 840), (1212, 809))
RAIZ = pathlib.Path(__file__).resolve().parents[2]

@pytest.fixture(scope="session")
def pagina_fresca(tmp_path_factory: pytest.TempPathFactory) -> pathlib.Path:
    pasta = tmp_path_factory.mktemp("ensaio-07")
    for vizinha in (RAIZ / "src/hefesto_dualsense4unix/interface/paginas").glob("*.html"):
        shutil.copy2(vizinha, pasta / vizinha.name)
    ambiente = dict(os.environ, HEFESTO_ENSAIO=str(pasta), PYTHONDONTWRITEBYTECODE="1",
                    PYTHONPATH=os.pathsep.join(filter(None, [str(RAIZ / "src"),
                                                             os.environ.get("PYTHONPATH", "")])))
    gerou = subprocess.run([sys.executable, "-m", "hefesto_dualsense4unix.interface.aba07"],
                           cwd=RAIZ, env=ambiente, capture_output=True, text=True, timeout=300)
    assert gerou.returncode == 0, gerou.stdout[-300:] + gerou.stderr[-300:]
    return pasta / "07-lancadores.html"


_ABRIR = """(function(endereco, h, aba){
  location.hash = endereco;
  window.__hef.pintar({blocos: {'#mod-janela': h}});
  const j = document.getElementById('mod-janela');
  const rot = [...j.querySelectorAll('.mj-abas > label')].find(l => l.textContent === aba);
  if (!rot) return 'sem a aba ' + aba;
  rot.click();
  const lista = rot.nextElementSibling;
  lista.scrollTop = lista.scrollHeight;
  return 'ok';
})(%s, %s, %s)"""
ENDERECO = "#modificacao"
ENDERECO = "#modificacao"
_LER = """(function(){
  const j = document.getElementById('mod-janela');
  const marcada = j.querySelector('.mj-abas > input:checked');
  const lista = marcada.nextElementSibling.nextElementSibling;
  return JSON.stringify({topo: lista.scrollTop, altura: lista.scrollHeight,
    vista: lista.clientHeight, janela: j.getBoundingClientRect().height,
    aba: marcada ? marcada.nextElementSibling.textContent : null,
    mesma: lista === window.__lista, mostra: String(%s).trim()});
})()"""


