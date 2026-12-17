import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix"
CLASSES = ("funcional", "desenho", "texto", "homonimo")
INVENTARIO = {
    "kytyps5": {"interface/desenho_da_experimental.py": "desenho"},
    "mgba": {
        "daemon/subsystems/identidade_do_jogo.py": "funcional",
        "interface/desenho_da_experimental.py": "desenho",
        "utils/memoria_dos_controles.py": "texto",
    },
    "dolphin": {
        "daemon/subsystems/identidade_do_jogo.py": "funcional",
        "interface/desenho_da_experimental.py": "desenho",
        "utils/memoria_dos_controles.py": "texto",
    },
    "retroarch": {
        "daemon/subsystems/identidade_do_jogo.py": "funcional",
        "interface/aba10.py": "desenho",
        "interface/desenho_da_experimental.py": "desenho",
        "utils/memoria_dos_controles.py": "texto",
    },
    "lutris": {
        "integrations/camadas_vulkan.py": "funcional",
        "integrations/cura_por_estrada.py": "funcional",
        "integrations/lista_de_exclusao.py": "funcional",
        "integrations/quem_o_jogo_le.py": "funcional",
        "profiles/steam_app.py": "funcional",
        "interface/aba10.py": "desenho",
        "interface/desenho_da_experimental.py": "desenho",
        "utils/memoria_dos_controles.py": "texto",
    },
    "azahar": {"daemon/subsystems/identidade_do_jogo.py": "funcional"},
    "itch": {
        "integrations/quem_o_jogo_le.py": "funcional",
        "profiles/steam_app.py": "funcional",
    },
    "gerenciador-de-tema": {"interface/desenho_da_experimental.py": "desenho"},
    "auto-clique": {"core/acessivel.py": "homonimo"},
    "imersao": {
        "profiles/o_jogo_que_passa_ao_modo_da_extensao.py": "funcional",
        "interface/desenho_da_experimental.py": "desenho",
        "interface/hefesto_vivo.py": "desenho",
        "interface/janela_do_imersao.py": "desenho",
        "daemon/subsystems/tato_vivo.py": "homonimo",
        "interface/aba03.py": "homonimo",
        "interface/pacotes/a03_gatilhos.py": "homonimo",
        "interface/pacotes/a05_vibracao.py": "homonimo",
        "interface/pacotes/camada.py": "homonimo",
        "interface/pacotes/meus_efeitos.py": "homonimo",
        "profiles/efeitos_de_imersao.py": "homonimo",
        "profiles/estilos_de_jogo.py": "homonimo",
        "profiles/perfis_da_comunidade.py": "homonimo",
    },
}
TETO_FUNCIONAL = {
    "imersao": 1, "lutris": 5, "retroarch": 1, "dolphin": 1, "mgba": 1, "kytyps5": 0,
    "azahar": 1, "itch": 2, "gerenciador-de-tema": 0, "auto-clique": 0,
}


def _arquivos_que_citam(nome: str) -> set[str]:
    padrao = re.compile(rf"\b{re.escape(nome)}\b", re.IGNORECASE)
    achados = set()
    for arquivo in RAIZ.rglob("*.py"):
        relativo = arquivo.relative_to(RAIZ)
        if "mods" in relativo.parts:
            continue
        if padrao.search(arquivo.read_text(encoding="utf-8", errors="replace")):
            achados.add(relativo.as_posix())
    return achados


def test_todo_arquivo_que_cita_esta_no_inventario():
    novos = {n: sorted(_arquivos_que_citam(n) - set(INVENTARIO[n])) for n in INVENTARIO}
    novos = {n: a for n, a in novos.items() if a}
    assert not novos, f"o núcleo passou a citar extensão em arquivo novo: {novos}"


def test_o_inventario_nao_guarda_arquivo_que_ja_nao_cita():
    sobras = {n: sorted(set(INVENTARIO[n]) - _arquivos_que_citam(n)) for n in INVENTARIO}
    sobras = {n: a for n, a in sobras.items() if a}
    assert not sobras, f"tire do INVENTARIO o que já não cita: {sobras}"


def test_toda_linha_do_inventario_tem_uma_das_classes():
    tortas = {(n, a, c) for n, linhas in INVENTARIO.items() for a, c in linhas.items()
              if c not in CLASSES}
    assert not tortas, f"classe fora de {CLASSES}: {tortas}"


def test_a_citacao_funcional_so_cai_e_o_teto_acompanha():
    medido = {n: sum(1 for c in linhas.values() if c == "funcional")
              for n, linhas in INVENTARIO.items()}
    assert medido == TETO_FUNCIONAL, f"acerte o TETO_FUNCIONAL com o medido: {medido}"
