from __future__ import annotations

import re




def test_o_quadrado_cheio_sem_aparelho_nao_diz_vazia() -> None:
    from hefesto_dualsense4unix.interface.conexoes import html_do_mapa

    saiu = html_do_mapa(
        [{"nome": "Traseira", "portas": ["10", "11"]}],
        quem_esta={}, extensoes={},
        veredito_de=lambda n, e: (("cheia", "Ocupada", "Com o extensor") if n == "10"
                                  else ("serve", "Serve", "")),
        rotulos={"vazia": "Vazia", "por_extensao": "Por extensão",
                 "nova_entrada": "Acrescentar entrada"},
        dicas={"esticada": "", "enumera": "{c}", "nova_entrada": "", "novo_hub": ""})
    dez = re.search(r'data-entrada="10".*?</button>', saiu, re.S)
    onze = re.search(r'data-entrada="11".*?</button>', saiu, re.S)
    assert dez and onze
    assert '<span class="mm-c">Com o extensor</span>' in dez.group(0), dez.group(0)
    assert "Vazia" not in dez.group(0)
    assert '<span class="mm-c mm-vazia">Vazia</span>' in onze.group(0), (
        "a entrada livre de verdade deixou de dizer «Vazia»")


