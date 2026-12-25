# -*- coding: utf-8 -*-
"""Presupuestos de tokens: por usuario/dia, global/dia, por minuto del proveedor (L2, capa 15)."""
from __future__ import annotations

import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional

from ikm.contracts.config import LimitsConfig
from ikm.contracts.errors import AbortStage


class BudgetExceededError(AbortStage):
    pass


class BudgetReservation:
    """Representa una reserva de presupuesto."""

    def __init__(self, user_id: str, estimated_tokens: int, reservation_id: str):
        self.user_id = user_id
        self.estimated_tokens = estimated_tokens
        self.reservation_id = reservation_id
        self.actual_tokens: Optional[int] = None
        self.released = False


class BudgetManager:
    """Gestiona presupuestos de tokens por usuario y global."""

    def __init__(self, config: LimitsConfig):
        self.config = config
        self._user_tokens: Dict[str, Dict[str, int]] = {}  # user_id -> {day: tokens}
        self._global_tokens: Dict[str, int] = {}  # day -> tokens
        self._provider_tpm: List = []  # (timestamp, tokens reales) del proveedor
        self._reservations: Dict[str, BudgetReservation] = {}
        # FastAPI atiende en varios hilos: comprobar y reservar es un solo paso.
        self._lock = threading.Lock()

    def _today(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def _user_tokens_today(self, user_id: str) -> int:
        day = self._today()
        return self._user_tokens.get(user_id, {}).get(day, 0)

    def _global_tokens_today(self) -> int:
        return self._global_tokens.get(self._today(), 0)

    def estimate_tokens(self, message: str, context_tokens: int = 2200) -> int:
        """Estima tokens para una consulta (entrada + salida estimada)."""
        # ~4 chars por token
        input_tokens = len(message) // 4 + context_tokens
        output_tokens = self.config.max_output_tokens
        return input_tokens + output_tokens

    def reserve_budget(self, user_id: str, token_estimate: int) -> BudgetReservation:
        """Reserva tokens. Lanza BudgetExceededError si no alcanza.

        Lo reservado y todavia no contabilizado cuenta como gastado: si no,
        varias consultas simultaneas pasan todas por el mismo hueco.
        """
        with self._lock:
            return self._reserve(user_id, token_estimate)

    def _reserve(self, user_id: str, token_estimate: int) -> BudgetReservation:
        pending = list(self._reservations.values())
        pending_total = sum(r.estimated_tokens for r in pending)
        # Verificar presupuesto por usuario
        user_used = self._user_tokens_today(user_id) + sum(
            r.estimated_tokens for r in pending if r.user_id == user_id)
        if user_used + token_estimate > self.config.user_tokens_per_day:
            raise BudgetExceededError(
                "user_budget_exceeded", stage="limits",
                detail={
                    "used": user_used,
                    "requested": token_estimate,
                    "limit": self.config.user_tokens_per_day,
                    "retry_after": "tomorrow",
                },
            )

        # Verificar presupuesto global: ratio sobre la base explicita de
        # config (global_tokens_per_day), no un numero magico local.
        global_used = self._global_tokens_today() + pending_total
        global_limit = int(self.config.global_tokens_per_day_ratio
                           * self.config.global_tokens_per_day)
        if global_used + token_estimate > global_limit:
            raise BudgetExceededError(
                "global_budget_exceeded", stage="limits",
                detail={"retry_after": "tomorrow"},
            )

        # Verificar TPM del proveedor: suma de tokens REALES contabilizados
        # en la ventana de 60s, contra el tope de config con su margen.
        now = time.monotonic()
        window = [(t, tok) for t, tok in self._provider_tpm if t > now - 60]
        self._provider_tpm = window
        tpm_limit = int(self.config.provider_tokens_per_minute
                        * (1 - self.config.provider_tpm_margin))
        if sum(tok for _t, tok in window) + pending_total + token_estimate > tpm_limit:
            raise BudgetExceededError(
                "provider_tpm_exceeded", stage="limits",
                detail={"retry_after": 60},
            )

        reservation_id = f"res_{uuid.uuid4().hex}"
        reservation = BudgetReservation(user_id, token_estimate, reservation_id)
        self._reservations[reservation_id] = reservation
        return reservation

    def record_actual_usage(self, reservation: BudgetReservation, tokens_used: int) -> None:
        """Reemplaza la reserva por el uso real."""
        with self._lock:
            self._record_usage(reservation, tokens_used)

    def _record_usage(self, reservation: BudgetReservation, tokens_used: int) -> None:
        if reservation.released:
            return
        day = self._today()
        # Actualizar contador por usuario
        user_data = self._user_tokens.setdefault(reservation.user_id, {})
        user_data[day] = user_data.get(day, 0) + tokens_used
        # Actualizar contador global
        self._global_tokens[day] = self._global_tokens.get(day, 0) + tokens_used
        # Registrar TPM del proveedor (tokens reales, no requests)
        self._provider_tpm.append((time.monotonic(), tokens_used))
        reservation.actual_tokens = tokens_used
        reservation.released = True
        self._reservations.pop(reservation.reservation_id, None)

    def release_reservation(self, reservation: BudgetReservation) -> None:
        """Libera una reserva sin contabilizar (en caso de error)."""
        if not reservation.released:
            reservation.released = True
            self._reservations.pop(reservation.reservation_id, None)

    def get_remaining_budget(self, user_id: str) -> Dict[str, int]:
        """Devuelve el presupuesto restante del usuario."""
        used = self._user_tokens_today(user_id)
        return {
            "remaining_tokens": max(0, self.config.user_tokens_per_day - used),
            "used_tokens": used,
            "limit_tokens": self.config.user_tokens_per_day,
        }
