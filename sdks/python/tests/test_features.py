from __future__ import annotations

import pytest

from nroutersdk import (
    apply_prompt,
    build_sampling_params,
    create_memory,
    prompt_extra_body,
    prompt_template,
    prompt_variables,
    parse_sse,
    render_prompt,
    system_variable_conflicts,
    with_variables,
)
from nroutersdk._errors import (
    is_retryable,
    nRouterConfigurationError,
    nRouterRequestError,
)
from nroutersdk._options import build_extra_body, vet_extra


def test_prompt_selection_maps_to_gateway_fields():
    selection = prompt_template("  tpl_123  ", {"name": "Ada"})
    assert prompt_extra_body(selection) == {
        "nrouter_prompt_template_id": "tpl_123",
        "nrouter_prompt_variables": {"name": "Ada"},
    }


def test_prompt_version_id_maps_and_requires_template_id():
    selection = prompt_template("  tpl_123  ", {"name": "Ada"}, version_id="  ver_456  ")
    assert selection.version_id == "ver_456"
    merged = with_variables(selection, {"lang": "es"})
    assert merged.version_id == "ver_456"
    assert prompt_extra_body(merged) == {
        "nrouter_prompt_template_id": "tpl_123",
        "nrouter_prompt_version_id": "ver_456",
        "nrouter_prompt_variables": {"name": "Ada", "lang": "es"},
    }
    applied = apply_prompt({}, selection)
    assert applied["prompt_template_id"] == "tpl_123"
    assert applied["prompt_version_id"] == "ver_456"

    with pytest.raises(nRouterConfigurationError, match="prompt_template_id"):
        build_extra_body(prompt_version_id="ver_456")
    assert build_extra_body(prompt_version_id="   ") == {}


def test_web_search_maps_to_gateway_field_and_refuses_non_bool():
    assert build_extra_body(web_search=True) == {"nrouter_web_search": True}
    assert build_extra_body(web_search=False) == {"nrouter_web_search": False}
    with pytest.raises(nRouterConfigurationError, match="boolean"):
        build_extra_body(web_search="yes")  # type: ignore[arg-type]


def test_version_id_must_be_a_string_in_both_the_builder_and_the_helper():
    with pytest.raises(nRouterConfigurationError, match="UUID string"):
        build_extra_body(prompt_template_id="tpl", prompt_version_id=7)  # type: ignore[arg-type]
    with pytest.raises(nRouterRequestError, match="UUID string"):
        prompt_template("tpl", version_id=7)  # type: ignore[arg-type]


def test_a_whitespace_template_id_does_not_satisfy_a_version_pin():
    with pytest.raises(nRouterConfigurationError, match="prompt_template_id"):
        build_extra_body(prompt_template_id="   ", prompt_version_id="ver")
    assert build_extra_body(prompt_template_id="   ") == {}


def test_a_blank_or_absent_version_is_never_emitted():
    blank = prompt_template("tpl", version_id="   ")
    assert blank.version_id is None
    assert prompt_extra_body(blank) == {"nrouter_prompt_template_id": "tpl"}
    assert apply_prompt({}, prompt_template("tpl")) == {"prompt_template_id": "tpl"}


def test_web_search_none_is_omitted_and_an_integer_is_not_a_boolean():
    assert build_extra_body(web_search=None) == {}
    with pytest.raises(nRouterConfigurationError, match="nrouter_web_search"):
        build_extra_body(web_search=1)  # type: ignore[arg-type]


def test_wire_field_constants_are_exported_from_the_package_root():
    import nroutersdk

    assert nroutersdk.PROMPT_TEMPLATE_ID_FIELD == "nrouter_prompt_template_id"
    assert nroutersdk.PROMPT_VERSION_ID_FIELD == "nrouter_prompt_version_id"
    assert nroutersdk.PROMPT_VARIABLES_FIELD == "nrouter_prompt_variables"
    assert nroutersdk.WEB_SEARCH_FIELD == "nrouter_web_search"
    assert nroutersdk.PROMPT_WIRE_FIELDS == (
        "nrouter_prompt_template_id",
        "nrouter_prompt_version_id",
        "nrouter_prompt_variables",
    )
    assert {
        "PROMPT_TEMPLATE_ID_FIELD",
        "PROMPT_VERSION_ID_FIELD",
        "PROMPT_VARIABLES_FIELD",
        "WEB_SEARCH_FIELD",
    } <= set(nroutersdk.__all__)


