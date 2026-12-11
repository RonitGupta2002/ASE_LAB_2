"""Task 3 cost levers: stable prompt prefixes and per-task model routing."""

from __future__ import annotations

from typing import Any

from mini_agent.agent import Agent, LOOPS
from mini_agent.policies import ContextPolicy, Message, POLICIES, PolicyContext


class PrefixCachePolicy(ContextPolicy):
    """Keep invariant initial messages together before the changing transcript."""

    name = "prefix_cache"
    _PREFIX_KINDS = ("system", "task", "memory")

    def __init__(self, ctx: PolicyContext, **options: Any) -> None:
        super().__init__(ctx, **options)
        self.calls = 0
        self.prefix_tokens_total = 0
        self.last_prefix_tokens = 0

    def prepare(self, messages: list[Message], step: int) -> list[Message]:
        prefix_end = 0
        while prefix_end < len(messages) and messages[prefix_end].kind in self._PREFIX_KINDS:
            prefix_end += 1

        initial = messages[:prefix_end]
        rank = {kind: index for index, kind in enumerate(self._PREFIX_KINDS)}
        stable_prefix = sorted(initial, key=lambda message: rank[message.kind])
        ordered = [*stable_prefix, *messages[prefix_end:]]

        self.calls += 1
        self.last_prefix_tokens = sum(message.tokens for message in stable_prefix)
        self.prefix_tokens_total += self.last_prefix_tokens
        return ordered

    def stats(self) -> dict[str, Any]:
        return {
            "prefix_cache_calls": self.calls,
            "stable_prefix_tokens_last_call": self.last_prefix_tokens,
            "stable_prefix_tokens_total": self.prefix_tokens_total,
        }


class TaskRouter(Agent):
    """Select a model from task IDs before starting each trajectory."""

    name = "task_router"

    def __init__(
        self,
        *args: Any,
        routes: dict[str, str] | None = None,
        default_model: str | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        if routes is not None and not isinstance(routes, dict):
            raise TypeError("routes must be a JSON object mapping task IDs to model IDs")
        self.routes = routes or {}
        for task_id, model in self.routes.items():
            if not isinstance(task_id, str) or not task_id.strip():
                raise ValueError("route task IDs must be non-empty strings")
            if not isinstance(model, str) or not model.strip():
                raise ValueError(f"route for {task_id!r} must name a model")
        if default_model is not None and (
            not isinstance(default_model, str) or not default_model.strip()
        ):
            raise ValueError("default_model must be a non-empty model ID")
        self.default_model = default_model

    def run(self, task: dict) -> Any:
        task_id = task.get("id")
        if not isinstance(task_id, str) or not task_id:
            raise ValueError("task routing requires a non-empty task ID")

        selected_model = self.routes.get(task_id, self.default_model or self.llm.model)
        if not selected_model:
            raise ValueError("no model selected; set --model or --loop-options default_model")

        self.llm.model = selected_model
        result = super().run(task)
        result.policy_stats = {
            **result.policy_stats,
            "routed_model": selected_model,
            "routing_basis": "task_id" if task_id in self.routes else "default",
        }
        return result


POLICIES[PrefixCachePolicy.name] = PrefixCachePolicy
LOOPS[TaskRouter.name] = TaskRouter
