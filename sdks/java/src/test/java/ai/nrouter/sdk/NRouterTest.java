package ai.nrouter.sdk;

import com.openai.client.OpenAIClient;
import java.net.http.HttpHeaders;
import java.time.Duration;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.assertThrows;

class NRouterTest {

    @Test
    void vendorRequestDeadlineOutlivesTheGatewayStreamingSla() {
        assertEquals(Duration.ofSeconds(900), NRouterHttpClient.GATEWAY_STREAMING_DEADLINE);
        assertEquals(Duration.ofSeconds(410), NRouterHttpClient.GATEWAY_MAX_TIME_TO_FIRST_BYTE);
        assertTrue(
                NRouterHttpClient.DEFAULT_REQUEST_TIMEOUT.compareTo(
                        NRouterHttpClient.GATEWAY_MAX_TIME_TO_FIRST_BYTE.plus(
                                NRouterHttpClient.GATEWAY_STREAMING_DEADLINE)) > 0,
                "the SDK must not truncate a stream the gateway still considers healthy");
        assertEquals(NRouterHttpClient.DEFAULT_REQUEST_TIMEOUT, NRouter.timeoutProfile().request());
    }

    @Test
    void rejectsInvalidKeysBeforeBuildingClient() {
        assertThrows(IllegalArgumentException.class, () -> NRouter.create("bad-key"));
    }

    @Test
    void buildsClientWithValidLookingKeyAndDefaultBaseUrl() {
        OpenAIClient client = NRouter.create("sk-nrouter-test");
        assertNotNull(client);
    }

    @Test
    void nullBaseUrlFallsBackToDefaultBaseUrl() {
        OpenAIClient client = NRouter.create("sk-nrouter-test", null);
        assertNotNull(client);
    }

    @Test
    void promptSelectionMapsToGatewayFields() {
        NRouter.PromptSelection selection = NRouter.promptTemplate("  tpl_123  ", Map.of("name", "Ada"));
        assertEquals(
                Map.of(
                        "nrouter_prompt_template_id", "tpl_123",
                        "nrouter_prompt_variables", Map.of("name", "Ada")),
                NRouter.promptExtraBody(selection));

        NRouter.PromptSelection pinned =
                NRouter.promptTemplate("  tpl_123  ", Map.of("name", "Ada"), "  ver_456  ");
        NRouter.PromptSelection merged = NRouter.withVariables(pinned, Map.of("lang", "es"));
        assertEquals(
                Map.of(
                        "nrouter_prompt_template_id", "tpl_123",
                        "nrouter_prompt_version_id", "ver_456",
                        "nrouter_prompt_variables", Map.of("name", "Ada", "lang", "es")),
                NRouter.promptExtraBody(merged));
        assertThrows(
                IllegalArgumentException.class,
                () -> NRouter.buildExtraBody(null, "ver_456", null, null, null));

        NRouterPrompts.PromptSelection helperSel =
                NRouterPrompts.promptTemplate("tpl_123", Map.of("name", "Ada"), "ver_456");
        Map<String, Object> extra = new java.util.LinkedHashMap<>();
        helperSel.withVariables(Map.of("lang", "es")).applyTo(extra);
        assertEquals("tpl_123", extra.get(NRouterPrompts.PROMPT_TEMPLATE_ID_FIELD));
        assertEquals("ver_456", extra.get(NRouterPrompts.PROMPT_VERSION_ID_FIELD));
    }

    @Test
    void promptWireFieldsNameTheVersionPin() {
        List<String> fields = List.of(
                "nrouter_prompt_template_id", "nrouter_prompt_version_id", "nrouter_prompt_variables");
        assertEquals(fields, NRouter.PROMPT_WIRE_FIELDS);
        assertEquals(fields, NRouterPrompts.PROMPT_WIRE_FIELDS);
    }

    @Test
    void blankVersionIsOmittedAndBlankTemplateDoesNotSatisfyAPin() {
        assertEquals(
                Map.of("nrouter_prompt_template_id", "tpl"),
                NRouter.buildExtraBody("tpl", "   ", null, null, null));
        assertThrows(
                IllegalArgumentException.class,
                () -> NRouter.buildExtraBody("   ", "ver", null, null, null));

        assertEquals("ver", NRouter.promptTemplate("tpl", null, " ver ").versionId());
        assertEquals(null, NRouter.promptTemplate("tpl", null, "   ").versionId());
        assertEquals(null, NRouter.promptTemplate("tpl", null).versionId());
        assertEquals(null, NRouter.promptVariables(Map.of("a", "1")).versionId());
    }

