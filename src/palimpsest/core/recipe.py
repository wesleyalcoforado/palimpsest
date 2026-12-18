"""A recipe is an ordered list of filter steps with parameters."""
import hashlib
import json
from dataclasses import dataclass, field

import numpy as np


@dataclass
class Step:
    id: str
    kind: str
    params: dict = field(default_factory=dict)
    enabled: bool = True


@dataclass
class Recipe:
    steps: "list[Step]" = field(default_factory=list)

    def to_json(self) -> str:
        return json.dumps([vars(s) for s in self.steps], sort_keys=True)

    @classmethod
    def from_json(cls, text: str) -> "Recipe":
        return cls([Step(**d) for d in json.loads(text)])

    def prefix_key(self, upto_step_id: str, ignore_in_last: tuple = ()) -> str:
        """Stable hash of the enabled steps up to and including `upto_step_id`.

        Step ids are ignored (they are labels); kind, params and order count.
        `ignore_in_last` names params of the final step that do not change what
        it computes (e.g. a neural step's post-hoc threshold).
        """
        ids = [s.id for s in self.steps]
        if upto_step_id not in ids:
            raise KeyError(upto_step_id)
        upto = ids.index(upto_step_id)
        payload = []
        for i, s in enumerate(self.steps[: upto + 1]):
            if s.enabled:
                params = {k: v for k, v in s.params.items()
                          if not (i == upto and k in ignore_in_last)}
                payload.append([s.kind, params])
        return hashlib.sha1(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:16]


def apply(recipe: Recipe, img: np.ndarray, scale: float = 1.0, upto: "str | None" = None):
    """Run the enabled algorithmic steps; neural and pair steps are skipped here."""
    from .filters import REGISTRY

    out = img
    for step in recipe.steps:
        if step.enabled:
            spec = REGISTRY.get(step.kind)
            if spec is not None and spec.family == "algorithmic":
                out = spec.fn(out, {**spec.defaults, **step.params}, scale)
        if upto is not None and step.id == upto:
            break
    return out
