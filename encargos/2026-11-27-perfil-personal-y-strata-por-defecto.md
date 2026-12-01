---
id: encargo:strata/2026-11-27-perfil-personal-y-strata-por-defecto
titulo: Hermes personal de fábrica y Strata con un modelo elegido cambiable
estado: entregado
creado: 2026-11-27
repositorio: celulas/strata
abre: false
ejecutor: claude
modelo: claude-opus-5-5
coordinador: claude-opus-5-5
hilo: hermes-en-ariz
turno: nadie
turno_desde: 2026-12-01
revision: revisado
esfuerzo: alto
estimacion_tokens:
  entrada:
    operador: claude
    modelo: claude-opus-5-5
    esfuerzo: alto
    lineas: 200
    plan: max
  n: 0
  estado: sin-base-suficiente
  tokens:
    n: 0
    mediana: null
    p90: null
  puntos_ventana:
    n: 0
    mediana: null
    p90: null
  casos: []
  excluidos: 2
  criterio: mismo operador/modelo/esfuerzo/plan; líneas entre 0.5 y 2 veces el pronóstico; p90 rango más próximo
  limitacion: menos de cinco casos similares
lineas_estimadas: 200
aprobaciones_anteriores:
- por: hiram
  via: sesion
  en: '2026-11-27T22:40:05+00:00'
  escalon: 2
  techo_usd: 0.0
  caduca_en: '2026-12-04T22:40:05+00:00'
  huella: sha256:4a31e42126cb10fb16be137fc5ff6aaadd9c019a4ca7c3453cdb92e4c55b0f54
  ordenes: ba92c9210dfb c95cdb2629e5 f737e7b6b847
  sesion: claude-2026-11-27-c614cc85
  head: b2ec64956fdca9f7968363e2dbd2ecbd132ec17e
  huella_recibo: sha256:58ab6437ddac09d951d49d7577b7c0af711cfc4346a67bb6b3e4b196c19263d8
- por: hiram
  via: sesion
  en: '2026-11-28T00:52:07+00:00'
  escalon: 2
  techo_usd: 0.0
  caduca_en: '2026-12-05T00:52:07+00:00'
  huella: sha256:2857e12b45a4c4339c300d94df73701d6e572a86da6ea77844bde2d0b6b1ee9b
  ordenes: 46646f347b5a ba92c9210dfb c95cdb2629e5 f737e7b6b847
  sesion: codex-2026-11-27-fbfefa93
  head: b2ec64956fdca9f7968363e2dbd2ecbd132ec17e
  conserva_base:
    razon: Hiram eligió ampliar la ficha para ajustar el compresor total del perfil personal en el prompt nativo de la sesión
    head: b2ec64956fdca9f7968363e2dbd2ecbd132ec17e
    de_sello: '2026-11-27T22:40:05+00:00'
    sustituye: '2026-11-27T22:40:05+00:00'
    head_actual: f2a457c57bebdc269889d43e2895a1f596c420ca
  huella_recibo: sha256:43f8a12d5aebe717948cb2bf25d78343c31da4e8c676ff62f2150365b3b52464
- por: hiram
  via: sesion
  en: '2026-11-28T08:30:16+00:00'
  escalon: 2
  techo_usd: 0.0
  caduca_en: '2026-12-05T08:30:16+00:00'
  huella: sha256:fa5757d70cdd4cd3c85c2f46a3ac8c83442bfd51e717c04fcff77a75092f7fc7
  ordenes: 46646f347b5a ba92c9210dfb c95cdb2629e5 f737e7b6b847
  sesion: claude-2026-11-27-d4a6f46a
  head: d6143d520a3fa568008e4a59c0548a688550d452
  huella_recibo: sha256:17cea7809ad0491185ecd71170c67149371e0706c1e65ea2a1f8dceae316ed02
