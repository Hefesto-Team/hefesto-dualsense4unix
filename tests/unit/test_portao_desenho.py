import hashlib
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import zipfile
from collections import defaultdict
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
_MOLDE = importlib.util.spec_from_file_location("pacote_de_design", RAIZ / "scripts" / "pacote_de_design.py")
PACOTE = importlib.util.module_from_spec(_MOLDE)
_MOLDE.loader.exec_module(PACOTE)

CSS = ":root {\n  --fundo: #101010;\n  --texto: #eeeeee;\n}\nbody { color: var(--texto); }\n"
LOGO = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 8 8"><rect width="8" height="8" fill="#101010"/></svg>\n'
VARIAVEIS = "variaveis/cores.escuro.json"


class TokensDeMentira:
    __name__ = "tokens_de_mentira"

    @staticmethod
    def exportar(raiz, destino):
        cores = dict(re.findall(r"--([\w-]+):\s*([^;]+);", (raiz / "src/estilo.css").read_text(encoding="utf-8")))
        (destino / "variaveis").mkdir(parents=True, exist_ok=True)
        corpo = {"cor": {nome: {"$type": "color", "$value": valor} for nome, valor in cores.items()}}
        (destino / VARIAVEIS).write_text(json.dumps(corpo, indent=2) + "\n", encoding="utf-8")
        return [{"caminho": VARIAVEIS, "tipo": "variaveis", "origem": "src/estilo.css", "figma": "importar variáveis"}]

    @staticmethod
    def importar(raiz, pacote, aplicar):
        folha = raiz / "src/estilo.css"
        texto = folha.read_text(encoding="utf-8")
        mudancas = []
        for nome, token in json.loads((pacote / VARIAVEIS).read_text(encoding="utf-8"))["cor"].items():
            atual = re.search(rf"--{nome}:\s*([^;]+);", texto).group(1)
            if atual != token["$value"]:
                mudancas.append(f"--{nome}: {atual} -> {token['$value']}")
                texto = re.sub(rf"(--{nome}:\s*)[^;]+;", rf"\g<1>{token['$value']};", texto)
        if aplicar and mudancas:
            folha.write_text(texto, encoding="utf-8")
        return mudancas


class MarcaDeMentira:
    __name__ = "marca_de_mentira"

    @staticmethod
    def exportar(raiz, destino):
        (destino / "marca/logo").mkdir(parents=True, exist_ok=True)
        (destino / "marca/logo/hefesto-logo.svg").write_bytes((raiz / "assets/logo.svg").read_bytes())
        return [{"caminho": "marca/logo/hefesto-logo.svg", "tipo": "logo", "origem": "assets/logo.svg",
                 "figma": "arrastar o SVG"}]

    @staticmethod
    def importar(raiz, pacote, aplicar):
        novo = (pacote / "marca/logo/hefesto-logo.svg").read_bytes()
        if novo == (raiz / "assets/logo.svg").read_bytes():
            return []
        if aplicar:
            (raiz / "assets/logo.svg").write_bytes(novo)
        return ["logo: assets/logo.svg"]


PARTES = [(TokensDeMentira, "variaveis/"), (MarcaDeMentira, "marca/")]


def _arvore(tmp_path):
    raiz = tmp_path / "arvore"
    for pasta in ("src", "assets", "docs/design"):
        (raiz / pasta).mkdir(parents=True)
    (raiz / "pyproject.toml").write_text('[tool.x]\nversion = "0"\n[project]\nversion = "1.2.3"\n', encoding="utf-8")
    (raiz / "docs/design/PARA-QUEM-DESENHA.md").write_text("# Para quem desenha\n", encoding="utf-8")
    (raiz / "src/estilo.css").write_text(CSS, encoding="utf-8")
    (raiz / "assets/logo.svg").write_text(LOGO, encoding="utf-8")
    return raiz


def _retrato(raiz):
    return {p.relative_to(raiz).as_posix(): p.read_bytes() for p in sorted(raiz.rglob("*")) if p.is_file()}


def _exportado(tmp_path):
    raiz = _arvore(tmp_path)
    return raiz, PACOTE.exportar(raiz, tmp_path / "saida", partes=PARTES)


def _abrir(arquivo_zip, pasta):
    with zipfile.ZipFile(arquivo_zip) as aberto:
        aberto.extractall(pasta)
    return pasta / "hefesto-design-1.2.3"


