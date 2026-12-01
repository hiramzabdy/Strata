"""Prueba el motor personal con Hermes instalado, un perfil temporal y un resumen falso."""

import math
import os
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml


@pytest.fixture
def hermes(tmp_path, monkeypatch):
    fuentes = Path(os.environ.get("HERMES_FUENTE", Path.home() / ".hermes/hermes-agent"))
    if not (fuentes / "agent/context_compressor.py").is_file():
        pytest.skip("Hace falta el checkout de Hermes Agent (HERMES_FUENTE)")
    monkeypatch.syspath_prepend(str(fuentes))
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    monkeypatch.setenv("HERMES_DISABLE_LAZY_INSTALLS", "1")
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    plugins = tmp_path / "plugins"
    plugins.mkdir()
    (plugins / "ariz-compactacion").symlink_to(Path(__file__).resolve().parent / "hermes-compactacion")
    config = {
        "model": {"default": "qwen3.8-flash-next", "provider": "strata", "context_length": 262144},
        "compression": {"threshold": 0.875, "threshold_tokens": 229376, "tail_mode": "legacy",
                        "target_ratio": 65536 / 229376},
        "context": {"engine": "ariz-compactacion", "retained_tokens": 65536},
    }
    (tmp_path / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    return config


def dialogo(estimate):
    mensajes = [
        {"role": "system", "content": "Regla de ejemplo para el diálogo de prueba. " * 1800},
        {"role": "user", "content": "La primera intervención permanece."},
        {"role": "assistant", "content": "La respuesta inicial permanece."},
    ]
    bloque = "Una línea sintética con suficientes palabras para llenar parte de la ventana. " * 150
    pareja = [{"role": "user", "content": bloque}, {"role": "assistant", "content": bloque}]
    rondas = math.ceil((225000 - estimate(mensajes)) / estimate(pareja))
    mensajes += [dict(fila) for _ in range(rondas) for fila in pareja]
    mensajes.append({"role": "user", "content": "La consulta activa permanece literal."})
    return mensajes


def test_carga_y_compacta_la_ventana_total(hermes):
    from agent.agent_init import _select_context_engine
    from agent.context_compressor import SUMMARY_PREFIX, ContextCompressor
    from agent.model_metadata import estimate_messages_tokens_rough

    assert _select_context_engine({"context": {"engine": "compressor"}}) is None
    motor = _select_context_engine(hermes)
    assert motor.name == "ariz-compactacion"
    motor.update_model("qwen3.8-flash-next", 262144, base_url="http://127.0.0.1:8081/v1", provider="strata")
    assert motor.threshold_tokens == 229376
    assert not motor.should_compress(229375)
    assert motor.should_compress(229376)

    mensajes = dialogo(estimate_messages_tokens_rough)
    externos = 4500
    total = estimate_messages_tokens_rough(mensajes) + externos
    resumen = SUMMARY_PREFIX + "\n" + ("Resumen de prueba con detalles previos. " * 1150)
    with patch.object(motor, "_generate_summary", return_value=resumen) as generar:
        resultado = motor.compress(mensajes, current_tokens=total, force=True)
    generar.assert_called_once()
    retenidos = externos + estimate_messages_tokens_rough(resultado)
    assert 55000 <= retenidos <= 65536
    assert resultado[0]["content"].startswith(mensajes[0]["content"])
    assert any(resumen in m["content"] for m in resultado)
    assert any(mensajes[-1]["content"] in m["content"] for m in resultado)

    anterior = ContextCompressor("qwen3.8-flash-next", config_context_length=262144,
                                 base_url="http://127.0.0.1:8081/v1", provider="strata",
                                 threshold_percent=0.875, summary_target_ratio=65536 / 229376, tail_mode="legacy")
    with patch.object(anterior, "_generate_summary", return_value=resumen):
        antes = anterior.compress(mensajes, current_tokens=total, force=True)
    assert externos + estimate_messages_tokens_rough(antes) > 65536


def test_entrada_activa_indivisible_se_conserva_y_se_informa_exceso(hermes, caplog):
    from agent.context_compressor import SUMMARY_PREFIX
    from agent.model_metadata import estimate_messages_tokens_rough
    from plugins.context_engine import load_context_engine

    motor = load_context_engine(hermes["context"]["engine"])
    mensajes = dialogo(estimate_messages_tokens_rough)
    grande = "Petición larga que el motor tiene que preservar literalmente. " * 5500
    mensajes[-1]["content"] = grande
    with patch.object(motor, "_generate_summary", return_value=SUMMARY_PREFIX + "\nResumen de prueba"):
        resultado = motor.compress(mensajes, current_tokens=estimate_messages_tokens_rough(mensajes), force=True)
    assert any(grande in m["content"] for m in resultado)
    assert "por encima del objetivo de 65536" in caplog.text


def _aviso(texto):
    """El número que informa la última línea «Compactación:» del registro."""
    fila = [f for f in texto.splitlines() if "Compactación:" in f][-1]
    return int(fila.split("Compactación: ")[1].split()[0])


def _compactar(hermes, caplog, mensajes, total, calibrar=()):
    import logging
    from agent.context_compressor import SUMMARY_PREFIX
    from plugins.context_engine import load_context_engine

    motor = load_context_engine(hermes["context"]["engine"])
    for peticion, real in calibrar:   # lo que Hermes hace en cada llamada: select_context y luego el uso real
        assert motor.select_context(peticion) is None
        motor.update_from_response({"prompt_tokens": real, "completion_tokens": 0, "total_tokens": real})
    resumen = SUMMARY_PREFIX + "\n" + ("Resumen de prueba con detalles previos. " * 1150)
    with caplog.at_level(logging.INFO), patch.object(motor, "_generate_summary", return_value=resumen):
        return motor.compress(mensajes, current_tokens=total, force=True)


def test_un_contexto_fijo_no_se_cuela_por_encima_del_objetivo(hermes, caplog):
    """Revisión de Codex del 2026-12-01, C3: con 15,000 tokens fijos (esquemas de herramientas) y sin más datos,
    repartir la diferencia a medias retenía 68,543 e informaba 62,782. Sin calibración se carga entera como fija."""
    from agent.model_metadata import estimate_messages_tokens_rough as estimar

    mensajes, externos = dialogo(estimar), 15000
    total = estimar(mensajes) + externos
    resultado = _compactar(hermes, caplog, mensajes, total)
    retenidos = externos + estimar(resultado)
    assert any(mensajes[-1]["content"] in m["content"] for m in resultado)
    assert 55000 <= retenidos <= 65536
    assert _aviso(caplog.text) >= retenidos     # lo que informa nunca queda por debajo de lo retenido


def _calibracion(mensajes, estimar, real):
    """Dos peticiones anteriores del mismo diálogo, de tamaños distintos, con su conteo real."""
    sistema = [m for m in mensajes if m["role"] == "system"]
    resto = [m for m in mensajes if m["role"] != "system"]
    return [(sistema + resto[:n], real(estimar(resto[:n]))) for n in (len(resto) // 3, 2 * len(resto) // 3)]


def test_calibrado_un_tokenizador_mas_denso_no_se_carga_como_fijo(hermes, caplog):
    """Revisión de Claude del 2026-11-28: con razón real/estimado de 1.10 y sin contexto fijo, cargar toda la diferencia
    como fija recortaba la cola muy por debajo del objetivo. Con dos peticiones previas medidas, el motor separa la
    razón del contexto fijo y llena el objetivo."""
    from agent.model_metadata import estimate_messages_tokens_rough as estimar

    razon = 1.10
    mensajes = dialogo(estimar)
    total = round(razon * estimar(mensajes))
    assert 225000 * razon <= total <= 260000
    resultado = _compactar(hermes, caplog, mensajes, total, _calibracion(mensajes, estimar, lambda e: round(razon * e)))
    retenidos = razon * estimar(resultado)
    assert 55000 <= retenidos <= 65536
    assert "por encima del objetivo" not in caplog.text
    assert _aviso(caplog.text) >= retenidos - 1


def test_calibrado_el_contexto_fijo_sigue_siendo_fijo(hermes, caplog):
    from agent.model_metadata import estimate_messages_tokens_rough as estimar

    mensajes, externos = dialogo(estimar), 15000
    total = estimar(mensajes) + externos
    resultado = _compactar(hermes, caplog, mensajes, total, _calibracion(mensajes, estimar, lambda e: e + externos))
    retenidos = externos + estimar(resultado)
    assert 55000 <= retenidos <= 65536
    assert _aviso(caplog.text) >= retenidos


def test_sin_calibrar_un_tokenizador_mas_denso_no_pasa_del_objetivo(hermes, caplog):
    """Sin datos para separarlos, la diferencia se trata como fija: la cola puede quedar corta, nunca larga."""
    from agent.model_metadata import estimate_messages_tokens_rough as estimar

    razon = 1.10
    mensajes = dialogo(estimar)
    resultado = _compactar(hermes, caplog, mensajes, round(razon * estimar(mensajes)))
    assert razon * estimar(resultado) <= 65536