    @Test
    void promptHelperPinsClearsAndNeverSendsAVersionAlone() {
        NRouterPrompts.PromptSelection base = NRouterPrompts.promptTemplate("tpl", Map.of("a", "1"));
        assertEquals(null, base.getVersionId());

        NRouterPrompts.PromptSelection pinned = base.withVersion("  ver  ");
        assertEquals("ver", pinned.getVersionId());
        assertEquals("tpl", pinned.getTemplateId());
        assertEquals(Map.of("a", "1"), pinned.getVariables());
        assertEquals(null, base.getVersionId());
        assertEquals(null, pinned.withVersion("   ").getVersionId());
        assertEquals(null, pinned.withVersion(null).getVersionId());

        Map<String, Object> extra = new HashMap<>();
        new NRouterPrompts.PromptSelection(null, "ver", Map.of("a", "1")).applyTo(extra);
        assertEquals(Map.of("nrouter_prompt_variables", Map.of("a", "1")), extra);
    }

    @Test
    void guardrailIdsMapToNrouterGuardrailsAndCacheFalseIsMapped() {
        assertEquals(
                List.of("gr_1", "pii-redact"),
                NRouter.buildExtraBody(null, null, Arrays.asList("gr_1", "pii-redact"), null)
                        .get("nrouter_guardrails"));
        assertEquals(Collections.emptyMap(), NRouter.buildExtraBody(null, null, null, true));
        assertEquals(Map.of("nrouter_cache", false), NRouter.buildExtraBody(null, null, null, false));
    }

    @Test
    void buildExtraBodyRefusesMoreThanEightGuardrails() {
        assertThrows(
                IllegalArgumentException.class,
                () -> NRouter.buildExtraBody(
                        null, null, List.of("a", "b", "c", "d", "e", "f", "g", "h", "i"), null));
        assertDoesNotThrow(
                () -> NRouter.buildExtraBody(
                        null, null, List.of("a", "b", "c", "d", "e", "f", "g", "h"), null));
    }

    @Test
    void buildExtraBodyRefusesDuplicateGuardrails() {
        assertThrows(
                IllegalArgumentException.class,
                () -> NRouter.buildExtraBody(null, null, Arrays.asList("a", "a"), null));
    }

    @Test
    void buildExtraBodyRefusesBlankGuardrail() {
        assertThrows(
                IllegalArgumentException.class,
                () -> NRouter.buildExtraBody(null, null, Arrays.asList("a", "  "), null));
    }

    @Test
    void buildExtraBodyTrimsGuardrailNames() {
        assertEquals(
                List.of("a"),
                NRouter.buildExtraBody(null, null, Arrays.asList(" a "), null).get("nrouter_guardrails"));
    }

    @Test
    void extraBodyTenancyFieldsAreRefused() {
        assertThrows(IllegalArgumentException.class, () -> NRouter.vetExtra(Map.of("organization_id", "org")));
    }

    @Test
    void samplingPolicyMatchesClaudeRules() {
        assertEquals(
                Collections.emptyMap(),
                NRouter.buildSamplingParams(false, "anthropic/claude-sonnet", null, 0.7, 0.5));
        assertEquals(
                Map.of("top_p", 0.5),
                NRouter.buildSamplingParams(true, "anthropic/claude-sonnet", null, 0.7, 0.5));
        assertEquals(
                Map.of("temperature", 0.7, "top_p", 0.5),
                NRouter.buildSamplingParams(true, "openai/gpt-5", null, 0.7, 0.5));
        assertThrows(
                IllegalArgumentException.class,
                () -> NRouter.buildSamplingParams(true, "openai/gpt-5", null, 0.7, 2.0));
    }

    @Test
    void systemVariableConflictsAreReportedInGatewayOrder() {
        assertEquals(
                Arrays.asList("org_name", "model"),
                NRouter.systemVariableConflicts(Map.of("model", "fake", "org_name", "fake")));
        assertEquals(Collections.emptyList(), NRouter.systemVariableConflicts(null));
        assertEquals(Collections.emptyList(), NRouter.systemVariableConflicts(Collections.emptyMap()));
    }