def _fechar(pasta, arquivo_zip, extras=()):
    with zipfile.ZipFile(arquivo_zip, "w") as fechado:
        for arquivo in sorted(p for p in pasta.rglob("*") if p.is_file()):
            fechado.write(arquivo, f"{pasta.name}/{arquivo.relative_to(pasta).as_posix()}")
        for nome, corpo in extras:
            fechado.writestr(nome, corpo)
    return arquivo_zip


def test_o_manifesto_traz_o_sha256_de_cada_arquivo_do_pacote(tmp_path):
    _, arquivo_zip = _exportado(tmp_path)
    assert arquivo_zip.name == "hefesto-design-1.2.3.zip"
    with zipfile.ZipFile(arquivo_zip) as aberto:
        corpos = {nome.removeprefix("hefesto-design-1.2.3/"): aberto.read(nome) for nome in aberto.namelist()}
    manifesto = json.loads(corpos.pop("manifesto.json"))
    assert manifesto["versao"] == "1.2.3"
    itens = {item["caminho"]: item for item in manifesto["itens"]}
    assert set(itens) == set(corpos) == {VARIAVEIS, "marca/logo/hefesto-logo.svg", "LEIA-PRIMEIRO.md", "volta/LEIA.md"}
    for caminho, corpo in corpos.items():
        assert itens[caminho]["sha256"] == hashlib.sha256(corpo).hexdigest(), caminho
        assert set(PACOTE.CHAVES_DO_ITEM) <= set(itens[caminho])
    assert corpos["LEIA-PRIMEIRO.md"] == b"# Para quem desenha\n"


def test_a_ida_e_volta_sem_mudanca_nao_muda_nenhum_byte(tmp_path):
    raiz, arquivo_zip = _exportado(tmp_path)
    antes = _retrato(raiz)
    assert PACOTE.importar(raiz, arquivo_zip, aplicar=True, partes=PARTES) == ([], [])
    assert PACOTE.importar(raiz, _abrir(arquivo_zip, tmp_path / "aberto"), aplicar=True, partes=PARTES) == ([], [])
    assert _retrato(raiz) == antes


def test_a_cor_trocada_no_json_muda_so_aquele_token(tmp_path):
    raiz, arquivo_zip = _exportado(tmp_path)
    pasta = _abrir(arquivo_zip, tmp_path / "aberto")
    variaveis = pasta / VARIAVEIS
    variaveis.write_text(variaveis.read_text(encoding="utf-8").replace("#101010", "#202a3b"), encoding="utf-8")
    devolvido = _fechar(pasta, tmp_path / "devolvido.zip", extras=[("__MACOSX/._x", b"x")])
    antes = _retrato(raiz)
    no_pacote, mudancas = PACOTE.importar(raiz, devolvido, aplicar=True, partes=PARTES)
    assert no_pacote == [f"mudou no pacote: {VARIAVEIS}"]
    assert mudancas == ["--fundo: #101010 -> #202a3b"]
    depois = _retrato(raiz)
    assert {k for k in antes if antes[k] != depois[k]} == {"src/estilo.css"}
    assert depois["src/estilo.css"].decode() == CSS.replace("--fundo: #101010", "--fundo: #202a3b")


@pytest.mark.parametrize("nome", [
    "hefesto-design-1.2.3/../../fora.json",
    "hefesto-design-1.2.3/variaveis/../../../fora.json",
    "/ABS/fora.json",
    "hefesto-design-1.2.3/variaveis\\..\\..\\fora.json",
])
def test_o_caminho_que_sai_do_pacote_e_recusado(tmp_path, nome):
    raiz, arquivo_zip = _exportado(tmp_path)
    pasta = _abrir(arquivo_zip, tmp_path / "aberto")
    devolvido = _fechar(pasta, tmp_path / "devolvido.zip", extras=[(nome.replace("/ABS", str(tmp_path)), b"{}")])
    with pytest.raises(PACOTE.PacoteRecusado, match="fora do pacote"):
        PACOTE.importar(raiz, devolvido, aplicar=True, partes=PARTES)
    assert not list(tmp_path.rglob("fora.json"))


def test_o_atalho_no_pacote_e_recusado(tmp_path):
    raiz, arquivo_zip = _exportado(tmp_path)
    pasta = _abrir(arquivo_zip, tmp_path / "aberto")
    devolvido = _fechar(pasta, tmp_path / "devolvido.zip")
    with zipfile.ZipFile(devolvido, "a") as fechado:
        info = zipfile.ZipInfo("hefesto-design-1.2.3/marca/logo/atalho.svg")
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        fechado.writestr(info, str(raiz / "assets/logo.svg"))
    with pytest.raises(PACOTE.PacoteRecusado, match="atalho"):
        PACOTE.importar(raiz, devolvido, aplicar=True, partes=PARTES)
    (pasta / "marca/logo/atalho.svg").symlink_to(raiz / "assets/logo.svg")
    with pytest.raises(PACOTE.PacoteRecusado, match="atalho"):
        PACOTE.importar(raiz, pasta, aplicar=True, partes=PARTES)


