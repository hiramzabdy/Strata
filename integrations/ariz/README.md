# Strata en espera para Ariz

`strata.sh` sirve el modelo declarado en `elegido.yaml` (Qwen 3.8 Flash Next IQ3_S con la tabla engram Q8_0 de su carpeta, KV de 8 bits y DFlash2 con el vocabulario
latino, la configuración que ganó en `/mnt/ssd/bancos/iq3_s-20261128/RESULTADOS.md`) desde la imagen publicada de
Strata, por digest, aislado en Docker y cargado a
demanda. Lo usa un servicio de usuario que se declara e instala desde `ariz-core` (`systemd/ariz-strata.socket` y
`ariz-strata.service`, `runtime.yaml`): aquí vive el código; allí, la declaración.

## Cómo funciona

- `ariz-strata.socket` escucha en `127.0.0.1:8081` sin proceso detrás: la gráfica y la RAM quedan libres.
- La primera conexión levanta `ariz-strata.service`. `strata.sh motor` (`ExecStartPre`) arranca el contenedor
  `strata-banco` en una red `--internal` sin salida y espera a que `/v1/models` responda con el modelo cargado.
- `strata.sh puente` (`ExecStart`) pasa las conexiones al contenedor con `systemd-socket-proxyd`. Tras
  `STRATA_REPOSO` (5 min) sin conexiones el puente sale, `strata.sh parar` (`ExecStopPost`) para el contenedor y la
  memoria vuelve al sistema. Si el motor muere, el servicio falla y la siguiente conexión lo vuelve a cargar.
- La llave está en `strata-datos/api_key` con 644, porque el root del contenedor no tiene `CAP_DAC_OVERRIDE`.
  `motor` deja una copia con 600 en `~/.config/ariz/llaves/strata.key` para los clientes.

## El encierro

Lo fija `test_strata_sh.py` (`python3 -m unittest integrations/ariz/test_strata_sh.py`, sin red ni Docker):

- la imagen va por digest y el modelo, en sólo lectura; la carpeta personal no se monta;
- sin capacidades, sin escalar privilegios y con tope de procesos;
- 55 GiB de memoria sin swap, dentro de la caja `ariz-inferencia.slice` de ariz-core (el techo común de todos los
  motores, caché de disco incluida), y al menos 768 MiB de gráfica libres, que exigen pedir 1,152
  (`vram-reserve-mib`);
- la gráfica es de uno a la vez: `motor` toma el cerrojo que comparten los bancos, ComfyUI y las voces
  (`~/.local/state/ariz/banco-modelos-20261117/gpu.lock`) y lo tiene mientras Strata está despierto, en la unidad
  transitoria `ariz-strata-grafica`; `parar` lo suelta. Quien usa Strata como modelo no lo toma. Si está ocupado,
  espera 10 minutos (`STRATA_CERROJO_ESPERA_S`) y se niega diciendo quién lo tiene;
- sirve en una red `--internal`, y `motor` se niega si la red tiene salida;
- el contexto es 262,144, el peldaño `nativo-262k` de Pixel. La salida por defecto es de 32,768 tokens.
  El motor aplica ese valor en los ajustes compartidos al cargar. `despertar` verifica ambos valores en la API.
  **Límite:** 32,768 es el valor que se aplica a una petición que no trae máximo, no un techo. El servidor de Strata
  deja que el cliente pida más (`max_tokens: 40000` llegó al motor con 40,000; revisión de Codex del 2026-11-28, C2) y
  no tiene ningún ajuste de tope por petición: hacerlo cumplir pide cambiar el servidor de Strata o poner un proxy
  delante. Hoy el tope de 32,768 lo mantiene el cliente, Hermes, con `providers.strata.extra_body.max_tokens`.

## Cambiar de variante

`elegido.yaml` guarda la variante y la carpeta de los pesos, que tiene que ser relativa al directorio personal, sin `..`
y dentro de `.local/share/ariz/modelos`; un fichero que no cumple sale con mensaje y código 1. Hay dos: el de fábrica,
versionado junto a `strata.sh` (IQ3_S), y el vivo, `~/.local/state/ariz/strata/elegido.yaml` (`ARIZ_STRATA_ELEGIDO` lo
cambia para las pruebas), que escribe `elegir` y manda si existe. Así `elegir` no ensucia el repositorio y un checkout
no revierte la elección; borrar el vivo vuelve al de fábrica. `hermes.py` de `ariz-core` lee los mismos dos sitios.
`elegir` busca la carpeta de la variante en esa carpeta de modelos y
comprueba los dos fragmentos GGUF y el pack preparado antes de guardar. Si el servicio está descargado, lo
despierta, y si el despertar falla restaura el elegido anterior (o el de fábrica) y sale con 1. Si sigue cargado o
está arrancando, aplica la selección la próxima vez que cargue, cuando el socket haya terminado de servir las
conexiones activas.