    @Test
    void promptVariablesAndWithVariablesWorkAsExpected() {
        NRouter.PromptSelection vars = NRouter.promptVariables(Map.of("a", "1"));
        assertEquals(Map.of("nrouter_prompt_variables", Map.of("a", "1")), NRouter.promptExtraBody(vars));

        NRouter.PromptSelection merged = NRouter.withVariables(vars, Map.of("b", "2"));
        assertEquals(Map.of("a", "1", "b", "2"), merged.variables());

        assertThrows(IllegalArgumentException.class, () -> NRouter.promptTemplate(""));
        assertThrows(IllegalArgumentException.class, () -> NRouter.promptTemplate(null));
    }

    @Test
    void vetExtraRejectsProtoAndAllowsNull() {
        NRouter.vetExtra(null);
        NRouter.vetExtra(Collections.emptyMap());
        assertThrows(IllegalArgumentException.class, () -> NRouter.vetExtra(Map.of("__proto__", "pollute")));
    }

    @Test
    void samplingRejectsInvalidValues() {
        assertThrows(IllegalArgumentException.class, () -> NRouter.buildSamplingParams(true, "gpt-4", null, -0.5, 0.5));
        assertThrows(IllegalArgumentException.class, () -> NRouter.buildSamplingParams(true, "gpt-4", null, 0.7, -0.1));
        assertThrows(IllegalArgumentException.class, () -> NRouter.buildSamplingParams(true, "gpt-4", null, Double.NaN, 0.5));
    }

    @Test
    void isClaudeModelAndNormalizeAnthropicMessages() {
        assertTrue(NRouter.isClaudeModel("claude-sonnet-4-5", null));
        assertTrue(NRouter.isClaudeModel("sonnet-4-5", null));
        assertTrue(NRouter.isClaudeModel("haiku-3-5", null));
        assertTrue(NRouter.isClaudeModel("opus-4", null));
        assertTrue(NRouter.isClaudeModel("custom", "anthropic"));
        assertFalse(NRouter.isClaudeModel("gpt-4o", "openai"));

        Map<String, Object> input = new LinkedHashMap<>();
        input.put("model", "claude-sonnet-4-5");
        input.put("system", "Initial system");
        input.put("messages", List.of(
            Map.of("role", "system", "content", "Turn system"),
            Map.of("role", "user", "content", "Hello")
        ));
        input.put("max_completion_tokens", 1024);
        input.put("stop", "Human:");

        Map<String, Object> normalized = NRouterHttpClient.normalizeAnthropicMessages(input);
        assertEquals("Initial system\n\nTurn system", normalized.get("system"));
        assertEquals(1, ((List<?>) normalized.get("messages")).size());
        assertEquals(1024, normalized.get("max_tokens"));
        assertEquals(List.of("Human:"), normalized.get("stop_sequences"));
    }

    @Test
    void testUsesMessagesWire() {
        assertTrue(NRouter.usesMessagesWire("claude-3-5-sonnet-20241022"));
        assertTrue(NRouter.usesMessagesWire("anthropic/claude-3-haiku"));
        assertTrue(NRouter.usesMessagesWire("my-model", "anthropic"));
        assertFalse(NRouter.usesMessagesWire("gpt-4o"));
        assertFalse(NRouter.usesMessagesWire("meta-llama/llama-3"));
    }

    @Test
    void testRenderPrompt() {
        // 1. Whitespace tolerance & formatting
        String tpl = "Hello {{name}}! Age: {{  age  }}, active: {{ active }}.";
        Map<String, Object> vars = new HashMap<>();
        vars.put("name", "Alice");
        vars.put("age", 30);
        vars.put("active", true);
        String out = NRouterPrompts.renderPrompt(tpl, vars);
        assertEquals("Hello Alice! Age: 30, active: true.", out);

        // 2. Single pass non-recursive
        String tpl2 = "Value: {{a}}";
        String out2 = NRouterPrompts.renderPrompt(tpl2, Map.of("a", "{{b}}", "b", "final"));
        assertEquals("Value: {{b}}", out2);

        // 3. Metacharacter safety ($1, $&, escapes)
        String tpl3 = "Price: {{price}}, Path: {{path}}";
        String out3 = NRouterPrompts.renderPrompt(tpl3, Map.of("price", "$100", "path", "C:\\test\\1"));
        assertEquals("Price: $100, Path: C:\\test\\1", out3);

        // 4. Non-strict preserves missing tokens
        String tpl4 = "Greeting: {{hello}}, missing: {{world}}";
        String out4 = NRouterPrompts.renderPrompt(tpl4, Map.of("hello", "hi"));
        assertEquals("Greeting: hi, missing: {{world}}", out4);

        // 5. Strict throws error on missing tokens
        assertThrows(
            NRouterException.class,
            () -> NRouterPrompts.renderPrompt(tpl4, Map.of("hello", "hi"), new NRouterPrompts.RenderOptions(true))
        );

        // 6. System variables override
        String tpl5 = "Model: {{model}}, User: {{user}}";
        String out5 = NRouterPrompts.renderPrompt(
            tpl5,
            Map.of("model", "caller-model", "user", "alice"),
            new NRouterPrompts.RenderOptions(false, Map.of("model", "claude-3-7-sonnet"))
        );
        assertEquals("Model: claude-3-7-sonnet, User: alice", out5);
    }

