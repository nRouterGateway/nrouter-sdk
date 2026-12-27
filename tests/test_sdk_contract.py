import json
import os
import re
import sys
import unittest
from pathlib import Path

try:
    import httpx2 as httpx
except ImportError:
    import httpx as httpx


# The SDK is this repo now, not a subdirectory of nrouter-ent-ai-hub. It moved
# out on 2026-08-26, so ROOT and SDK_ROOT are the same place.
ROOT = Path(__file__).resolve().parents[1]
SDK_ROOT = ROOT
PYTHON_SDK = SDK_ROOT / "sdks" / "python"
sys.path.insert(0, str(PYTHON_SDK))

from nroutersdk import (  # noqa: E402
    AsyncnRouter,
    nRouter,
    nRouterConfigurationError,
    nRouterCreditError,
    nRouterError,
    nRouterGuardrailBlockedError,
    nRouterRateLimitError,
    nRouterRequestError,
    nRouterResponseMeta,
    nRouterServiceError,
    is_retryable,
)


class SpecContractTests(unittest.TestCase):
    def test_spec_does_not_advertise_unmounted_control_plane(self) -> None:
        spec = json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text())
        mounted_paths = {endpoint["path"] for endpoint in spec["supported_endpoints"]}
        self.assertIn("/v1/models", mounted_paths)
        self.assertIn("control_plane", spec["unsupported_endpoints"])
        self.assertNotIn(
            "nrouter_apis",
            spec,
            "control-plane/dashboard APIs are not part of the gateway SDK contract",
        )

    def test_spec_endpoints_match_gateway_routes(self) -> None:
        spec = json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text())
        spec_routes = {e["path"] for e in spec["supported_endpoints"]}
        service_routes = {e["path"] for e in spec.get("service_endpoints", [])}
        self.assertEqual(
            service_routes,
            {"/capabilities", "/mcp", "/mcp/{server_id}"},
            "spec.service_endpoints must enumerate the 3 non-/v1 customer service routes",
        )
        gateway_routes_file = (
            ROOT.parent / "nrouter-rust-gateway" / "src" / "http" / "routes.rs"
        )
        try:
            if gateway_routes_file.exists():
                text = gateway_routes_file.read_text()
                gateway_v1_routes = {
                    r.replace("{*", "{")
                    for r in re.findall(r'"(/v1[^"]*)"', text)
                }
                self.assertEqual(spec_routes, gateway_v1_routes)
                api_routes_match = re.search(
                    r"fn api_routes\(\).*?^\}",
                    text,
                    flags=re.DOTALL | re.MULTILINE,
                )
                self.assertIsNotNone(api_routes_match, "gateway api_routes() is missing")
                gateway_customer_routes = {
                    r.replace("{*", "{")
                    for r in re.findall(
                        r'\.route\(\s*"([^"]+)"', api_routes_match.group(0)
                    )
                }
                self.assertEqual(len(gateway_customer_routes), 19)
                self.assertEqual(spec_routes | service_routes, gateway_customer_routes)
        except (OSError, PermissionError):
            pass

    def test_spec_uses_only_canonical_public_contract(self) -> None:
        spec_path = SDK_ROOT / "spec" / "nrouter-sdk-spec.json"
        spec = json.loads(spec_path.read_text())

        self.assertEqual(spec["$schema"], "https://nrouter.ai/sdk-spec/v1")
        # DERIVED, not hardcoded. This literal was a FIFTH coupled version site
        # that the "version lives in four places" test did not know about, so a
        # release bump failed here with a message about the spec rather than
        # about the bump. Comparing to the package is the invariant that was
        # meant all along.
        self.assertEqual(spec["version"], __import__("nroutersdk").__version__)
        self.assertEqual(spec["base_url"], "https://api.nrouter.ai/v1")
        self.assertEqual(spec["env_var"], "NROUTER_API_KEY")
        response_headers = set(spec["response_headers"])
        generated_contract = json.loads(
            (SDK_ROOT / "spec" / "gateway-response-headers.json").read_text()
        )
        self.assertEqual(response_headers, set(generated_contract["headers"]))

        gateway_contract = (
            ROOT.parent / "nrouter-rust-gateway" / "src" / "http" / "nr_headers.rs"
        )
        try:
            if gateway_contract.exists():
                gateway_text = re.sub(
                    r"/\*.*?\*/", "", gateway_contract.read_text(), flags=re.DOTALL
                )
                emitted_body = re.search(
                    r"pub fn all_emitted_names\(\).*?\{\s*&\[(.*?)\]\s*\}",
                    gateway_text,
                    flags=re.DOTALL,
                )
                self.assertIsNotNone(emitted_body, "gateway all_emitted_names() is missing")
                cache_contract = gateway_contract.parents[1] / "proxy" / "cache.rs"
                cache_text = re.sub(
                    r"/\*.*?\*/",
                    "",
                    cache_contract.read_text() if cache_contract.exists() else "",
                    flags=re.DOTALL,
                )
                definition_pattern = r'^pub const ([A-Z_]+): &str = "(x-nr-[^"]+)";'
                all_gateway_definitions = dict(
                    re.findall(definition_pattern, gateway_text, flags=re.MULTILINE)
                )
                internal_body = re.search(
                    r"pub const INTERNAL_WEBHOOK_HEADERS:.*?=\s*&\[(.*?)\];",
                    gateway_text,
                    flags=re.DOTALL,
                )
                self.assertIsNotNone(
                    internal_body, "gateway internal-header registry is missing"
                )
                internal_names = {
                    entry.strip()
                    for entry in re.sub(
                        r"//.*$", "", internal_body.group(1), flags=re.MULTILINE
                    ).split(",")
                    if entry.strip()
                }
                self.assertTrue(internal_names, "gateway internal-header registry is empty")
                self.assertEqual(
                    internal_names - all_gateway_definitions.keys(),
                    set(),
                )
                # REQUEST headers the gateway accepts (`x-nr-compress`, …) are
                # defined in the same module but are never emitted, so they are
                # not response-header contract. Derived from the accepted
                # registry, never listed here.
                accepted_body = re.search(
                    r"pub fn all_accepted_request_names\(\).*?\{\s*&\[(.*?)\]\s*\}",
                    gateway_text,
                    flags=re.DOTALL,
                )
                self.assertIsNotNone(
                    accepted_body, "gateway accepted-request-header registry is missing"
                )
                accepted_names = {
                    entry.strip().rsplit("::", 1)[-1]
                    for entry in re.sub(
                        r"//.*$", "", accepted_body.group(1), flags=re.MULTILINE
                    ).split(",")
                    if entry.strip()
                }
                self.assertTrue(accepted_names, "gateway accepted-request registry is empty")
                uncommented_body = re.sub(
                    r"//.*$", "", emitted_body.group(1), flags=re.MULTILINE
                )
                entries = [
                    entry.strip() for entry in uncommented_body.split(",") if entry.strip()
                ]
                gateway_definitions = {
                    name: value
                    for name, value in all_gateway_definitions.items()
                    if name not in internal_names and (name not in accepted_names or name in entries)
                }
                cache_pairs = re.findall(
                    definition_pattern,
                    cache_text,
                    flags=re.MULTILINE,
                )
                cache_definitions = {
                    f"crate::proxy::cache::{name}": value
                    for name, value in cache_pairs
                }
                definitions = gateway_definitions | cache_definitions
                definitions.update(
                    {
                        name: value
                        for name, value in cache_pairs
                        if name not in gateway_definitions
                    }
                )
                referenced = []
                invalid_entries = []
                for entry in entries:
                    match = re.fullmatch(
                        r"(?:crate::proxy::cache::)?[A-Z][A-Z0-9_]*", entry
                    )
                    if match:
                        referenced.append(match.group(0))
                    else:
                        invalid_entries.append(entry)
                self.assertFalse(
                    invalid_entries,
                    f"gateway emitted-header registry has unparseable entries: {invalid_entries}",
                )
                self.assertTrue(referenced, "gateway all_emitted_names() is empty")
                self.assertEqual(set(referenced) - definitions.keys(), set())
                emitted_headers = {definitions[name] for name in referenced}
                declared_public_headers = set(gateway_definitions.values()) | {
                    value for _, value in cache_pairs
                }
                self.assertEqual(declared_public_headers, emitted_headers)
                self.assertEqual(response_headers, emitted_headers)
        except (OSError, PermissionError):
            pass

        self.assertEqual(spec["version"], __import__("nroutersdk").__version__)

        # DERIVED from the package, not a hand-listed set. The old literal held
        # four names; the spec advertising a fifth would have failed here with
        # "sets differ" while the real invariant — every class the spec names is
        # importable by a customer — went unstated. A name in the spec with no
        # class behind it is what makes `except nRouterNotFoundError` an
        # ImportError.
        import nroutersdk

        exported_error_names = {
            name for name in nroutersdk.__all__ if name.endswith("Error")
        }
        spec_error_names = {entry["class"] for entry in spec["errors"].values()}
        self.assertTrue(
            spec_error_names <= exported_error_names,
            f"spec names classes the package does not export: "
            f"{sorted(spec_error_names - exported_error_names)}",
        )

    def test_spec_advertises_cache_only_on_executable_buffered_text_routes(
        self,
    ) -> None:
        spec = json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text())
        cached = {
            "/v1/chat/completions",
            "/v1/completions",
            "/v1/messages",
            "/v1/responses",
        }
        for endpoint in spec["supported_endpoints"]:
            self.assertEqual(
                "cache" in endpoint["features"], endpoint["path"] in cached
            )
        self.assertIn(
            "nrouter_cache",
            spec["extra_body_fields"],
        )
        # `bypass` is the third outcome the gateway emits: the request opted out
        # (`nrouter_cache: false`), the call streamed, or the org disabled the
        # cache. A contract listing only hit/miss taught SDKs to classify it as
        # unknown.
        self.assertEqual(
            set(spec["response_headers"]["x-nr-response-cache"]["values"]),
            {"hit", "miss", "bypass"},
        )
        self.assertIn("x-nr-response-cache-age", spec["response_headers"])

    # ------------------------------------------------------------------
    # The refusal codes now on the wire.
    #
    # A KEY-SET pin, and that is the whole point of writing it separately.
    # `test_spec_matches_gateway_contract` already walks `spec["errors"]` — but
    # it only reads each entry's `class` and asserts the package exports it, so
    # it is BLIND to a key that is never there: delete an entry and the set of
    # classes is unchanged, the assertion still passes, and the SDK stops
    # naming a code the gateway sends. `codes = list(spec["errors"])` in
    # conformance/check_conformance.py has the same blindness for the same
    # reason. Nothing asserted WHICH codes must exist until this test.
    #
    # The four below became customer-visible with the per-request routing and
    # guardrail overrides (gateway 74b6970). They are all 400s in the request
    # class: the caller sent something the gateway can name and refuse before
    # any provider egress, so nothing was reserved and nothing was spent, and
    # a retry of the identical body is refused identically.
    # ------------------------------------------------------------------
    WIRE_REFUSAL_CODES = {
        "input_too_large",
        "max_output_tokens_too_large",
        "fallback_not_allowed",
        "guardrail_not_found",
        "guardrail_misconfigured",
        "image_input_unsupported",
        "cost_band_unsatisfiable",
    }

    WAF_REFUSAL_CODES = {
        "waf_method_not_allowed": 405,
        "waf_uri_too_long": 414,
        "waf_malformed_path": 400,
        "waf_malformed_headers": 400,
        "waf_ambiguous_length": 400,
        "waf_headers_too_large": 431,
        "waf_unsupported_media_type": 415,
        "waf_body_too_large": 413,
        "waf_body_too_complex": 400,
        "waf_body_read_timeout": 408,
    }

    GUARDRAIL_BEARING_ENDPOINTS = {
        ("POST", "/v1/chat/completions"),
        ("POST", "/v1/completions"),
        ("POST", "/v1/decisions"),
        ("POST", "/v1/embeddings"),
        ("POST", "/v1/images/generations"),
        ("POST", "/v1/videos"),
        ("POST", "/v1/audio/speech"),
        ("POST", "/v1/audio/transcriptions"),
        ("POST", "/v1/messages"),
        ("POST", "/v1/messages/count_tokens"),
        ("POST", "/v1/responses"),
        ("POST", "/v1/audio/translations"),
    }

    def test_spec_errors_name_every_waf_edge_refusal_code(self) -> None:
        spec = json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text())
        missing = sorted(set(self.WAF_REFUSAL_CODES) - set(spec["errors"]))
        self.assertEqual(missing, [], f"spec missing edge WAF error codes: {missing}")
        for code, expected_http in sorted(self.WAF_REFUSAL_CODES.items()):
            entry = spec["errors"][code]
            self.assertEqual(sorted(entry), ["class", "description", "http"], code)
            self.assertEqual(entry["http"], expected_http, code)
            self.assertEqual(entry["class"], "nRouterRequestError", code)
            self.assertTrue(entry["description"].strip(), code)

    def test_spec_advertises_guardrails_on_all_twelve_guardrail_routes(self) -> None:
        spec = json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text())
        actual = {
            (ep["method"], ep["path"])
            for ep in spec["supported_endpoints"]
            if "guardrails" in ep["features"]
        }
        self.assertEqual(actual, self.GUARDRAIL_BEARING_ENDPOINTS)

    KEY_HOST_REFUSAL_CODES = ("model_not_on_key_host", "host_not_allowed_for_key")

    def test_spec_publishes_key_default_host_modes_and_refusal_codes(self) -> None:
        spec = json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text())
        for code in self.KEY_HOST_REFUSAL_CODES:
            self.assertIn(code, spec["errors"], f"spec missing key-host code {code}")
            entry = spec["errors"][code]
            self.assertEqual(sorted(entry), ["class", "description", "http"], code)
            self.assertEqual(entry["http"], 403, code)
            self.assertEqual(entry["class"], "nRouterError", code)
            self.assertIn("nothing was spent", entry["description"], code)
            self.assertIn("only", entry["description"], code)
        self.assertIn(
            "hosts that serve", spec["errors"]["model_not_on_key_host"]["description"]
        )

        key_host = spec["key_default_host"]
        self.assertEqual(set(key_host["modes"]), {"prefer", "only"})
        self.assertEqual(key_host["default_mode"], "prefer")
        prefer = key_host["modes"]["prefer"]
        only = key_host["modes"]["only"]
        self.assertIn("BYOK", prefer)
        self.assertIn("nrouter/auto", prefer)
        self.assertIn("nrouter_host", prefer)
        for code in self.KEY_HOST_REFUSAL_CODES:
            self.assertIn(code, only)
        self.assertIn("nrouter/auto", only)
        self.assertIn("x-nr-host", key_host["description"])

        # The per-call pin documents what an `only` key does to it.
        host_field = spec["extra_body_fields"]["nrouter_host"]
        host_header = spec["request_headers"]["x-nr-host"]
        for text in (host_field["description"], host_header["description"]):
            self.assertIn("host_not_allowed_for_key", text)

        # Public repo: no internal storage or schema names leak into the contract.
        blob = json.dumps(key_host) + json.dumps(
            {c: spec["errors"][c] for c in self.KEY_HOST_REFUSAL_CODES}
        )
        for internal in ("VerificationToken", "default_host_mode", "nrouter.", "cogs"):
            self.assertNotIn(internal, blob)

    def test_spec_errors_name_every_refusal_code_on_the_wire(self) -> None:
        spec = json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text())
        missing = sorted(self.WIRE_REFUSAL_CODES - set(spec["errors"]))
        self.assertEqual(
            missing,
            [],
            "the gateway sends these `error.code` values and the spec does not "
            "name them, so no SDK can map them and every one arrives as an "
            "unclassified refusal",
        )
        for code in sorted(self.WIRE_REFUSAL_CODES):
            entry = spec["errors"][code]
            # Same shape as every other entry — a new key here would be a
            # second schema for one section.
            self.assertEqual(
                sorted(entry),
                ["class", "description", "http"],
                f"{code} does not use the shape the other errors entries use",
            )
            expected_http = 422 if code == "guardrail_misconfigured" else 400
            self.assertEqual(entry["http"], expected_http, f"{code} is a pre-egress refusal")
            self.assertEqual(entry["class"], "nRouterRequestError")
            self.assertTrue(entry["description"].strip(), f"{code} has no description")

    def test_spec_names_guardrail_misconfigured_as_non_retryable_422(self) -> None:
        spec = json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text())
        self.assertIn("guardrail_misconfigured", spec["errors"])
        entry = spec["errors"]["guardrail_misconfigured"]
        self.assertEqual(entry["http"], 422)
        self.assertEqual(entry["class"], "nRouterRequestError")
        self.assertIn("not retryable", entry["description"].lower())
        self.assertIn("rule", entry["description"].lower())

    def test_spec_publishes_rate_limit_unavailable_and_pot_fallback_fallbacks_ineligible(
        self,
    ) -> None:
        spec = json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text())
        self.assertIn("rate_limit_unavailable", spec["errors"])
        rl_entry = spec["errors"]["rate_limit_unavailable"]
        self.assertEqual(sorted(rl_entry), ["class", "description", "http"])
        self.assertEqual(rl_entry["http"], 503)
        self.assertEqual(rl_entry["class"], "nRouterServiceError")
        self.assertTrue(rl_entry["description"].strip())

        pot_fallback = spec["response_headers"]["x-nr-pot-fallback"]
        self.assertIn("fallbacks_ineligible", pot_fallback["values"])

    def test_spec_extra_body_carries_the_per_request_routing_and_guardrail_overrides(
        self,
    ) -> None:
        """`nrouter_fallbacks` and `nrouter_guardrails` are READ by the gateway.

        That is what puts them here rather than nowhere: the field set is CLOSED
        (`extra_body_fields` is the whole of what the gateway takes off a body),
        and anything absent from it is forwarded to the provider verbatim and
        rejected there. A per-request override the SDKs cannot express is a
        feature only our own surfaces can reach.
        """
        spec = json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text())
        fields = spec["extra_body_fields"]

        for name, ceiling in (("nrouter_fallbacks", 4), ("nrouter_guardrails", 8)):
            self.assertIn(name, fields, f"{name} is absent from extra_body_fields")
            entry = fields[name]
            self.assertEqual(entry["type"], "array", f"{name} is a list of names")
            # The ceiling is PUBLISHED, not folklore. Without it every SDK
            # either invents its own limit or sends an over-long list and
            # learns the real one from a 400.
            self.assertEqual(entry["max"], ceiling, f"{name} publishes no ceiling")
            self.assertTrue(entry["description"].strip())

        # Each override names the code its own violation raises, so a caller
        # reading the field learns the refusal without a round trip.
        self.assertIn("fallback_not_allowed", fields["nrouter_fallbacks"]["description"])
        self.assertIn("guardrail_not_found", fields["nrouter_guardrails"]["description"])
        # ADD-ONLY is a SAFETY property, not an ergonomic one: a per-request
        # list that could REMOVE an assigned guardrail would make the org's
        # safety controls caller-optional.
        self.assertRegex(
            fields["nrouter_guardrails"]["description"],
            r"(?i)add[- ]only",
            "the guardrail override must state that it cannot remove an "
            "assigned guardrail",
        )

    # AUTO-55, COST-16, COST-50, ARS-41, ARS-42, ARS-43, ARS-44, AUTO-14, AUTO-70
    def test_spec_publishes_nrouter_cost_band_and_cost_v2_contract_and_x_nr_model(
        self,
    ) -> None:
        """COST-16, COST-50, AUTO-55: `nrouter_cost_band`, `cost_band_unsatisfiable`,
        `cost` v2 wording, and `x-nr-model` served-model clarity."""
        spec = json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text())
        fields = spec["extra_body_fields"]

        self.assertIn(
            "nrouter_cost_band",
            fields,
            "nrouter_cost_band is absent from extra_body_fields",
        )
        band = fields["nrouter_cost_band"]
        self.assertEqual(band["type"], "string")
        self.assertEqual(band["enum"], ["low", "mid", "high"])
        self.assertEqual(band["default"], "mid")
        for needle in (
            "cost_band_unsatisfiable",
            "invalid_request",
            "quality",
            "balanced",
            "nrouter/auto",
        ):
            self.assertIn(
                needle,
                band["description"],
                f"nrouter_cost_band description omits {needle!r}",
            )

        optimize_field = fields["nrouter_optimize"]
        self.assertEqual(optimize_field["enum"], ["quality", "balanced", "cost"])
        optimize_desc = optimize_field["description"]
        self.assertNotIn(
            "lowest list rate",
            optimize_desc,
            "nrouter_optimize still advertises the retired cost v1 list-rate wording",
        )
        self.assertIn("nrouter_cost_band", optimize_desc)
        # "balanced" is the built-in default strategy on nrouter/auto everywhere.
        auto_desc = spec["selection_routes"]["nrouter/auto"]["description"]
        self.assertIn('"balanced" by default', auto_desc)
        self.assertNotIn('"quality" by default', auto_desc)
        self.assertIn('"balanced" (the organization default', optimize_desc)
        self.assertNotRegex(
            optimize_desc,
            r'(?is)"quality"\s*(?:by default|\([^)]*default)',
            'nrouter_optimize still advertises "quality" as the default strategy',
        )
        # Current design: one scoring formula for every eligible model; the
        # decision model assesses but never picks, and auto always selects.
        self.assertIn("same formula", optimize_desc)
        self.assertIn("leaderboard ratings minus a cost weight", optimize_desc)
        self.assertIn("never picks", optimize_desc)
        self.assertRegex(optimize_desc, r"still selects")
        # The retired design (a fallback pick, intent tiers) must not return.
        for path, text in (
            ("spec", json.dumps(spec)),
            ("README.md", (SDK_ROOT / "README.md").read_text(encoding="utf-8")),
            (
                "sdks/js/docs/routing.md",
                (SDK_ROOT / "sdks" / "js" / "docs" / "routing.md").read_text(
                    encoding="utf-8"
                ),
            ),
        ):
            self.assertNotRegex(text, r"(?i)default pick", f"{path} revives Default Pick")
            self.assertNotRegex(text, r"(?i)intent tiers?|both tiers", f"{path} revives tiers")

        fallbacks_desc = fields["nrouter_fallbacks"]["description"]
        self.assertIn("nrouter_cost_band", fallbacks_desc)

        x_nr_model_desc = spec["response_headers"]["x-nr-model"]["description"]
        self.assertIn("nrouter/auto", x_nr_model_desc)
        self.assertRegex(x_nr_model_desc, r"(?i)served")

        # Rule #29: no internal component names in any new/updated extra_body or error entry.
        public_blob = json.dumps(
            {
                "extra_body_fields": fields,
                "errors": spec["errors"],
                "selection_routes": spec["selection_routes"],
            }
        )
        for internal in ("jev", "cortex", "sidecar", "supabase", "redis", "postgres"):
            self.assertNotRegex(
                public_blob,
                rf"(?i)\b{internal}\b",
                f"public spec leaks internal name `{internal}`",
            )

    def test_spec_publishes_wave0_prompt_version_id_and_web_search(self) -> None:
        """Wave 0 (prompt-library + tools-hub): `nrouter_prompt_version_id` and
        `nrouter_web_search` are read by the gateway and must be published in
        `extra_body_fields` and documented in the root README."""
        spec = json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text())
        fields = spec["extra_body_fields"]

        self.assertIn(
            "nrouter_prompt_version_id",
            fields,
            "nrouter_prompt_version_id is absent from extra_body_fields",
        )
        pv = fields["nrouter_prompt_version_id"]
        self.assertEqual(pv["type"], "string")
        self.assertIn("nrouter_prompt_template_id", pv["description"])
        self.assertIn("invalid_request", pv["description"])

        self.assertIn(
            "nrouter_web_search",
            fields,
            "nrouter_web_search is absent from extra_body_fields",
        )
        ws = fields["nrouter_web_search"]
        self.assertEqual(ws["type"], "boolean")
        self.assertTrue(ws["description"].strip())

        readme = (SDK_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("nrouter_prompt_version_id", readme)
        self.assertIn("nrouter_web_search", readme)

    def test_spend_row_metadata_publishes_how_the_request_was_routed(self) -> None:
        spec = json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text())
        section = spec["spend_row_metadata_fields"]
        self.assertIn(
            "nrouter_routing",
            section,
            "the spend row now carries the routing outcome and the spec does "
            "not publish it, so a customer reading their own log row sees a "
            "key the contract calls gateway-internal",
        )
        entry = section["nrouter_routing"]
        self.assertEqual(entry["type"], "object")
        for key in ("attempts", "served_rank", "fallback_used", "source"):
            self.assertIn(
                key,
                entry["description"],
                f"the routing object's `{key}` member is undocumented",
            )

    # The seven customer-visible spend-row keys the dashboard returns that the
    # spec did not publish until 2026-10-15. Each is pinned with its JSON type
    # and the member names its description must document, so a customer timing
    # a request (TTFT, per-step latency) can read the row from the contract.
    _CUSTOMER_ROW_KEYS = {
        "nrouter_guardrails": ("object", ("redacted",)),
        "nrouter_timings": ("object", ("edge_to_row", "provider")),
        "nrouter_auto_routing": (
            "object",
            ("mode", "source", "task", "task_outcome", "model_outcome"),
        ),
        "nrouter_checks": (
            "object",
            ("version", "model_access", "rate_limit", "rate_limit_dimension", "concurrency"),
        ),
        "nrouter_trace": ("object", ("steps", "coverage", "ends_at")),
        "nrouter_web_search_requests": ("integer", ()),
        "nrouter_usage": ("object", ("cache_read_input_tokens",)),
    }

    def test_spend_row_metadata_publishes_every_customer_visible_key(self) -> None:
        spec = json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text())
        section = spec["spend_row_metadata_fields"]
        for key, (json_type, members) in self._CUSTOMER_ROW_KEYS.items():
            self.assertIn(
                key,
                section,
                f"the dashboard returns `{key}` in a customer's own log row and "
                "the spec does not publish it",
            )
            entry = section[key]
            self.assertEqual(entry["type"], json_type, key)
            description = entry["description"]
            self.assertTrue(description.strip(), f"`{key}` has no description")
            for member in members:
                self.assertIn(
                    member,
                    description,
                    f"`{key}` does not document its `{member}` member",
                )

    def test_spend_row_guardrails_is_not_confused_with_the_request_field(self) -> None:
        spec = json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text())
        description = spec["spend_row_metadata_fields"]["nrouter_guardrails"]["description"]
        self.assertRegex(
            description,
            r"(?i)not the request field",
            "the response-side nrouter_guardrails shares its name with the "
            "request field and must say it is a different thing",
        )

    def test_spend_row_metadata_names_no_internal_component(self) -> None:
        """Rule #29: the SDK repo is public. The response-surface descriptions
        name what a customer reads, never the internals that produced it."""
        spec = json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text())
        text = json.dumps(spec["spend_row_metadata_fields"])
        for word in (
            "nrouter_auto_decision",
            "nrouter_plan_evidence",
            "nrouter_cost_basis",
            "cortex",
            "jev",
            "pooler",
            "supabase",
            "redis",
            "postgres",
            "sidecar",
        ):
            self.assertNotRegex(
                text,
                rf"(?i)\b{word}\b",
                f"the public spend-row section names `{word}`",
            )

    def test_public_readmes_leak_no_internal_sidecar_names(self) -> None:
        """Rule #29: the SDK repo is public. Root README, LANGUAGES.md,
        every per-SDK README, and ALL SDK source & test files across all 10
        languages must never disclose internal sidecar names, ports, or
        private ML runtime packages."""
        skip_parts = {
            "node_modules",
            "target",
            ".build",
            "build",
            ".dart_tool",
            ".gradle",
            "dist",
            ".mypy_cache",
            "__pycache__",
            ".pytest_cache",
            ".kotlin",
            ".venv",
            "venv",
            ".git",
        }
        text_suffixes = {
            ".md",
            ".py",
            ".ts",
            ".tsx",
            ".js",
            ".mjs",
            ".cjs",
            ".go",
            ".rs",
            ".java",
            ".kt",
            ".kts",
            ".swift",
            ".dart",
            ".r",
            ".R",
            ".json",
            ".yaml",
            ".yml",
            ".toml",
            ".xml",
            ".sh",
            ".txt",
        }
        targets: list[Path] = [
            SDK_ROOT / "README.md",
            SDK_ROOT / "LANGUAGES.md",
            SDK_ROOT / "CLAUDE.md",
            SDK_ROOT / "spec" / "nrouter-sdk-spec.json",
        ]
        sdks_dir = SDK_ROOT / "sdks"
        for path in sorted(sdks_dir.rglob("*")):
            if not path.is_file():
                continue
            rel_parts = set(path.relative_to(sdks_dir).parts)
            if rel_parts & skip_parts:
                continue
            if path.suffix not in text_suffixes:
                continue
            targets.append(path)

        forbidden_patterns = (
            ("nrouter-cortex", r"(?i)nrouter-cortex"),
            ("nrouter_cortex", r"(?i)nrouter_cortex"),
            ("cortex", r"(?i)\bcortex\b"),
            (":7443", r":7443"),
            ("llmlingua", r"(?i)llmlingua"),
            ("MarkItDown", r"(?i)markitdown"),
            ("api-dev-host", r"(?i)api\." + r"dev\.nrouter\.ai"),
            ("internal-gw-container", r"(?i)\bnrouter-" + r"gw\b"),
        )
        for target_path in targets:
            if not target_path.exists():
                continue
            rel = target_path.relative_to(SDK_ROOT)
            content = target_path.read_text(encoding="utf-8", errors="ignore")
            for label, pattern in forbidden_patterns:
                self.assertNotRegex(
                    content,
                    pattern,
                    f"public SDK file `{rel}` leaks internal sidecar reference `{label}` (Rule #29)",
                )

    def test_compression_spec_contract_is_complete(self) -> None:
        """Pin x-nr-compress fail-closed contract, x-nr-compression closed 4 tokens,
        the 4 text endpoints carrying compression, and per-part nrouter_compress."""
        spec = json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text())
        comp_req = spec["request_headers"]["x-nr-compress"]
        self.assertRegex(comp_req["description"], r"(?i)fail[- ]closed")
        comp_resp = spec["response_headers"]["x-nr-compression"]
        self.assertEqual(comp_resp["values"], ["applied", "not_requested", "off", "skipped"])
        self.assertIs(comp_resp["case_sensitive"], True)
        for token in comp_resp["values"]:
            self.assertTrue(comp_resp["value_semantics"][token].strip())
        comp_routes = sorted(
            ep["path"]
            for ep in spec["supported_endpoints"]
            if "compression" in ep.get("features", [])
        )
        self.assertEqual(
            comp_routes,
            ["/v1/chat/completions", "/v1/completions", "/v1/messages", "/v1/responses"],
        )
        self.assertIn("nrouter_compress", spec["message_part_fields"])

    def test_spend_row_auto_routing_reflects_calibrated_selector_without_retired_modes(
        self,
    ) -> None:
        spec = json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text())
        description = spec["spend_row_metadata_fields"]["nrouter_auto_routing"][
            "description"
        ]
        for expected in ("calibrated", "off", "enforce"):
            self.assertIn(
                expected,
                description,
                f"nrouter_auto_routing description omits `{expected}`",
            )
        for retired in ("shadow", "signals"):
            self.assertNotRegex(
                description,
                rf"(?i)\b{retired}\b",
                f"nrouter_auto_routing still advertises retired `{retired}`",
            )

    def test_spec_request_headers_match_gateway_accepted_registry(self) -> None:
        spec = json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text())
        request_headers = spec["request_headers"]
        expected = {
            "x-nr-tags",
            "x-nr-mcp-server",
            "x-nr-compress",
            "x-nr-host",
            "x-nr-client-language",
            "x-nr-session-id",
            "x-nr-trace-id",
            "x-nr-trace",
            "x-nr-trace-stages",
        }
        self.assertEqual(set(request_headers), expected)
        # The host set is OPEN: the spec publishes examples and a shape, never
        # a closed enum an SDK would bake in and use to refuse a host added
        # after its release. Every example must still be a host the gateway
        # accepts today.
        host_examples = [
            "openai",
            "anthropic",
            "azure",
            "vertex",
            "bedrock",
            "google",
            "deepinfra",
            "meta",
            "alibaba",
            "deepseek",
            "mistral",
            "groq",
            "together",
            "typesafe",
        ]
        host_field = spec["extra_body_fields"]["nrouter_host"]
        self.assertNotIn("enum", host_field)
        self.assertNotIn("values", request_headers["x-nr-host"])
        self.assertEqual(host_field["examples"], host_examples)
        self.assertEqual(request_headers["x-nr-host"]["examples"], host_examples)
        host_shape = re.compile(host_field["pattern"])
        for example in host_examples:
            self.assertIsNotNone(host_shape.fullmatch(example), example)
        for bad in ("Azure", " azure", "azure\r\n", ""):
            self.assertIsNone(host_shape.fullmatch(bad), repr(bad))
        # A per-call pin wins over a `prefer` key default host and is refused by
        # an `only` key naming another host (spec `key_default_host`).
        for text in (host_field["description"], request_headers["x-nr-host"]["description"]):
            self.assertIn("default host", text)
            self.assertIn("list price", text)
        gateway_request_options = (
            ROOT.parent / "nrouter-rust-gateway" / "src" / "http" / "request_options.rs"
        )
        try:
            if gateway_request_options.exists():
                ro_text = re.sub(
                    r"/\*.*?\*/",
                    "",
                    gateway_request_options.read_text(encoding="utf-8"),
                    flags=re.DOTALL,
                )
                host_array = re.search(
                    r"pub const CANONICAL_HOST_KEYS:\s*&\[&str\]\s*=\s*&\[(.*?)\];",
                    ro_text,
                    flags=re.DOTALL,
                )
                host_const_block = re.search(
                    r"pub const CANONICAL_HOST_KEYS:\s*&\[&str\]\s*=\s*&\{(.*?)\};",
                    ro_text,
                    flags=re.DOTALL,
                )
                self.assertTrue(
                    host_array is not None or host_const_block is not None,
                    "gateway CANONICAL_HOST_KEYS is missing",
                )
                if host_array is not None:
                    gateway_hosts = re.findall(
                        r'"([^"]+)"',
                        re.sub(r"//.*$", "", host_array.group(1), flags=re.MULTILINE),
                    )
                else:
                    providers_dir = (
                        ROOT.parent / "nrouter-rust-gateway" / "src" / "sdk" / "providers"
                    )
                    gateway_hosts = []
                    for identity_rs in sorted(providers_dir.glob("*/identity.rs")):
                        id_text = re.sub(
                            r"/\*.*?\*/",
                            "",
                            identity_rs.read_text(encoding="utf-8"),
                            flags=re.DOTALL,
                        )
                        id_text = re.sub(r"//.*$", "", id_text, flags=re.MULTILINE)
                        gateway_hosts.extend(
                            re.findall(r'HostKey\s*\{\s*key:\s*"([^"]+)"', id_text)
                        )
                        gateway_hosts.extend(
                            re.findall(
                                r'unserved_host:\s*Some\(\s*\(\s*\d+\s*,\s*"([^"]+)"\s*\)\s*\)',
                                id_text,
                            )
                        )
                self.assertTrue(gateway_hosts, "parsed zero gateway canonical host keys")
                self.assertEqual(set(host_examples) - set(gateway_hosts), set())
        except (OSError, PermissionError):
            pass

        for name, entry in request_headers.items():
            self.assertEqual(entry.get("type"), "string", name)
            self.assertTrue(entry.get("description", "").strip(), name)
        for trace_header in ("x-nr-trace", "x-nr-trace-stages"):
            self.assertTrue(
                {"off", "stages", "verbose"} <= set(request_headers[trace_header]["values"]),
                f"{trace_header} values must cover off/stages/verbose",
            )

        gateway_src = ROOT.parent / "nrouter-rust-gateway" / "src"
        nr_headers_file = gateway_src / "http" / "nr_headers.rs"
        try:
            if nr_headers_file.exists():
                gateway_text = re.sub(
                    r"/\*.*?\*/", "", nr_headers_file.read_text(), flags=re.DOTALL
                )
                accepted_body = re.search(
                    r"pub fn all_accepted_request_names\(\).*?\{\s*&\[(.*?)\]\s*\}",
                    gateway_text,
                    flags=re.DOTALL,
                )
                self.assertIsNotNone(accepted_body)
                const_pattern = r'^pub(?:\([^)]*\))?\s+const ([A-Z_]+): &str = "(x-nr-[^"]+)";'
                const_map = dict(
                    re.findall(const_pattern, gateway_text, flags=re.MULTILINE)
                )
                for extra_file in (
                    gateway_src / "proxy" / "tags.rs",
                    gateway_src / "mcp" / "route.rs",
                ):
                    if extra_file.exists():
                        const_map.update(
                            re.findall(
                                const_pattern,
                                extra_file.read_text(),
                                flags=re.MULTILINE,
                            )
                        )
                symbols = [
                    entry.strip().rsplit("::", 1)[-1]
                    for entry in re.sub(
                        r"//.*$", "", accepted_body.group(1), flags=re.MULTILINE
                    ).split(",")
                    if entry.strip()
                ]
                resolved = {const_map[sym] for sym in symbols}
                self.assertEqual(set(request_headers), resolved)
        except (OSError, PermissionError):
            pass

    def test_cost_status_docstrings_and_validation_playbooks_match_spec(self) -> None:
        js_types = (SDK_ROOT / "sdks" / "js" / "src" / "types.ts").read_text(
            encoding="utf-8"
        )
        cost_status_doc = re.search(
            r"/\*\*([^*]|\*(?!/))*\*/\s*costStatus:\s*string\s*\|\s*null;",
            js_types,
        )
        self.assertIsNotNone(cost_status_doc, "costStatus JSDoc missing in types.ts")
        for val in ("exact", "unpriced", "byok"):
            self.assertIn(
                val,
                cost_status_doc.group(0),
                f"sdks/js/src/types.ts costStatus JSDoc omits `{val}`",
            )

        py_response = (
            SDK_ROOT / "sdks" / "python" / "nroutersdk" / "_response.py"
        ).read_text(encoding="utf-8")
        py_cost_status = re.search(r"cost_status:\s*([^\n]+)", py_response)
        self.assertIsNotNone(
            py_cost_status, "cost_status docstring missing in _response.py"
        )
        for val in ("exact", "unpriced", "byok"):
            self.assertIn(
                val,
                py_cost_status.group(1),
                f"sdks/python/nroutersdk/_response.py cost_status docstring omits `{val}`",
            )

        go_meta = (SDK_ROOT / "sdks" / "go" / "meta.go").read_text(encoding="utf-8")
        go_cost_status = re.search(r"//\s*CostStatus\s+([^\n]+)", go_meta)
        self.assertIsNotNone(go_cost_status, "CostStatus comment missing in meta.go")
        for val in ("exact", "unpriced", "byok"):
            self.assertIn(
                val,
                go_cost_status.group(1),
                f"sdks/go/meta.go CostStatus comment omits `{val}`",
            )

        for rel in (
            "sdks/go/README.md",
            "sdks/kotlin/README.md",
            "sdks/python/README.md",
        ):
            readme = (SDK_ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("byok", readme, f"{rel} omits `byok` cost status")

        for rel in (
            "sdks/python/docs/validation-playbook.md",
            "docs/validation-playbook-template.md",
        ):
            text = (SDK_ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("x-nr-guardrail-*", text, rel)
            self.assertIn("x-nr-guardrails", text, rel)

    # AUTO-55, COST-16, COST-50, ARS-41, ARS-42, ARS-43, ARS-44, AUTO-14, AUTO-70
    def test_spec_pins_nrouter_auto_options_funding_sources_and_errors(self) -> None:
        spec = json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text())
        self.assertIn("nrouter/auto", spec["selection_routes"])
        auto_route = spec["selection_routes"]["nrouter/auto"]
        self.assertTrue(auto_route.get("funded_by", "").strip())
        self.assertIn('"balanced" by default', auto_route["description"])
        self.assertIn("nrouter_cost_band", auto_route["description"])
        self.assertIn("x-nr-model", auto_route["description"])
        self.assertIn("x-nr-funding-source", auto_route["description"])

        extra_fields = spec["extra_body_fields"]
        self.assertEqual(
            set(extra_fields["nrouter_optimize"]["enum"]),
            {"quality", "balanced", "cost"},
        )
        self.assertIn(
            '"balanced" (the organization default',
            extra_fields["nrouter_optimize"]["description"],
        )
        self.assertEqual(extra_fields["nrouter_cost_band"]["default"], "mid")
        self.assertEqual(
            set(extra_fields["nrouter_cost_band"]["enum"]),
            {"low", "mid", "high"},
        )
        self.assertEqual(extra_fields["nrouter_fallbacks"]["max"], 4)

        headers = spec["response_headers"]
        self.assertIn("x-nr-model", headers)
        self.assertIn("x-nr-routing", headers)
        self.assertIn("x-nr-attempts", headers)
        self.assertIn("x-nr-funding-source", headers)
        self.assertEqual(
            set(headers["x-nr-funding-source"]["values"]),
            {"allowance", "credits", "promo", "hack", "byok"},
        )

        errors = spec["errors"]
        for code in (
            "cost_band_unsatisfiable",
            "fallback_not_allowed",
            "image_input_unsupported",
        ):
            self.assertIn(code, errors)
            self.assertEqual(errors[code]["http"], 400)
            self.assertEqual(errors[code]["class"], "nRouterRequestError")

        for acl_code in (
            "model_denied_by_org",
            "model_denied_by_team",
            "model_denied_by_key",
        ):
            self.assertIn(acl_code, errors)
            self.assertEqual(errors[acl_code]["http"], 403)
            self.assertEqual(errors[acl_code]["class"], "nRouterError")

        self.assertIn("byok_credential_unavailable", errors)
        self.assertEqual(errors["byok_credential_unavailable"]["http"], 409)
        self.assertEqual(errors["byok_credential_unavailable"]["class"], "nRouterError")

    # AUTO-55, COST-16, COST-50, ARS-41, ARS-42, ARS-43, ARS-44, AUTO-14, AUTO-70
    def test_nrouter_auto_contract_parity_across_spec_and_sdks(self) -> None:
        spec = json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text())
        self.assertEqual(set(spec["selection_routes"]), {"nrouter/auto"})
        self.assertIn('"balanced" by default', spec["selection_routes"]["nrouter/auto"]["description"])

        options_sources = {
            "python": SDK_ROOT / "sdks" / "python" / "nroutersdk" / "_options.py",
            "js": SDK_ROOT / "sdks" / "js" / "src" / "options.ts",
            "go": SDK_ROOT / "sdks" / "go" / "options.go",
            "rust": SDK_ROOT / "sdks" / "rust" / "src" / "options.rs",
        }
        for name, path in options_sources.items():
            text = path.read_text(encoding="utf-8")
            self.assertIn("nrouter_optimize", text, f"{name} options missing nrouter_optimize")
            self.assertIn("nrouter_cost_band", text, f"{name} options missing nrouter_cost_band")
            self.assertIn("balanced", text, f"{name} options missing balanced strategy")

        error_sources = {
            "python": SDK_ROOT / "sdks" / "python" / "nroutersdk" / "client.py",
            "js": SDK_ROOT / "sdks" / "js" / "src" / "errors.ts",
            "go": SDK_ROOT / "sdks" / "go" / "errors.go",
            "rust": SDK_ROOT / "sdks" / "rust" / "src" / "errors.rs",
            "kotlin": SDK_ROOT / "sdks" / "kotlin" / "src" / "main" / "kotlin" / "ai" / "nrouter" / "sdk" / "NRouterError.kt",
            "swift": SDK_ROOT / "sdks" / "swift" / "Sources" / "NRouter" / "NRouterError.swift",
            "dart": SDK_ROOT / "sdks" / "dart" / "lib" / "src" / "errors.dart",
            "java": SDK_ROOT / "sdks" / "java" / "src" / "main" / "java" / "ai" / "nrouter" / "sdk" / "NRouterException.java",
            "r": SDK_ROOT / "sdks" / "r" / "R" / "errors.R",
        }
        for name, path in error_sources.items():
            text = path.read_text(encoding="utf-8")
            for code in (
                "cost_band_unsatisfiable",
                "image_input_unsupported",
                "byok_credential_unavailable",
            ):
                self.assertIn(code, text, f"{name} error layer missing {code}")

        for readme in sorted(SDK_ROOT.glob("sdks/*/README.md")):
            text = readme.read_text(encoding="utf-8")
            rel = readme.relative_to(SDK_ROOT)
            for token in (
                "nrouter/auto",
                "nrouter_optimize",
                "nrouter_cost_band",
                "cost_band_unsatisfiable",
                "image_input_unsupported",
                "byok_credential_unavailable",
            ):
                self.assertIn(token, text, f"{rel} missing {token}")