def test_a_non_string_template_id_is_refused_not_silently_dropped():
    """Dropping the id while sending the variables renders the ASSIGNED prompt
    instead: a different prompt, with no error. `uuid.UUID` is the value a
    caller is most likely to pass."""
    import uuid

    with pytest.raises(nRouterConfigurationError, match="prompt_template_id"):
        build_extra_body(
            prompt_template_id=uuid.UUID(int=1),  # type: ignore[arg-type]
            prompt_variables={"name": "Ada"},
        )


def test_applying_another_template_drops_the_previous_templates_version():
    """A version belongs to one template, and the gateway answers 404 for a
    version of a different one, so the old pin must not follow the new id."""
    options = apply_prompt({}, prompt_template("tpl_a", version_id="ver_a"))
    assert apply_prompt(options, prompt_template("tpl_b")) == {"prompt_template_id": "tpl_b"}


def test_reapplying_the_same_template_keeps_its_version_pin():
    """The drop is for a DIFFERENT template only: re-applying the pinned
    template (e.g. to add variables) must not silently unpin the version."""
    options = apply_prompt({}, prompt_template("tpl_a", version_id="ver_a"))
    assert apply_prompt(options, prompt_template("tpl_a", {"tone": "terse"})) == {
        "prompt_template_id": "tpl_a",
        "prompt_version_id": "ver_a",
        "prompt_variables": {"tone": "terse"},
    }


def test_variables_only_is_a_supported_prompt_selection():
    assert prompt_extra_body(prompt_variables({"name": "Ada"})) == {
        "nrouter_prompt_variables": {"name": "Ada"}
    }


def test_prompt_helpers_do_not_mutate_inputs():
    selection = prompt_template("tpl", {"a": "1"})
    merged = with_variables(selection, {"a": "2", "b": "3"})
    assert selection.variables == {"a": "1"}
    assert merged.variables == {"a": "2", "b": "3"}
    assert apply_prompt({"prompt_variables": {"a": "0"}}, merged)["prompt_variables"] == {
        "a": "2",
        "b": "3",
    }


def test_empty_prompt_id_is_refused():
    with pytest.raises(nRouterRequestError):
        prompt_template("  ")


def test_cache_true_is_omitted_and_false_is_sent():
    assert build_extra_body(cache=True) == {}
    assert build_extra_body(cache=False) == {"nrouter_cache": False}


def test_guardrails_map_onto_the_gateway_field_instead_of_being_refused():
    """`guardrail_ids` USED to raise, and that refusal was correct when it was
    written: no gateway read a per-request guardrail field, so sending one
    reached the provider as an unrecognized argument.

    The gateway now reads `nrouter_guardrails` (74b6970). Keeping the refusal
    would make the SDK the reason a shipped feature is unreachable — the exact
    inversion of what the refusal existed to prevent.
    """
    assert build_extra_body(guardrails=["pii-strict", "gr_1"]) == {
        "nrouter_guardrails": ["pii-strict", "gr_1"]
    }
    # Empty expresses no selection, so it is OMITTED rather than sent as `[]`.
    # An empty list on the wire is a caller asking for something; omission is
    # the caller asking for nothing, and only the second is true here.
    assert build_extra_body(guardrails=[]) == {}
    assert build_extra_body() == {}


def test_more_than_eight_guardrails_is_refused_locally():
    # The spec publishes the ceiling; refusing here costs nothing and refusing
    # at the gateway costs a round trip that names no option.
    with pytest.raises(nRouterConfigurationError, match="guardrails"):
        build_extra_body(guardrails=[f"g{n}" for n in range(9)])


