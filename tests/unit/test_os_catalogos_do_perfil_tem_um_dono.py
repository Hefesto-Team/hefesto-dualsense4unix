"""Os catálogos do perfil têm um dono, e as telas e o daemon derivam dele (01/12/2026).

O perfil guarda escolhas de um catálogo fechado (alvos, momentos, bases da luz, padrões dos motores,
estilos sem opinião, faixas da ativação e do mouse). Cada tela e cada motor que reescreve a lista à
mão envelhece calado: o validador que não reconhece a chave devolve `None`, e a escolha some do
perfil ao reler. Aqui cada lista que a tela ou o motor usa é comparada com a do dono.
"""
from __future__ import annotations

from typing import get_args

from hefesto_dualsense4unix.profiles import schema


def test_os_alvos_e_os_momentos_da_tela_sao_os_do_schema() -> None:
    from hefesto_dualsense4unix.interface import aba10
    from hefesto_dualsense4unix.interface.pacotes import a10_perfis

    alvos = get_args(schema.AlvoDoPerfil)
    momentos = get_args(schema.EventoDoPerfil)
    assert alvos == a10_perfis.ALVOS_DO_PERFIL
    assert momentos == a10_perfis.EVENTOS_DO_PERFIL
    assert set(a10_perfis.ROTULO_DO_ALVO) == set(alvos)
    assert set(a10_perfis.ROTULO_DO_MOMENTO) == set(momentos)
    assert [a[0] for a in aba10.ALVOS_DO_DESENHO] == list(alvos)
    assert [m[0] for _, grupo in aba10.MOMENTOS_DO_DESENHO for m in grupo] == list(momentos)


def test_as_tabelas_de_base_da_luz_da_tela_cobrem_o_catalogo_do_schema() -> None:
    from hefesto_dualsense4unix.interface.pacotes import a04_iluminacao as luz

    donas = set(schema.TODAS_AS_BASES_DA_LUZ)
    assert set(luz.ROTULO_DA_BASE) == donas
    assert set(luz.RITMO_DA_BASE) == donas
    assert set(luz.DICA_DA_BASE) == donas
    nos_grupos = [b for _, bases in luz.GRUPOS_DA_LISTA for b in bases if b != luz.SEM_EFEITO]
    assert sorted(nos_grupos) == sorted(donas)
    assert {luz.base_do_token(luz.token_da_base(b)) for b in donas} == donas
    assert luz.base_do_token(luz.token_da_base("base-de-mentira")) is None


def test_os_padroes_dos_motores_do_schema_sao_os_do_catalogo_e_do_daemon() -> None:
    from hefesto_dualsense4unix.daemon.subsystems import padroes_de_vibracao as motores
    from hefesto_dualsense4unix.profiles import padroes_dos_motores as catalogo

    assert schema.ESCOLHAS_DE_IMERSAO == catalogo.ESCOLHAS == motores.ESCOLHAS
    assert set(motores.PADROES) == set(catalogo.CHAVES)
    assert set(motores.ROTULOS) == set(catalogo.CHAVES)
    assert set(motores.DICAS) == set(catalogo.ESCOLHAS)
    for chave in catalogo.ESCOLHAS:
        peca = schema.ControllerRumbleOverride(efeito_imersao=chave)
        assert peca.efeito_imersao == chave
    assert schema.ControllerRumbleOverride(efeito_imersao="de_mentira").efeito_imersao is None


def test_os_selos_da_coluna_atencao_tem_a_ordem_do_painel() -> None:
    from hefesto_dualsense4unix.app.actions.jogar import painel
    from hefesto_dualsense4unix.interface.pacotes import a01_jogar

    assert a01_jogar.ORDEM_DA_GRAVIDADE is painel.ORDEM_DA_GRAVIDADE
    assert len(set(painel.ORDEM_DA_GRAVIDADE)) == len(painel.ORDEM_DA_GRAVIDADE)
    assert {aviso.selo for aviso in painel.AVISOS_DA_TELA} <= set(painel.ORDEM_DA_GRAVIDADE)
    assert painel.SELO_DO_ERRO in painel.ORDEM_DA_GRAVIDADE


def test_os_estilos_sem_opiniao_sao_so_os_do_catalogo_de_estilos() -> None:
    from hefesto_dualsense4unix.daemon.subsystems import intensidade_da_cena, padroes_de_vibracao
    from hefesto_dualsense4unix.profiles import estilos_de_jogo, formas_de_haptica

    chaves = {e.chave for e in estilos_de_jogo.ESTILOS}
    assert chaves >= estilos_de_jogo.SEM_OPINIAO
    assert {"nativo", "personalizado"} == estilos_de_jogo.SEM_OPINIAO
    assert estilos_de_jogo.SEM_COR == estilos_de_jogo.SEM_OPINIAO
    assert intensidade_da_cena.ESTILOS_SEM_GRADUACAO == estilos_de_jogo.SEM_OPINIAO
    assert estilos_de_jogo.SEM_OPINIAO <= formas_de_haptica.SEM_TIMBRE
    assert chaves >= formas_de_haptica.SEM_TIMBRE
    for tabela in (formas_de_haptica.POR_ESTILO, padroes_de_vibracao.POR_ESTILO):
        assert set(tabela) <= chaves - estilos_de_jogo.SEM_OPINIAO
    for conjunto in (formas_de_haptica.SEM_CORPO, formas_de_haptica.SEM_GRAO):
        assert conjunto <= chaves


