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


def test_un_tokenizador_mas_denso_no_se_carga_como_contexto_fijo(hermes, caplog):
    """Con razón real/estimado de 1.10 y sin contexto fijo, la resta ingenua leía 23k de «externos» y recortaba la cola
    (en un diálogo de mensajes más pequeños, hasta el mínimo de 10 con un aviso falso de 85,021) cuando lo retenido
    real quedaba muy por debajo del objetivo; aquí 45,6k de 65,5k. Sin separar fijo de error, se reparte a medias."""
    import logging
    from agent.context_compressor import SUMMARY_PREFIX
    from agent.model_metadata import estimate_messages_tokens_rough as estimar
    from plugins.context_engine import load_context_engine

    razon = 1.10
    motor = load_context_engine(hermes["context"]["engine"])
    mensajes = dialogo(estimar)
    total = round(razon * estimar(mensajes))
    assert 225000 * razon <= total <= 260000      # un diálogo de unos 230k tokens estimados, 250k reales
    resumen = SUMMARY_PREFIX + "\n" + ("Resumen de prueba con detalles previos. " * 1150)
    with caplog.at_level(logging.INFO), patch.object(motor, "_generate_summary", return_value=resumen):
        resultado = motor.compress(mensajes, current_tokens=total, force=True)
    retenidos = razon * estimar(resultado)
    assert 50000 <= retenidos <= 65536
    assert "por encima del objetivo" not in caplog.text
    assert "retenidos estimados, objetivo 65536" in caplog.text