class ClientContractTests(unittest.TestCase):
    def test_every_advertised_python_sdk_method_is_callable(self) -> None:
        spec = json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text())
        client = nRouter(api_key="sk-nrouter-contract-test")
        self.addCleanup(client.close)
        for endpoint in spec["supported_endpoints"]:
            cursor = client
            sdk_path = endpoint["sdk"].removesuffix("()")
            for part in sdk_path.split("."):
                cursor = getattr(cursor, part)
            self.assertTrue(
                callable(cursor),
                f"{endpoint['method']} {endpoint['path']} advertises non-callable {endpoint['sdk']}",
            )

    def test_client_rejects_non_nrouter_keys_before_request(self) -> None:
        with self.assertRaisesRegex(ValueError, "sk-nrouter-"):
            nRouter(api_key="sk-retired-example")

    def test_client_accepts_nrouter_key_and_uses_canonical_base_url(self) -> None:
        client = nRouter(api_key="sk-nrouter-contract-test")
        self.addCleanup(client.close)
        self.assertEqual(str(client.base_url), "https://api.nrouter.ai/v1/")

    def test_client_reads_key_from_canonical_environment_variable(self) -> None:
        original = os.environ.get("NROUTER_API_KEY")
        os.environ["NROUTER_API_KEY"] = "sk-nrouter-env-contract"
        try:
            client = nRouter()
            self.addCleanup(client.close)
            self.assertEqual(client.api_key, "sk-nrouter-env-contract")
        finally:
            if original is None:
                os.environ.pop("NROUTER_API_KEY", None)
            else:
                os.environ["NROUTER_API_KEY"] = original

    def test_public_response_headers_are_parsed(self) -> None:
        metadata = nRouterResponseMeta.from_headers(
            {
                "x-nr-request-id": "req_contract",
                "x-nr-request-cost": "0.0123",
                "x-nr-cost-status": "exact",
                "x-nr-model": "gpt-4o",
                "x-nr-host": "azure",
                "x-nr-input-tokens": "11",
                "x-nr-output-tokens": "13",
                "x-nr-total-tokens": "24",
                "x-nr-cache-read-tokens": "5",
                "x-nr-cache-write-tokens": "7",
                "x-nr-limit-source": "key",
                "x-nr-response-cache": "hit",
                "x-nr-response-cache-age": "3",
                "x-nr-budget-warning": "org soft_budget 80.00/100.00",
                # Posture only, and one of the five exact tokens. The
                # header carries no policy name, id, detector family or
                # rule count by design (gateway §4f gate 9).
                "x-nr-guardrails": "pass",
                "x-nr-intent": "chitchat",
            }
        )
        self.assertEqual(metadata.request_id, "req_contract")
        self.assertEqual(metadata.cost, 0.0123)
        self.assertEqual(metadata.cost_status, "exact")
        self.assertEqual(metadata.model, "gpt-4o")
        self.assertEqual(metadata.host, "azure")
        self.assertEqual(metadata.input_tokens, 11)
        self.assertEqual(metadata.output_tokens, 13)
        self.assertEqual(metadata.total_tokens, 24)
        self.assertEqual(metadata.cache_read_tokens, 5)
        self.assertEqual(metadata.cache_write_tokens, 7)
        self.assertEqual(metadata.limit_source, "key")
        self.assertEqual(metadata.response_cache, "hit")
        self.assertEqual(metadata.response_cache_age, 3)
        self.assertEqual(metadata.budget_warning, "org soft_budget 80.00/100.00")
        self.assertEqual(metadata.guardrails, "pass")
        self.assertEqual(metadata.intent, "chitchat")

    def test_unpriced_response_omits_amount_without_claiming_zero(self) -> None:
        metadata = nRouterResponseMeta.from_headers(
            {"x-nr-request-id": "req_unpriced", "x-nr-cost-status": "unpriced"}
        )
        self.assertIsNone(metadata.cost)
        self.assertEqual(metadata.cost_status, "unpriced")

    def test_anthropic_messages_is_a_real_buffered_sdk_call(self) -> None:
        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["url"] = str(request.url)
            seen["authorization"] = request.headers.get("authorization")
            seen["body"] = json.loads(request.content)
            return httpx.Response(
                200,
                headers={
                    "content-type": "application/json",
                    "x-nr-request-id": "req_messages",
                    "x-nr-request-cost": "0.00042",
                    "x-nr-cost-status": "exact",
                    "x-nr-model": "claude-sonnet-4-5",
                },
                json={
                    "id": "msg_1",
                    "type": "message",
                    "role": "assistant",
                    "content": [{"type": "text", "text": "Hello"}],
                    "usage": {"input_tokens": 2, "output_tokens": 1},
                },
            )

        transport = httpx.MockTransport(handler)
        http_client = httpx.Client(transport=transport)
        client = nRouter(
            api_key="sk-nrouter-test",
            base_url="https://gateway.example/v1",
            http_client=http_client,
        )
        self.addCleanup(client.close)

        response = client.messages.create(
            model="claude-sonnet-4-5",
            messages=[{"role": "user", "content": "Hello"}],
            max_tokens=16,
        )

        self.assertEqual(seen["url"], "https://gateway.example/v1/messages")
        self.assertEqual(seen["authorization"], "Bearer sk-nrouter-test")
        self.assertEqual(
            seen["body"],
            {
                "model": "claude-sonnet-4-5",
                "messages": [{"role": "user", "content": "Hello"}],
                "max_tokens": 16,
                "stream": False,
            },
        )
        self.assertEqual(response["id"], "msg_1")
        self.assertEqual(client.last_response.request_id, "req_messages")
        self.assertEqual(client.last_response.cost, 0.00042)

    def test_messages_streaming_refuses_until_an_sse_contract_is_tested(self) -> None:
        client = nRouter(api_key="sk-nrouter-contract-test")
        self.addCleanup(client.close)
        with self.assertRaisesRegex(NotImplementedError, "stream"):
            client.messages.create(
                model="claude-sonnet-4-5",
                messages=[{"role": "user", "content": "Hello"}],
                max_tokens=16,
                stream=True,
            )

    def test_messages_count_tokens_is_a_real_sdk_call(self) -> None:
        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["url"] = str(request.url)
            seen["body"] = json.loads(request.content)
            return httpx.Response(200, json={"input_tokens": 123})

        client = nRouter(
            api_key="sk-nrouter-test",
            base_url="https://gateway.example/v1",
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        )
        self.addCleanup(client.close)
        result = client.messages.count_tokens(
            model="claude-sonnet-4-5",
            messages=[{"role": "user", "content": "Hello"}],
        )
        self.assertEqual(
            seen["url"], "https://gateway.example/v1/messages/count_tokens"
        )
        self.assertEqual(seen["body"]["model"], "claude-sonnet-4-5")
        self.assertEqual(result, {"input_tokens": 123})

    def test_large_message_payload_is_not_truncated_by_the_sdk(self) -> None:
        marker = "large-context-marker-"
        content = marker + ("x" * (1024 * 1024))
        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["content"] = json.loads(request.content)["messages"][0]["content"]
            return httpx.Response(200, json={"id": "msg_large", "content": []})

        client = nRouter(
            api_key="sk-nrouter-test",
            base_url="https://gateway.example/v1",
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        )
        self.addCleanup(client.close)
        client.messages.create(
            model="claude-sonnet-4-5",
            messages=[{"role": "user", "content": content}],
            max_tokens=16,
        )
        self.assertEqual(seen["content"], content)

    def test_responses_uses_the_inherited_openai_transport(self) -> None:
        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["url"] = str(request.url)
            seen["body"] = json.loads(request.content)
            return httpx.Response(
                200,
                json={
                    "id": "resp_1",
                    "object": "response",
                    "created_at": 1,
                    "status": "completed",
                    "model": "gpt-4o-mini",
                    "output": [],
                },
            )

        client = nRouter(
            api_key="sk-nrouter-test",
            base_url="https://gateway.example/v1",
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        )
        self.addCleanup(client.close)
        response = client.responses.create(model="gpt-4o-mini", input="Hello")
        self.assertEqual(seen["url"], "https://gateway.example/v1/responses")
        self.assertEqual(seen["body"]["input"], "Hello")
        self.assertEqual(response.id, "resp_1")

    def test_video_collection_has_real_create_retrieve_and_binary_download_methods(
        self,
    ) -> None:
        seen = []
        video_bytes = b"\x00\x00\x00\x18ftypmp42\xff\x00"

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append((request.method, str(request.url)))
            if request.url.path.endswith("/content"):
                return httpx.Response(
                    200, content=video_bytes, headers={"content-type": "video/mp4"}
                )
            return httpx.Response(200, json={"id": "video_1", "status": "queued"})

        client = nRouter(
            api_key="sk-nrouter-test",
            base_url="https://gateway.example/v1",
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        )
        self.addCleanup(client.close)
        self.assertEqual(
            client.videos.create(model="sora", prompt="ocean")["id"], "video_1"
        )
        self.assertEqual(client.videos.retrieve("video_1")["status"], "queued")
        self.assertEqual(client.videos.download_content("video_1"), video_bytes)
        self.assertEqual(
            seen,
            [
                ("POST", "https://gateway.example/v1/videos"),
                ("GET", "https://gateway.example/v1/videos/video_1"),
                ("GET", "https://gateway.example/v1/videos/video_1/content"),
            ],
        )

    def test_video_id_is_url_encoded_instead_of_becoming_a_path(self) -> None:
        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["url"] = str(request.url)
            return httpx.Response(200, json={"id": "safe"})

        client = nRouter(
            api_key="sk-nrouter-test",
            base_url="https://gateway.example/v1",
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        )
        self.addCleanup(client.close)
        client.videos.retrieve("../../api/providers")
        self.assertEqual(
            seen["url"],
            "https://gateway.example/v1/videos/..%2F..%2Fapi%2Fproviders",
        )

    def test_openai_compatible_embedding_image_and_audio_namespaces_reach_the_gateway(
        self,
    ) -> None:
        seen = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(
                (
                    request.method,
                    request.url.path,
                    request.headers.get("content-type", ""),
                )
            )
            if request.url.path.endswith("/embeddings"):
                return httpx.Response(
                    200,
                    json={
                        "object": "list",
                        "model": "text-embedding-3-small",
                        "data": [
                            {"object": "embedding", "index": 0, "embedding": [0.1]}
                        ],
                        "usage": {"prompt_tokens": 1, "total_tokens": 1},
                    },
                )
            if request.url.path.endswith("/images/generations"):
                return httpx.Response(
                    200, json={"created": 1, "data": [{"b64_json": "aGVsbG8="}]}
                )
            if request.url.path.endswith("/audio/speech"):
                return httpx.Response(
                    200, content=b"audio", headers={"content-type": "audio/mpeg"}
                )
            return httpx.Response(200, json={"text": "transcript"})

        client = nRouter(
            api_key="sk-nrouter-test",
            base_url="https://gateway.example/v1",
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        )
        self.addCleanup(client.close)
        embedding = client.embeddings.create(
            model="text-embedding-3-small", input="hello"
        )
        image = client.images.generate(model="gpt-image-1", prompt="ocean")
        speech = client.audio.speech.create(
            model="gpt-4o-mini-tts", voice="alloy", input="hello"
        )
        transcription = client.audio.transcriptions.create(
            model="whisper-1", file=("audio.wav", b"RIFFdata", "audio/wav")
        )
        translation = client.audio.translations.create(
            model="whisper-1", file=("audio.wav", b"RIFFdata", "audio/wav")
        )
        self.assertEqual(embedding.data[0].embedding, [0.1])
        self.assertEqual(image.data[0].b64_json, "aGVsbG8=")
        self.assertEqual(speech.content, b"audio")
        self.assertEqual(transcription.text, "transcript")
        self.assertEqual(translation.text, "transcript")
        self.assertEqual(
            [path for _, path, _ in seen],
            [
                "/v1/embeddings",
                "/v1/images/generations",
                "/v1/audio/speech",
                "/v1/audio/transcriptions",
                "/v1/audio/translations",
            ],
        )
        self.assertTrue(seen[3][2].startswith("multipart/form-data; boundary="))
        self.assertTrue(seen[4][2].startswith("multipart/form-data; boundary="))

    # AUTO-55, COST-16, COST-50, ARS-41, ARS-42, ARS-43, ARS-44, AUTO-14, AUTO-70
    def test_nrouter_auto_options_and_response_headers_on_completions(self) -> None:
        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["path"] = request.url.path
            seen["body"] = json.loads(request.content.decode("utf-8"))
            return httpx.Response(
                200,
                headers={
                    "x-nr-request-id": "req_auto_sync",
                    "x-nr-routing": "auto",
                    "x-nr-model": "deepseek/deepseek-chat",
                    "x-nr-provider": "azure",
                    "x-nr-funding-source": "credits",
                },
                json={
                    "id": "chatcmpl_auto_sync",
                    "object": "chat.completion",
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": "routed"},
                            "finish_reason": "stop",
                        }
                    ],
                },
            )

        client = nRouter(
            api_key="sk-nrouter-test",
            base_url="https://gateway.example/v1",
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        )
        self.addCleanup(client.close)
        response = client.chat.completions.create(
            model="nrouter/auto",
            messages=[{"role": "user", "content": "route me"}],
            extra_body={
                "nrouter_optimize": "cost",
                "nrouter_cost_band": "low",
                "nrouter_fallbacks": ["gpt-4o-mini", "claude-haiku-4-5"],
            },
        )
        self.assertEqual(seen["path"], "/v1/chat/completions")
        self.assertEqual(seen["body"]["model"], "nrouter/auto")
        self.assertEqual(seen["body"]["nrouter_optimize"], "cost")
        self.assertEqual(seen["body"]["nrouter_cost_band"], "low")
        self.assertEqual(
            seen["body"]["nrouter_fallbacks"],
            ["gpt-4o-mini", "claude-haiku-4-5"],
        )
        self.assertEqual(response.choices[0].message.content, "routed")
        assert client.last_response is not None
        self.assertEqual(client.last_response.routing, "auto")
        self.assertEqual(client.last_response.model, "deepseek/deepseek-chat")
        self.assertEqual(client.last_response.funding_source, "credits")

    def test_nrouter_chat_sends_version_pin_and_web_search(self) -> None:
        seen = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append((request.url.path, json.loads(request.content)))
            return httpx.Response(
                200,
                json={"id": "chatcmpl_pin", "object": "chat.completion", "choices": []},
            )

        client = nRouter(
            api_key="sk-nrouter-test",
            base_url="https://gateway.example/v1",
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        )
        self.addCleanup(client.close)
        messages = [{"role": "user", "content": "hi"}]
        client.nrouter.chat(
            messages,
            prompt_template_id="tpl_123",
            prompt_version_id="ver_456",
            web_search=True,
        )
        path, body = seen[0]
        self.assertEqual(path, "/v1/chat/completions")
        self.assertEqual(
            {key: value for key, value in body.items() if key.startswith("nrouter_")},
            {
                "nrouter_prompt_template_id": "tpl_123",
                "nrouter_prompt_version_id": "ver_456",
                "nrouter_web_search": True,
            },
        )

        with self.assertRaises(nRouterConfigurationError):
            client.nrouter.chat(messages, prompt_version_id="ver_456")
        self.assertEqual(len(seen), 1, "the refusal must happen before the POST")

    # AUTO-55, COST-16, COST-50, ARS-41, ARS-42, ARS-43, ARS-44, AUTO-14, AUTO-70
    def test_nrouter_auto_routing_errors_raise_non_retryable_request_error(
        self,
    ) -> None:
        for code in (
            "cost_band_unsatisfiable",
            "fallback_not_allowed",
            "image_input_unsupported",
        ):
            def handler(request: httpx.Request, err_code: str = code) -> httpx.Response:
                return httpx.Response(
                    400,
                    headers={"x-nr-request-id": f"req_{err_code}"},
                    json={
                        "error": {
                            "type": "invalid_request_error",
                            "code": err_code,
                            "message": f"failed: {err_code}",
                        }
                    },
                )

            client = nRouter(
                api_key="sk-nrouter-test",
                base_url="https://gateway.example/v1",
                http_client=httpx.Client(transport=httpx.MockTransport(handler)),
            )
            self.addCleanup(client.close)
            with self.assertRaises(nRouterRequestError) as ctx:
                client.chat.completions.create(
                    model="nrouter/auto",
                    messages=[{"role": "user", "content": "hi"}],
                    extra_body={"nrouter_cost_band": "low"},
                )
            self.assertEqual(ctx.exception.code, code)
            self.assertEqual(ctx.exception.status_code, 400)
            self.assertFalse(is_retryable(ctx.exception))

    # AUTO-55, COST-16, COST-50, ARS-41, ARS-42, ARS-43, ARS-44, AUTO-14, AUTO-70
    def test_model_acl_403_denials_on_nrouter_auto_preserve_code(self) -> None:
        for acl_code in (
            "model_denied_by_org",
            "model_denied_by_team",
            "model_denied_by_key",
        ):
            def handler(request: httpx.Request, err_code: str = acl_code) -> httpx.Response:
                return httpx.Response(
                    403,
                    headers={"x-nr-request-id": f"req_{err_code}"},
                    json={
                        "error": {
                            "type": "permission_error",
                            "code": err_code,
                            "message": f"model denied: {err_code}",
                        }
                    },
                )

            client = nRouter(
                api_key="sk-nrouter-test",
                base_url="https://gateway.example/v1",
                http_client=httpx.Client(transport=httpx.MockTransport(handler)),
            )
            self.addCleanup(client.close)
            with self.assertRaises(nRouterError) as ctx:
                client.chat.completions.create(
                    model="nrouter/auto",
                    messages=[{"role": "user", "content": "hi"}],
                )
            self.assertEqual(ctx.exception.code, acl_code)
            self.assertEqual(ctx.exception.status_code, 403)
            self.assertFalse(is_retryable(ctx.exception))

    # AUTO-55, AUTO-114, COST-16, COST-50, ARS-41, ARS-42, ARS-43, ARS-44, AUTO-14, AUTO-70, INV-RETRY-TIMEOUT-FAILOVER
    def test_byok_credential_unavailable_409_on_nrouter_auto_preserves_code(self) -> None:
        def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                409,
                headers={"x-nr-request-id": "req_byok_409"},
                json={
                    "error": {
                        "type": "gateway_error",
                        "code": "byok_credential_unavailable",
                        "message": "saved provider key is unavailable",
                    }
                },
            )

        client = nRouter(
            api_key="sk-nrouter-test",
            base_url="https://gateway.example/v1",
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        )
        self.addCleanup(client.close)
        with self.assertRaises(nRouterError) as ctx:
            client.chat.completions.create(
                model="nrouter/auto",
                messages=[{"role": "user", "content": "hi"}],
            )
        self.assertIs(type(ctx.exception), nRouterError)
        self.assertEqual(ctx.exception.code, "byok_credential_unavailable")
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(ctx.exception.request_id, "req_byok_409")
        self.assertFalse(is_retryable(ctx.exception))