def test_fallbacks_map_onto_the_gateway_field():
    assert build_extra_body(fallbacks=["gpt-4o-mini", "claude-haiku"]) == {
        "nrouter_fallbacks": ["gpt-4o-mini", "claude-haiku"]
    }
    assert build_extra_body(fallbacks=[]) == {}


def test_optimize_maps_onto_the_gateway_field_and_refuses_other_values():
    for strategy in ("quality", "balanced", "cost"):
        assert build_extra_body(optimize=strategy) == {"nrouter_optimize": strategy}
    assert build_extra_body() == {}
    with pytest.raises(nRouterConfigurationError, match="balanced"):
        build_extra_body(optimize="cheap")  # type: ignore[arg-type]


def test_cost_band_maps_onto_the_gateway_field_and_refuses_other_values():
    for band in ("low", "mid", "high"):
        assert build_extra_body(cost_band=band) == {"nrouter_cost_band": band}
    assert build_extra_body() == {}
    with pytest.raises(nRouterConfigurationError, match="cost_band"):
        build_extra_body(cost_band="ultra")  # type: ignore[arg-type]


def test_nrouter_auto_combines_optimize_cost_band_and_fallbacks_and_rejects_blank():
    body = build_extra_body(
        optimize="cost",
        cost_band="low",
        fallbacks=[
            "gpt-4o-mini",
            "claude-haiku-4-5",
            "gemini-2.5-flash",
            "deepseek/deepseek-chat",
        ],
    )
    assert body == {
        "nrouter_optimize": "cost",
        "nrouter_cost_band": "low",
        "nrouter_fallbacks": [
            "gpt-4o-mini",
            "claude-haiku-4-5",
            "gemini-2.5-flash",
            "deepseek/deepseek-chat",
        ],
    }
    with pytest.raises(nRouterConfigurationError, match="fallbacks"):
        build_extra_body(fallbacks=["   "])


def test_host_is_an_open_lowercase_key_mapped_onto_the_gateway_field_and_header():
    from nroutersdk import HOST_EXAMPLES, format_host, nRouter
    from nroutersdk.client import _prepare_default_headers

    # Examples, not the set: the SDK must not refuse a host added after its
    # release. The gateway is the one that refuses an unknown host.
    assert HOST_EXAMPLES == (
        "azure",
        "bedrock",
        "vertex",
        "openai",
        "anthropic",
        "deepinfra",
    )
    for host in (*HOST_EXAMPLES, "a-host-added-later", "new_host2"):
        assert build_extra_body(host=host) == {"nrouter_host": host}
        assert format_host(host) == host
        assert _prepare_default_headers(host=host)["x-nr-host"] == host

    client = nRouter(api_key="sk-nrouter-test-1234", host="azure")
    assert client._nrouter_headers["x-nr-host"] == "azure"
    client.close()

    # Shape only: never a header-injection vector, never empty, never a value
    # the gateway's exact lowercase match could not accept.
    for bad in ("", " azure", "Azure", "azure\r\n", "az ure", "-azure", "azure/x", 7):
        with pytest.raises(nRouterConfigurationError, match="nrouter_host"):
            build_extra_body(host=bad)  # type: ignore[arg-type]
        with pytest.raises(nRouterConfigurationError):
            _prepare_default_headers(host=bad)  # type: ignore[arg-type]


def test_served_host_header_is_parsed_next_to_cost():
    from nroutersdk import nRouterResponseMeta

    meta = nRouterResponseMeta.from_headers(
        {"X-NR-Host": "bedrock", "x-nr-request-cost": "0.000042", "x-nr-cost-status": "exact"}
    )
    assert meta.host == "bedrock"
    assert meta.cost == 0.000042
    assert "x-nr-host" in nRouterResponseMeta.HEADER_NAMES
    # Absent on a refusal before any provider call: never a guessed host.
    assert nRouterResponseMeta.from_headers({"x-nr-request-id": "r"}).host is None


def test_more_than_four_fallbacks_is_refused_locally():
    with pytest.raises(nRouterConfigurationError, match="fallbacks"):
        build_extra_body(fallbacks=["a", "b", "c", "d", "e"])


