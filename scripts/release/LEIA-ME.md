# Como uma release sai

Tudo daqui roda com o `python3` do sistema (só a biblioteca padrão) e segue o mesmo contrato: rodar de novo não
muda nada, `--conferir` diz o que mudaria e sai 1 se mudaria, e a primeira linha da saída é o resumo.

## O caminho, da versão à tag

```bash
python3 scripts/release/versao.py seguinte           # a próxima versão, pelo tipo dos commits desde a última tag
python3 scripts/release/changelog.py montar 0.9.5    # a seção do CHANGELOG, do que estava escrito e do que foi fechado
python3 scripts/release/versao.py gravar 0.9.5       # a mesma versão em todos os alvos (e a release do AppStream)
git add <os arquivos que o gravar listou> && git commit -m "chore(release): 0.9.5"
git tag v0.9.5 && git push origin v0.9.5             # a tag dispara o .github/workflows/release.yml
```

Antes da tag, prove o clone limpo (`git clone . /tmp/limpo && bash /tmp/limpo/scripts/dev_bootstrap.sh --with-tray`) e
espere o `ci.yml` verde no mesmo commit (`gh workflow run ci.yml --ref dev`): uma versão com tag não se corrige, só se
faz a seguinte. O que o `ci.yml` roda e o que já dá para rodar em casa, antes de enviar:

| no GitHub | em casa |
| --- | --- |
| os conferidores e a suíte com o GTK do sistema | `python3 scripts/conferir.py --tudo --estrito` |
| a suíte em cada versão de Python | `python3 scripts/conferir.py --matriz` |
| a preparação num Ubuntu limpo | `python3 scripts/conferir.py --conteiner` |
| os pacotes e a instalação nas outras distribuições | só no GitHub |

Com uma versão em `não rodou`, a matriz não está conferida: instale o Python que ela pede e rode de novo.

A série (`0.9.5`, ou `4` para seguir do `v4.0.0`) é a linha `release.serie` de `.github/repositorio.yml`: `feat` e `fix`
sobem o mesmo número, o primeiro depois da série (0.9.5 -> 0.9.5.1 -> 0.9.5.2). Nenhum número
é escolhido à mão, e `docs`, `test` e `chore` sozinhos não lançam nada.

Antes do `montar`, quem fecha a versão escreve o resumo: de três a cinco linhas sob `## [Unreleased]`, antes do
primeiro `###`. Sem ele a montagem recusa (saída 1). O resumo abre a seção e a nota da release.

O que entra na seção do CHANGELOG, sem repetir linha, agrupado pela `area` de cada sprint (os títulos são os de
`.github/release.yml`; sem área, «Outras mudanças»):

1. o que estiver escrito à mão em `## [Unreleased]` (a seção passa a ficar vazia);
2. o bloco `publico` de cada sprint fechada desde a última tag (o formato está em `publico.py`);
3. o título dos PRs que entraram desde a última tag.

## O que o `release.yml` faz com a tag

1. `guarda-ci`: espera até o fim o CI da própria tag (`ci.yml`), que é quem roda os portões e a suíte.
   `build`: a tag tem de dizer a versão do pacote (`versao.py conferir-tag`), e o pacote se monta.
2. `appimage`, `deb`, `flatpak`: cada artefato, e o smoke de instalação do `.deb`.
3. `integridade`: o `FONTES-DE-TERCEIROS.txt`, juntado das listas de cada pacote, o `SHA256SUMS` de todo arquivo e o atestado de procedência de cada um.
4. `github-release` (ambiente `release`, com a aprovação de quem mantém): a release nasce como **rascunho**, recebe os
   arquivos e só então é publicada (`publicar.py`). O GitHub não trava a versão publicada (`releases_imutaveis`, no
   `.github/repositorio.yml`): não apague nem recrie uma versão; a correção é a versão seguinte.
5. `pypi` (ambiente `pypi`, só com a variável `PYPI_PUBLISH` igual a `true`).
6. `pacotes`: os arquivos do `PKGBUILD`, do `.spec`, do `control` e do Nix na versão da tag, com o hash do tarball da tag,
   num artefato; com a variável `PACOTES_REPOS` (`DONO/NOME[:distro]`, separados por vírgula) e o segredo
   `PACOTES_TOKEN`, também abre o PR de atualização em cada repositório de pacote.

## Conferir o que se baixou

```bash
sha256sum -c SHA256SUMS --ignore-missing
gh attestation verify NOME-DO-ARQUIVO --repo Hefesto-Team/hefesto-dualsense4unix
```

## O que é de quem mantém, uma vez cada

- **A série da versão**: a linha `release.serie`. A que está lá vale até quem mantém trocar.
- **O publicador de confiança do PyPI** (a publicação usa OIDC, sem segredo): em
  <https://pypi.org/manage/account/publishing/> registrar o dono `Hefesto-Team`, o repositório
  `hefesto-dualsense4unix`, o fluxo `release.yml` e o ambiente `pypi`; depois criar a variável de repositório
  `PYPI_PUBLISH` com o valor `true`. Enquanto a variável não existir, `scripts/github/aplicar.py --conferir` avisa no
  detalhe («aviso: release: o publicador de confiança do PyPI não está registrado…»).
- **O AUR e o Flathub** são contas de quem mantém: o artefato `pacotes-<versão>` traz os arquivos prontos, e a primeira
  publicação lá é à mão. Depois da primeira, um repositório de pacote hospedado no GitHub entra em `PACOTES_REPOS`.