class AsyncClientContractTests(unittest.IsolatedAsyncioTestCase):
    async def test_anthropic_messages_uses_the_async_transport(self) -> None:
        seen = {}

        async def handler(request: httpx.Request) -> httpx.Response:
            seen["url"] = str(request.url)
            seen["body"] = json.loads(request.content)
            return httpx.Response(
                200,
                headers={"x-nr-request-id": "req_async_messages"},
                json={"id": "msg_async", "type": "message", "content": []},
            )

        http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        client = AsyncnRouter(
            api_key="sk-nrouter-test",
            base_url="https://gateway.example/v1",
            http_client=http_client,
        )
        self.addAsyncCleanup(client.close)

        response = await client.messages.create(
            model="claude-sonnet-4-5",
            messages=[{"role": "user", "content": "Hello"}],
            max_tokens=16,
        )

        self.assertEqual(seen["url"], "https://gateway.example/v1/messages")
        self.assertEqual(seen["body"]["stream"], False)
        self.assertEqual(response["id"], "msg_async")
        self.assertEqual(client.last_response.request_id, "req_async_messages")

    async def test_async_count_tokens_responses_and_video_collection_use_async_transport(
        self,
    ) -> None:
        seen = []

        async def handler(request: httpx.Request) -> httpx.Response:
            seen.append((request.method, request.url.path))
            if request.url.path.endswith("/count_tokens"):
                return httpx.Response(200, json={"input_tokens": 7})
            if request.url.path.endswith("/content"):
                return httpx.Response(
                    200, content=b"video", headers={"content-type": "video/mp4"}
                )
            if request.url.path.endswith("/responses"):
                return httpx.Response(
                    200,
                    json={
                        "id": "resp_async",
                        "object": "response",
                        "created_at": 1,
                        "status": "completed",
                        "model": "gpt-4o-mini",
                        "output": [],
                    },
                )
            return httpx.Response(200, json={"id": "video_async", "status": "queued"})

        client = AsyncnRouter(
            api_key="sk-nrouter-test",
            base_url="https://gateway.example/v1",
            http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        )
        self.addAsyncCleanup(client.close)
        count = await client.messages.count_tokens(model="claude", messages=[])
        response = await client.responses.create(model="gpt-4o-mini", input="Hello")
        created = await client.videos.create(model="sora", prompt="ocean")
        retrieved = await client.videos.retrieve("video_async")
        content = await client.videos.download_content("video_async")
        self.assertEqual(count["input_tokens"], 7)
        self.assertEqual(response.id, "resp_async")
        self.assertEqual(created["id"], "video_async")
        self.assertEqual(retrieved["status"], "queued")
        self.assertEqual(content, b"video")
        self.assertEqual(len(seen), 5)

    # AUTO-55, COST-16, COST-50, ARS-41, ARS-42, ARS-43, ARS-44, AUTO-14, AUTO-70
    async def test_async_nrouter_auto_options_headers_and_cost_band_error(
        self,
    ) -> None:
        seen = {}
        call_count = 0

        async def handler(request: httpx.Request) -> httpx.Response:
            nonlocal call_count
            call_count += 1
            seen["body"] = json.loads(request.content.decode("utf-8"))
            if call_count == 1:
                return httpx.Response(
                    200,
                    headers={
                        "x-nr-request-id": "req_auto_async",
                        "x-nr-routing": "auto",
                        "x-nr-model": "claude-sonnet-4-6",
                        "x-nr-funding-source": "allowance",
                    },
                    json={
                        "id": "chatcmpl_auto_async",
                        "object": "chat.completion",
                        "choices": [
                            {
                                "index": 0,
                                "message": {"role": "assistant", "content": "ok"},
                                "finish_reason": "stop",
                            }
                        ],
                    },
                )
            return httpx.Response(
                400,
                headers={"x-nr-request-id": "req_auto_async_err"},
                json={
                    "error": {
                        "type": "invalid_request_error",
                        "code": "cost_band_unsatisfiable",
                        "message": "no candidate matches low cost band",
                    }
                },
            )

        client = AsyncnRouter(
            api_key="sk-nrouter-test",
            base_url="https://gateway.example/v1",
            http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        )
        self.addCleanup(client.close)
        response = await client.chat.completions.create(
            model="nrouter/auto",
            messages=[{"role": "user", "content": "hi"}],
            extra_body={"nrouter_optimize": "quality", "nrouter_cost_band": "high"},
        )
        self.assertEqual(seen["body"]["nrouter_optimize"], "quality")
        self.assertEqual(seen["body"]["nrouter_cost_band"], "high")
        self.assertEqual(response.choices[0].message.content, "ok")
        assert client.last_response is not None
        self.assertEqual(client.last_response.model, "claude-sonnet-4-6")
        self.assertEqual(client.last_response.funding_source, "allowance")

        with self.assertRaises(nRouterRequestError) as ctx:
            await client.chat.completions.create(
                model="nrouter/auto",
                messages=[{"role": "user", "content": "hi"}],
                extra_body={"nrouter_cost_band": "low"},
            )
        self.assertEqual(ctx.exception.code, "cost_band_unsatisfiable")
        self.assertFalse(is_retryable(ctx.exception))


