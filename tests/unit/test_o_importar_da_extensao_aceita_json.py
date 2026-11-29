"""O «Importar» de uma extensão aceita um arquivo JSON, de qualquer extensão
(A-RECEITA-SE-IMPORTA-DE-UM-ARQUIVO-NA-JANELA-01,
decisão D-2911-O-IMPORTAR-ACEITA-JSON-DE-QUALQUER-EXTENSAO).

O ``formato`` da opção ``importar`` ganha ``json``. O Hefesto confere só o que é dele (texto UTF-8,
JSON, até 64 KB) e grava os bytes como vieram na pasta da pessoa; o que o JSON quer dizer é da
extensão. A recusa diz a linha do erro na linha da opção, e a janela dá a linha «Receita» com
«Importar» e, importado, «Trocar» e «Tirar». Extensão FALSA de processo, em lar de mentira.

MORDIDAS (29/11/2026, executadas sobre a cura e devolvidas):

- o ``json`` fora do ``Literal`` do ``formato``:
  ``test_a_extensao_de_processo_declara_a_opcao_json``;
- o ``formato != "json"`` do ``conferir_o_bloco_e_as_opcoes`` de volta a qualquer ``importar``:
  o mesmo teste (a extensão que não é de tema volta a ser recusada);
- o ramo ``json`` arrancado do ``importados.importar`` (cai na logo):
  ``test_o_json_se_importa_como_veio_e_o_nome_vai_para_a_opcao``;
- o ``json_valido`` sem o ``JSONDecodeError``:
  ``test_o_arquivo_que_nao_e_json_se_recusa_com_a_linha``;
- o ``json`` fora do ``TAMANHO_POR_FORMATO``: ``test_o_json_acima_do_teto_se_recusa``;
- o ``json`` fora do filtro e do título do seletor:
  ``test_o_gesto_importa_o_json_e_diz_a_recusa_na_linha``.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from hefesto_dualsense4unix.mods import importados, instalador, opcoes
from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError, Lugares
from hefesto_dualsense4unix.mods.manifesto import Manifesto, ManifestoRecusadoError, ler_manifesto

INTERFACE = Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix" / "interface"
ID = "proc-json"
OPCAO = "receita_importada"
RECEITA = '{\n  "jogo": {"chave": "123"},\n  "efeitos": {}\n}\n'
TORTA = '{\n  "jogo": {"chave": "123"},\n  "efeitos": }\n'


def _manifesto(**mais: Any) -> dict[str, Any]:
    executar = ["python3", "-I", "s.py"]
    return {"id": ID, "nome": "Extensão de processo", "versao": "1.0.0",  # (noqa-acento)
            "api": ">=2,<3", "licenca": "MIT", "tipos": ["processo"],
            "processo": {"executar": executar}, "permissoes": [], "opcoes": [  # (noqa-acento)
                {"id": OPCAO, "rotulo": "Receita", "tipo": "importar", "formato": "json",
                 "grupo": "Sentir", "cartao": "Este jogo"}], **mais}


def _pasta(raiz: Path, manifesto: dict[str, Any]) -> Path:
    pasta = raiz / "fontes" / f"{manifesto['id']}-{manifesto['versao']}"  # (noqa-acento)
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "s.py").write_text("", encoding="utf-8")
    (pasta / "hefesto-mod.json").write_text(json.dumps(manifesto), encoding="utf-8")
    return pasta


def _arquivo(raiz: Path, nome: str, dados: bytes | str) -> Path:
    alvo = raiz / "escolhidos" / nome
    alvo.parent.mkdir(parents=True, exist_ok=True)
    alvo.write_bytes(dados if isinstance(dados, bytes) else dados.encode("utf-8"))
    return alvo


@pytest.fixture
def lg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Lugares:
    lugares = Lugares(codigo=tmp_path / "codigo", dados=tmp_path / "dados",  # (noqa-acento)
                      registro=tmp_path / "config" / "mods.json",
                      estado=tmp_path / "run" / "mods-estado.json")
    monkeypatch.setattr(Lugares, "do_xdg", classmethod(lambda cls: lugares))
    return lugares


@pytest.fixture
def manifesto(lg: Lugares, tmp_path: Path) -> Manifesto:
    resultado = instalador.instalar(str(_pasta(tmp_path, _manifesto())), lugares=lg)
    instalador.ligar(resultado.entrada.id, permissoes_vistas=resultado.manifesto.permissoes,
                     lugares=lg)
    return instalador.manifesto_instalado(resultado.entrada.id, lugares=lg)


def test_a_extensao_de_processo_declara_a_opcao_json(tmp_path: Path) -> None:
    lido = ler_manifesto(_pasta(tmp_path, _manifesto()))
    assert [(o.tipo, o.formato) for o in lido.opcoes] == [("importar", "json")]
    outra = _manifesto(id="proc-logo")
    outra["opcoes"][0]["formato"] = "logo"  # (noqa-acento)
    with pytest.raises(ManifestoRecusadoError, match="só uma extensão de tema importa"):
        ler_manifesto(_pasta(tmp_path, outra))


def test_o_json_se_importa_como_veio_e_o_nome_vai_para_a_opcao(
        lg: Lugares, manifesto: Manifesto, tmp_path: Path) -> None:
    """Prova da D-2911-O-IMPORTAR-ACEITA-JSON-DE-QUALQUER-EXTENSAO."""
    escolhido = _arquivo(tmp_path, "minha-receita.json", RECEITA)
    assert importados.importar(manifesto, OPCAO, escolhido, lg) == "minha-receita.json"
    assert importados.caminho(ID, OPCAO, lg).read_text(encoding="utf-8") == RECEITA
    assert opcoes.ler(manifesto, lg)[OPCAO] == "minha-receita.json"
    importados.tirar(manifesto, OPCAO, lg)
    assert not importados.caminho(ID, OPCAO, lg).exists()
    assert opcoes.ler(manifesto, lg)[OPCAO] == ""


def test_o_arquivo_que_nao_e_json_se_recusa_com_a_linha(
        lg: Lugares, manifesto: Manifesto, tmp_path: Path) -> None:
    with pytest.raises(InstalacaoRecusadaError, match="erro na linha 3"):
        importados.importar(manifesto, OPCAO, _arquivo(tmp_path, "torta.json", TORTA), lg)
    with pytest.raises(InstalacaoRecusadaError, match="UTF-8"):
        importados.importar(manifesto, OPCAO, _arquivo(tmp_path, "b.json", b"\xff\xfe{}"), lg)
    fundo = "[" * 30000 + "]" * 30000
    with pytest.raises(InstalacaoRecusadaError, match="fundo demais"):
        importados.importar(manifesto, OPCAO, _arquivo(tmp_path, "f.json", fundo), lg)
    assert not importados.caminho(ID, OPCAO, lg).exists()
    assert opcoes.ler(manifesto, lg)[OPCAO] == ""


def test_o_json_acima_do_teto_se_recusa(lg: Lugares, manifesto: Manifesto, tmp_path: Path) -> None:
    cabe = '{"a": "' + "x" * (importados.TAMANHO_DO_JSON - 20) + '"}'
    assert len(cabe) < importados.TAMANHO_DO_JSON
    importados.importar(manifesto, OPCAO, _arquivo(tmp_path, "cabe.json", cabe), lg)
    passa = '{"a": "' + "x" * importados.TAMANHO_DO_JSON + '"}'
    with pytest.raises(InstalacaoRecusadaError, match="passa de 64 KB"):
        importados.importar(manifesto, OPCAO, _arquivo(tmp_path, "passa.json", passa), lg)


@pytest.fixture
def a07(lg: Lugares, monkeypatch: pytest.MonkeyPatch) -> Any:
    sys.path.insert(0, str(INTERFACE))
    from hefesto_dualsense4unix.interface.pacotes import a07_lancadores

    monkeypatch.setattr(a07_lancadores.VIGIA, "_disparar", lambda: None)
    a07_lancadores.REGISTRO.esquecer()
    a07_lancadores._MEXIDA.limpar()
    yield a07_lancadores
    a07_lancadores.REGISTRO.esquecer()
    a07_lancadores._MEXIDA.limpar()


@pytest.fixture
def ctx() -> Any:
    sys.path.insert(0, str(INTERFACE))
    import pacotes

    return pacotes.Contexto(state={}, mesa=[], conectados=[], estados={})


class _Ponte:
    def __init__(self, escolhido: Path | None) -> None:
        self.escolhido = escolhido
        self.pedidos: list[tuple[str, str]] = []

    def escolher_arquivo(self, titulo: str, padrao: str = "*", **_: Any) -> str | None:
        self.pedidos.append((titulo, padrao))
        return str(self.escolhido) if self.escolhido else None


def _linha(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def test_a_linha_receita_e_importar_e_depois_trocar_e_tirar() -> None:
    sem = exp._linha_da_opcao(exp.OpcaoDaJanela(ID, OPCAO, "Receita", "importar", ""))
    assert _linha(sem) == "Receita Importar"
    com = exp._linha_da_opcao(exp.OpcaoDaJanela(ID, OPCAO, "Receita", "importar", "minha.json"))
    assert _linha(com) == "Receita Trocar Tirar"


def test_o_gesto_importa_o_json_e_diz_a_recusa_na_linha(
        a07: Any, ctx: Any, lg: Lugares, manifesto: Manifesto, tmp_path: Path) -> None:
    ponte = _Ponte(_arquivo(tmp_path, "minha.json", RECEITA))
    resposta = a07.importar_na_modificacao(ctx, {"v": f"{ID}:{OPCAO}"}, ponte)
    assert resposta["recado"] == "Importado: minha.json."
    assert ponte.pedidos == [("Escolha o arquivo JSON para importar", "*.json")]
    assert opcoes.ler(manifesto, lg)[OPCAO] == "minha.json"
    assert 'data-dica="minha.json"' in a07._MEXIDA.html_mod
    torta = _Ponte(_arquivo(tmp_path, "torta.json", TORTA))
    with pytest.raises(RuntimeError, match="erro na linha 3"):
        a07.importar_na_modificacao(ctx, {"v": f"{ID}:{OPCAO}"}, torta)
    assert "erro na linha 3" in next(iter(a07._MEXIDA.recusa_do_importar.values()))
    assert opcoes.ler(manifesto, lg)[OPCAO] == "minha.json"
    a07.tirar_da_modificacao(ctx, {"v": f"{ID}:{OPCAO}"}, ponte)
    assert not importados.caminho(ID, OPCAO, lg).exists()
