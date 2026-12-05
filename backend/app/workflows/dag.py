import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class StepDefinition:
    key: str
    role: str
    depends_on: tuple[str, ...] = ()


class DAGExecutor:
    def __init__(
        self,
        steps: list[StepDefinition],
        runners: dict[str, Callable[[dict[str, Any]], Awaitable[Any]]],
    ) -> None:
        self.steps = steps
        self.runners = runners

    async def run(self, initial: dict[str, Any]) -> dict[str, Any]:
        outputs = dict(initial)
        completed = {
            step.key for step in self.steps if step.key in outputs
        }
        while len(completed) < len(self.steps):
            ready = [
                step
                for step in self.steps
                if step.key not in completed
                and all(dependency in completed for dependency in step.depends_on)
            ]
            if not ready:
                raise RuntimeError("workflow contains a dependency cycle")
            results = await asyncio.gather(
                *[self.runners[step.key](dict(outputs)) for step in ready]
            )
            for step, result in zip(ready, results, strict=True):
                outputs[step.key] = result
                completed.add(step.key)
        return outputs