class PackagingContractTests(unittest.TestCase):
    """pyproject.toml is not parsed by any other test, so a syntax error in it
    ships silently — it did, in d4222486, and reached PyPI's public repo before
    a build caught it. These assertions are the parse."""

    def _pyproject(self) -> dict:
        # `tomllib` is 3.11+, and pyproject declares a 3.10 floor that CI pins
        # — so a bare `import tomllib` makes this whole file raise
        # ModuleNotFoundError on the interpreter the project claims to support,
        # before a single assertion runs. `tomli` is the same parser under its
        # old name; python-sdk-publish.yml already installs it for the same reason in
        # its version check.
        try:
            import tomllib  # type: ignore[import-not-found]
        except ModuleNotFoundError:  # Python 3.10
            import tomli as tomllib  # type: ignore[no-redef]

        path = SDK_ROOT / "sdks" / "python" / "pyproject.toml"
        with path.open("rb") as fh:
            return tomllib.load(fh)

    def test_pyproject_parses_and_declares_the_published_name(self) -> None:
        project = self._pyproject()["project"]
        self.assertEqual(project["name"], "nrouter-sdk")

    def test_version_agrees_across_every_coupled_site(self) -> None:
        """Version lives in four places. Any one drifting is a broken release."""
        project = self._pyproject()["project"]
        spec = json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text())
        self.assertEqual(project["version"], __import__("nroutersdk").__version__)
        self.assertEqual(project["version"], spec["version"])

    def test_openai_floor_supplies_the_responses_namespace(self) -> None:
        """The client exposes inherited `responses`; it landed in openai 1.66.0
        (ABSENT in 1.65.5, measured). A lower floor resolves to a client without it."""
        deps = self._pyproject()["project"]["dependencies"]
        openai_req = next(d for d in deps if d.startswith("openai"))
        # PEP 508: a requirement carries MANY specifiers. `openai>=3.3.1,<4` is
        # valid and correct — the upper bound is deliberate, because this client
        # reaches into OpenAI-SDK internals. Splitting the raw string on "."
        # parsed "1,<4" as a version part and raised ValueError, so adding a
        # bound broke the verifier rather than the contract.
        floor = next(
            spec.split(">=")[1].strip()
            for spec in openai_req.split(",")
            if ">=" in spec
        )
        self.assertGreaterEqual(
            tuple(int(part) for part in floor.split(".")), (1, 66, 0), openai_req
        )


