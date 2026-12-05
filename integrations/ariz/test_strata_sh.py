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
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
SCRIPT = AQUI / "strata.sh"
PIXEL = AQUI.parents[2] / "pixel-agent/contratos"
# 0.2.27-cuda13, la que declara ariz-core en systemd/ariz-strata.service (desde el 2026-12-05). La 0.2.23 era
# sha256:547f07819a53675a7b04f11a9440ad96d75a3218638a83ca0e508ccb293db7d1.
DIGEST = "ghcr.io/niko1221/strata@sha256:b6dd088e08ccf41c6332e5b7e07dbc2789e49813eedd9d7b748e1ee5cff3e42b"
NUCLEO_UNIDAD = Path.home() / "Ariz/ariz-core/systemd/ariz-strata.service"
DATOS_BASE = str(Path.home() / ".local/share/ariz/strata-datos")
MODELO = str(Path.home() / ".local/share/ariz/modelos/qwen3.8-flash-next-gsq-rco-q2_0")
ELEGIDO = dict(l.split(": ", 1) for l in (AQUI / "elegido.yaml").read_text().splitlines()
               if l.strip() and not l.startswith("#"))
TABLA_Q8 = "Qwen3.8-Flash-Next-engram-Q8_0.gguf_file"
FABRICA_IQ3_S = ("vram-reserve-mib=1152 kv=int8 kv-resident=32768 kv-grow=off STRATA_RESIDENT_HEADROOM_GIB=2"
                 " STRATA_SSD_GBPS=1.8")
# Un $0 al lado de un elegido.yaml que declara Q2_0: las pruebas de lo propio de Q2_0 no dependen del elegido real.
_CASA_Q2_0 = tempfile.TemporaryDirectory()
Q2_0_SCRIPT = str(Path(_CASA_Q2_0.name) / SCRIPT.name)
(Path(_CASA_Q2_0.name) / "elegido.yaml").write_text(
    "variante: Q2_0\ncarpeta: .local/share/ariz/modelos/qwen3.8-flash-next-gsq-rco-q2_0\n")


def marca(variante: str) -> str:
    """Q2_0 conserva la marca `.preparado`; las demás llevan su variante."""
    return DATOS_BASE + ("/.preparado" if variante == "Q2_0" else "/.preparado-" + variante)


def sin_aviso_de_tabla(stderr: str) -> str:
    """El aviso de la tabla de IQ3_S depende de la máquina: se quita para comparar el resto."""
    return "".join(l for l in stderr.splitlines(True) if not l.startswith(f"aviso: falta {TABLA_Q8}"))


def setUpModule():
    """El elegido vivo (~/.local/state/ariz/strata) no puede cambiar lo que miden estas pruebas."""
    global _vacio
    _vacio = tempfile.TemporaryDirectory()
    os.environ["ARIZ_STRATA_ELEGIDO"] = str(Path(_vacio.name) / "sin-vivo.yaml")


