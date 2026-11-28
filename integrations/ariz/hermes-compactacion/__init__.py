"""Motor de contexto personal que presupuesta todo lo retenido después de compactar."""

from contextvars import ContextVar
import logging

from agent.context_compressor import ContextCompressor
from agent.model_metadata import estimate_messages_tokens_rough
from hermes_cli.config import load_config_readonly

NOMBRE = "ariz-compactacion"
_cola = ContextVar("ariz_compactacion_cola", default=None)
_log = logging.getLogger(__name__)
_MARGEN_MARCADORES = 512  # Marcador de resumen, roles y referencias que añade Hermes al ensamblar.
# `current_tokens` es un conteo real y `messages` se estima: su diferencia mezcla contexto fijo (esquemas de
# herramientas) y error del estimador, y sólo con esos dos datos no se separan. Se reparte a medias: la mitad es fija y
# la otra mitad es un error proporcional que también afectará a lo que se retenga. Así ninguna hipótesis extrema domina:
# cargarlo todo como fijo dejaba la cola en 10 mensajes con un tokenizador un 10 % más denso.
_FRACCION_FIJA = 0.5


class Compactacion(ContextCompressor):
    name = NOMBRE

    def __init__(self, config):
        self.objetivo = config["context"]["retained_tokens"]
        modelo = config["model"]
        ajuste = config["compression"]
        if type(self.objetivo) is not int or not 0 < self.objetivo < modelo["context_length"]:
            raise ValueError("context.retained_tokens debe estar entre 1 y el tamaño del contexto")
        super().__init__(
            model=modelo["default"], provider=modelo["provider"],
            config_context_length=modelo["context_length"],
            threshold_percent=ajuste["threshold"], threshold_tokens_cap=ajuste.get("threshold_tokens"),
            summary_target_ratio=ajuste["target_ratio"], tail_mode=ajuste["tail_mode"],
            protect_first_n=ajuste["protect_first_n"], protect_last_n=ajuste["protect_last_n"],
            min_tail_user_messages=ajuste["min_tail_user_messages"],
            abort_on_summary_failure=ajuste.get("abort_on_summary_failure", False),
        )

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
        diferencia = max(0, (current_tokens or 0) - antes)
        externos = round(diferencia * _FRACCION_FIJA)  # P. ej. esquemas de herramientas fuera de messages.
        escala = 1 + (diferencia - externos) / max(1, antes)  # Real por estimado de lo que sí está en messages.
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