class ShellExampleContractTests(unittest.TestCase):
    """A comment inside a line continuation is VALID shell that runs the wrong
    thing, so `bash -n` passes and the example is still broken.

    Measured 2026-08-25: a note inserted between `-H ... \\` and its `-d`
    payload terminated the curl invocation, leaving the payload line to execute
    as a standalone command. `bash -n` returned 0 on it. Caught by review, not
    by a linter — hence this assertion.
    """

    def test_no_comment_interrupts_a_line_continuation(self) -> None:
        scripts = sorted((SDK_ROOT / "sdks").glob("*/demo/**/*.sh"))
        for script in scripts:
            lines = script.read_text().split("\n")
            for index, line in enumerate(lines[:-1]):
                if not line.rstrip().endswith("\\"):
                    continue
                following = lines[index + 1].lstrip()
                self.assertFalse(
                    following.startswith("#"),
                    f"{script.name}:{index + 2} a comment follows a line "
                    f"continuation, which silently ends the command above it",
                )

    def test_no_internal_credential_store_paths(self) -> None:
        scripts_dir = SDK_ROOT / "scripts"
        workflows_dir = SDK_ROOT / ".github" / "workflows"
        
        files_to_check = []
        if scripts_dir.exists():
            files_to_check.extend(scripts_dir.rglob("*.sh"))
            files_to_check.extend(scripts_dir.rglob("*.py"))
        if workflows_dir.exists():
            files_to_check.extend(workflows_dir.rglob("*.yml"))
            files_to_check.extend(workflows_dir.rglob("*.yaml"))
            
        # A hidden folder in someone's home directory is a machine-local store: public scripts read
        # credentials from the environment instead.
        private_store = re.compile(
            r"(?:~|\$HOME|\$\{HOME\}|/Users/[^/\s\"']+|/home/[^/\s\"']+)/\.[\w-]*(?:key|cred|secret)", re.I
        )
        # Joined here so this public file holds no absolute home path, not even a made-up one.
        absolute = "/".join(("", "Users", "someone", ".api-keys"))
        absolute_linux = "/".join(("", "home", "someone", ".cred-store"))
        for bad in ("~/.my_admin_keys/x", '"$HOME/.credentials"', "${HOME}/.secrets/a", absolute, absolute_linux):
            self.assertRegex(bad, private_store)
        for good in ("$HOME/.cargo/bin", "~/.npmrc", "secrets.API_KEY"):
            self.assertNotRegex(good, private_store)

        self.assertTrue(files_to_check, "no script or workflow was found to check")
        leaked = [
            str(file_path.relative_to(SDK_ROOT))
            for file_path in files_to_check
            if private_store.search(file_path.read_text(encoding="utf-8", errors="replace"))
        ]
        self.assertFalse(
            leaked,
            "Private credential store paths found in public repository files:\n" + "\n".join(leaked)
        )