    @Test
    void testSseEventInspectionPreservesIndentationAndSurfacesErrors() {
        NRouterHttpClient client = new NRouterHttpClient("sk-nrouter-test", "https://api.nrouter.ai/v1");
        HttpHeaders headers = HttpHeaders.of(Map.of("x-nr-request-id", List.of("req_sse_test")), (a, b) -> true);
        NRouterResponseMeta meta = NRouterResponseMeta.fromHeaders(headers);
        // Preserves code indentation and does not throw on normal data lines
        assertDoesNotThrow(() -> {
            client.inspectSseEvent(List.of("data:   def foo():", "data:       return 42"), 200, meta);
        });
        // Surfaces in-band error even if non-JSON text
        assertThrows(NRouterException.class, () -> {
            client.inspectSseEvent(List.of("event: error", "data: guardrail blocked response"), 200, meta);
        });
    }

    // covers: spec errors.guardrail_misconfigured — a stream error frame naming the
    // code only in `type` keeps it and types as a non-retryable request error.
    @Test
    void sseErrorFrameWithTypeOnlyGuardrailMisconfiguredIsARequestError() {
        NRouterHttpClient client = new NRouterHttpClient("sk-nrouter-test", "https://api.nrouter.ai/v1");
        HttpHeaders headers = HttpHeaders.of(Map.of("x-nr-request-id", List.of("req_sse_misconfigured")), (a, b) -> true);
        NRouterResponseMeta meta = NRouterResponseMeta.fromHeaders(headers);
        NRouterException error = assertThrows(NRouterException.class, () -> client.inspectSseEvent(
                List.of(
                        "event: error",
                        "data: {\"error\":{\"type\":\"guardrail_misconfigured\",\"message\":\"guardrail rule 7f9c2a1e-0000-4000-8000-000000000001 is misconfigured; fix it in the dashboard\"}}"),
                200,
                meta));
        assertEquals("guardrail_misconfigured", error.code());
        assertEquals(NRouterException.Kind.REQUEST, error.kind());
        assertFalse(error.isRetryable());
    }

