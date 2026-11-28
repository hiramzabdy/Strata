---
id: encargo:strata/2026-11-27-perfil-personal-y-strata-por-defecto
titulo: Hermes personal de fábrica y Strata con un modelo elegido cambiable
estado: aprobado
creado: 2026-11-27
repositorio: celulas/strata
abre: false
ejecutor: codex
modelo: gpt-6.2-sol
coordinador: claude-opus-5-5
hilo: hermes-en-ariz
turno: operador
turno_desde: 2026-11-27
revision: revisado
esfuerzo: alto
estimacion_tokens:
  entrada:
    operador: codex
    modelo: gpt-6.2-sol
    esfuerzo: alto
    lineas: null
    plan: plus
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
  excluidos: 0
  criterio: mismo operador/modelo/esfuerzo/plan; líneas entre 0.5 y 2 veces el pronóstico; p90 rango más próximo
  limitacion: faltan esfuerzo o líneas pronosticadas
aprobacion:
  por: hiram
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
---

# Hermes personal de fábrica y Strata con un modelo elegido cambiable

## Objetivo

Que el perfil por defecto de Hermes en la PC, la entrada local de Hiram a su máquina, corra con contexto de 256Ki,
compacte a 224Ki con objetivo de 64Ki y salida de 32Ki, y sin más restricciones que las que Hermes trae de fábrica; y
que Strata cargue siempre su modelo con esa configuración, con un único «modelo elegido» declarado en un solo sitio y
cambiable con una orden que pueda usar cualquier cliente, el propio Hermes incluido. Hoy el elegido es Qwen3.8 Flash
Next Q2_0.

## Alcance

- **Strata** (`integrations/ariz/strata.sh` y su prueba `integrations/ariz/test_strata_sh.py`):
  - un fichero declarado, `integrations/ariz/elegido.yaml`, con la variante y la carpeta de pesos del modelo elegido;
    `strata.sh` lo lee en lugar de llevar `Q2_0` y la carpeta como valores por defecto (`STRATA_MODEL` y `MODELO_DIR`
    siguen sirviendo para una prueba puntual, sin cambiar el elegido);
  - la carga por defecto pide contexto 262,144 y salida máxima 32,768, y `strata.sh` lo comprueba al despertar con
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

- `strata.sh elegido` imprime `Q2_0` y su carpeta; `strata.sh elegir` con una variante cuya carpeta no casa sale con
  error sin escribir nada.
- Al despertar, `strata.sh` informa `n_ctx` 262,144.
- `hermes.py` toma el modelo de Strata del fichero declarado (prueba con un `elegido.yaml` de prueba).
- `/home/hiram/.hermes/config.yaml` tiene los valores pedidos, su copia `.antes` existe, no declara ningún proveedor
  de pago y sus aprobaciones, memoria, curador y skills coinciden con los de fábrica (el resumen dice de dónde se
  leyeron).
- Las pruebas de `strata.sh` y `tests.test_hermes` del núcleo pasan.

## Verificación

```bash
python3 -m pytest -q integrations/ariz/test_strata_sh.py
bash integrations/ariz/strata.sh elegido
python3 -B -m unittest discover -s "$ARIZ_RAIZ/ariz-core/tests" -p test_hermes.py
```

## Resumen ejecutivo

Base de Strata `b2ec64956` y del núcleo `2a7a227b`. En la base pasaban 13 pruebas del lanzador y 28 de Hermes. `elegido` todavía salía con código 2. Se estimaron dos tramos de 180–280 líneas.

| Tramo | Commit | Líneas | Verificación |
| --- | --- | --- | --- |
| Elección y carga local de Strata | `0383eac57` | +283 / −49 | 15 pruebas. Selección inválida rechazada sin cambiar el hash de `elegido.yaml`. El servicio real informa `n_ctx 262144` y salida por defecto `32768`. |
| Selección desde Hermes Ariz | `26b031e1` | +32 / −32 | 28 pruebas. Una corrida de prueba usa la variante de otro `elegido.yaml`. |

El perfil personal tiene copia previa y usa sólo Strata. Los valores de fábrica de aprobaciones, memoria, curador y skills se compararon con `DEFAULT_CONFIG` de `hermes_cli/config_defaults.py` instalado (revisión `31a161a6d2`). El tope de salida se configura en el proveedor y en la carga de Strata. El compresor instalado mide el disparo en 229,376 tokens. `target_ratio` se aplica a la cola de mensajes recientes, cuyo presupuesto queda limitado a 52,428 tokens. El contexto retenido también incluye el resumen y mensajes protegidos. Queda pendiente decidir si se acepta esa configuración o se amplía el alcance para fijar el objetivo sobre todo el contexto retenido. Falta la revisión independiente de la ficha.