class ExampleBodyFieldContractTests(unittest.TestCase):
    """`sdks/*/demo/` is the Rule #14 canonical copy-paste starter for every
    language, and it is world-readable — so an `nrouter_*` field that no
    gateway reads is not a doc typo, it is a starter that guarantees a failed
    request in twelve languages at once.

    This is the test that would have caught the real one. Measured 2026-08-28:
    every example shipped `nrouter_guardrail_ids`, which appeared NOWHERE in
    the gateway (0 hits against 608 `guardrail` references) and in none of the
    three `extra_body_fields` the gateway's own OpenAPI advertises. No provider
    transformation strips it either — they each remove only the fields the
    gateway owns — so it reached the provider verbatim and came back as an
    opaque upstream rejection. Guardrails are real, but they are ASSIGNED per
    key/team/org in the dashboard and resolved by specificity; there is no
    per-request override to send.

    The pin has to run over EVERY example, not just the ones a language test
    happens to parse: the field bypassed the JS SDK entirely (raw extra body →
    gateway → provider), so no SDK-level assertion could see it.
    """

    # A body field always appears quoted or as a bare key introducing a value
    # (`x:` in JS/Python/Ruby, `x =>` in PHP). Anchoring on that keeps local
    # identifiers that merely start with `nrouter_` — `nrouter_get(path)` in
    # ruby.rb, `nrouter_key <- ...` in hello-world/r.R — out of the result,
    # without an allowlist that would rot.
    FIELD_IN_VALUE_POSITION = re.compile(
        r"""["']?(nrouter_[a-z0-9_]+)["']?\s*(?::|=>)"""
    )

    # The spend-row envelope the dashboard returns:
    # GET /api/nrouter-proxy/spend/by-key -> {"log": {... "metadata": {...}}, "total": n}
    # Both openers are anchored on a key introducing an object so that
    # `console.log(`, `logPath:` and `metadata_keys` cannot open a span.
    SPEND_ROW_ENVELOPE_OPENS = re.compile(
        r"""(?<![A-Za-z0-9_])["']?log["']?\s*(?::|=>)\s*\{"""
    )
    METADATA_OBJECT_OPENS = re.compile(
        r"""(?<![A-Za-z0-9_])["']?metadata["']?\s*(?::|=>)\s*\{"""
    )

    @staticmethod
    def _mask_braces_in_literals(text: str) -> str:
        """Return `text` with every `{`/`}` that sits inside a string literal or
        a comment replaced by a space, CHARACTER FOR CHARACTER so that every
        offset still lines up with the original.

        Without this the brace walker below counts a brace in `"use { and }"` or
        in a `${...}` template placeholder, which silently collapses or extends
        an object span and misclassifies the fields in it. Only braces are
        masked, never the quotes or the key names, so a quoted key such as
        `"nrouter_units":` is still matched exactly where it really is.
        """
        out = list(text)
        index, length = 0, len(text)
        quote = None  # the delimiter we are inside, or None
        comment = None  # "line" or "block", or None
        while index < length:
            char = text[index]
            if comment == "line":
                if char == "\n":
                    comment = None
                elif char in "{}":
                    out[index] = " "
            elif comment == "block":
                if char == "*" and text[index + 1 : index + 2] == "/":
                    comment = None
                    index += 1
                elif char in "{}":
                    out[index] = " "
            elif quote is not None:
                if char == "\\":
                    index += 2
                    continue
                if char == quote:
                    quote = None
                elif char in "{}":
                    out[index] = " "
            elif char in "\"'`":
                quote = char
            elif char == "/" and text[index + 1 : index + 2] == "/":
                comment = "line"
                index += 1
            elif char == "/" and text[index + 1 : index + 2] == "*":
                comment = "block"
                index += 1
            index += 1
        return "".join(out)

    @classmethod
    def _object_spans(cls, text: str, opener: "re.Pattern") -> list:
        """Half-open (start, end) offsets of every brace-balanced object literal
        introduced by `opener`. Nesting is walked, so an inner `metadata` object
        keeps the outer `log` span around it. Braces inside string literals and
        comments are masked first, so they cannot skew the depth."""
        spans = []
        masked = cls._mask_braces_in_literals(text)
        for match in opener.finditer(text):
            depth = 0
            index = match.end() - 1  # the `{` itself
            while index < len(masked):
                char = masked[index]
                if char == "{":
                    depth += 1
                elif char == "}":
                    depth -= 1
                    if depth == 0:
                        spans.append((match.end(), index))
                        break
                index += 1
        return spans

    @classmethod
    def _classify(cls, text: str) -> dict:
        """field -> position, for every nRouter field in a value position.

        A field is in `spend-row-metadata` position only when it sits inside a
        `metadata` object that is itself inside a spend-row `log` envelope.
        Everything else — including a bare request-level `metadata` object,
        which the OpenAI-compatible request bodies really do accept — is a
        `request-body` position and stays bound to `extra_body_fields`.
        """
        envelopes = cls._object_spans(text, cls.SPEND_ROW_ENVELOPE_OPENS)
        spend_row_metadata = [
            (lo, hi)
            for lo, hi in cls._object_spans(text, cls.METADATA_OBJECT_OPENS)
            if any(elo <= lo and hi <= ehi for elo, ehi in envelopes)
        ]
        positions = {}
        for match in cls.FIELD_IN_VALUE_POSITION.finditer(text):
            at = match.start(1)
            inside = any(lo <= at < hi for lo, hi in spend_row_metadata)
            # EVERY occurrence is recorded, never just the last one: the same
            # field can legitimately appear as a response key and illegitimately
            # as a request field in one file, and collapsing the two hides the
            # second behind the first.
            positions.setdefault(match.group(1), set()).add(
                "spend-row-metadata" if inside else "request-body"
            )
        return positions

    @classmethod
    def _offenders(cls, text: str, request_allowed: set, metadata_allowed: set) -> dict:
        """field -> sorted positions that refused it. An allowlist per position,
        so a spend-row key is NOT a licence to send that key in a request body,
        and the `metadata` context is NOT an escape hatch for an unlisted key."""
        offenders = {}
        for field, found in cls._classify(text).items():
            refused = sorted(
                position
                for position in found
                if field
                not in (
                    metadata_allowed
                    if position == "spend-row-metadata"
                    else request_allowed
                )
            )
            if refused:
                offenders[field] = refused
        return offenders

    @staticmethod
    def _spec() -> dict:
        return json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text())

    def _spec_fields(self) -> set:
        fields = set(self._spec()["extra_body_fields"])
        self.assertTrue(fields, "the spec declares no extra_body_fields")
        return fields

    def _spec_metadata_fields(self) -> set:
        """The customer-visible spend-row `metadata` keys, derived in
        nrouter-app's `src/lib/logs/sanitize-log-metadata.ts` allowlist and
        published in the spec. `$`-prefixed entries are annotations.

        The section documents the whole surface; this scanner only ENFORCES the
        `nrouter_` namespace, because `FIELD_IN_VALUE_POSITION` is anchored on
        that prefix. `tags` is therefore published and unenforced — it is the
        caller's own key, so there is nothing to refuse.
        """
        section = self._spec()["spend_row_metadata_fields"]
        fields = {key for key in section if not key.startswith("$")}
        self.assertTrue(fields, "the spec declares no spend_row_metadata_fields")
        return fields

    def test_no_example_sends_a_field_the_gateway_does_not_read(self) -> None:
        request_allowed = self._spec_fields()
        metadata_allowed = self._spec_metadata_fields()
        offenders = {}
        paths = sorted((SDK_ROOT / "sdks").glob("*/demo/**/*"))
        for path in paths:
            if not path.is_file():
                continue
            found = self._offenders(
                path.read_text(encoding="utf-8", errors="ignore"),
                request_allowed,
                metadata_allowed,
            )
            for field, positions in sorted(found.items()):
                offenders.setdefault(
                    f"{field} ({', '.join(positions)})", []
                ).append(str(path.relative_to(SDK_ROOT)))
        self.assertEqual(
            offenders,
            {},
            "examples carry nRouter fields absent from the spec allowlist for "
            "the position they appear in: a request-body field must be in "
            "extra_body_fields (the gateway does not read anything else and "
            "forwards it to the provider verbatim), and a spend-row "
            "`log.metadata` key must be in spend_row_metadata_fields",
        )

    def test_the_chat_agent_spend_row_mock_is_accepted(self) -> None:
        """Positive control. The suite mocks the dashboard's own response —
        `{"log": {..., "metadata": {"nrouter_units": ..., "nrouter_cost": ...}}}`
        — which is a RESPONSE surface, not a request body, and must not be read
        as an example teaching customers to send those fields."""
        suite = SDK_ROOT / "sdks" / "js" / "demo" / "chat_agent_suite.js"
        self.assertTrue(suite.is_file(), f"{suite} is missing")
        body = suite.read_text(encoding="utf-8")

        # Assert the ACCEPT PATH was actually exercised before asserting the
        # absence of offenders. Without this the test is green either because
        # the mock is correctly classified, or because the mock no longer has a
        # `log.metadata` shape at all — and only the first is what it claims.
        classified = self._classify(body)
        for field in ("nrouter_units", "nrouter_cost"):
            self.assertIn(
                "spend-row-metadata",
                classified.get(field, set()),
                f"{field} is no longer recognised inside the suite's spend-row "
                f"`log.metadata` envelope, so this positive control proves "
                f"nothing",
            )
        self.assertEqual(
            self._offenders(
                body, self._spec_fields(), self._spec_metadata_fields()
            ),
            {},
        )

    def test_a_brace_in_a_string_or_comment_cannot_skew_a_span(self) -> None:
        """A `{` inside a JS string, a template placeholder or a comment is not
        structure. Counting it splits or extends an object span, which silently
        moves fields between the two allowlists — so the masking is pinned here
        rather than left to the file walk to notice years later."""
        # The stray braces sit INSIDE the `log` envelope and are unbalanced, so
        # an unmasked walker closes that span early, the `metadata` object falls
        # outside it, and the key is misread as a request field.
        fixture = """
        const payload = {
          log: {
            note: 'an unbalanced } brace inside a string',
            // and a lone } inside a comment
            metadata: { nrouter_secret_thing: 1 },
          },
          total: 1,
        };
        """
        self.assertEqual(
            self._offenders(
                fixture, self._spec_fields(), self._spec_metadata_fields()
            ),
            {"nrouter_secret_thing": ["spend-row-metadata"]},
        )

    def test_metadata_context_is_an_allowlist_not_an_escape_hatch(self) -> None:
        """Negative control. `metadata` is a POSITION, not a pass — an unlisted
        nRouter key inside a real spend-row envelope is still refused, so a
        future gateway-internal key cannot be taught to customers by wrapping it
        in the shape this test learned to accept."""
        fixture = """
        res.end(JSON.stringify({
          log: {
            request_id: 'req_1',
            metadata: { nrouter_cost: 0.01, nrouter_secret_thing: 'internal' },
          },
          total: 1,
        }));
        """
        self.assertEqual(
            self._offenders(
                fixture, self._spec_fields(), self._spec_metadata_fields()
            ),
            {"nrouter_secret_thing": ["spend-row-metadata"]},
        )

    def test_a_spend_row_key_is_still_refused_as_a_request_field(self) -> None:
        """The two allowlists do not leak into each other. `nrouter_units` is a
        real RESPONSE key, and sending it is still the exact defect this class
        exists to prevent. `nrouter_cache` beside it is the positive control."""
        fixture = """
        const body = { model: 'gpt-4o-mini', nrouter_cache: true, nrouter_units: 'tokens' };
        """
        self.assertEqual(
            self._offenders(
                fixture, self._spec_fields(), self._spec_metadata_fields()
            ),
            {"nrouter_units": ["request-body"]},
        )

    def test_a_request_level_metadata_object_is_not_a_spend_row(self) -> None:
        """The OpenAI-compatible request bodies really do accept a `metadata`
        object, so `metadata` ALONE cannot mean "response". Only a `metadata`
        nested in the dashboard's `log` envelope is a spend row; without it the
        field is a request field and stays bound to `extra_body_fields`."""
        fixture = """
        const body = { model: 'gpt-4o-mini', metadata: { nrouter_units: 'tokens' } };
        """
        self.assertEqual(
            self._offenders(
                fixture, self._spec_fields(), self._spec_metadata_fields()
            ),
            {"nrouter_units": ["request-body"]},
        )

    def test_the_guardrail_override_is_refused_in_every_position(self) -> None:
        """The field that motivated this class is on NEITHER allowlist, so the
        new response-metadata position must not have quietly readmitted it."""
        fixture = """
        const body = { nrouter_guardrail_ids: ['a'] };
        const row = { log: { metadata: { nrouter_guardrail_ids: ['a'] } } };
        """
        self.assertEqual(
            self._offenders(
                fixture, self._spec_fields(), self._spec_metadata_fields()
            ),
            {"nrouter_guardrail_ids": ["request-body", "spend-row-metadata"]},
        )

    def test_the_retired_guardrail_override_is_gone_everywhere(self) -> None:
        """Named explicitly, because a regex pin can be loosened by accident
        and this particular field was shipped publicly in twelve languages."""
        paths = sorted((SDK_ROOT / "sdks").glob("*/demo/**/*"))
        for path in paths:
            if not path.is_file():
                continue
            self.assertNotIn(
                "nrouter_guardrail_ids",
                path.read_text(encoding="utf-8", errors="ignore"),
                f"{path.relative_to(SDK_ROOT)} still teaches a field the "
                f"gateway does not read",
            )

    def test_base_url_env_resolution(self) -> None:
        """NROUTER_BASE_URL environment variable is respected when base_url is omitted."""
        custom_base = "https://api-stage.nrouter.ai/v1"
        try:
            os.environ["NROUTER_BASE_URL"] = custom_base
            client = nRouter(api_key="sk-nrouter-test-key")
            self.assertEqual(str(client.base_url).rstrip("/"), custom_base)
            self.assertEqual(client._nrouter_base, "https://api-stage.nrouter.ai")

            # Explicit base_url overrides environment variable
            override_base = "https://custom.nrouter.ai/v1"
            client_override = nRouter(
                api_key="sk-nrouter-test-key", base_url=override_base
            )
            self.assertEqual(str(client_override.base_url).rstrip("/"), override_base)
            self.assertEqual(client_override._nrouter_base, "https://custom.nrouter.ai")
        finally:
            os.environ.pop("NROUTER_BASE_URL", None)

    def test_context_manager_lifecycle(self) -> None:
        """Client implements context manager protocol cleanly."""
        with nRouter(api_key="sk-nrouter-test-key") as client:
            self.assertIsNotNone(client)
            self.assertFalse(client.is_closed())
        self.assertTrue(client.is_closed())


class TwoModeRoutingDocsTests(unittest.TestCase):
    """The docs tell one routing story: two ways to ask for a model.

    Direct: the model you name is the model that answers, unless a fallback
    YOU configured takes over. `nrouter/auto`: nRouter chooses an eligible
    model. Model aliases carrying their own routing strategy were withdrawn
    on 2026-10-15, so no doc may still offer one as a current feature — an
    alias name now returns the unknown-model error.
    """

    STORY = "Two ways to ask for a model"
    ROUTING_DOC = SDK_ROOT / "sdks" / "js" / "docs" / "routing.md"
    ROOT_README = SDK_ROOT / "README.md"

    # Phrases that present the withdrawn alias-with-strategy feature as live.
    WITHDRAWN = (
        re.compile(r"(?m)^\|\s*Strategy\s*\|"),  # the per-alias strategy table
        re.compile(r"(?i)pinned strategy"),
        re.compile(r"`pinned`"),
        re.compile(r"(?i)an alias gets (the|its) strategy"),
        re.compile(r"(?i)Smart Router alias(es)? (in `model`|and fallback chains)"),
        re.compile(r"(?i)routing strategies are selected by the model value"),
    )

    def _docs(self) -> list[Path]:
        readmes = sorted(SDK_ROOT.glob("sdks/*/README.md"))
        # Never pass by finding nothing: one README per shipped SDK.
        self.assertGreaterEqual(len(readmes), 10, "SDK READMEs went missing")
        return [self.ROOT_README, self.ROUTING_DOC, *readmes]

    def test_every_routing_surface_tells_the_two_mode_story(self) -> None:
        for path in self._docs():
            text = path.read_text(encoding="utf-8")
            rel = path.relative_to(SDK_ROOT)
            self.assertIn(self.STORY, text, f"{rel} does not tell the two-mode story")
            self.assertIn("nrouter/auto", text, f"{rel} never names nrouter/auto")

    def test_no_surface_offers_the_withdrawn_alias_strategy(self) -> None:
        for path in self._docs():
            text = path.read_text(encoding="utf-8")
            for pattern in self.WITHDRAWN:
                self.assertIsNone(
                    pattern.search(text),
                    f"{path.relative_to(SDK_ROOT)} still offers the withdrawn "
                    f"alias routing strategy ({pattern.pattern!r})",
                )

    def test_routing_doc_states_the_failover_triggers_and_the_auto_refusal(
        self,
    ) -> None:
        text = self.ROUTING_DOC.read_text(encoding="utf-8")
        # What fails over and what never does are customer money facts.
        for needle in ("429", "503", "529", "first byte", "500", "502", "504"):
            self.assertIn(needle, text, f"routing.md no longer mentions {needle}")
        self.assertIn("nrouter_fallbacks", text)
        self.assertIn("fallback_not_allowed", text)
        self.assertIn("Lowest cost", text)
        self.assertIn("x-nr-routing", text)

    def test_spec_descriptions_follow_the_two_mode_story(self) -> None:
        spec = json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text())
        self.assertEqual(
            set(spec["selection_routes"].keys()),
            {"nrouter/auto"},
            "retired nrouter/promo and nrouter/hack routes must not appear in selection_routes",
        )
        fallbacks = spec["extra_body_fields"]["nrouter_fallbacks"]["description"]
        # Sending the field on a request FOR nrouter/auto is itself refused,
        # which is distinct from naming nrouter/auto as a fallback target.
        self.assertRegex(fallbacks, r"request for nrouter/auto")
        self.assertIn("fallback_not_allowed", fallbacks)
        self.assertNotIn("nrouter/promo", fallbacks)
        self.assertNotIn("nrouter/hack", fallbacks)
        allowance_reset = spec["response_headers"]["x-nr-allowance-reset"]["description"]
        self.assertIn("2xx", allowance_reset)
        self.assertIn("plan_allowance_exhausted", allowance_reset)
        budget_err = spec["errors"]["budget_exceeded"]
        self.assertEqual(budget_err["http"], 402)
        self.assertEqual(budget_err["class"], "nRouterBudgetExceededError")
        rate_limit_desc = spec["errors"]["rate_limit_exceeded"]["description"]
        self.assertIn("Throttle", rate_limit_desc)
        self.assertIn("x-nr-limit-source: budget", rate_limit_desc)
        blob = json.dumps(spec)
        for stale in ("Smart Router alias", "alias resolution", "Model alias absent"):
            self.assertNotIn(stale, blob, f"spec still describes {stale!r}")

    def test_every_sdk_readme_mentioning_nrouter_optimize_documents_all_three_strategies(
        self,
    ) -> None:
        readmes = [self.ROOT_README, *sorted(SDK_ROOT.glob("sdks/*/README.md"))]
        mentioning = [
            path
            for path in readmes
            if "nrouter_optimize" in path.read_text(encoding="utf-8")
        ]
        self.assertEqual(
            len(mentioning),
            len(readmes),
            "every shipped SDK README and root README.md must document nrouter_optimize",
        )
        for path in mentioning:
            text = path.read_text(encoding="utf-8")
            rel = path.relative_to(SDK_ROOT)
            for strategy in ("quality", "balanced", "cost"):
                self.assertRegex(
                    text,
                    rf'["\']{strategy}["\']',
                    f"{rel} mentions nrouter_optimize without documenting {strategy!r}",
                )

    # AUTO-55, COST-16, COST-50, ARS-41, ARS-42, ARS-43, ARS-44, AUTO-14, AUTO-70
    def test_every_surface_documents_balanced_not_quality_as_default_strategy(
        self,
    ) -> None:
        stale_quality_default = re.compile(
            r"""(?is)(?:["'`]+quality["'`]+|\*Best for the task\*)[\s/*]*"""
            r"""(?:by default|,\s*default|\([^)]*default[^)]*\))"""
            r"""|`quality`\s+strategy\s*\([^)]*default"""
        )
        balanced_default = re.compile(
            r"""(?is)["'`]+balanced["'`]+[\s/*]*(?:by default|,\s*default|\([^)]*default)"""
        )
        option_doc_files = [
            SDK_ROOT / "sdks" / "js" / "src" / "types.ts",
            SDK_ROOT / "sdks" / "python" / "nroutersdk" / "client.py",
            SDK_ROOT / "sdks" / "go" / "options.go",
            SDK_ROOT / "sdks" / "rust" / "src" / "options.rs",
        ]
        for path in [*self._docs(), *option_doc_files]:
            text = path.read_text(encoding="utf-8")
            rel = path.relative_to(SDK_ROOT)
            self.assertIsNone(
                stale_quality_default.search(text),
                f'{rel} still advertises "quality" / Best for the task as the default strategy',
            )

        routing_text = self.ROUTING_DOC.read_text(encoding="utf-8")
        self.assertIn(
            "*Balanced* (the default)",
            routing_text,
            "sdks/js/docs/routing.md must document *Balanced* (the default)",
        )

        readmes = [self.ROOT_README, *sorted(SDK_ROOT.glob("sdks/*/README.md"))]
        for path in readmes:
            text = path.read_text(encoding="utf-8")
            rel = path.relative_to(SDK_ROOT)
            self.assertRegex(
                text,
                balanced_default,
                f'{rel} does not document "balanced" as the default strategy',
            )

        for path in option_doc_files:
            text = path.read_text(encoding="utf-8")
            rel = path.relative_to(SDK_ROOT)
            self.assertRegex(
                text,
                balanced_default,
                f'{rel} does not document "balanced" as the organization default strategy',
            )

    # AUTO-55, COST-16, COST-50, ARS-41, ARS-42, ARS-43, ARS-44, AUTO-14, AUTO-70
    def test_all_sdks_and_docs_document_cost_band_and_unsatisfiable_error(
        self,
    ) -> None:
        docs = [
            self.ROOT_README,
            self.ROUTING_DOC,
            *sorted(SDK_ROOT.glob("sdks/*/README.md")),
        ]
        for path in docs:
            text = path.read_text(encoding="utf-8")
            rel = path.relative_to(SDK_ROOT)
            self.assertIn("nrouter/auto", text, f"{rel} missing nrouter/auto")
            self.assertIn(
                "nrouter_cost_band", text, f"{rel} missing nrouter_cost_band"
            )
            self.assertIn(
                "cost_band_unsatisfiable",
                text,
                f"{rel} missing cost_band_unsatisfiable",
            )