def test_a_local_refusal_is_the_configuration_class_the_other_sdks_raise():
    """`_configuration_error` said CONFIGURATION and built a REQUEST error.

    JS raises `nRouterConfigurationError` (kind `configuration`) and Go returns
    `KindConfiguration` with `Status: 0` for these exact ceiling and
    empty-entry refusals. Python named the helper `_configuration_error`,
    documented it as "permanent, never retried", and then constructed
    `nRouterRequestError` — the class the gateway's own `invalid_request` 400s
    arrive as. A caller branching on the class could not tell a refusal that
    never left the process from one the gateway billed a round trip for.

    THE RELATION, stated rather than assumed: the configuration class IS a
    subclass of `nRouterRequestError`, deliberately. This is a published
    package (PyPI `nrouter-sdk`), and every `except nRouterRequestError:`
    already wrapped around these builders must keep catching. A sibling class
    would have been a silent break dressed as a fix. What the subclass does NOT
    inherit is the part that was untrue: it carries no HTTP status, because
    nothing was ever sent.
    """
    with pytest.raises(nRouterConfigurationError) as excinfo:
        build_extra_body(fallbacks=["a", "b", "c", "d", "e"])
    err = excinfo.value

    assert err.code == "configuration"
    # A local refusal never received a status. 400 would be a number the
    # gateway never sent, on an error the gateway never saw.
    assert err.status_code is None
    # The property the kind exists for: permanent, so an `if is_retryable(e)`
    # loop cannot spin on it without ever making a request.
    assert is_retryable(err) is False

    assert issubclass(nRouterConfigurationError, nRouterRequestError)
    # And it is reachable by a customer, not just by this test's private import
    # — a class no one can `except` is not a classification.
    import nroutersdk

    assert nroutersdk.nRouterConfigurationError is nRouterConfigurationError
    assert "nRouterConfigurationError" in nroutersdk.__all__


def test_every_spec_extra_body_field_is_reachable_from_the_builder():
    """The builder's OUTPUT is the spec's field set, in both directions.

    Asserting `EXTRA_BODY_FIELDS == spec` only compares two constants. A field
    declared in the tuple but never wired into `build_extra_body` — or wired
    behind a branch nothing can reach — passes that comparison while the
    feature stays unreachable from Python, and the Go
    (`TestExtraBodyFieldsCoversEveryEmittableField`) and JS ("the emittable
    fields and the SPEC agree in BOTH directions") equivalents go red. The
    constant is the claim; the builder's output is the evidence.

    So: build with EVERY option populated, and compare the emitted keys to the
    spec both ways. Emitting a key the spec does not carry is a dead option the
    gateway forwards to the provider verbatim; failing to emit one the spec
    carries is a shipped feature no Python caller can reach without
    hand-rolling `extra_body`.
    """
    import json
    from pathlib import Path

    from nroutersdk import _options

    spec_path = (
        Path(__file__).resolve().parents[3] / "spec" / "nrouter-sdk-spec.json"
    )
    spec_fields = set(json.loads(spec_path.read_text())["extra_body_fields"])

    emitted = build_extra_body(
        prompt_template_id="tpl",
        prompt_version_id="ver",
        prompt_variables={"k": "v"},
        web_search=True,
        fallbacks=["gpt-4o-mini"],
        guardrails=["pii-strict"],
        optimize="cost",
        cost_band="mid",
        host="azure",
        tags={"env": "prod"},
        # `cache=True` is the gateway default and is deliberately OMITTED, so
        # only `False` can put `nrouter_cache` on the wire. Populating this
        # with `True` would make the "every field is emittable" half of this
        # test pass by omission.
        cache=False,
    )

    assert set(emitted) == spec_fields
    # The constant must still agree with both — it is what the rest of the SDK
    # reads to know the closed set.
    assert set(_options.EXTRA_BODY_FIELDS) == spec_fields


