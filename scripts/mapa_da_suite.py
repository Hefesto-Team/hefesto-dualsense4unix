#!/usr/bin/env python3
from __future__ import annotations

import argparse
import ast
import csv
import io
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

PACOTE = "hefesto_dualsense4unix"
TETO_DE_AREAS = 43
A_DECIDIR = "a-decidir"
A_MAO = "docs/data/mapa-da-suite-a-mao.csv"
CABECALHO = ("arquivo", "area", "linhas", "testes", "primeira", "votos", "segunda", "votos_da_segunda", "origem")

ABAS = (
    ("aba01-jogar", r"a01_jogar|aba01|01-jogar|actions\.jogar|actions/jogar"),
    ("aba02-controles", r"a02_controles|aba02|a13_mapa_do_controle|mapa-do-controle|cartao_do_controle|controle_vivo"),
    ("aba03-gatilhos", r"a03_gatilhos|aba03|03-gatilhos|triggers_actions|trigger_specs"),
    ("aba05-vibracao", r"a05_vibracao|aba05|05-vibracao|rumble_actions|telas\.vibracao|telas/vibracao|meus_efeitos"),
    ("aba06-navegacao", r"a06_navegacao|aba06|06-navegacao|mouse_actions|input_actions"),
    ("aba07-lancadores", r"a07_lancadores|aba07|07-lancadores|desenho_dos_lancadores|launch_wrapper_dialog"),
    ("aba08-conexoes", r"a08_conexoes|aba08|08-conexoes|a12_mapa_das_portas|interface\.conexoes|interface/conexoes"
     r"|pagina_do_mapa|logica_do_mapa|dados_do_mapa|interface\.mapa|mapa-das-portas\.html|mapa-do-radio"),
    ("aba09-sistema", r"a09_sistema|aba09|09-sistema|interface\.sistema|interface/sistema|interface\.atualizacoes"
     r"|pacotes\.atualizacoes"),
    ("aba10-perfis", r"a10_perfis|aba10|10-perfis|perfis_web|profiles_actions|pacotes\.perfil\b"),
)