    @Test
    void responseCacheBypassAndTypedFeatureOptions() {
        HttpHeaders hitHeaders = HttpHeaders.of(
                Map.of("x-nr-response-cache", List.of("hit"), "x-nr-response-cache-age", List.of("19")),
                (a, b) -> true);
        NRouterResponseMeta hitMeta = NRouterResponseMeta.fromHeaders(hitHeaders);
        assertTrue(hitMeta.isCacheHit());
        assertFalse(hitMeta.isCacheMiss());
        assertFalse(hitMeta.isCacheBypass());
        assertEquals(19L, hitMeta.cacheAgeSeconds());

        HttpHeaders bypassHeaders = HttpHeaders.of(
                Map.of("x-nr-response-cache", List.of("bypass")),
                (a, b) -> true);
        NRouterResponseMeta bypassMeta = NRouterResponseMeta.fromHeaders(bypassHeaders);
        assertEquals("bypass", bypassMeta.responseCache());
        assertTrue(bypassMeta.isCacheBypass());
        assertFalse(bypassMeta.isCacheHit());
        assertFalse(bypassMeta.isCacheMiss());
        assertNull(bypassMeta.responseCacheAge());
        assertEquals(0L, bypassMeta.cacheAgeSeconds());

        Map<String, Object> extra = NRouter.buildExtraBody(NRouter.FeatureOptions.builder()
                .promptTemplateId("tpl-1")
                .promptVersionId("ver-1")
                .promptVariables(Map.of("user", "alice"))
                .webSearch(true)
                .cache(false)
                .fallbacks(List.of("openai/gpt-5.4-nano", "anthropic/claude-haiku-4-5"))
                .optimize("cost")
                .costBand("low")
                .guardrails(List.of("pii-block"))
                .host("azure")
                .build());
        assertEquals("tpl-1", extra.get("nrouter_prompt_template_id"));
        assertEquals("ver-1", extra.get("nrouter_prompt_version_id"));
        assertEquals(Map.of("user", "alice"), extra.get("nrouter_prompt_variables"));
        assertEquals(Boolean.TRUE, extra.get("nrouter_web_search"));
        assertEquals(Boolean.FALSE, extra.get("nrouter_cache"));
        assertEquals(List.of("openai/gpt-5.4-nano", "anthropic/claude-haiku-4-5"), extra.get("nrouter_fallbacks"));
        assertEquals("cost", extra.get("nrouter_optimize"));
        assertEquals("low", extra.get("nrouter_cost_band"));
        assertEquals(List.of("pii-block"), extra.get("nrouter_guardrails"));
        assertEquals("azure", extra.get("nrouter_host"));

        // Default cache=true omits nrouter_cache
        assertFalse(NRouter.buildExtraBody(NRouter.FeatureOptions.builder().cache(true).build())
                .containsKey("nrouter_cache"));

        // Invalid enum / ceiling / pairing refusals
        assertThrows(IllegalArgumentException.class, () -> NRouter.buildExtraBody(
                NRouter.FeatureOptions.builder().optimize("turbo").build()));
        assertThrows(IllegalArgumentException.class, () -> NRouter.buildExtraBody(
                NRouter.FeatureOptions.builder().costBand("ultra").build()));
        assertThrows(IllegalArgumentException.class, () -> NRouter.buildExtraBody(
                NRouter.FeatureOptions.builder().fallbacks(List.of("m1", "m2", "m3", "m4", "m5")).build()));
        assertThrows(IllegalArgumentException.class, () -> NRouter.buildExtraBody(
                NRouter.FeatureOptions.builder().promptVersionId("ver-only").build()));
    }

    @Test
    void guardrailStatusClosedSevenTokensAndErrorClassification() {
        assertEquals(
                List.of("none", "monitor", "redacted", "pass", "partial", "blocked", "unavailable"),
                NRouterResponseMeta.GuardrailStatus.VALUES);
        for (String token : NRouterResponseMeta.GuardrailStatus.VALUES) {
            HttpHeaders headers = HttpHeaders.of(Map.of("x-nr-guardrails", List.of(token)), (a, b) -> true);
            assertEquals(token, NRouterResponseMeta.fromHeaders(headers).guardrails());
        }
        HttpHeaders empty = HttpHeaders.of(Map.of(), (a, b) -> true);
        assertNull(NRouterResponseMeta.fromHeaders(empty).guardrails());

        NRouterResponseMeta emptyMeta = NRouterResponseMeta.fromHeaders(empty);
        NRouterException notFound = NRouterException.gateway(
                "guardrail \"unknown\" is not owned by this organization",
                "guardrail_not_found",
                400,
                emptyMeta);
        assertEquals(NRouterException.Kind.REQUEST, notFound.kind());
        assertEquals("guardrail_not_found", notFound.code());
        assertFalse(notFound.isRetryable());

        NRouterException misconfigured = NRouterException.gateway(
                "guardrail rule is misconfigured",
                "guardrail_misconfigured",
                422,
                emptyMeta);
        assertEquals(NRouterException.Kind.REQUEST, misconfigured.kind());
        assertFalse(misconfigured.isRetryable());

        HttpHeaders blockedHeaders = HttpHeaders.of(
                Map.of("x-nr-guardrails", List.of(NRouterResponseMeta.GuardrailStatus.BLOCKED)), (a, b) -> true);
        NRouterException blocked = NRouterException.gateway(
                "request blocked by a guardrail",
                "guardrail_blocked",
                400,
                NRouterResponseMeta.fromHeaders(blockedHeaders));
        assertEquals(NRouterException.Kind.GUARDRAIL_BLOCKED, blocked.kind());
        assertEquals("blocked", blocked.meta().guardrails());
        assertFalse(blocked.isRetryable());

        HttpHeaders unavailableHeaders = HttpHeaders.of(
                Map.of("x-nr-guardrails", List.of(NRouterResponseMeta.GuardrailStatus.UNAVAILABLE)), (a, b) -> true);
        NRouterException unavailable = NRouterException.gateway(
                "guardrail check temporarily unavailable",
                "service_unavailable",
                503,
                NRouterResponseMeta.fromHeaders(unavailableHeaders));
        assertEquals(NRouterException.Kind.SERVICE, unavailable.kind());
        assertEquals("service_unavailable", unavailable.code());
        assertEquals("unavailable", unavailable.meta().guardrails());
        assertTrue(unavailable.isRetryable());
    }