@pytest.mark.parametrize("nome", ["marca/solta.svg", "rodar.sh", "variaveis"])
def test_o_arquivo_fora_do_layout_e_recusado(tmp_path, nome):
    raiz, arquivo_zip = _exportado(tmp_path)
    pasta = _abrir(arquivo_zip, tmp_path / "aberto")
    devolvido = _fechar(pasta, tmp_path / "devolvido.zip", extras=[(f"hefesto-design-1.2.3/{nome}", b"x")])
    antes = _retrato(raiz)
    with pytest.raises(PACOTE.PacoteRecusado, match="fora do layout"):
        PACOTE.importar(raiz, devolvido, aplicar=True, partes=PARTES)
    assert _retrato(raiz) == antes


def test_sem_aplicar_nada_se_escreve(tmp_path, monkeypatch, capsys):
    raiz, arquivo_zip = _exportado(tmp_path)
    pasta = _abrir(arquivo_zip, tmp_path / "aberto")
    variaveis = pasta / VARIAVEIS
    variaveis.write_text(variaveis.read_text(encoding="utf-8").replace("#eeeeee", "#fafafa"), encoding="utf-8")
    (pasta / "marca/logo/hefesto-logo.svg").write_text(LOGO.replace("8", "9"), encoding="utf-8")
    devolvido = _fechar(pasta, tmp_path / "devolvido.zip")
    monkeypatch.setattr(PACOTE, "carregar_partes", lambda sem_telas=False: PARTES)
    antes = _retrato(raiz)
    assert PACOTE._principal(["--raiz", str(raiz), "importar", str(devolvido)]) == 0
    saida = capsys.readouterr().out
    assert "--texto: #eeeeee -> #fafafa" in saida and "logo: assets/logo.svg" in saida and "--aplicar" in saida
    assert _retrato(raiz) == antes
    assert PACOTE._principal(["--raiz", str(raiz), "importar", str(devolvido), "--aplicar"]) == 0
    assert _retrato(raiz) != antes


class RecusaDeMentira:
    __name__ = "recusa_de_mentira"

    @staticmethod
    def importar(raiz, pacote, aplicar):
        return ["recusado · claro · o texto ficaria ilegível"]


class QuebraDeMentira(MarcaDeMentira):
    __name__ = "quebra_de_mentira"

    @staticmethod
    def importar(raiz, pacote, aplicar):
        raise ValueError("JSON ilegível")


def test_a_recusa_de_uma_parte_nao_deixa_nenhuma_outra_escrever(tmp_path, monkeypatch, capsys):
    raiz, arquivo_zip = _exportado(tmp_path)
    pasta = _abrir(arquivo_zip, tmp_path / "aberto")
    (pasta / "marca/logo/hefesto-logo.svg").write_text(LOGO.replace("8", "9"), encoding="utf-8")
    devolvido = _fechar(pasta, tmp_path / "devolvido.zip")
    antes = _retrato(raiz)
    for partes in ([(MarcaDeMentira, "marca/"), (RecusaDeMentira, "variaveis/")],
                   [(MarcaDeMentira, "marca/"), (QuebraDeMentira, "variaveis/")]):
        with pytest.raises(PACOTE.PacoteRecusado):
            PACOTE.importar(raiz, devolvido, aplicar=True, partes=partes)
        monkeypatch.setattr(PACOTE, "carregar_partes", lambda sem_telas=False, p=partes: p)
        assert PACOTE._principal(["--raiz", str(raiz), "importar", str(devolvido), "--aplicar"]) == 2
        assert "recusado" in capsys.readouterr().err
    assert _retrato(raiz) == antes


def test_o_pacote_nao_nasce_dentro_da_arvore(tmp_path):
    raiz = _arvore(tmp_path)
    with pytest.raises(PACOTE.PacoteRecusado, match="fora da árvore"):
        PACOTE.exportar(raiz, raiz / "saida", partes=PARTES)
    assert not (raiz / "saida").exists()