SERVICO = (
    ("som-microfone", r"microfone|mic_da_mesa|bt_mic|luz_do_mic|mic_monitor|fontes_de_captura|cmd_mic"),
    ("som-saida", r"alto_falante|audio_control|audio_ks|porta_do_som|retrato_do_som|separador_do_som|som_do_controle"
     r"|ondas_de_som|energia_do_som|filho_de_som|laco_de_audio|dualsense_bt_audio|som_do_sistema|ouvinte_do_som"
     r"|audio_saida|speaker_scale|cmd_speaker"),
    ("haptica-e-vibracao", r"haptica|classe_do_rumble|transiente_do_jogo|core\.rumble|core/rumble|ipc_rumble_policy"
     r"|subsystems\.rumble|subsystems/rumble|tato_vivo|padroes_de_vibracao|vibracao_do_jogo|intensidade_da_cena"
     r"|diario_do_corpo|padroes_dos_motores|cmd_rumble|motor_do_no"),
    ("gatilho-e-luz", r"trigger_effects|led_control|lightbar|sysfs_leds|external_leds|ds_output_report|escritor_cru"
     r"|a04_iluminacao|aba04|04-iluminacao|lightbar_actions|luz_animada|gatilho_do_jogo|efeitos_de_luz|efeitos_de_imersao|gatilho_fim_de_sequencia|o_recibo_dos_efeitos"
     r"|cor_do_plastico"),
    ("radio", r"agente_de_pareamento|bluez|central_do_radio|conexao_zumbi|diario_do_radio|gesto_de_pareamento"
     r"|gesto_de_reconexao|mesa_de_radio|plano_de_radio|radio_da_mesa|ar_do_adaptador|faixas_do_ar|faixa_do_wifi"
     r"|queda_do_wifi|apelido_do_dongle|receptor_sem_fio|censo_das_ondas|pulso_do_radio|governador_do_radio"
     r"|scripts/bt_"),
    ("cabo-e-portas", r"pad_usb|usb_pai|diario_do_usb|o_cabo_em_espera|integrations\.mapa_das_portas"
     r"|integrations/mapa_das_portas|portas_do_barramento|censo_do_barramento|censo_do_gabinete"
     r"|entradas_do_gabinete|entrada_a_entrada|storm_doctor|lugar_declarado|arranjo_da_mesa|exame_da_mesa"
     r"|ordens_da_mesa|ouvido_do_usb|subsystems\.conexoes|subsystems/conexoes|subsystems\.chegada"
     r"|dicas_da_conexao|relogio_da_conexao|banco_do_udev"),
    ("broker", r"hidraw_broker|quem_segura_o_pad"),
    ("entrada-do-controle", r"evdev_reader|physical_report_reader|core\.controller|core/controller"
     r"|backend_pydualsense|atraso_da_entrada|filtro_de_botao|curva_do_analogico|troca_do_analogico"
     r"|remapeamento_de_botao|entradas_do_controle|subsystems\.poll|sensor_hub|fake_controller|numeros_da_sony"
     r"|linhagem_nintendo|core\.bateria|battery_journal|bateria_da_mesa|leitor_do_estado"),
    ("pads-virtuais", r"uhid_|uinput_gamepad|virtual_pad|no_do_vpad|vestido_de_dualsense|subsystems\.gamepad"
     r"|subsystems/gamepad|external_identity|external_mask|subsystems\.identity|subsystems\.coop|subsystems/coop"
     r"|identidade_do_jogo|jogadores_na_mesa|cmd_gamepad|cmd_coop|o_modo_no_ar|core\.modos"),
    ("mouse-e-teclado", r"uinput_keyboard|uinput_mouse|subsystems\.keyboard|subsystems\.mouse|subsystems\.hotkey"
     r"|navegacao_interna|big_picture|keyboard_mappings|acoes_de_botao|acoes_do_gesto|limites_do_mouse"
     r"|core\.acessivel|hotkey_daemon|ativacao_de_botao|cmd_mouse|o_dono_do_evento"),
    ("movimento-e-dsu", r"virtual_motion|roteador_de_movimento|protocolo_dsu|servidor_dsu|udp_server"
     r"|subsystems\.dsu|subsystems\.udp|canal_sem_imu"),
    ("laco-do-servico", r"daemon\.main|daemon\.lifecycle|laco_do_servico|passos_do_laco|caderno_do_tique"
     r"|daemon\.connection|daemon\.context|state_store|subsystems\.base|vigia_do_laco|subsystems\.metrics"
     r"|quem_mexe|taxa_do_laco|ritmo_do_fio|daemon\.protocols|cmd_metrics"),
    ("ipc-e-linha-de-comando", r"ipc_handlers|ipc_server|protocolo_do_ipc|subsystems\.ipc|ipc_bridge"
     r"|pedido_ao_servico|ipc_client|chamada_ao_|cli\.app|cmd_basico|cmd_status|cmd_controller|cmd_test"
     r"|cmd_native|cmd_esquecer|cmd_freestyle|cmd_lightbar_reset|tui\."),
    ("steam", r"steam_|atalhos_da_steam|impedimentos_da_steam|shaders_da_steam|fora_do_servico|cmd_steam"
     r"|steam_app"),
    ("proton-e-video", r"proton|camadas_vulkan|correcoes_de_video|curas_da_casa|cura_por_estrada"
     r"|contratos_de_fora"),
    ("lancamento-do-jogo", r"atalhos_dos_lancadores|censo_dos_lancadores|reposicao_dos_lancadores"
     r"|sandbox_dos_lancadores|lista_de_exclusao|sentinela_do_wrapper|envs_do_lancamento|ambiente_do_jogo"
     r"|receitas_de_ambiente|opcoes_por_jogo|jogos_locais|prontuario_dos_jogos"
     r"|vigia_do_jogo_novo|launch_env|hefesto-launch|carona_do_wrapper|logger_do_avulso"),
    ("jogo-em-cena", r"window_detect|window_backends|identidade_de_janela|o_que_o_jogo_ve|quem_o_jogo_le"
     r"|tela_do_jogo|telemetria|subsystems\.autoswitch|subsystems/autoswitch|game_signal|profiles\.autoswitch"
     r"|troca_no_fim_do_jogo|mode_transition"),
    ("perfis", r"profiles\.|profiles/|profile_writer|cmd_profile|draft_config|alvo_de_edicao"),
    ("extensoes", r"\.mods\b|/mods/|mods\.|plugin_api|subsystems\.plugins|gestos_dos_acessorios"
     r"|volta_dos_acessorios|cmd_mod|cmd_plugin"),
    ("janela-e-bandeja", r"interface\.|interface/|app\.tray|app/tray|arranque|gui_prefs|atos_da_bandeja|cmd_tray"
     r"|janela_ao_entrar|versao_ao_abrir|app\.actions|app\.mesa|textos_de_aplicacao|desktop_notifications"),
    ("install-e-sistema", r"install\.sh|uninstall\.sh|service_install|kernel_cmdline|registro_da_instalacao"
     r"|a_acl_do_login|units_de_usuario|cmd_doctor|doctor\.sh|system_check|atualizador|recarga_do_install"
     r"|relancar|scripts/[a-z_]+\.sh|assets/.*\.(rules|service|conf)|packaging/|dkms|migrate_legacy_paths"
     r"|temperatura_da_maquina|bateria_do_computador|utils\.maquina"),
    ("memoria-e-utilitarios", r"utils\.|utils/"),
)

