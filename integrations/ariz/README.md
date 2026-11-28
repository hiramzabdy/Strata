# Strata en espera para Ariz

`strata.sh` sirve el modelo declarado en `elegido.yaml` desde la imagen publicada de Strata, aislado en Docker y cargado a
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
- 46 GB de memoria sin swap (deja 16 GB al sistema) y al menos 768 MiB de gráfica libres, que exigen pedir 1,152
  (`vram-reserve-mib`);
- sirve en una red `--internal`, y `motor` se niega si la red tiene salida;
- el contexto es 262,144, el peldaño `nativo-262k` de Pixel. La salida por defecto es de 32,768 tokens.
  El motor aplica ese valor en los ajustes compartidos al cargar. `despertar` verifica ambos valores en la API.

## Cambiar de variante

`elegido.yaml` guarda la variante y la carpeta de los pesos. Una ruta relativa se resuelve desde el directorio
personal. La selección inicial es Q2_0. `elegir` busca la carpeta de la variante junto a la ya declarada y
comprueba los dos fragmentos GGUF y el pack preparado antes de guardar. Si el servicio está descargado, lo
despierta. Si sigue cargado o está arrancando, aplica la selección la próxima vez que cargue, cuando el socket
haya terminado de servir las conexiones activas.

Para medir otra configuración sin tocar el servicio, el script lee del entorno `STRATA_MODEL`, `MODELO_DIR`,
`STRATA_SET`, `STRATA_CONTEXTO`, `STRATA_MEMORIA` (46g o 52g), `STRATA_IMAGEN` (sólo `ghcr.io/niko1221/strata`
por digest), `STRATA_FAMILIA` (`qwen` o `coder`) y `STRATA_BORRADOR`. Esas variables se aplican a
la ejecución puntual. `elegir` usa la familia Qwen y la carpeta de la configuración declarada.
Strata guarda el pack por cuantización, así que `STRATA_MODEL` admite un sufijo (`IQ2_XS.abliterated-sc117`) que da
otro volumen de datos y otra marca; `MODELO_DIR` tiene que ser, por su destino real, la carpeta de esa variante.

La preparación del pack necesita red y se hace a mano, una vez (`strata.sh preparar`); el servicio nunca la hace.

## Compactación de Hermes

El perfil personal usa el motor de contexto `ariz-compactacion`. Se instala enlazando la carpeta
[`hermes-compactacion`](hermes-compactacion) en el directorio de plugins del perfil. En la configuración de Hermes,
`context.engine` lo activa y `context.retained_tokens: 65536` fija el objetivo total. Hermes sigue disparando la
compactación a 229,376 tokens, reservando espacio para el resumen, la cabecera y los esquemas fuera del diálogo. El
registro muestra la estimación posterior y avisa si las entradas protegidas hacen que supere el objetivo. Para
volver al motor de fábrica, usa `context.engine: compressor`.

En un perfil exclusivamente local, apunta las tareas de `auxiliary` y la delegación al mismo proveedor local.
El modo `auto` de las tareas auxiliares puede buscar otro proveedor si falla la ruta principal.

`python3 -B -m pytest -q integrations/ariz/test_hermes_compactacion.py` prueba la carga y la compactación con un
perfil temporal y un resumen simulado. Usa `HERMES_FUENTE` si Hermes Agent vive en otro checkout.

## Medido a 262,144 (Q2_0)

| | En reposo, recién cargado | Con 224,290 tokens de entrada |
|---|---|---|
| Memoria anónima del contenedor | 34.5 GiB | 36.0 GiB (pico) |
| Gráfica libre según `nvidia-smi`, pidiendo 768 | 677 MiB | 523 MiB |

- Carga en frío: 29.3 s. Lectura de 224,290 tokens: 81 s.
- Pidiendo 1,152 MiB, dos vueltas de una batería de cinco peticiones dejaron como mínimo 815 MiB libres.
- La regla de los 768 MiB es sobre `memory.free` (total − reservada − usada).

## El borrador MTP

Por defecto, sin borrador: DFlash2 no corre con el pack Q2_0 y la 0.2.13 no baja la capa MTP. Con MTP, el decode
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
bash integrations/ariz/strata.sh despertar        # carga el modelo si dormía y dice el contexto
systemctl --user stop ariz-strata.service         # lo descarga ya; el socket sigue escuchando
```
