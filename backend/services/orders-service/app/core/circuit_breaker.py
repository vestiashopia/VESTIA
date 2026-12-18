"""Circuit breaker pour les appels HTTP vers les autres microservices.

Sans lui, quand un service est en panne, chaque requête attend son délai d'expiration
(jusqu'à 5 s × 3 essais pour le catalogue) : les workers d'orders-service s'épuisent et
la panne se propage. Le disjoncteur coupe le circuit après N échecs consécutifs et répond
immédiatement 503 pendant reset_timeout secondes, puis laisse passer UNE requête d'essai :

    CLOSED ──N échecs──► OPEN ──reset_timeout──► HALF_OPEN ──succès──► CLOSED
                          ▲                          │
                          └──────────échec───────────┘
"""

import logging
import time
from collections.abc import Callable

logger = logging.getLogger(__name__)

CLOSED, OPEN, HALF_OPEN = "CLOSED", "OPEN", "HALF_OPEN"


class CircuitBreaker:
    def __init__(
        self,
        name: str,
        failure_threshold: int = 5,
        reset_timeout: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.name = name
        self.failure_threshold = failure_threshold
        self.reset_timeout = reset_timeout
        self._clock = clock
        self._state = CLOSED
        self._failures = 0
        self._opened_at = 0.0
        self._trial_in_flight = False

    @property
    def state(self) -> str:
        if self._state == OPEN and self._clock() - self._opened_at >= self.reset_timeout:
            return HALF_OPEN
        return self._state

    def allow_request(self) -> bool:
        """True si l'appel peut partir. En HALF_OPEN, une seule requête d'essai à la fois."""
        state = self.state
        if state == CLOSED:
            return True
        if state == HALF_OPEN and not self._trial_in_flight:
            self._state = HALF_OPEN
            self._trial_in_flight = True
            return True
        return False

    def record_success(self) -> None:
        if self._state != CLOSED:
            logger.info("Circuit %s fermé : le service répond de nouveau", self.name)
        self._state = CLOSED
        self._failures = 0
        self._trial_in_flight = False

    def record_failure(self) -> None:
        self._trial_in_flight = False
        self._failures += 1
        if self._state == HALF_OPEN or self._failures >= self.failure_threshold:
            if self._state != OPEN:
                logger.warning("Circuit %s ouvert après %s échec(s) : réponses 503 immédiates pendant %ss",
                               self.name, self._failures, self.reset_timeout)
            self._state = OPEN
            self._opened_at = self._clock()

    def snapshot(self) -> dict:
        return {"state": self.state, "consecutive_failures": self._failures}
