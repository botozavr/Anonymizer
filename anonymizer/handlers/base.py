from dataclasses import dataclass, field


@dataclass
class HandlerResult:
    status: str
    replacements: int = 0
    warnings: list[str] = field(default_factory=list)
