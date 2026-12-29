from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Baixado:
    nome: str
    baixa: tuple[str, str]
    raiz: str
    caminho: str
    apaga: tuple[str, str] | None
    prazo: str
    sobra: bool = False
    fica_porque: str = ""


RAIZES = ("cache", "dados", "estado", "config", "lar", "arvore", "steam", "sistema", "nenhuma")

_PROTON = "src/hefesto_dualsense4unix/integrations/proton_pin.py"
_ATUALIZADOR = "src/hefesto_dualsense4unix/app/actions/pecas_do_atualizador.py"
_BLUEZ = "scripts/construir_bluez_backport.sh"
_PIPEWIRE = "scripts/construir_pipewire_backport.sh"
_PORTAL = "scripts/construir_portal_cosmic_backport.sh"
_PURGA_DO_CACHE = ("uninstall.sh", '"${_cache_do_xdg}/hefesto-dualsense4unix" \\')
_PURGA_DA_CONFIG = ("uninstall.sh", '"${_cfg_do_xdg}/hefesto-dualsense4unix" \\')
_LIMPAR = ("src/hefesto_dualsense4unix/cli/cmd_limpar.py", "def sobras_do_cache")
_OBRA_OU_CI = "roda só na obra ou no CI, nunca na máquina de quem usa"


def _dkms(pasta: str, apaga: str) -> Baixado:
    return Baixado(
        nome=f"o fonte do kernel para o DKMS {pasta}",
        baixa=(f"assets/dkms/{pasta}/preparar-o-fonte.py", "def _do_stable(tag: str)"),
        raiz="sistema",
        caminho=f"/var/lib/dkms/hefesto-{pasta}",
        apaga=("uninstall.sh", apaga),
        prazo="enquanto o módulo estiver instalado",
    )


