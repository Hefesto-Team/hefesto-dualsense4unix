[Português](ROTEIRO.md) · [English](ROTEIRO.en.md) · [Español](ROTEIRO.es.md) <!-- original: .github/ROTEIRO.md 97bf790302 -->

# Para quien programa con un asistente

Este archivo vale para cualquier asistente de código y para quien lo usa. No hace falta asistente, cuenta de pago ni
clave para contribuir: todo lo que el proyecto revisa se ejecuta gratis en tu máquina.

## El comando

    bash scripts/dev_bootstrap.sh --with-tray   # una vez: la .venv y los hooks de git
    python3 scripts/conferir.py                 # siempre: revisa lo que cambió, arregla lo que sabe y muestra el resto

El comando lee `docs/data/conferencia.csv`, la misma lista que usan los hooks y GitHub. Ejecútalo antes de pedir la
revisión y resuelve lo que salga como `FALTA`; un aviso no impide la entrada. Con `--conteiner`, se ejecuta en un Ubuntu limpio.

## Lo que vale aquí

- Las diez reglas están en [REGRAS.md](../docs/REGRAS.md); las decisiones que sigue el código, en [ADR.md](../docs/ADR.md).
- Dónde está cada cosa: [CONTRIBUTING.es.md](CONTRIBUTING.es.md#dónde-está-cada-cosa).
- Portugués de Brasil, con sus acentos, en código, texto y commits; `tipo(escopo): o que muda` (tipo, ámbito, qué cambia).
- Código sin comentarios ni docstrings: el hook del commit los quita solo.
- La prueba demuestra un comportamiento y falla cuando se arranca la corrección.
- Nunca la dirección de un mando de verdad, un número de serie, el nombre de una persona, un correo ni una ruta de tu máquina.
- La pantalla solo cambia con el diseño aprobado por quien mantiene el proyecto.
- El commit y el pull request no llevan firma ni marca del asistente.

## Lo que el asistente no hace

- No ejecuta `install.sh`, `uninstall.sh` ni ningún comando con `sudo`.
- No se salta hooks (`--no-verify`) ni cambia los flujos de `.github/workflows/` para pasar.
- No afloja una prueba ni un control para llegar al verde: si el control está mal, dilo en el pull request.
