# O aplicativo do robô no GitHub

Este passo é de quem administra a organização no GitHub, e se faz uma vez. Sem ele o robô já confere e comenta em
todo pull request; com ele o robô também grava o conserto no pull request de quem veio de fora e faz o pull request
entrar sozinho depois da aprovação. Não custa nada.

## 1. Criar

1. No GitHub, abra a página da organização e clique em **Settings**.
2. No fim do menu da esquerda, clique em **Developer settings** e depois em **GitHub Apps**.
3. Clique em **New GitHub App**.
4. Em **GitHub App name**, escreva `hefesto-conserto`. Se o nome já tiver dono, escolha outro e troque-o também em
   `.github/repositorio.yml`, nas linhas `excecao_do_aplicativo`.
5. Em **Homepage URL**, cole o endereço do repositório.
6. Em **Webhook**, desmarque **Active**.
7. Em **Repository permissions**, mude só duas linhas para **Read and write**: **Contents** e **Pull requests**.
   Deixe **Workflows** em **No access**: o robô nunca muda os fluxos.
8. Em **Where can this GitHub App be installed?**, deixe **Only on this account**.
9. Clique em **Create GitHub App**.

## 2. Guardar a chave

1. Na página do aplicativo, copie o **Client ID**.
2. Mais abaixo, em **Private keys**, clique em **Generate a private key**. O navegador baixa um arquivo `.pem`.
3. Abra o repositório, clique em **Settings**, depois em **Secrets and variables** e em **Actions**.
4. Na aba **Variables**, clique em **New repository variable**: nome `CONSERTO_CLIENT_ID`, valor o Client ID.
5. Na aba **Secrets**, clique em **New repository secret**: nome `CONSERTO_CHAVE`, valor o conteúdo inteiro do `.pem`.
6. Apague o arquivo `.pem` do computador.

## 3. Instalar

1. Volte à página do aplicativo e clique em **Install App**.
2. Escolha a organização, marque **Only select repositories** e escolha só o repositório do Hefesto.
3. Clique em **Install**.

## 4. Conferir

    python3 scripts/github/aplicar.py --repo Hefesto-Team/hefesto-dualsense4unix --ver

A linha `ci: a variável CONSERTO_CLIENT_ID vale …` mostra que o robô achou o aplicativo. O comando só lê.

## Desligar

Apague a variável `CONSERTO_CLIENT_ID`: o robô volta a só comentar. Para tirar de vez, desinstale o aplicativo em
**Settings**, **GitHub Apps** da organização.