def test_extra_body_tenancy_fields_are_refused():
    # Same helper, same kind: `vet_extra` refuses before egress too, and Go
    # builds both of these with the one `configErr`.
    with pytest.raises(nRouterConfigurationError, match="tenancy"):
        vet_extra({"organization_id": "spoof"})


def test_sampling_policy_matches_claude_top_p_rule():
    assert (
        build_sampling_params(
            advanced=False,
            model="anthropic/claude-sonnet",
            temperature=0.7,
            top_p=0.5,
        )
        == {}
    )
    assert build_sampling_params(
        advanced=True,
        model="anthropic/claude-sonnet",
        temperature=0.7,
        top_p=0.5,
    ) == {"top_p": 0.5}
    assert build_sampling_params(
        advanced=True,
        model="openai/gpt-5",
        temperature=0.7,
        top_p=0.5,
    ) == {"temperature": 0.7, "top_p": 0.5}
    assert build_sampling_params(
        advanced=True,
        model="openai/gpt-5",
        temperature=0.7,
        top_p=1,
    ) == {"temperature": 0.7}


def test_bad_sampling_values_are_refused_only_when_advanced():
    assert (
        build_sampling_params(
            advanced=False,
            model="x",
            top_p=2,
        )
        == {}
    )
    with pytest.raises(nRouterRequestError):
        build_sampling_params(advanced=True, model="x", top_p=2)


@pytest.mark.asyncio
async def test_memory_stores_copies_and_refuses_tenancy_fields():
    memory = create_memory()
    message = {"role": "user", "content": [{"type": "text", "text": "hi"}]}
    await memory.add(message)
    message["content"][0]["text"] = "changed"
    stored = await memory.messages()
    assert stored == [{"role": "user", "content": [{"type": "text", "text": "hi"}]}]
    stored[0]["content"][0]["text"] = "mutated"
    assert (await memory.messages())[0]["content"][0]["text"] == "hi"

    with pytest.raises(nRouterRequestError):
        await memory.add({"role": "user", "content": "hi", "team_id": "team"})


def test_system_variable_conflicts_are_in_gateway_order():
    assert system_variable_conflicts({"model": "fake", "org_name": "fake"}) == [
        "org_name",
        "model",
    ]


@pytest.mark.asyncio
async def test_memory_accepts_tool_and_developer_roles():
    memory = create_memory()
    await memory.add({"role": "developer", "content": "instructions"})
    await memory.add({"role": "user", "content": "calc"})
    await memory.add({"role": "tool", "tool_call_id": "c1", "content": "42"})
    msgs = await memory.messages()
    assert len(msgs) == 3
    assert msgs[0]["role"] == "developer"
    assert msgs[1]["role"] == "user"
    assert msgs[2]["role"] == "tool"


@pytest.mark.asyncio
async def test_memory_accepts_assistant_null_content_with_tool_calls():
    memory = create_memory()
    await memory.add({
        "role": "assistant",
        "content": None,
        "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "f", "arguments": "{}"}}],
    })
    msgs = await memory.messages()
    assert len(msgs) == 1
    assert msgs[0]["role"] == "assistant"
    assert msgs[0]["content"] is None
    assert len(msgs[0]["tool_calls"]) == 1


def test_sliding_window_preserves_system_prompt():
    from nroutersdk.memory import sliding_window

    msgs = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "1"},
        {"role": "assistant", "content": "2"},
        {"role": "user", "content": "3"},
        {"role": "assistant", "content": "4"},
    ]
    pruned = sliding_window(msgs, max_messages=3, preserve_system=True)
    assert len(pruned) == 3
    assert pruned[0]["role"] == "system"
    assert pruned[0]["content"] == "sys"
    assert pruned[1]["content"] == "3"
    assert pruned[2]["content"] == "4"


@pytest.mark.asyncio
async def test_memory_messages_sliding_window():
    memory = create_memory()
    await memory.add({"role": "system", "content": "sys"})
    await memory.add({"role": "user", "content": "1"})
    await memory.add({"role": "assistant", "content": "2"})
    windowed = await memory.messages(max_messages=2, preserve_system=True)
    assert len(windowed) == 2
    assert windowed[0]["role"] == "system"
    assert windowed[1]["content"] == "2"
    assert len(await memory.messages()) == 3


