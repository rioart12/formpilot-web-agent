"""
EventBus: lightweight async pub/sub for PersonalBrain task lifecycle events.

Responsibilities:
- Accept BrainEvent emissions from PersonalBrain and capabilities.
- Fan out to all registered async subscribers for a given task_id.
- Keep a per-task event log for late WebSocket subscribers.

This is intentionally thin infrastructure.
It does not implement persistence, filtering, or replay beyond the in-process log.
"""

import asyncio
import logging
from collections import defaultdict
from typing import Awaitable, Callable, Dict, List

from agent.brain.models import BrainEvent

logger = logging.getLogger("PCA.EventBus")

# Subscriber type: async callable that receives a BrainEvent
Subscriber = Callable[[BrainEvent], Awaitable[None]]


class EventBus:
    """
    In-process async event bus scoped to a single PersonalBrain instance.

    Usage:
        bus = EventBus()
        bus.subscribe(task_id, my_async_handler)
        await bus.emit(event)
    """

    def __init__(self) -> None:
        # task_id -> list of async subscriber callbacks
        self._subscribers: Dict[str, List[Subscriber]] = defaultdict(list)
        # Global subscribers listening to all tasks
        self._global_subscribers: List[Subscriber] = []
        # task_id -> ordered list of all events emitted (for replay to late subscribers)
        self._log: Dict[str, List[BrainEvent]] = defaultdict(list)

    def subscribe(self, task_id: str, callback: Subscriber) -> None:
        """Register an async callback for all events on task_id."""
        self._subscribers[task_id].append(callback)

    def unsubscribe(self, task_id: str, callback: Subscriber) -> None:
        """Remove a previously registered callback."""
        subs = self._subscribers.get(task_id, [])
        if callback in subs:
            subs.remove(callback)

    def subscribe_all(self, callback: Subscriber) -> None:
        """Register an async callback for all events across all tasks."""
        if callback not in self._global_subscribers:
            self._global_subscribers.append(callback)

    def unsubscribe_all(self, callback: Subscriber) -> None:
        """Remove a global subscriber callback."""
        if callback in self._global_subscribers:
            self._global_subscribers.remove(callback)

    async def emit(self, event: BrainEvent) -> None:
        """
        Append the event to the log and notify all current subscribers.

        Subscriber exceptions are caught and logged; they do not interrupt delivery
        to other subscribers.
        """
        self._log[event.task_id].append(event)
        for callback in list(self._subscribers.get(event.task_id, [])):
            try:
                await callback(event)
            except Exception as exc:
                logger.error(
                    "EventBus subscriber error for task %s event %s: %s",
                    event.task_id,
                    event.type.value if hasattr(event.type, "value") else str(event.type),
                    exc,
                )
        for callback in list(self._global_subscribers):
            try:
                await callback(event)
            except Exception as exc:
                logger.error(
                    "EventBus global subscriber error for task %s event %s: %s",
                    event.task_id,
                    event.type.value if hasattr(event.type, "value") else str(event.type),
                    exc,
                )


    def get_history(self, task_id: str) -> List[BrainEvent]:
        """Return all events emitted so far for a task (for replay)."""
        return list(self._log.get(task_id, []))

    def clear(self, task_id: str) -> None:
        """Remove all subscribers and history for a completed/failed task."""
        self._subscribers.pop(task_id, None)
        self._log.pop(task_id, None)