- por: hiram
  via: sesion
  en: '2026-11-28T09:53:21+00:00'
  escalon: 2
  techo_usd: 0.0
  caduca_en: '2026-12-05T09:53:21+00:00'
  huella: sha256:5e3b9493d3210a5094862c491ac383d58218c9e0840bf5b78a1b11fbf975cf99
  ordenes: 46646f347b5a ba92c9210dfb c95cdb2629e5 f737e7b6b847
  sesion: claude-2026-11-27-d4a6f46a
  head: dbbb4e4867e50d65474f20df35f163064ec85b13
  resello:
    razon: 'Hiram, 2026-11-28 03:52 (h-20261128-edf5e180): el tope de salida lo cumple Hermes; Strata da 32k por defecto y acepta lo que le pidan'
    sustituye: '2026-11-28T08:30:16+00:00'
    techo_anterior_usd: 0.0
  huella_recibo: sha256:891ac76532c6084016451ae02c837de541924ec0d7ab37d2c510dd43d100012e
tokens_reales:
  fuente: datos/uso/operadores.jsonl
  por_operador:
    claude:
      procesados: 84504996
      nuevos: 1473471
      relectura: 83031525
      sesiones:
      - claude:63ba0b03-2cde-441a-9605-b56012ba6ed5
      sin_desglose: []
      puntos_ventana: null
  procesados: 84504996
  sesiones:
  - claude:63ba0b03-2cde-441a-9605-b56012ba6ed5
  sin_atribuir: []
  sin_medida:
  - local_42c1e763-4603-4cbe-a60a-f29df5f64dc5
  atribucion: sesiones enlazadas y descendientes con padre acreditado; otras sesiones no se atribuyen
relevos:
- de: codex
  modelo_de: gpt-6.2-sol
  a: claude
  modelo_a: claude-opus-5-5
  por: claude
  en: '2026-11-28T08:19:53+00:00'
  razon: 'Hiram, 2026-11-28 01:29 (h-20261128-438c8d88): Codex sólo revisa esta semana; las correcciones las hace Claude con un subagente y Codex revisa.'
aprobacion:
  por: hiram
  via: sesion
  en: '2026-12-01T21:10:26+00:00'
  escalon: 2
  techo_usd: 0.0
  caduca_en: '2026-12-08T21:10:26+00:00'
  huella: sha256:6de562f8ad2ff85014253d67fee7da0fac7b45355f5f7829ed2c6931c55d7ccc
  ordenes: 46646f347b5a ba92c9210dfb c95cdb2629e5 f737e7b6b847
  sesion: claude-2026-11-30-f5f64dc5
  head: dbbb4e4867e50d65474f20df35f163064ec85b13
  conserva_base:
    razon: 'Hiram, 2026-12-01 15:10, en la sesión principal: el objetivo y el criterio dicen IQ3_S, el elegido vigente desde el 2026-11-29 (h-20261129-52861b5e), en vez de Q2_0; sin órdenes nuevas ni techo'
    head: dbbb4e4867e50d65474f20df35f163064ec85b13
    de_sello: '2026-11-28T09:53:21+00:00'
    sustituye: '2026-11-28T09:53:21+00:00'
    head_actual: 78fe07ddb995c059c3ace1ea5c579a02c5f77fd2
    entrega_apartada:
      en: '2026-11-28T09:53:28+00:00'
      head: 2eea1de094bce40856562908e43b89a8899022c2
  huella_recibo: sha256:f09ddcaaa4a5b8d2e8f966778af41873b598462feb864a9adbaacd01566f9f33
entregas_anteriores:
- entrega:
    en: '2026-11-28T09:53:28+00:00'
    por: claude
    sesion: claude-2026-11-27-d4a6f46a
    sesion_harness: local_2c8ef387-caba-4d24-b411-6b54d4a6f46a
    repositorios:
      ariz-core:
        head: 1d7f75ff1311f28a7b3c48224bc14170e6dbd8ed
        modificado: false
        declarado: true
      ariz-intelligence:
        head: 42f5c2195f164562bb82a39e44b67eca88d75272
        modificado: true
      celulas/strata:
        head: 2eea1de094bce40856562908e43b89a8899022c2
        modificado: true
        declarado: true
    fuera_de_alcance:
    - '(no se pudo calcular): la historia entregada no desciende del HEAD sellado'
  evidencia_verificacion:
  - comando: python3 -m pytest -q integrations/ariz/test_strata_sh.py
    codigo: 0
  - comando: bash integrations/ariz/strata.sh elegido
    codigo: 0
  - comando: python3 -B -m pytest -q integrations/ariz/test_hermes_compactacion.py
    codigo: 0
  - comando: python3 -B -m unittest discover -s "$ARIZ_RAIZ/ariz-core/tests" -p test_hermes.py
    codigo: 0
  turno: hiram
  apartada_en: '2026-12-01T21:10:26+00:00'
  razon: 'Hiram, 2026-12-01 15:10, en la sesión principal: el objetivo y el criterio dicen IQ3_S, el elegido vigente desde el 2026-11-29 (h-20261129-52861b5e), en vez de Q2_0; sin órdenes nuevas ni techo'
