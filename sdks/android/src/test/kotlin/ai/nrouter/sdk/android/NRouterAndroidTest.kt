package ai.nrouter.sdk.android

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import ai.nrouter.sdk.NRouter
import ai.nrouter.sdk.NRouterError
import kotlinx.coroutines.runBlocking
import okhttp3.OkHttpClient
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.json.JSONObject
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertSame
import kotlin.test.assertTrue

/**
 * Android-specific behaviour only. The wire contract is proven once, in the
 * shared `sdks/kotlin` module; repeating it here would be two copies of one
 * promise.
 */
@RunWith(RobolectricTestRunner::class)
class NRouterAndroidTest {

    private val context: Context get() = ApplicationProvider.getApplicationContext()

    @Test
    fun `an explicit key builds a client`() {
        val client = NRouterAndroid.create(context, apiKey = "sk-nrouter-test")
        assertEquals(NRouter.DEFAULT_BASE_URL, client.baseURL)
    }

    @Test
    fun `a local setup failure is Configuration, never retryable Transport`() {
        // Nothing left the process, so it is permanent. Raised as Transport it
        // reports isRetryable == true and a caller's retry loop spins forever.
        val error = assertFailsWith<NRouterError.Configuration> { NRouterAndroid.create(context) }
        assertFalse(error.isRetryable)
    }

    @Test
    fun `a missing key names the Android situation, not the env var`() {
        val error = assertFailsWith<NRouterError.Configuration> { NRouterAndroid.create(context) }
        val message = error.message.orEmpty()
        // The core's advice ("set NROUTER_API_KEY") is unactionable on a
        // handset. If this message ever degrades into that, a developer is sent
        // to do something that cannot work.
        assertTrue(
            message.contains("System.getenv() is not available"),
            "the Android error must explain why the env var cannot help: $message",
        )
        assertTrue(message.contains(NRouterAndroid.MANIFEST_KEY))
    }

    @Test
    fun `an absent manifest entry is null rather than an exception`() {
        assertNull(NRouterAndroid.manifestKey(context))
    }

    @Test
    fun `key validation still applies on Android`() {
        assertFailsWith<NRouterError.Configuration> {
            NRouterAndroid.create(context, apiKey = "sk-openai-nope")
        }
    }

    @Test
    fun `a custom base URL reaches the client`() {
        val client = NRouterAndroid.create(
            context,
            apiKey = "sk-nrouter-test",
            baseURL = "https://api-stage.nrouter.ai/v1/",
        )
        assertEquals("https://api-stage.nrouter.ai/v1", client.baseURL)
    }

    @Test
    fun `a non-string Kotlin map key is a typed configuration failure`() = runBlocking {
        val server = MockWebServer().also { it.start() }
        try {
            val client = NRouterAndroid.create(
                context,
                apiKey = "sk-nrouter-test",
                baseURL = server.url("/v1").toString(),
            )
            val error = assertFailsWith<NRouterError.Configuration> {
                client.messages(
                    JSONObject().put("messages", listOf(mapOf(1 to "invalid"))),
                )
            }
            assertTrue(error.message.orEmpty().contains("keys must be strings"))
        } finally {
            server.shutdown()
        }
    }

    // ---- timeouts -----------------------------------------------------------

    @Test
    fun `the default transport bounds connect, read and write time`() {
        // A bare OkHttpClient() reads for 10s and then gives up — far below a
        // normal completion, and far below an image, video or TTS response. On
        // a handset that aborts requests the gateway completes, settles and
        // BILLS: the user pays and sees a failure.
        val client = NRouterAndroid.create(context, apiKey = "sk-nrouter-test")

        assertEquals(15_000, client.httpClient.connectTimeoutMillis)
        assertEquals(120_000, client.httpClient.readTimeoutMillis)
        assertEquals(60_000, client.httpClient.writeTimeoutMillis)
        assertTrue(
            client.httpClient.readTimeoutMillis >= 60_000,
            "a read timeout under a minute cuts ordinary completions",
        )
        // Streaming and binary downloads carry no whole-call ceiling at all.
        assertEquals(0, client.httpClient.callTimeoutMillis)
    }

