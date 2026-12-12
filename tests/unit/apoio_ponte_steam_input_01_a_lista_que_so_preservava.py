from __future__ import annotations



from hefesto_dualsense4unix.integrations import steam_input_ponte as ponte


def _vdf(
    *,
    canonica: dict[str, str] | None = None,
    viva: dict[str, str | None] | None = None,
    ps_support: str | None = "0",
) -> str:
    linhas = ['"UserLocalConfigStore"', "{"]
    linhas += ['\t"Software"', "\t{", '\t\t"Valve"', "\t\t{", '\t\t\t"Steam"', "\t\t\t{"]
    linhas += ['\t\t\t\t"apps"', "\t\t\t\t{"]
    for appid, opcoes in (canonica or {}).items():
        linhas += [f'\t\t\t\t\t"{appid}"', "\t\t\t\t\t{",
                   f'\t\t\t\t\t\t"LaunchOptions"\t\t"{opcoes}"', "\t\t\t\t\t}"]
    linhas += ["\t\t\t\t}", "\t\t\t}", "\t\t}", "\t}"]
    linhas += ['\t"apps"', "\t{"]
    for appid, valor in (viva or {}).items():
        linhas += [f'\t\t"{appid}"', "\t\t{"]
        if valor is not None:
            linhas.append(f'\t\t\t"UseSteamControllerConfig"\t\t"{valor}"')
        linhas.append('\t\t\t"SteamControllerRumble"\t\t"-1"')
        linhas.append("\t\t}")
    linhas += ["\t}"]
    if ps_support is not None:
        linhas.append(f'\t"SteamController_PSSupport"\t\t"{ps_support}"')
    linhas += ["}", ""]
    return "\n".join(linhas)


def _valor(texto: str, appid: str) -> str | None:
    viva = ponte.arvore_viva(ponte.ler_arvores(texto))
    if viva is None:
        return None
    achado = viva.chaves.get(appid)
    return achado[0] if achado is not None else None


