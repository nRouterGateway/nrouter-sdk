package ai.nrouter.sdk

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.toList
import kotlinx.coroutines.runBlocking
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.json.JSONObject
import kotlin.test.AfterTest
import kotlin.test.BeforeTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertSame
import kotlin.test.assertTrue

/**
 * The gateway contract this SDK must keep, asserted against the values in
 * `spec/nrouter-sdk-spec.json`.
 */
class ContractTest {
    private lateinit var server: MockWebServer

    @BeforeTest fun start() { server = MockWebServer().also { it.start() } }
    @AfterTest fun stop() { server.shutdown() }

    private fun clientFor(server: MockWebServer) =
        NRouter(apiKey = "sk-nrouter-test", baseURL = server.url("/v1").toString())

    @Test
    fun `constants match the spec`() {
        assertEquals("https://api.nrouter.ai/v1", NRouter.DEFAULT_BASE_URL)
        assertEquals("NROUTER_API_KEY", NRouter.ENV_KEY)
        assertEquals("sk-nrouter-", NRouter.KEY_PREFIX)
    }

    @Test
    fun `usesMessagesWire routes correctly`() {
        assertTrue(NRouter.usesMessagesWire("claude-3-5-sonnet-20241022"))
        assertTrue(NRouter.usesMessagesWire("anthropic/claude-3-haiku"))
        assertTrue(NRouter.usesMessagesWire("my-model", "anthropic"))
        assertTrue(NRouter.usesMessagesWire("haiku-3"))
        assertTrue(NRouter.usesMessagesWire("sonnet-3.7"))
        assertTrue(NRouter.usesMessagesWire("opus-4"))
        assertFalse(NRouter.usesMessagesWire("gpt-4o"))
        assertFalse(NRouter.usesMessagesWire("meta-llama/llama-3"))
    }

    @Test
    fun `isClaudeModel recognizes aliases`() {
        assertTrue(isClaudeModel("claude-3-5-sonnet"))
        assertTrue(isClaudeModel("anthropic.claude-v2"))
        assertTrue(isClaudeModel("haiku-20240307"))
        assertTrue(isClaudeModel("sonnet-3.7"))
        assertTrue(isClaudeModel("opus-4"))
        assertTrue(isClaudeModel("custom", "anthropic"))
        assertFalse(isClaudeModel("gpt-4o"))
    }

    @Test
    fun `normalizeAnthropicMessages normalizes payload`() {
        val input = JSONObject()
            .put("model", "claude-3-5-sonnet")
            .put("system", "Base prompt.")
            .put("max_completion_tokens", 1000)
            .put("stop", "STOP_HERE")
            .put(
                "messages",
                listOf(
                    mapOf("role" to "system", "content" to "Extra system instructions."),
                    mapOf("role" to "user", "content" to "Hello Claude"),
                ),
            )

        val normalized = NRouter.normalizeAnthropicMessages(input)

        assertEquals("Base prompt.\n\nExtra system instructions.", normalized.getString("system"))
        assertEquals(1000, normalized.getInt("max_tokens"))
        assertFalse(normalized.has("max_completion_tokens"))
        assertEquals("STOP_HERE", normalized.getJSONArray("stop_sequences").getString(0))
        assertFalse(normalized.has("stop"))

        val messages = normalized.getJSONArray("messages")
        assertEquals(1, messages.length())
        assertEquals("user", messages.getJSONObject(0).getString("role"))
        assertEquals("Hello Claude", messages.getJSONObject(0).getString("content"))
    }

    @Test
    fun `every spec header is read`() {
        val expected = listOf(
            "x-nr-request-id", "x-nr-latency-ms", "x-nr-trace-id",
            "x-nr-request-cost", "x-nr-cost-status", "x-nr-model", "x-nr-host",
            "x-nr-input-tokens", "x-nr-output-tokens", "x-nr-total-tokens",
            "x-nr-cache-read-tokens", "x-nr-cache-write-tokens", "x-nr-limit-source",
            "x-nr-auth-reason", "x-nr-response-cache", "x-nr-response-cache-age",
            "x-nr-budget-warning", "x-nr-guardrails", "x-nr-funding-source", "x-nr-byok-fallback", "x-nr-pot-fallback",
            "x-nr-allowance-reset", "x-nr-compression", "x-nr-routing", "x-nr-attempts", "x-nr-intent",
            "x-nr-model-deprecated", "x-nr-deprecation-notice",
        )
        assertEquals(expected.size, NRouterResponseMeta.HEADER_NAMES.size)
        expected.forEach {
            assertTrue(it in NRouterResponseMeta.HEADER_NAMES, "$it is not read by this SDK")
        }
    }

    @Test
    fun `latency and trace reach the metadata`() {
        // Both are advertised in HEADER_NAMES, so both owe a real parse site.
        val headers = mapOf(
            "x-nr-latency-ms" to "318",
            "x-nr-trace-id" to "4bf92f3577b34da6a3ce929d0e0e4736",
        )
        val meta = NRouterResponseMeta.fromLookup { headers[it] }
        assertEquals(318L, meta.latencyMs)
        assertEquals("4bf92f3577b34da6a3ce929d0e0e4736", meta.traceId)

        val byokMeta = NRouterResponseMeta.fromLookup {
            when (it) {
                "x-nr-funding-source" -> "credits"
                "x-nr-byok-fallback" -> "plan_inactive"
                else -> null
            }
        }
        assertEquals("credits", byokMeta.fundingSource)
        assertEquals("plan_inactive", byokMeta.byokFallback)

        val promoMeta = NRouterResponseMeta.fromLookup {
            if (it == "x-nr-funding-source") "promo" else null
        }
        assertEquals("promo", promoMeta.fundingSource)
        assertNull(promoMeta.potFallback)

        val hackMeta = NRouterResponseMeta.fromLookup {
            if (it == "x-nr-funding-source") "hack" else null
        }
        assertEquals("hack", hackMeta.fundingSource)
        assertNull(hackMeta.potFallback)

        val potFbMeta = NRouterResponseMeta.fromLookup {
            when (it) {
                "x-nr-funding-source" -> "credits"
                "x-nr-pot-fallback" -> "window_day"
                "x-nr-limit-source" -> "pot_window"
                else -> null
            }
        }
        assertEquals("credits", potFbMeta.fundingSource)
        assertEquals("window_day", potFbMeta.potFallback)
        assertEquals("pot_window", potFbMeta.limitSource)

        // Whole milliseconds only: a fractional or garbage value is a mangled
        // header, not a latency a caller should chart.
        listOf("4.5", "not-a-number", "").forEach { hostile ->
            val mangled = NRouterResponseMeta.fromLookup { name ->
                if (name == "x-nr-latency-ms") hostile else null
            }
            assertNull(mangled.latencyMs, "x-nr-latency-ms: '$hostile'")
        }
    }

    @Test
    fun `guardrail_misconfigured 422 is a non retryable request error`() {
        val msg = "guardrail rule 7f9c2a1e-0000-4000-8000-000000000001 is misconfigured; fix it in the dashboard"
        val error = NRouterError.fromCode(NRouterErrorBody(msg, code = "guardrail_misconfigured", status = 422))
        assertTrue(error is NRouterError.Request)
        assertEquals("guardrail_misconfigured", error.body?.code)
        assertEquals(422, error.body?.status)
        assertFalse(error.isRetryable)
    }

    @Test
    fun `codeless 422 is a request error`() {
        val error = NRouterError.fromCode(NRouterErrorBody("x", status = 422))
        assertTrue(error is NRouterError.Request)
        assertFalse(error.isRetryable)
    }

    @Test
    fun `each gateway code maps to its type`() {
        val expected = mapOf(
            "invalid_request" to NRouterError.Request::class,
            // nrouter/auto refusals: fix the body, never retry.
            "cost_band_unsatisfiable" to NRouterError.Request::class,
            "fallback_not_allowed" to NRouterError.Request::class,
            "image_input_unsupported" to NRouterError.Request::class,
            "guardrail_blocked" to NRouterError.GuardrailBlocked::class,
            "invalid_api_key" to NRouterError.Authentication::class,
            "insufficient_credits" to NRouterError.Credit::class,
            "model_not_found" to NRouterError.NotFound::class,
            "rate_limit_exceeded" to NRouterError.RateLimit::class,
            "repeated_failed_request" to NRouterError.RateLimit::class,
            "tpm_limit_exceeded" to NRouterError.RateLimit::class,
            "credit_check_failed" to NRouterError.Service::class,
            "service_unavailable" to NRouterError.Service::class,
            "rate_limit_unavailable" to NRouterError.Service::class,
            "model_unavailable_in_region" to NRouterError.RegionUnavailable::class,
            "model_unavailable_for_organization" to NRouterError.RegionUnavailable::class,
            "organization_details_required" to NRouterError.RegionUnavailable::class,
            "nrouter_unavailable_in_region" to NRouterError.RegionUnavailable::class,
            "model_denied_by_org" to NRouterError.Other::class,
            "model_denied_by_team" to NRouterError.Other::class,
            "model_denied_by_key" to NRouterError.Other::class,
            // Key default host in only mode: 403, same class as the deny codes.
            "model_not_on_key_host" to NRouterError.Other::class,
            "host_not_allowed_for_key" to NRouterError.Other::class,
            "byok_plan_required" to NRouterError.Credit::class,
            "card_required" to NRouterError.Credit::class,
            "insufficient_promo_credit" to NRouterError.Credit::class,
            "insufficient_hack_credit" to NRouterError.Credit::class,
            "pot_spend_limit_exceeded" to NRouterError.RateLimit::class,
            "pot_route_feature_unsupported" to NRouterError.Request::class,
            "budget_exceeded" to NRouterError.BudgetExceeded::class,
            "byok_fair_use_exceeded" to NRouterError.RateLimit::class,
            "byok_credential_rejected" to NRouterError.Authentication::class,
            "byok_credential_unavailable" to NRouterError.Other::class,
            "waf_method_not_allowed" to NRouterError.Request::class,
            "waf_uri_too_long" to NRouterError.Request::class,
            "waf_malformed_path" to NRouterError.Request::class,
            "waf_malformed_headers" to NRouterError.Request::class,
            "waf_ambiguous_length" to NRouterError.Request::class,
            "waf_headers_too_large" to NRouterError.Request::class,
            "waf_unsupported_media_type" to NRouterError.Request::class,
            "waf_body_too_large" to NRouterError.Request::class,
            "waf_body_too_complex" to NRouterError.Request::class,
            "waf_body_read_timeout" to NRouterError.Request::class,
        )
        expected.forEach { (code, type) ->
            val error = NRouterError.fromCode(NRouterErrorBody("boom", code = code))
            assertEquals(type, error::class, "code $code mapped to ${error::class.simpleName}")
        }
    }

    @Test
    fun `a 402 card_required is a credit error`() {
        val error = NRouterError.fromCode(
            NRouterErrorBody(
                "add a card to this organization's billing to use the API",
                code = "card_required",
                status = 402,
            ),
        )
        assertEquals(NRouterError.Credit::class, error::class)
        assertEquals("card_required", error.body?.code)
        assertEquals(402, error.body?.status)
    }

    @Test
    fun `pot refusals preserve code, status, and x-nr-limit-source pot_window`() = runBlocking {
        for (code in listOf("insufficient_promo_credit", "insufficient_hack_credit")) {
            val err = NRouterError.fromCode(NRouterErrorBody("pot refused", code = code, status = 402))
            assertEquals(NRouterError.Credit::class, err::class, code)
            assertEquals(code, err.body?.code)
            assertEquals(402, err.body?.status)
            assertFalse(err.isRetryable, code)
        }

        server.enqueue(
            MockResponse()
                .setResponseCode(429)
                .setHeader("content-type", "application/json")
                .setHeader("x-nr-request-id", "req-pot-win-kt")
                .setHeader("x-nr-limit-source", "pot_window")
                .setHeader("retry-after", "60")
                .setBody("""{"error":{"message":"Daily promotional credit spend limit reached","code":"pot_spend_limit_exceeded"}}"""),
        )
        val potLimit = assertFailsWith<NRouterError.RateLimit> {
            clientFor(server).chatCompletions(JSONObject())
        }
        assertEquals("pot_spend_limit_exceeded", potLimit.body?.code)
        assertEquals(429, potLimit.body?.status)
        assertEquals("pot_window", potLimit.body?.limitSource)
        assertEquals("req-pot-win-kt", potLimit.body?.requestId)
        assertTrue(potLimit.isRetryable)
    }

