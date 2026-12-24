# Recortes do BlueZ 5.88 para a revisão 7 do backport

Pedaços de arquivos do BlueZ 5.88, tirados em 13/12/2026. O corte é a única mudança: onde faltam linhas há o comentário
`[recorte do teste: linhas do fonte omitidas aqui]`, e todas as outras são do original. Os testes aplicam neles a
série da revisão 7 de `assets/bluez-backport/patches/`.

- Origem: <https://www.kernel.org/pub/linux/bluetooth/bluez-5.88.tar.xz>
- SHA-256 do pacote: `6952c39eb5f8b0ee712cc50ab3bcff03be17c410dd97ca640f4849d9a1653ba3`

A licença e o copyright de cada um são os do arquivo inteiro, lidos no pacote acima. Os textos estão em
`LICENSES/GPL-2.0.txt` e `LICENSES/LGPL-2.1.txt`, na raiz do repositório.

| arquivo | licença | copyright |
| --- | --- | --- |
| `profiles/audio/avdtp.c` | GPL-2.0-or-later | Copyright (C) 2006-2010 Nokia Corporation; Copyright (C) 2004-2010 Marcel Holtmann |
| `src/advertising.c` | GPL-2.0-or-later | Copyright (C) 2015 Google Inc. <!-- ref-externa: arquivo do BlueZ --> |
| `src/shared/att.c` | LGPL-2.1-or-later | Copyright (C) 2014 Google Inc. <!-- ref-externa: arquivo do BlueZ --> |
| `src/shared/gatt-client.c` | LGPL-2.1-or-later | Copyright (C) 2014 Google Inc. <!-- ref-externa: arquivo do BlueZ --> |
| `src/shared/gatt-db.c` | LGPL-2.1-or-later | Copyright (C) 2014 Intel Corporation. All rights reserved. <!-- ref-externa: arquivo do BlueZ --> |
| `src/shared/gatt-helpers.c` | LGPL-2.1-or-later | Copyright (C) 2014 Google Inc. <!-- ref-externa: arquivo do BlueZ --> |
| `src/shared/gatt-helpers.h` | LGPL-2.1-or-later | Copyright (C) 2014 Google Inc. <!-- ref-externa: arquivo do BlueZ --> |
| `src/shared/gatt-server.c` | LGPL-2.1-or-later | Copyright (C) 2014 Google Inc.; Copyright 2023 NXP <!-- ref-externa: arquivo do BlueZ --> |
| `src/shared/hog.c` | LGPL-2.1-or-later | Copyright (C) 2014 Intel Corporation.; Copyright (C) 2012 Marcel Holtmann; Copyright (C) 2012 Nordic Semiconductor Inc.; Copyright (C) 2012 Instituto Nokia de Tecnologia - INdT <!-- ref-externa: arquivo do BlueZ --> |
| `src/shared/micp.c` | LGPL-2.1-or-later | Copyright (C) 2023 NXP Semiconductors. All rights reserved. <!-- ref-externa: arquivo do BlueZ --> |
| `src/shared/timeout-mainloop.c` | LGPL-2.1-or-later | Copyright (C) 2014 Intel Corporation. All rights reserved. <!-- ref-externa: arquivo do BlueZ --> |
| `unit/test-gatt.c` | GPL-2.0-or-later | Copyright (C) 2014 Intel Corporation. All rights reserved. |
| `unit/test-mainloop.c` | LGPL-2.1-or-later | Copyright (C) 2026 Pauli Virtanen |

Não edite os arquivos: o valor deles é terem as linhas de verdade.