    @Test
    void compressionStatusClosedFourTokens() {
        assertEquals(
                List.of("applied", "not_requested", "off", "skipped"),
                NRouterResponseMeta.CompressionStatus.VALUES);
        for (String token : NRouterResponseMeta.CompressionStatus.VALUES) {
            HttpHeaders headers = HttpHeaders.of(Map.of("x-nr-compression", List.of(token)), (a, b) -> true);
            NRouterResponseMeta meta = NRouterResponseMeta.fromHeaders(headers);
            assertEquals(token, meta.compression());
            assertEquals(token, NRouterResponseMeta.CompressionStatus.parse(meta.compression()));
            assertEquals(token, meta.compressionStatus());
        }
        HttpHeaders wrongCase = HttpHeaders.of(Map.of("x-nr-compression", List.of("Applied")), (a, b) -> true);
        assertNull(NRouterResponseMeta.fromHeaders(wrongCase).compressionStatus());
        assertNull(NRouterResponseMeta.CompressionStatus.parse("Applied"));
        assertNull(NRouterResponseMeta.CompressionStatus.parse("unknown"));
        assertNull(NRouterResponseMeta.CompressionStatus.parse(null));
        HttpHeaders empty = HttpHeaders.of(Map.of(), (a, b) -> true);
        assertNull(NRouterResponseMeta.fromHeaders(empty).compression());
    }

    @Test
    void q22OwedToSpecErrorCodesNonRetryableAndTypeClassification() {
        HttpHeaders empty = HttpHeaders.of(Map.of(), (a, b) -> true);
        NRouterResponseMeta meta = NRouterResponseMeta.fromHeaders(empty);

        // 12 OWED_TO_SPEC codes -> exact kind and retryability
        Map<String, NRouterException.Kind> expectedKinds = new LinkedHashMap<>();
        expectedKinds.put("body_too_large", NRouterException.Kind.OTHER);
        expectedKinds.put("company_sign_in_required", NRouterException.Kind.AUTHENTICATION);
        expectedKinds.put("context_ceiling_missing", NRouterException.Kind.REQUEST);
        expectedKinds.put("key_blocked", NRouterException.Kind.AUTHENTICATION);
        expectedKinds.put("key_model_not_allowed", NRouterException.Kind.OTHER);
        expectedKinds.put("max_output_tokens_too_small", NRouterException.Kind.REQUEST);
        expectedKinds.put("not_found", NRouterException.Kind.OTHER);
        expectedKinds.put("org_web_search_disabled", NRouterException.Kind.OTHER);
        expectedKinds.put("payload_too_large", NRouterException.Kind.REQUEST);
        expectedKinds.put("platform_maintenance", NRouterException.Kind.SERVICE);
        expectedKinds.put("timeout", NRouterException.Kind.OTHER);
        expectedKinds.put("upstream_error", NRouterException.Kind.SERVICE);

        Map<String, Integer> statuses = Map.ofEntries(
                Map.entry("body_too_large", 502),
                Map.entry("company_sign_in_required", 401),
                Map.entry("context_ceiling_missing", 400),
                Map.entry("key_blocked", 401),
                Map.entry("key_model_not_allowed", 403),
                Map.entry("max_output_tokens_too_small", 400),
                Map.entry("not_found", 404),
                Map.entry("org_web_search_disabled", 403),
                Map.entry("payload_too_large", 413),
                Map.entry("platform_maintenance", 503),
                Map.entry("timeout", 504),
                Map.entry("upstream_error", 502));

        for (Map.Entry<String, NRouterException.Kind> entry : expectedKinds.entrySet()) {
            String code = entry.getKey();
            NRouterException ex = NRouterException.gateway("refused", code, statuses.get(code), meta);
            assertEquals(entry.getValue(), ex.kind(), code);
        }

        // 408, 504, timeout, waf_body_read_timeout, and body_too_large are NEVER retryable
        assertFalse(NRouterException.gateway("timeout", "timeout", 504, meta).isRetryable());
        assertFalse(NRouterException.gateway("codeless 504", null, 504, meta).isRetryable());
        assertFalse(NRouterException.gateway("upload timeout", "waf_body_read_timeout", 408, meta).isRetryable());
        assertFalse(NRouterException.gateway("codeless 408", null, 408, meta).isRetryable());
        assertFalse(NRouterException.gateway("too big", "body_too_large", 502, meta).isRetryable());
        assertTrue(NRouterException.gateway("maint", "platform_maintenance", 503, meta).isRetryable());

        // Type-based classification when code is absent (code -> type -> status)
        NRouterException byTypeGuardrail = NRouterException.gateway(
                "content withheld", null, null, "guardrail_blocked", 200, meta, null);
        assertEquals(NRouterException.Kind.GUARDRAIL_BLOCKED, byTypeGuardrail.kind());
        NRouterException byTypeService = NRouterException.gateway(
                "dependency down", null, null, "service_unavailable", 503, meta, null);
        assertEquals(NRouterException.Kind.SERVICE, byTypeService.kind());

        // Local configuration error uses HTTP status 0
        NRouterException cfg = NRouterException.configuration("missing key");
        assertEquals(0, cfg.status());
        assertFalse(cfg.isRetryable());
    }

