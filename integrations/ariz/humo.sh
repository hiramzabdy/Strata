#!/bin/bash
# La prueba de humo del lanzador con el modelo real, repetible por quien revise. Toma el cerrojo de la gráfica, para
# el socket y el servicio vivos (los devuelve al salir, pase lo que pase), carga el motor en frío con ESTE lanzador y
# le hace N llamadas con una herramienta. Pasa si carga en menos de 60 s y todas las llamadas traen una llamada a la
# herramienta bien formada. Usa el volumen y la imagen del servicio; no baja nada y no abre red.
#
#   bash integrations/ariz/humo.sh [N=20]
set -euo pipefail
AQUI=$(cd "$(dirname "$0")" && pwd)
N=${1:-20}
CERROJO=$HOME/.local/state/ariz/banco-modelos-20261117/gpu.lock
exec 9>"$CERROJO"; flock 9
devolver() {
  bash "$AQUI/strata.sh" parar || true
  systemctl --user start ariz-strata.socket || true
}
trap devolver EXIT
systemctl --user stop ariz-strata.socket ariz-strata.service 2>/dev/null || true
bash "$AQUI/strata.sh" parar
t0=$(date +%s.%N)
bash "$AQUI/strata.sh" motor
t1=$(date +%s.%N)
IP=$(cat "$HOME/.local/share/ariz/strata-datos/ip")
python3 - "$IP" "$HOME/.config/ariz/llaves/strata.key" "$N" "$(echo "$t1 - $t0" | bc)" <<'PY'
import json, sys, time, urllib.request
ip, llave, n, frio = sys.argv[1], open(sys.argv[2]).read().strip(), int(sys.argv[3]), float(sys.argv[4])
base = f"http://{ip}:8080/v1"
cab = {"Authorization": f"Bearer {llave}", "Content-Type": "application/json"}
def pedir(ruta, cuerpo=None):
    pet = urllib.request.Request(base + ruta, data=json.dumps(cuerpo).encode() if cuerpo else None, headers=cab)
    with urllib.request.urlopen(pet, timeout=300) as r:
        return json.load(r)
modelo = pedir("/models")["data"][0]["id"]
herr = [{"type": "function", "function": {"name": "sumar", "description": "Suma dos enteros.",
         "parameters": {"type": "object", "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}},
                        "required": ["a", "b"]}}}]
bien, tps = 0, []
for i in range(n):
    a, b = 17 + i, 25 * (i + 1)
    t = time.monotonic()
    r = pedir("/chat/completions", {"model": modelo, "tools": herr, "max_tokens": 2048,
                                    "messages": [{"role": "user", "content": f"Usa la herramienta sumar con a={a} y b={b}."}]})
    dt = time.monotonic() - t
    try:
        llamada = r["choices"][0]["message"]["tool_calls"][0]["function"]
        args = json.loads(llamada["arguments"])
        ok = llamada["name"] == "sumar" and args == {"a": a, "b": b}
    except Exception:
        ok = False
    bien += ok
    sal = (r.get("usage") or {}).get("completion_tokens") or 0
    if sal and dt > 0:
        tps.append(sal / dt)
print(json.dumps({"modelo": modelo, "frio_s": round(frio, 1), "llamadas": n, "bien_formadas": bien,
                  "tokens_por_s_medio": round(sum(tps) / len(tps), 1) if tps else None}, ensure_ascii=False))
sys.exit(0 if frio < 60 and bien == n else 1)
PY