PORTOES = (
    ("portao-anonimato", r"anonim|check_endereco_de_radio|check_numero_de_serie|check_autoria|faixa_sintetica"
     r"|check_a_biblioteca_pessoal|formas_do_endereco"),
    ("portao-texto-da-tela", r"frases_banidas|validar-acentuacao|validar-glifos|vocabulario_vedado"
     r"|gerar-frases-de-tela|i18n"),
    ("linguas", r"scripts/linguas|linguas\.toml"),
    ("portao-desenho", r"regua_do_mockup|mockup/|mesa_do_mockup|gerar_as_paginas|interface\.gerar|interface\.monta"
     r"|tokens_do_topo|folha_da_casa"),
    ("portao-fronteiras", r"nao_escreve_nome_de_lancador|tem_um_dono|tem_dono|fronteira"),
    ("portao-contratos", r"check_contrato_ipc|mapa-controles\.csv|check_version_consistency|docs/protocol"),
    ("portao-processo", r"docs/process|check_colisao_de_sprints|enxuto|scripts/hooks|\.github/|gerar-painel"
     r"|gerar-indice-html|costurar"),
    ("portao-empacotamento", r"check_packaging_parity|build_deb|build_flatpak|build_appimage|flatpak/|pyproject"),
    ("bancada-mapa", r"scripts/bancada/(?:mapa\.py|cenarios)"),
    ("bancada-aparelho", r"scripts/bancada/(?:(?:som|corpo|olhos|jogo|controle|comparar|gravador|pousado)\.py|gravacoes)"),
    ("bancada", r"scripts/bancada"),
    ("catraca-da-suite", r"conftest|rodar-a-suite|mapa_da_suite|tests/unit|de_mentira"),
)

AREAS = ABAS + SERVICO + PORTOES
NOMES_DAS_AREAS = tuple(nome for nome, _ in AREAS)

PELO_NOME = (
    (r"^test_a_?0?1_|aba_jogar|a_jogar_", "aba01-jogar"),
    (r"^test_a_?02_|aba02|aba_controles", "aba02-controles"),
    (r"^test_a_?03_|aba_03|aba_gatilhos", "aba03-gatilhos"),
    (r"^test_a_?04_|aba_iluminacao", "gatilho-e-luz"),
    (r"^test_a_?05_|aba_vibracao", "aba05-vibracao"),
    (r"^test_a_?06_|aba_navegacao", "aba06-navegacao"),
    (r"^test_a_?07_|aba_lancadores", "aba07-lancadores"),
    (r"^test_a_?08_|aba_?08|a_conexoes_|da_conexoes|de_conexoes|aba_conexoes", "aba08-conexoes"),
    (r"^test_a_?09_|aba_sistema", "aba09-sistema"),
    (r"^test_a_?10_|aba10|aba_perfis", "aba10-perfis"),
)