BAIXADOS: tuple[Baixado, ...] = (
    Baixado(
        nome="o pacote do Proton",
        baixa=(_PROTON, "def baixar_a_release"),
        raiz="cache",
        caminho="proton",
        apaga=(_PROTON, "def apagar_as_sobras"),
        prazo="até sair de uso; fica o em uso, e a anterior sai quando a nova entra",
    ),
    Baixado(
        nome="o Proton extraído",
        baixa=(_PROTON, "def default_compat_dir"),
        raiz="steam",
        caminho="compatibilitytools.d",
        apaga=(_PROTON, "def apagar_as_sobras"),
        prazo="as versões fora de uso saem no atualizar; a em uso fica",
        fica_porque="a versão em uso é dado de quem joga",
    ),
    Baixado(
        nome="a consulta da última versão do Proton",
        baixa=(_PROTON, "def _ler_da_rede"),
        raiz="cache",
        caminho="proton/ultima-do-ge.json",
        apaga=_PURGA_DO_CACHE,
        prazo="trocada a cada consulta",
    ),
    Baixado(
        nome="a fonte do BlueZ",
        baixa=(_BLUEZ, 'FONTES="${CACHE}/bluez-fontes"'),
        raiz="cache",
        caminho="bluez-fontes",
        apaga=_LIMPAR,
        prazo="até o fim da compilação",
        sobra=True,
    ),
    Baixado(
        nome="a compilação do BlueZ",
        baixa=(_BLUEZ, 'OBRA="${CACHE}/bluez-obra"'),
        raiz="cache",
        caminho="bluez-obra",
        apaga=_LIMPAR,
        prazo="até o fim da compilação",
        sobra=True,
    ),
    Baixado(
        nome="a entrega do BlueZ",
        baixa=(_BLUEZ, 'SAIDA="${CACHE}/bluez-backport"'),
        raiz="cache",
        caminho="bluez-backport",
        apaga=_PURGA_DO_CACHE,
        prazo="enquanto o BlueZ da casa estiver instalado",
    ),
    Baixado(
        nome="a fonte do PipeWire",
        baixa=(_PIPEWIRE, 'FONTES="${CACHE}/pipewire-fontes"'),
        raiz="cache",
        caminho="pipewire-fontes",
        apaga=_LIMPAR,
        prazo="até o fim da compilação",
        sobra=True,
    ),
    Baixado(
        nome="a compilação do PipeWire",
        baixa=(_PIPEWIRE, 'OBRA="${CACHE}/pipewire-obra"'),
        raiz="cache",
        caminho="pipewire-obra",
        apaga=_LIMPAR,
        prazo="até o fim da compilação",
        sobra=True,
    ),
    Baixado(
        nome="a entrega do PipeWire",
        baixa=(_PIPEWIRE, 'SAIDA="${CACHE}/pipewire-backport"'),
        raiz="cache",
        caminho="pipewire-backport",
        apaga=_PURGA_DO_CACHE,
        prazo="enquanto o PipeWire da casa estiver instalado",
    ),
    Baixado(
        nome="a fonte do portal do COSMIC",
        baixa=(_PORTAL, "source --download-only"),
        raiz="cache",
        caminho="portal-cosmic-fontes",
        apaga=_LIMPAR,
        prazo="até o fim da compilação",
        sobra=True,
    ),
    Baixado(
        nome="a compilação do portal do COSMIC",
        baixa=(_PORTAL, 'OBRA="${CACHE}/portal-cosmic-obra"'),
        raiz="cache",
        caminho="portal-cosmic-obra",
        apaga=_LIMPAR,
        prazo="até o fim da compilação",
        sobra=True,
    ),
    Baixado(
        nome="a entrega do portal do COSMIC",
        baixa=(_PORTAL, 'SAIDA="${CACHE}/portal-cosmic-backport"'),
        raiz="cache",
        caminho="portal-cosmic-backport",
        apaga=_PURGA_DO_CACHE,
        prazo="enquanto o portal da casa estiver instalado",
    ),
    Baixado(
        nome="as peças do atualizador",
        baixa=(_ATUALIZADOR, "def _baixar(url: str, destino: Path"),
        raiz="cache",
        caminho="atualizador",
        apaga=_PURGA_DO_CACHE,
        prazo="trocadas a cada atualização",
    ),
    Baixado(
        nome="a consulta do atualizador",
        baixa=(_ATUALIZADOR, "def _ler(url: str) -> bytes"),
        raiz="nenhuma",
        caminho="",
        apaga=None,
        prazo="lida na memória",
        fica_porque="não grava arquivo",
    ),
    Baixado(
        nome="as rodas do Python do atualizador",
        baixa=(_ATUALIZADOR, '"wheel", "--wheel-dir"'),
        raiz="cache",
        caminho="atualizador/python",
        apaga=(_ATUALIZADOR, "shutil.rmtree(pasta, ignore_errors=True)"),
        prazo="até o download seguinte",
    ),
    Baixado(
        nome="a peça do GDK",
        baixa=("install.sh", 'curl -fsSL --max-time 60 -o "${_peca_tmp}/${arquivo}"'),
        raiz="dados",
        caminho="wine",
        apaga=("scripts/lib/o_lar_do_install.sh", ".local/share/hefesto-dualsense4unix/wine/"),
        prazo="enquanto o produto estiver instalado",
    ),
    Baixado(
        nome="o ambiente Python da árvore",
        baixa=("install.sh", '-e "${ROOT_DIR}[${_extras}]"'),
        raiz="arvore",
        caminho=".venv",
        apaga=("uninstall.sh", 'rm -rf "${ROOT_DIR}/.venv"'),
        prazo="enquanto o produto estiver instalado",
    ),
    Baixado(
        nome="as fontes tipográficas",
        baixa=("scripts/install_fonts.sh", "curl -sSL --fail --max-time 60"),
        raiz="lar",
        caminho=".local/share/fonts/hefesto-dualsense4unix",
        apaga=("uninstall.sh", 'bash "${ROOT_DIR}/scripts/install_fonts.sh" --remove'),
        prazo="enquanto o produto estiver instalado",
    ),
    Baixado(
        nome="o catálogo da vitrine",
        baixa=("src/hefesto_dualsense4unix/mods/vitrine.py", "def baixar_da_internet"),
        raiz="estado",
        caminho="vitrine",
        apaga=("uninstall.sh", "removendo o catálogo baixado da vitrine"),
        prazo="trocado a cada consulta; sai no --purge-config, sem ir ao backup",
    ),
    Baixado(
        nome="o perfil da comunidade",
        baixa=("src/hefesto_dualsense4unix/profiles/perfis_da_comunidade.py",
               "def baixar_da_internet"),
        raiz="config",
        caminho="profiles",
        apaga=_PURGA_DA_CONFIG,
        prazo="enquanto quem joga o mantiver",
        fica_porque="o perfil baixado vira perfil de quem joga",
    ),
    _dkms("hid-nintendo", "dkms_remove_patched_module hefesto-hid-nintendo"),
    _dkms("hid-playstation", "dkms_remove_patched_module hefesto-hid-playstation"),
    _dkms("rtw88-usb", "dkms_remove_patched_module hefesto-rtw88-usb"),
    _dkms("usb-f-hid", "dkms_remove_patched_module hefesto-usb-f-hid"),
    _dkms("uhid", "sudo dkms remove hefesto-uhid/1.0.0 --all >/dev/null"),
    Baixado(
        nome="a fonte da receita nova",
        baixa=("scripts/hefesto_receita_nova.py", "def ler(url: str) -> bytes"),
        raiz="sistema",
        caminho="/var/cache/hefesto-backport-<peça>",
        apaga=("scripts/hefesto_atualizador_raiz.sh",
               'rm -rf --one-file-system -- "/var/cache/private/hefesto-backport-$1"'),
        prazo="até o fim da construção na caixa",
        sobra=True,
    ),
    Baixado(
        nome="a entrega da receita nova",
        baixa=("scripts/hefesto_atualizador_raiz.sh", 'base="${CACHE}/backports/${peca}"'),
        raiz="sistema",
        caminho="/var/cache/hefesto-dualsense4unix/backports",
        apaga=("uninstall.sh", "/var/cache/hefesto-dualsense4unix/backports"),
        prazo="enquanto o pacote da casa estiver instalado",
    ),
    Baixado(
        nome="o pacote do MangoHud guardado pelo ajudante",
        baixa=("scripts/hefesto_atualizador_raiz.sh", '"${CACHE}/mangohud/novo.tar.gz"'),
        raiz="sistema",
        caminho="/var/cache/hefesto-dualsense4unix/mangohud",
        apaga=("uninstall.sh", "rm -rf /var/cache/hefesto-dualsense4unix/mangohud"),
        prazo="ficam o atual e o anterior, até o desinstalar",
    ),
    Baixado(
        nome="a soma publicada do MangoHud",
        baixa=("scripts/hefesto_atualizador_raiz.sh", "_digest_publicado() {"),
        raiz="nenhuma",
        caminho="",
        apaga=None,
        prazo="lida na memória",
        fica_porque="não grava arquivo",
    ),
    Baixado(
        nome="o fonte do kernel do Pop",
        baixa=("scripts/conferir_o_kernel_novo.py", "def baixar_do_pop"),
        raiz="nenhuma",
        caminho="",
        apaga=None,
        prazo="pasta temporária que some no fim",
        fica_porque=_OBRA_OU_CI,
    ),
    Baixado(
        nome="as peças do AppImage",
        baixa=("scripts/build_appimage.sh", "curl --fail --silent --show-error"),
        raiz="nenhuma",
        caminho="",
        apaga=None,
        prazo="o tempo da obra",
        fica_porque=_OBRA_OU_CI,
    ),
    Baixado(
        nome="a folha do tema claro para as telas do design",
        baixa=("scripts/design_telas.py", "def _baixar(endereco: str) -> str"),
        raiz="nenhuma",
        caminho="",
        apaga=None,
        prazo="lida na memória",
        fica_porque=_OBRA_OU_CI,
    ),
    Baixado(
        nome="a chave do Pop no CI",
        baixa=("scripts/ci/instalar_como_usuaria.sh", "curl -fsSL --retry 3"),
        raiz="nenhuma",
        caminho="",
        apaga=None,
        prazo="o tempo do CI",
        fica_porque=_OBRA_OU_CI,
    ),
)

