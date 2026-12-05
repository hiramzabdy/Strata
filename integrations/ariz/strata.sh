#!/bin/bash
# Strata: el servidor local de Qwen 3.8 Flash Next en la PC, aislado en Docker.
#
# Lo arranca un servicio de usuario que declara ariz-core, en espera: `ariz-strata.socket` escucha en 127.0.0.1:8081 desde que
# arranca la sesión, sin modelo; la primera conexión levanta `ariz-strata.service`, que carga el motor
# (`motor`) y tiende el puente (`puente`); tras STRATA_REPOSO sin conexiones el puente sale, el servicio para
# el contenedor (`parar`) y la memoria vuelve al sistema. Strata viene de una fuente sin acreditar: nada
# afloja su encierro.
#
#   bash integrations/ariz/strata.sh preparar    # sólo la primera vez y a mano: prepara el pack (con red, sin puertos)
#   bash integrations/ariz/strata.sh importar-mtp DIR   # una vez y a mano: copia la capa MTP ya preparada (sin red)
#   bash integrations/ariz/strata.sh despertar   # carga el modelo si dormía y espera su respuesta; dice contexto, salida y qué sirve
#   bash integrations/ariz/strata.sh elegido    # muestra la variante declarada y su carpeta
#   bash integrations/ariz/strata.sh elegir VARIANTE [FAMILIA [CONTEXTO]]   # guarda una variante preparada para el servicio
#   bash integrations/ariz/strata.sh parar       # para el contenedor (el servicio lo hace solo en reposo)
#   bash integrations/ariz/strata.sh borrar      # además borra imagen, red y datos
#   motor | puente                     # los usa ariz-strata.service; no se llaman a mano
#
# Requisito previo, una vez y con sudo: NVIDIA Container Toolkit.
#
# Qué aísla (lo fija integrations/ariz/test_strata_sh.py):
#   - imagen fijada por digest (0.2.27-cuda13, publicada en ghcr.io por el repositorio Niko1221/Strata; la unidad de
#     ariz-core la declara también con STRATA_IMAGEN, que manda);
#   - el modelo elegido (elegido.yaml, el vivo de ~/.local/state/ariz/strata o el de fábrica: IQ3_S con su tabla Q8_0), montado en SÓLO LECTURA; la carpeta personal no se monta; sólo se escribe en
#     $HOME/.local/share/ariz/strata-datos (el «pack» que prepara Strata, unos 38 GB, y su capa MTP);
#   - sin capacidades de Linux, sin escalar privilegios, con tope de procesos y de memoria (55 GiB sin swap, dentro
#     de ariz-inferencia.slice, la caja de ariz-core que suma a todos los motores bajo el mismo techo) y 768 MiB de
#     gráfica libres de verdad, como recomienda Strata (aviso #2065):
#     Strata aplica su reserva al planear la caché de expertos y lo que asigna después se come parte, así que
#     RESERVA_MIB va por encima de 768 lo justo para que nvidia-smi marque 768 libres (integrations/ariz/README.md);
#   - «preparar»: con red, porque Strata baja de huggingface.co lo que le falte para el pack; ningún puerto se
#     publica, al terminar se para, y el servicio nunca la hace. La capa MTP se trae ya preparada (una carpeta
#     Strata-data/mtp) con «importar-mtp», sin red (integrations/ariz/README.md);
#   - servir: en una red interna de Docker sin salida a internet; sólo esta PC llega a su IP, y el único
#     puerto del anfitrión es el loopback del socket, con llave (Authorization: Bearer).
set -euo pipefail