CAMINHO_DO_REPOSITORIO = re.compile(
    r"(?:^|[\s\"'/])(?:src|scripts|assets|docs|packaging|flatpak|mockup|tests|\.github)/[\w./-]+"
    r"|(?:^|/)(?:install|uninstall|run)\.sh$|\d\d-[a-z]+\.html$"
)
PALAVRAS_DO_NOME = (
    (r"microfone|_mic_|_mic\b|mudo", "som-microfone"),
    (r"_som_|alto_falante|pactl|volume|ondas", "som-saida"),
    (r"haptica|vibra|rumble|tato|motor|tremor", "haptica-e-vibracao"),
    (r"_luz_|lightbar|gatilho|trigger|_led|_cor_", "gatilho-e-luz"),
    (r"radio|bluetooth|bluez|_bt_|parea|adaptador|dongle|zumbi|wifi|reconex", "radio"),
    (r"_cabo_|_usb|gadget|porta_do_|portas|entrada_a_entrada|_mesa", "cabo-e-portas"),
    (r"broker|hidraw", "broker"),
    (r"analogic|leitor_do_controle|_leitura_|bateria|_edge_|syn_dropped|zona_morta", "entrada-do-controle"),
    (r"_pad_|_pads_|vpad|uhid|xbox|coop|_p1_|_p4_|jogador|fisico|identidade|mascara", "pads-virtuais"),
    (r"teclado|mouse|cursor|hotkey|atalho_d[oa]_|big_picture|touchpad|navegacao|wasd", "mouse-e-teclado"),
    (r"dsu|movimento|_giro|_mira_|sensor|acelerometro|udp", "movimento-e-dsu"),
    (r"_laco_|_tique_|daemon|_servico_|_fio|metricas|repouso", "laco-do-servico"),
    (r"ipc|linha_de_comando|_cli_|pedido|tui", "ipc-e-linha-de-comando"),
    (r"steam", "steam"),
    (r"proton|vulkan|shader|video|_ge_|wine", "proton-e-video"),
    (r"lancador|launch|wrapper|ambiente|exclusao|emulador|prontuario|_arme_", "lancamento-do-jogo"),
    (r"janela_ativa|foco|autoswitch|troca_automatica|telemetria|window|wlrctl|cosmic", "jogo-em-cena"),
    (r"perfil|perfis|profile|freestyle|estilo", "perfis"),
    (r"extensao|extensoes|_porta_|_caixa_|modificac|plugin|_mod_|acessorio|tema|css|kit", "extensoes"),
    (r"janela|bandeja|tray|primeiros_passos|rodape|pagina|_aba_|_tela_|mockup|vivo", "janela-e-bandeja"),
    (r"install|doctor|atualiza|cmdline|kernel|versao|clone|pacote|reinici|migra", "install-e-sistema"),
    (r"anonim|endereco", "portao-anonimato"),
    (r"frase|narram|acento|maiuscula", "portao-texto-da-tela"),
    (r"mockup|desenho_congelado|paginas_se_geram", "portao-desenho"),
    (r"tem_dono|tem_um_dono|nucleo_nao|um_dono_so", "portao-fronteiras"),
    (r"contrato", "portao-contratos"),
    (r"enxuto|painel|indice_html|sprint", "portao-processo"),
    (r"_suite_|teste_anterior|smoke|_fake_|duble", "catraca-da-suite"),
)
PESO_DO_NOME = 2


def _regras() -> list[tuple[str, re.Pattern[str]]]:
    return [(nome, re.compile(padrao)) for nome, padrao in AREAS]


def _modulo(pontilhado: str, raiz: Path) -> str:
    partes = pontilhado.split(".")
    while len(partes) > 1:
        base = raiz / "src" / Path(*partes)
        if base.with_suffix(".py").is_file() or (base / "__init__.py").is_file():
            return ".".join(partes)
        partes.pop()
    return ""