_O_LAR = "scripts/lib/o_lar_do_install.sh"
_INTEGRACOES = "src/hefesto_dualsense4unix/integrations"
_VIGIA = f"{_INTEGRACOES}/vigia_do_jogo_novo.py"
_SHADERS = f"{_INTEGRACOES}/shaders_da_steam.py"
_ATUALIZACOES = "src/hefesto_dualsense4unix/app/actions/atualizador.py"
_VERSAO = "src/hefesto_dualsense4unix/app/actions/versao_ao_abrir.py"
_EXTENSOES = "src/hefesto_dualsense4unix/mods/instalador.py"
_ENQUANTO_INSTALADO = "enquanto o produto estiver instalado"
_HISTORICO = "é o histórico de quem usa; sai no --purge-config"


def _do_estado(
    nome: str,
    caminho: str,
    baixa: tuple[str, str],
    apaga: str,
    prazo: str = _ENQUANTO_INSTALADO,
    fica_porque: str = "",
) -> Baixado:
    quem = ("uninstall.sh", apaga)
    return Baixado(nome, baixa, "estado", caminho, quem, prazo, fica_porque=fica_porque)


def _vai_ao_backup(nome: str, caminho: str, baixa: tuple[str, str]) -> Baixado:
    return _do_estado(nome, caminho, baixa, 'log "guardando ${_sobra} no backup',
                      "até o --purge-config, que o leva ao backup")


