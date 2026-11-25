"""El lanzador de Strata para el servicio en espera de Ariz (`ariz-strata.socket` y `.service`, declarados en
ariz-core): sirve el contexto nativo de Flash Next y no afloja nada de su encierro. Sin red ni Docker.

    python3 -m unittest integrations/ariz/test_strata_sh.py
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
SCRIPT = AQUI / "strata.sh"
PIXEL = AQUI.parents[2] / "pixel-agent/contratos"
# 0.2.20-cuda13 (motor 0.1.66), publicada desde 94e1fc4fb de Niko1221/Strata.
DIGEST = "ghcr.io/niko1221/strata@sha256:ca61966471c97478f02a519386bdae1636c853705baffc413a6a4d92f82718d7"
DATOS_BASE = str(Path.home() / ".local/share/ariz/strata-datos")
MODELO = str(Path.home() / ".local/share/ariz/modelos/qwen3.8-flash-next-gsq-rco-q2_0")


def variable(nombre: str) -> str:
    """El valor por defecto de una variable del lanzador: `X=${STRATA_X:-valor}` o `X=valor`."""
    m = re.search(rf"^{nombre}=(?:\$\{{\w+:-([^}}]+)\}}|(\S+))", SCRIPT.read_text(), re.M)
    assert m, nombre
    return m.group(1) or m.group(2)


def opciones_comunes() -> str:
    t = SCRIPT.read_text()
    i = t.index("comun=(")
    return t[i:t.index(")", t.index("STRATA_SET", i)) + 1]


class ElContextoEsElNativo(unittest.TestCase):
    def test_sirve_262144_el_peldano_nativo_de_pixel(self):
        self.assertEqual(variable("CONTEXTO"), "262144")
        self.assertIn('-e CONTEXT="$CONTEXTO"', opciones_comunes())

    @unittest.skipUnless((PIXEL / "peldanos.json").is_file(), "pixel-agent no está en esta máquina")
    def test_coincide_con_pixel(self):
        peldanos = json.loads((PIXEL / "peldanos.json").read_text())
        self.assertEqual(peldanos["peldanos"]["nativo-262k"]["contexto_tokens"], int(variable("CONTEXTO")))
        local = json.loads((PIXEL / "proveedores.json").read_text())["local"]
        self.assertGreaterEqual(local["contexto_servidor_tokens"], int(variable("CONTEXTO")))
        modelos = json.loads((PIXEL / "modelos.json").read_text())
        modelos = modelos.get("modelos", modelos)
        self.assertEqual(modelos["flash-next-local"]["servidor"]["url"], f"http://127.0.0.1:{variable('PUERTO')}/v1")


class ElEncierroSeConserva(unittest.TestCase):
    def test_imagen_por_digest_modelo_en_solo_lectura_y_sin_privilegios(self):
        self.assertEqual(variable("IMAGEN"), DIGEST)
        comun = opciones_comunes()
        for opcion in ('--cap-drop ALL', '--security-opt no-new-privileges', '--pids-limit 4096',
                       '--memory "$MEMORIA" --memory-swap "$MEMORIA"', '-v "$MODELO":/models:ro',
                       '-v "$DATOS":/data', '-e STRATA_SET="$SET"'):
            self.assertIn(opcion, comun)
        self.assertIn("SET=${STRATA_SET:-vram-reserve-mib=$RESERVA_MIB}", SCRIPT.read_text())
        self.assertNotIn("-p ", comun)       # ningún puerto del contenedor se publica
        self.assertNotIn("$HOME:", comun)       # la carpeta personal no se monta
        self.assertEqual(variable("MEMORIA"), "46g")   # 62 GB de la PC menos los 16 del sistema
        # Para que queden 768 MiB de gráfica libres de verdad hay que pedir más (medido el 2026-11-14).
        self.assertGreater(int(variable("RESERVA_MIB")), 768)

    def test_el_servicio_sirve_sin_red_y_nunca_prepara(self):
        t = SCRIPT.read_text()
        motor = t[t.index("  motor)"):t.index(";;", t.index("  motor)"))]
        self.assertIn('--network "$RED"', motor)
        self.assertIn("-f $PREPARADO ]] || {", motor)
        self.assertIn("--memory-swap", opciones_comunes())
        self.assertIn("--internal", t)
        self.assertIn("tiene salida a internet", t)
        self.assertIn("install -m 600", motor)   # la copia de la llave para Pixel

    def test_un_solo_modelo_y_las_variables_de_las_variantes_no_cambian_nada(self):
        """Sólo queda Q2_0 (2026-11-23): las variantes se elegían con variables del gestor de systemd que nadie veía
        desde fuera (/v1/models daba el mismo nombre). Si una queda en el entorno, se avisa y no se usa."""
        t = SCRIPT.read_text()
        cabeza = t[:t.index("comun=(")] + 'echo "$MODELO|$DATOS|$PREPARADO|$MEMORIA|$IMAGEN"\n'
        limpio = {k: v for k, v in os.environ.items() if not k.startswith("STRATA_") and k != "MODELO_DIR"}
        esperado = [MODELO, DATOS_BASE, DATOS_BASE + "/.preparado", "46g", DIGEST]
        p = subprocess.run(["bash", "-c", cabeza], capture_output=True, text=True, env=limpio, check=True)
        self.assertEqual(p.stdout.strip().split("|"), esperado)
        self.assertEqual(p.stderr, "")
        viejas = {"STRATA_MODEL": "Q2_0.abliterated-sc117", "MODELO_DIR": "/x/sc117", "STRATA_FAMILIA": "coder",
                  "STRATA_MEMORIA": "52g"}
        p = subprocess.run(["bash", "-c", cabeza], capture_output=True, text=True, env={**limpio, **viejas}, check=True)
        self.assertEqual(p.stdout.strip().split("|"), esperado)
        for v in viejas:
            self.assertIn(f"aviso: {v}=", p.stderr)
        comun = opciones_comunes()
        for opcion in ("-e FAMILY=qwen", "-e MODEL=Q2_0", '-v "$MODELO":/models:ro'):
            self.assertIn(opcion, comun)
        for variante in ("IQ3_S", "IQ3_XXS", "IQ2_XS", "IQ1_M", "abliterated", "sc117", "SUFIJO", "52g"):
            self.assertNotIn(variante, t)

    def test_otra_imagen_solo_de_niko1221_por_digest_y_contexto_numerico(self):
        t = SCRIPT.read_text()
        cabeza = t[:t.index("comun=(")] + 'echo "$IMAGEN $CONTEXTO"\n'
        limpio = {k: v for k, v in os.environ.items() if not k.startswith("STRATA_")}
        otra = "ghcr.io/niko1221/strata@sha256:" + "a" * 64
        p = subprocess.run(["bash", "-c", cabeza], capture_output=True, text=True, check=True,
                           env={**limpio, "STRATA_IMAGEN": otra, "STRATA_CONTEXTO": "131072"})
        self.assertEqual(p.stdout.split(), [otra, "131072"])
        for var, valor in (("STRATA_IMAGEN", "ghcr.io/otro/strata:latest"),
                           ("STRATA_IMAGEN", "ghcr.io/niko1221/strata:0.2.20-cuda13"),
                           ("STRATA_CONTEXTO", "262144; rm")):
            p = subprocess.run(["bash", "-c", cabeza], capture_output=True, text=True, env={**limpio, var: valor})
            self.assertEqual(p.returncode, 2, (var, valor))

    def test_el_lanzador_es_bash_valido_y_pide_orden(self):
        subprocess.run(["bash", "-n", str(SCRIPT)], check=True)
        p = subprocess.run(["bash", str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)


class ElBorrador(unittest.TestCase):
    """El borrador MTP (2026-11-17, README.md): por defecto off, sólo mtp u off; se escribe en el preset
    antes de cargar y la capa entra a mano, sin red, con importar-mtp."""

    def cabeza(self, **env):
        t = SCRIPT.read_text()
        limpio = {k: v for k, v in os.environ.items() if not k.startswith("STRATA_")}
        return subprocess.run(["bash", "-c", t[:t.index("comun=(")] + 'echo "$BORRADOR"\n'], capture_output=True,
                              text=True, env={**limpio, **env})

    def test_por_defecto_off_y_solo_mtp_u_off(self):
        # Sin la variable, el preset queda como hoy (drafting=off): es lo que mantiene viva la cola de eliminatorias.
        self.assertEqual(self.cabeza().stdout.split(), ["off"])
        self.assertEqual(self.cabeza(STRATA_BORRADOR="mtp").stdout.split(), ["mtp"])
        self.assertEqual(self.cabeza(STRATA_BORRADOR="dflash2").returncode, 2)

    def set_de(self, **env):
        t = SCRIPT.read_text()
        limpio = {k: v for k, v in os.environ.items() if not k.startswith("STRATA_")}
        r = subprocess.run(["bash", "-c", t[:t.index("comun=(")] + 'echo "$BORRADOR|$SET"\n'], capture_output=True,
                           text=True, env={**limpio, **env})
        return r.returncode, r.stdout.strip()

    def test_la_palabra_borrador_en_strata_set_manda_y_no_llega_a_strata(self):
        self.assertEqual(self.set_de(), (0, "off|vram-reserve-mib=1152"))
        self.assertEqual(self.set_de(STRATA_SET="vram-reserve-mib=1152 resident-experts=on"),
                         (0, "off|vram-reserve-mib=1152 resident-experts=on"))
        self.assertEqual(self.set_de(STRATA_SET="vram-reserve-mib=1152 borrador=mtp resident-experts=on"),
                         (0, "mtp|vram-reserve-mib=1152 resident-experts=on"))
        self.assertEqual(self.set_de(STRATA_SET="borrador=mtp"), (0, "mtp|vram-reserve-mib=1152"))
        self.assertEqual(self.set_de(STRATA_SET="borrador=off", STRATA_BORRADOR="mtp"), (0, "off|vram-reserve-mib=1152"))
        self.assertEqual(self.set_de(STRATA_SET="borrador=auto")[0], 2)
        self.assertIn('-e STRATA_SET="$SET"', SCRIPT.read_text())

    def test_motor_lo_pone_en_el_preset_sin_red_antes_de_cargar(self):
        t = SCRIPT.read_text()
        funcion = t[t.index("poner_borrador() {"):t.index("\n}\n", t.index("poner_borrador() {"))]
        for opcion in ("--network none", "--cap-drop ALL", "--security-opt no-new-privileges", 'd["drafting"] = b'):
            self.assertIn(opcion, funcion)
        motor = t[t.index("  motor)"):t.index(";;", t.index("  motor)"))]
        self.assertLess(motor.index("poner_borrador"), motor.index('docker run -d --name "$NOMBRE"'))

    def test_importar_mtp_sin_red_y_la_fuente_en_solo_lectura(self):
        t = SCRIPT.read_text()
        importar = t[t.index("  importar-mtp)"):t.index(";;", t.index("  importar-mtp)"))]
        for opcion in ("--network none", "--cap-drop ALL", '/origen:ro', "ya hay capa MTP"):
            self.assertIn(opcion, importar)
        self.assertNotIn("--cap-add", importar)

class DespertarRelee(unittest.TestCase):
    """El despertar leía la llave una vez y se tragaba el 401 hasta vencer el plazo: en el banco del 2026-11-17 la
    variante con otro volumen pasó 1,200 s en 401 y la cola lo contó como «no cabe» (arreglo a4cc997d de ariz-core,
    traído aquí). Contra un servidor local, sin Docker."""

    def esperar(self, respuestas, llave: Path, plazo: int = 20, cambiar=None):
        """`respuestas(llave_recibida, n)` da el código de la petición n; 200 sirve un modelo cargado."""
        import http.server
        import threading

        cuenta = [0]

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                cuenta[0] += 1
                codigo = respuestas(self.headers.get("Authorization", "")[len("Bearer "):], cuenta[0])
                self.send_response(codigo)
                self.end_headers()
                if codigo == 200:
                    self.wfile.write(b'{"data":[{"id":"q","meta":{"n_ctx":262144}}]}')

            def log_message(self, *a):
                pass

        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        codigo = SCRIPT.read_text().split("python3 - \"$@\" <<'PY'\n")[1].split("\nPY\n")[0]
        if cambiar:
            threading.Timer(1.5, lambda: llave.write_text(cambiar)).start()
        try:
            return subprocess.run([sys.executable, "-", f"http://127.0.0.1:{srv.server_port}", str(llave), str(plazo)],
                                  input=codigo, capture_output=True, text=True, timeout=60)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_relee_la_llave_si_el_motor_la_cambia(self):
        with tempfile.TemporaryDirectory() as t:
            llave = Path(t) / "llave"
            llave.write_text("vieja")
            r = self.esperar(lambda k, n: 200 if k == "nueva" else 401, llave, cambiar="nueva\n")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("contexto 262144", r.stdout)

    def test_un_401_que_persiste_falla_claro_y_pronto(self):
        with tempfile.TemporaryDirectory() as t:
            llave = Path(t) / "llave"
            llave.write_text("mala")
            inicio = time.monotonic()
            r = self.esperar(lambda k, n: 401, llave, plazo=30)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("(401)", r.stderr)
            self.assertNotIn("no respondió", r.stderr)
            self.assertLess(time.monotonic() - inicio, 15)

    def test_sin_la_copia_de_la_llave_llama_igual_para_levantar_el_servicio(self):
        """La copia del cliente la escribe `motor`, y `motor` sólo corre cuando llega una conexión al socket: sin la
        copia, el despertar no llamaba nunca y esperaba los 1,200 s (prueba de la 0.2.20, 2026-11-23)."""
        with tempfile.TemporaryDirectory() as t:
            llave = Path(t) / "llave"
            vistas = []

            def responder(k, n):
                vistas.append(k)
                if n == 1:
                    llave.write_text("nueva\n")   # lo que hace `motor` al levantarse
                return 200 if k == "nueva" else 401

            r = self.esperar(responder, llave)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(vistas[0], "")

    def test_sin_copia_y_con_el_servicio_despierto_falla_pronto(self):
        """C1 de la revisión de Codex (2026-11-24): sin la copia y con el servicio ya despierto, `motor` no vuelve a
        correr y nadie la repone; antes se hacían 1,200 peticiones sin llave hasta vencer el plazo."""
        with tempfile.TemporaryDirectory() as t:
            inicio = time.monotonic()
            r = self.esperar(lambda k, n: 401, Path(t) / "no-esta", plazo=30)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("no hay copia", r.stderr)
            self.assertNotIn("no respondió", r.stderr)
            self.assertLess(time.monotonic() - inicio, 15)

    def test_despertar_repone_la_copia_desde_el_volumen(self):
        t = SCRIPT.read_text()
        despertar = t[t.index("  despertar)"):t.index(";;", t.index("  despertar)"))]
        i = despertar.index('install -m 600 "$DATOS/api_key" "$LLAVE_CLIENTE"')
        self.assertLess(i, despertar.index("esperar_modelos"))

    def test_un_error_pasajero_del_servidor_no_corta_la_espera(self):
        """Mientras carga, el motor puede dar 503 o cortar: se sigue esperando; un 401 suelto no suma tres."""
        with tempfile.TemporaryDirectory() as t:
            llave = Path(t) / "llave"
            llave.write_text("buena")
            secuencia = {1: 503, 2: 401, 3: 500, 4: 401}
            r = self.esperar(lambda k, n: secuencia.get(n, 200), llave)
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_sin_modelo_cargado_vence_el_plazo(self):
        with tempfile.TemporaryDirectory() as t:
            llave = Path(t) / "llave"
            llave.write_text("buena")
            r = self.esperar(lambda k, n: 503, llave, plazo=3)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("no respondió en 3 s", r.stderr)

    def test_despertar_dice_que_imagen_y_que_pesos_sirve(self):
        t = SCRIPT.read_text()
        despertar = t[t.index("  despertar)"):t.index(";;", t.index("  despertar)"))]
        self.assertIn('"$LLAVE_CLIENTE"', despertar)
        self.assertIn("imagen=$i /models=$m", despertar)


class EnReposo(unittest.TestCase):
    def test_el_puente_sale_en_reposo(self):
        self.assertIn("--exit-idle-time=", SCRIPT.read_text())


if __name__ == "__main__":
    unittest.main()


class LaRutaFijaEsDeQ2_0(unittest.TestCase):
    """C2 de la revisión de Codex (2026-11-24): la ruta fija aceptaba un enlace a otra carpeta de pesos, y el motor
    habría servido otro modelo con el nombre de Q2_0. `comprobar` corre aquí con Docker y openssl de mentira."""

    def comprobar(self, destino: str, parte: str) -> subprocess.CompletedProcess:
        with tempfile.TemporaryDirectory() as t:
            casa = Path(t)
            real = casa / "ssd" / destino
            real.mkdir(parents=True)
            (real / parte).touch()
            enlace = casa / ".local/share/ariz/modelos/qwen3.8-flash-next-gsq-rco-q2_0"
            enlace.parent.mkdir(parents=True)
            enlace.symlink_to(real)
            texto = SCRIPT.read_text()
            cuerpo = texto[:texto.index('case "${1:-}" in')]
            dobles = ("docker() { case \"$1 ${2:-}\" in 'info ') echo nvidia ;; 'network inspect') echo true ;; "
                      "*) return 0 ;; esac; }\nopenssl() { echo llave-de-prueba; }\n")
            return subprocess.run(["/bin/bash", "-c", dobles + cuerpo + "\ncomprobar && echo pasa\n"],
                                  env={"HOME": str(casa), "PATH": "/usr/bin:/bin"},
                                  capture_output=True, text=True, timeout=20)

    def test_un_enlace_a_otra_carpeta_no_pasa(self):
        r = self.comprobar("otra-cuantizacion", "Qwen3.8-Flash-Next-GSQ-RCO-Q2_0-00002-of-00002.gguf")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("no son los pesos de Q2_0", r.stderr)

    def test_la_carpeta_de_q2_0_con_otras_partes_no_pasa(self):
        r = self.comprobar("qwen3.8-flash-next-gsq-rco-q2_0", "fixture-00002-of-00002.gguf")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("no está entero", r.stderr)

    def test_la_carpeta_de_q2_0_entera_pasa(self):
        r = self.comprobar("qwen3.8-flash-next-gsq-rco-q2_0", "Qwen3.8-Flash-Next-GSQ-RCO-Q2_0-00002-of-00002.gguf")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("pasa", r.stdout)