    @Test
    fun `the Android default is the shared core transport, not a second set of numbers`() {
        // Two clients disagreeing about how long an inference may take is how
        // one platform starts cutting what the other tolerates.
        val android = NRouterAndroid.defaultHttpClient()
        val core = NRouter.defaultHttpClient()
        assertEquals(core.connectTimeoutMillis, android.connectTimeoutMillis)
        assertEquals(core.readTimeoutMillis, android.readTimeoutMillis)
        assertEquals(core.writeTimeoutMillis, android.writeTimeoutMillis)
        assertEquals(core.callTimeoutMillis, android.callTimeoutMillis)
        // And no retry loop: the gateway reserves credit once per request and
        // owns retry. A client retry of a billed POST is a second bill.
        assertFalse(android.retryOnConnectionFailure)
    }

    @Test
    fun `a stalled server is cut rather than hanging forever`() = runBlocking {
        val server = MockWebServer().also { it.start() }
        try {
            val client = NRouterAndroid.create(
                context,
                apiKey = "sk-nrouter-test",
                baseURL = server.url("/v1").toString(),
                http = NRouterAndroid.defaultHttpClient().newBuilder()
                    .readTimeout(300, java.util.concurrent.TimeUnit.MILLISECONDS)
                    .build(),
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
        } finally {
            server.shutdown()
        }
    }

    @Test
    fun `a slow binary download is never cut`() = runBlocking {
        // /v1/audio/speech and /v1/videos/{id}/content are large and slow by
        // nature, and already paid for. Nothing bounds their TOTAL.
        val server = MockWebServer().also { it.start() }
        try {
            val client = NRouterAndroid.create(
                context,
                apiKey = "sk-nrouter-test",
                baseURL = server.url("/v1").toString(),
            )
            server.enqueue(
                MockResponse()
                    .setResponseCode(200)
                    .setHeader("content-type", "audio/mpeg")
                    .setBody("audio-bytes")
                    .setBodyDelay(1_500, java.util.concurrent.TimeUnit.MILLISECONDS),
            )
            assertEquals("audio-bytes", String(client.audioSpeech(JSONObject()).bytes))
        } finally {
            server.shutdown()
        }
    }

    @Test
    fun `an injected client fully overrides the defaults`() = runBlocking {
        val injected = OkHttpClient.Builder()
            .connectTimeout(3, java.util.concurrent.TimeUnit.SECONDS)
            .readTimeout(7, java.util.concurrent.TimeUnit.SECONDS)
            .writeTimeout(9, java.util.concurrent.TimeUnit.SECONDS)
            .build()
        val server = MockWebServer().also { it.start() }
        try {
            val client = NRouterAndroid.create(
                context,
                apiKey = "sk-nrouter-test",
                baseURL = server.url("/v1").toString(),
                http = injected,
            )
            assertSame(injected, client.httpClient)
            assertEquals(3_000, client.httpClient.connectTimeoutMillis)
            assertEquals(7_000, client.httpClient.readTimeoutMillis)
            assertEquals(9_000, client.httpClient.writeTimeoutMillis)

            // And it is the transport actually used, not merely stored.
            server.enqueue(
                MockResponse().setResponseCode(200).setHeader("content-type", "application/json").setBody("{}"),
            )
            client.chatCompletions(JSONObject())
            assertEquals("/v1/chat/completions", server.takeRequest().path)
        } finally {
            server.shutdown()
        }
    }

    // ---- Retry-After & Jittered Backoff -------------------------------------

    @Test
    fun `Android retry after parsing delegates to core and respects ceilings`() {
        assertEquals(120L, NRouterAndroid.parseRetryAfter("120"))
        assertEquals(86400L, NRouterAndroid.MAX_RETRY_AFTER_SECONDS)
        assertEquals(86400L, NRouterAndroid.parseRetryAfter("99999999"))
        assertNull(NRouterAndroid.parseRetryAfter(null))
        assertNull(NRouterAndroid.parseRetryAfter("invalid-value"))
    }

    @Test
    fun `Android jittered backoff computes within bounded windows`() {
        val delay0 = NRouterAndroid.computeJitteredBackoff(0, baseDelayMs = 1000L, maxDelayMs = 5000L, jitterFactor = 0.0)
        assertEquals(1000L, delay0)

        val delayWithRetryAfter = NRouterAndroid.computeJitteredBackoff(0, retryAfterSeconds = 5L, jitterFactor = 0.0)
        assertEquals(5000L, delayWithRetryAfter)

        val delayRetryAfterFloor = NRouterAndroid.computeJitteredBackoff(0, maxDelayMs = 30000L, retryAfterSeconds = 3600L, jitterFactor = 0.5)
        assertTrue(delayRetryAfterFloor in 3_600_000L..5_400_000L, "Retry-After: 3600 must not clamp to 30s: $delayRetryAfterFloor")

        val jittered = NRouterAndroid.computeJitteredBackoff(2, baseDelayMs = 1000L, maxDelayMs = 10000L, jitterFactor = 0.5)
        assertTrue(jittered in 2000L..4000L, "Backoff should be within jitter factor range: $jittered")
    }

    @Test
    fun `Android error formatting and redaction helpers`() {
        val msg = "Key sk-nrouter-live-12345 or sk-ant-api03-abcdef"
        val redacted = NRouterAndroid.redactKeys(msg)
        assertTrue(redacted.contains("sk-nrouter-***"))
        assertTrue(redacted.contains("sk-***"))

        val json = """{"error":{"message":"Failed with sk-nrouter-test-abcdef","code":"invalid_request_error","param":"model","type":"invalid_request_error"}}"""
        val envelope = NRouterAndroid.parseGatewayErrorEnvelope(json)
        assertEquals("invalid_request_error", envelope.code)
        assertEquals("model", envelope.param)
        assertEquals("invalid_request_error", envelope.type)
        assertTrue(envelope.message?.contains("sk-nrouter-***") == true)

        val authError = NRouterError.Authentication(ai.nrouter.sdk.NRouterErrorBody("Invalid key sk-nrouter-live-999"))
        assertEquals("Authentication failed. Please verify your API key.", NRouterAndroid.formatUserMessage(authError))

        val rateLimitError = NRouterError.RateLimit(ai.nrouter.sdk.NRouterErrorBody("Too many requests", code = "rate_limit_exceeded", status = 429))
        assertEquals("Rate limit reached. Please wait and try again.", NRouterAndroid.formatUserMessage(rateLimitError))

        val byokPlanError = NRouterError.fromCode(ai.nrouter.sdk.NRouterErrorBody("BYOK plan required", code = "byok_plan_required", status = 402))
        assertEquals("Credit balance or budget limit reached.", NRouterAndroid.formatUserMessage(byokPlanError))

        val budgetExceededError = NRouterError.fromCode(
            ai.nrouter.sdk.NRouterErrorBody(
                "Key budget exceeded",
                code = "budget_exceeded",
                type = "budget_exceeded",
                status = 402,
                limitSource = "budget",
            ),
        )
        assertTrue(budgetExceededError is NRouterError.BudgetExceeded)
        assertEquals("Credit balance or budget limit reached.", NRouterAndroid.formatUserMessage(budgetExceededError))

        val byokMeta = ai.nrouter.sdk.NRouterResponseMeta.fromLookup { if (it == "x-nr-byok-fallback") "plan_inactive" else null }
        assertEquals("plan_inactive", byokMeta.byokFallback)

        val potMeta = ai.nrouter.sdk.NRouterResponseMeta.fromLookup {
            when (it) {
                "x-nr-funding-source" -> "credits"
                "x-nr-pot-fallback" -> "window_day"
                "x-nr-limit-source" -> "pot_window"
                else -> null
            }
        }
        assertEquals("credits", potMeta.fundingSource)
        assertEquals("window_day", potMeta.potFallback)
        assertEquals("pot_window", potMeta.limitSource)

        val potLimitErr = NRouterError.fromCode(
            ai.nrouter.sdk.NRouterErrorBody(
                "Daily promotional credit spend limit reached",
                code = "pot_spend_limit_exceeded",
                status = 429,
                limitSource = "pot_window",
            ),
        )
        assertTrue(potLimitErr is NRouterError.RateLimit)
        assertEquals("pot_window", potLimitErr.body?.limitSource)
        assertTrue(potLimitErr.isRetryable)

        val diagnostic = NRouterAndroid.formatDiagnosticMessage(authError)
        assertTrue(diagnostic.contains("[authentication]"))
        assertTrue(diagnostic.contains("sk-nrouter-***"))
    }

    @Test
    fun repeatedFailureCooldownUsesTheSharedKotlinRetryPolicy() {
        val error = NRouterError.fromCode(
            ai.nrouter.sdk.NRouterErrorBody(
                "This request repeatedly failed: use a supported output format.",
                code = "repeated_failed_request",
                status = 429,
                limitSource = "repeated_failure",
                retryAfter = 60,
            ),
        )
        assertEquals("repeated_failure", error.body?.limitSource)
        assertEquals(60L, error.body?.retryAfter)
        assertTrue(error is NRouterError.RateLimit)
        assertFalse(error.isRetryable)
        assertEquals(
            "This request has failed repeatedly. Check the request before trying again.",
            NRouterAndroid.formatUserMessage(error),
        )
    }

    @Test
    fun formatUserMessageNamesGuardrailMisconfiguredWithoutRetryAdvice() {
        val err = NRouterError.fromCode(
            ai.nrouter.sdk.NRouterErrorBody(
                "guardrail rule 7f9c2a1e-0000-4000-8000-000000000001 is misconfigured; fix it in the dashboard",
                code = "guardrail_misconfigured",
                status = 422,
            ),
        )
        val message = NRouterAndroid.formatUserMessage(err)
        assertFalse(message.contains("try again", ignoreCase = true))
        assertTrue(message.contains("misconfigured", ignoreCase = true))
    }

    @Test
    fun formatUserMessageNamesGuardrailNotFound() {
        val err = NRouterError.fromCode(
            ai.nrouter.sdk.NRouterErrorBody("guardrail x not found", code = "guardrail_not_found", status = 400),
        )
        val message = NRouterAndroid.formatUserMessage(err)
        assertFalse(message.contains("try again", ignoreCase = true))
        assertTrue(message.contains("guardrail", ignoreCase = true))

        val requestError = NRouterError.fromCode(
            ai.nrouter.sdk.NRouterErrorBody("Invalid request", code = "invalid_request", status = 400),
        )
        assertEquals("Request failed. Please try again.", NRouterAndroid.formatUserMessage(requestError))
    }

    @Test
    fun `Android client propagates trace context and platform header`() {
        runBlocking {
            val server = MockWebServer().also { it.start() }
            try {
                server.enqueue(
                    MockResponse()
                        .setResponseCode(200)
                        .setHeader("content-type", "application/json")
                        .setHeader("x-nr-request-id", "req_android_999")
                        .setBody("{}"),
                )
                val client = NRouterAndroid.create(
                    context,
                    apiKey = "sk-nrouter-test",
                    baseURL = server.url("/v1").toString(),
                    traceId = "tr_android_1",
                    sessionId = "sess_android_1",
                )
                assertEquals("tr_android_1", client.traceId)
                assertEquals("sess_android_1", client.sessionId)
                assertEquals("android", client.clientPlatform)

                val resp = client.chatCompletions(JSONObject())
                val recorded = server.takeRequest()
                assertEquals("android", recorded.getHeader("x-nr-client-platform"))
                assertEquals("kotlin", recorded.getHeader("x-nr-client-language"))
                assertEquals("tr_android_1", recorded.getHeader("x-nr-trace-id"))
                assertEquals("sess_android_1", recorded.getHeader("x-nr-session-id"))

                // Trace headers extraction
                val extracted = NRouterAndroid.extractTraceHeaders(resp.meta)
                assertEquals("req_android_999", extracted["x-nr-request-id"])

                val headerMap = mapOf(
                    "x-nr-request-id" to "req_2",
                    "x-nr-trace-id" to "tr_2",
                    "x-nr-session-id" to "sess_2",
                    "foo" to "bar"
                )
                val extractedMap = NRouterAndroid.extractTraceHeaders(headerMap)
                assertEquals(3, extractedMap.size)
                assertEquals("req_2", extractedMap["x-nr-request-id"])
                assertEquals("tr_2", extractedMap["x-nr-trace-id"])
                assertEquals("sess_2", extractedMap["x-nr-session-id"])

                // Trace context injection
                val injected = NRouterAndroid.withTraceContext(mapOf("orig" to "1"), "tr_3", "sess_3")
                assertEquals("1", injected["orig"])
                assertEquals("tr_3", injected["x-nr-trace-id"])
                assertEquals("sess_3", injected["x-nr-session-id"])

                assertFailsWith<IllegalArgumentException> {
                    NRouterAndroid.withTraceContext(emptyMap(), "bad\r\ntrace", "sess")
                }
            } finally {
                server.shutdown()
            }
        }
    }

    // AUTO-55, COST-16, COST-50, AUTO-14, AUTO-70
    @Test
    fun `Android wrapper exposes nrouter auto headers and error codes via core delegation`() = runBlocking {
        val server = MockWebServer().also { it.start() }
        try {
            val client = NRouterAndroid.create(
                context,
                apiKey = "sk-nrouter-test",
                baseURL = server.url("/v1").toString(),
            )

            server.enqueue(
                MockResponse()
                    .setResponseCode(200)
                    .setHeader("content-type", "application/json")
                    .setHeader("x-nr-request-id", "req_android_auto_1")
                    .setHeader("x-nr-model", "gpt-4o-mini")
                    .setHeader("x-nr-routing", "fallback:1")
                    .setHeader("x-nr-attempts", "2")
                    .setHeader("x-nr-funding-source", "credits")
                    .setBody("""{"id":"chatcmpl-android-auto","model":"gpt-4o-mini","choices":[]}"""),
            )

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
            assertEquals("android", recorded.getHeader("x-nr-client-platform"))
            val sent = JSONObject(recorded.body.readUtf8())
            assertEquals("nrouter/auto", sent.getString("model"))
            assertEquals("cost", sent.getString("nrouter_optimize"))
            assertEquals("low", sent.getString("nrouter_cost_band"))
            assertEquals("gpt-4o-mini", sent.getJSONArray("nrouter_fallbacks").getString(0))

            assertEquals("req_android_auto_1", resp.meta.requestId)
            assertEquals("gpt-4o-mini", resp.meta.model)
            assertEquals("fallback:1", resp.meta.routing)
            assertEquals(2L, resp.meta.attempts)
            assertEquals("credits", resp.meta.fundingSource)

            server.enqueue(
                MockResponse()
                    .setResponseCode(400)
                    .setHeader("content-type", "application/json")
                    .setHeader("x-nr-request-id", "req_android_auto_err_1")
                    .setBody("""{"error":{"code":"cost_band_unsatisfiable","type":"invalid_request_error","message":"no eligible model fits cost band low"}}"""),
            )
            val costBandErr = assertFailsWith<NRouterError.Request> {
                client.chatCompletions(
                    JSONObject()
                        .put("model", "nrouter/auto")
                        .put("nrouter_optimize", "cost")
                        .put("nrouter_cost_band", "low"),
                )
            }
            assertEquals("cost_band_unsatisfiable", costBandErr.body?.code)
            assertEquals(400, costBandErr.body?.status)
            assertEquals("req_android_auto_err_1", costBandErr.requestId)
            assertFalse(costBandErr.isRetryable)
            assertEquals("Request failed. Please try again.", NRouterAndroid.formatUserMessage(costBandErr))
            assertTrue(NRouterAndroid.formatDiagnosticMessage(costBandErr).contains("cost_band_unsatisfiable"))

            server.enqueue(
                MockResponse()
                    .setResponseCode(400)
                    .setHeader("content-type", "application/json")
                    .setHeader("x-nr-request-id", "req_android_auto_err_2")
                    .setBody("""{"error":{"code":"image_input_unsupported","type":"invalid_request_error","message":"selected model does not support image input"}}"""),
            )
            val imageErr = assertFailsWith<NRouterError.Request> {
                client.chatCompletions(JSONObject().put("model", "nrouter/auto"))
            }
            assertEquals("image_input_unsupported", imageErr.body?.code)
            assertEquals(400, imageErr.body?.status)
            assertFalse(imageErr.isRetryable)

            server.enqueue(
                MockResponse()
                    .setResponseCode(409)
                    .setHeader("content-type", "application/json")
                    .setHeader("x-nr-request-id", "req_android_auto_err_3")
                    .setBody("""{"error":{"code":"byok_credential_unavailable","type":"conflict_error","message":"byok credential unavailable for provider"}}"""),
            )
            val byokErr = assertFailsWith<NRouterError.Other> {
                client.chatCompletions(JSONObject().put("model", "nrouter/auto"))
            }
            assertEquals("byok_credential_unavailable", byokErr.body?.code)
            assertEquals(409, byokErr.body?.status)
            assertFalse(byokErr.isRetryable)
            assertTrue(NRouterAndroid.formatDiagnosticMessage(byokErr).contains("byok_credential_unavailable"))
        } finally {
            server.shutdown()
        }
    }

    @Test
    fun `Android redactKeys masks Bearer tokens and JWTs idempotently`() {
        val jwt = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
        val raw = "Authorization: Bearer abcDEF_123.456~+/== alt=bearer lower_99 jwt=$jwt key=sk-nrouter-SECRET123456"
        val redacted = NRouterAndroid.redactKeys(raw)
        assertFalse(redacted.contains("abcDEF_123"), redacted)
        assertFalse(redacted.contains("lower_99"), redacted)
        assertFalse(redacted.contains("eyJhbGciOi"), redacted)
        assertFalse(redacted.contains("SECRET123456"), redacted)
        assertTrue(redacted.contains("Authorization: Bearer [REDACTED]"), redacted)
        assertTrue(redacted.contains("alt=Bearer [REDACTED]"), redacted)
        assertTrue(redacted.contains("jwt=[REDACTED_JWT]"), redacted)
        assertTrue(redacted.contains("key=sk-nrouter-***"), redacted)
        assertEquals(redacted, NRouterAndroid.redactKeys(redacted))

        val cfg = NRouterError.Configuration(raw)
        assertFalse(cfg.message.orEmpty().contains("abcDEF_123"))
        assertFalse(cfg.message.orEmpty().contains("eyJhbGciOi"))
        assertFalse(NRouterAndroid.formatDiagnosticMessage(cfg).contains("eyJhbGciOi"))
    }

    @Test
    fun `Android client model rejects traversal and injection before network IO`() = runBlocking {
        val server = MockWebServer().also { it.start() }
        try {
            val client = NRouterAndroid.create(
                context,
                apiKey = "sk-nrouter-test",
                baseURL = server.url("/v1").toString(),
            )
            for (bad in listOf(
                "",
                "  ",
                ".",
                "..",
                "openai/../secret",
                "openai/%2e%2e/admin",
                "openai/%2f/admin",
                "openai/gpt?x=1",
                "openai/gpt#frag",
            )) {
                assertFailsWith<NRouterError.Configuration>("expected rejection for '$bad'") {
                    client.model(bad)
                }
            }
            assertEquals(0, server.requestCount)

            server.enqueue(
                MockResponse()
                    .setResponseCode(200)
                    .setHeader("content-type", "application/json")
                    .setBody("""{"id":"openai/gpt-5.4-nano","object":"model","created":0,"owned_by":"nrouter"}"""),
            )
            client.model("openai/gpt-5.4-nano")
            assertEquals("/v1/models/openai/gpt-5.4-nano", server.takeRequest().path)
        } finally {
            server.shutdown()
        }
    }

    @Test
    fun `Android exposes response cache bypass and typed extra_body option builder`() {
        val bypassMeta = ai.nrouter.sdk.NRouterResponseMeta.fromLookup { name ->
            if (name == "x-nr-response-cache") "bypass" else null
        }
        assertEquals("bypass", bypassMeta.responseCache)
        assertTrue(bypassMeta.isCacheBypass)
        assertFalse(bypassMeta.isCacheHit)
        assertFalse(bypassMeta.isCacheMiss)

        val extra = NRouterAndroid.buildExtraBody(
            NRouterFeatureOptions(
                cache = false,
                optimize = "balanced",
                guardrails = listOf("pii-redact"),
                host = "openai",
            )
        )
        assertEquals(false, extra["nrouter_cache"])
        assertEquals("balanced", extra["nrouter_optimize"])
        assertEquals(listOf("pii-redact"), extra["nrouter_guardrails"])
        assertEquals("openai", extra["nrouter_host"])
    }

    @Test
    fun `Android re-exports GuardrailStatus and distinguishes guardrail unavailable service errors`() {
        assertEquals(
            listOf("none", "monitor", "redacted", "pass", "partial", "blocked", "unavailable"),
            GuardrailStatus.VALUES,
        )
        for (token in GuardrailStatus.VALUES) {
            val meta = ai.nrouter.sdk.NRouterResponseMeta.fromLookup { if (it == "x-nr-guardrails") token else null }
            assertEquals(token, meta.guardrails)
        }

        val blocked = NRouterError.fromCode(
            ai.nrouter.sdk.NRouterErrorBody(
                message = "blocked by guardrail",
                code = "guardrail_blocked",
                status = 400,
                guardrails = GuardrailStatus.BLOCKED,
            ),
        )
        assertTrue(blocked is NRouterError.GuardrailBlocked)
        assertEquals("Request blocked by safety guardrails.", NRouterAndroid.formatUserMessage(blocked))

        val guardrailUnavailable = NRouterError.fromCode(
            ai.nrouter.sdk.NRouterErrorBody(
                message = "guardrail check temporarily unavailable",
                code = "service_unavailable",
                status = 503,
                guardrails = GuardrailStatus.UNAVAILABLE,
            ),
        )
        assertTrue(guardrailUnavailable is NRouterError.Service)
        val unavailableMsg = NRouterAndroid.formatUserMessage(guardrailUnavailable)
        assertTrue(unavailableMsg.contains("guardrails", ignoreCase = true), unavailableMsg)
        assertTrue(unavailableMsg.contains("retry", ignoreCase = true), unavailableMsg)

        val genericService = NRouterError.fromCode(
            ai.nrouter.sdk.NRouterErrorBody(
                message = "upstream unavailable",
                code = "service_unavailable",
                status = 503,
            ),
        )
        assertEquals("Service temporarily unavailable. Please retry shortly.", NRouterAndroid.formatUserMessage(genericService))
    }

    @Test
    fun `Android re-exports CompressionStatus closed four tokens`() {
        assertEquals(
            listOf("applied", "not_requested", "off", "skipped"),
            CompressionStatus.VALUES,
        )
        for (token in CompressionStatus.VALUES) {
            val meta = ai.nrouter.sdk.NRouterResponseMeta.fromLookup { if (it == "x-nr-compression") token else null }
            assertEquals(token, meta.compression)
            assertEquals(token, meta.compressionStatus)
        }
        assertNull(CompressionStatus.parse("Applied"))
        assertNull(CompressionStatus.parse("unknown"))
    }

    @Test
    fun `Android formatUserMessage handles new OWED_TO_SPEC codes and buildExtraBody maps nrouter_tags`() {
        val sso = NRouterError.fromCode(
            ai.nrouter.sdk.NRouterErrorBody("sso required", code = "company_sign_in_required", status = 401),
        )
        assertTrue(sso is NRouterError.Authentication)
        assertTrue(NRouterAndroid.formatUserMessage(sso).contains("SSO", ignoreCase = true))

        val timeout = NRouterError.fromCode(
            ai.nrouter.sdk.NRouterErrorBody("timed out", code = "timeout", status = 504),
        )
        assertFalse(timeout.isRetryable)
        assertTrue(NRouterAndroid.formatUserMessage(timeout).contains("timed out", ignoreCase = true))

        val maint = NRouterError.fromCode(
            ai.nrouter.sdk.NRouterErrorBody("maintenance", code = "platform_maintenance", status = 503),
        )
        assertTrue(maint.isRetryable)
        assertTrue(NRouterAndroid.formatUserMessage(maint).contains("maintenance", ignoreCase = true))

        val extra = NRouterAndroid.buildExtraBody(
            NRouterFeatureOptions(tags = mapOf("env" to "prod")),
        )
        assertEquals(mapOf("env" to "prod"), extra["nrouter_tags"])
    }

    @Test
    fun `Android create forwards x-nr-trace and x-nr-trace-stages to Kotlin client`() {
        runBlocking {
            assertEquals("x-nr-trace", NRouterAndroid.TRACE_HEADER)
            assertEquals("x-nr-trace-stages", NRouterAndroid.TRACE_STAGES_HEADER)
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
                val client = NRouterAndroid.create(
                    context,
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

                assertFailsWith<IllegalArgumentException> {
                    NRouterAndroid.create(
                        context,
                        apiKey = "sk-nrouter-test",
                        baseURL = server.url("/v1").toString(),
                        trace = "invalid",
                    )
                }
            } finally {
                server.shutdown()
            }
        }
    }
}