CRIADOS_EM_USO: tuple[Baixado, ...] = (
    Baixado(
        nome="o recibo do install",
        baixa=("scripts/lib/recibo_do_install.sh", "fechar_o_recibo() {"),
        raiz="estado",
        caminho="recibo-do-install.tsv",
        apaga=(_O_LAR, "_guardar_so_o_que_ficou() {"),
        prazo="até o desinstalar; se um arquivo mudado fica, a linha dele fica junto",
    ),
    _do_estado("os diários do install", "install-*", ("install.sh", "_TEMPO_DOS_PASSOS="),
               'rm -f "${_estado}"/install-*'),
    _do_estado("o registro das sobreposições", "camadas-vulkan.json",
               (f"{_INTEGRACOES}/camadas_vulkan.py", "ESTADO_BASENAME"),
               "camadas-vulkan.json instalacao.json"),
    _do_estado("o registro da instalação", "instalacao.json",
               (f"{_INTEGRACOES}/registro_da_instalacao.py", "ARQUIVO ="),
               "instalacao.json primeiros-passos.json"),
    _do_estado("a marca dos primeiros passos", "primeiros-passos.json",
               ("src/hefesto_dualsense4unix/interface/pacotes/primeiros_passos.py",
                "ARQUIVO_DA_MARCA ="),
               "primeiros-passos.json wrapper-visto.json"),
    _do_estado("o registro do atalho visto", "wrapper-visto.json",
               (f"{_INTEGRACOES}/sentinela_do_wrapper.py", "REGISTRO_BASENAME ="),
               "wrapper-visto.json gabinete.json"),
    _do_estado("o censo do gabinete", "gabinete.json",
               (f"{_INTEGRACOES}/censo_do_gabinete.py", "NOME_DO_ARQUIVO ="),
               "wrapper-visto.json gabinete.json"),
    _do_estado("o lugar de cada adaptador", "lugares-dos-adaptadores.json",
               (f"{_INTEGRACOES}/bluez_dbus.py", '"lugares-dos-adaptadores.json"'),
               "lugares-dos-adaptadores.json conexao-zumbi.json"),
    _do_estado("a volta da vigia de conexões", "conexao-zumbi.json",
               ("src/hefesto_dualsense4unix/daemon/subsystems/conexoes.py", '"conexao-zumbi.json"'),
               "lugares-dos-adaptadores.json conexao-zumbi.json"),
    _do_estado("a partida que falhou", "partida-que-falhou",
               ("scripts/partida_que_falhou.py", "NOME_DO_ARQUIVO ="),
               "partida-que-falhou partida-que-falhou.novo"),
    _do_estado("o registro das opções por jogo", "opcoes-escritas.json",
               (f"{_INTEGRACOES}/opcoes_por_jogo.py", "REGISTRO_BASENAME ="),
               'rm -f "${_estado}/opcoes-escritas.json"'),
    _do_estado("o registro das correções de vídeo", "correcoes-de-video.json",
               (f"{_INTEGRACOES}/correcoes_de_video.py", "REGISTRO_BASENAME ="),
               'rm -f "${_estado}/correcoes-de-video.json"'),
    _do_estado("a sentinela do teclado na tela", "teclado-na-tela.conf",
               ("scripts/install_osk.sh", "readonly SENTINELA_PADRAO="),
               'rm -f "${_estado}/teclado-na-tela.conf"'),
    _do_estado("o ambiente de cada jogo", "launch_env",
               ("src/hefesto_dualsense4unix/daemon/launch_env.py", "def materialize_launch_env"),
               'rm -rf "${_estado}/launch_env"'),
    _do_estado("o diário do kernel", "kernel.log",
               ("scripts/storm_watch.sh", 'LOG="${STATE_DIR}/kernel.log"'),
               '"${_kernel_log}" "${_kernel_log}.1"', fica_porque=_HISTORICO),
    _do_estado("o registro do serviço", "servico.log",
               ("src/hefesto_dualsense4unix/utils/logging_config.py", "NOME_DO_REGISTRO ="),
               '"${ESTADO_DO_RADIO}/servico.log"', fica_porque=_HISTORICO),
    _do_estado("o diário do rádio", "radio-diario.jsonl",
               (f"{_INTEGRACOES}/diario_do_radio.py", "NOME_DO_DIARIO ="),
               'rm -f "${_diario_sessao}"', fica_porque=_HISTORICO),
    _do_estado("o diário do USB", "usb-diario.jsonl",
               (f"{_INTEGRACOES}/diario_do_usb.py", "NOME_DO_DIARIO ="),
               '"${ESTADO_DO_RADIO}/usb-diario.jsonl.1"',
               "512 KiB e a geração anterior, até o --purge-config", _HISTORICO),
    _do_estado("os aparelhos já vistos no USB", "usb-vistos.json",
               (f"{_INTEGRACOES}/diario_do_usb.py", "NOME_DOS_VISTOS ="),
               '"${ESTADO_DO_RADIO}/usb-vistos.json"',
               "os 256 últimos, até o --purge-config", _HISTORICO),
    _do_estado("o registro de estímulos", "estimulos.jsonl",
               ("src/hefesto_dualsense4unix/utils/estimulos.py", "NOME_DOS_ESTIMULOS ="),
               '"${ESTADO_DO_RADIO}/estimulos.jsonl.1"',
               "512 KiB e a geração anterior, por 7 dias; a partida do serviço tira o vencido",
               _HISTORICO),
    Baixado(
        nome="o registro do Proton pinado",
        baixa=(_PROTON, "LOCK_STATE_BASENAME ="),
        raiz="estado",
        caminho="proton-pin-lock.json",
        apaga=(_PROTON, "state.unlink(missing_ok=True)"),
        prazo="até o Proton pinado se destravar",
    ),
    Baixado(
        nome="o registro do pré-cache de shaders",
        baixa=(_SHADERS, "ESTADO_BASENAME ="),
        raiz="estado",
        caminho="shaders-da-steam.json",
        apaga=(_SHADERS, "estado_path(home).unlink(missing_ok=True)"),
        prazo="até o pré-cache voltar",
    ),
    _vai_ao_backup("a conferência do atualizador", "atualizador-conferencia.json",
                   (_ATUALIZACOES, "ARQUIVO_DA_CONFERENCIA =")),
    _vai_ao_backup("o andamento do atualizador", "atualizador-andamento.json",
                   (_ATUALIZACOES, "ARQUIVO_DO_ANDAMENTO =")),
    _vai_ao_backup("as versões anteriores das peças", "atualizador-anteriores.json",
                   (_ATUALIZACOES, "ARQUIVO_DAS_ANTERIORES =")),
    _vai_ao_backup("as peças que já estão na versão nova", "atualizador-ja-esta.json",
                   (_ATUALIZACOES, "ARQUIVO_DO_QUE_JA_ESTA =")),
    _vai_ao_backup("o registro das atualizações", "atualizador.log",
                   (_ATUALIZACOES, "def _girar_o_registro")),
    _vai_ao_backup("a conferência da última baixada", "versao-baixada.json",
                   (_VERSAO, "ARQUIVO_DA_BAIXA =")),
    _vai_ao_backup("a versão de antes do último avanço", "versao-anterior.json",
                   (_VERSAO, "ARQUIVO_DA_ANTERIOR =")),
    _vai_ao_backup("o aviso da cura desfeita", "curas-avisadas.json",
                   (f"{_INTEGRACOES}/curas_da_casa.py", "ARQUIVO_DO_AVISO =")),
    _vai_ao_backup("a ficha da captura da tela", "tela-do-portal.ficha",
                   (f"{_INTEGRACOES}/tela_do_jogo.py", '"tela-do-portal.ficha"')),
    _vai_ao_backup("as pilhas das paradas do serviço", "pilhas",
                   ("src/hefesto_dualsense4unix/daemon/subsystems/vigia_do_laco.py",
                    "TETO_DAS_PILHAS_BYTES =")),
    _vai_ao_backup("o diário dos gestos das extensões", "gestos-das-extensoes.log",
                   (_EXTENSOES, "TETO_DO_DIARIO_DOS_GESTOS_BYTES =")),
    _vai_ao_backup("a sonda do pasta", "sonda-do-pasta.json",
                   ("src/hefesto_dualsense4unix/mods/supervisor.py", "SONDA_DO_PASTA =")),
    _do_estado("os dados e os diários das extensões", "mods",
               ("src/hefesto_dualsense4unix/utils/xdg_paths.py", "def mods_dados_dir"),
               "guardando os dados das extensões ${_sobra} no backup",
               "até o --purge-config, que os leva ao backup"),
    Baixado(
        nome="o registro das versões de antes de cada peça",
        baixa=("install.sh", "VERSOES-ANTERIORES.txt"),
        raiz="cache",
        caminho="*/VERSOES-ANTERIORES.txt",
        apaga=_PURGA_DO_CACHE,
        prazo="até o --purge-config, que o leva ao backup",
        fica_porque="é por ele que os --restore-* acham a versão de antes de cada pacote",
    ),
    Baixado(
        nome="os sinais de cada arquivo de jogo",
        baixa=(f"{_INTEGRACOES}/ficha_declarada.py", "_NOME_DOS_SINAIS ="),
        raiz="cache",
        caminho="sinais-dos-arquivos.json",
        apaga=_PURGA_DO_CACHE,
        prazo="até o --purge-config",
    ),
    Baixado(
        nome="os ajustes do vigia do jogo novo",
        baixa=(_VIGIA, 'DROPIN_DOS_CAMINHOS = "caminhos.conf"'),
        raiz="lar",
        caminho=".config/systemd/user/hefesto-steam-input-guard.*.d",
        apaga=(_O_LAR, ".config/systemd/user/hefesto-steam-input-guard.path.d/"),
        prazo=_ENQUANTO_INSTALADO,
    ),
    Baixado(
        nome="o Python compilado dos atalhos",
        baixa=("install.sh", "arquivo_de_terceiro.py"),
        raiz="lar",
        caminho=".local/share/hefesto-dualsense4unix/bin/__pycache__",
        apaga=(_O_LAR, ".local/share/hefesto-dualsense4unix/bin/"),
        prazo=_ENQUANTO_INSTALADO,
    ),
    Baixado(
        nome="os perfis de fábrica",
        baixa=("scripts/install_profiles.sh", "readonly MARKER="),
        raiz="config",
        caminho="profiles/*.json",
        apaga=_PURGA_DA_CONFIG,
        prazo="até o --purge-config, que os leva ao backup",
        fica_porque="o perfil de fábrica vira o de quem joga na primeira edição",
    ),
    Baixado(
        nome="os retratos dos pareamentos",
        baixa=("scripts/bt_bonds_snapshot.sh", "bt-bonds"),
        raiz="sistema",
        caminho="/var/lib/hefesto-dualsense4unix/bt-bonds.pre-uninstall-*",
        apaga=("uninstall.sh", 'sudo rm -rf -- "${_copia_antiga}"'),
        prazo="até o --purge-config",
        fica_porque="é por eles que os controles pareados voltam sem parear de novo",
    ),
)
