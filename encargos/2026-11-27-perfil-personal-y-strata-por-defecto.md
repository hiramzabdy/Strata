---
id: encargo:strata/2026-11-27-perfil-personal-y-strata-por-defecto
titulo: Hermes personal de fábrica y Strata con un modelo elegido cambiable
estado: pendiente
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

<!-- Lo escribe el ejecutor al terminar, y sin él el encargo no se da por
entregado: qué quedó hecho, qué quedó verificado y con qué evidencia, y qué no
se hizo y por qué. -->