    @Test
    fun `a codeless 402 separates a budget ceiling from a shortfall`() {
        // Two of the three 402s are budget ceilings, whose fix is the OPPOSITE
        // of a shortfall's. Telling a customer whose budget is exhausted to top
        // up is a wrong answer delivered confidently.
        val budget = NRouterError.fromCode(
            NRouterErrorBody("budget exceeded: spend 5.00 of max_budget 5.00", status = 402),
        )
        assertTrue(budget is NRouterError.BudgetExceeded, "got ${budget::class.simpleName}")

        val shortfall = NRouterError.fromCode(
            NRouterErrorBody("insufficient credits: 0.01 available", status = 402),
        )
        assertTrue(shortfall is NRouterError.Credit, "got ${shortfall::class.simpleName}")

        val codedBudget = NRouterError.fromCode(
            NRouterErrorBody(
                message = "Key budget exceeded",
                code = "budget_exceeded",
                type = "budget_exceeded",
                status = 402,
                limitSource = "budget",
                requestId = "req-budget-402",
            ),
        )
        assertTrue(codedBudget is NRouterError.BudgetExceeded, "got ${codedBudget::class.simpleName}")
        assertEquals("budget_exceeded", codedBudget.body?.code)
        assertEquals("budget", codedBudget.limitSource)
        assertFalse(codedBudget.isRetryable)
    }

    @Test
    fun `a codeless 404 is only model_not_found when it names a model`() {
        val model = NRouterError.fromCode(NRouterErrorBody("model 'x' not found", status = 404))
        assertTrue(model is NRouterError.NotFound)

        // A missing video job or MCP server is also a 404.
        val other = NRouterError.fromCode(NRouterErrorBody("unknown video job", status = 404))
        assertTrue(other is NRouterError.Other, "got ${other::class.simpleName}")
    }

    @Test
    fun `an unknown code is never reclassified`() {
        val error = NRouterError.fromCode(NRouterErrorBody("boom", code = "some_future_code"))
        assertTrue(error is NRouterError.Other)
    }

    @Test
    fun `only transient failures are retryable`() {
        listOf("rate_limit_exceeded", "service_unavailable", "credit_check_failed", "rate_limit_unavailable").forEach {
            assertTrue(NRouterError.fromCode(NRouterErrorBody("x", code = it)).isRetryable, it)
        }
        listOf(
            "invalid_request", "guardrail_blocked", "invalid_api_key",
            "insufficient_credits", "model_not_found",
        ).forEach {
            assertFalse(
                NRouterError.fromCode(NRouterErrorBody("x", code = it)).isRetryable,
                "$it must not be advertised as retryable",
            )
        }
        assertTrue(NRouterError.Transport("dns").isRetryable)
        // A local configuration failure is PERMANENT. Marking it retryable
        // makes a caller's retry loop spin forever without ever sending.
        assertFalse(NRouterError.Configuration("no key").isRetryable)
    }

    @Test
    fun `an unpriced response reports no cost rather than zero`() {
        val meta = NRouterResponseMeta.fromLookup {
            when (it) {
                "x-nr-cost-status" -> "unpriced"
                "x-nr-request-id" -> "req_1"
                else -> null
            }
        }
        assertNull(meta.cost, "unpriced must not become a number")
        assertFalse(meta.isPriced)
        assertEquals("req_1", meta.requestId)
    }

    @Test
    fun `a key without the prefix is refused before any request`() {
        assertFailsWith<NRouterError.Configuration> { NRouter.resolveApiKey("sk-openai-nope") }
        assertEquals("sk-nrouter-abc", NRouter.resolveApiKey("sk-nrouter-abc"))
        assertFailsWith<NRouterError.Configuration> { NRouter(apiKey = "bad-key") }
    }

    @Test
    fun `a live call carries the key and returns the gateway metadata`() = runBlocking {
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("content-type", "application/json")
                .setHeader("x-nr-request-id", "req_42")
                .setHeader("x-nr-request-cost", "0.00042")
                .setHeader("x-nr-cost-status", "exact")
                .setHeader("x-nr-input-tokens", "11")
                .setHeader("x-nr-response-cache", "hit")
                .setBody("""{"choices":[{"message":{"content":"hi"}}]}"""),
        )

        val result = clientFor(server).chatCompletions(
            JSONObject().put("model", "claude-sonnet-4-5"),
        )