Hoy están en disco IQ3_S y Q2_0, en `~/.local/share/ariz/modelos/qwen3.8-flash-next-gsq-rco-iq3_s` y
`…-q2_0`, con sus packs en el mismo volumen de datos (`strata-datos`). Las demás variantes de las eliminatorias
(IQ3_XXS, IQ2_XS, la sin censura, Coder) se borraron el 2026-11-23, y `elegir` sólo acepta una cuya carpeta esté entera. Las de Q2_0 se reconocen además por el nombre de
sus partes: una carpeta de Q2_0 con otros pesos no carga.

Para medir otra configuración sin tocar el servicio, el script lee del entorno `STRATA_MODEL`, `MODELO_DIR`,
`STRATA_SET`, `STRATA_CONTEXTO`, `STRATA_MEMORIA` (de 8g a 55g; 55g por defecto, el techo de la caja
`ariz-inferencia.slice`), `STRATA_IMAGEN` (sólo `ghcr.io/niko1221/strata` por digest), `STRATA_FAMILIA` (`qwen` o `coder`) y `STRATA_BORRADOR`. Esas variables se aplican a
la ejecución puntual. `elegir` usa la familia Qwen con 262,144 de contexto y la carpeta de la configuración declarada;
`elegir SQ-15 inkling-2-mini 131072` elige Inkling 2 Mini, cuyos pesos son un `.strata` que ya es su pack (carpeta
`inkling-2-mini-strata-sq-15`, sin GGUF ni `preparar`), y el elegido guarda entonces `familia` y `contexto`.
Strata guarda el pack por cuantización, así que `STRATA_MODEL` admite un sufijo (`IQ2_XS.abliterated-sc117`) que da
otro volumen de datos y otra marca; `MODELO_DIR` tiene que ser, por su destino real, la carpeta de esa variante.
`STRATA_MODEL`, `MODELO_DIR`, `STRATA_FAMILIA` y `STRATA_MEMORIA` mandan sobre `elegido.yaml` (con las dos primeras basta
aunque el fichero falte) y `strata.sh` avisa
de cada una: puestas en el entorno del gestor de systemd cambiaban el modelo del servicio sin que se viera desde
fuera, porque `/v1/models` da el mismo nombre para todas las variantes.

La preparación del pack necesita red y se hace a mano, una vez (`strata.sh preparar`); el servicio nunca la hace.

## La imagen

Manda `STRATA_IMAGEN` del entorno. El servicio la recibe de su unidad, declarada en `ariz-core`
(`systemd/ariz-strata.service`, desde 2ea7d5f7): la 0.2.23-cuda13, `ghcr.io/niko1221/strata@sha256:547f0781…`, en
servicio desde el 2026-11-27. El valor por defecto de `strata.sh` es la misma imagen, para que lo que corre fuera de
systemd (`humo.sh`, que llama a `strata.sh motor`, y `bateria_terminal.sh`, que lee el valor por defecto del script)
mida la que sirve. La 0.2.20-cuda13 (`sha256:ca619664…`), la medida abajo, sigue siendo la vuelta atrás con
`STRATA_IMAGEN`. `despertar` dice qué imagen está montada.

## Compactación de Hermes

El perfil personal usa el motor de contexto `ariz-compactacion`. Se instala enlazando la carpeta
[`hermes-compactacion`](hermes-compactacion) en el directorio de plugins del perfil. En la configuración de Hermes,
`context.engine` lo activa y `context.retained_tokens: 65536` fija el objetivo total. Hermes sigue disparando la
compactación a 229,376 tokens, reservando espacio para el resumen, la cabecera y los esquemas fuera del diálogo.
Para separar lo fijo (sistema y esquemas) del error del estimador, el motor empareja el estimado de cada petición con
el conteo real que devuelve Strata; con dos peticiones de tamaños distintos ajusta real = fijo + razón × estimado. Sin
esa medida, toda la diferencia cuenta como fija: la cola puede quedar corta, pero no pasa del objetivo. El
registro muestra la estimación posterior y avisa si las entradas protegidas hacen que supere el objetivo. Para
volver al motor de fábrica, usa `context.engine: compressor`.

En un perfil exclusivamente local, apunta las tareas de `auxiliary` y la delegación al mismo proveedor local.
El modo `auto` de las tareas auxiliares puede buscar otro proveedor si falla la ruta principal.

`python3 -B -m pytest -q integrations/ariz/test_hermes_compactacion.py` prueba la carga y la compactación con un
perfil temporal y un resumen simulado. Usa `HERMES_FUENTE` si Hermes Agent vive en otro checkout.

## El despertar

`strata.sh despertar` llama al socket como un cliente y espera a que `/v1/models` dé el modelo cargado; luego
comprueba que el `n_ctx` sea 262,144 y la salida por defecto 32,768. Relee la copia de la llave en cada intento, porque
`motor` la reinstala al levantarse: en el banco del 2026-11-17, leída una sola vez, dio 401 en silencio durante los
1,200 s del plazo y la cola lo contó como «no cabe». Tres 401 seguidos cortan con un mensaje que nombra el fichero.
Sin la copia (la primera vez) llama igual, porque es la conexión la que levanta el servicio; si falta la copia y el
volumen tiene la llave, la repone antes. Al responder dice qué imagen, qué pesos y qué volumen están montados.

