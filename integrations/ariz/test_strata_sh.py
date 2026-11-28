"""El lanzador de Strata para el servicio en espera de Ariz (`ariz-strata.socket` y `.service`, declarados en
ariz-core): sirve el contexto nativo de Flash Next y no afloja nada de su encierro. Sin red ni Docker.

    python3 -m unittest integrations/ariz/test_strata_sh.py
"""
from __future__ import annotations

import http.server
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
SCRIPT = AQUI / "strata.sh"
PIXEL = AQUI.parents[2] / "pixel-agent/contratos"
DIGEST = "ghcr.io/niko1221/strata@sha256:b6e1876515d5663047a7cd8dfee5223c8b2d117710eb2a9c285a433fb6e4a703"
DATOS_BASE = str(Path.home() / ".local/share/ariz/strata-datos")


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
        self.assertEqual(variable("SALIDA_MAX"), "32768")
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
        self.assertIn("pack_preparado", motor)
        self.assertIn("--internal", t)
        self.assertIn("tiene salida a internet", t)
        self.assertIn("install -m 600", motor)   # la copia de la llave para Pixel

    def test_sin_variables_sirve_q2_0_con_su_marca_de_siempre(self):
        """El modelo se puede cambiar para probar otro (STRATA_MODEL), pero por defecto es Q2_0 y su marca,
        `.preparado`; la de otro modelo es `.preparado-<modelo>` (2026-11-14, prueba de IQ3_XXS)."""
        t = SCRIPT.read_text()
        cabeza = t[:t.index("comun=(")] + 'echo "$VARIANTE $PREPARADO"\n'
        entorno = {k: v for k, v in os.environ.items() if k not in ("STRATA_MODEL", "MODELO_DIR")}
        p = subprocess.run(["bash", "-c", cabeza, str(SCRIPT)], capture_output=True, text=True, env=entorno, check=True)
        self.assertEqual(p.stdout.split(), ["Q2_0", DATOS_BASE + "/.preparado"])
        p = subprocess.run(["bash", "-c", cabeza, str(SCRIPT)], capture_output=True, text=True, check=True,
                           env={**entorno, "STRATA_MODEL": "IQ3_XXS"})
        self.assertEqual(p.stdout.split()[1], DATOS_BASE + "/.preparado-IQ3_XXS")
        self.assertIn('-e MODEL="$CUANT"', opciones_comunes())   # la cuantización, sin el sufijo
        self.assertNotIn("MODEL=Q2_0", opciones_comunes())

    def test_tope_imagen_y_familia_solo_los_permitidos(self):
        """Para medir: 52g sólo como excepción, otra imagen sólo de Niko1221/Strata por digest, y la familia; sin
        variables, lo de siempre."""
        t = SCRIPT.read_text()
        cabeza = t[:t.index("comun=(")] + 'echo "$MEMORIA $IMAGEN $FAMILIA"\n'
        limpio = {k: v for k, v in os.environ.items() if not k.startswith("STRATA_")}
        p = subprocess.run(["bash", "-c", cabeza, str(SCRIPT)], capture_output=True, text=True, env=limpio, check=True)
        self.assertEqual(p.stdout.split(), ["46g", DIGEST, "qwen"])
        otra = "ghcr.io/niko1221/strata@sha256:" + "a" * 64
        p = subprocess.run(["bash", "-c", cabeza, str(SCRIPT)], capture_output=True, text=True, check=True,
                           env={**limpio, "STRATA_MEMORIA": "52g", "STRATA_IMAGEN": otra, "STRATA_FAMILIA": "coder"})
        self.assertEqual(p.stdout.split(), ["52g", otra, "coder"])
        for var, valor in (("STRATA_MEMORIA", "60g"), ("STRATA_IMAGEN", "ghcr.io/otro/strata:latest"),
                           ("STRATA_FAMILIA", "x; rm")):
            p = subprocess.run(["bash", "-c", cabeza, str(SCRIPT)], capture_output=True, text=True, env={**limpio, var: valor})
            self.assertEqual(p.returncode, 2, var)
        self.assertIn('-e FAMILY="$FAMILIA"', opciones_comunes())

    def test_pesos_distintos_con_la_misma_cuantizacion_no_comparten_pack(self):
        """IQ2_XS oficial y abliterated (2026-11-17): Strata guarda el pack por cuantización, así que el sufijo
        (STRATA_MODEL=IQ2_XS.abliterated-sc117) les da otro volumen y otra marca, Strata sólo ve IQ2_XS, y la
        carpeta del modelo tiene que ser la de esa variante: una equivocada no carga."""
        t = SCRIPT.read_text()
        inicio = t[:t.index("comun=(")]
        funciones = t[t.index("carpeta_esperada() {"):t.index("pesos_presentes() {")]
        limpio = {k: v for k, v in os.environ.items() if not k.startswith("STRATA_") and k != "MODELO_DIR"}
        base = DATOS_BASE

        def correr(env, orden='echo "$CUANT|$DATOS|$PREPARADO|$PREPARADO_PROPIO|$(carpeta_esperada)"'):
            return subprocess.run(["bash", "-c", inicio + funciones + orden, str(SCRIPT)], capture_output=True, text=True,
                                  env={**limpio, **env})

        self.assertEqual(correr({}).stdout.strip().split("|"),
                         ["Q2_0", base, base + "/.preparado", base + "/.preparado-Q2_0", "qwen3.8-flash-next-gsq-rco-q2_0"])
        self.assertEqual(correr({"STRATA_MODEL": "IQ2_XS"}).stdout.strip().split("|"),
                         ["IQ2_XS", base, base + "/.preparado-IQ2_XS", base + "/.preparado-IQ2_XS",
                          "qwen3.8-flash-next-gsq-rco-iq2_xs"])
        self.assertEqual(correr({"STRATA_MODEL": "IQ2_XS.abliterated-sc117"}).stdout.strip().split("|"),
                         ["IQ2_XS", base + "-abliterated-sc117", base + "/.preparado-IQ2_XS.abliterated-sc117",
                          base + "-abliterated-sc117/.preparado-IQ2_XS.abliterated-sc117",
                          "qwen3.8-flash-next-gsq-rco-abliterated-sc117-iq2_xs"])
        self.assertEqual(correr({"STRATA_MODEL": "IQ1_M", "STRATA_FAMILIA": "coder"}).stdout.strip().split("|")[-1],
                         "qwen3.8-flash-next-gsq-rco-coder-iq1_m")
        self.assertIn('-e MODEL="$CUANT"', opciones_comunes())
        for malo in ("IQ2_XS.Abl", "IQ2_XS..x", "IQ2_XS.a.b", "../x"):
            self.assertEqual(correr({"STRATA_MODEL": malo}).returncode, 2, malo)
        with tempfile.TemporaryDirectory() as d:
            for nombre in ("qwen3.8-flash-next-gsq-rco-iq2_xs", "qwen3.8-flash-next-gsq-rco-abliterated-sc117-iq2_xs"):
                (Path(d) / nombre).mkdir()
            oficial = str(Path(d) / "qwen3.8-flash-next-gsq-rco-iq2_xs")
            abl = str(Path(d) / "qwen3.8-flash-next-gsq-rco-abliterated-sc117-iq2_xs")
            enlace = Path(d) / "enlace"
            enlace.symlink_to(abl)
            ok = lambda modelo, dir_: correr({"STRATA_MODEL": modelo, "MODELO_DIR": dir_}, "modelo_casa").returncode
            self.assertEqual(ok("IQ2_XS", oficial), 0)
            self.assertEqual(ok("IQ2_XS.abliterated-sc117", abl), 0)
            self.assertEqual(ok("IQ2_XS.abliterated-sc117", str(enlace)), 0)   # se mira el destino real
            self.assertEqual(ok("IQ2_XS", abl), 2)                              # los abliterated con el pack oficial
            self.assertEqual(ok("IQ2_XS.abliterated-sc117", oficial), 2)
        motor = t[t.index("  motor)"):t.index(";;", t.index("  motor)"))]
        self.assertIn("-f $PREPARADO_PROPIO ]]", t[t.index("pack_preparado() {"):t.index("comprobar() {")])
        self.assertIn("modelo_casa", t[t.index("comprobar() {"):t.index("}", t.index("comprobar() {"))])

    def test_el_lanzador_es_bash_valido_y_pide_orden(self):
        subprocess.run(["bash", "-n", str(SCRIPT)], check=True)
        p = subprocess.run(["bash", str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)


class ModeloElegido(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.script = base / SCRIPT.name
        shutil.copyfile(SCRIPT, self.script)
        self.elegido = base / "elegido.yaml"
        self.elegido.write_text("variante: Q2_0\ncarpeta: modelos/qwen3.8-flash-next-gsq-rco-q2_0\n")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("STRATA_") and k != "MODELO_DIR"}
        self.env["HOME"] = str(base)
        self.systemctl = base / "systemctl"
        self.systemctl.write_text("#!/bin/sh\necho active\n")
        self.systemctl.chmod(0o755)
        self.env["PATH"] = f"{base}:{self.env['PATH']}"
        self.pesos = base / "modelos/qwen3.8-flash-next-gsq-rco-iq3_xxs"
        self.pesos.mkdir(parents=True)
        self.datos = base / ".local/share/ariz/strata-datos"
        self.pack = self.datos / "Strata-data/packs/iq3_xxs"
        self.pack.mkdir(parents=True)
        self.llave = base / ".config/ariz/llaves/strata.key"
        self.llave.parent.mkdir(parents=True)
        self.llave.write_text("prueba")

    def ejecutar(self, *argumentos, **env):
        return subprocess.run(["bash", str(self.script), *argumentos], capture_output=True, text=True,
                              env={**self.env, **env}, timeout=5)

    def test_elegir_exige_pesos_y_pack_y_difiere_la_carga_activa(self):
        antes = self.elegido.read_bytes()
        self.assertIn("Q2_0", self.ejecutar("elegido", STRATA_MODEL="IQ3_XXS").stdout)
        self.assertNotEqual(self.ejecutar("elegir", "IQ2_XS", MODELO_DIR=str(self.pesos)).returncode, 0)
        (self.pesos / "x-00002-of-00002.gguf").write_text("peso")
        self.assertNotEqual(self.ejecutar("elegir", "IQ3_XXS").returncode, 0)
        (self.pesos / "x-00001-of-00002.gguf").write_text("peso")
        (self.datos / ".preparado-IQ3_XXS").touch()
        self.assertNotEqual(self.ejecutar("elegir", "IQ3_XXS").returncode, 0)
        self.assertEqual(self.elegido.read_bytes(), antes)
        for fichero in ("dense.bin", "experts.bin", "index.txt"):
            (self.pack / fichero).write_text("pack")
        r = self.ejecutar("elegir", "IQ3_XXS")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("siguiente carga", r.stdout)
        self.assertEqual(self.ejecutar("elegido").stdout.strip(), f"IQ3_XXS {self.pesos}")

    def test_despertar_verifica_contexto_y_salida(self):
        llave = self.llave
        llave.unlink()

        class Servidor(http.server.BaseHTTPRequestHandler):
            contexto = 262144
            salida = 32768

            def do_GET(self):
                if self.headers.get("Authorization") != "Bearer prueba":
                    llave.write_text("prueba")
                    self.send_error(401)
                    return
                self.send_response(200)
                self.end_headers()
                datos = {"/v1/models": {"data": [{"meta": {"n_ctx": self.contexto}}]},
                         "/settings": {"defaults": {"max_tokens": self.salida}}}
                self.wfile.write(json.dumps(datos[self.path]).encode())

            def log_message(self, *_):
                pass

        with http.server.HTTPServer(("127.0.0.1", 0), Servidor) as servidor:
            hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
            hilo.start()
            try:
                env = {"STRATA_PUERTO": str(servidor.server_port), "STRATA_CARGA_S": "2"}
                r = self.ejecutar("despertar", **env)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertIn("n_ctx 262144; salida por defecto 32768", r.stdout)
                self.systemctl.write_text("#!/bin/sh\necho inactive\n")
                (self.pesos / "x-00001-of-00002.gguf").write_text("peso")
                (self.pesos / "x-00002-of-00002.gguf").write_text("peso")
                (self.datos / ".preparado-IQ3_XXS").touch()
                for fichero in ("dense.bin", "experts.bin", "index.txt"):
                    (self.pack / fichero).write_text("pack")
                r = self.ejecutar("elegir", "IQ3_XXS", **env)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertIn("n_ctx 262144", r.stdout)
                Servidor.salida = 4096
                self.assertIn("salida por defecto 4096", self.ejecutar("despertar", **env).stderr)
                Servidor.contexto = 65536
                self.assertIn("n_ctx 65536", self.ejecutar("despertar", **env).stderr)
            finally:
                servidor.shutdown()
                hilo.join()


class ElBorrador(unittest.TestCase):
    """El borrador MTP (2026-11-17, README.md): por defecto off, sólo mtp u off; se escribe en el preset
    antes de cargar y la capa entra a mano, sin red, con importar-mtp."""

    def cabeza(self, **env):
        t = SCRIPT.read_text()
        limpio = {k: v for k, v in os.environ.items() if not k.startswith("STRATA_")}
        return subprocess.run(["bash", "-c", t[:t.index("comun=(")] + 'echo "$BORRADOR"\n', str(SCRIPT)], capture_output=True,
                              text=True, env={**limpio, **env})

    def test_por_defecto_off_y_solo_mtp_u_off(self):
        # Sin la variable, el preset queda como hoy (drafting=off): es lo que mantiene viva la cola de eliminatorias.
        self.assertEqual(self.cabeza().stdout.split(), ["off"])
        self.assertEqual(self.cabeza(STRATA_BORRADOR="mtp").stdout.split(), ["mtp"])
        self.assertEqual(self.cabeza(STRATA_BORRADOR="dflash2").returncode, 2)

    def set_de(self, **env):
        t = SCRIPT.read_text()
        limpio = {k: v for k, v in os.environ.items() if not k.startswith("STRATA_")}
        r = subprocess.run(["bash", "-c", t[:t.index("comun=(")] + 'echo "$BORRADOR|$SET"\n', str(SCRIPT)], capture_output=True,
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

class EnReposo(unittest.TestCase):
    def test_el_puente_sale_en_reposo(self):
        self.assertIn("--exit-idle-time=", SCRIPT.read_text())


if __name__ == "__main__":
    unittest.main()