    @Test
    void q22CostSafetyTagsRetryAfterAndRedaction() {
        // Rule #28 cost parsing safety: reject NaN, Infinity, negative, and underflow 1e-999
        for (String bad : List.of("NaN", "Infinity", "-Infinity", "-0.01", "1e-999", "0.0001e-999", "abc")) {
            HttpHeaders h = HttpHeaders.of(
                    Map.of("x-nr-request-cost", List.of(bad), "x-nr-cost-status", List.of("exact")),
                    (a, b) -> true);
            NRouterResponseMeta m = NRouterResponseMeta.fromHeaders(h);
            assertNull(m.cost(), "must reject " + bad);
            assertFalse(m.isPriced(), "must not mark priced for " + bad);
        }
        HttpHeaders good = HttpHeaders.of(
                Map.of("x-nr-request-cost", List.of("0.00125"), "x-nr-cost-status", List.of("exact")),
                (a, b) -> true);
        NRouterResponseMeta goodMeta = NRouterResponseMeta.fromHeaders(good);
        assertEquals(0.00125, goodMeta.cost());
        assertTrue(goodMeta.isPriced());

        // nrouter_tags builder & validation
        assertTrue(NRouter.EXTRA_BODY_FIELDS.contains("nrouter_tags"));
        Map<String, Object> extra = NRouter.buildExtraBody(
                NRouter.FeatureOptions.builder().tags(Map.of("env", "prod", "team", "core")).build());
        assertEquals(Map.of("env", "prod", "team", "core"), extra.get("nrouter_tags"));
        Map<String, String> tooMany = new LinkedHashMap<>();
        for (int i = 0; i < 17; i++) tooMany.put("k" + i, "v");
        assertThrows(IllegalArgumentException.class, () -> NRouter.buildExtraBody(
                NRouter.FeatureOptions.builder().tags(tooMany).build()));

        // Retry-After: ceil rounding + RFC 850 + asctime
        java.time.Instant now = java.time.Instant.parse("2030-01-01T00:00:00.200Z");
        assertEquals(2L, NRouterException.parseRetryAfter("Tue, 01 Jan 2030 00:00:02 GMT", now));
        assertEquals(5L, NRouterException.parseRetryAfter("Tuesday, 01-Jan-30 00:00:05 GMT", now));
        assertEquals(5L, NRouterException.parseRetryAfter("Tue Jan  1 00:00:05 2030", now));
        assertNull(NRouterException.parseRetryAfter("Tue Feb 31 00:00:05 2030", now));

        // Redaction without trailing \b catches keys ending in _ or -
        assertEquals("token sk-***!", NRouterException.redactKeys("token sk-abcdef123_!"));
        assertEquals("token sk-***", NRouterException.redactKeys("token sk-abcdef123-"));
    }
}

