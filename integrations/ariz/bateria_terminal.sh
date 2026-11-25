#!/bin/bash
# La batería de Terminal de upstream, repetible por quien revise: corre dentro de la imagen fijada de Strata (que ya
# trae Textual 8.2.8 y el resto de lo que Terminal importa), sin red, sin capacidades y con el árbol en sólo lectura.
# La imagen no trae pytest: se toma el del anfitrión (puro Python, la misma 3.12), copiado a una carpeta temporal y
# montado en sólo lectura. No baja nada.
#
#   bash integrations/ariz/bateria_terminal.sh [argumentos de pytest]
set -euo pipefail
AQUI=$(cd "$(dirname "$0")/../.." && pwd)
IMAGEN=$(sed -n 's/^IMAGEN=\${STRATA_IMAGEN:-\(ghcr[^}]*\)}$/\1/p' "$AQUI/integrations/ariz/strata.sh")
[[ $IMAGEN =~ ^ghcr\.io/niko1221/strata@sha256:[0-9a-f]{64}$ ]] || { echo "no encuentro la imagen fijada" >&2; exit 2; }
# Once pruebas dependen de lo que la imagen no trae o no deja, no del código (2026-11-25, comprobado una a una):
# git (los controles antiguos se leen de la historia), lspci (las tarjetas), señales a procesos de fuera del
# contenedor (huérfanos y matar al dueño), un motor ya instalado en la imagen (el selector supone que no lo hay) y
# cambiar el dueño de ficheros sin CAP_CHOWN. Correr como el usuario del anfitrión no sirve: la imagen deja /data a root.
FUERA_DE_LA_IMAGEN=(
  tests/terminal/test_docker_files.py::Scripts::test_build_script_exits_zero_after_assembling_a_context
  tests/terminal/test_feed_models.py::OlderControls::test_control_0211_ignores_the_member
  tests/terminal/test_shape_engine.py::OlderControls::test_control_0211_ignores_the_new_members
  tests/terminal/test_shape_engine.py::OlderControls::test_the_control_before_this_one_reads_the_feed_and_does_not_offer_the_model
  tests/terminal/test_install_sh_cards.py::Printed::test_r9700_from_lspci
  tests/terminal/test_install_sh_cards.py::Printed::test_two_a4000
  tests/terminal/test_lifecycle_matrix.py::LifecycleMatrix::test_runtime_owner_killed
  tests/terminal/test_procs.py::Procs::test_an_engine_orphan_of_this_executable_is_found_and_a_live_one_is_not
  tests/terminal/test_runtime.py::RuntimeTests::test_hard_killed_host_child_exits_and_next_start_recovers_private_state
  tests/terminal/test_drafting_selector_q4.py::SmallPacks::test_auto_arguments_point_at_the_converted_pack
  tests/terminal/test_drafting_selector_q4.py::SmallPacks::test_the_engine_must_read_the_pack_before_it_is_used
)
if (( $# == 0 )); then
  set -- tests/terminal; for t in "${FUERA_DE_LA_IMAGEN[@]}"; do set -- "$@" --deselect "$t"; done
fi
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
python3 - "$TMP/pp" <<'PY'
import importlib, shutil, sys
from pathlib import Path
destino = Path(sys.argv[1]); destino.mkdir()
for nombre in ("pytest", "_pytest", "pluggy", "iniconfig", "packaging", "py"):
    m = importlib.import_module(nombre)
    origen = Path(m.__file__)
    if origen.name == "__init__.py":
        shutil.copytree(origen.parent, destino / origen.parent.name)
    else:   # un módulo de un solo fichero, como `py`
        shutil.copy2(origen, destino / origen.name)
print("pytest", importlib.import_module("pytest").__version__)
PY
docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 4096 \
  --read-only --tmpfs /tmp:exec --tmpfs /home/t -e HOME=/home/t -e PYTHONDONTWRITEBYTECODE=1 \
  -e PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 -e PYTHONPATH=/pp \
  -v "$AQUI":/src:ro -v "$TMP/pp":/pp:ro -w /src/terminal \
  --entrypoint /opt/strata/terminal/python/bin/python3 "$IMAGEN" -m pytest -q -p no:cacheprovider "$@"