def test_o_item_que_a_parte_poe_fora_do_layout_e_recusado(tmp_path):
    raiz = _arvore(tmp_path)

    class Torta(MarcaDeMentira):
        @staticmethod
        def exportar(raiz, destino):
            (destino / "marca").mkdir(parents=True, exist_ok=True)
            (destino / "marca/logo.svg").write_text(LOGO, encoding="utf-8")
            return [{"caminho": "marca/logo.svg", "tipo": "logo", "origem": "assets/logo.svg", "figma": "x"}]

    with pytest.raises(PACOTE.PacoteRecusado, match="fora do layout"):
        PACOTE.exportar(raiz, tmp_path / "saida", partes=[(Torta, "marca/")])


def _primeira_cor(no):
    if isinstance(no, dict):
        if no.get("$type") == "color" and "$value" in no:
            return no
        for filho in no.values():
            achada = _primeira_cor(filho)
            if achada is not None:
                return achada
    return None


def _trocar_a_cor(token):
    if isinstance(token["$value"], dict):
        token["$value"] = {**token["$value"], "hex": "#123457", "components": [0.0706, 0.2039, 0.3412]}
    else:
        token["$value"] = "#123457" if token["$value"].lower() != "#123457" else "#654321"


def test_as_partes_da_arvore_vao_e_voltam_sem_mudar_nada(tmp_path):
    partes = PACOTE.carregar_partes(sem_telas=True)
    for modulo, _ in partes:
        assert callable(modulo.exportar) and callable(modulo.importar), modulo.__name__
    arquivo_zip = PACOTE.exportar(RAIZ, tmp_path / "saida", partes=partes)
    assert PACOTE.importar(RAIZ, arquivo_zip, aplicar=False, partes=partes) == ([], [])
    pasta = tmp_path / "saida" / arquivo_zip.stem
    for arquivo in sorted((pasta / "variaveis").rglob("*.json")):
        corpo = json.loads(arquivo.read_text(encoding="utf-8"))
        token = _primeira_cor(corpo)
        if token is not None:
            _trocar_a_cor(token)
            arquivo.write_text(json.dumps(corpo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            break
    else:
        pytest.fail("nenhuma variável de cor no pacote")
    no_pacote, mudancas = PACOTE.importar(RAIZ, pasta, aplicar=False, partes=partes)
    assert no_pacote == [f"mudou no pacote: {arquivo.relative_to(pasta).as_posix()}"]
    assert len(mudancas) == 1, mudancas


@pytest.mark.skipif(shutil.which("rsvg-convert") is None, reason="sem rsvg-convert")
def test_o_gerador_de_icones_nao_deixa_nada_na_pasta_temporaria(tmp_path):
    pasta = tmp_path / "tmp"
    pasta.mkdir()
    subprocess.run(
        ["bash", str(RAIZ / "scripts" / "gerar_icones.sh"), "--check"],
        env={**os.environ, "TMPDIR": str(pasta)},
        capture_output=True,
        timeout=120,
    )
    assert sorted(p.name for p in pasta.iterdir()) == []


def _svgs_versionados() -> list[Path]:
    nomes = subprocess.run(
        ["git", "ls-files", "*.svg"], cwd=RAIZ, capture_output=True, text=True, check=True
    ).stdout.split()
    return [RAIZ / nome for nome in nomes if (RAIZ / nome).is_file()]


def _repetidos(resumo) -> list[list[str]]:
    grupos = defaultdict(list)
    for arquivo in _svgs_versionados():
        grupos[hashlib.md5(resumo(arquivo)).hexdigest()].append(arquivo.relative_to(RAIZ).as_posix())
    return [grupo for grupo in grupos.values() if len(grupo) > 1]


def test_nenhum_svg_versionado_tem_copia():
    copias = _repetidos(lambda arquivo: arquivo.read_bytes())
    assert not copias, f"desenho repetido: {copias}"


def test_nenhum_svg_versionado_e_copia_com_outra_cor():
    copias = _repetidos(
        lambda arquivo: re.sub(r"#[0-9a-fA-F]{3,8}\b", "#cor", arquivo.read_text(encoding="utf-8")).encode())
    assert not copias, f"desenho repetido com outra cor: {copias}"


def test_todo_job_do_ci_que_roda_a_suite_tem_o_rsvg_convert_que_o_desenho_chama() -> None:
    import yaml

    jobs = yaml.safe_load((RAIZ / ".github/workflows/ci.yml").read_text(encoding="utf-8"))["jobs"]
    sem = [
        nome for nome, job in jobs.items()
        if any("rodar-a-suite.sh" in str(p.get("run", "")) for p in job.get("steps", []))
        and not any("librsvg2-bin" in str(p.get("run", "")) for p in job.get("steps", []))
    ]
    assert sem == [], f"o scripts/design_marca.py chama o rsvg-convert, do librsvg2-bin: {sem}"