def test_render_prompt_whitespace_and_types():
    tpl = "Hello {{name}}! Age: {{  age  }}, active: {{ active }}."
    out = render_prompt(tpl, {"name": "Alice", "age": 30, "active": True})
    assert out == "Hello Alice! Age: 30, active: True."


def test_render_prompt_prevents_recursive_expansion():
    tpl = "Expanded: {{a}}"
    out = render_prompt(tpl, {"a": "{{b}}", "b": "final"})
    assert out == "Expanded: {{b}}"


def test_render_prompt_regex_backreference_safety():
    tpl = "Path: {{win_path}}, Price: {{price}}"
    # \1 or \g<...> in values must not be processed as regex escapes
    out = render_prompt(tpl, {"win_path": r"C:\test\1\new", "price": "$100"})
    assert out == r"Path: C:\test\1\new, Price: $100"


def test_render_prompt_non_strict_and_strict():
    tpl = "Greeting: {{hello}}, missing: {{world}}"
    assert render_prompt(tpl, {"hello": "hi"}) == "Greeting: hi, missing: {{world}}"

    with pytest.raises(nRouterRequestError, match="world"):
        render_prompt(tpl, {"hello": "hi"}, strict=True)


def test_render_prompt_system_variables_precedence():
    tpl = "Model: {{model}}, Caller: {{user}}"
    out = render_prompt(
        tpl,
        {"model": "caller-model", "user": "alice"},
        system_variables={"model": "claude-3-7-sonnet"},
    )
    assert out == "Model: claude-3-7-sonnet, Caller: alice"


def test_parse_sse_robustness():
    raw = (
        ": keep-alive\r\r"
        "data: ping\r\r"
        "event: content_block_delta\n"
        "data: line1\n"
        "data:   indented_line2\n\n"
        "data: [DONE]"
    )
    events = parse_sse(raw)
    assert len(events) == 3
    assert events[0] == {"data": "ping"}
    assert events[1] == {
        "event": "content_block_delta",
        "data": "line1\n  indented_line2",
    }
    assert events[2] == {"data": "[DONE]"}


def test_cleartext_is_limited_to_loopback_and_rejects_credentials():
    from nroutersdk.client import _resolve_base_url

    for allowed in [
        "http://127.0.0.1:4000/v1",
        "http://[::1]:4000/v1",
        "http://localhost:4000/v1",
        "https://api.nrouter.ai/v1",
    ]:
        assert _resolve_base_url(allowed) == allowed.rstrip("/")

    for refused in [
        "http://api.nrouter.ai/v1",
        "http://192.0.2.10:4000/v1",
        "ftp://127.0.0.1/v1",
        "https://user:pass@api.nrouter.ai/v1",
        "not-a-url",
    ]:
        with pytest.raises(ValueError):
            _resolve_base_url(refused)


# covers: SDK-10, SDK-12
def test_parse_stream_frame_in_band_guardrail_blocked():
    from nroutersdk import nRouterGuardrailBlockedError, parse_stream_frame, nRouterResponseMeta

    meta = nRouterResponseMeta(request_id="req_test_123", guardrails="blocked")
    error_frame = '{"error":{"type":"guardrail_blocked","message":"the response was withheld by an output guardrail"}}'

    with pytest.raises(nRouterGuardrailBlockedError) as exc_info:
        parse_stream_frame("error", error_frame, meta=meta)

    err = exc_info.value
    assert err.code == "guardrail_blocked"
    assert "withheld" in str(err)
    assert err.request_id == "req_test_123"

    # Also test valid data chunk
    chunk = parse_stream_frame(None, '{"choices":[{"delta":{"content":"hello"}}]}', meta=meta)
    assert chunk is not None
    assert chunk["choices"][0]["delta"]["content"] == "hello"

    # Done chunk
    assert parse_stream_frame(None, "[DONE]", meta=meta) is None




