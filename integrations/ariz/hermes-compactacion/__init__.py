"""Motor de contexto personal que presupuesta todo lo retenido después de compactar."""

from collections import deque
from contextvars import ContextVar
import logging

from agent.context_compressor import ContextCompressor
from agent.model_metadata import estimate_messages_tokens_rough
from hermes_cli.config import load_config_readonly

NOMBRE = "ariz-compactacion"
_cola = ContextVar("ariz_compactacion_cola", default=None)
_log = logging.getLogger(__name__)
_MARGEN_MARCADORES = 512  # Marcador de resumen, roles y referencias que añade Hermes al ensamblar.
# `current_tokens` es un conteo real y `messages` se estima: su diferencia mezcla contexto fijo (prompt de sistema,
# esquemas de herramientas) y error proporcional del estimador, y con un solo par no se separan. Cada petición deja un
# par (estimado de sus mensajes sin el sistema, conteo real); con dos de tamaños distintos, real = fijo + razón ×
# estimado. Sin ellos la diferencia se carga entera como fija: la cola puede quedar corta, pero lo retenido no pasa del
# objetivo (repartirla a medias retenía 68,543 de 65,536 con 15,000 fijos: revisión de Codex del 2026-12-01, C3).
_PARES = 256                # las peticiones desde la última compactación, de todos los tamaños
_SEPARACION_MINIMA = 4096   # estimados que tienen que separar las peticiones para medir la razón
_RAZON = (0.5, 2.0)         # una razón fuera de esto no mide el estimador, y no se usa


def calibrar(pares):
    """(fijo, razón) de los pares (estimado, real), o None. La razón sale de una recta por mínimos cuadrados y el fijo
    es el mayor residuo, para que ningún par observado quede por encima de lo que se predice."""
    if len(pares) < 2 or max(e for e, _ in pares) - min(e for e, _ in pares) < _SEPARACION_MINIMA:
        return None
    media_e, media_r = sum(e for e, _ in pares) / len(pares), sum(r for _, r in pares) / len(pares)
    razon = (sum((e - media_e) * (r - media_r) for e, r in pares) / sum((e - media_e) ** 2 for e, _ in pares))
    if not _RAZON[0] <= razon <= _RAZON[1]:
        return None
    return max(0, max(r - razon * e for e, r in pares)), razon


class Compactacion(ContextCompressor):
    name = NOMBRE

    def __init__(self, config):
        self.objetivo = config["context"]["retained_tokens"]
        modelo = config["model"]
        ajuste = config["compression"]
        if type(self.objetivo) is not int or not 0 < self.objetivo < modelo["context_length"]:
            raise ValueError("context.retained_tokens debe estar entre 1 y el tamaño del contexto")
        self._pares, self._pendiente = deque(maxlen=_PARES), None
        super().__init__(
            model=modelo["default"], provider=modelo["provider"],
            config_context_length=modelo["context_length"],
            threshold_percent=ajuste["threshold"], threshold_tokens_cap=ajuste.get("threshold_tokens"),
            summary_target_ratio=ajuste["target_ratio"], tail_mode=ajuste["tail_mode"],
            protect_first_n=ajuste["protect_first_n"], protect_last_n=ajuste["protect_last_n"],
            min_tail_user_messages=ajuste["min_tail_user_messages"],
            abort_on_summary_failure=ajuste.get("abort_on_summary_failure", False),
        )

    def update_model(self, model, *args, **kwargs):
        antes = (getattr(self, "model", None), getattr(self, "provider", None))
        super().update_model(model, *args, **kwargs)
        if (self.model, self.provider) != antes:   # otro tokenizador: la razón medida ya no vale
            self._pares.clear()

    def select_context(self, request_messages, **kwargs):
        """Sólo observa la petición (devuelve None): apunta su estimado sin el sistema, que cuenta como fijo."""
        filas = [m for m in request_messages if m.get("role") != "system"]
        self._pendiente = estimate_messages_tokens_rough(filas, charge_stale_thinking=self._stale_thinking_on_wire())
        return None

    def update_from_response(self, usage):
        super().update_from_response(usage)
        estimado, self._pendiente = self._pendiente, None
        real = (usage or {}).get("prompt_tokens") or 0
        if estimado and real > 0:
            self._pares.append((estimado, real))

    @ContextCompressor.tail_token_budget.getter
    def tail_token_budget(self):
        ambito = _cola.get()
        return ambito[1] if ambito and ambito[0] is self else super().tail_token_budget

    def _tail_soft_ceiling(self, token_budget):
        ambito = _cola.get()
        # Durante esta compactación, el margen ya se reservó para el resumen y sus marcadores.
        return min(token_budget, ambito[1]) if ambito and ambito[0] is self else super()._tail_soft_ceiling(token_budget)

    def _tail_row_pricer(self, messages):
        precio_nativo = super()._tail_row_pricer(messages)
        ambito = _cola.get()
        if not ambito or ambito[0] is not self:
            return precio_nativo
        # El presupuesto total se mide con el estimador de la petición, incluso para imágenes y herramientas.
        return lambda i: max(precio_nativo(i), estimate_messages_tokens_rough(messages[i:i + 1]))

    def compress(self, messages, current_tokens=None, focus_topic=None, force=False, memory_context="",
                 bypass_cooldown=False):
        """Ajusta la cola al objetivo total y deja que Hermes preserve las entradas indivisibles."""
        cobra_razonamiento = self._stale_thinking_on_wire()
        antes = estimate_messages_tokens_rough(messages, charge_stale_thinking=cobra_razonamiento)
        medida = calibrar(self._pares)
        if medida:
            # Si el conteo de ahora pide más fijo que lo medido (otras herramientas), manda el de ahora.
            externos, escala = max(medida[0], round((current_tokens or 0) - medida[1] * antes)), medida[1]
        else:
            externos, escala = max(0, (current_tokens or 0) - antes), 1
        fin_cabecera = self._align_boundary_forward(messages, self._protect_head_size(messages))
        cabecera = estimate_messages_tokens_rough(messages[:fin_cabecera])
        # El tope de generación lo cuenta el proveedor y la retención la estima Hermes.
        reserva_resumen = self.max_summary_tokens * 5 // 4 + _MARGEN_MARCADORES
        disponibles = max(1, round((self.objetivo - externos) / escala) - cabecera - reserva_resumen)
        estado = _cola.set((self, disponibles))
        anteriores = self.compression_count
        try:
            resultado = super().compress(messages, current_tokens=current_tokens, focus_topic=focus_topic,
                                         force=force, memory_context=memory_context, bypass_cooldown=bypass_cooldown)
        finally:
            _cola.reset(estado)
        if self.compression_count > anteriores:
            self._pares.clear()   # la próxima petición tiene otra forma: se vuelve a medir
            retenidos = externos + round(escala * estimate_messages_tokens_rough(
                resultado, charge_stale_thinking=cobra_razonamiento))
            if retenidos > self.objetivo:
                _log.warning("Compactación: %d tokens retenidos estimados, por encima del objetivo de %d",
                             retenidos, self.objetivo)
            else:
                _log.info("Compactación: %d tokens retenidos estimados, objetivo %d", retenidos, self.objetivo)
        return resultado


def register(ctx):
    ctx.register_context_engine(Compactacion(load_config_readonly()))