def _live_catalog_ids() -> tuple[set[str], set[str]]:
    """(live ids, retired ids) from the committed served-catalog snapshot."""
    snapshot = json.loads(
        (SDK_ROOT / "spec" / "model-catalog-snapshot.json").read_text(encoding="utf-8")
    )
    live = {m["id"] for m in snapshot["models"] if not m["retired"]}
    retired = {m["id"] for m in snapshot["models"] if m["retired"]}
    return live, retired


def _model_name_checker():
    sys.path.insert(0, str(SDK_ROOT / "conformance"))
    import check_model_names  # noqa: PLC0415

    return check_model_names


class RefreshedModelIdsAreServedTests(unittest.TestCase):
    """Every model id a default, demo, example or live test sends must be a
    LIVE (non-retired) id in `spec/model-catalog-snapshot.json`. A retired id
    there is a request the gateway answers 404, so a customer copying the
    example, or the daily health check, fails on the model and not the SDK."""

    # Ids that are deliberately NOT served, each with the reason it exists.
    DELIBERATE_NON_MODELS = {
        # the cross-SDK negative probe: it must 404
        ("sdks/go/demo/sdk_validation_agent.go", "definitely-invalid-model-go-cross-sdk"),
        # an offline prompt-variable stub, never sent to the gateway
        ("sdks/js/demo/node.ts", "fake"),
    }

    # The non-doc sources whose model ids were refreshed to the served catalog.
    REFRESHED_SOURCES = (
        "examples/byok_inspection.py",
        "examples/gemini-flash-chat.ts",
        "examples/gemini_flash_chat.py",
        "examples/meta-llama-chat.ts",
        "sdks/android/src/test/kotlin/ai/nrouter/sdk/android/LiveTest.kt",
        "sdks/android/src/main/kotlin/ai/nrouter/sdk/android/NRouterAndroid.kt",
        "sdks/dart/demo/nrouter_example.dart",
        "sdks/dart/lib/src/client.dart",
        "sdks/dart/test/live_test.dart",
        "sdks/go/client.go",
        "sdks/go/demo/sdk_validation_agent.go",
        "sdks/go/demo/stream/main.go",
        "sdks/go/live_test.go",
        "sdks/java/demo/quickstart.java",
        "sdks/java/src/test/java/ai/nrouter/sdk/LiveTest.java",
        "sdks/js/demo/agent.js",
        "sdks/js/demo/aggressive-agent-test.js",
        "sdks/js/demo/chat-agent/chat-agent.mjs",
        "sdks/js/demo/demo-e2e-sdk-example/index.mjs",
        "sdks/js/demo/interactive-agent.mjs",
        "sdks/js/demo/node.ts",
        "sdks/js/demo/quickstart.js",
        "sdks/js/demo/quickstart.ts",
        "sdks/js/demo/ui/public/index.html",
        "sdks/js/demo/ui/server.js",
        "sdks/js/demo/voice-agent/voice-agent.mjs",
        "sdks/js/examples/gemini-flash-chat.ts",
        "sdks/js/examples/meta-llama-chat.ts",
        "sdks/js/src/index.ts",
        "sdks/js/src/memory.ts",
        "sdks/kotlin/src/main/kotlin/ai/nrouter/sdk/NRouter.kt",
        "sdks/kotlin/src/test/kotlin/ai/nrouter/sdk/LiveTest.kt",
        "sdks/python/demo/04_anthropic_messages.py",
        "sdks/python/demo/demo_e2e_suite.py",
        "sdks/python/demo/full_walkthrough.py",
        "sdks/python/examples/gemini_flash_chat.py",
        "sdks/r/tests/testthat/test-live.R",
        "sdks/rust/src/lib.rs",
        "sdks/rust/tests/live.rs",
        "sdks/swift/Sources/NRouter/NRouter.swift",
        "sdks/swift/Tests/NRouterTests/LiveTests.swift",
        "sdks/swift/demo/sdk_validation_agent.swift",
    )

    HEALTH_DEFAULT_PATTERNS = (
        # DEFAULT_MODEL = "openai/gpt-4.1-mini"
        re.compile(r'^\s*DEFAULT_\w*MODEL\s*=\s*"([^"]+)"', re.M),
        # os.environ.get("NROUTER_HEALTH_MESSAGES_MODEL", "") or "claude-haiku-5-5"
        re.compile(r'_MODEL",\s*""\)\s*or\s*"([^"]+)"'),
        # ${NROUTER_HEALTH_GUARDRAIL_MODEL:-claude-haiku-5-5}
        re.compile(r'_MODEL:-([^}"]+)\}'),
    )

    def _assert_live(self, found: list[tuple[str, str]]) -> None:
        checker = _model_name_checker()
        live, retired = _live_catalog_ids()
        unserved = sorted(
            f"{rel}: {model_id}" + (" (RETIRED)" if model_id in retired else "")
            for rel, model_id in found
            if (rel, model_id) not in self.DELIBERATE_NON_MODELS
            and not checker.model_is_served(model_id, live)
        )
        self.assertEqual(unserved, [], "model ids not live in the served-catalog snapshot")

    def test_health_check_default_models_are_live_catalog_ids(self) -> None:
        found: list[tuple[str, str]] = []
        health_dir = SDK_ROOT / "scripts" / "curl_health_checks"
        for path in sorted([*health_dir.glob("*.py"), *health_dir.glob("*.sh")]):
            text = path.read_text(encoding="utf-8")
            for pattern in self.HEALTH_DEFAULT_PATTERNS:
                for match in pattern.finditer(text):
                    found.append((str(path.relative_to(SDK_ROOT)), match.group(1).strip()))
        ids = {model_id for _, model_id in found}
        # Non-zero fixture truth: the scan must actually see the refreshed defaults.
        for expected in ("openai/gpt-4.1-mini", "claude-haiku-5-5", "anthropic/claude-haiku-5-5"):
            self.assertIn(expected, ids)
        self.assertNotIn("openai/gpt-4o-mini", ids)
        self.assertNotIn("claude-haiku-4-5", ids)
        self._assert_live(found)

    def test_shared_health_model_default_is_the_live_small_model(self) -> None:
        sys.path.insert(0, str(SDK_ROOT / "scripts" / "curl_health_checks"))
        import _curl_common  # noqa: PLC0415

        live, _ = _live_catalog_ids()
        self.assertEqual(_curl_common.DEFAULT_HEALTH_MODEL, "openai/gpt-4.1-mini")
        self.assertIn(_curl_common.DEFAULT_HEALTH_MODEL, live)

    def test_sdk_demo_example_and_live_test_model_ids_are_live_catalog_ids(self) -> None:
        checker = _model_name_checker()
        found: list[tuple[str, str]] = []
        for rel in self.REFRESHED_SOURCES:
            path = SDK_ROOT / rel
            self.assertTrue(path.is_file(), f"{rel} is missing")
            found.extend((rel, model_id) for _, model_id in checker.scan_file_for_models(path))
        # Non-zero fixture truth: the extractor must see the refreshed ids.
        ids = {model_id for _, model_id in found}
        self.assertIn("gpt-5.5", ids)
        self.assertGreaterEqual(len(found), 25)
        self._assert_live(found)

    def test_quickstart_notebook_uses_live_models_on_the_wire_that_serves_them(
        self,
    ) -> None:
        """A Claude model on chat completions is a 404
        `model_unavailable_on_route`, so the chat cells must not use one and the
        Messages cell must."""
        import ast  # noqa: PLC0415

        from nroutersdk import uses_messages_wire  # noqa: PLC0415

        rel = "notebooks/quickstart.ipynb"
        notebook = json.loads((SDK_ROOT / rel).read_text(encoding="utf-8"))
        calls: list[tuple[str, str]] = []
        for cell in notebook["cells"]:
            source = "".join(cell["source"])
            if cell["cell_type"] != "code" or source.startswith("!"):
                continue
            for node in ast.walk(ast.parse(source)):
                if not isinstance(node, ast.Call):
                    continue
                for keyword in node.keywords:
                    if keyword.arg == "model":
                        calls.append((ast.unparse(node.func), keyword.value.value))

        self.assertEqual(
            [func for func, _ in calls],
            [
                "client.chat.completions.create",
                "client.chat.completions.create",
                "client.messages.count_tokens",
                "client.messages.create",
            ],
        )
        for func, model in calls:
            self.assertEqual(
                uses_messages_wire(model),
                func.startswith("client.messages."),
                (func, model),
            )
        self._assert_live([(rel, model) for _, model in calls])

    def test_quickstart_notebook_links_to_the_dashboard_host(self) -> None:
        notebook = json.loads(
            (SDK_ROOT / "notebooks" / "quickstart.ipynb").read_text(encoding="utf-8")
        )
        text = "\n".join("".join(cell["source"]) for cell in notebook["cells"])
        self.assertIn("(get one at [app.nrouter.ai](https://app.nrouter.ai))", text)
        self.assertNotIn("nrouter.ai/dashboard", text)


def _workflow(name: str) -> dict:
    import yaml  # noqa: PLC0415

    return yaml.safe_load(
        (SDK_ROOT / ".github" / "workflows" / f"{name}.yml").read_text(encoding="utf-8")
    )


def _steps(job: dict) -> list[dict]:
    return job.get("steps", [])


class WorkflowHardeningContractTests(unittest.TestCase):
    """Pins the CI hardening: least-privilege tokens, SHA-pinned actions, no
    expression interpolation inside shell scripts, a single daily schedule,
    blank model inputs deferring to the scripts, a fast API-key preflight, and
    health reports that still ship when checks fail."""

    HARDENED = ("sdk-curl-health-checks", "sdk-health-check", "r-sdk-publish", "sdk-all-ci")
    PINNED = re.compile(r"@[0-9a-f]{40}$")

    def test_every_third_party_action_is_pinned_to_a_commit_sha(self) -> None:
        unpinned = []
        for name in self.HARDENED:
            for job_name, job in _workflow(name)["jobs"].items():
                for step in _steps(job):
                    uses = step.get("uses")
                    if uses and not uses.startswith("./") and not self.PINNED.search(uses):
                        unpinned.append(f"{name}/{job_name}: {uses}")
        self.assertEqual(unpinned, [])

    def test_no_run_script_interpolates_an_expression(self) -> None:
        # `${{ inputs.x }}` inside `run:` is pasted into the shell before it
        # runs, so a crafted dispatch input becomes a command. Pass it via env.
        offenders = []
        for name in self.HARDENED:
            for job_name, job in _workflow(name)["jobs"].items():
                for step in _steps(job):
                    if "${{" in (step.get("run") or ""):
                        offenders.append(f"{name}/{job_name}/{step.get('name')}")
        self.assertEqual(offenders, [])

    def test_top_level_token_is_read_only(self) -> None:
        for name in self.HARDENED:
            with self.subTest(workflow=name):
                self.assertEqual(_workflow(name)["permissions"], {"contents": "read"})

    def test_curl_health_checks_has_no_schedule_of_its_own(self) -> None:
        triggers = _workflow("sdk-curl-health-checks")[True]  # YAML 1.1 parses `on` as True
        self.assertNotIn("schedule", triggers)
        self.assertIn("schedule", _workflow("sdk-health-check")[True])

    def test_blank_model_inputs_defer_to_the_script_defaults(self) -> None:
        wf = _workflow("sdk-curl-health-checks")
        inputs = wf[True]["workflow_dispatch"]["inputs"]
        self.assertEqual(inputs["probe_model"]["default"], "")
        self.assertEqual(inputs["guardrail_model"]["default"], "")
        for job_name, job in wf["jobs"].items():
            for var in ("PROBE_MODEL", "GUARDRAIL_MODEL"):
                if var in job.get("env", {}):
                    with self.subTest(job=job_name, var=var):
                        self.assertTrue(job["env"][var].endswith("|| '' }}"), job["env"][var])
            for step in _steps(job):
                run = step.get("run") or ""
                for flag, var in (("--probe-model", "PROBE_MODEL"), ("--model", "GUARDRAIL_MODEL")):
                    if f'{flag} "${var}"' in run:
                        with self.subTest(job=job_name, flag=flag):
                            self.assertIn(f'if [[ -n "${var}" ]]', run)

    def test_every_live_suite_is_preceded_by_the_api_key_preflight(self) -> None:
        jobs = _workflow("sdk-curl-health-checks")["jobs"]
        for job_name, job in jobs.items():
            names = [step.get("name", "") for step in _steps(job)]
            live = [i for i, n in enumerate(names) if n.startswith("Run ") and "self-test" not in n]
            with self.subTest(job=job_name):
                self.assertEqual(len(live), 1)
                preflight = names.index("Confirm the API key is accepted")
                self.assertLess(preflight, live[0])
                step = _steps(job)[preflight]
                self.assertEqual(step["if"], _steps(job)[live[0]]["if"])
                self.assertIn("401|403", step["run"])
                self.assertIn("exit 1", step["run"])
                self.assertIn("--max-time", step["run"])

    def test_consolidated_live_run_only_on_explicit_dispatch(self) -> None:
        job = _workflow("sdk-curl-health-checks")["jobs"]["consolidated-curl"]
        self.assertEqual(
            job["env"]["RUN_LIVE"],
            "${{ github.event_name == 'workflow_dispatch' && inputs.job == 'consolidated' }}",
        )
        steps = {s.get("name"): s for s in _steps(job)}
        self.assertNotIn("if", steps["Run offline self-tests"])
        self.assertIn("env.RUN_LIVE == 'true'", steps["Run Consolidated Health Checks"]["if"])

    def test_daily_health_report_ships_even_when_checks_fail(self) -> None:
        wf = _workflow("sdk-health-check")
        self.assertIs(wf["concurrency"]["cancel-in-progress"], False)
        job = wf["jobs"]["health-checks"]
        steps = {s.get("name"): s for s in _steps(job)}
        for name in (
            "Generate HTML Report",
            "Send Daily Health Alert Email",
            "Upload Health Check Artifacts",
        ):
            with self.subTest(step=name):
                self.assertIn("!cancelled()", steps[name]["if"])
                self.assertNotIn("always()", steps[name]["if"])
        upload = steps["Upload Health Check Artifacts"]
        self.assertEqual(upload["with"]["retention-days"], 30)

    def test_daily_health_check_holds_no_write_token_and_pushes_no_branch(self) -> None:
        # The gh-pages status page was retired: the job keeps the read-only
        # top-level token, and no step clones, commits or pushes any branch.
        job = _workflow("sdk-health-check")["jobs"]["health-checks"]
        self.assertNotIn("permissions", job)
        for step in _steps(job):
            run = step.get("run") or ""
            with self.subTest(step=step.get("name")):
                self.assertNotIn("gh-pages", run)
                self.assertNotIn("git push", run)
                self.assertNotIn("git commit", run)
                self.assertNotIn("GITHUB_TOKEN", json.dumps(step.get("env") or {}))

    def test_r_release_job_alone_holds_write_and_only_on_main_push(self) -> None:
        jobs = _workflow("r-sdk-publish")["jobs"]
        self.assertNotIn("permissions", jobs["test-and-check"])
        release = jobs["release"]
        self.assertEqual(release["needs"], "test-and-check")
        self.assertEqual(release["permissions"], {"contents": "write"})
        self.assertEqual(
            release["if"], "github.event_name == 'push' && github.ref == 'refs/heads/main'"
        )
        self.assertTrue(any("release-r" in (s.get("run") or "") for s in _steps(release)))
        self.assertFalse(
            any("release-r" in (s.get("run") or "") for s in _steps(jobs["test-and-check"]))
        )

    def test_all_language_ci_runs_on_development_and_every_job_is_bounded(self) -> None:
        wf = _workflow("sdk-all-ci")
        self.assertEqual(sorted(wf[True]["push"]["branches"]), ["development", "main"])
        self.assertIn("github.workflow", wf["concurrency"]["group"])
        self.assertIs(wf["concurrency"]["cancel-in-progress"], True)
        for job_name, job in wf["jobs"].items():
            with self.subTest(job=job_name):
                self.assertIsInstance(job.get("timeout-minutes"), int)