evidencia_verificacion:
- comando: python3 -m pytest -q integrations/ariz/test_strata_sh.py
  codigo: 0
- comando: bash integrations/ariz/strata.sh elegido
  codigo: 0
- comando: python3 -B -m pytest -q integrations/ariz/test_hermes_compactacion.py
  codigo: 0
- comando: python3 -B -m unittest discover -s "$ARIZ_RAIZ/ariz-core/tests" -p test_hermes.py
  codigo: 0
entrega: &id001
  en: '2026-12-01T21:11:28+00:00'
  por: claude
  sesion: claude-2026-11-30-f5f64dc5
  sesion_harness: local_42c1e763-4603-4cbe-a60a-f29df5f64dc5
  repositorios:
    ariz-core:
      head: cc9c43fc14a4d426649cdaf3555bffeb6a83093a
      modificado: false
      declarado: true
    ariz-intelligence:
      head: 501ca01a0e18cec7ed31281dadd03dcda10a7d20
      modificado: true
    celulas/strata:
      head: 8722cf4ac06762566fd5d1f00b6ab0a949bcb304
      modificado: true
      declarado: true
cierre:
  en: '2026-12-01T21:36:33+00:00'
  por: codex
  sesion: codex-2026-12-01-75ea2363
  sesion_harness: 01a23382-cdd7-7481-a3b2-e61d75ea2363
  repositorios:
    celulas/strata:
      head: 90927f615bacd91730329316e074bb2455c252f0
      modificado: false
  modelo: gpt-6.2-sol
  entrega_revisada: *id001
evidencia_revision:
- comando: python3 -m pytest -q integrations/ariz/test_strata_sh.py
  codigo: 0
- comando: bash integrations/ariz/strata.sh elegido
  codigo: 0
- comando: python3 -B -m pytest -q integrations/ariz/test_hermes_compactacion.py
  codigo: 0
- comando: python3 -B -m unittest discover -s "$ARIZ_RAIZ/ariz-core/tests" -p test_hermes.py
  codigo: 0
---

# Hermes personal de fábrica y Strata con un modelo elegido cambiable

## Objetivo

Que el perfil por defecto de Hermes en la PC, la entrada local de Hiram a su máquina, corra con contexto de 256Ki,
compacte a 224Ki con objetivo de 64Ki y salida de 32Ki, y sin más restricciones que las que Hermes trae de fábrica; y
que Strata cargue siempre su modelo con esa configuración, con un único «modelo elegido» declarado en un solo sitio y
cambiable con una orden que pueda usar cualquier cliente, el propio Hermes incluido. Hoy el elegido es Qwen3.8 Flash
Next IQ3_S (Hiram, 2026-11-29, h-20261129-52861b5e; al sellar el 2026-11-27 era Q2_0).

## Alcance

- **Strata** (`integrations/ariz/strata.sh` y su prueba `integrations/ariz/test_strata_sh.py`):
  - un fichero declarado, `integrations/ariz/elegido.yaml`, con la variante y la carpeta de pesos del modelo elegido;
    `strata.sh` lo lee en lugar de llevar `Q2_0` y la carpeta como valores por defecto (`STRATA_MODEL` y `MODELO_DIR`
    siguen sirviendo para una prueba puntual, sin cambiar el elegido);
  - la carga por defecto pide contexto 262,144 y salida por defecto 32,768 (el tope lo cumple Hermes, su cliente;
    Strata acepta lo que le pidan: Hiram, 2026-11-28, h-20261128-edf5e180), y `strata.sh` lo comprueba al despertar con
    el `n_ctx` que ya lee;
  - `strata.sh elegir <variante>` comprueba que la carpeta casa con la variante (la comprobación de pesos y pack que
    ya existe), escribe `elegido.yaml` y, si el servicio está en reposo, lo recarga; si está ocupado, deja el cambio
    para la siguiente carga y lo dice. `strata.sh elegido` imprime el actual.