def tearDownModule():
    os.environ.pop("ARIZ_STRATA_ELEGIDO", None)
    _vacio.cleanup()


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
    @unittest.skipUnless(NUCLEO_UNIDAD.is_file(), "ariz-core no está en esta máquina")
    def test_la_imagen_por_defecto_es_la_que_declara_el_nucleo(self):
        """La unidad de ariz-core fija STRATA_IMAGEN, que manda; el valor por defecto del lanzador es el mismo, para que
        humo.sh y bateria_terminal.sh, que corren fuera de systemd, midan la imagen que sirve (2026-11-28)."""
        m = re.search(r"^Environment=STRATA_IMAGEN=(\S+)$", NUCLEO_UNIDAD.read_text(), re.M)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), variable("IMAGEN"))

    def test_imagen_por_digest_modelo_en_solo_lectura_y_sin_privilegios(self):
        self.assertEqual(variable("IMAGEN"), DIGEST)
        comun = opciones_comunes()
        for opcion in ('--cap-drop ALL', '--security-opt no-new-privileges', '--pids-limit 4096',
                       '--memory "$MEMORIA" --memory-swap "$MEMORIA" --cgroup-parent ariz-inferencia.slice', '-v "$MODELO":/models:ro',
                       '-v "$DATOS":/data', '-e STRATA_SET="$SET"'):
            self.assertIn(opcion, comun)
        self.assertIn('SET_DE_FABRICA="vram-reserve-mib=$RESERVA_MIB"', SCRIPT.read_text())
        self.assertIn("SET=${STRATA_SET:-$SET_DE_FABRICA}", SCRIPT.read_text())
        self.assertNotIn("-p ", comun)       # ningún puerto del contenedor se publica
        self.assertNotIn("$HOME:", comun)       # la carpeta personal no se monta
        self.assertEqual(variable("MEMORIA"), "55g")   # el techo de la caja de inferencia de ariz-core
        # Para que queden 768 MiB de gráfica libres de verdad hay que pedir más (medido el 2026-11-14).
        self.assertGreater(int(variable("RESERVA_MIB")), 768)

    def test_el_servicio_sirve_sin_red_y_nunca_prepara(self):
        t = SCRIPT.read_text()
        motor = t[t.index("  motor)"):t.index(";;", t.index("  motor)"))]
        self.assertIn('--network "$RED"', motor)
        self.assertIn("pack_preparado", motor)
        self.assertIn("-f $PREPARADO ]] || {", t[t.index("pack_preparado() {"):t.index("comprobar() {")])
        self.assertIn("--memory-swap", opciones_comunes())
        self.assertIn("--internal", t)
        self.assertIn("tiene salida a internet", t)
        self.assertIn("install -m 600", motor)   # la copia de la llave para Pixel

    def test_sin_variables_sirve_el_elegido_y_q2_0_conserva_su_marca(self):
        """El modelo se puede cambiar para probar otro (STRATA_MODEL), pero por defecto es el de elegido.yaml. Q2_0
        conserva su marca, `.preparado`; la de otro modelo es `.preparado-<modelo>`."""
        t = SCRIPT.read_text()
        cabeza = t[:t.index("comun=(")] + 'echo "$VARIANTE $PREPARADO"\n'
        entorno = {k: v for k, v in os.environ.items() if k not in ("STRATA_MODEL", "MODELO_DIR")}
        p = subprocess.run(["bash", "-c", cabeza, str(SCRIPT)], capture_output=True, text=True, env=entorno, check=True)
        self.assertEqual(p.stdout.split(), [ELEGIDO["variante"], marca(ELEGIDO["variante"])])
        p = subprocess.run(["bash", "-c", cabeza, str(SCRIPT)], capture_output=True, text=True, check=True,
                           env={**entorno, "STRATA_MODEL": "Q2_0"})
        self.assertEqual(p.stdout.split(), ["Q2_0", DATOS_BASE + "/.preparado"])
        p = subprocess.run(["bash", "-c", cabeza, str(SCRIPT)], capture_output=True, text=True, check=True,
                           env={**entorno, "STRATA_MODEL": "IQ3_XXS"})
        self.assertEqual(p.stdout.split()[1], DATOS_BASE + "/.preparado-IQ3_XXS")
        self.assertIn('-e MODEL="$CUANT"', opciones_comunes())   # la cuantización, sin el sufijo
        self.assertNotIn("MODEL=Q2_0", opciones_comunes())

    def test_tope_imagen_y_familia_solo_los_permitidos(self):
        """Para medir: menos memoria, nunca más de los 55g de la caja, otra imagen sólo de Niko1221/Strata por digest, y la familia; sin
        variables, lo de siempre."""
        t = SCRIPT.read_text()
        cabeza = t[:t.index("comun=(")] + 'echo "$MEMORIA $IMAGEN $FAMILIA"\n'
        limpio = {k: v for k, v in os.environ.items() if not k.startswith("STRATA_")}
        p = subprocess.run(["bash", "-c", cabeza, str(SCRIPT)], capture_output=True, text=True, env=limpio, check=True)
        self.assertEqual(p.stdout.split(), ["55g", DIGEST, "qwen"])
        otra = "ghcr.io/niko1221/strata@sha256:" + "a" * 64
        p = subprocess.run(["bash", "-c", cabeza, str(SCRIPT)], capture_output=True, text=True, check=True,
                           env={**limpio, "STRATA_MEMORIA": "52g", "STRATA_IMAGEN": otra, "STRATA_FAMILIA": "coder"})
        self.assertEqual(p.stdout.split(), ["52g", otra, "coder"])
        for var, valor in (("STRATA_MEMORIA", "60g"), ("STRATA_MEMORIA", "56g"), ("STRATA_MEMORIA", "4g"),
                           ("STRATA_MEMORIA", "55G"), ("STRATA_MEMORIA", "55g; rm"), ("STRATA_IMAGEN", "ghcr.io/otro/strata:latest"),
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
            return subprocess.run(["bash", "-c", inicio + funciones + orden, Q2_0_SCRIPT], capture_output=True, text=True,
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

    def test_sin_variables_el_elegido_y_las_de_una_prueba_se_avisan(self):
        """Las variables del gestor de systemd cambiaban el modelo sin que se viera desde fuera (/v1/models da el
        mismo nombre). Sin variables, el elegido y sin avisos; con las de una prueba puntual, mandan en esa carga y se
        avisa de cada una."""
        t = SCRIPT.read_text()
        cabeza = t[:t.index("comun=(")] + 'echo "$MODELO|$DATOS|$PREPARADO|$MEMORIA|$IMAGEN"\n'
        limpio = {k: v for k, v in os.environ.items() if not k.startswith("STRATA_") and k != "MODELO_DIR"}
        esperado = [str(Path.home() / ELEGIDO["carpeta"]), DATOS_BASE, marca(ELEGIDO["variante"]), "55g", DIGEST]
        p = subprocess.run(["bash", "-c", cabeza, str(SCRIPT)], capture_output=True, text=True, env=limpio, check=True)
        self.assertEqual(p.stdout.strip().split("|"), esperado)
        self.assertEqual(sin_aviso_de_tabla(p.stderr), "")
        viejas = {"STRATA_MODEL": "Q2_0.abliterated-sc117", "MODELO_DIR": "/x/sc117", "STRATA_FAMILIA": "coder",
                  "STRATA_MEMORIA": "52g"}
        p = subprocess.run(["bash", "-c", cabeza, str(SCRIPT)], capture_output=True, text=True,
                           env={**limpio, **viejas}, check=True)
        self.assertEqual(p.stdout.strip().split("|"),
                         ["/x/sc117", DATOS_BASE + "-abliterated-sc117", DATOS_BASE + "/.preparado-Q2_0.abliterated-sc117",
                          "52g", DIGEST])
        for v in viejas:
            self.assertIn(f"aviso: {v}=", p.stderr)
        self.assertEqual(p.stderr.count("manda sobre elegido.yaml"), len(viejas))
        comun = opciones_comunes()
        for opcion in ('-e FAMILY="$FAMILIA"', '-e MODEL="$CUANT"', '-v "$MODELO":/models:ro'):
            self.assertIn(opcion, comun)

    def test_otra_imagen_solo_de_niko1221_por_digest_y_contexto_numerico(self):
        t = SCRIPT.read_text()
        cabeza = t[:t.index("comun=(")] + 'echo "$IMAGEN $CONTEXTO"\n'
        limpio = {k: v for k, v in os.environ.items() if not k.startswith("STRATA_")}
        otra = "ghcr.io/niko1221/strata@sha256:" + "a" * 64
        p = subprocess.run(["bash", "-c", cabeza, str(SCRIPT)], capture_output=True, text=True, check=True,
                           env={**limpio, "STRATA_IMAGEN": otra, "STRATA_CONTEXTO": "131072"})
        self.assertEqual(p.stdout.split(), [otra, "131072"])
        for var, valor in (("STRATA_IMAGEN", "ghcr.io/otro/strata:latest"),
                           ("STRATA_IMAGEN", "ghcr.io/niko1221/strata:0.2.20-cuda13"),
                           ("STRATA_CONTEXTO", "262144; rm")):
            p = subprocess.run(["bash", "-c", cabeza, str(SCRIPT)], capture_output=True, text=True, env={**limpio, var: valor})
            self.assertEqual(p.returncode, 2, (var, valor))

    def test_la_salida_de_32768_se_documenta_como_valor_por_defecto_no_como_techo(self):
        # Revisión de Codex del 2026-11-28, C2: el servidor acepta un máximo mayor y strata.sh no puede impedirlo.
        readme = (SCRIPT.parent / "README.md").read_text(encoding="utf-8")
        self.assertRegex(readme, r"(?s)\*\*Límite:\*\* 32,768 .*no un techo")
        self.assertIn("max_tokens: 40000", readme)

    def test_el_lanzador_es_bash_valido_y_pide_orden(self):
        subprocess.run(["bash", "-n", str(SCRIPT)], check=True)
        p = subprocess.run(["bash", str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)


class ModeloElegido(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.script = base / SCRIPT.name
        shutil.copyfile(SCRIPT, self.script)
        self.fabrica = base / "elegido.yaml"
        self.fabrica.write_text("variante: Q2_0\ncarpeta: .local/share/ariz/modelos/qwen3.8-flash-next-gsq-rco-q2_0\n")
        self.elegido = base / ".local/state/ariz/strata/elegido.yaml"   # el vivo, que escribe `elegir`
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith("STRATA_") and k not in ("MODELO_DIR", "ARIZ_STRATA_ELEGIDO")}
        self.env["HOME"] = str(base)
        self.systemctl = base / "systemctl"
        self.systemctl.write_text('#!/bin/sh\necho "${SYSTEMCTL_ESTADO:-active}"\n')
        self.systemctl.chmod(0o755)
        self.env["PATH"] = f"{base}:{self.env['PATH']}"
        self.pesos = base / ".local/share/ariz/modelos/qwen3.8-flash-next-gsq-rco-iq3_xxs"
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
        antes = self.fabrica.read_bytes()
        self.assertIn("Q2_0", self.ejecutar("elegido", STRATA_MODEL="IQ3_XXS").stdout)
        self.assertNotEqual(self.ejecutar("elegir", "IQ2_XS", MODELO_DIR=str(self.pesos)).returncode, 0)
        (self.pesos / "x-00002-of-00002.gguf").write_text("peso")
        self.assertNotEqual(self.ejecutar("elegir", "IQ3_XXS").returncode, 0)
        (self.pesos / "x-00001-of-00002.gguf").write_text("peso")
        (self.datos / ".preparado-IQ3_XXS").touch()
        self.assertNotEqual(self.ejecutar("elegir", "IQ3_XXS").returncode, 0)
        self.assertFalse(self.elegido.exists())   # lo rechazado no escribe nada
        for fichero in ("dense.bin", "experts.bin", "index.txt"):
            (self.pack / fichero).write_text("pack")
        r = self.ejecutar("elegir", "IQ3_XXS")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("siguiente carga", r.stdout)
        self.assertEqual(self.ejecutar("elegido").stdout.strip(), f"IQ3_XXS {self.pesos}")
        self.assertEqual(self.fabrica.read_bytes(), antes)   # el versionado no se toca: el repositorio queda limpio
        self.assertIn("IQ3_XXS", self.elegido.read_text())

    def test_inkling_se_elige_con_su_familia_y_su_contexto_sin_gguf_ni_pack(self):
        pesos = self.pesos.parent / "inkling-2-mini-strata-sq-15"
        pesos.mkdir()
        r = self.ejecutar("elegir", "SQ-15", "inkling-2-mini", "131072")
        self.assertNotEqual(r.returncode, 0)   # sin su .strata no se elige
        self.assertIn("Falta el .strata", r.stderr)
        (pesos / "Inkling-2-Mini-SQ-15.strata").write_text("pesos")
        r = self.ejecutar("elegir", "SQ-15", "inkling-2-mini", "131072")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.ejecutar("elegido").stdout.strip(), f"SQ-15 {pesos} inkling-2-mini 131072")
        self.assertIn("familia: inkling-2-mini", self.elegido.read_text())
        for malo in (("SQ-15", "Inkling"), ("SQ-15", "inkling-2-mini", "128k"), ("sq-15",)):
            self.assertEqual(self.ejecutar("elegir", *malo).returncode, 2, malo)
        self.preparar_iq3_xxs()
        self.assertEqual(self.ejecutar("elegir", "IQ3_XXS").returncode, 0)
        self.assertNotIn("familia", self.elegido.read_text())   # Flash Next deja el fichero de siempre
        self.assertEqual(self.ejecutar("elegido").stdout.strip(), f"IQ3_XXS {self.pesos}")
        self.assertIn('[[ $FAMILIA != inkling-* ]] || comun+=(-e PRESET="docker-$FAMILIA")', SCRIPT.read_text())

    def test_qwen4_se_elige_con_su_familia_su_carpeta_y_su_pack(self):
        pesos = self.pesos.parent / "qwen4-35b-a3b-ud-q4_k_xl"
        pesos.mkdir()
        for fragmento in ("Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf", "Qwen4-35B-A3B-UD-Q4_K_XL-00002-of-00002.gguf"):
            (pesos / fragmento).write_text("peso")
        r = self.ejecutar("elegir", "UD-Q4_K_XL", "qwen4-35b-a3b")
        self.assertNotEqual(r.returncode, 0)   # sin preparar no se elige
        (self.datos / ".preparado-UD-Q4_K_XL").touch()
        pack = self.datos / "Strata-data/packs/qwen4-35b-a3b-ud-q4_k_xl"
        pack.mkdir(parents=True)
        for fichero in ("dense.bin", "index.txt"):
            (pack / fichero).write_text("pack")
        r = self.ejecutar("elegir", "UD-Q4_K_XL", "qwen4-35b-a3b")
        self.assertNotEqual(r.returncode, 0)   # sin la lista de expertos nativos el pack no está entero
        self.assertIn("incompleto", r.stderr)
        (pack / "native_experts.txt").write_text("expertos")
        r = self.ejecutar("elegir", "UD-Q4_K_XL", "qwen4-35b-a3b")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.ejecutar("elegido").stdout.strip(), f"UD-Q4_K_XL {pesos} qwen4-35b-a3b 262144")
        for malo in (("ud-Q4_K_XL", "qwen4-35b-a3b"), ("UD-", "qwen4-35b-a3b"), ("XX-Q4_K_XL", "qwen4-35b-a3b")):
            self.assertEqual(self.ejecutar("elegir", *malo).returncode, 2, malo)
        texto = SCRIPT.read_text()
        self.assertIn('qwen4 && comun+=(-e PRESET="docker-$FAMILIA" -e KV=int8 -e VISION=off)', texto)
        self.assertIn("qwen4 || poner_borrador", texto)   # el borrador de Flash Next no se toca al servir Qwen4

    def preparar_iq3_xxs(self):
        for fragmento in ("x-00001-of-00002.gguf", "x-00002-of-00002.gguf"):
            (self.pesos / fragmento).write_text("peso")
        (self.datos / ".preparado-IQ3_XXS").touch()
        for fichero in ("dense.bin", "experts.bin", "index.txt"):
            (self.pack / fichero).write_text("pack")

    def test_un_despertar_fallido_restaura_el_elegido_anterior(self):
        self.preparar_iq3_xxs()
        fallo = dict(SYSTEMCTL_ESTADO="inactive", STRATA_PUERTO="1", STRATA_CARGA_S="1")
        r = self.ejecutar("elegir", "IQ3_XXS", **fallo)   # sin elegido vivo previo: vuelve el de fábrica
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("queda el elegido anterior", r.stderr)
        self.assertFalse(self.elegido.exists())
        self.assertIn("Q2_0", self.ejecutar("elegido").stdout)
        previo = "variante: Q2_0\ncarpeta: .local/share/ariz/modelos/qwen3.8-flash-next-gsq-rco-q2_0\n# vivo\n"
        self.elegido.parent.mkdir(parents=True, exist_ok=True)
        self.elegido.write_text(previo)
        self.assertEqual(self.ejecutar("elegir", "IQ3_XXS", **fallo).returncode, 1)
        self.assertEqual(self.elegido.read_text(), previo)   # con vivo previo, vuelve el mismo
        self.assertEqual(list(self.elegido.parent.glob("*previo*")), [])

    def test_dos_elegir_cruzados_no_se_pisan_si_el_primero_falla_al_despertar(self):
        # Revisión de Codex del 2026-11-28, C1: la vuelta atrás del primero retiraba la elección ya confirmada del segundo.
        self.preparar_iq3_xxs()
        pesos = self.pesos.with_name("qwen3.8-flash-next-gsq-rco-iq2_xs")
        pesos.mkdir()
        for fragmento in ("x-00001-of-00002.gguf", "x-00002-of-00002.gguf"):
            (pesos / fragmento).write_text("peso")
        (self.datos / ".preparado-IQ2_XS").touch()
        pack = self.pack.with_name("iq2_xs")
        pack.mkdir()
        for fichero in ("dense.bin", "experts.bin", "index.txt"):
            (pack / fichero).write_text("pack")
        fallo = {**self.env, "SYSTEMCTL_ESTADO": "inactive", "STRATA_PUERTO": "1", "STRATA_CARGA_S": "3"}
        with subprocess.Popen(["bash", str(self.script), "elegir", "IQ3_XXS"], env=fallo, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE) as primero:
            limite = time.monotonic() + 3
            while not self.elegido.is_file() and time.monotonic() < limite:
                time.sleep(0.01)
            self.assertIn("IQ3_XXS", self.elegido.read_text())   # el primero escribió y espera su despertar
            segundo = subprocess.run(["bash", str(self.script), "elegir", "IQ2_XS"], env={**self.env, "SYSTEMCTL_ESTADO": "active"},
                                     capture_output=True, text=True, timeout=20)
            primero.communicate(timeout=20)
        self.assertEqual(primero.returncode, 1)
        self.assertEqual(segundo.returncode, 0, segundo.stdout + segundo.stderr)
        self.assertIn("IQ2_XS", self.elegido.read_text())   # la confirmada sigue viva tras el fallo del primero
        self.assertIn("IQ2_XS", self.ejecutar("elegido").stdout)

    def test_una_seleccion_invalida_no_deja_cerrojo_ni_carpeta(self):
        """Revisión de Codex del 2026-12-01, C4: `elegir IQ2_XS`, sin su carpeta, salía con 2 pero dejaba
        `elegido.yaml.lock` vacío. Se valida antes de tomar el cerrojo: lo rechazado no crea nada."""
        r = self.ejecutar("elegir", "IQ2_XS")
        self.assertEqual(r.returncode, 2)
        self.assertFalse(self.elegido.parent.exists())   # ni el vivo, ni su cerrojo, ni la carpeta del estado
        self.assertEqual(self.ejecutar("elegido").stdout.split()[0], "Q2_0")

    def test_una_carpeta_no_valida_sale_con_mensaje_y_codigo_1(self):
        for carpeta in ("5", "[a, b]", "null", "/etc", ".local/share/ariz/modelos/../../x", "modelos/otra", ".local/share/ariz/modelos"):
            self.fabrica.write_text(f"variante: Q2_0\ncarpeta: {carpeta}\n")
            r = self.ejecutar("elegido")
            self.assertEqual(r.returncode, 1, carpeta)
            self.assertIn("No se pudo leer el modelo elegido", r.stderr)
            self.assertNotIn("Traceback", r.stderr)
        self.fabrica.write_text("variante: 5\ncarpeta: x\n")
        self.assertEqual(self.ejecutar("elegido").returncode, 1)

    def test_una_prueba_puntual_no_necesita_el_fichero_elegido(self):
        self.fabrica.unlink()
        r = self.ejecutar("elegido")
        self.assertEqual((r.returncode, "No se pudo leer el modelo elegido" in r.stderr), (1, True))
        t = self.script.read_text()
        cabeza = t[:t.index("comun=(")] + 'echo "$VARIANTE|$MODELO"\n'
        puntual = lambda **env: subprocess.run(["bash", "-c", cabeza, str(self.script)], capture_output=True, text=True,
                                               env={**self.env, **env}, timeout=5)
        r = puntual(STRATA_MODEL="IQ3_XXS", MODELO_DIR=str(self.pesos))
        self.assertEqual((r.returncode, r.stdout.strip()), (0, f"IQ3_XXS|{self.pesos}"), r.stderr)
        for env in ({"STRATA_MODEL": "IQ3_XXS"}, {"MODELO_DIR": str(self.pesos)}, {}):
            self.assertEqual(puntual(**env).returncode, 1, env)   # a medias, o sin nada, sigue siendo un error
        # Un vivo bien formado sirve aunque el de fábrica falte.
        self.elegido.parent.mkdir(parents=True, exist_ok=True)
        self.elegido.write_text("variante: IQ3_XXS\ncarpeta: .local/share/ariz/modelos/qwen3.8-flash-next-gsq-rco-iq3_xxs\n")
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
    """El borrador (README.md): por defecto off, y auto en IQ3_S; sólo mtp, off o auto; se escribe en el preset
    antes de cargar y la capa MTP entra a mano, sin red, con importar-mtp."""

    def cabeza(self, **env):
        t = SCRIPT.read_text()
        limpio = {k: v for k, v in os.environ.items() if not k.startswith("STRATA_")}
        return subprocess.run(["bash", "-c", t[:t.index("comun=(")] + 'echo "$BORRADOR"\n', str(SCRIPT)], capture_output=True,
                              text=True, env={**limpio, **env})

    def test_por_defecto_el_del_modelo_y_solo_mtp_off_o_auto(self):
        # Sin la variable, Q2_0 queda en drafting=off, que mantiene viva la cola de eliminatorias; IQ3_S, en auto.
        self.assertEqual(self.cabeza().stdout.split(), ["auto" if ELEGIDO["variante"] == "IQ3_S" else "off"])
        self.assertEqual(self.cabeza(STRATA_MODEL="Q2_0").stdout.split(), ["off"])
        self.assertEqual(self.cabeza(STRATA_MODEL="IQ3_S").stdout.split(), ["auto"])
        self.assertEqual(self.cabeza(STRATA_BORRADOR="mtp").stdout.split(), ["mtp"])
        self.assertEqual(self.cabeza(STRATA_MODEL="Q2_0", STRATA_BORRADOR="auto").stdout.split(), ["auto"])
        self.assertEqual(self.cabeza(STRATA_BORRADOR="dflash2").returncode, 2)

    def set_de(self, **env):
        t = SCRIPT.read_text()
        limpio = {k: v for k, v in os.environ.items() if not k.startswith("STRATA_")}
        r = subprocess.run(["bash", "-c", t[:t.index("comun=(")] + 'echo "$BORRADOR|$SET"\n', Q2_0_SCRIPT], capture_output=True,
                           text=True, env={**limpio, **env})
        self.stderr = r.stderr
        return r.returncode, r.stdout.strip()

    def test_la_palabra_borrador_en_strata_set_manda_y_no_llega_a_strata(self):
        self.assertEqual(self.set_de(), (0, "off|vram-reserve-mib=1152"))
        self.assertEqual(self.set_de(STRATA_SET="vram-reserve-mib=1152 resident-experts=on"),
                         (0, "off|vram-reserve-mib=1152 resident-experts=on"))
        self.assertEqual(self.set_de(STRATA_SET="vram-reserve-mib=1152 borrador=mtp resident-experts=on"),
                         (0, "mtp|vram-reserve-mib=1152 resident-experts=on"))
        self.assertEqual(self.set_de(STRATA_SET="borrador=mtp"), (0, "mtp|vram-reserve-mib=1152"))
        self.assertEqual(self.set_de(STRATA_SET="borrador=off", STRATA_BORRADOR="mtp"), (0, "off|vram-reserve-mib=1152"))
        self.assertEqual(self.set_de(STRATA_SET="borrador=auto"), (0, "auto|vram-reserve-mib=1152"))
        self.assertEqual(self.set_de(STRATA_SET="borrador=dflash2")[0], 2)
        self.assertIn('-e STRATA_SET="$SET"', SCRIPT.read_text())

    def test_iq3_s_sirve_su_set_de_fabrica_y_la_tabla_q8_si_esta(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.set_de(STRATA_MODEL="IQ3_S", MODELO_DIR=d), (0, "auto|" + FABRICA_IQ3_S))
            self.assertIn(f"aviso: falta {TABLA_Q8}", self.stderr)
            (Path(d) / TABLA_Q8).write_text("tabla")
            con_tabla = FABRICA_IQ3_S + " ple-gguf=/models/" + TABLA_Q8
            self.assertEqual(self.set_de(STRATA_MODEL="IQ3_S", MODELO_DIR=d), (0, "auto|" + con_tabla))
            self.assertNotIn("aviso: falta", self.stderr)
            self.assertEqual(self.set_de(STRATA_MODEL="IQ3_S", MODELO_DIR=d, STRATA_SET="borrador=off"),
                             (0, "off|" + con_tabla))
        self.assertIn("[[ $CUANT != IQ3_S ]] || comun+=(-e DRAFT_VOCAB=latin)", SCRIPT.read_text())

    def test_motor_lo_pone_en_el_preset_sin_red_antes_de_cargar(self):
        t = SCRIPT.read_text()
        funcion = t[t.index("poner_borrador() {"):t.index("\n}\n", t.index("poner_borrador() {"))]
        for opcion in ("--network none", "--cap-drop ALL", "--security-opt no-new-privileges",
                       'v = None if b == "auto" else b', 'd["drafting"] = v'):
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
                if self.path == "/settings":   # la salida por defecto que comprueba el despertar (2026-11-27)
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b'{"defaults":{"max_tokens":32768}}')
                    return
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
        t = SCRIPT.read_text()
        codigo = t[t.index("esperar_modelos() {"):].split("<<'PY'\n")[1].split("\nPY\n")[0]
        if cambiar:
            threading.Timer(1.5, lambda: llave.write_text(cambiar)).start()
        try:
            return subprocess.run([sys.executable, "-", f"http://127.0.0.1:{srv.server_port}/v1", str(llave), str(plazo),
                                   "262144", "32768", ""],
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
            self.assertIn("n_ctx 262144; salida por defecto 32768", r.stdout)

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



def _hay_systemd_de_usuario() -> bool:
    r = subprocess.run(["systemctl", "--user", "is-system-running"], capture_output=True, text=True)
    return r.stdout.strip() in ("running", "degraded")


class ElCerrojoDeLaGrafica(unittest.TestCase):
    """Strata tiene el cerrojo de la gráfica mientras está despierto (Hiram, 2026-11-28): lo toma `motor` (y
    `preparar`) después de parar lo anterior, lo suelta `parar`, y si otro lo tiene espera y se niega diciendo quién.
    Lo guarda una unidad transitoria porque systemd mata lo que deja vivo un ExecStartPre."""

    def test_motor_y_preparar_lo_toman_y_parar_lo_suelta(self):
        t = SCRIPT.read_text()
        motor = t[t.index("  motor)"):t.index(";;", t.index("  motor)"))]
        self.assertLess(motor.index("    parar\n"), motor.index("tomar_grafica"))
        self.assertLess(motor.index("tomar_grafica"), motor.index("docker run"))
        preparar = t[t.index("  preparar)"):t.index(";;", t.index("  preparar)"))]
        self.assertLess(preparar.index("parar; tomar_grafica"), preparar.index("docker run"))
        parar = t[t.index("parar() {"):t.index("}", t.index("parar() {"))]
        self.assertIn("soltar_grafica", parar)
        self.assertIn("banco-modelos-20261117/gpu.lock", variable("CERROJO"))
        self.assertEqual(variable("CERROJO_ESPERA_S"), "600")

    @unittest.skipUnless(shutil.which("systemd-run") and _hay_systemd_de_usuario(), "sin systemd de usuario")
    def test_lo_tiene_mientras_vive_y_se_niega_si_esta_ocupado(self):
        t = SCRIPT.read_text()
        funciones = t[t.index("CERROJO=${STRATA_CERROJO"):t.index("parar() {")]
        with tempfile.TemporaryDirectory() as d:
            cerrojo = str(Path(d) / "gpu.lock")
            unidad = f"prueba-cerrojo-strata-{os.getpid()}"
            env = {**os.environ, "STRATA_CERROJO": cerrojo, "STRATA_CERROJO_UNIDAD": unidad,
                   "STRATA_CERROJO_ESPERA_S": "1"}
            correr = lambda orden: subprocess.run(["bash", "-euo", "pipefail", "-c", funciones + orden],
                                                  capture_output=True, text=True, env=env, timeout=60)
            libre = lambda: subprocess.run(["flock", "-n", cerrojo, "true"]).returncode == 0
            try:
                r = correr("tomar_grafica")
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertFalse(libre())                    # sigue tomado cuando tomar_grafica ya salió
                self.assertEqual(correr("soltar_grafica").returncode, 0)
                self.assertTrue(libre())
                with open(cerrojo, "a") as f:                # otro lo tiene: espera 1 s y se niega diciendo quién
                    import fcntl
                    fcntl.flock(f, fcntl.LOCK_EX)
                    r = correr("tomar_grafica")
                    self.assertEqual(r.returncode, 1)
                    self.assertIn("ocupada", r.stderr)
                    self.assertIn(f"{os.getpid()}:", r.stderr)
                self.assertTrue(libre())                     # la espera propia no se queda con él
            finally:
                subprocess.run(["systemctl", "--user", "stop", unidad], capture_output=True)



class LaRutaFijaEsDeQ2_0(unittest.TestCase):
    """C2 de la revisión de Codex (2026-11-24): la ruta fija aceptaba un enlace a otra carpeta de pesos, y el motor
    habría servido otro modelo con el nombre de Q2_0. `comprobar` corre aquí con Docker y openssl de mentira."""

    def comprobar(self, destino: str, *partes: str) -> subprocess.CompletedProcess:
        with tempfile.TemporaryDirectory() as t:
            casa = Path(t)
            real = casa / "ssd" / destino
            real.mkdir(parents=True)
            for parte in partes:   # no vacías: el lanzador exige las dos partes con contenido (2026-11-27)
                (real / parte).write_text("peso")
            enlace = casa / ".local/share/ariz/modelos/qwen3.8-flash-next-gsq-rco-q2_0"
            enlace.parent.mkdir(parents=True)
            enlace.symlink_to(real)
            texto = SCRIPT.read_text()
            cuerpo = texto[:texto.index('case "${1:-}" in')]
            dobles = ("docker() { case \"$1 ${2:-}\" in 'info ') echo nvidia ;; 'network inspect') echo true ;; "
                      "*) return 0 ;; esac; }\nopenssl() { echo llave-de-prueba; }\n")
            # $0 está al lado de un elegido.yaml de Q2_0, cuya carpeta es relativa a esta casa de prueba.
            return subprocess.run(["/bin/bash", "-c", dobles + cuerpo + "\ncomprobar && echo pasa\n", Q2_0_SCRIPT],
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
        r = self.comprobar("qwen3.8-flash-next-gsq-rco-q2_0", "Qwen3.8-Flash-Next-GSQ-RCO-Q2_0-00001-of-00002.gguf",
                           "Qwen3.8-Flash-Next-GSQ-RCO-Q2_0-00002-of-00002.gguf")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("pasa", r.stdout)


if __name__ == "__main__":
    unittest.main()