class RegionRefusalParityTests(unittest.TestCase):
    """The four 403 regional refusals: spec, shared fixture and all ten SDKs agree.

    covers: INV-SECURITY-WIRE (classify by code, never by message),
    INV-RETRY-TIMEOUT-FAILOVER (permanent refusal, never retried)."""

    CODES = {
        "model_unavailable_in_region",
        "model_unavailable_for_organization",
        "organization_details_required",
        "nrouter_unavailable_in_region",
    }
    # Every file that has to name all four codes, and the typed error it maps them to.
    # The second group is each SDK's "known code" list, which decides whether a code-less
    # envelope whose `type` is one of these codes is promoted to that code.
    SITES = {
        "js": (("sdks/js/src/errors.ts",), "nRouterRegionUnavailableError"),
        "python": (("sdks/python/nroutersdk/client.py",), "nRouterRegionUnavailableError"),
        "go": (("sdks/go/errors.go", "sdks/go/stream.go"), "KindRegionUnavailable"),
        "rust": (("sdks/rust/src/errors.rs", "sdks/rust/src/http.rs"), "RegionUnavailable"),
        "java": (
            (
                "sdks/java/src/main/java/ai/nrouter/sdk/NRouterException.java",
                "sdks/java/src/main/java/ai/nrouter/sdk/NRouterHttpClient.java",
            ),
            "REGION_UNAVAILABLE",
        ),
        "kotlin": (
            (
                "sdks/kotlin/src/main/kotlin/ai/nrouter/sdk/NRouterError.kt",
                "sdks/kotlin/src/main/kotlin/ai/nrouter/sdk/NRouter.kt",
            ),
            "RegionUnavailable",
        ),
        "dart": (
            ("sdks/dart/lib/src/errors.dart", "sdks/dart/lib/src/client.dart"),
            "NRouterRegionUnavailableError",
        ),
        "swift": (
            ("sdks/swift/Sources/NRouter/NRouterError.swift", "sdks/swift/Sources/NRouter/NRouter.swift"),
            "regionUnavailable",
        ),
        "r": (("sdks/r/R/errors.R",), "nrouter_region_unavailable_error"),
    }

    def _spec(self) -> dict:
        return json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text(encoding="utf-8"))

    def _fixture(self) -> dict:
        path = SDK_ROOT / "conformance" / "fixtures" / "region-refusals.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def test_spec_declares_the_four_codes_as_403_region_errors(self) -> None:
        spec = self._spec()
        region = {
            code for code, entry in spec["errors"].items()
            if entry["class"] == "nRouterRegionUnavailableError"
        }
        self.assertEqual(region, self.CODES)
        for code in sorted(self.CODES):
            with self.subTest(code=code):
                entry = spec["errors"][code]
                self.assertEqual(entry["http"], 403)
                self.assertIn("Not retryable", entry["description"])
                self.assertIn("nothing was spent", entry["description"])
        reasons = set(spec["response_headers"]["x-nr-auth-reason"]["values"])
        self.assertTrue(self.CODES <= reasons, sorted(self.CODES - reasons))

    def test_shared_fixture_records_each_code_once_as_a_coded_403(self) -> None:
        fixture = self._fixture()
        self.assertEqual(fixture["spec_class"], "nRouterRegionUnavailableError")
        seen = []
        request_ids = set()
        for refusal in fixture["refusals"]:
            code = refusal["body"]["error"]["code"]
            seen.append(code)
            with self.subTest(code=code):
                self.assertEqual(refusal["status"], 403)
                self.assertEqual(refusal["headers"]["x-nr-auth-reason"], code)
                self.assertEqual(refusal["headers"]["cache-control"], "no-store")
                self.assertTrue(refusal["body"]["error"]["message"])
                request_ids.add(refusal["headers"]["x-nr-request-id"])
        self.assertEqual(sorted(seen), sorted(self.CODES))
        self.assertEqual(len(request_ids), len(seen), "each refusal needs its own request id")

    def test_every_sdk_maps_all_four_codes_to_its_region_error(self) -> None:
        self.assertEqual(
            sorted([*self.SITES, "android"]),
            sorted(p.name for p in (SDK_ROOT / "sdks").iterdir() if p.is_dir()),
            "a new SDK must join this parity table",
        )
        for sdk, (files, typed) in self.SITES.items():
            blob = ""
            for rel in files:
                text = (SDK_ROOT / rel).read_text(encoding="utf-8")
                blob += text
                for code in sorted(self.CODES):
                    with self.subTest(sdk=sdk, file=rel, code=code):
                        self.assertTrue(
                            re.search(rf"(?<![A-Za-z0-9_]){code}(?![A-Za-z0-9_])", text),
                            f"{rel} does not name {code}",
                        )
            with self.subTest(sdk=sdk, typed=typed):
                self.assertIn(typed, blob)

    def test_android_describes_the_region_error_by_type_not_by_message(self) -> None:
        text = (
            SDK_ROOT / "sdks/android/src/main/kotlin/ai/nrouter/sdk/android/NRouterAndroid.kt"
        ).read_text(encoding="utf-8")
        self.assertIn("is NRouterError.RegionUnavailable ->", text)


class TestAllSwiftLanesTests(unittest.TestCase):
    """scripts/test-all.sh: the strict Swift build always runs where `swift` exists;
    `swift test` runs only where XCTest is installed (Xcode on macOS)."""

    SCRIPT = SDK_ROOT / "scripts" / "test-all.sh"

    def _have_function(self) -> str:
        text = self.SCRIPT.read_text(encoding="utf-8")
        match = re.search(r"^have\(\) \{\n.*?^\}\n", text, re.S | re.M)
        self.assertIsNotNone(match, "have() not found in test-all.sh")
        return match.group(0)

    def _probe(self, *, swift: bool, os_name: str, xcrun_ok: bool) -> int:
        import subprocess
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            stubs = Path(tmp)

            def stub(name: str, body: str) -> None:
                path = stubs / name
                path.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
                path.chmod(0o755)

            if swift:
                stub("swift", "exit 0")
            stub("uname", f"echo {os_name}")
            stub("xcrun", "exit 0" if xcrun_ok else "exit 1")
            return subprocess.run(
                ["/bin/bash", "-c", self._have_function() + "have xctest"],
                env={"PATH": str(stubs)},
                check=False,
            ).returncode

    def test_xctest_probe_needs_swift(self) -> None:
        self.assertEqual(self._probe(swift=False, os_name="Linux", xcrun_ok=True), 1)
        self.assertEqual(self._probe(swift=False, os_name="Darwin", xcrun_ok=True), 1)

    def test_xctest_probe_trusts_the_toolchain_off_macos(self) -> None:
        self.assertEqual(self._probe(swift=True, os_name="Linux", xcrun_ok=False), 0)

    def test_xctest_probe_on_macos_requires_xcode_xctest(self) -> None:
        self.assertEqual(self._probe(swift=True, os_name="Darwin", xcrun_ok=False), 1)
        self.assertEqual(self._probe(swift=True, os_name="Darwin", xcrun_ok=True), 0)

    def test_swift_build_and_tests_are_separate_lanes(self) -> None:
        text = self.SCRIPT.read_text(encoding="utf-8")
        build = re.search(r'run_lane "Swift build" "swift" \\\n(.*?)"\n', text, re.S)
        tests = re.search(r'run_lane "Swift tests" "swift xctest" \\\n(.*?)"\n', text, re.S)
        self.assertIsNotNone(build, "Swift build lane missing or gated on more than swift")
        self.assertIsNotNone(tests, "Swift tests lane missing or not gated on xctest")
        self.assertIn("-strict-concurrency=complete", build.group(1))
        self.assertIn("-warnings-as-errors", build.group(1))
        self.assertNotIn("swift test", build.group(1))
        self.assertIn("swift test", tests.group(1))
        self.assertNotIn('run_lane "Swift" ', text)


class ModelCatalogContractTests(unittest.TestCase):
    def test_spec_documents_models_fields_errors_and_model_id_grammar(self) -> None:
        spec = json.loads((SDK_ROOT / "spec" / "nrouter-sdk-spec.json").read_text())
        by_path = {ep["path"]: ep for ep in spec["supported_endpoints"]}
        models_ep = by_path["/v1/models"]
        model_ep = by_path["/v1/models/{model_id}"]

        for ep in (models_ep, model_ep):
            fields = ep.get("response_fields", {})
            for req_field in ("id", "object", "created", "owned_by", "nrouter_endpoints"):
                self.assertIn(req_field, fields, f"{ep['path']} missing response_fields.{req_field}")
            self.assertEqual(fields["owned_by"].get("value"), "nrouter")
            self.assertEqual(fields["object"].get("value"), "model")
            self.assertEqual(fields["created"].get("type"), "integer")
            self.assertEqual(fields["nrouter_endpoints"].get("type"), "array")

            errs = ep.get("error_responses", {})
            for status_key in ("401", "503"):
                self.assertIn(status_key, errs, f"{ep['path']} missing error {status_key}")
            self.assertEqual(errs["401"]["code"], "invalid_api_key")

        detail_errs = model_ep.get("error_responses", {})
        self.assertNotIn("403", detail_errs)
        self.assertEqual(detail_errs.get("404", {}).get("code"), "model_not_found")

        grammar = model_ep.get("model_id_grammar") or spec.get("model_id_grammar")
        self.assertIsInstance(grammar, dict)
        self.assertIn("reject_segments_before_and_after_percent_decode", grammar)
        self.assertIn("..", grammar["reject_segments_before_and_after_percent_decode"])
        self.assertIn(".", grammar["reject_segments_before_and_after_percent_decode"])

    def test_python_models_and_nrouter_models_contract(self) -> None:
        from nroutersdk import nRouterConfigurationError

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/v1/models":
                body = {
                    "object": "list",
                    "data": [
                        {
                            "id": "openai/gpt-5.4-nano",
                            "object": "model",
                            "created": 0,
                            "owned_by": "nrouter",
                            "nrouter_endpoints": ["/v1/chat/completions"],
                        }
                    ],
                }
            else:
                body = {
                    "id": "openai/gpt-5.4-nano",
                    "object": "model",
                    "created": 0,
                    "owned_by": "nrouter",
                    "nrouter_endpoints": ["/v1/chat/completions"],
                }
            return httpx.Response(
                200,
                headers={"content-type": "application/json", "x-nr-request-id": "req-contract-models"},
                content=json.dumps(body).encode("utf-8"),
            )

        client = nRouter(
            api_key="sk-nrouter-contract-test",
            base_url="https://api.nrouter.ai/v1",
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        )
        self.addCleanup(client.close)

        listed = client.models.list()
        self.assertEqual(len(listed.data), 1)
        self.assertEqual(listed.data[0].id, "openai/gpt-5.4-nano")
        self.assertEqual(listed.data[0].created, 0)
        self.assertEqual(listed.data[0].owned_by, "nrouter")
        self.assertEqual(listed.data[0].nrouter_endpoints, ["/v1/chat/completions"])

        retrieved = client.models.retrieve("openai/gpt-5.4-nano")
        self.assertEqual(retrieved.id, "openai/gpt-5.4-nano")
        self.assertEqual(retrieved.created, 0)
        self.assertEqual(retrieved.owned_by, "nrouter")
        self.assertEqual(retrieved.nrouter_endpoints, ["/v1/chat/completions"])

        native = client.nrouter_models.retrieve("openai/gpt-5.4-nano")
        self.assertEqual(native["id"], "openai/gpt-5.4-nano")
        with self.assertRaises(nRouterConfigurationError):
            client.nrouter_models.retrieve("openai/%2e%2e/admin")

    def test_decisions_contract_and_pre_egress_validation(self) -> None:
        from nroutersdk import AsyncnRouter, nRouter, nRouterConfigurationError

        calls: list[tuple[str, dict]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            payload = json.loads(request.content.decode("utf-8"))
            calls.append((request.url.path, payload))
            return httpx.Response(
                200,
                headers={"content-type": "application/json", "x-nr-request-id": "req-dec-contract"},
                content=json.dumps({
                    "id": "dec_contract_1",
                    "object": "decision",
                    "model": payload["model"],
                    "answers": {
                        "escalate": {"type": "noul", "probability": 0.88, "confidence": 0.76},
                        "queue": {
                            "type": "choice",
                            "choice": "sre_oncall",
                            "probabilities": {"sre_oncall": 0.9, "billing": 0.1},
                            "confidence": 0.8,
                        },
                        "severity": {
                            "type": "rubric",
                            "score": 0.85,
                            "probabilities": {"low": 0.1, "high": 0.9},
                            "confidence": 0.8,
                        },
                    },
                    "usage": {"input_tokens": 11, "output_tokens": 0, "total_tokens": 11},
                }).encode("utf-8"),
            )

        client = nRouter(
            api_key="sk-nrouter-contract-test",
            base_url="https://api.nrouter.ai/v1",
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        )
        self.addCleanup(client.close)

        with self.assertRaises(nRouterConfigurationError):
            client.decisions.create(
                model="google/gemini-decision-1",
                input="hi",
                state={"turn": 1},
                questions={"escalate": {"type": "noul", "instructions": "Escalate?"}},
            )
        self.assertEqual(calls, [])

        res = client.decisions.create(
            model="google/gemini-decision-1",
            input="Payment HTTP 500 across two regions",
            questions={
                "escalate": {"type": "noul", "instructions": "Page on-call?"},
                "queue": {
                    "type": "choice",
                    "instructions": "Owning queue",
                    "criteria": {"sre_oncall": "Outages", "billing": "Payments"},
                },
                "severity": {
                    "type": "rubric",
                    "instructions": "Severity",
                    "criteria": ["low", "high"],
                },
            },
        )
        self.assertEqual(res["object"], "decision")
        self.assertEqual(res["answers"]["queue"]["choice"], "sre_oncall")
        self.assertIsNotNone(client.last_response)
        self.assertEqual(client.last_response.request_id, "req-dec-contract")
        self.assertEqual(calls[0][0], "/v1/decisions")

        async def _async_round_trip() -> None:
            async_client = AsyncnRouter(
                api_key="sk-nrouter-contract-test",
                base_url="https://api.nrouter.ai/v1",
                http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
            )
            try:
                async_res = await async_client.decisions.create(
                    model="google/gemini-decision-1",
                    state={"region_count": 2},
                    questions={"escalate": {"type": "noul", "instructions": "Page on-call?"}},
                )
                self.assertEqual(async_res["id"], "dec_contract_1")
            finally:
                await async_client.close()

        import asyncio
        asyncio.run(_async_round_trip())


# AT THE BOTTOM, and that is the whole point. This block used to sit at line
# 492 with THREE test classes defined after it, so `unittest.main()` ran
# before they existed: `python3 tests/test_sdk_contract.py` printed "OK" with
# no "Ran N tests" line and executed none of them. CI uses `-m unittest`,
# which imports the module first and does collect them, so the gate was live
# in CI and silently empty for anyone verifying the obvious way.
if __name__ == "__main__":
    unittest.main()
