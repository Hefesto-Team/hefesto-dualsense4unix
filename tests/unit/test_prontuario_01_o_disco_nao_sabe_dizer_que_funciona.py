"""PRONTUARIO-01 (16/08/2026) — o disco não sabe dizer que um jogo funciona.

O alvo dela, ao sair em 15/08: *"espero de fato que tenhamos tudo resolvido e
cada um dos jogos locais jogável via cabo ou bt"*. O prontuário é a régua desse
alvo, e a primeira coisa que ele precisa fazer é **recusar o número fácil**.

**A prova de que "funciona" não se lê no disco.** `Jogo Fictício A` e `FICTICIO04`
têm a MESMA assinatura: mesmo motor, mesmas famílias de API (`rawinput` e
`xinput` por `LoadLibrary`), mesmo wrapper na linha, mesmo Steam Input
desligado. Um funciona e o outro não — medido, com o jogo aberto, em
16/08/2026. Qualquer prontuário que pintasse os dois de verde estaria certo
sobre um e errado sobre o outro, sem meio de saber qual.

Por isso o veredito é **impedimento**, e o balde bom se chama
``sem_impedimento_conhecido`` — que é uma frase mais longa e mais honesta que
"pronto".

Este arquivo trava as duas metades: que o prontuário NOMEIA o que sabe (com a
cura junto), e que ele não promete o que não sabe.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations.api_de_entrada import Familia, Veredito
from hefesto_dualsense4unix.integrations.prontuario_dos_jogos import (
    EXCECAO_INERTE,
    IMPEDIDO,
    LINHA_INTOCAVEL,
    NAO_SEI,
    SEM_EXECUTAVEL,
    SEM_IMPEDIMENTO,
    SEM_WRAPPER,
    Censo,
    Prontuario,
    e_infraestrutura,
    levantar_censo,
)
from hefesto_dualsense4unix.integrations.steam_launch_options import (
    IGNORE_SIGNATURE,
    WRAPPER_LAUNCH,
    _vdf_escape,
)

_FICTICIO03, _Jogo Fictício A, _FICTICIO07 = "3357650", "2542020", "1599660"
#: A linha real do Ficticio03 quando a variável de crash dela comeu o wrapper.
_COMIDA = "VKD3D_CONFIG=no_upload_hvv %command%"


def _com_wrapper(extra: str = "") -> str:
    return f"{WRAPPER_LAUNCH}" if not extra else f"{WRAPPER_LAUNCH} {extra}"


# ---------------------------------------------------------------------------
# O que o prontuário NUNCA diz
# ---------------------------------------------------------------------------
class TestNaoPrometeOQueNaoSabe:
    def test_o_balde_bom_nao_se_chama_pronto(self) -> None:
        """O nome é a promessa. "sem impedimento conhecido" não é "funciona"."""
        assert SEM_IMPEDIMENTO == "sem_impedimento_conhecido"
        assert "funciona" not in SEM_IMPEDIMENTO
        assert "pronto" not in SEM_IMPEDIMENTO

    def test_Jogo Fictício A_e_ficticio04_saem_iguais(self) -> None:
        """A MORDIDA conceitual: o disco não separa os dois, e o veredito diz isso.

        Um prontuário que os separasse estaria inventando — e é justamente o
        tipo de invenção convincente que já custou horas nesta casa.
        """
        from hefesto_dualsense4unix.integrations.api_de_entrada import Evidencia

        assinatura = Evidencia(
            executavel=Path("/jogo/X-Win64-Shipping.exe"),
            imports=("kernel32.dll",),
            familias=frozenset({Familia.XINPUT, Familia.RAWINPUT}),
            carrega_xinput_dinamicamente=True,
        )
        quebrado = Prontuario(
            appid=_Jogo Fictício A, nome="Jogo Fictício A", raiz=Path("/jogo"),
            linha=_com_wrapper(), evidencia=assinatura, steam_input="0",
        )
        funciona = Prontuario(
            appid="2497900", nome="FICTICIO04", raiz=Path("/jogo"),
            linha=_com_wrapper(), evidencia=assinatura, steam_input="0",
        )
        assert quebrado.veredito == funciona.veredito == SEM_IMPEDIMENTO
        assert quebrado.api is funciona.api is Veredito.INDECISO

    def test_pasta_ausente_e_nao_sei_nunca_verde(self) -> None:
        ficha = Prontuario(appid="1", nome="Sumiu", raiz=None, linha=_com_wrapper())
        assert ficha.veredito == NAO_SEI


# ---------------------------------------------------------------------------
# O que ele diz, com a cura ao lado
# ---------------------------------------------------------------------------
class TestNomeiaOQueSabe:
    def test_sem_wrapper_e_impedido_e_a_cura_e_automatica(self) -> None:
        ficha = Prontuario(
            appid=_FICTICIO03, nome="FICTICIO03", raiz=Path("/jogo"), linha=_COMIDA
        )
        assert ficha.veredito == IMPEDIDO
        (estorvo,) = [e for e in ficha.estorvos if e.chave == SEM_WRAPPER]
        assert estorvo.automatica
        assert "hefesto-launch" in estorvo.o_que
        assert estorvo.a_cura  # nunca um diagnóstico sem saída

    def test_a_lista_estendida_a_mao_e_estorvo_com_cura_automatica(self) -> None:
        """ERA `test_linha_intocavel_nao_promete_conserto_automatico`, e o nome
        dele era a frase que caducou em 06/09/2026 (07-Q1).

        A razão escrita — *"quem editou a linha à mão fica com um
        fragmento-comando pendurado se o produto reescrever por cima"* — valia
        para reescrever por cima. `subtrair_nosso_ignore` não reescreve: ela
        tira o nosso par de dentro da lista dela, e a atribuição sai inteira e
        volta inteira.
        """
        ficha = Prontuario(
            appid="1",
            nome="Com IGNORE à mão",
            raiz=Path("/jogo"),
            linha=f"{IGNORE_SIGNATURE},0x057e/0x2009 %command%",
        )
        chaves = [e.chave for e in ficha.estorvos]
        assert LINHA_INTOCAVEL not in chaves
        assert SEM_WRAPPER in chaves
        (estorvo,) = [e for e in ficha.estorvos if e.chave == SEM_WRAPPER]
        assert estorvo.automatica

    def test_o_que_o_reparo_nao_alcanca_continua_nomeado_e_com_dono(self) -> None:
        """O estorvo NÃO morreu — ele deixou de ser o caso comum.

        E ele ganhou cura automática junto: o reparo TENTA e diz o que
        conseguiu, que é melhor que mandá-la revisar a linha na Steam à mão.
        Quem tranca a promessa é o portão do `test_ponte_steam_input_01`, que
        compara `_ESTORVOS` com `_CURAS`.
        """
        ficha = Prontuario(
            appid="1",
            nome="Com IGNORE entre aspas",
            raiz=Path("/jogo"),
            linha='SDL_GAMECONTROLLER_IGNORE_DEVICES="0x054c/0x0ce6,0x057e/0x2009" %command%',
        )
        chaves = [e.chave for e in ficha.estorvos]
        assert LINHA_INTOCAVEL in chaves
        assert SEM_WRAPPER not in chaves

    def test_excecao_inerte_o_caso_do_ficticio07(self) -> None:
        """Ela pôs o jogo na lista, e a lista não estava fazendo nada.

        Medido em 16/08/2026: Ficticio07 na allowlist com
        `UseSteamControllerConfig = 0`. A lista só PRESERVA o que já estava
        ligado — nunca liga.
        """
        ficha = Prontuario(
            appid=_FICTICIO07, nome="Ficticio07", raiz=Path("/jogo"),
            linha=_com_wrapper(), steam_input="0", na_allowlist=True,
        )
        assert EXCECAO_INERTE in [e.chave for e in ficha.estorvos]

    def test_allowlist_com_steam_input_ligado_nao_e_estorvo(self) -> None:
        ficha = Prontuario(
            appid=_FICTICIO03, nome="FICTICIO03", raiz=Path("/jogo"),
            linha=_com_wrapper(), steam_input="2", na_allowlist=True,
        )
        assert EXCECAO_INERTE not in [e.chave for e in ficha.estorvos]

    def test_sem_executavel_e_cegueira_declarada(self) -> None:
        from hefesto_dualsense4unix.integrations.api_de_entrada import Evidencia

        ficha = Prontuario(
            appid="1", nome="Ilegível", raiz=Path("/jogo"),
            linha=_com_wrapper(), evidencia=Evidencia(executavel=None),
        )
        (estorvo,) = [e for e in ficha.estorvos if e.chave == SEM_EXECUTAVEL]
        assert not estorvo.automatica


class TestOEstadoDoSteamInput:
    @pytest.mark.parametrize(
        ("do_jogo", "global_", "esperado"),
        [
            ("2", "0", True),
            ("0", "2", False),
            (None, "2", True),
            (None, "0", False),
            (None, None, None),
        ],
    )
    def test_o_valor_do_jogo_vence_o_global(
        self, do_jogo: str | None, global_: str | None, esperado: bool | None
    ) -> None:
        ficha = Prontuario(
            appid="1", nome="X", steam_input=do_jogo, steam_input_global=global_
        )
        assert ficha.steam_input_ligado is esperado


class TestAFraseParaATela:
    def test_com_pendencia_o_nome_aparece(self) -> None:
        """A regra do WRAPPER-EM-TODOS-01: nomear, nunca só contar."""
        censo = Censo(jogos=[
            Prontuario(appid=_FICTICIO03, nome="FICTICIO03", raiz=Path("/j"), linha=_COMIDA),
            Prontuario(appid="2", nome="Outro", raiz=Path("/j"), linha=_com_wrapper()),
        ])
        frase = censo.frase()
        assert "FICTICIO03" in frase
        assert "2 jogos com pendência" not in frase

    def test_muitos_impedidos_ainda_nomeia_os_primeiros(self) -> None:
        censo = Censo(jogos=[
            Prontuario(appid=str(i), nome=f"Jogo {i}", raiz=Path("/j"), linha=_COMIDA)
            for i in range(6)
        ])
        frase = censo.frase()
        assert "Jogo 0" in frase
        assert "e mais 3" in frase

    def test_sem_pendencia_a_frase_conta_quem_depende_de_espelho(self) -> None:
        from hefesto_dualsense4unix.integrations.api_de_entrada import Evidencia

        so_xinput = Evidencia(
            executavel=Path("/j/x.exe"), familias=frozenset({Familia.XINPUT})
        )
        censo = Censo(jogos=[
            Prontuario(appid="1", nome="A", raiz=Path("/j"),
                       linha=_com_wrapper(), evidencia=so_xinput),
        ])
        assert "1 dependem do espelho XInput" in censo.frase()

    def test_biblioteca_vazia_nao_inventa_numero(self) -> None:
        assert "Nenhum jogo" in Censo().frase()


class TestOCensoDeVerdade:
    """Um HOME de bancada com o layout REAL: três árvores `apps` e um manifesto."""

    @pytest.fixture()
    def casa(self, tmp_path: Path) -> Path:
        steamapps = tmp_path / ".steam/steam/steamapps"
        (steamapps / "common/Ficticio03").mkdir(parents=True)
        (steamapps / f"appmanifest_{_FICTICIO03}.acf").write_text(
            '"AppState"\n{\n'
            f'\t"appid"\t\t"{_FICTICIO03}"\n'
            '\t"name"\t\t"FICTICIO03"\n'
            '\t"installdir"\t\t"Ficticio03"\n}\n',
            encoding="utf-8",
        )
        (steamapps / "appmanifest_1493710.acf").write_text(
            '"AppState"\n{\n\t"appid"\t\t"1493710"\n'
            '\t"name"\t\t"Proton Experimental"\n'
            '\t"installdir"\t\t"Proton"\n}\n',
            encoding="utf-8",
        )
        config = tmp_path / ".steam/steam/userdata/1/config"
        config.mkdir(parents=True)
        (config / "localconfig.vdf").write_text(
            '"UserLocalConfigStore"\n{\n'
            '\t"Software"\n\t{\n\t\t"Valve"\n\t\t{\n\t\t\t"Steam"\n\t\t\t{\n'
            '\t\t\t\t"apps"\n\t\t\t\t{\n'
            f'\t\t\t\t\t"{_FICTICIO03}"\n\t\t\t\t\t{{\n'
            f'\t\t\t\t\t\t"LaunchOptions"\t\t"{_COMIDA}"\n'
            "\t\t\t\t\t}\n\t\t\t\t}\n\t\t\t}\n\t\t}\n\t}\n"
            # a árvore que a Steam NÃO lê para LaunchOptions, com o wrapper nela
            '\t"apps"\n\t{\n'
            f'\t\t"{_FICTICIO03}"\n\t\t{{\n'
            f'\t\t\t"LaunchOptions"\t\t"{_vdf_escape(WRAPPER_LAUNCH)}"\n'
            '\t\t\t"UseSteamControllerConfig"\t\t"2"\n'
            "\t\t}\n\t}\n}\n",
            encoding="utf-8",
        )
        return tmp_path

    def test_a_infraestrutura_fica_de_fora(self, casa: Path) -> None:
        censo = levantar_censo(casa, allowlist=[], examinar=False)
        assert [j.nome for j in censo.jogos] == ["FICTICIO03"]

    def test_a_arvore_errada_nao_esconde_a_pendencia(self, casa: Path) -> None:
        """A MORDIDA que junta as duas curas de hoje.

        Sem a âncora de caminho do ARVORE-ERRADA-01, o wrapper da árvore errada
        vence e o Ficticio03 sai verde — exatamente o que aconteceu às 05h.
        """
        censo = levantar_censo(casa, allowlist=[], examinar=False)
        (ficha,) = censo.jogos
        assert not ficha.tem_wrapper
        assert ficha.veredito == IMPEDIDO
        assert "FICTICIO03" in censo.frase()

    def test_casa_sem_steam_devolve_censo_vazio_sem_levantar(self, tmp_path: Path) -> None:
        censo = levantar_censo(tmp_path, allowlist=[], examinar=False)
        assert censo.jogos == []
        assert censo.erros == []


class TestFiltroDeInfraestrutura:
    @pytest.mark.parametrize(
        "nome",
        ["Proton 10.0", "Proton Experimental", "Steam Linux Runtime 3.0 (sniper)",
         "Steamworks Common Redistributables"],
    )
    def test_ferramentas_da_steam(self, nome: str) -> None:
        assert e_infraestrutura(nome)

    @pytest.mark.parametrize("nome", ["FICTICIO03", "Jogo Fictício A", "Protonaut", "Stray"])
    def test_jogos_de_verdade(self, nome: str) -> None:
        """`Protonaut` começa com "Proton" e É um jogo — a borda importa."""
        assert not e_infraestrutura(nome)
