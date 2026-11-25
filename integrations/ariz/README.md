# Strata en espera para Ariz

`strata.sh` sirve Qwen 3.8 Flash Next (Q2_0) desde la imagen publicada de Strata (0.2.20-cuda13, por digest), aislado en Docker y cargado a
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
- el contexto es 262,144, el peldaño `nativo-262k` de Pixel.

Hay un solo modelo, Q2_0, en `~/.local/share/ariz/modelos/qwen3.8-flash-next-gsq-rco-q2_0`, con un solo volumen
de datos (`strata-datos`). Las variantes de las eliminatorias (IQ3_S, IQ3_XXS, IQ2_XS, la sin censura, Coder) se
elegían con variables del gestor de systemd que nadie veía desde fuera, porque `/v1/models` daba el mismo nombre para
todas; se borraron el 2026-11-23. Si `STRATA_MODEL`, `MODELO_DIR`, `STRATA_FAMILIA` o `STRATA_MEMORIA` siguen en el
entorno, `strata.sh` lo avisa y no las usa.

Para medir otra configuración sin tocar el servicio, el script lee del entorno `STRATA_SET`, `STRATA_CONTEXTO`,
`STRATA_IMAGEN` (sólo `ghcr.io/niko1221/strata` por digest; así se vuelve también a la imagen anterior) y
`STRATA_BORRADOR`. Sin variables, el servicio es el de siempre.

La preparación del pack necesita red y se hace a mano, una vez (`strata.sh preparar`); el servicio nunca la hace.

## El despertar

`strata.sh despertar` llama al socket como un cliente y espera a que `/v1/models` dé el modelo cargado. Relee la copia
de la llave en cada intento, porque `motor` la reinstala al levantarse: en el banco del 2026-11-17, leída una sola vez,
dio 401 en silencio durante los 1,200 s del plazo y la cola lo contó como «no cabe». Tres 401 seguidos cortan con un
mensaje que nombra el fichero. Sin la copia (la primera vez) llama igual, porque es la conexión la que levanta el
servicio. Al responder dice qué imagen, qué pesos y qué volumen están montados.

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

Por defecto, sin borrador (acta de las eliminatorias, 2026-11-17): DFlash2 no corre con el pack Q2_0 y la capa MTP
se trae preparada. Con MTP, medido con la 0.2.13, el decode
sube entre un 16 y un 41 % (85 → 106 t/s a 8K sin razonar), con el mismo prefill y 847 MiB libres. La aceptación se
midió con prosa sintética; con código puede ser otra. La capa (unos 6.5 GB) entra una vez, sin red, con
`strata.sh importar-mtp <carpeta>`, y se activa con `STRATA_BORRADOR=mtp`, o con la palabra `borrador=mtp` dentro de
`STRATA_SET`, que manda y no llega a Strata.

Descartado, medido: la 0.2.15 (sin imagen publicada y más lenta con MTP), los contextos de 131,072 y 65,536 (ruido),
`resident-experts=on` (no acelera y lo libre deriva con las horas) y `STRATA_NV_CHUNK=1`.

## Órdenes

```bash
bash integrations/ariz/strata.sh despertar        # carga el modelo si dormía; dice el contexto y lo montado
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