- **Núcleo**: `ariz-core/scripts/hermes.py` toma el modelo de Strata de `elegido.yaml` en lugar de su constante, y
  `ariz-core/systemd/ariz-strata.service` no necesita cambios salvo que la lectura lo pida.
- **El perfil por defecto de Hermes** (`/home/hiram/.hermes/config.yaml`, de Hiram, fuera de `/home/hiram/Ariz`; lo
  pidió él en sesión):
  - antes de tocarlo, una copia al lado, `config.yaml.2026-11-27.antes`;
  - modelo: el elegido de Strata por `127.0.0.1:8081`, sin proveedor de pago de respaldo;
  - contexto 262,144; compactación al 87.5 % (229,376) con un objetivo tras compactar de 65,536 tokens, expresado
    como lo pida la versión instalada de Hermes (comprobar en su documentación o código qué mide `target_ratio`);
    salida máxima 32,768;
  - aprobaciones, memoria, curador y skills con los valores de fábrica de la versión instalada (leídos de su
    configuración por defecto, no supuestos), en lugar de los fijados a mano hoy;
  - nada de esto toca el perfil `ariz`, que regenera la puerta en cada corrida.
- Docs de la célula (`docs/` y `integrations/ariz/README.md`): el elegido, cómo se cambia y la configuración de carga.

- **Compactación total** (ampliación aprobada en sesión): un motor de contexto del perfil personal, declarado en
  `integrations/ariz/hermes-compactacion/__init__.py` y comprobado en `integrations/ariz/test_hermes_compactacion.py`.
  Se instala en `/home/hiram/.hermes/plugins/ariz-compactacion` y se activa sólo en el perfil por defecto. Reutiliza
  la compactación de Hermes y calcula el presupuesto de la cola descontando el contexto fijo, el encabezado y el
  resumen. El objetivo es 65,536 tokens retenidos estimados. Una entrada protegida indivisible puede rebasarlo.
  La PC conserva el código instalado de Hermes y el perfil `ariz` usa el motor que traía.

## Exclusiones

- No se descarga ni se borra ningún modelo; `elegir` sólo acepta una variante cuya carpeta ya existe entera.
- No se toca la jaula ni la combinación de las tareas de Hermes Ariz (ficha `ariz-intelligence/encargos/2026-11-27-hermes-catalogo-de-tareas.md`).
- No se abren memorias, sesiones ni historiales del perfil personal: sólo su `config.yaml`.
- La laptop no entra: sólo la PC.

## Decisiones ya tomadas

- Contexto 256Ki, compactar a 224Ki con objetivo 64Ki, salida 32Ki; skills y restricciones de fábrica; con Strata, el
  modelo carga con esta configuración y el elegido es cambiable desde cualquier cliente (Hiram en sesión, hecho
  h-20261127-5daab8fe). Las cifras con «Ki» son binarias.
- El perfil por defecto lee la sección de los operadores sólo con modelo local (garantía).

## Fuentes canónicas

- `integrations/ariz/strata.sh`
- `integrations/ariz/test_strata_sh.py`
- `integrations/ariz/README.md`

## Criterio de aceptación

- `strata.sh elegido` imprime `IQ3_S` y su carpeta (el de fábrica desde el 2026-11-29; al sellar, `Q2_0`); `strata.sh elegir` con una variante cuya carpeta no casa sale con
  error sin escribir nada.
- Al despertar, `strata.sh` informa `n_ctx` 262,144.
- `hermes.py` toma el modelo de Strata del fichero declarado (prueba con un `elegido.yaml` de prueba).
- `/home/hiram/.hermes/config.yaml` tiene los valores pedidos, su copia `.antes` existe, no declara ningún proveedor
  de pago y sus aprobaciones, memoria, curador y skills coinciden con los de fábrica (el resumen dice de dónde se
  leyeron).