def _sinais(arvore: ast.AST, raiz: Path) -> set[str]:
    achados: set[str] = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.ImportFrom) and no.module:
            if no.module.startswith(PACOTE):
                achados.update(_modulo(f"{no.module}.{a.name}", raiz) for a in no.names)
            elif no.module.startswith("tests.") and no.module != "tests.conftest":
                achados.add(no.module)
        elif isinstance(no, ast.Import):
            for a in no.names:
                if a.name.startswith(PACOTE):
                    achados.add(_modulo(a.name, raiz))
                elif a.name.startswith("tests.") and a.name != "tests.conftest":
                    achados.add(a.name)
        elif isinstance(no, ast.Constant) and isinstance(no.value, str) and len(no.value) < 200:
            texto = no.value
            if texto.startswith(PACOTE + "."):
                achados.add(_modulo(texto, raiz))
            elif CAMINHO_DO_REPOSITORIO.search(texto):
                achados.add(texto)
    achados.discard("")
    achados.discard(PACOTE)
    return achados


def _ler(arquivo: Path) -> tuple[ast.AST | None, str]:
    texto = arquivo.read_text(encoding="utf-8", errors="replace")
    try:
        return ast.parse(texto), texto
    except SyntaxError:
        return None, texto


def arquivo_da_area(area: str) -> str:
    return f"tests/unit/test_{area.replace('-', '_')}.py"


def _a_mao(raiz: Path) -> dict[str, str]:
    escolhas = raiz / A_MAO
    if not escolhas.is_file():
        return {}
    with escolhas.open(encoding="utf-8", newline="") as aberto:
        return {linha["arquivo"]: linha["area"] for linha in csv.DictReader(aberto)}


def classificar(arquivo: Path, raiz: Path, a_mao: dict[str, str]) -> dict[str, object]:
    arvore, texto = _ler(arquivo)
    sinais = _sinais(arvore, raiz) if arvore is not None else set()
    for sinal in sorted(s for s in sinais if s.startswith("tests.")):
        apoio = raiz / (sinal.replace(".", "/") + ".py")
        arvore_do_apoio = _ler(apoio)[0] if apoio.is_file() else None
        if arvore_do_apoio is not None:
            sinais |= {s for s in _sinais(arvore_do_apoio, raiz) if not s.startswith("tests.")}
    votos: Counter[str] = Counter()
    regras = _regras()
    for sinal in sinais:
        for area, regra in regras:
            if regra.search(sinal):
                votos[area] += 1
                break
    for padrao, area in PALAVRAS_DO_NOME:
        if re.search(padrao, arquivo.name):
            votos[area] += PESO_DO_NOME
    ordem = sorted(votos.items(), key=lambda par: (-par[1], par[0]))[:2]
    total = sum(votos.values())
    primeira, quantos = ordem[0] if ordem else ("", 0)
    segunda, da_segunda = ordem[1] if len(ordem) > 1 else ("", 0)
    relativo = arquivo.relative_to(raiz).as_posix()
    pelo_nome = next((area for padrao, area in PELO_NOME if re.search(padrao, arquivo.name)), "")
    nova = next((area for area in NOMES_DAS_AREAS if arquivo_da_area(area) == relativo), "")
    if nova:
        area, origem = nova, "area"
    elif relativo in a_mao:
        area, origem = a_mao[relativo], "mao"
    elif pelo_nome:
        area, origem = pelo_nome, "nome"
    elif not total:
        area, origem = A_DECIDIR, "sem-sinal"
    elif quantos == da_segunda:
        area, origem = A_DECIDIR, "empate"
    else:
        area, origem = primeira, "imports"
    return {
        "arquivo": relativo,
        "area": area,
        "linhas": texto.count("\n"),
        "testes": len(re.findall(r"^\s*(?:async\s+)?def test_", texto, flags=re.M)),
        "primeira": primeira,
        "votos": quantos,
        "segunda": segunda,
        "votos_da_segunda": da_segunda,
        "origem": origem,
    }


