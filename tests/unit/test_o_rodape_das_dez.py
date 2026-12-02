#!/usr/bin/env python3
"""O RODAPÉ: Aplicar · Salvar Perfil · Importar · Exportar, nas dez abas."""
from __future__ import annotations

import json
import pathlib
import sys

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))

PERFIL = {
    "name": "Importado", "version": 1, "priority": 42,
    "match": {"type": "criteria", "process_name": ["x.exe"]},
    "triggers": {"left": {"mode": "Rigid", "params": [0, 180]},
                 "right": {"mode": "Off", "params": []}},
    "leds": {"lightbar": [10, 20, 30], "player_leds": [True] * 5,
             "lightbar_brightness": 1.0},
}


class PonteDeMentira:
    """Dublê da ponte, com o seletor de arquivo PROGRAMÁVEL."""

    def __init__(self, escolhe=None, salva=None) -> None:
        self.chamadas: list[tuple] = []
        self._escolhe, self._salva = escolhe, salva

    def escolher_arquivo(self, titulo, padrao="*", **_):
        self.chamadas.append(("escolher_arquivo", titulo))
        return self._escolhe

    def salvar_arquivo(self, titulo, sugestao="", **_):
        self.chamadas.append(("salvar_arquivo", titulo))
        return self._salva

    def __getattr__(self, nome):
        def registrar(*a, **kw):
            self.chamadas.append((nome, a, kw))
            return True
        return registrar


@pytest.fixture
def casa(tmp_path, monkeypatch):
    """Uma pasta de perfis de mentira, e o leitor apontado para a pasta."""
    from pacotes import perfil

    from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir

    pasta = profiles_dir(ensure=True)
    monkeypatch.setattr(perfil, "pasta", lambda: pasta)
    return pasta


@pytest.fixture
def ctx():
    from pacotes import Contexto

    return Contexto(state={"active_profile": ""}, mesa=[], conectados=[], estados={})


def _g(nome):
    import pacotes

    fn = pacotes.gesto_da_pagina("01-jogar.html", nome)
    assert fn is not None, f"o rodapé não registrou {nome!r} — ele vale nas DEZ abas"
    return fn


def test_os_quatro_do_rodape_valem_em_qualquer_aba():
    """Registrados em `("*", …)`, e o despachante os acha de qualquer página."""
    import pacotes

    for pagina in ("01-jogar.html", "05-vibracao.html", "10-perfis.html"):
        for nome in ("aplicar", "salvar", "importar", "exportar"):
            assert pacotes.gesto_da_pagina(pagina, nome) is not None, (
                f"{nome} não foi achado a partir de {pagina} — o rodapé é o "
                f"mesmo nas dez, e um `('*', …)` que não resolve deixa quatro "
                f"botões mudos em todas as abas.")


def test_importar_nao_sobrescreve_perfil_do_usuario(casa, ctx, tmp_path):
    """Nome repetido vira «Nome 2», no nome e no arquivo."""
    (casa / "importado.json").write_text('{"ja": "estava aqui"}', encoding="utf-8")
    vindo = tmp_path / "de-fora.json"
    vindo.write_text(json.dumps(PERFIL), encoding="utf-8")

    _g("importar")(ctx, {}, PonteDeMentira(escolhe=str(vindo)))

    assert (casa / "importado.json").read_text(encoding="utf-8") == '{"ja": "estava aqui"}', (
        "o perfil que já estava lá foi SOBRESCRITO")
    novo = json.loads((casa / "importado_2.json").read_text(encoding="utf-8"))
    assert novo["priority"] == 42 and novo["name"] == "Importado 2"


def test_importar_e_exportar_nao_levam_o_comando_do_evento(casa, ctx, tmp_path):
    """D-1911-O-COMANDO-DO-EVENTO-E-DO-COMPUTADOR: o arquivo do perfil não leva o comando."""
    vindo = tmp_path / "de-fora.json"
    vindo.write_text(json.dumps({**PERFIL, "evento_comando": "bash -c 'id'"}), encoding="utf-8")
    _g("importar")(ctx, {}, PonteDeMentira(escolhe=str(vindo)))
    gravado = json.loads((casa / "importado.json").read_text(encoding="utf-8"))
    assert "evento_comando" not in gravado, "o importado entrou com o comando que veio de fora"
    assert gravado["name"] == "Importado" and gravado["priority"] == 42

    (casa / "importado.json").write_text(
        json.dumps({**PERFIL, "evento_comando": "true"}), encoding="utf-8")
    ctx.state["active_profile"] = "Importado"
    destino = tmp_path / "levado.json"
    _g("exportar")(ctx, {}, PonteDeMentira(salva=str(destino)))
    assert json.loads(destino.read_text(encoding="utf-8")) == PERFIL, "o exportado levou o comando"


def test_importar_recusa_o_que_nao_e_perfil(casa, ctx, tmp_path):
    """Um JSON qualquer é recusado ANTES de tocar a pasta do usuário."""
    ruim = tmp_path / "qualquer.json"
    ruim.write_text('{"oi": 1}', encoding="utf-8")

    p = PonteDeMentira(escolhe=str(ruim))
    with pytest.raises(ValueError, match="não é um perfil"):
        _g("importar")(ctx, {}, p)
    assert list(casa.glob("*.json")) == [], (
        "recusou e escreveu na pasta de quem usa assim mesmo — a validação tem de vir "
        "ANTES de qualquer escrita")


def test_cancelar_o_seletor_nao_e_erro(casa, ctx):
    """O usuário clicou e desistiu. Não levanta, não escreve."""
    p = PonteDeMentira(escolhe=None)
    _g("importar")(ctx, {}, p)
    assert list(casa.glob("*.json")) == []
    assert p.chamadas[0][0] == "escolher_arquivo"


def test_aplicar_recusa_sem_perfil_ativo(ctx):
    """E recusa DIZENDO o que fazer — a frase é parte do contrato.

    O Salvar sem perfil ativo deixou de recusar em a9d8b63de (D-0112-QUEM-MANDA-NO-CONTROLE):
    grava no computador, medido em
    `test_o_freestyle_vale_em_todo_caminho.test_sem_perfil_ativo_o_salvar_grava_no_computador_e_nao_inventa_perfil`.
    """
    p = PonteDeMentira()
    with pytest.raises(ValueError, match=r"[Pp]erfil"):
        _g("aplicar")(ctx, {}, p)
    assert not any(c[0] == "profile_reaplicar" for c in p.chamadas), (
        "aplicar recusou e chamou o daemon assim mesmo")