- Las pruebas de `strata.sh` y `tests.test_hermes` del núcleo pasan.
- Con un diálogo sintético largo, el motor personal conserva el resumen, el encabezado y las peticiones recientes
  dentro del objetivo estimado de 65,536 tokens. Una petición indivisible se conserva y el motor informa el exceso.
  La carga del plugin y el disparo a 229,376 se prueban con un perfil temporal.

## Verificación

```bash
python3 -m pytest -q integrations/ariz/test_strata_sh.py
bash integrations/ariz/strata.sh elegido
python3 -B -m pytest -q integrations/ariz/test_hermes_compactacion.py
python3 -B -m unittest discover -s "$ARIZ_RAIZ/ariz-core/tests" -p test_hermes.py
```

## Resumen ejecutivo

Base de Strata `b2ec64956` y del núcleo `2a7a227b`. En la base pasaban 13 pruebas del lanzador y 28 de Hermes. `elegido` todavía salía con código 2. Se estimaron dos tramos de 180–280 líneas.

| Tramo | Commit | Líneas | Verificación |
| --- | --- | --- | --- |
| Elección y carga local de Strata | `0383eac57` | +283 / −49 | 15 pruebas. Selección inválida rechazada sin cambiar el hash de `elegido.yaml`. El servicio real informa `n_ctx 262144` y salida por defecto `32768`. |
| Selección desde Hermes Ariz | `26b031e1` | +32 / −32 | 28 pruebas. Una corrida de prueba usa la variante de otro `elegido.yaml`. |
| Compactación del contexto total | `a252b9478` | +191 | 2 pruebas. En el diálogo sintético de 235,405 tokens quedaron 64,074 estimados con el nuevo motor y 91,234 con el de fábrica. Una petición indivisible se conservó y se informó el exceso. |

El perfil por defecto carga `ariz-compactacion` con disparo a 229,376 y objetivo de 65,536 tokens totales estimados. El tope de salida de 32,768 lo cumple Hermes; Strata lo da como valor por defecto (límite decidido por Hiram, h-20261128-edf5e180). Las rutas principal, auxiliares y de delegación se fijaron a Strata. Aprobaciones, memoria, curador y skills coinciden con `DEFAULT_CONFIG` de `hermes_cli/config_defaults.py` de Hermes Agent instalado el día de la prueba, con HEAD fechado el 2026-11-23. La copia anterior sigue junto al perfil con permisos 0600. Queda la revisión independiente de la ficha.

**Correcciones de la revisión (2026-11-28).** Claude corrigió los hallazgos de `anexos/2026-11-27-perfil-personal-y-strata-por-defecto/revision-claude-2026-11-28.yaml` (el ALTA ya estaba en `ariz-core` `271ba7dd`) en las ramas `claude/perfil-correcciones` de la célula (desde `ariz`, base `9c4349439`) y del núcleo (desde `main`, base `73a0ea31`). Nada integrado ni empujado. El plugin instalado, un enlace a la carpeta de la célula, queda con el código viejo hasta integrar; su copia anterior está en `/home/hiram/.hermes/plugins/ariz-compactacion.2026-11-28.antes`.

| Repositorio | Commit | Hallazgo | Qué cambia |
| --- | --- | --- | --- |
| `celulas/strata` | `28b85aaff` | MEDIA, compactación | La diferencia entre el conteo real y el estimado se reparte a medias entre contexto fijo y error proporcional del estimador, y el aviso usa el mismo modelo. Con razón 1.10 lo retenido real pasa de 45,6k a 55,6k de 65,5k, sin aviso falso. Prueba nueva. |
| `ariz-core` | `40ddac3c` | MEDIA, `encargo.py` | `modelo_admitido`: el lector `hermes` admite `qwen3.8-flash-next-<cuantización>` además de lo fijo. Prueba nueva en `tests/test_encargo_hermes.py`. |
| `celulas/strata` | `3e970cacd` | BAJA, `strata.sh` y `elegido.yaml` | `elegir` restaura el elegido anterior si el despertar falla; una carpeta no textual, absoluta, con `..` o fuera de `~/.local/share/ariz/modelos` sale con mensaje y código 1; `STRATA_MODEL` y `MODELO_DIR` bastan sin fichero. El elegido vivo pasa a `~/.local/state/ariz/strata/elegido.yaml` y el versionado queda como valor de fábrica. Cuatro pruebas nuevas. |
| `ariz-core` | `1a7f8930` | BAJA, `elegido.yaml` | `hermes.py` lee el vivo y, sin él, el de fábrica. |
| `ariz-core` | `460142a5` | Tope | Reajusta párrafos de `docs/20-tres-maquinas.md` (mismas palabras, 35 líneas menos) para que el núcleo siga en su tope de 77,511. |