        val sent = server.takeRequest()
        assertEquals("Bearer sk-nrouter-test", sent.getHeader("Authorization"))
        assertEquals("/v1/chat/completions", sent.path)
        assertEquals("req_42", result.meta.requestId)
        assertEquals(0.00042, result.meta.cost)
        assertEquals(11L, result.meta.inputTokens)
        assertEquals("hit", result.meta.responseCache)
        assertTrue(result.meta.isPriced)
    }

    @Test
    fun `a gateway error becomes its typed exception with metadata attached`() = runBlocking {
        server.enqueue(
            MockResponse()
                .setResponseCode(429)
                .setHeader("content-type", "application/json")
                .setHeader("x-nr-request-id", "req_9")
                .setHeader("x-nr-limit-source", "tpm")
                .setBody("""{"error":{"message":"slow down","code":"tpm_limit_exceeded"}}"""),
        )

        val error = assertFailsWith<NRouterError.RateLimit> {
            clientFor(server).chatCompletions(JSONObject())
        }
        assertEquals("tpm_limit_exceeded", error.body?.code)
        assertEquals("tpm", error.body?.limitSource)
        assertEquals("req_9", error.body?.requestId)
        assertTrue(error.isRetryable)
    }

    @Test
    fun `a codeless 400 is split on the message`() {
        // The gateway's MAIN error path emits {"error":{"type","message"}} with
        // no code, so this is the ordinary shape. Calling every codeless 400 a
        // request error makes GuardrailBlocked unreachable.
        val guardrail = NRouterError.fromCode(
            NRouterErrorBody("blocked by guardrail 'pii'", status = 400),
        )
        assertTrue(guardrail is NRouterError.GuardrailBlocked, "got ${guardrail::class.simpleName}")

        val malformed = NRouterError.fromCode(
            NRouterErrorBody("invalid request: messages must be an array", status = 400),
        )
        assertTrue(malformed is NRouterError.Request, "got ${malformed::class.simpleName}")
    }

    @Test
    fun `a real codeless guardrail 400 from the gateway raises GuardrailBlocked`() = runBlocking {
        // Byte-for-byte the gateway's envelope: type + message, no code.
        server.enqueue(
            MockResponse()
                .setResponseCode(400)
                .setHeader("content-type", "application/json")
                .setBody(
                    """{"error":{"type":"gateway_error","message":"blocked by guardrail 'pii'"}}""",
                ),
        )
        assertFailsWith<NRouterError.GuardrailBlocked> {
            clientFor(server).chatCompletions(JSONObject())
        }
        Unit
    }

    @Test
    fun `a non-JSON 2xx refuses instead of reporting an empty success`() = runBlocking {
        // /v1/audio/speech returns audio. Parsed as JSON it becomes {} — the
        // caller is billed and receives nothing, while the call reports 200.
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("content-type", "audio/mpeg")
                .setHeader("x-nr-request-cost", "0.004")
                .setBody("ID3\u0000\u0000binary-audio"),
        )
        val error = assertFailsWith<NRouterError.Transport> {
            clientFor(server).post("/audio/speech", JSONObject())
        }
        assertTrue(error.message.orEmpty().contains("bytes()"), error.message.orEmpty())
    }

    @Test
    fun `bytes returns the raw body a non-JSON endpoint sent`() = runBlocking {
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("content-type", "audio/mpeg")
                .setHeader("x-nr-request-cost", "0.004")
                .setBody("binary-audio"),
        )
        val raw = clientFor(server).bytes("/audio/speech", JSONObject())
        assertEquals("binary-audio", String(raw.bytes))
        assertEquals(0.004, raw.meta.cost)
    }

    @Test
    fun `messages stream yields native Anthropic deltas and forces stream true`() = runBlocking {
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("content-type", "text/event-stream")
                .setHeader("x-nr-request-id", "req_stream")
                .setBody(
                    "event: content_block_delta\n" +
                        "data: {\"type\":\"content_block_delta\",\"delta\":{\"type\":\"text_delta\",\"text\":\"Claude\"}}\n\n" +
                        "event: message_stop\n" +
                        "data: {\"type\":\"message_stop\"}\n\n",
                ),
        )

        val original = JSONObject().put("model", "claude")
        val chunks = clientFor(server).messagesStream(original).toList()
        assertEquals(1, chunks.size)
        assertEquals("Claude", chunks.single().delta)
        assertEquals("req_stream", chunks.single().meta.requestId)
        assertFalse(original.has("stream"), "the helper must not mutate the caller's body")
        assertTrue(JSONObject(server.takeRequest().body.readUtf8()).getBoolean("stream"))
    }

    @Test
    fun `nested Kotlin collections are encoded as JSON arrays and objects`() = runBlocking {
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("content-type", "application/json")
                .setBody("{}"),
        )
        clientFor(server).messages(
            JSONObject()
                .put("model", "claude")
                .put(
                    "messages",
                    listOf(mapOf("role" to "user", "content" to "hello")),
                ),
        )

        val sent = JSONObject(server.takeRequest().body.readUtf8())
        val message = sent.getJSONArray("messages").getJSONObject(0)
        assertEquals("user", message.getString("role"))
        assertEquals("hello", message.getString("content"))
    }

    // covers: SDK-10, SDK-12
    @Test
    fun `stream error frame raises the typed guardrail failure`() = runBlocking {
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("content-type", "text/event-stream")
                .setHeader("x-nr-request-id", "req_blocked")
                .setBody(
                    "event: error\n" +
                        "data: {\"error\":{\"type\":\"guardrail_blocked\",\"message\":\"the response was withheld by an output guardrail\"}}\n\n",
                ),
        )

        val error = assertFailsWith<NRouterError.GuardrailBlocked> {
            clientFor(server).messagesStream(JSONObject()).toList()
        }
        assertEquals("req_blocked", error.body?.requestId)
        assertEquals("guardrail_blocked", error.body?.code)
    }

    // covers: spec errors.guardrail_misconfigured — a type-only stream error frame
    // keeps the code and types as a non-retryable request error.
    @Test
    fun `stream type-only guardrail_misconfigured frame is a request error`() = runBlocking {
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("content-type", "text/event-stream")
                .setHeader("x-nr-request-id", "req_stream_misconfigured")
                .setBody(
                    "event: error\n" +
                        "data: {\"error\":{\"type\":\"guardrail_misconfigured\",\"message\":\"guardrail rule 7f9c2a1e-0000-4000-8000-000000000001 is misconfigured; fix it in the dashboard\"}}\n\n",
                ),
        )

        val error = assertFailsWith<NRouterError.Request> {
            clientFor(server).chatCompletionsStream(JSONObject()).toList()
        }
        assertEquals("req_stream_misconfigured", error.body?.requestId)
        assertEquals("guardrail_misconfigured", error.body?.code)
        assertFalse(error.isRetryable)
    }

    // covers: spec errors.model_not_on_key_host / host_not_allowed_for_key —
    // a 403 from a key whose default host is in only mode keeps its code.
    @Test
    fun `key default host refusals are 403 Other errors that keep the code`() {
        listOf("model_not_on_key_host", "host_not_allowed_for_key").forEach { code ->
            val error = NRouterError.fromCode(NRouterErrorBody("refused", code = code, status = 403))
            assertEquals(NRouterError.Other::class, error::class, code)
            assertEquals(code, error.body?.code)
            assertEquals(403, error.body?.status)
            assertFalse(error.isRetryable)
        }
    }

    // A type-only stream error frame naming a key default host refusal keeps the code.
    @Test
    fun `stream type-only key host refusal frame keeps the code`() = runBlocking {
        listOf("model_not_on_key_host", "host_not_allowed_for_key").forEach { code ->
            server.enqueue(
                MockResponse()
                    .setResponseCode(200)
                    .setHeader("content-type", "text/event-stream")
                    .setBody(
                        "event: error\n" +
                            "data: {\"error\":{\"type\":\"$code\",\"message\":\"refused\"}}\n\n",
                    ),
            )
            val error = assertFailsWith<NRouterError.Other> {
                clientFor(server).chatCompletionsStream(JSONObject()).toList()
            }
            assertEquals(code, error.body?.code)
            assertFalse(error.isRetryable)
        }
    }

    @Test
    fun `stream handles keepalive and trailing event without blank line`() = runBlocking {
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("content-type", "text/event-stream")
                .setHeader("x-nr-request-id", "req_stream_robust")
                .setBody(
                    ": keep-alive\n\n" +
                        "data: ping\n\n" +
                        "data: {\"choices\":[{\"delta\":{\"content\":\"  def foo():\"}}]}\n\n" +
                        "data: [DONE]",
                ),
        )

        val chunks = clientFor(server).chatCompletionsStream(JSONObject()).toList()
        assertEquals(1, chunks.size)
        assertEquals("  def foo():", chunks.single().delta)
    }

    @Test
    fun `a 2xx with unparseable JSON is a failure, not an empty success`() = runBlocking {
        // Truncated mid-stream. The request was BILLED; returning {} reports
        // success with nothing in it.
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("content-type", "application/json")
                .setHeader("x-nr-request-cost", "0.004")
                .setBody("""{"choices":[{"message":"""),
        )
        val error = assertFailsWith<NRouterError.Transport> {
            clientFor(server).chatCompletions(JSONObject())
        }
        assertTrue(error.message.orEmpty().contains("billed"), error.message.orEmpty())
    }

    @Test
    fun `audio transcriptions sends multipart with a named file part`() = runBlocking {
        // The gateway requires multipart/form-data with a binary `file` here.
        // Sent as JSON the endpoint is unreachable, which is what the generic
        // post() helper would have done.
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("content-type", "application/json")
                .setBody("""{"text":"hello"}"""),
        )

        val result = clientFor(server).audioTranscriptions(
            file = "fake-audio".toByteArray(),
            fileName = "speech.mp3",
            fields = mapOf("model" to "whisper-1"),
        )

        val sent = server.takeRequest()
        val contentType = sent.getHeader("Content-Type").orEmpty()
        val body = sent.body.readUtf8()
        assertTrue(contentType.startsWith("multipart/form-data"), contentType)
        assertTrue(body.contains("""name="file""""), "no file part: $body")
        // The extension is load-bearing: providers pick their decoder from it.
        assertTrue(body.contains("speech.mp3"), "file name not sent: $body")
        assertTrue(body.contains("""name="model""""), "no model field: $body")
        assertEquals("hello", result.body.getString("text"))
    }

    @Test
    fun `toString never prints the api key`() {
        // Making this a data class later would silently start printing apiKey
        // into every log — a credential that spends real credits (Rule #5).
        val rendered = NRouter(apiKey = "sk-nrouter-SECRET123").toString()
        assertFalse(rendered.contains("SECRET123"), "the api key leaked: $rendered")
        assertTrue(rendered.contains("sk-nrouter-...T123"), rendered)
    }

    @Test
    fun `cancelling the caller aborts the in-flight request`() = runBlocking {
        // A cancelled coroutine does not interrupt a blocking OkHttp read, so
        // on Android a ViewModel that goes away mid-inference would leave the
        // request running — and a running inference is a BILLED one.
        //
        // Ask OKHTTP whether the call was cancelled. Two weaker observables
        // were tried and both were vacuous: `job.isCancelled` is true after
        // `job.cancel()` no matter what the SDK did, and timing `job.join()`
        // measures coroutine cancellation, which returns immediately without
        // waiting for the socket. Only the client's own event says the request
        // actually stopped.
        val cancelled = java.util.concurrent.CountDownLatch(1)
        val listener = object : okhttp3.EventListener() {
            override fun canceled(call: okhttp3.Call) = cancelled.countDown()
        }
        val client = NRouter(
            apiKey = "sk-nrouter-test",
            baseURL = server.url("/v1").toString(),
            http = okhttp3.OkHttpClient.Builder().eventListener(listener).build(),
        )

        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("content-type", "application/json")
                .setBody("{}")
                // Headers arrive at once and the body streams after, which is
                // the real shape: by cancel time the wait is over and the READ
                // is what is still running.
                .setBodyDelay(4, java.util.concurrent.TimeUnit.SECONDS),
        )

        // Dispatchers.Default: runBlocking's single thread would otherwise be
        // held by the call, and the cancel could not be delivered.
        val job = launch(Dispatchers.Default) {
            runCatching { client.chatCompletions(JSONObject()) }
        }
        delay(500)                     // headers in, body streaming
        job.cancel()
        job.join()

        assertTrue(
            cancelled.await(5, java.util.concurrent.TimeUnit.SECONDS),
            "OkHttp never cancelled the call — the request is still running and billing",
        )
    }

    @Test
    fun `all remaining endpoints build expected requests`() = runBlocking {
        val client = clientFor(server)

        suspend fun json(path: String, call: suspend () -> Unit) {
            server.enqueue(MockResponse().setResponseCode(200).setHeader("content-type", "application/json").setBody("{}"))
            call()
            assertEquals(path, server.takeRequest().path)
        }

        json("/v1/completions") { client.completions(JSONObject()) }
        json("/v1/images/generations") { client.imagesGenerations(JSONObject()) }
        json("/v1/messages/count_tokens") { client.countTokens(JSONObject()) }
        json("/v1/models/provider/model%20one") { client.model("provider/model one") }
        json("/v1/videos") { client.createVideo(JSONObject()) }
        json("/v1/videos/video%2Fone") { client.retrieveVideo("video/one") }

        server.enqueue(MockResponse().setResponseCode(200).setHeader("content-type", "audio/mpeg").setBody("audio"))
        client.audioSpeech(JSONObject())
        assertEquals("/v1/audio/speech", server.takeRequest().path)

        server.enqueue(MockResponse().setResponseCode(200).setHeader("content-type", "video/mp4").setBody("video"))
        client.downloadVideoContent("video/one")
        assertEquals("/v1/videos/video%2Fone/content", server.takeRequest().path)

        server.enqueue(MockResponse().setResponseCode(200).setHeader("content-type", "application/json").setBody("{}"))
        client.embeddings(JSONObject().put("model", "text-embedding-3"))
        assertEquals("/v1/embeddings", server.takeRequest().path)

        server.enqueue(MockResponse().setResponseCode(200).setHeader("content-type", "application/json").setBody("{}"))
        client.decisions(JSONObject().put("model", "google/gemini-decision-1"))
        assertEquals("/v1/decisions", server.takeRequest().path)

        server.enqueue(MockResponse().setResponseCode(200).setHeader("content-type", "application/json").setBody("{}"))
        client.messages(JSONObject().put("model", "claude-sonnet"))
        assertEquals("/v1/messages", server.takeRequest().path)

        server.enqueue(MockResponse().setResponseCode(200).setHeader("content-type", "application/json").setBody("{}"))
        client.responses(JSONObject().put("model", "gpt-4o"))
        assertEquals("/v1/responses", server.takeRequest().path)

        server.enqueue(MockResponse().setResponseCode(200).setHeader("content-type", "application/json").setBody("{}"))
        client.models()
        assertEquals("/v1/models", server.takeRequest().path)

        server.enqueue(MockResponse().setResponseCode(200).setHeader("content-type", "application/json").setBody("{}"))
        client.get("/custom-path")
        assertEquals("/v1/custom-path", server.takeRequest().path)

        server.enqueue(MockResponse().setResponseCode(200).setHeader("content-type", "application/json").setBody("{}"))
        client.audioTranslations(
            file = "audio".toByteArray(),
            fileName = "audio.mp3",
            fields = mapOf("model" to "whisper-1"),
        )
        val audioReq = server.takeRequest()
        assertEquals("/v1/audio/translations", audioReq.path)
        assertTrue(audioReq.getHeader("Content-Type").orEmpty().startsWith("multipart/form-data"))

        // GET bytes without body
        server.enqueue(MockResponse().setResponseCode(200).setBody("video-data"))
        val vidBytes = client.bytes("/videos/123/content")
        assertEquals("video-data", String(vidBytes.bytes))
    }

    @Test
    fun `bytes error path throws typed error`() = runBlocking {
        server.enqueue(
            MockResponse()
                .setResponseCode(402)
                .setHeader("content-type", "application/json")
                .setBody("""{"error":{"code":"insufficient_credits","message":"out of credits"}}"""),
        )
        val error = assertFailsWith<NRouterError.Credit> {
            clientFor(server).bytes("/audio/speech", JSONObject())
        }
        assertEquals("insufficient_credits", error.body?.code)
    }

    @Test
    fun `response meta extracts all properties correctly`() {
        val headers = okhttp3.Headers.Builder()
            .add("x-nr-request-id", "req-kt-123")
            .add("x-nr-request-cost", "0.0025")
            .add("x-nr-cost-status", "exact")
            .add("x-nr-model", "gpt-4o")
            .add("x-nr-input-tokens", "15")
            .add("x-nr-output-tokens", "35")
            .add("x-nr-total-tokens", "50")
            .add("x-nr-cache-read-tokens", "10")
            .add("x-nr-cache-write-tokens", "5")
            .add("x-nr-limit-source", "key")
            .add("x-nr-auth-reason", "active")
            .add("x-nr-response-cache", "hit")
            .add("x-nr-response-cache-age", "120")
            .add("x-nr-budget-warning", "org soft_budget 80.00/100.00")
            .add("x-nr-guardrails", "pass")
            .add("x-nr-compression", "applied")
            .add("x-nr-routing", "fallback:1")
            .add("x-nr-attempts", "2")
            .build()

        val meta = NRouterResponseMeta.fromLookup { headers[it] }
        assertEquals("req-kt-123", meta.requestId)
        assertEquals(0.0025, meta.cost)
        assertEquals("exact", meta.costStatus)
        assertEquals("gpt-4o", meta.model)
        assertEquals(15L, meta.inputTokens)
        assertEquals(35L, meta.outputTokens)
        assertEquals(50L, meta.totalTokens)
        assertEquals(10L, meta.cacheReadTokens)
        assertEquals(5L, meta.cacheWriteTokens)
        assertEquals("key", meta.limitSource)
        assertEquals("active", meta.authReason)
        assertEquals("hit", meta.responseCache)
        assertEquals(120L, meta.responseCacheAge)
        assertEquals("org soft_budget 80.00/100.00", meta.budgetWarning)
        assertEquals("pass", meta.guardrails)
        assertEquals("applied", meta.compression)
        assertEquals("fallback:1", meta.routing)
        assertEquals(2L, meta.attempts)
        assertTrue(meta.isPriced)
        assertTrue(meta.isCacheHit)
        assertFalse(meta.isCacheMiss)
        assertFalse(meta.isCacheBypass)
        val warning = meta.parseBudgetWarning()
        assertNotNull(warning)
        assertEquals("org", warning.scope)
        assertEquals(80.0, warning.spend)
        assertEquals(100.0, warning.ceiling)

        val bypassMeta = NRouterResponseMeta.fromLookup { name ->
            if (name == "x-nr-response-cache") "bypass" else null
        }
        assertEquals("bypass", bypassMeta.responseCache)
        assertTrue(bypassMeta.isCacheBypass)
        assertFalse(bypassMeta.isCacheHit)
        assertFalse(bypassMeta.isCacheMiss)
        assertNull(bypassMeta.responseCacheAge)
        assertEquals(0L, bypassMeta.cacheAgeSeconds)

        val extra = buildExtraBody(
            NRouterFeatureOptions(
                promptTemplateId = "tpl-1",
                promptVersionId = "ver-1",
                promptVariables = mapOf("user" to "alice"),
                webSearch = true,
                cache = false,
                fallbacks = listOf("openai/gpt-5.4-nano"),
                optimize = "cost",
                costBand = "mid",
                guardrails = listOf("pii-block"),
                host = "azure",
            )
        )
        assertEquals("tpl-1", extra["nrouter_prompt_template_id"])
        assertEquals("ver-1", extra["nrouter_prompt_version_id"])
        assertEquals(mapOf("user" to "alice"), extra["nrouter_prompt_variables"])
        assertEquals(true, extra["nrouter_web_search"])
        assertEquals(false, extra["nrouter_cache"])
        assertEquals(listOf("openai/gpt-5.4-nano"), extra["nrouter_fallbacks"])
        assertEquals("cost", extra["nrouter_optimize"])
        assertEquals("mid", extra["nrouter_cost_band"])
        assertEquals(listOf("pii-block"), extra["nrouter_guardrails"])
        assertEquals("azure", extra["nrouter_host"])
        assertFalse(buildExtraBody(NRouterFeatureOptions(cache = true)).containsKey("nrouter_cache"))
        assertFailsWith<NRouterError.Configuration> { buildExtraBody(NRouterFeatureOptions(optimize = "fast")) }
        assertFailsWith<NRouterError.Configuration> { buildExtraBody(NRouterFeatureOptions(costBand = "ultra")) }
        assertFailsWith<NRouterError.Configuration> { buildExtraBody(NRouterFeatureOptions(promptVersionId = "v1")) }
        assertFailsWith<NRouterError.Configuration> { vetExtra(mapOf("organization_id" to "org_1")) }
    }

    // ---- timeouts -----------------------------------------------------------

    private fun tuned(
        readTimeoutMillis: Long = NRouter.READ_TIMEOUT_MILLIS,
        callTimeoutMillis: Long = 0,
    ) = NRouter.defaultHttpClient().newBuilder()
        .readTimeout(readTimeoutMillis, java.util.concurrent.TimeUnit.MILLISECONDS)
        .callTimeout(callTimeoutMillis, java.util.concurrent.TimeUnit.MILLISECONDS)
        .build()

    @Test
    fun `the default transport bounds connect, read and write time`() {
        // OkHttpClient() ships a 10s READ timeout — far below a normal
        // completion, and far below an image, video or TTS response. The client
        // was aborting requests the gateway completes, settles and BILLS.
        val client = NRouter(apiKey = "sk-nrouter-test")

        assertEquals(15_000, client.httpClient.connectTimeoutMillis)
        assertEquals(120_000, client.httpClient.readTimeoutMillis)
        assertEquals(60_000, client.httpClient.writeTimeoutMillis)
        assertTrue(
            client.httpClient.readTimeoutMillis >= 60_000,
            "a read timeout under a minute cuts ordinary completions",
        )

        // Streaming and binary paths: no whole-call ceiling at all.
        assertEquals(0, client.httpClient.callTimeoutMillis)
        // Buffered JSON: a ceiling above the gateway's worst honest case
        // (3 provider attempts, 20s cumulative backoff, 120s between bytes).
        assertEquals(600_000, client.bufferedHttpClient.callTimeoutMillis)
    }

    @Test
    fun `the SDK adds no retry loop of its own`() = runBlocking {
        // The gateway reserves credit ONCE per customer request and owns retry
        // and failover. A client retry of a billed POST is a second call and a
        // second bill with nothing to deduplicate on.
        assertFalse(
            NRouter.defaultHttpClient().retryOnConnectionFailure,
            "OkHttp would re-send a request that failed after it was written",
        )

        // A RETRYABLE failure is the interesting case: the SDK must still not
        // retry it. Retrying is the gateway's job, above one credit reservation.
        server.enqueue(
            MockResponse()
                .setResponseCode(503)
                .setHeader("content-type", "application/json")
                .setBody("""{"error":{"code":"service_unavailable","message":"upstream is down"}}"""),
        )
        val error = assertFailsWith<NRouterError.Service> { clientFor(server).chatCompletions(JSONObject()) }
        assertTrue(error.isRetryable)
        assertEquals(1, server.requestCount, "a 503 was retried; that is a second call and a second bill")
    }

    @Test
    fun `a stalled server cuts a buffered call rather than hanging forever`() = runBlocking {
        val client = NRouter(
            apiKey = "sk-nrouter-test",
            baseURL = server.url("/v1").toString(),
            http = tuned(readTimeoutMillis = 300),
        )
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("content-type", "application/json")
                .setBody("{}")
                .setHeadersDelay(5, java.util.concurrent.TimeUnit.SECONDS),
        )
        val started = System.nanoTime()
        assertFailsWith<NRouterError.Transport> { client.chatCompletions(JSONObject()) }
        val elapsedMillis = (System.nanoTime() - started) / 1_000_000
        assertTrue(elapsedMillis < 4_000, "the call was not cut: ${elapsedMillis}ms")
    }

    @Test
    fun `a transport failure keeps the underlying exception and names its class`() = runBlocking {
        // A failed live run that says only "Transport: Connection refused" can't
        // be told apart from DNS, TLS, or a proxy failure. The cause and its
        // class have to survive the wrap.
        val dead = MockWebServer().also { it.start() }
        val url = dead.url("/v1").toString()
        dead.shutdown()
        val error = assertFailsWith<NRouterError.Transport> {
            NRouter(apiKey = "sk-nrouter-test", baseURL = url).chatCompletions(JSONObject())
        }
        val cause = assertNotNull(error.cause, "the underlying exception was dropped")
        assertTrue(cause is java.io.IOException, "unexpected cause type ${cause.javaClass.name}")
        assertTrue(
            error.message.orEmpty().contains(cause.javaClass.name),
            "the message does not name ${cause.javaClass.name}: ${error.message}",
        )
    }

    @Test
    fun `a streaming transport failure keeps the underlying exception`() = runBlocking {
        val dead = MockWebServer().also { it.start() }
        val url = dead.url("/v1").toString()
        dead.shutdown()
        val error = assertFailsWith<NRouterError.Transport> {
            NRouter(apiKey = "sk-nrouter-test", baseURL = url).chatCompletionsStream(JSONObject()).toList()
        }
        val cause = assertNotNull(error.cause, "the underlying exception was dropped")
        assertTrue(error.message.orEmpty().contains(cause.javaClass.name), "message: ${error.message}")
    }

    @Test
    fun `a stream cut mid-body is a typed transport error, not a raw IOException`() = runBlocking {
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("content-type", "text/event-stream")
                .setBody("data: {\"choices\":[]}\n\n".repeat(64))
                .setSocketPolicy(okhttp3.mockwebserver.SocketPolicy.DISCONNECT_DURING_RESPONSE_BODY),
        )
        val error = runCatching { clientFor(server).chatCompletionsStream(JSONObject()).toList() }
            .exceptionOrNull()
        assertTrue(error is NRouterError.Transport, "expected Transport, got ${error?.javaClass?.name}: ${error?.message}")
    }

    @Test
    fun `a transport message names the root cause and stays redacted`() {
        val root = javax.net.ssl.SSLHandshakeException("PKIX path building failed")
        val error = NRouterError.Transport(
            "call to sk-nrouter-abcdefghijklmnop failed",
            java.io.IOException("unexpected end of stream", root),
        )
        val message = error.message.orEmpty()
        assertTrue(message.contains("java.io.IOException"), message)
        assertTrue(message.contains("javax.net.ssl.SSLHandshakeException"), message)
        assertTrue(message.contains("PKIX path building failed"), message)
        assertFalse(message.contains("abcdefghijklmnop"), "a key survived redaction: $message")
        assertSame(root, error.cause?.cause)
    }

    @Test
    fun `Transport keeps its one-argument JVM constructor`() {
        // Code compiled against the one-argument constructor must still link
        // after an upgrade; a defaulted parameter alone would drop it.
        val ctor = NRouterError.Transport::class.java.getConstructor(String::class.java)
        assertEquals("boom", ctor.newInstance("boom").message)
    }

    @Test
    fun `a cause carrying a key is attached redacted, never raw`() {
        val leaky = java.io.IOException(
            "proxy rejected sk-nrouter-abcdefghijklmnop",
            java.net.ConnectException("while sending sk-nrouter-zyxwvutsrqponmlk"),
        )
        val error = NRouterError.Transport("call failed", leaky)
        val trace = error.stackTraceToString()
        assertFalse(trace.contains("abcdefghijklmnop"), trace)
        assertFalse(trace.contains("zyxwvutsrqponmlk"), trace)
        assertTrue(trace.contains("java.io.IOException"), trace)
        assertTrue(trace.contains("java.net.ConnectException"), trace)
        assertNotNull(error.cause?.cause, "the cause chain was cut")
    }

    @Test
    fun `a key in a SUPPRESSED exception is redacted too`() {
        // try-with-resources cleanup attaches its own failure as suppressed, and every
        // logger prints `Suppressed:` blocks with the stack trace.
        val cause = java.io.IOException("socket closed")
        cause.addSuppressed(IllegalStateException("close failed for sk-nrouter-abcdefghijklmnop"))
        val trace = NRouterError.Transport("call failed", cause).stackTraceToString()
        assertFalse(trace.contains("abcdefghijklmnop"), trace)
        assertTrue(trace.contains("java.lang.IllegalStateException"), trace)
    }

    @Test
    fun `a key deeper than the walk bound is redacted, not trusted`() {
        var chain: Throwable = java.io.IOException("root has sk-nrouter-abcdefghijklmnop")
        repeat(40) { chain = java.io.IOException("wrapper $it", chain) }
        val trace = NRouterError.Transport("call failed", chain).stackTraceToString()
        assertFalse(trace.contains("abcdefghijklmnop"), trace)
    }

    @Test
    fun `a shared cause graph is copied once per node, not once per path`() {
        // Each level reaches the next three ways (cause + two suppressed), so a copy
        // that walks paths instead of nodes does 3^14 work and never returns.
        var node: Throwable = java.io.IOException("bottom has sk-nrouter-abcdefghijklmnop")
        repeat(14) {
            val next = node
            node = java.io.IOException("level $it", next).apply { addSuppressed(next); addSuppressed(next) }
        }
        val root = node
        var error: NRouterError.Transport? = null
        val worker = Thread { error = NRouterError.Transport("call failed", root) }.apply { isDaemon = true }
        worker.start()
        worker.join(5_000)
        assertFalse(worker.isAlive, "redacting a 15-node shared graph did not finish in 5 s")
        val built = assertNotNull(error)
        val copies = java.util.Collections.newSetFromMap(java.util.IdentityHashMap<Throwable, Boolean>())
        val queue = ArrayDeque<Throwable>(listOfNotNull(built.cause))
        while (queue.isNotEmpty()) {
            val t = queue.removeFirst()
            if (!copies.add(t)) continue
            t.cause?.let { queue.add(it) }
            t.suppressed.forEach { queue.add(it) }
        }
        assertTrue(copies.size <= 15, "copied ${copies.size} throwables for a 15-node graph")
        assertFalse(built.stackTraceToString().contains("abcdefghijklmnop"))
    }

    @Test
    fun `a cause graph too large to inspect is redacted, not trusted`() {
        var chain: Throwable = java.io.IOException("clean root")
        repeat(80) { chain = java.io.IOException("wrapper $it", chain) }
        val error = NRouterError.Transport("call failed", chain)
        assertTrue(error.cause is RedactedCause, "an 81-throwable graph was attached unchecked")
    }

    @Test
    fun `a cause with no key is kept as the original exception`() {
        val plain = java.net.SocketTimeoutException("timeout")
        assertSame(plain, NRouterError.Transport("call failed", plain).cause)
    }

    @Test
    fun `a transport error with no cause keeps its plain message`() {
        assertEquals("Timeout waiting for video job v1", NRouterError.Transport("Timeout waiting for video job v1").message)
    }

    @Test
    fun `the buffered ceiling cuts a call whose body never finishes`() = runBlocking {
        // The read timeout catches silence between bytes; this catches a peer
        // that keeps dribbling forever, which is the other way to hang.
        val client = NRouter(
            apiKey = "sk-nrouter-test",
            baseURL = server.url("/v1").toString(),
            bufferedCallTimeoutMillis = 400,
        )
        assertEquals(400, client.bufferedHttpClient.callTimeoutMillis)
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("content-type", "application/json")
                .setBody("{}")
                .setBodyDelay(5, java.util.concurrent.TimeUnit.SECONDS),
        )
        val started = System.nanoTime()
        assertFailsWith<NRouterError.Transport> { client.chatCompletions(JSONObject()) }
        val elapsedMillis = (System.nanoTime() - started) / 1_000_000
        // Not merely "it failed": it failed at the CEILING, not five seconds later.
        assertTrue(elapsedMillis < 4_000, "the ceiling never fired: ${elapsedMillis}ms")
    }

    @Test
    fun `a slow stream body is never cut by the buffered ceiling`() = runBlocking {
        // SSE is long BY DESIGN. A ceiling here kills a completion the gateway
        // has already settled and billed.
        val client = NRouter(
            apiKey = "sk-nrouter-test",
            baseURL = server.url("/v1").toString(),
            bufferedCallTimeoutMillis = 400,
        )
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("content-type", "text/event-stream")
                .setHeader("x-nr-request-id", "req_slow_stream")
                .setBody("data: {\"delta\":\"one\"}\n\ndata: {\"delta\":\"two\"}\n\ndata: [DONE]\n\n")
                .setBodyDelay(1_500, java.util.concurrent.TimeUnit.MILLISECONDS),
        )
        val chunks = client.chatCompletionsStream(JSONObject()).toList()
        assertEquals(listOf("one", "two"), chunks.map { it.delta })
        assertEquals("req_slow_stream", chunks.first().meta.requestId)
    }

    @Test
    fun `a slow binary download is never cut by the buffered ceiling`() = runBlocking {
        // Generated audio and a rendered video are large and slow by nature,
        // and the customer has already paid for them.
        val client = NRouter(
            apiKey = "sk-nrouter-test",
            baseURL = server.url("/v1").toString(),
            bufferedCallTimeoutMillis = 400,
        )
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("content-type", "audio/mpeg")
                .setBody("audio-bytes")
                .setBodyDelay(1_500, java.util.concurrent.TimeUnit.MILLISECONDS),
        )
        assertEquals("audio-bytes", String(client.audioSpeech(JSONObject()).bytes))
    }

    @Test
    fun `an injected client fully overrides the defaults`() = runBlocking {
        val injected = okhttp3.OkHttpClient.Builder()
            .connectTimeout(3, java.util.concurrent.TimeUnit.SECONDS)
            .readTimeout(7, java.util.concurrent.TimeUnit.SECONDS)
            .writeTimeout(9, java.util.concurrent.TimeUnit.SECONDS)
            .callTimeout(11, java.util.concurrent.TimeUnit.SECONDS)
            .build()
        val client = NRouter(
            apiKey = "sk-nrouter-test",
            baseURL = server.url("/v1").toString(),
            http = injected,
        )

        assertSame(injected, client.httpClient)
        assertEquals(3_000, client.httpClient.connectTimeoutMillis)
        assertEquals(7_000, client.httpClient.readTimeoutMillis)
        assertEquals(9_000, client.httpClient.writeTimeoutMillis)
        // The caller stated a ceiling; the SDK does not widen or narrow it, and
        // does not layer its own on top.
        assertSame(injected, client.bufferedHttpClient)
        assertEquals(11_000, client.bufferedHttpClient.callTimeoutMillis)

        server.enqueue(MockResponse().setResponseCode(200).setHeader("content-type", "application/json").setBody("{}"))
        client.chatCompletions(JSONObject())
        assertEquals("/v1/chat/completions", server.takeRequest().path)
    }

    @Test
    fun `NRouterMemory stores messages and rejects forbidden tenancy keys`() {
        val mem = NRouterMemory()
        mem.add(mapOf("role" to "user", "content" to "Hello"))
        mem.add(mapOf("role" to "assistant", "content" to "Hi!"))
        val msgs = mem.messages()
        assertEquals(2, msgs.size)

        assertFailsWith<NRouterError.Configuration> {
            mem.add(mapOf("role" to "user", "content" to "evil", "organization_id" to "org_123"))
        }

        mem.clear()
        assertEquals(0, mem.messages().size)

        // Developer and tool roles
        mem.add(mapOf("role" to "developer", "content" to "sys instructions"))
        mem.add(mapOf("role" to "tool", "content" to "tool result"))

        // Assistant with null content and tool_calls
        mem.add(mapOf("role" to "assistant", "content" to null, "tool_calls" to listOf(mapOf("id" to "c1"))))
        val updated = mem.messages()
        assertEquals(3, updated.size)
        assertEquals("developer", updated[0]["role"])
        assertEquals("tool", updated[1]["role"])
        assertEquals("assistant", updated[2]["role"])

        // Windowing via messages
        val windowed = mem.messages(maxMessages = 2, preserveSystem = true)
        assertEquals(2, windowed.size)
        assertEquals("developer", windowed[0]["role"])
        assertEquals("assistant", windowed[1]["role"])
    }

    @Test
    fun `slidingWindow helper prunes messages and preserves system prompt`() {
        val msgs = listOf(
            mapOf("role" to "system", "content" to "sys"),
            mapOf("role" to "user", "content" to "1"),
            mapOf("role" to "assistant", "content" to "2"),
            mapOf("role" to "user", "content" to "3"),
            mapOf("role" to "assistant", "content" to "4")
        )
        val pruned = slidingWindow(msgs, 3, preserveSystem = true)
        assertEquals(3, pruned.size)
        assertEquals("system", pruned[0]["role"])
        assertEquals("3", pruned[1]["content"])
        assertEquals("4", pruned[2]["content"])
    }

    @Test
    fun `prompt helpers and system variable conflict resolution`() {
        val sel = promptTemplate("tpl_123", mapOf("customer" to "Acme"))
        assertEquals("tpl_123", sel.templateId)
        assertEquals("Acme", sel.variables["customer"])

        assertFailsWith<NRouterError.Configuration> {
            promptTemplate("   ")
        }

        val merged = sel.withVersion("  ver_456  ").withVariables(mapOf("customer" to "Beta", "user" to "Alice"))
        assertEquals("ver_456", merged.versionId)
        assertEquals("Beta", merged.variables["customer"])
        assertEquals("Alice", merged.variables["user"])

        val extra = mutableMapOf<String, Any?>()
        merged.applyTo(extra)
        assertEquals("tpl_123", extra[PROMPT_TEMPLATE_ID_FIELD])
        assertEquals("ver_456", extra[PROMPT_VERSION_ID_FIELD])
        assertEquals(listOf("nrouter_prompt_template_id", "nrouter_prompt_version_id", "nrouter_prompt_variables"), PROMPT_WIRE_FIELDS)

        val conflicts = systemVariableConflicts(mapOf(
            "user_id" to "u1",
            "custom" to "val",
            "org_name" to "orgX",
            "timestamp" to 123
        ))
        assertEquals(listOf("org_name", "timestamp", "user_id"), conflicts)
    }

    @Test
    fun `prompt version pin is trimmed, cleared when blank and never sent alone`() {
        assertEquals("ver", promptTemplate("tpl", versionId = "  ver  ").versionId)
        assertEquals(null, promptTemplate("tpl", versionId = "   ").versionId)
        assertEquals(null, promptTemplate("tpl").versionId)

        val pinned = promptTemplate("tpl", mapOf("a" to "1"), "ver")
        assertEquals(mapOf<String, Any?>("a" to "1"), pinned.withVersion("next").variables)
        assertEquals(null, pinned.withVersion("   ").versionId)
        assertEquals(null, pinned.withVersion(null).versionId)

        val cleared = mutableMapOf<String, Any?>()
        promptTemplate("tpl").applyTo(cleared)
        assertEquals(mapOf<String, Any?>("nrouter_prompt_template_id" to "tpl"), cleared)

        val alone = mutableMapOf<String, Any?>()
        promptVariables(mapOf("a" to "1")).withVersion("ver").applyTo(alone)
        assertEquals(mapOf<String, Any?>("nrouter_prompt_variables" to mapOf("a" to "1")), alone)
    }

    @Test
    fun `renderPrompt safely interpolates variables`() {
        // 1. Whitespace tolerance & formatting
        val tpl = "Hello {{name}}! Age: {{  age  }}, active: {{ active }}."
        val out = renderPrompt(tpl, mapOf("name" to "Alice", "age" to 30, "active" to true))
        assertEquals("Hello Alice! Age: 30, active: true.", out)

        // 2. Single pass non-recursive
        val tpl2 = "Value: {{a}}"
        val out2 = renderPrompt(tpl2, mapOf("a" to "{{b}}", "b" to "final"))
        assertEquals("Value: {{b}}", out2)

        // 3. Metacharacter safety ($1, $&, escapes)
        val tpl3 = "Price: {{price}}, Path: {{path}}"
        val out3 = renderPrompt(tpl3, mapOf("price" to "$100", "path" to "C:\\test\\1"))
        assertEquals("Price: $100, Path: C:\\test\\1", out3)

        // 4. Non-strict preserves missing tokens
        val tpl4 = "Greeting: {{hello}}, missing: {{world}}"
        val out4 = renderPrompt(tpl4, mapOf("hello" to "hi"))
        assertEquals("Greeting: hi, missing: {{world}}", out4)

        // 5. Strict throws error on missing tokens
        assertFailsWith<NRouterError.Configuration> {
            renderPrompt(tpl4, mapOf("hello" to "hi"), RenderPromptOptions(strict = true))
        }

        // 6. System variables override
        val tpl5 = "Model: {{model}}, User: {{user}}"
        val out5 = renderPrompt(
            tpl5,
            mapOf("model" to "caller-model", "user" to "alice"),
            RenderPromptOptions(systemVariables = mapOf("model" to "claude-3-7-sonnet"))
        )
        assertEquals("Model: claude-3-7-sonnet, User: alice", out5)
    }

    @Test
    fun `sampling policy adheres to Claude rules`() {
        assertTrue(isClaudeModel("claude-3-opus", null))
        assertTrue(isClaudeModel("custom-model", "anthropic"))
        assertFalse(isClaudeModel("gpt-4o", "openai"))

        val empty = buildSamplingParams(advanced = false, model = "claude-3", temperature = 0.7, topP = 0.9)
        assertTrue(empty.isEmpty())

        val claude = buildSamplingParams(advanced = true, model = "claude-3-opus", temperature = 0.7, topP = 0.9)
        assertNull(claude["temperature"])
        assertEquals(0.9, claude["top_p"])

        val gpt = buildSamplingParams(advanced = true, model = "gpt-4o", provider = "openai", temperature = 0.7, topP = 0.9)
        assertEquals(0.7, gpt["temperature"])
        assertEquals(0.9, gpt["top_p"])

        assertFailsWith<NRouterError.Configuration> {
            buildSamplingParams(advanced = true, model = "gpt-4o", temperature = -1.0)
        }
        assertFailsWith<NRouterError.Configuration> {
            buildSamplingParams(advanced = true, model = "gpt-4o", topP = 1.5)
        }
    }

    @Test
    fun `parseRetryAfter accepts delta-seconds and HTTP-date`() {
        val now = 1770000000L
        assertEquals(120L, NRouterError.parseRetryAfter("120", now))
        assertEquals(0L, NRouterError.parseRetryAfter("0", now))
        assertEquals(45L, NRouterError.parseRetryAfter("  45  ", now))
        assertEquals(NRouterError.MAX_RETRY_AFTER_SECONDS, NRouterError.parseRetryAfter("9999999999", now))
        assertNull(NRouterError.parseRetryAfter(null, now))
        assertNull(NRouterError.parseRetryAfter("", now))
        assertNull(NRouterError.parseRetryAfter("invalid", now))

        // HTTP-date future
        val future = java.time.ZonedDateTime.ofInstant(
            java.time.Instant.ofEpochSecond(now + 60),
            java.time.ZoneOffset.UTC,
        ).format(java.time.format.DateTimeFormatter.RFC_1123_DATE_TIME)
        assertEquals(60L, NRouterError.parseRetryAfter(future, now))

        // HTTP-date past
        val past = java.time.ZonedDateTime.ofInstant(
            java.time.Instant.ofEpochSecond(now - 100),
            java.time.ZoneOffset.UTC,
        ).format(java.time.format.DateTimeFormatter.RFC_1123_DATE_TIME)
        assertEquals(0L, NRouterError.parseRetryAfter(past, now))
    }

    @Test
    fun `computeJitteredBackoff bounds and Retry-After priority`() {
        val d0 = NRouterError.computeJitteredBackoff(0, baseDelayMs = 1000L, maxDelayMs = 10000L, jitterFactor = 0.0)
        assertEquals(1000L, d0)

        val d2 = NRouterError.computeJitteredBackoff(2, baseDelayMs = 1000L, maxDelayMs = 10000L, jitterFactor = 0.0)
        assertEquals(4000L, d2)

        val dHuge = NRouterError.computeJitteredBackoff(100, baseDelayMs = 1000L, maxDelayMs = 8000L, jitterFactor = 0.0)
        assertEquals(8000L, dHuge)

        val dRetry = NRouterError.computeJitteredBackoff(0, maxDelayMs = 10000L, retryAfterSeconds = 5L, jitterFactor = 0.0)
        assertEquals(5000L, dRetry)

        val dRetryFloor = NRouterError.computeJitteredBackoff(0, maxDelayMs = 30000L, retryAfterSeconds = 3600L, jitterFactor = 0.5)
        assertTrue(dRetryFloor in 3_600_000L..5_400_000L, "Retry-After: 3600 was clamped: $dRetryFloor")

        val dJitter = NRouterError.computeJitteredBackoff(1, baseDelayMs = 1000L, jitterFactor = 0.4)
        assertTrue(dJitter in 1200L..2000L)
    }

    @Test
    fun `media audio validation and video polling`() = runBlocking {
        for (fmt in VALID_AUDIO_FORMATS) {
            validateAudioFormat(fmt)
            validateAudioFormat(" ${fmt.uppercase()} ")
        }
        assertFailsWith<NRouterError.Configuration> {
            validateAudioFormat("unsupported_fmt")
        }

        val client = clientFor(server)

        // Empty ID is rejected
        assertFailsWith<NRouterError.Configuration> {
            client.waitForVideo("")
        }
        assertFailsWith<NRouterError.Configuration> {
            client.waitForVideo("   ")
        }

        // Sub-1s poll interval is rejected
        assertFailsWith<NRouterError.Configuration> {
            client.waitForVideo("vid_123", pollIntervalMillis = 999L)
        }

        // Timeout shorter than poll interval is rejected
        assertFailsWith<NRouterError.Configuration> {
            client.waitForVideo("vid_123", pollIntervalMillis = 2000L, timeoutMillis = 1000L)
        }

        // Successful poll
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("content-type", "application/json")
                .setBody("""{"id":"vid_123","status":"completed","output":"https://example.com/out.mp4"}""")
        )
        val resp = client.waitForVideo("vid_123", pollIntervalMillis = 1000L, timeoutMillis = 2000L)
        assertEquals("completed", resp.body.getString("status"))

        // Terminal failure status throws Service error
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("content-type", "application/json")
                .setBody("""{"id":"vid_fail","status":"failed"}""")
        )
        val err = assertFailsWith<NRouterError.Service> {
            client.waitForVideo("vid_fail", pollIntervalMillis = 1000L, timeoutMillis = 2000L)
        }
        assertEquals("video_failed", err.body?.code)
    }

    @Test
    fun `cleartext is limited to loopback development gateways and rejects credentials`() {
        for (allowed in listOf(
            "http://127.0.0.1:4000/v1",
            "http://[::1]:4000/v1",
            "http://localhost:4000/v1",
            "https://api.nrouter.ai/v1",
        )) {
            val client = NRouter(apiKey = "sk-nrouter-abc", baseURL = allowed)
            assertEquals(allowed.trimEnd('/'), client.baseURL)
        }

        for (refused in listOf(
            "http://api.nrouter.ai/v1",
            "http://192.0.2.10:4000/v1",
            "ftp://127.0.0.1/v1",
            "https://user:pass@api.nrouter.ai/v1",
            "not-a-url",
        )) {
            assertFailsWith<NRouterError.Configuration> {
                NRouter(apiKey = "sk-nrouter-abc", baseURL = refused)
            }
        }
    }

    @Test
    fun `redacts keys and formats gateway error envelopes`() {
        val msg = "Invalid key sk-nrouter-live-12345678 or sk-ant-api03-abcdef123"
        val redacted = redactKeys(msg)
        assertTrue(redacted.contains("sk-nrouter-***"))
        assertTrue(redacted.contains("sk-***"))
        assertEquals(redacted, redactKeys(redacted)) // idempotent

        val json = """{"error":{"message":"Failed with sk-nrouter-test-abcdef","code":"invalid_request_error","param":"model","type":"invalid_request_error"}}"""
        val envelope = parseGatewayErrorEnvelope(json)
        assertEquals("invalid_request_error", envelope.code)
        assertEquals("model", envelope.param)
        assertEquals("invalid_request_error", envelope.type)
        assertTrue(envelope.message?.contains("sk-nrouter-***") == true)

        val err = NRouterError.fromCode(NRouterErrorBody(
            message = "model secret-key sk-nrouter-live-999 not found",
            code = "model_not_found",
            param = "model",
            type = "invalid_request_error",
            status = 404,
            requestId = "req_123",
        ))
        assertEquals("model", err.body?.param)
        assertEquals("invalid_request_error", err.body?.type)
        val formatted = formatError(err)
        assertTrue(formatted.contains("[notfound]"))
        assertTrue(formatted.contains("HTTP 404"))
        assertTrue(formatted.contains("code=model_not_found"))
        assertTrue(formatted.contains("param=model"))
        assertTrue(formatted.contains("req_id=req_123"))
        assertTrue(formatted.contains("sk-nrouter-***"))
        assertTrue(err.message?.contains("sk-nrouter-***") == true)
    }

    @Test
    fun `propagates trace context and rejects crlf`() = runBlocking {
        server.enqueue(okhttp3.mockwebserver.MockResponse().setResponseCode(200).setBody("""{"id":"chatcmpl-test","choices":[]}""").addHeader("x-nr-request-id", "req_trace_123"))

        val client = NRouter(
            apiKey = "sk-nrouter-test",
            baseURL = server.url("/v1").toString(),
            traceId = "tr_abc",
            sessionId = "sess_xyz",
            clientPlatform = "test-platform",
        )
        assertEquals("tr_abc", client.traceId)
        assertEquals("sess_xyz", client.sessionId)
        assertEquals("test-platform", client.clientPlatform)

        val resp = client.chatCompletions(JSONObject().put("model", "gpt-4o"))
        val req = server.takeRequest()
        assertEquals("kotlin", req.getHeader("x-nr-client-language"))
        assertEquals("test-platform", req.getHeader("x-nr-client-platform"))
        assertEquals("tr_abc", req.getHeader("x-nr-trace-id"))
        assertEquals("sess_xyz", req.getHeader("x-nr-session-id"))

        // withTraceId / withSessionId immutability
        val modified = client.withTraceId("tr_new").withSessionId("sess_new")
        assertEquals("tr_new", modified.traceId)
        assertEquals("sess_new", modified.sessionId)
        assertEquals("tr_abc", client.traceId)

        // CRLF rejection
        assertFailsWith<IllegalArgumentException> {
            NRouter(apiKey = "sk-nrouter-test", traceId = "tr\r\ninjected")
        }
        assertFailsWith<IllegalArgumentException> {
            NRouter(apiKey = "sk-nrouter-test", sessionId = "sess\ninjected")
        }

        // extractTraceHeaders
        val extracted = NRouter.extractTraceHeaders(resp.meta)
        assertEquals("req_trace_123", extracted["x-nr-request-id"])

        val headerMap = mapOf(
            "x-nr-request-id" to "req_1",
            "x-nr-trace-id" to "tr_1",
            "x-nr-session-id" to "sess_1",
            "other" to "val"
        )
        val extractedMap = NRouter.extractTraceHeaders(headerMap)
        assertEquals(3, extractedMap.size)
        assertEquals("req_1", extractedMap["x-nr-request-id"])
        assertEquals("tr_1", extractedMap["x-nr-trace-id"])
        assertEquals("sess_1", extractedMap["x-nr-session-id"])

        // withTraceContext
        val injected = NRouter.withTraceContext(mapOf("keep" to "yes"), "tr_2", "sess_2")
        assertEquals("yes", injected["keep"])
        assertEquals("tr_2", injected["x-nr-trace-id"])
        assertEquals("sess_2", injected["x-nr-session-id"])

        assertFailsWith<IllegalArgumentException> {
            NRouter.withTraceContext(emptyMap(), "bad\r\ntrace", "sess")
        }
    }
    @Test
    fun `parses fundingSource and allowanceReset`() {
        val meta = NRouterResponseMeta.fromLookup { name ->
            when (name) {
                "x-nr-funding-source" -> "allowance"
                "x-nr-allowance-reset" -> "86400"
                else -> null
            }
        }
        assertEquals("allowance", meta.fundingSource)
        assertEquals(86400L, meta.allowanceReset)
    }

    @Test
    fun `plan limits map to Credit`() {
        val meta1 = NRouterResponseMeta.fromLookup { if (it == "x-nr-limit-source") "plan_allowance_exhausted" else null }
        val err1 = NRouter.errorBody(402, org.json.JSONObject(), meta1)
        val nrouterErr1 = NRouterError.fromCode(err1)
        assertTrue(nrouterErr1 is NRouterError.Credit)
        assertEquals("plan_allowance_exhausted", err1.code)

        val meta2 = NRouterResponseMeta.fromLookup { if (it == "x-nr-limit-source") "plan_required" else null }
        val err2 = NRouter.errorBody(402, org.json.JSONObject(), meta2)
        val nrouterErr2 = NRouterError.fromCode(err2)
        assertTrue(nrouterErr2 is NRouterError.Credit)
        assertEquals("plan_required", err2.code)
    }

    @Test
    fun `compression routing and attempts reach metadata`() {
        val meta = NRouterResponseMeta.fromLookup { name ->
            when (name) {
                "x-nr-compression" -> "applied"
                "x-nr-routing" -> "fallback:1"
                "x-nr-attempts" -> "2"
                else -> null
            }
        }
        assertEquals("applied", meta.compression)
        assertEquals("fallback:1", meta.routing)
        assertEquals(2L, meta.attempts)

        val empty = NRouterResponseMeta.fromLookup { null }
        assertNull(empty.compression)
        assertNull(empty.routing)
        assertNull(empty.attempts)

        val mangled = NRouterResponseMeta.fromLookup { name ->
            if (name == "x-nr-attempts") "not-a-number" else null
        }
        assertNull(mangled.attempts)
    }

    @Test
    fun `cacheAgeSeconds returns cached age or 0`() {
        val empty = NRouterResponseMeta()
        assertEquals(0L, empty.cacheAgeSeconds)
        val cached = NRouterResponseMeta(responseCacheAge = 60L)
        assertEquals(60L, cached.cacheAgeSeconds)
    }

    @Test
    fun `tags and compress configure client and reject CRLF`() {
        val client = NRouter(
            apiKey = "sk-nrouter-test",
            tags = "env:test,team:qa",
            compress = "on",
        )
        assertEquals("env:test,team:qa", client.tags)
        assertEquals("on", client.compress)

        val offClient = NRouter(apiKey = "sk-nrouter-test", compress = "off")
        assertEquals("off", offClient.compress)

        assertFailsWith<IllegalArgumentException> {
            NRouter(apiKey = "sk-nrouter-test", tags = "tag\r\nbad")
        }
        assertFailsWith<IllegalArgumentException> {
            NRouter(apiKey = "sk-nrouter-test", compress = "compress\nbad")
        }
    }

    @Test
    fun `guardrails blocked error maps to GuardrailBlocked with metadata`() {
        val meta = NRouterResponseMeta(requestId = "req-gr-test", guardrails = "blocked")
        val errBody = NRouter.errorBody(400, JSONObject().put("message", "blocked by moderation"), meta)
        val err = NRouterError.fromCode(errBody)
        assertTrue(err is NRouterError.GuardrailBlocked)
        assertEquals("blocked", err.guardrails)
        assertEquals("req-gr-test", err.requestId)
        assertEquals("blocked", err.meta?.guardrails)
    }

    // AUTO-55, COST-16, COST-50, AUTO-14, AUTO-70
    @Test
    fun `nrouter auto forwards options, extracts routing headers, and maps wire errors`() = runBlocking {
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("content-type", "application/json")
                .setHeader("x-nr-request-id", "req-auto-kt-1")
                .setHeader("x-nr-model", "gpt-4o-mini")
                .setHeader("x-nr-routing", "fallback:1")
                .setHeader("x-nr-attempts", "2")
                .setHeader("x-nr-funding-source", "credits")
                .setHeader("x-nr-request-cost", "0.00042")
                .setHeader("x-nr-cost-status", "exact")
                .setBody("""{"id":"chatcmpl-auto-kt","model":"gpt-4o-mini","choices":[{"message":{"role":"assistant","content":"ok"}}]}"""),
        )

        val client = clientFor(server)
        val resp = client.chatCompletions(
            JSONObject()
                .put("model", "nrouter/auto")
                .put("nrouter_optimize", "cost")
                .put("nrouter_cost_band", "low")
                .put("nrouter_fallbacks", listOf("gpt-4o-mini", "claude-haiku-4-5"))
                .put("messages", listOf(mapOf("role" to "user", "content" to "hello"))),
        )

        val recorded = server.takeRequest()
        assertEquals("/v1/chat/completions", recorded.path)
        val sent = JSONObject(recorded.body.readUtf8())
        assertEquals("nrouter/auto", sent.getString("model"))
        assertEquals("cost", sent.getString("nrouter_optimize"))
        assertEquals("low", sent.getString("nrouter_cost_band"))
        val fallbacks = sent.getJSONArray("nrouter_fallbacks")
        assertEquals(2, fallbacks.length())
        assertEquals("gpt-4o-mini", fallbacks.getString(0))
        assertEquals("claude-haiku-4-5", fallbacks.getString(1))

        assertEquals("req-auto-kt-1", resp.meta.requestId)
        assertEquals("gpt-4o-mini", resp.meta.model)
        assertEquals("fallback:1", resp.meta.routing)
        assertEquals(2L, resp.meta.attempts)
        assertEquals("credits", resp.meta.fundingSource)
        assertEquals(0.00042, resp.meta.cost)
        assertEquals("exact", resp.meta.costStatus)
        assertTrue(resp.meta.isPriced)

        server.enqueue(
            MockResponse()
                .setResponseCode(400)
                .setHeader("content-type", "application/json")
                .setHeader("x-nr-request-id", "req-auto-kt-err-1")
                .setBody("""{"error":{"code":"cost_band_unsatisfiable","type":"invalid_request_error","message":"no eligible model fits cost band low"}}"""),
        )
        val costBandErr = assertFailsWith<NRouterError.Request> {
            client.chatCompletions(
                JSONObject()
                    .put("model", "nrouter/auto")
                    .put("nrouter_optimize", "cost")
                    .put("nrouter_cost_band", "low")
                    .put("messages", listOf(mapOf("role" to "user", "content" to "hello"))),
            )
        }
        assertEquals("cost_band_unsatisfiable", costBandErr.body?.code)
        assertEquals(400, costBandErr.body?.status)
        assertEquals("req-auto-kt-err-1", costBandErr.requestId)
        assertFalse(costBandErr.isRetryable)

        server.enqueue(
            MockResponse()
                .setResponseCode(400)
                .setHeader("content-type", "application/json")
                .setHeader("x-nr-request-id", "req-auto-kt-err-2")
                .setBody("""{"error":{"code":"image_input_unsupported","type":"invalid_request_error","message":"selected model does not support image input"}}"""),
        )
        val imageErr = assertFailsWith<NRouterError.Request> {
            client.chatCompletions(
                JSONObject()
                    .put("model", "nrouter/auto")
                    .put("messages", listOf(mapOf("role" to "user", "content" to "describe image"))),
            )
        }
        assertEquals("image_input_unsupported", imageErr.body?.code)
        assertEquals(400, imageErr.body?.status)
        assertEquals("req-auto-kt-err-2", imageErr.requestId)
        assertFalse(imageErr.isRetryable)

        server.enqueue(
            MockResponse()
                .setResponseCode(409)
                .setHeader("content-type", "application/json")
                .setHeader("x-nr-request-id", "req-auto-kt-err-3")
                .setBody("""{"error":{"code":"byok_credential_unavailable","type":"conflict_error","message":"byok credential unavailable for provider"}}"""),
        )
        val byokErr = assertFailsWith<NRouterError.Other> {
            client.chatCompletions(
                JSONObject()
                    .put("model", "nrouter/auto")
                    .put("messages", listOf(mapOf("role" to "user", "content" to "hello"))),
            )
        }
        assertEquals("byok_credential_unavailable", byokErr.body?.code)
        assertEquals(409, byokErr.body?.status)
        assertEquals("req-auto-kt-err-3", byokErr.requestId)
        assertFalse(byokErr.isRetryable)
    }

    @Test
    fun `model rejects traversal and injection before network IO`() = runBlocking {
        val client = clientFor(server)
        val initialCount = server.requestCount
        val badIDs = listOf(
            "",
            "  ",
            ".",
            "..",
            "/openai/gpt-5.4-nano",
            "openai/gpt-5.4-nano/",
            "openai//gpt-5.4-nano",
            "openai/ /gpt-5.4-nano",
            "openai/../secret",
            "openai/%2e%2e/admin",
            "openai/%2E%2E/admin",
            "%2e",
            "%2e%2e",
            "openai/%2f/admin",
            "openai%2f..%2fadmin",
            "openai\\secret",
            "openai/%5c../admin",
            "openai/gpt?x=1",
            "openai/gpt%3Fx=1",
            "openai/gpt#frag",
            "openai/gpt%23frag",
            "openai/gpt\n",
            "openai/gpt\u0000",
            "openai/gpt%00",
            "openai/gpt\u007f",
        )
        for (bad in badIDs) {
            assertFailsWith<NRouterError.Configuration>("expected Configuration error for '$bad'") {
                client.model(bad)
            }
        }
        assertEquals(initialCount, server.requestCount, "invalid model IDs must not trigger HTTP requests")

        server.enqueue(MockResponse().setResponseCode(200).setHeader("content-type", "application/json").setBody("""{"id":"gpt-5.4-nano"}"""))
        client.model("gpt-5.4-nano")
        assertEquals("/v1/models/gpt-5.4-nano", server.takeRequest().path)

        server.enqueue(MockResponse().setResponseCode(200).setHeader("content-type", "application/json").setBody("""{"id":"openai/gpt-5.4-nano"}"""))
        client.model("openai/gpt-5.4-nano")
        assertEquals("/v1/models/openai/gpt-5.4-nano", server.takeRequest().path)
    }

    @Test
    fun `createDecision validates pre-egress and decodes typed answers`() = runBlocking {
        val client = clientFor(server)

        // Pre-egress guard rejects invalid input/state XOR without issuing any HTTP call.
        val invalid = DecisionRequest(
            model = "google/gemini-decision-1",
            input = "hello",
            state = mapOf("turn" to 1),
            questions = mapOf("escalate" to DecisionQuestion.Noul("Should we escalate?")),
        )
        assertFailsWith<NRouterError.Configuration> {
            client.createDecision(invalid)
        }
        assertEquals(0, server.requestCount)

        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("content-type", "application/json")
                .setHeader("x-nr-request-id", "req_dec_kt_1")
                .setBody(
                    """
                    {
                      "id": "dec_kt_1",
                      "object": "decision",
                      "model": "google/gemini-decision-1",
                      "answers": {
                        "escalate": {"type": "noul", "probability": 0.84, "confidence": 0.68},
                        "intent": {"type": "choice", "choice": "refund", "probabilities": {"refund": 0.9, "support": 0.1}, "confidence": 0.8},
                        "severity": {"type": "rubric", "score": 0.75, "probabilities": {"low": 0.1, "medium": 0.3, "high": 0.6}, "confidence": 0.7}
                      },
                      "usage": {"input_tokens": 12, "output_tokens": 0, "total_tokens": 12}
                    }
                    """.trimIndent(),
                ),
        )
        val req = DecisionRequest(
            model = "google/gemini-decision-1",
            input = "Customer double billed",
            questions = mapOf(
                "escalate" to DecisionQuestion.Noul("Should we escalate?"),
                "intent" to DecisionQuestion.Choice("Primary intent", mapOf("refund" to "Refund", "support" to "Support")),
                "severity" to DecisionQuestion.Rubric("Severity", listOf("low", "medium", "high")),
            ),
        )
        val resp = client.createDecision(req)
        assertEquals("dec_kt_1", resp.id)
        assertEquals("decision", resp.obj)
        assertEquals("req_dec_kt_1", resp.meta.requestId)
        val esc = resp.answers["escalate"] as DecisionAnswer.Noul
        assertTrue(esc.probability > 0.8)
        val intent = resp.answers["intent"] as DecisionAnswer.Choice
        assertEquals("refund", intent.choice)
        val sev = resp.answers["severity"] as DecisionAnswer.Rubric
        assertTrue(sev.score > 0.7)
        assertEquals(12L, resp.usage.totalTokens)
        assertEquals("/v1/decisions", server.takeRequest().path)
    }

    @Test
    fun `HTTP 429 and 503 propagate parsed Retry-After across send, bytes, and stream`() = runBlocking {
        val client = clientFor(server)

        // 1. Buffered send() — 429 with Retry-After: 30
        server.enqueue(
            MockResponse()
                .setResponseCode(429)
                .setHeader("content-type", "application/json")
                .setHeader("Retry-After", "30")
                .setHeader("x-nr-request-id", "req-rl-send")
                .setHeader("x-nr-limit-source", "key")
                .setBody("""{"error":{"code":"rate_limit_exceeded","message":"rate limit exceeded"}}"""),
        )
        val send429 = assertFailsWith<NRouterError.RateLimit> {
            client.chatCompletions(
                JSONObject()
                    .put("model", "openai/gpt-5.4-nano")
                    .put("messages", listOf(mapOf("role" to "user", "content" to "hi"))),
            )
        }
        assertEquals(30L, send429.retryAfter)
        assertEquals(30L, send429.body?.retryAfter)
        assertEquals("key", send429.limitSource)
        assertTrue(send429.isRetryable)

        server.enqueue(
            MockResponse()
                .setResponseCode(429)
                .setHeader("content-type", "application/json")
                .setHeader("Retry-After", "60")
                .setHeader("x-nr-limit-source", "repeated_failure")
                .setBody("""{"error":{"code":"repeated_failed_request","message":"check the request before trying again"}}"""),
        )
        val cooldown = assertFailsWith<NRouterError.RateLimit> {
            client.chatCompletions(JSONObject().put("model", "openai/gpt-5.4-nano"))
        }
        assertEquals(429, cooldown.body?.status)
        assertEquals("repeated_failed_request", cooldown.body?.code)
        assertEquals("repeated_failure", cooldown.limitSource)
        assertEquals(60L, cooldown.retryAfter)
        assertFalse(cooldown.isRetryable)

        // 2. Buffered send() — 503 with Retry-After: 1
        server.enqueue(
            MockResponse()
                .setResponseCode(503)
                .setHeader("content-type", "application/json")
                .setHeader("Retry-After", "1")
                .setHeader("x-nr-request-id", "req-503-send")
                .setBody("""{"error":{"code":"rate_limit_unavailable","message":"rate limiter unavailable"}}"""),
        )
        val send503 = assertFailsWith<NRouterError.Service> {
            client.chatCompletions(
                JSONObject()
                    .put("model", "openai/gpt-5.4-nano")
                    .put("messages", listOf(mapOf("role" to "user", "content" to "hi"))),
            )
        }
        assertEquals(1L, send503.retryAfter)
        assertEquals(1L, send503.body?.retryAfter)
        assertTrue(send503.isRetryable)

        // 3. Binary bytes() — 429 with Retry-After: 30 and 503 with Retry-After: 1
        server.enqueue(
            MockResponse()
                .setResponseCode(429)
                .setHeader("content-type", "application/json")
                .setHeader("Retry-After", "30")
                .setHeader("x-nr-limit-source", "key")
                .setBody("""{"error":{"code":"rate_limit_exceeded","message":"rate limit exceeded"}}"""),
        )
        val bytes429 = assertFailsWith<NRouterError.RateLimit> {
            client.bytes("/audio/speech", JSONObject().put("model", "openai/gpt-4o-mini-tts"))
        }
        assertEquals(30L, bytes429.retryAfter)

        server.enqueue(
            MockResponse()
                .setResponseCode(503)
                .setHeader("content-type", "application/json")
                .setHeader("Retry-After", "1")
                .setBody("""{"error":{"code":"rate_limit_unavailable","message":"rate limiter unavailable"}}"""),
        )
        val bytes503 = assertFailsWith<NRouterError.Service> {
            client.bytes("/audio/speech", JSONObject().put("model", "openai/gpt-4o-mini-tts"))
        }
        assertEquals(1L, bytes503.retryAfter)

        // 4. Streaming chatCompletionsStream() — 429 with Retry-After: 30 and 503 with Retry-After: 1
        server.enqueue(
            MockResponse()
                .setResponseCode(429)
                .setHeader("content-type", "application/json")
                .setHeader("Retry-After", "30")
                .setHeader("x-nr-limit-source", "key")
                .setBody("""{"error":{"code":"rate_limit_exceeded","message":"rate limit exceeded"}}"""),
        )
        val stream429 = assertFailsWith<NRouterError.RateLimit> {
            client.chatCompletionsStream(JSONObject().put("model", "openai/gpt-5.4-nano")).toList()
        }
        assertEquals(30L, stream429.retryAfter)

        server.enqueue(
            MockResponse()
                .setResponseCode(503)
                .setHeader("content-type", "application/json")
                .setHeader("Retry-After", "1")
                .setBody("""{"error":{"code":"rate_limit_unavailable","message":"rate limiter unavailable"}}"""),
        )
        val stream503 = assertFailsWith<NRouterError.Service> {
            client.chatCompletionsStream(JSONObject().put("model", "openai/gpt-5.4-nano")).toList()
        }
        assertEquals(1L, stream503.retryAfter)

        // 5. 402 budget_exceeded without Retry-After keeps retryAfter == null and isRetryable == false
        server.enqueue(
            MockResponse()
                .setResponseCode(402)
                .setHeader("content-type", "application/json")
                .setHeader("x-nr-limit-source", "budget")
                .setBody("""{"error":{"code":"budget_exceeded","message":"budget exceeded"}}"""),
        )
        val budget402 = assertFailsWith<NRouterError.BudgetExceeded> {
            client.chatCompletions(JSONObject().put("model", "openai/gpt-5.4-nano"))
        }
        assertNull(budget402.retryAfter)
        assertEquals("budget", budget402.limitSource)
        assertFalse(budget402.isRetryable)
    }

    @Test
    fun `GuardrailStatus exposes all seven tokens and guardrail error codes classify accurately`() {
        assertEquals(
            listOf("none", "monitor", "redacted", "pass", "partial", "blocked", "unavailable"),
            GuardrailStatus.VALUES,
        )
        for (token in GuardrailStatus.VALUES) {
            val meta = NRouterResponseMeta.fromLookup { if (it == "x-nr-guardrails") token else null }
            assertEquals(token, meta.guardrails)
        }
        assertNull(NRouterResponseMeta.fromLookup { null }.guardrails)

        val notFound = NRouterError.fromCode(
            NRouterErrorBody(
                message = "guardrail \"missing\" is not owned by this organization",
                code = "guardrail_not_found",
                status = 400,
            ),
        )
        assertTrue(notFound is NRouterError.Request)
        assertEquals("guardrail_not_found", notFound.body?.code)
        assertFalse(notFound.isRetryable)

        val misconfigured = NRouterError.fromCode(
            NRouterErrorBody(
                message = "guardrail rule is misconfigured",
                code = "guardrail_misconfigured",
                status = 422,
            ),
        )
        assertTrue(misconfigured is NRouterError.Request)
        assertFalse(misconfigured.isRetryable)

        val blocked = NRouterError.fromCode(
            NRouterErrorBody(
                message = "request blocked by a guardrail",
                code = "guardrail_blocked",
                status = 400,
                guardrails = GuardrailStatus.BLOCKED,
            ),
        )
        assertTrue(blocked is NRouterError.GuardrailBlocked)
        assertEquals("blocked", blocked.guardrails)
        assertFalse(blocked.isRetryable)

        val unavailable = NRouterError.fromCode(
            NRouterErrorBody(
                message = "guardrail check temporarily unavailable",
                code = "service_unavailable",
                status = 503,
                guardrails = GuardrailStatus.UNAVAILABLE,
            ),
        )
        assertTrue(unavailable is NRouterError.Service)
        assertEquals("unavailable", unavailable.guardrails)
        assertTrue(unavailable.isRetryable)
    }

    @Test
    fun `CompressionStatus exposes all four tokens and parses case-sensitively`() {
        assertEquals(
            listOf("applied", "not_requested", "off", "skipped"),
            CompressionStatus.VALUES,
        )
        for (token in CompressionStatus.VALUES) {
            val meta = NRouterResponseMeta.fromLookup { if (it == "x-nr-compression") token else null }
            assertEquals(token, meta.compression)
            assertEquals(token, meta.compressionStatus)
            assertEquals(token, CompressionStatus.parse(token))
        }
        assertNull(CompressionStatus.parse("Applied"))
        assertNull(CompressionStatus.parse("unknown"))
        assertNull(CompressionStatus.parse(null))
        val empty = NRouterResponseMeta.fromLookup { null }
        assertNull(empty.compression)
        assertNull(empty.compressionStatus)
    }

    @Test
    fun `Q22 12 OWED_TO_SPEC error codes, non-retryable 408 and 504, cost safety, tags, Retry-After, and redaction`() {
        val expected = listOf(
            Triple("body_too_large", 502, NRouterError.Other::class),
            Triple("company_sign_in_required", 401, NRouterError.Authentication::class),
            Triple("context_ceiling_missing", 400, NRouterError.Request::class),
            Triple("key_blocked", 401, NRouterError.Authentication::class),
            Triple("key_model_not_allowed", 403, NRouterError.Other::class),
            Triple("max_output_tokens_too_small", 400, NRouterError.Request::class),
            Triple("not_found", 404, NRouterError.Other::class),
            Triple("org_web_search_disabled", 403, NRouterError.Other::class),
            Triple("payload_too_large", 413, NRouterError.Request::class),
            Triple("platform_maintenance", 503, NRouterError.Service::class),
            Triple("timeout", 504, NRouterError.Other::class),
            Triple("upstream_error", 502, NRouterError.Service::class),
        )
        for ((code, status, cls) in expected) {
            val err = NRouterError.fromCode(NRouterErrorBody(message = "refused", code = code, status = status))
            assertTrue(cls.isInstance(err), "expected ${cls.simpleName} for $code, got ${err::class.simpleName}")
        }

        // 408, 504, timeout, waf_body_read_timeout, body_too_large are NEVER retryable
        assertFalse(NRouterError.fromCode(NRouterErrorBody("timeout", code = "timeout", status = 504)).isRetryable)
        assertFalse(NRouterError.fromCode(NRouterErrorBody("codeless 504", status = 504)).isRetryable)
        assertFalse(NRouterError.fromCode(NRouterErrorBody("upload", code = "waf_body_read_timeout", status = 408)).isRetryable)
        assertFalse(NRouterError.fromCode(NRouterErrorBody("codeless 408", status = 408)).isRetryable)
        assertFalse(NRouterError.fromCode(NRouterErrorBody("too large", code = "body_too_large", status = 502)).isRetryable)
        assertTrue(NRouterError.fromCode(NRouterErrorBody("maint", code = "platform_maintenance", status = 503)).isRetryable)

        // Cost parsing safety (Rule #28)
        for (bad in listOf("NaN", "Infinity", "-Infinity", "-0.01", "1e-999", "0.0001e-999")) {
            val meta = NRouterResponseMeta.fromLookup {
                when (it) {
                    "x-nr-request-cost" -> bad
                    "x-nr-cost-status" -> "exact"
                    else -> null
                }
            }
            assertNull(meta.cost, "must reject $bad")
            assertFalse(meta.isPriced, "must not mark priced for $bad")
        }

        // nrouter_tags builder & validation
        assertTrue("nrouter_tags" in EXTRA_BODY_FIELDS)
        val extra = buildExtraBody(NRouterFeatureOptions(tags = mapOf("env" to "prod", "team" to "core")))
        assertEquals(mapOf("env" to "prod", "team" to "core"), extra["nrouter_tags"])
        val tooMany = (1..17).associate { "k$it" to "v" }
        assertFailsWith<NRouterError.Configuration> { buildExtraBody(NRouterFeatureOptions(tags = tooMany)) }

        // Retry-After ceil + RFC 850 + asctime
        val now = java.time.Instant.parse("2030-01-01T00:00:00.200Z")
        assertEquals(2L, NRouterError.parseRetryAfter("Tue, 01 Jan 2030 00:00:02 GMT", now))
        assertEquals(5L, NRouterError.parseRetryAfter("Tuesday, 01-Jan-30 00:00:05 GMT", now))
        assertEquals(5L, NRouterError.parseRetryAfter("Tue Jan  1 00:00:05 2030", now))
        assertNull(NRouterError.parseRetryAfter("Tue Feb 31 00:00:05 2030", now))

        // Redaction without trailing \b
        assertEquals("token sk-***!", redactKeys("token sk-abcdef123_!"))
        assertEquals("token sk-***", redactKeys("token sk-abcdef123-"))
    }

    @Test
    fun `trace and traceStages options serialize x-nr-trace and x-nr-trace-stages headers`() = runBlocking {
        assertEquals("x-nr-trace", NRouter.TRACE_HEADER)
        assertEquals("x-nr-trace-stages", NRouter.TRACE_STAGES_HEADER)
        assertEquals(listOf("off", "stages", "verbose"), TraceLevel.VALUES)

        val server = MockWebServer()
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody("""{"data":[]}""")
        )
        server.start()
        try {
            val client = NRouter(
                apiKey = "sk-nrouter-test",
                baseURL = server.url("/v1").toString(),
                trace = TraceLevel.STAGES,
                traceStages = TraceLevel.OFF,
            )
            assertEquals("stages", client.trace)
            assertEquals("off", client.traceStages)
            client.models()

            val recorded = server.takeRequest()
            assertEquals("stages", recorded.getHeader("x-nr-trace"))
            assertEquals("off", recorded.getHeader("x-nr-trace-stages"))

            assertFailsWith<IllegalArgumentException> { client.withTrace("stages\r\nX-Inject: 1") }
            assertFailsWith<IllegalArgumentException> { client.withTraceStages("invalid") }
        } finally {
            server.shutdown()
        }
    }
}
