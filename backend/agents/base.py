from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel

from backend.core.exceptions import MaxIterationsError
from backend.core.logging_config import get_logger


class AgentConfig(BaseModel):
    name: str
    max_iterations: int = 5
    description: str = ""


class BaseAgent(ABC):
    def __init__(self, config: AgentConfig) -> None:
        self.config = config
        self._iteration_count = 0
        self.logger = get_logger(config.name)

    def _tick(self) -> None:
        """Increment iteration counter and raise if limit exceeded."""
        self._iteration_count += 1
        if self._iteration_count > self.config.max_iterations:
            raise MaxIterationsError(self.config.name, self.config.max_iterations)

    def reset(self) -> None:
        self._iteration_count = 0

    @property
    def iteration_count(self) -> int:
        return self._iteration_count

    @abstractmethod
    async def run(self, state: dict[str, Any]) -> dict[str, Any]:
        ...