Un cliente que pregunta por `/v1/models` con un plazo corto (Hermes usa 10 s) falla si Strata dormía: la carga en frío
tarda unos 30 s. Quien lanza el cliente despierta antes a Strata con `strata.sh despertar`.

## Medido a 262,144 (Q2_0)

Con la 0.2.20 (2026-11-23, RTX 4070 Ti SUPER de 16 GB, 62 GB de RAM, el mismo pack de la 0.2.13 sin volver a
prepararlo), en una tanda: despertar en frío, 20 peticiones con herramientas, presupuesto de razonamiento de 256,
visión con un PNG de 64×64 y dos de 199,989 tokens, razonando y sin razonar.

| | 0.2.20 | 0.2.13, la misma tanda corta |
|---|---|---|
| Despertar en frío por el socket | 28.0 s | 27.9 s |
| Herramientas: llamadas bien formadas | 20 de 20 | 20 de 20 |
| Herramientas: TTFT y decode (medianas) | 1.0 s · 121.5 t/s | 0.93 s · 122.2 t/s |
| 199,989 tokens: TTFT (lectura) y decode | 67.9 s · 92.6 t/s; sin razonar, 67.8 s · 87.6 t/s | — |
| Memoria anónima del contenedor, pico | 37.0 GiB | 35.6 GiB |
| Gráfica libre mínima con el motor vivo | 1,002 MiB | 859 MiB |

La segunda lectura larga no reutilizó la caché de la primera (`cached_tokens` 0, el mismo TTFT). La 0.2.13 lee el
volumen después de que lo tocara la 0.2.20: volver atrás no exige preparar nada.

Medido antes con la 0.2.13:

| | En reposo, recién cargado | Con 224,290 tokens de entrada |
|---|---|---|
| Memoria anónima del contenedor | 34.5 GiB | 36.0 GiB (pico) |
| Gráfica libre según `nvidia-smi`, pidiendo 768 | 677 MiB | 523 MiB |

- Carga en frío: 29.3 s. Lectura de 224,290 tokens: 81 s.
- Pidiendo 1,152 MiB, dos vueltas de una batería de cinco peticiones dejaron como mínimo 815 MiB libres.
- La regla de los 768 MiB es sobre `memory.free` (total − reservada − usada).

## El borrador MTP

Con IQ3_S, el borrador es `auto`: Strata usa DFlash2, que corre con su pack nativo. Con Q2_0, por defecto sin
borrador (acta de las eliminatorias, 2026-11-17): DFlash2 no corre con el pack Q2_0 y la capa MTP se trae preparada. Con MTP, medido con la 0.2.13, el decode
sube entre un 16 y un 41 % (85 → 106 t/s a 8K sin razonar), con el mismo prefill y 847 MiB libres. La aceptación se
midió con prosa sintética; con código puede ser otra. La capa (unos 6.5 GB) entra una vez, sin red, con
`strata.sh importar-mtp <carpeta>`, y se activa con `STRATA_BORRADOR=mtp`, o con la palabra `borrador=mtp` dentro de
`STRATA_SET`, que manda y no llega a Strata.

Descartado, medido: la 0.2.15 (sin imagen publicada y más lenta con MTP), los contextos de 131,072 y 65,536 (ruido),
`resident-experts=on` (no acelera y lo libre deriva con las horas) y `STRATA_NV_CHUNK=1`.

## Órdenes

```bash
bash integrations/ariz/strata.sh elegido          # muestra la variante declarada y su carpeta
bash integrations/ariz/strata.sh elegir Q2_0       # guarda y aplica la variante, si sus pesos y su pack están listos
bash integrations/ariz/strata.sh despertar        # carga el modelo si dormía; dice contexto, salida y lo montado
systemctl --user stop ariz-strata.service         # lo descarga ya; el socket sigue escuchando
```

## Revisar

Tres órdenes, de la más barata a la que toca la gráfica:

- `python3 -m unittest integrations/ariz/test_strata_sh.py`: el lanzador, sin red ni Docker (segundos).
- `bash integrations/ariz/bateria_terminal.sh`: la batería de Terminal de upstream dentro de la imagen fijada, sin
  red y sin bajar nada (unos 25 min). Deja fuera once pruebas que dependen de lo que la imagen no trae (git, lspci,
  señales a procesos de fuera, un motor ya instalado y cambiar dueños sin CAP_CHOWN); la lista y su porqué están en el script.
- `bash integrations/ariz/humo.sh [N]`: el modelo real. Toma el cerrojo de la gráfica, para el servicio vivo y lo
  devuelve al salir, carga en frío con este lanzador y hace N llamadas (20 por defecto) con la herramienta obligada y
  N con `auto`. Pasa con la carga en menos de 60 s y las N obligadas bien formadas; las de `auto` sólo se cuentan.
