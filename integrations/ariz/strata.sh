#!/bin/bash
# Strata: el servidor local de Qwen 3.8 Flash Next (Q2_0 de ISTA-DASLab) en la PC, aislado en Docker.
#
# Lo arranca un servicio de usuario que declara ariz-core, en espera: `ariz-strata.socket` escucha en 127.0.0.1:8081 desde que
# arranca la sesión, sin modelo; la primera conexión levanta `ariz-strata.service`, que carga el motor
# (`motor`) y tiende el puente (`puente`); tras STRATA_REPOSO sin conexiones el puente sale, el servicio para
# el contenedor (`parar`) y la memoria vuelve al sistema. Strata viene de una fuente sin acreditar: nada
# afloja su encierro.
#
#   bash integrations/ariz/strata.sh preparar    # sólo la primera vez y a mano: prepara el pack (con red, sin puertos)
#   bash integrations/ariz/strata.sh importar-mtp DIR   # una vez y a mano: copia la capa MTP ya preparada (sin red)
#   bash integrations/ariz/strata.sh despertar   # carga el modelo si dormía y espera su respuesta; dice qué sirve
#   bash integrations/ariz/strata.sh parar       # para el contenedor (el servicio lo hace solo en reposo)
#   bash integrations/ariz/strata.sh borrar      # además borra imagen, red y datos
#   motor | puente                     # los usa ariz-strata.service; no se llaman a mano
#
# Requisito previo, una vez y con sudo: NVIDIA Container Toolkit.
#
# Qué aísla (lo fija integrations/ariz/test_strata_sh.py):
#   - imagen fijada por digest (0.2.20-cuda13, publicada en ghcr.io por el repositorio Niko1221/Strata);
#   - un solo modelo, Q2_0, montado en SÓLO LECTURA; la carpeta personal no se monta; sólo se escribe en
#     $HOME/.local/share/ariz/strata-datos (el «pack» que prepara Strata, unos 38 GB, y su capa MTP);
#   - sin capacidades de Linux, sin escalar privilegios, con tope de procesos y de memoria (46 GB sin swap: deja
#     siempre 16 GB al sistema) y 768 MiB de gráfica libres de verdad, como recomienda Strata (aviso #2065):
#     Strata aplica su reserva al planear la caché de expertos y lo que asigna después se come parte, así que
#     RESERVA_MIB va por encima de 768 lo justo para que nvidia-smi marque 768 libres (integrations/ariz/README.md);
#   - «preparar»: con red, porque Strata baja de huggingface.co lo que le falte para el pack; ningún puerto se
#     publica, al terminar se para, y el servicio nunca la hace. La capa MTP se trae ya preparada (una carpeta
#     Strata-data/mtp) con «importar-mtp», sin red (integrations/ariz/README.md);
#   - servir: en una red interna de Docker sin salida a internet; sólo esta PC llega a su IP, y el único
#     puerto del anfitrión es el loopback del socket, con llave (Authorization: Bearer).
set -euo pipefail

IMAGEN=${STRATA_IMAGEN:-ghcr.io/niko1221/strata@sha256:ca61966471c97478f02a519386bdae1636c853705baffc413a6a4d92f82718d7}
# Otra imagen sólo para medir o para volver atrás, y siempre de Niko1221/Strata por digest.
[[ $IMAGEN =~ ^ghcr\.io/niko1221/strata@sha256:[0-9a-f]{64}$ ]] || { echo "STRATA_IMAGEN no fijada por digest: $IMAGEN" >&2; exit 2; }
# Un solo modelo (2026-11-23): las demás variantes se borraron y su elección por el entorno del gestor de systemd
# era invisible desde fuera (/v1/models daba el mismo nombre para todas). Si una variable de entonces quedó en el
# entorno, se avisa y no se usa.
for _v in STRATA_MODEL MODELO_DIR STRATA_FAMILIA STRATA_MEMORIA; do
  [[ -z ${!_v:-} ]] || echo "aviso: $_v=${!_v} ya no se usa: Strata sirve sólo Q2_0 (systemctl --user unset-environment $_v)" >&2