NOMBRE=strata-banco
# El cerrojo de la gráfica: el flock que comparten los bancos, ComfyUI y las voces (uno a la vez en la gráfica).
# Strata lo tiene mientras está despierto, desde `motor` hasta `parar`. Lo guarda una unidad transitoria de usuario
# (CERROJO_UNIDAD, un `flock … sleep infinity`), porque systemd mata lo que deja vivo un ExecStartPre y `motor` sale
# en cuanto el modelo responde. Quien usa Strata como modelo no lo toma: lo toma Strata al despertar. Si está
# ocupado, espera CERROJO_ESPERA_S y se niega diciendo quién lo tiene.
CERROJO=${STRATA_CERROJO:-$HOME/.local/state/ariz/banco-modelos-20261117/gpu.lock}
CERROJO_ESPERA_S=${STRATA_CERROJO_ESPERA_S:-600}
CERROJO_UNIDAD=${STRATA_CERROJO_UNIDAD:-ariz-strata-grafica}
soltar_grafica() { systemctl --user stop "$CERROJO_UNIDAD" >/dev/null 2>&1 || true; }
quien_tiene_la_grafica() {   # los procesos que tienen abierto el cerrojo (sólo se ven los del usuario)
  local f
  for f in /proc/[0-9]*/fd/*; do
    [[ $(readlink -- "$f" 2>/dev/null) == "$CERROJO" ]] || continue
    f=${f#/proc/}; f=${f%%/*}
    printf '  %s: %s\n' "$f" "$(tr '\0' ' ' < "/proc/$f/cmdline" 2>/dev/null | cut -c1-120)"
  done | sort -u
}
grafica_tomada() {   # la unidad tiene ya su `sleep`: flock lo lanza sólo con el cerrojo en la mano
  local cg; cg=$(systemctl --user show -p ControlGroup --value "$CERROJO_UNIDAD" 2>/dev/null) || return 1
  [[ -n $cg ]] && grep -q . "/sys/fs/cgroup$cg/cgroup.procs" 2>/dev/null || return 1
  local n; n=$(wc -l < "/sys/fs/cgroup$cg/cgroup.procs"); (( n >= 2 ))
}
tomar_grafica() {
  [[ $CERROJO_ESPERA_S =~ ^[0-9]+$ ]] || { echo "STRATA_CERROJO_ESPERA_S no es un número" >&2; exit 2; }
  soltar_grafica
  mkdir -p -- "$(dirname -- "$CERROJO")"; touch -- "$CERROJO"
  if ! flock -n "$CERROJO" true; then
    echo "La gráfica está ocupada; espero hasta $CERROJO_ESPERA_S s. La tiene:" >&2; quien_tiene_la_grafica >&2
  fi
  systemd-run --user --quiet --collect --unit="$CERROJO_UNIDAD" \
    flock -w "$CERROJO_ESPERA_S" "$CERROJO" sleep infinity
  local fin=$(( SECONDS + CERROJO_ESPERA_S + 5 ))
  until grafica_tomada; do
    if ! systemctl --user is-active --quiet "$CERROJO_UNIDAD" || (( SECONDS > fin )); then
      soltar_grafica   # antes de mirar quién la tiene, para no contar la espera propia
      echo "Strata no arranca: la gráfica sigue ocupada tras $CERROJO_ESPERA_S s ($CERROJO). La tiene:" >&2
      quien_tiene_la_grafica >&2; exit 1
    fi
    sleep 0.2
  done
}
parar() {
  docker stop -t 120 "$NOMBRE" >/dev/null 2>&1 || true; docker rm "$NOMBRE" >/dev/null 2>&1 || true
  soltar_grafica
}
# ExecStopPost debe poder limpiar aunque falte o no valide el fichero de selección.
if [[ ${1:-} == parar ]]; then parar; exit; fi

# Dos ficheros con la misma forma: el de fábrica, versionado junto a este script, y el vivo, que escribe `elegir`; así un
# `elegir` no ensucia el repositorio y un checkout no revierte la elección. Manda el vivo si existe. `ariz-core`
# (hermes.py) lee los mismos dos sitios. ARIZ_STRATA_ELEGIDO cambia el vivo (para las pruebas).
FABRICA=$(dirname -- "$0")/elegido.yaml
ELEGIDO=${ARIZ_STRATA_ELEGIDO:-$HOME/.local/state/ariz/strata/elegido.yaml}
MODELOS_BASE=.local/share/ariz/modelos   # la carpeta de modelos declarada: ahí viven todas las `carpeta`
leer_elegido() {
  python3 - "$1" "$MODELOS_BASE" <<'PY'
from pathlib import Path, PurePosixPath
import re
import sys

import yaml

try:
    datos = yaml.safe_load(Path(sys.argv[1]).read_text(encoding="utf-8"))
    variante, carpeta = datos["variante"], datos["carpeta"]
    familia, contexto = datos.get("familia", "qwen"), datos.get("contexto", 262144)
    if not isinstance(variante, str) or not isinstance(carpeta, str):
        raise ValueError("variante y carpeta tienen que ser texto")
    ruta, base = PurePosixPath(carpeta), PurePosixPath(sys.argv[2])
    if not re.fullmatch(r"(UD-)?[A-Z0-9_]+(-[0-9]+)?(\.[a-z0-9-]+)?", variante) or "\n" in carpeta:
        raise ValueError("variante o carpeta no válida")
    if not isinstance(familia, str) or not re.fullmatch(r"[a-z0-9_-]+", familia) or type(contexto) is not int:
        raise ValueError("familia o contexto no válidos")
    if ruta.is_absolute() or ".." in ruta.parts or ruta == base or not ruta.is_relative_to(base):
        raise ValueError(f"la carpeta {carpeta!r} no está dentro de ~/{base}")
except (OSError, KeyError, TypeError, ValueError, yaml.YAMLError) as exc:
    sys.exit(f"No se pudo leer el modelo elegido ({sys.argv[1]}): {exc}")
print(variante)
print(Path.home() / carpeta)
print(familia)
print(contexto)
PY
}
VARIANTE_ELEGIDA=""; MODELO_ELEGIDO=""; FAMILIA_ELEGIDA=""; CONTEXTO_ELEGIDO=""; ERROR_ELEGIDO=""
if seleccion=$(leer_elegido "$([[ -f $ELEGIDO ]] && echo "$ELEGIDO" || echo "$FABRICA")" 2>&1); then
  mapfile -t seleccion <<< "$seleccion"
  VARIANTE_ELEGIDA=${seleccion[0]}
  MODELO_ELEGIDO=${seleccion[1]}
  FAMILIA_ELEGIDA=${seleccion[2]}
  CONTEXTO_ELEGIDO=${seleccion[3]}
else
  ERROR_ELEGIDO=$seleccion
fi
if [[ ${1:-} == elegido ]]; then
  [[ -z $ERROR_ELEGIDO ]] || { echo "$ERROR_ELEGIDO" >&2; exit 1; }
  extra=""; [[ $FAMILIA_ELEGIDA == qwen && $CONTEXTO_ELEGIDO == 262144 ]] || extra=" $FAMILIA_ELEGIDA $CONTEXTO_ELEGIDO"
  printf '%s %s%s\n' "$VARIANTE_ELEGIDA" "$MODELO_ELEGIDO" "$extra"; exit
fi

IMAGEN=${STRATA_IMAGEN:-ghcr.io/niko1221/strata@sha256:b6dd088e08ccf41c6332e5b7e07dbc2789e49813eedd9d7b748e1ee5cff3e42b}
# 0.2.27-cuda13, la misma que declara ariz-core en systemd/ariz-strata.service (STRATA_IMAGEN), que es la que manda
# en el servicio; sin pérdida para Flash Next IQ3_S frente a 0.2.23 (/mnt/ssd/bancos/strata0227-qwen4-20261204).
# Otra, para medir o volver atrás (0.2.23: sha256:547f0781…), siempre de Niko1221/Strata por digest.
[[ $IMAGEN =~ ^ghcr\.io/niko1221/strata@sha256:[0-9a-f]{64}$ ]] || { echo "STRATA_IMAGEN no fijada por digest: $IMAGEN" >&2; exit 2; }
MODELO=${MODELO_DIR:-$MODELO_ELEGIDO}   # una prueba puntual (STRATA_MODEL, MODELO_DIR) no necesita el fichero elegido
# La cuantización que Strata lee en MODELO (su variable MODEL). Se puede cambiar para probar otra
# (STRATA_MODEL=IQ3_XXS con su MODELO_DIR) sin tocar el servicio, que sirve siempre la de por defecto.
# Unos pesos distintos con la misma cuantización (IQ2_XS oficial y abliterated) se piden con un sufijo:
# STRATA_MODEL=IQ2_XS.abliterated-sc117. Strata sólo ve IQ2_XS, pero el sufijo les da otro volumen de datos
# (su pack y sus ajustes, strata-datos-<sufijo>) y otra marca: Strata guarda el pack por cuantización
# (packs/iq2_xs), y sin esto el segundo serviría el pack del primero sin que nadie lo notara.
DATOS_BASE=$HOME/.local/share/ariz/strata-datos
variante_de_carga() {
  VARIANTE=$1
  [[ $VARIANTE =~ ^(UD-)?[A-Za-z0-9_]+(-[0-9]+)?(\.[a-z0-9-]+)?$ ]] || { echo "Variante no válida: $VARIANTE" >&2; exit 2; }
  CUANT=${VARIANTE%%.*}
  SUFIJO=""; [[ $VARIANTE == *.* ]] && SUFIJO=${VARIANTE#*.}
  DATOS=$DATOS_BASE${SUFIJO:+-$SUFIJO}
  # Q2_0 conserva su marca histórica. Con sufijo hay otra dentro de su volumen.
  if [[ $VARIANTE == Q2_0 ]]; then PREPARADO=$DATOS_BASE/.preparado; else PREPARADO=$DATOS_BASE/.preparado-$VARIANTE; fi
  PREPARADO_PROPIO=$DATOS/.preparado-$VARIANTE
}
if [[ ${1:-} != elegir && ( -z ${STRATA_MODEL:-$VARIANTE_ELEGIDA} || -z $MODELO ) ]]; then
  echo "${ERROR_ELEGIDO:-Falta el modelo elegido}: sin él hacen falta STRATA_MODEL y MODELO_DIR" >&2; exit 1
fi
variante_de_carga "${STRATA_MODEL:-${VARIANTE_ELEGIDA:-Q2_0}}"   # `elegir` fija la suya más abajo
# Las variables de una prueba puntual mandan sobre elegido.yaml sólo en esta carga, y se dice: puestas en el entorno
# del gestor de systemd cambiaban el modelo del servicio sin que se viera desde fuera, porque /v1/models da el mismo
# nombre para todas las variantes (2026-11-23).
if [[ ${1:-} != elegir ]]; then
  for _v in STRATA_MODEL MODELO_DIR STRATA_FAMILIA STRATA_MEMORIA; do
    [[ -z ${!_v:-} ]] || echo "aviso: $_v=${!_v} manda sobre elegido.yaml sólo en esta carga (si quedó en el gestor de systemd: systemctl --user unset-environment $_v)" >&2
  done
fi
# La copia de la llave para los clientes (Pixel exige un fichero 600); la del contenedor es 644 porque su
# root no tiene CAP_DAC_OVERRIDE y no leería un fichero ajeno con 600.
LLAVE_CLIENTE=$HOME/.config/ariz/llaves/strata.key
RED=strata-sin-red
# 55g, el techo de la caja ariz-inferencia.slice (runtime.yaml de ariz-core, topes_de_memoria.caja_de_inferencia):
# el contenedor entra en ella con --cgroup-parent, así que nunca pasa de lo que la caja deja a todos los motores.
# Menos, para medir; más, nunca.
MEMORIA=${STRATA_MEMORIA:-55g}
[[ $MEMORIA =~ ^[0-9]+g$ ]] && (( ${MEMORIA%g} >= 8 && ${MEMORIA%g} <= 55 )) ||
  { echo "STRATA_MEMORIA de 8g a 55g: $MEMORIA" >&2; exit 2; }
# La familia que Strata lee (FAMILY): qwen; coder para Flash Next Coder; inkling-2-mini, cuyos pesos son un .strata.
FAMILIA=${STRATA_FAMILIA:-qwen}
[[ -n ${STRATA_FAMILIA:-} || -z $FAMILIA_ELEGIDA ]] || FAMILIA=$FAMILIA_ELEGIDA
[[ $FAMILIA =~ ^[a-z0-9_-]+$ ]] || { echo "STRATA_FAMILIA no válida: $FAMILIA" >&2; exit 2; }
# 262,144 = el contexto nativo de Flash Next, el peldaño nativo-262k de Pixel; otra familia lo declara en el elegido.
CONTEXTO=${STRATA_CONTEXTO:-262144}
[[ -n ${STRATA_CONTEXTO:-} || -z $CONTEXTO_ELEGIDO ]] || CONTEXTO=$CONTEXTO_ELEGIDO
[[ $CONTEXTO =~ ^[0-9]+$ ]] || { echo "STRATA_CONTEXTO no es un número: $CONTEXTO" >&2; exit 2; }
SALIDA_MAX=32768
PUERTO=${STRATA_PUERTO:-8081}
REPOSO=${STRATA_REPOSO:-5min}   # el modelo reside 5 minutos sin uso
CARGA_S=${STRATA_CARGA_S:-1200}   # lo que se espera a que el motor responda al cargar
RESERVA_MIB=${STRATA_RESERVA_MIB:-1152}   # la que se pide a Strata para que queden 768 MiB libres
# IQ3_S sirve la configuración que ganó en su banco (/mnt/ssd/bancos/iq3_s-20261128/RESULTADOS.md): la tabla engram
# Q8_0 de su carpeta, KV de 8 bits, 32,768 de KV residente en la gráfica y DFlash2 con el vocabulario latino.
TABLA_Q8=Qwen3.8-Flash-Next-engram-Q8_0.gguf_file
SET_DE_FABRICA="vram-reserve-mib=$RESERVA_MIB"
# Qwen4-35B-A3B (familia qwen4-35b-a3b, el GGUF UD-Q4_K_XL de Unsloth) sirve con los valores de Strata: KV int8, reserva
# de 512 MiB, caché de expertos auto y su borrador MTP en auto; es lo medido en /mnt/ssd/bancos/strata0227-qwen4-20261204.
qwen4() { [[ $FAMILIA == qwen4-* ]]; }
qwen4 && SET_DE_FABRICA=""
if [[ $CUANT == IQ3_S ]]; then
  SET_DE_FABRICA+=" kv=int8 kv-resident=32768 kv-grow=off STRATA_RESIDENT_HEADROOM_GIB=2 STRATA_SSD_GBPS=1.8"
  if [[ -s $MODELO/$TABLA_Q8 ]]; then SET_DE_FABRICA+=" ple-gguf=/models/$TABLA_Q8"
  else echo "aviso: falta $TABLA_Q8 en $MODELO; IQ3_S carga la tabla IQ4_NL de sus pesos" >&2; fi
fi
# El borrador que adivina tokens y el modelo comprueba (drafting de Strata). mtp: la capa MTP del modelo, en
# $DATOS/Strata-data/mtp; con Q2_0 a 262,144 da decode +16 a +41 %, el mismo prefill y 847 MiB libres
# (integrations/ariz/README.md). off: sin borrador, el de por defecto salvo en IQ3_S (acta de las eliminatorias).
# auto: el que elige Strata, DFlash2 con un pack nativo como el de IQ3_S; con el de Q2_0 no corre («needs a native
# pack»). Sin la capa, Strata arranca igual, sin
# borrador, y `poner_borrador` lo avisa. También se pide con la palabra `borrador=mtp|off` dentro de STRATA_SET, que
# manda sobre la variable y no llega a Strata: así una medida que sólo pasa STRATA_SET lo activa sólo para ella, y la
# carga siguiente sin la palabra vuelve el preset a off.
SET=${STRATA_SET:-$SET_DE_FABRICA}
if [[ $CUANT == IQ3_S ]]; then BORRADOR=${STRATA_BORRADOR:-auto}; else BORRADOR=${STRATA_BORRADOR:-off}; fi
read -ra _palabras <<< "$SET"; _resto=()
for _w in "${_palabras[@]}"; do
  case $_w in borrador=*) BORRADOR=${_w#borrador=} ;; *) _resto+=("$_w") ;; esac
done
SET="${_resto[*]}"; [[ -n $SET ]] || SET=$SET_DE_FABRICA
[[ $BORRADOR =~ ^(mtp|off|auto)$ ]] || { echo "STRATA_BORRADOR sólo mtp, off o auto: $BORRADOR" >&2; exit 2; }

comun=(--gpus all --ulimit memlock=-1:-1 --shm-size 2g --stop-timeout 120
       --cap-drop ALL --security-opt no-new-privileges --pids-limit 4096
       --memory "$MEMORIA" --memory-swap "$MEMORIA" --cgroup-parent ariz-inferencia.slice
       -v "$MODELO":/models:ro -v "$DATOS":/data
       -e MODEL_PATH=/models -e FAMILY="$FAMILIA" -e MODEL="$CUANT" -e CONTEXT="$CONTEXTO" -e PARALLEL=1
       -e API_KEY_FILE=/data/api_key -e TUNE=skip
       -e STRATA_SET="$SET")
[[ $CUANT != IQ3_S ]] || comun+=(-e DRAFT_VOCAB=latin)
# Una familia empaquetada guarda sus ajustes en su propio preset: el «docker» de Flash Next lleva kv=int8, que el
# motor de Inkling rechaza («unknown --kv value»), y lo que ella guardase pisaría el de Flash Next. Qwen4 también.
[[ $FAMILIA != inkling-* ]] || comun+=(-e PRESET="docker-$FAMILIA")
qwen4 && comun+=(-e PRESET="docker-$FAMILIA" -e KV=int8 -e VISION=off)

# Espera a que `url` responda /models con un modelo cargado (el criterio del healthcheck de la imagen, sin
# su intervalo de 30 s) y comprueba el n_ctx y la salida por defecto. La llave no pasa por la línea de órdenes y se
# relee en cada intento: quien despierta puede leer la copia del cliente antes de que `motor` la reinstale desde el
# volumen, y entonces todo era 401 en silencio hasta vencer el plazo (1,200 s, banco del 2026-11-17). Tres 401
# seguidos son un fallo claro, no un plazo vencido.
esperar_modelos() {  # url llave plazo_s [contenedor que debe seguir vivo y configurar la salida]
  python3 - "$1" "$2" "$3" "$CONTEXTO" "$SALIDA_MAX" "${4:-}" <<'PY'
import http.client
import json
from pathlib import Path
import subprocess
import sys
import time
from urllib.parse import urlsplit

url, archivo_llave, plazo, contexto, salida, vivo = sys.argv[1:]
destino = urlsplit(url)
plazo, contexto, salida = float(plazo), int(contexto), int(salida)


class Respuesta(OSError):
    def __init__(self, codigo, ruta):
        super().__init__(f"HTTP {codigo} en {ruta}")
        self.codigo = codigo


def leer_llave():
    # Sin la copia del cliente (la primera vez, o borrada) se llama igual: la conexión es la que levanta el
    # servicio, y `motor` la deja escrita antes de cargar. Esperarla aquí sería esperar para siempre.
    try:
        return Path(archivo_llave).read_text().strip()
    except FileNotFoundError:
        return ""


def pedir(ruta, timeout, llave, datos=None):
    cabeceras = {"Content-Type": "application/json"}
    if llave:
        cabeceras["Authorization"] = "Bearer " + llave
    con = http.client.HTTPConnection(destino.hostname, destino.port, timeout=timeout)
    try:
        con.request("GET" if datos is None else "POST", ruta,
                    None if datos is None else json.dumps(datos),
                    cabeceras)
        respuesta = con.getresponse()
        if respuesta.status != 200:
            raise Respuesta(respuesta.status, ruta)
        return json.load(respuesta)
    finally:
        con.close()


t0, rechazos = time.monotonic(), 0
while True:
    restante = plazo - (time.monotonic() - t0)
    if restante <= 0:
        sys.exit(f'Strata no respondió en {plazo:.0f} s')
    llave = leer_llave()
    try:
        modelos = pedir(destino.path + '/models', min(restante, 5) if vivo else restante, llave).get('data') or []
        rechazos = 0
    except Respuesta as e:
        modelos = []
        # Un 401 sin llave también cuenta: si el servicio ya estaba despierto, `motor` no vuelve a correr y la
        # copia no aparece sola (revisión de Codex del 2026-11-24, C1: 1,200 intentos sin llave y 20 min de espera).
        rechazos = rechazos + 1 if e.codigo == 401 else 0
        if rechazos >= 3 and not llave:
            sys.exit(f'Strata pide llave y no hay copia en {archivo_llave} (401): el servicio ya estaba despierto')
        if rechazos >= 3:
            sys.exit(f'Strata rechaza la llave de {archivo_llave} (401): no es la del volumen que sirve')
    except (OSError, ValueError, http.client.HTTPException):
        modelos = []
        rechazos = 0
    if modelos:
        n = (modelos[0].get('meta') or {}).get('n_ctx')
        if n != contexto:
            sys.exit(f'Strata informa n_ctx {n}; se esperaba {contexto}')
        try:
            ajustes = pedir('/settings', 5, leer_llave()).get('defaults') or {}
            if vivo and ajustes.get('max_tokens') != salida:
                ajustes = pedir('/settings', 5, leer_llave(), {'defaults': {**ajustes, 'max_tokens': salida}})['defaults']
        except (OSError, ValueError, KeyError, http.client.HTTPException) as exc:
            sys.exit(f'No se pudieron comprobar los ajustes de salida de Strata: {exc}')
        if ajustes.get('max_tokens') != salida:
            sys.exit(f"Strata informa salida por defecto {ajustes.get('max_tokens')}; se esperaba {salida}")
        print(f'Strata responde en {time.monotonic() - t0:.1f} s; n_ctx {n}; salida por defecto {salida}')
        sys.exit(0)
    if vivo:
        e = subprocess.run(['docker', 'inspect', '-f', '{{.State.Running}}', vivo], capture_output=True, text=True)
        if e.stdout.strip() != 'true':
            sys.exit('el contenedor de Strata se paró al cargar')
    time.sleep(1)
PY
}

# La imagen no tiene variable para el borrador: se escribe en el preset «docker» (de root, dentro de $DATOS) antes
# de cada carga, con un contenedor sin red ni capacidades. Si el preset aún no existe, la primera carga lo crea.
poner_borrador() {
  docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges -v "$DATOS":/data \
    --entrypoint /opt/strata/terminal/python/bin/python3 "$IMAGEN" -c '
import json, os, sys
b, p = sys.argv[1], "/data/config/strata/launch-presets/docker.json"
v = None if b == "auto" else b
if os.path.exists(p):
    d = json.load(open(p))
    if d.get("drafting") != v:
        d["drafting"] = v
        json.dump(d, open(p, "w"), indent=2)
if b == "mtp" and not os.path.isdir("/data/Strata-data/mtp/rt"):
    print("aviso: no está la capa MTP (Strata-data/mtp/rt); Strata arranca sin borrador (strata.sh importar-mtp)", file=sys.stderr)
' "$BORRADOR"
}

# La carpeta del modelo tiene que ser la de esa variante, mirada por su destino real:
# qwen3.8-flash-next-gsq-rco-[<familia>-][<sufijo>-]<cuant>. Así un MODELO_DIR o un enlace equivocados no cargan otros
# pesos con el nombre, el pack o la marca de una variante (revisión de Codex del 2026-11-24, C2).
carpeta_esperada() {
  if empaquetada; then echo "$FAMILIA-strata-${CUANT,,}"; return; fi
  if qwen4; then echo "$FAMILIA-${CUANT,,}"; return; fi
  local f=""; [[ $FAMILIA != qwen ]] && f="$FAMILIA-"
  echo "qwen3.8-flash-next-gsq-rco-$f${SUFIJO:+$SUFIJO-}${CUANT,,}"
}
empaquetada() { [[ $FAMILIA == inkling-* ]]; }   # pesos en un .strata que ya es su pack: ni GGUF ni `preparar`
modelo_casa() {
  local real; real=$(basename -- "$(readlink -f -- "$MODELO")")
  [[ $real == "$(carpeta_esperada)" ]] || {
    echo "$MODELO lleva a $real, no a $(carpeta_esperada): no son los pesos de $VARIANTE con familia $FAMILIA" >&2; exit 2; }
}

# Las dos partes GGUF tienen que estar y no vacías. Las de Q2_0 se conocen por su nombre: una carpeta de Q2_0 con
# otras partes tampoco pasa (C2).
PARTE_Q2_0=Qwen3.8-Flash-Next-GSQ-RCO-Q2_0-00002-of-00002.gguf
pesos_presentes() {
  local primero
  if empaquetada; then
    for primero in "$MODELO"/*-"$CUANT".strata; do [[ -s $primero ]] && return; done
    echo "Falta el .strata de $VARIANTE en $MODELO: el modelo no está entero" >&2; return 2
  fi
  if [[ $VARIANTE == Q2_0 && $FAMILIA == qwen && ! -s $MODELO/$PARTE_Q2_0 ]]; then
    echo "$MODELO no tiene $PARTE_Q2_0: el modelo no está entero" >&2; return 2
  fi
  for primero in "$MODELO"/*-00001-of-00002.gguf; do
    [[ -s $primero && -s ${primero%-00001-of-00002.gguf}-00002-of-00002.gguf ]] && return
  done
  echo "Faltan los dos fragmentos GGUF de $VARIANTE en $MODELO: el modelo no está entero" >&2
  return 2
}

pack_preparado() {
  empaquetada && return
  [[ -f $PREPARADO ]] || { echo "Strata ($VARIANTE) sin preparar: 'bash $0 preparar', a mano (necesita red)." >&2; return 2; }
  [[ -z $SUFIJO || -f $PREPARADO_PROPIO ]] || { echo "Strata ($VARIANTE): falta $PREPARADO_PROPIO en su volumen." >&2; return 2; }
}

comprobar() {
  modelo_casa
  pesos_presentes || exit 2
  [[ $(docker info 2>/dev/null) == *nvidia* ]] || { echo "Falta NVIDIA Container Toolkit" >&2; exit 1; }
  mkdir -p "$DATOS"; chmod 777 "$DATOS"   # la escribe el usuario del contenedor, cuyo uid no es el tuyo
  [[ -s $DATOS/api_key ]] || { openssl rand -hex 24 > "$DATOS/api_key"; chmod 644 "$DATOS/api_key"; }
  docker network inspect "$RED" >/dev/null 2>&1 || docker network create --internal "$RED" >/dev/null
  [[ $(docker network inspect -f '{{.Internal}}' "$RED") == true ]] || { echo "$RED tiene salida a internet" >&2; exit 1; }
}

case "${1:-}" in
  elegir)
    [[ $# -ge 2 && $# -le 4 && $2 =~ ^(UD-)?[A-Z0-9_]+(-[0-9]+)?(\.[a-z0-9-]+)?$ && ${3:-qwen} =~ ^[a-z0-9_-]+$ && ${4:-262144} =~ ^[0-9]+$ ]] ||
      { echo "uso: $0 elegir <VARIANTE> [FAMILIA [CONTEXTO]]" >&2; exit 2; }
    # Primero se valida, que sólo lee: una selección rechazada no crea ni el cerrojo ni la carpeta del estado
    # (revisión de Codex del 2026-12-01, C4).
    FAMILIA=${3:-qwen}; CONTEXTO=${4:-262144}
    variante_de_carga "$2"
    MODELO=$HOME/$MODELOS_BASE/$(carpeta_esperada)
    modelo_casa
    pesos_presentes
    pack_preparado
    pack=$DATOS/Strata-data/packs/${CUANT,,}
    qwen4 && pack=$DATOS/Strata-data/packs/$FAMILIA-${CUANT,,}
    empaquetada || [[ -s $pack/dense.bin && -s $pack/index.txt && ( -s $pack/experts.bin || -s $pack/native_experts.txt ) ]] || {
      echo "El pack de $VARIANTE está incompleto en $pack" >&2; exit 2; }
    # Un cerrojo serializa `elegir` desde aquí (escribir, despertar y, si falla, deshacer): sin él, la vuelta atrás de
    # un despertar fallido pisaba la elección de otro `elegir` ya confirmada (revisión de Codex del 2026-11-28, C1). Se
    # suelta al salir el proceso; el despertar hijo no lo hereda (9>&-). La espera cubre una carga entera.
    mkdir -p -- "$(dirname -- "$ELEGIDO")"
    exec 9>>"$ELEGIDO.lock"
    flock -w "$((CARGA_S + 60))" 9 || { echo "Otro 'elegir' no terminó a tiempo: no se cambia el elegido." >&2; exit 1; }
    # Se guarda el vivo anterior, o su ausencia: si el despertar falla, la elección vuelve a como estaba.
    previo=""; [[ ! -f $ELEGIDO ]] || { previo=$(mktemp "$ELEGIDO.previo.XXXXXX"); cp -p -- "$ELEGIDO" "$previo"; }
    # Una sustitución atómica permite que motor y otros clientes lean cualquiera de las dos selecciones completas.
    python3 - "$ELEGIDO" "$VARIANTE" "$MODELO" "$FAMILIA" "$CONTEXTO" <<'PY' || { [[ -z $previo ]] || rm -f -- "$previo"; exit 1; }
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

import yaml

destino = Path(sys.argv[1])
carpeta = Path(sys.argv[3])
if carpeta.is_relative_to(Path.home()):
    carpeta = carpeta.relative_to(Path.home())
with NamedTemporaryFile(mode="w", encoding="utf-8", dir=destino.parent, delete=False) as archivo:
    temporal = Path(archivo.name)
    try:
        datos = {"variante": sys.argv[2], "carpeta": str(carpeta)}
        if (sys.argv[4], sys.argv[5]) != ("qwen", "262144"):   # Flash Next deja el fichero de siempre
            datos.update(familia=sys.argv[4], contexto=int(sys.argv[5]))
        yaml.safe_dump(datos, archivo, sort_keys=False)
        archivo.flush()
        os.fchmod(archivo.fileno(), 0o644)
        os.fsync(archivo.fileno())
        os.replace(temporal, destino)
    finally:
        temporal.unlink(missing_ok=True)
PY
    printf 'Elegido %s %s\n' "$VARIANTE" "$MODELO"
    estado=$(systemctl --user show ariz-strata.service --property=ActiveState --value 2>/dev/null) || estado=desconocido
    case $estado in
      inactive|failed)
        if ! bash "$0" despertar 9>&-; then
          if [[ -n $previo ]]; then mv -f -- "$previo" "$ELEGIDO"; else rm -f -- "$ELEGIDO"; fi
          echo "El despertar con $VARIANTE falló: queda el elegido anterior ($(bash "$0" elegido 2>&1))." >&2; exit 1
        fi ;;
      *) echo "Servicio activo o estado no disponible ($estado). El elegido se aplicará en la siguiente carga." ;;
    esac
    [[ -z $previo ]] || rm -f -- "$previo" ;;

  borrar)
    parar
    docker run --rm --network none --entrypoint sh -v "$DATOS":/data "$IMAGEN" -c 'rm -rf /data/* /data/.[!.]*' || true
    docker network rm "$RED" 2>/dev/null || true; docker image rm "$IMAGEN" 2>/dev/null || true
    rmdir "$DATOS"; rm -f "$LLAVE_CLIENTE"; echo "Strata borrado: imagen, red y $DATOS" ;;

  preparar)   # fase 1, a mano: la única con red
    [[ -f $PREPARADO && -f $PREPARADO_PROPIO ]] && { echo "Ya preparado ($PREPARADO)."; exit 0; }
    systemctl --user stop ariz-strata.service 2>/dev/null || true
    comprobar; parar; tomar_grafica
    echo "Preparando (con red, sin puertos). Puede tardar; progreso: docker logs -f $NOMBRE"
    docker run -d --name "$NOMBRE" "${comun[@]}" "$IMAGEN" >/dev/null
    for _ in $(seq 1 1080); do   # hasta 90 minutos
      e=$(docker inspect -f '{{.State.Health.Status}} {{.State.Running}}' "$NOMBRE" 2>/dev/null || echo "fuera false")
      [[ $e == "healthy true" ]] && break
      [[ $e == *false ]] && { docker logs --tail 40 "$NOMBRE"; parar; exit 1; }
      sleep 5
    done
    [[ $e == "healthy true" ]] || { echo "La preparación no terminó en 90 minutos." >&2; parar; exit 1; }
    touch "$PREPARADO_PROPIO" "$PREPARADO"; parar; echo "Preparado. El servicio ya puede servirlo." ;;

  motor)   # ExecStartPre de ariz-strata.service: sirve sin red y espera a que responda
    comprobar
    pack_preparado
    install -d -m 700 "$(dirname "$LLAVE_CLIENTE")"
    install -m 600 "$DATOS/api_key" "$LLAVE_CLIENTE"
    parar
    tomar_grafica
    qwen4 || poner_borrador
    docker run -d --name "$NOMBRE" --network "$RED" "${comun[@]}" "$IMAGEN" >/dev/null
    IP=$(docker inspect -f "{{(index .NetworkSettings.Networks \"$RED\").IPAddress}}" "$NOMBRE")
    echo "$IP" > "$DATOS/ip"
    esperar_modelos "http://$IP:8080/v1" "$LLAVE_CLIENTE" "$CARGA_S" "$NOMBRE" || { docker logs --tail 40 "$NOMBRE"; exit 1; } ;;

  puente)   # ExecStart: pasa las conexiones del socket al motor; sale tras REPOSO sin conexiones o si el motor muere
    IP=$(docker inspect -f "{{(index .NetworkSettings.Networks \"$RED\").IPAddress}}" "$NOMBRE")
    [[ -n $IP ]] || { echo "el motor no tiene IP en $RED" >&2; exit 1; }
    # systemd entrega el socket a este pid; el proxy lo acepta sólo si LISTEN_PID es el suyo.
    ( export LISTEN_PID=$BASHPID; exec /usr/lib/systemd/systemd-socket-proxyd --exit-idle-time="$REPOSO" "$IP:8080" ) &
    proxy=$!
    docker wait "$NOMBRE" >/dev/null 2>&1 &
    vigia=$!
    rc=0; wait -n "$proxy" "$vigia" || rc=$?
    if kill -0 "$proxy" 2>/dev/null; then
      kill "$proxy"
      echo "el motor de Strata se paró solo; su estado y su log, antes de que el servicio lo retire:" >&2
      docker inspect -f 'OOMKilled={{.State.OOMKilled}} ExitCode={{.State.ExitCode}}' "$NOMBRE" >&2 || true
      docker logs --tail 40 "$NOMBRE" >&2 || true
      exit 1
    fi
    kill "$vigia" 2>/dev/null || true
    echo "Strata en reposo tras $REPOSO sin conexiones; se descarga."; exit "$rc" ;;

  importar-mtp)   # a mano, una vez: la capa MTP preparada (unos 6.5 GB) entra en $DATOS, sin red y la fuente en sólo lectura
    origen=${2:?uso: $0 importar-mtp <carpeta mtp preparada, con rt/>}
    [[ -d $origen/rt ]] || { echo "$origen no tiene rt/: no es una capa MTP preparada" >&2; exit 1; }
    comprobar
    docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges \
      -v "$(realpath "$origen")":/origen:ro -v "$DATOS":/data --entrypoint sh "$IMAGEN" -c \
      '[ -d /data/Strata-data/mtp/rt ] && { echo "ya hay capa MTP en Strata-data/mtp" >&2; exit 1; }
       mkdir -p /data/Strata-data/mtp && cp -r --preserve=mode,timestamps /origen/. /data/Strata-data/mtp/ && rm -f /data/Strata-data/mtp/.mtp_fetch.lock && du -sh /data/Strata-data/mtp'
    echo "Capa MTP importada; la usa la carga con STRATA_BORRADOR=mtp (por defecto, off, no se usa)." ;;

  despertar)   # desde fuera, como un cliente: la primera petición carga el modelo
    # Sin la copia del cliente y con el volumen ya preparado, se repone como hace `motor`: si el servicio ya
    # estaba despierto, `motor` no vuelve a correr (C1).
    if [[ ! -s $LLAVE_CLIENTE && -s $DATOS/api_key ]]; then
      install -d -m 700 "$(dirname "$LLAVE_CLIENTE")"; install -m 600 "$DATOS/api_key" "$LLAVE_CLIENTE"
    fi
    esperar_modelos "http://127.0.0.1:$PUERTO/v1" "$LLAVE_CLIENTE" "$CARGA_S"
    # Qué sirve de verdad: la imagen, los pesos y el volumen montados (lo anota quien despierta).
    i=$(docker inspect -f '{{.Config.Image}}' "$NOMBRE" 2>/dev/null || true)
    m=$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/models"}}{{.Source}}{{end}}{{end}}' "$NOMBRE" 2>/dev/null || true)
    d=$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Source}}{{end}}{{end}}' "$NOMBRE" 2>/dev/null || true)
    if [[ -n $m ]]; then
      f=$( (cd "$m" 2>/dev/null && stat -L -c '%n %s %i' -- *.gguf 2>/dev/null | tr '\n' ';') || true)
      echo "montado: imagen=$i /models=$m ($f) /data=$d"
    fi ;;

  *) echo "uso: $0 {elegido|elegir VARIANTE|preparar|importar-mtp DIR|despertar|parar|borrar|motor|puente}" >&2; exit 2 ;;
esac