def _limites(modelo: type, campo: str) -> tuple[object, object, object]:
    info = modelo.model_fields[campo]  # type: ignore[attr-defined]
    ge = next((m.ge for m in info.metadata if hasattr(m, "ge")), None)
    le = next((m.le for m in info.metadata if hasattr(m, "le")), None)
    return info.default, ge, le


def test_a_ativacao_do_perfil_e_a_da_tela_tem_as_faixas_do_motor() -> None:
    from hefesto_dualsense4unix.core import ativacao_de_botao as motor
    from hefesto_dualsense4unix.core import curva_do_analogico, filtro_de_botao
    from hefesto_dualsense4unix.interface.pacotes import a06_navegacao as tela

    config = schema.ProfileAtivacaoConfig
    pares = {
        "ativacao.longo_ms": (motor.LONGO_S, motor.FAIXA_DO_LONGO_MS),
        "ativacao.duplo_ms": (motor.DUPLO_S, motor.FAIXA_DO_DUPLO_MS),
        "ativacao.repete_apos_ms": (motor.REPETE_APOS_S, motor.FAIXA_DO_ATRASO_MS),
    }
    for chave, (padrao_s, faixa) in pares.items():
        campo = chave.split(".")[1]
        assert _limites(config, campo) == (round(padrao_s * 1000), faixa[0], faixa[1])
        passo = tela.AC_PASSOS[chave]
        assert (passo[1], passo[2]) == faixa
        assert tela.AC_DE_FABRICA[chave] == round(padrao_s * 1000)
    taxa = _limites(config, "repete_por_segundo")
    assert taxa == (motor.REPETE_POR_SEGUNDO, *motor.FAIXA_DA_TAXA)
    assert tuple(tela.AC_PASSOS["ativacao.repete_por_segundo"][1:3]) == motor.FAIXA_DA_TAXA
    assert tela.AC_DE_FABRICA["ativacao.repete_por_segundo"] == motor.REPETE_POR_SEGUNDO
    for campo, faixa in (
        ("repique_ms", filtro_de_botao.FAIXA_DO_REPIQUE_MS),
        ("aperto_minimo_ms", filtro_de_botao.FAIXA_DO_APERTO_MINIMO_MS),
        ("ps_travado_ms", filtro_de_botao.FAIXA_DO_PS_TRAVADO_MS),
    ):
        assert _limites(config, campo)[2] == faixa[1]
    assert tela.AC_CURVAS == curva_do_analogico.CURVAS


def test_o_mouse_do_perfil_e_o_do_daemon_tem_o_padrao_e_as_faixas_do_motor() -> None:
    from hefesto_dualsense4unix.app.draft_config import MouseDraft
    from hefesto_dualsense4unix.cli import cmd_mouse
    from hefesto_dualsense4unix.daemon.lifecycle import DaemonConfig
    from hefesto_dualsense4unix.integrations import uinput_mouse as motor

    assert _limites(schema.ProfileMouseConfig, "speed") == (
        motor.DEFAULT_MOUSE_SPEED, motor.MOUSE_SPEED_MIN, motor.MOUSE_SPEED_MAX)
    assert _limites(schema.ProfileMouseConfig, "scroll_speed") == (
        motor.DEFAULT_SCROLL_SPEED, motor.SCROLL_SPEED_MIN, motor.SCROLL_SPEED_MAX)
    assert DaemonConfig().mouse_speed == motor.DEFAULT_MOUSE_SPEED
    assert DaemonConfig().mouse_scroll_speed == motor.DEFAULT_SCROLL_SPEED
    assert cmd_mouse.MOUSE_SPEED_MAX == motor.MOUSE_SPEED_MAX
    assert _limites(MouseDraft, "speed") == _limites(schema.ProfileMouseConfig, "speed")
    assert _limites(MouseDraft, "scroll_speed") == _limites(
        schema.ProfileMouseConfig, "scroll_speed")
    cursor = schema.ProfileCursorConfig.model_fields
    assert cursor["zona_morta"].default == motor.MOVE_DEADZONE
    assert cursor["curva"].default == motor.MOUSE_EXPO


def test_os_analogicos_do_perfil_tem_as_curvas_os_eixos_e_as_faixas_do_motor() -> None:
    from hefesto_dualsense4unix.core import curva_do_analogico as motor

    campos = schema.ProfileAnalogicosConfig.model_fields
    assert get_args(campos["curva"].annotation) == motor.CURVAS
    assert get_args(get_args(campos["inverter"].annotation)[0]) == motor.EIXOS
    assert get_args(get_args(campos["mao"].annotation)[0]) == motor.MAOS  # (noqa-acento)
    for campo, faixa in (
        ("zona_morta", motor.FAIXA_DA_ZONA_MORTA),
        ("zona_externa", motor.FAIXA_DA_ZONA_EXTERNA),
        ("sensibilidade", motor.FAIXA_DA_SENSIBILIDADE),
        ("gatilho_inicio", motor.FAIXA_DO_GATILHO),
        ("gatilho_fim", motor.FAIXA_DO_GATILHO),
    ):
        assert _limites(schema.ProfileAnalogicosConfig, campo)[1:] == faixa
