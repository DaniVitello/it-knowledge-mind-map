# -*- coding: utf-8 -*-
"""Abuse: off-topic quota, reduced quota for new accounts, global switch (L2, layer 15)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from ikm.contracts.config import LimitsConfig


class AbuseEventKind:
    RATE_LIMIT = "rate_limit"
    OFFTOPIC = "offtopic"
    CSRF = "csrf"
    AUTH_FAILURE = "auth_failure"
    MANUAL = "manual"


class AbuseTracker:
    """Tracks abuse events per user and IP."""

    def __init__(self, config: LimitsConfig):
        self.config = config
        self._events: List[Dict[str, Any]] = []
        self._offtopic_counts: Dict[str, int] = {}  # user_id -> count today
        self._new_account_cutoff: Dict[str, datetime] = {}  # user_id -> created_at
        self._global_switch: bool = True  # global switch

    def record_event(self, user_id: Optional[str], ip_hash: str, kind: str) -> None:
        """Records an abuse event."""
        self._events.append({
            "user_id": user_id,
            "ip_hash": ip_hash,
            "kind": kind,
            "created_at": datetime.now(timezone.utc).isoformat(),
        })

    def record_new_account(self, user_id: str) -> None:
        """Records that an account is new (reduced quota for the first 24h)."""
        self._new_account_cutoff[user_id] = datetime.now(timezone.utc)

    def is_new_account(self, user_id: str) -> bool:
        """Checks whether the account is less than 24h old."""
        created = self._new_account_cutoff.get(user_id)
        if not created:
            return False
        return datetime.now(timezone.utc) - created < timedelta(hours=24)

    def new_account_quota_factor(self, user_id: str) -> float:
        """Returns the reduction factor for new accounts (0.5)."""
        if self.is_new_account(user_id):
            return self.config.new_account_factor
        return 1.0

    def record_offtopic(self, user_id: str) -> int:
        """Records an off-topic query. Returns the current count."""
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        key = f"{user_id}:{day}"
        self._offtopic_counts[key] = self._offtopic_counts.get(key, 0) + 1
        return self._offtopic_counts[key]

    def offtopic_exceeded(self, user_id: str) -> bool:
        """Checks whether the user exceeded the off-topic quota (2 per day)."""
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        key = f"{user_id}:{day}"
        return self._offtopic_counts.get(key, 0) >= self.config.offtopic_per_day

    def is_global_switch_on(self) -> bool:
        """Checks whether the global switch is on."""
        return self._global_switch

    def turn_global_switch_off(self) -> None:
        """Turns the global switch off (chatbot disabled)."""
        self._global_switch = False

    def turn_global_switch_on(self) -> None:
        """Turns the global switch on."""
        self._global_switch = True

    def events_by_user(self, user_id: str) -> List[Dict[str, Any]]:
        """Returns a user's abuse events."""
        return [e for e in self._events if e["user_id"] == user_id]

    def events_by_ip(self, ip_hash: str) -> List[Dict[str, Any]]:
        """Returns an IP's abuse events."""
        return [e for e in self._events if e["ip_hash"] == ip_hash]
