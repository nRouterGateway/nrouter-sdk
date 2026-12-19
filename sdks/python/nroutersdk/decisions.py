"""Typed models and pre-egress validation for ``POST /v1/decisions``."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Literal, TypedDict, Union

from nroutersdk._errors import nRouterConfigurationError
from nroutersdk._options import HostName, build_extra_body, vet_extra

MAX_QUESTIONS = 1000
MAX_QUESTION_KEY_LEN = 128
MIN_CRITERIA_ITEMS = 2
MAX_CRITERIA_ITEMS = 255


class DecisionTextPart(TypedDict):
    type: Literal["text"]
    text: str


class DecisionImageUrlPart(TypedDict):
    type: Literal["image_url"]
    image_url: dict[str, str]


class DecisionInlineDataPart(TypedDict):
    type: Literal["inline_data"]
    inline_data: dict[str, str]


DecisionPart = Union[str, DecisionTextPart, DecisionImageUrlPart, DecisionInlineDataPart]
DecisionInput = Union[str, Mapping[str, Any], Sequence[DecisionPart]]


class _NoulQuestionRequired(TypedDict):
    type: Literal["noul"]
    instructions: str


class NoulQuestion(_NoulQuestionRequired, total=False):
    criteria: Mapping[str, str] | None


class ChoiceQuestion(TypedDict):
    type: Literal["choice"]
    instructions: str
    criteria: Mapping[str, str | None]


class RubricQuestion(TypedDict):
    type: Literal["rubric", "score"]
    instructions: str
    criteria: Sequence[str]


DecisionQuestion = Union[NoulQuestion, ChoiceQuestion, RubricQuestion]


class NoulAnswer(TypedDict):
    type: Literal["noul"]
    probability: float
    confidence: float


class ChoiceAnswer(TypedDict):
    type: Literal["choice"]
    choice: str
    probabilities: dict[str, float]
    confidence: float


class RubricAnswer(TypedDict):
    type: Literal["rubric"]
    score: float
    probabilities: dict[str, float]
    confidence: float


DecisionAnswer = Union[NoulAnswer, ChoiceAnswer, RubricAnswer]


class _DecisionUsageRequired(TypedDict):
    input_tokens: int
    output_tokens: int
    total_tokens: int


class DecisionUsage(_DecisionUsageRequired, total=False):
    cached_input_tokens: int


class DecisionResponse(TypedDict):
    id: str
    object: Literal["decision"]
    model: str
    answers: dict[str, DecisionAnswer]
    usage: DecisionUsage


def _validate_input_value(value: Any, field_name: str) -> None:
    if isinstance(value, str):
        if not value.strip():
            raise nRouterConfigurationError(
                f"decisions.create() `{field_name}` string must not be empty"
            )
        return
    if isinstance(value, Mapping):
        if len(value) == 0:
            raise nRouterConfigurationError(
                f"decisions.create() `{field_name}` object must not be empty"
            )
        return
    if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        if len(value) == 0:
            raise nRouterConfigurationError(
                f"decisions.create() `{field_name}` array must not be empty"
            )
        return
    raise nRouterConfigurationError(
        f"decisions.create() `{field_name}` must be a non-empty string, mapping, or sequence of parts"
    )


def _validate_question(key: str, q: Any) -> None:
    if not isinstance(key, str) or len(key) == 0 or len(key) > MAX_QUESTION_KEY_LEN:
        raise nRouterConfigurationError(
            f"decision question key {key!r} must be 1..={MAX_QUESTION_KEY_LEN} characters"
        )
    if not isinstance(q, Mapping):
        raise nRouterConfigurationError(f"decision question {key!r} must be a mapping")
    instructions = q.get("instructions")
    if not isinstance(instructions, str) or not instructions.strip():
        raise nRouterConfigurationError(
            f"decision question {key!r} requires a non-empty `instructions` string"
        )
    q_type = q.get("type")
    if q_type == "noul":
        criteria = q.get("criteria")
        if criteria is not None:
            if not isinstance(criteria, Mapping) or len(criteria) > 2:
                raise nRouterConfigurationError(
                    f"decision question {key!r} (noul) criteria must be omitted, None, or a 2-key mapping"
                )
        return
    if q_type == "choice":
        criteria = q.get("criteria")
        if not isinstance(criteria, Mapping):
            raise nRouterConfigurationError(
                f"decision question {key!r} (choice) requires a `criteria` mapping"
            )
        if not (MIN_CRITERIA_ITEMS <= len(criteria) <= MAX_CRITERIA_ITEMS):
            raise nRouterConfigurationError(
                f"decision question {key!r} (choice) must define {MIN_CRITERIA_ITEMS}..={MAX_CRITERIA_ITEMS} "
                f"criteria options (got {len(criteria)})"
            )
        return
    if q_type in ("rubric", "score"):
        criteria = q.get("criteria")
        if not isinstance(criteria, Sequence) or isinstance(criteria, (str, bytes, bytearray)):
            raise nRouterConfigurationError(
                f"decision question {key!r} ({q_type}) requires a `criteria` sequence of ordered levels"
            )
        if not (MIN_CRITERIA_ITEMS <= len(criteria) <= MAX_CRITERIA_ITEMS):
            raise nRouterConfigurationError(
                f"decision question {key!r} ({q_type}) must define {MIN_CRITERIA_ITEMS}..={MAX_CRITERIA_ITEMS} "
                f"criteria levels (got {len(criteria)})"
            )
        for level in criteria:
            if not isinstance(level, str) or not level.strip():
                raise nRouterConfigurationError(
                    f"decision question {key!r} ({q_type}) criteria entries must be non-empty strings"
                )
        return
    raise nRouterConfigurationError(
        f"decision question {key!r} has unsupported type {q_type!r}; expected 'noul', 'choice', or 'rubric'"
    )


def build_decision_payload(
    *,
    model: str,
    input: DecisionInput | None = None,
    state: DecisionInput | None = None,
    questions: Mapping[str, DecisionQuestion],
    user: str | None = None,
    metadata: Mapping[str, Any] | None = None,
    host: HostName | None = None,
    guardrails: Sequence[str] | None = None,
    kwargs: dict[str, Any],
) -> dict[str, Any]:
    """Validate and build a ``POST /v1/decisions`` JSON payload."""
    vet_extra(kwargs)
    if "stream" in kwargs and kwargs["stream"] is not None:
        raise nRouterConfigurationError(
            "POST /v1/decisions is strictly buffered and does not support `stream`"
        )
    if not isinstance(model, str) or not model.strip():
        raise nRouterConfigurationError("decisions.create() requires a non-empty `model`")

    has_input = input is not None
    has_state = state is not None
    if has_input == has_state:
        raise nRouterConfigurationError(
            "decisions.create() requires exactly one of `input` or `state` (mutually exclusive)"
        )
    if has_input:
        _validate_input_value(input, "input")
    else:
        _validate_input_value(state, "state")

    if not isinstance(questions, Mapping):
        raise nRouterConfigurationError("decisions.create() requires a `questions` mapping")
    if not (1 <= len(questions) <= MAX_QUESTIONS):
        raise nRouterConfigurationError(
            f"decisions.create() `questions` must contain 1..={MAX_QUESTIONS} entries (got {len(questions)})"
        )
    for key, q in questions.items():
        _validate_question(key, q)

    payload: dict[str, Any] = {
        **kwargs,
        "model": model,
        "questions": dict(questions),
    }
    if has_input:
        payload["input"] = list(input) if isinstance(input, Sequence) and not isinstance(input, (str, bytes, bytearray)) else (dict(input) if isinstance(input, Mapping) else input)
    else:
        payload["state"] = list(state) if isinstance(state, Sequence) and not isinstance(state, (str, bytes, bytearray)) else (dict(state) if isinstance(state, Mapping) else state)
    if user is not None:
        payload["user"] = user
    if metadata is not None:
        payload["metadata"] = dict(metadata)

    payload.update(
        build_extra_body(
            guardrails=guardrails,
            host=host,
        )
    )
    return payload