def arquivos_dos_testes(raiz: Path) -> list[Path]:
    try:
        feito = subprocess.run(
            ["git", "-C", str(raiz), "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "tests"],
            capture_output=True, text=True, check=False)
    except OSError:
        return sorted((raiz / "tests").rglob("*.py"))
    if feito.returncode != 0:
        return sorted((raiz / "tests").rglob("*.py"))
    nomes = {nome for nome in feito.stdout.split("\0") if nome.endswith(".py")}
    return sorted(caminho for caminho in (raiz / nome for nome in nomes) if caminho.is_file())


def arquivos_de_teste(raiz: Path) -> list[Path]:
    return [a for a in arquivos_dos_testes(raiz) if a.name.startswith("test_")]


def gerar(raiz: Path) -> str:
    a_mao = _a_mao(raiz)
    estranhas = sorted(set(a_mao.values()) - set(NOMES_DAS_AREAS))
    if estranhas:
        raise SystemExit(f"mapa_da_suite: área que não existe em {A_MAO}: {', '.join(estranhas)}")
    linhas = [classificar(a, raiz, a_mao) for a in arquivos_de_teste(raiz)]
    saida = io.StringIO()
    escritor = csv.DictWriter(saida, fieldnames=CABECALHO, lineterminator="\n", quoting=csv.QUOTE_NONNUMERIC)
    escritor.writeheader()
    escritor.writerows(linhas)
    return saida.getvalue()


def resumo(texto: str) -> str:
    linhas = list(csv.DictReader(io.StringIO(texto)))
    por_area: Counter[str] = Counter()
    testes: Counter[str] = Counter()
    tamanho: Counter[str] = Counter()
    for linha in linhas:
        por_area[linha["area"]] += 1
        testes[linha["area"]] += int(linha["testes"])
        tamanho[linha["area"]] += int(linha["linhas"])
    partes = [f"{'área':28} arquivos testes linhas"]
    for area in (*NOMES_DAS_AREAS, A_DECIDIR):
        partes.append(f"{area:28} {por_area[area]:8} {testes[area]:6} {tamanho[area]:6}")
    partes.append(f"{'total':28} {len(linhas):8} {sum(testes.values()):6} {sum(tamanho.values()):6}")
    return "\n".join(partes)


def main() -> int:
    analise = argparse.ArgumentParser()
    analise.add_argument("--raiz", type=Path, default=Path(__file__).resolve().parents[1])
    analise.add_argument("--csv", type=Path)
    analise.add_argument("--conferir", action="store_true")
    analise.add_argument("--resumo", action="store_true")
    opcoes = analise.parse_args()
    if len(NOMES_DAS_AREAS) > TETO_DE_AREAS or len(set(NOMES_DAS_AREAS)) != len(NOMES_DAS_AREAS):
        print(f"mapa_da_suite: {len(NOMES_DAS_AREAS)} áreas, o teto é {TETO_DE_AREAS}", file=sys.stderr)
        return 2
    destino = opcoes.csv or opcoes.raiz / "docs/data/mapa-da-suite.csv"
    novo = gerar(opcoes.raiz)
    if opcoes.resumo:
        print(resumo(novo))
    if opcoes.conferir:
        if not destino.is_file() or destino.read_text(encoding="utf-8") != novo:
            print(f"mapa_da_suite: {destino} está defasado; rode scripts/mapa_da_suite.py", file=sys.stderr)
            return 1
        return 0
    if destino.is_file():
        with destino.open(encoding="utf-8", newline="") as aberto:
            velhos = {linha["arquivo"] for linha in csv.DictReader(aberto)}
        nascidos = [linha["arquivo"] for linha in csv.DictReader(io.StringIO(novo))
                    if linha["arquivo"] not in velhos and linha["origem"] != "area"]
        if nascidos:
            print(f"mapa_da_suite: arquivo de teste novo não nasce; o teste entra no arquivo da área: "
                  f"{' '.join(nascidos)}", file=sys.stderr)
            return 1
    destino.write_text(novo, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