Sin tocar: el docstring de `hermes.py` (lo restaura `claude/catalogo-correcciones`) y el tope de memoria 46g/52g de `strata.sh`. Quedan sin comprobar con el servicio real lo que ya estaba: `n_ctx`, el id genérico y el disparo con un agente real.


**Correcciones de la segunda revisión (2026-11-28).** Claude corrigió los dos hallazgos de `anexos/2026-11-27-perfil-personal-y-strata-por-defecto/revision-codex-2026-11-28.yaml` en `claude/perfil-correcciones`, tras traer `ariz` (`687a0dc21`) con un merge (`a901a4f8d`). Nada integrado ni empujado; el núcleo no se tocó.

| Commit | Hallazgo | Qué cambia |
| --- | --- | --- |
| `feeddac7f` | C1, ALTA | `strata.sh elegir` toma un `flock` sobre `elegido.yaml.lock` que cubre escribir, despertar y deshacer; el despertar hijo no hereda el descriptor. Dos `elegir` cruzados ya no se pisan: el segundo espera y la elección confirmada sobrevive. Prueba nueva con la orden de Codex; falla con el código anterior. |
| `2eea1de09` | C2, ALTA | **Queda como límite, decidido por Hiram el 2026-11-28 (h-20261128-edf5e180).** Strata no tiene ajuste de tope de salida por petición: `defaults.max_tokens` sólo rellena lo que el cliente omite (`with_shared`, `terminal/serve/server.py`), y `clean_shared_defaults` no admite otro tope; además `max_tokens` 0 o -1 pide el resto del contexto. Hacer cumplir 32,768 pide cambiar el servidor de Strata o un proxy delante, y el servicio corre una imagen por digest. El tope lo cumple el cliente (Hermes, `providers.strata.extra_body.max_tokens`) y Strata acepta lo que le pidan. El README de `integrations/ariz` lo dice con la evidencia de Codex (40,000 llegó al motor) y una prueba lo fija. |

**Al día con `ariz` y `main` (2026-12-01).** Claude trajo `ariz` (`78fe07ddb`: IQ3_S de fábrica con la tabla Q8_0, KV
int8 y DFlash2 latino; h-20261129-52861b5e y h-20261129-60a2a29c) a la rama de la célula y `main` (`522b79c6`) a la
del núcleo, las dos en `claude/perfil-al-dia`, que sigue a `claude/perfil-correcciones`. Nada integrado ni empujado.

| Repositorio | Commit | Qué resuelve |
| --- | --- | --- |
| `celulas/strata` | `7c8c004c3` | `elegido.yaml` de fábrica es IQ3_S y conserva el comentario del vivo; la prueba salta esa línea; el README deja de decir que la fábrica es Q2_0 y que sólo Q2_0 está en disco. |
| `ariz-core` | `cc9c43fc` | `docs/20-tres-maquinas.md` sin la referencia a `docs/19-cyxpc.md`, que `main` retiró; `_fallos_de_pixel` con `modelo_admitido`; una línea menos en `hermes.py` para quedar en el tope de 75,755. |

Donde el Objetivo y el Criterio dicen Q2_0, hoy `strata.sh elegido` imprime IQ3_S y su carpeta, el elegido vigente.
La Verificación sale 0 en las cuatro órdenes: 36 pruebas del lanzador (una saltada, sin Pixel), `elegido`, 3 de la
compactación y 32 de `test_hermes` con `ARIZ_RAIZ` apuntando a las dos ramas.