done
MODELO=$HOME/.local/share/ariz/modelos/qwen3.8-flash-next-gsq-rco-q2_0
DATOS=$HOME/.local/share/ariz/strata-datos
PREPARADO=$DATOS/.preparado
# La copia de la llave para los clientes (Pixel exige un fichero 600); la del contenedor es 644 porque su
# root no tiene CAP_DAC_OVERRIDE y no leería un fichero ajeno con 600.
LLAVE_CLIENTE=$HOME/.config/ariz/llaves/strata.key
RED=strata-sin-red
NOMBRE=strata-banco
MEMORIA=46g   # 62 GB de la PC menos los 16 del sistema, sin swap
# 262,144 = el contexto nativo de Flash Next, el peldaño nativo-262k de Pixel.
CONTEXTO=${STRATA_CONTEXTO:-262144}
[[ $CONTEXTO =~ ^[0-9]+$ ]] || { echo "STRATA_CONTEXTO no es un número: $CONTEXTO" >&2; exit 2; }
PUERTO=${STRATA_PUERTO:-8081}
REPOSO=${STRATA_REPOSO:-5min}   # el modelo reside 5 minutos sin uso
CARGA_S=${STRATA_CARGA_S:-1200}   # lo que se espera a que el motor responda al cargar
RESERVA_MIB=${STRATA_RESERVA_MIB:-1152}   # la que se pide a Strata para que queden 768 MiB libres
# El borrador que adivina tokens y el modelo comprueba (drafting de Strata). mtp: la capa MTP del modelo, en
# $DATOS/Strata-data/mtp; con Q2_0 a 262,144 da decode +16 a +41 %, el mismo prefill y 847 MiB libres
# (integrations/ariz/README.md). off, el de por defecto y el del servicio: sin borrador (acta de las eliminatorias,
# 2026-11-17). DFlash2 no corre con este pack («needs a native pack»). Sin la capa, Strata arranca igual, sin
# borrador, y `poner_borrador` lo avisa. También se pide con la palabra `borrador=mtp|off` dentro de STRATA_SET, que
# manda sobre la variable y no llega a Strata: así una medida que sólo pasa STRATA_SET lo activa sólo para ella, y la
# carga siguiente sin la palabra vuelve el preset a off.
SET=${STRATA_SET:-vram-reserve-mib=$RESERVA_MIB}
BORRADOR=${STRATA_BORRADOR:-off}
read -ra _palabras <<< "$SET"; _resto=()
for _w in "${_palabras[@]}"; do
  case $_w in borrador=*) BORRADOR=${_w#borrador=} ;; *) _resto+=("$_w") ;; esac
done
SET="${_resto[*]}"; [[ -n $SET ]] || SET=vram-reserve-mib=$RESERVA_MIB
[[ $BORRADOR == mtp || $BORRADOR == off ]] || { echo "STRATA_BORRADOR sólo mtp u off: $BORRADOR" >&2; exit 2; }

comun=(--gpus all --ulimit memlock=-1:-1 --shm-size 2g --stop-timeout 120
       --cap-drop ALL --security-opt no-new-privileges --pids-limit 4096
       --memory "$MEMORIA" --memory-swap "$MEMORIA"
       -v "$MODELO":/models:ro -v "$DATOS":/data
       -e MODEL_PATH=/models -e FAMILY=qwen -e MODEL=Q2_0 -e CONTEXT="$CONTEXTO" -e PARALLEL=1
       -e API_KEY_FILE=/data/api_key -e TUNE=skip
       -e STRATA_SET="$SET")

# Espera a que `url` responda /models con un modelo cargado (el criterio del healthcheck de la imagen, sin
# su intervalo de 30 s). Imprime los segundos y el n_ctx. La llave no pasa por la línea de órdenes y se relee
# en cada intento: quien despierta puede leer la copia del cliente antes de que `motor` la reinstale desde el
# volumen, y entonces todo era 401 en silencio hasta vencer el plazo (1,200 s, banco del 2026-11-17). Tres 401
# seguidos son un fallo claro, no un plazo vencido.
esperar_modelos() {  # url llave plazo_s [contenedor que debe seguir vivo]
  python3 - "$@" <<'PY'
import json, subprocess, sys, time, urllib.error, urllib.request
url, fichero, plazo = sys.argv[1], sys.argv[2], float(sys.argv[3])
vivo = sys.argv[4] if len(sys.argv) > 4 else None
t0, rechazos = time.monotonic(), 0
while True:
    restante = plazo - (time.monotonic() - t0)
    if restante <= 0:
        sys.exit(f'Strata no respondió en {plazo:.0f} s')
    try:
        # Sin la copia del cliente (la primera vez, o borrada) se llama igual: la conexión es la que levanta el
        # servicio, y `motor` la deja escrita antes de cargar. Esperarla aquí sería esperar para siempre.
        try:
            with open(fichero) as f:
                llave = f.read().strip()
        except FileNotFoundError:
            llave = ''
        pet = urllib.request.Request(url + '/models', headers={'Authorization': 'Bearer ' + llave} if llave else {})
        with urllib.request.urlopen(pet, timeout=restante if vivo is None else 5) as r:
            datos = json.load(r).get('data') or []
        if datos:
            n = (datos[0].get('meta') or {}).get('n_ctx')
            print(f'Strata responde en {time.monotonic() - t0:.1f} s; contexto {n}')
            sys.exit(0)
        rechazos = 0
    except urllib.error.HTTPError as e:
        # Un 401 sin llave también cuenta: si el servicio ya estaba despierto, `motor` no vuelve a correr y la
        # copia no aparece sola (revisión de Codex del 2026-11-24, C1: 1,200 intentos sin llave y 20 min de espera).
        rechazos = rechazos + 1 if e.code == 401 else 0
        if rechazos >= 3 and not llave:
            sys.exit(f'Strata pide llave y no hay copia en {fichero} (401): el servicio ya estaba despierto')
        if rechazos >= 3:
            sys.exit(f'Strata rechaza la llave de {fichero} (401): no es la del volumen que sirve')
    except Exception:
        rechazos = 0
    if vivo is not None:
        e = subprocess.run(['docker', 'inspect', '-f', '{{.State.Running}}', vivo], capture_output=True, text=True)
        if e.stdout.strip() != 'true':
            sys.exit('el contenedor de Strata se paró al cargar')
    time.sleep(1)
PY
}

parar() { docker stop -t 120 "$NOMBRE" >/dev/null 2>&1 || true; docker rm "$NOMBRE" >/dev/null 2>&1 || true; }

# La imagen no tiene variable para el borrador: se escribe en el preset «docker» (de root, dentro de $DATOS) antes
# de cada carga, con un contenedor sin red ni capacidades. Si el preset aún no existe, la primera carga lo crea.
poner_borrador() {
  docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges -v "$DATOS":/data \
    --entrypoint /opt/strata/terminal/python/bin/python3 "$IMAGEN" -c '
import json, os, sys
b, p = sys.argv[1], "/data/config/strata/launch-presets/docker.json"
if os.path.exists(p):
    d = json.load(open(p))
    if d.get("drafting") != b:
        d["drafting"] = b
        json.dump(d, open(p, "w"), indent=2)
if b == "mtp" and not os.path.isdir("/data/Strata-data/mtp/rt"):
    print("aviso: no está la capa MTP (Strata-data/mtp/rt); Strata arranca sin borrador (strata.sh importar-mtp)", file=sys.stderr)
' "$BORRADOR"
}

# El enlace fijo tiene que llevar a la carpeta de Q2_0 y a sus dos partes por su nombre: un enlace a otros pesos
# cargaría otro modelo bajo el nombre de Q2_0 y las medidas serían de otro (revisión de Codex del 2026-11-24, C2).
CARPETA_Q2_0=qwen3.8-flash-next-gsq-rco-q2_0
PARTE_Q2_0=Qwen3.8-Flash-Next-GSQ-RCO-Q2_0-00002-of-00002.gguf
modelo_casa() {
  local real; real=$(basename "$(readlink -f "$MODELO")")
  [[ $real == "$CARPETA_Q2_0" ]] || { echo "$MODELO lleva a $real, no a $CARPETA_Q2_0: no son los pesos de Q2_0" >&2; exit 2; }
  [[ -f $MODELO/$PARTE_Q2_0 ]] || { echo "$MODELO no tiene $PARTE_Q2_0: el modelo no está entero" >&2; exit 2; }
}

comprobar() {
  modelo_casa
  [[ $(docker info 2>/dev/null) == *nvidia* ]] || { echo "Falta NVIDIA Container Toolkit" >&2; exit 1; }
  mkdir -p "$DATOS"; chmod 777 "$DATOS"   # la escribe el usuario del contenedor, cuyo uid no es el tuyo
  [[ -s $DATOS/api_key ]] || { openssl rand -hex 24 > "$DATOS/api_key"; chmod 644 "$DATOS/api_key"; }
  docker network inspect "$RED" >/dev/null 2>&1 || docker network create --internal "$RED" >/dev/null
  [[ $(docker network inspect -f '{{.Internal}}' "$RED") == true ]] || { echo "$RED tiene salida a internet" >&2; exit 1; }
}

case "${1:-}" in
  parar) parar ;;

  borrar)
    parar
    docker run --rm --network none --entrypoint sh -v "$DATOS":/data "$IMAGEN" -c 'rm -rf /data/* /data/.[!.]*' || true
    docker network rm "$RED" 2>/dev/null || true; docker image rm "$IMAGEN" 2>/dev/null || true
    rmdir "$DATOS"; rm -f "$LLAVE_CLIENTE"; echo "Strata borrado: imagen, red y $DATOS" ;;

  preparar)   # fase 1, a mano: la única con red
    [[ -f $PREPARADO ]] && { echo "Ya preparado ($PREPARADO)."; exit 0; }
    systemctl --user stop ariz-strata.service 2>/dev/null || true
    comprobar; parar
    echo "Preparando (con red, sin puertos). Puede tardar; progreso: docker logs -f $NOMBRE"
    docker run -d --name "$NOMBRE" "${comun[@]}" "$IMAGEN" >/dev/null
    for _ in $(seq 1 1080); do   # hasta 90 minutos
      e=$(docker inspect -f '{{.State.Health.Status}} {{.State.Running}}' "$NOMBRE" 2>/dev/null || echo "fuera false")
      [[ $e == "healthy true" ]] && break
      [[ $e == *false ]] && { docker logs --tail 40 "$NOMBRE"; parar; exit 1; }
      sleep 5
    done
    [[ $e == "healthy true" ]] || { echo "La preparación no terminó en 90 minutos." >&2; parar; exit 1; }
    touch "$PREPARADO"; parar; echo "Preparado. El servicio ya puede servirlo." ;;

  motor)   # ExecStartPre de ariz-strata.service: sirve sin red y espera a que responda
    comprobar
    [[ -f $PREPARADO ]] || { echo "Strata sin preparar: 'bash $0 preparar', a mano (necesita red)." >&2; exit 1; }
    install -d -m 700 "$(dirname "$LLAVE_CLIENTE")"
    install -m 600 "$DATOS/api_key" "$LLAVE_CLIENTE"
    parar
    poner_borrador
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

  *) echo "uso: $0 {preparar|importar-mtp DIR|despertar|parar|borrar|motor|puente}" >&2; exit 2 ;;
esac
