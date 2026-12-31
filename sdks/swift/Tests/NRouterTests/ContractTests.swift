import XCTest
@testable import NRouter

/// The gateway contract this SDK must keep, asserted against the values in
/// `spec/nrouter-sdk-spec.json`.
final class ContractTests: XCTestCase {

    func testConstantsMatchTheSpec() {
        XCTAssertEqual(NRouter.defaultBaseURL, "https://api.nrouter.ai/v1")
        XCTAssertEqual(NRouter.envKey, "NROUTER_API_KEY")
        XCTAssertEqual(NRouter.keyPrefix, "sk-nrouter-")
    }

    func testUsesMessagesWire() {
        XCTAssertTrue(NRouter.usesMessagesWire("claude-3-5-sonnet-20241022"))
        XCTAssertTrue(NRouter.usesMessagesWire("anthropic/claude-3-haiku"))
        XCTAssertTrue(NRouter.usesMessagesWire("my-model", provider: "anthropic"))
        XCTAssertFalse(NRouter.usesMessagesWire("gpt-4o"))
        XCTAssertFalse(NRouter.usesMessagesWire("meta-llama/llama-3"))
    }

    func testEverySpecHeaderIsRead() {
        let expected = [
            "x-nr-request-id", "x-nr-latency-ms", "x-nr-trace-id",
            "x-nr-request-cost", "x-nr-cost-status", "x-nr-model", "x-nr-host",
            "x-nr-input-tokens", "x-nr-output-tokens", "x-nr-total-tokens",
            "x-nr-cache-read-tokens", "x-nr-cache-write-tokens", "x-nr-limit-source",
            "x-nr-auth-reason", "x-nr-response-cache", "x-nr-response-cache-age",
            "x-nr-compression", "x-nr-routing", "x-nr-attempts", "x-nr-intent",
            "x-nr-budget-warning", "x-nr-guardrails", "x-nr-funding-source", "x-nr-byok-fallback", "x-nr-pot-fallback",
            "x-nr-allowance-reset", "x-nr-model-deprecated", "x-nr-deprecation-notice",
        ]
        XCTAssertEqual(NRouterResponseMeta.headerNames.count, expected.count)
        for name in expected {
            XCTAssertTrue(
                NRouterResponseMeta.headerNames.contains(name),
                "\(name) is not read by this SDK"
            )
        }
    }

    func testLatencyAndTraceReachTheMetadata() {
        // Both are advertised in headerNames, so both owe a real parse site.
        let headers = [
            "x-nr-latency-ms": "318",
            "x-nr-trace-id": "4bf92f3577b34da6a3ce929d0e0e4736",
        ]
        let meta = NRouterResponseMeta { headers[$0] }
        XCTAssertEqual(meta.latencyMs, 318)
        XCTAssertEqual(meta.traceID, "4bf92f3577b34da6a3ce929d0e0e4736")

        let byokMeta = NRouterResponseMeta { $0 == "x-nr-byok-fallback" ? "plan_inactive" : nil }
        XCTAssertEqual(byokMeta.byokFallback, "plan_inactive")

        let promoMeta = NRouterResponseMeta { $0 == "x-nr-funding-source" ? "promo" : nil }
        XCTAssertEqual(promoMeta.fundingSource, "promo")
        XCTAssertNil(promoMeta.potFallback)

        let hackMeta = NRouterResponseMeta { $0 == "x-nr-funding-source" ? "hack" : nil }
        XCTAssertEqual(hackMeta.fundingSource, "hack")
        XCTAssertNil(hackMeta.potFallback)

        let potFbHeaders = [
            "x-nr-funding-source": "credits",
            "x-nr-pot-fallback": "window_day",
            "x-nr-limit-source": "pot_window",
        ]
        let potFbMeta = NRouterResponseMeta { potFbHeaders[$0] }
        XCTAssertEqual(potFbMeta.fundingSource, "credits")
        XCTAssertEqual(potFbMeta.potFallback, "window_day")
        XCTAssertEqual(potFbMeta.limitSource, "pot_window")

        // Whole milliseconds only: a fractional or garbage value is a mangled
        // header, not a latency a caller should chart.
        for hostile in ["4.5", "not-a-number", ""] {
            let mangled = NRouterResponseMeta { $0 == "x-nr-latency-ms" ? hostile : nil }
            XCTAssertNil(mangled.latencyMs, "x-nr-latency-ms: \(hostile)")
        }
    }

    private func caseName(_ error: NRouterError) -> String {
        switch error {
        case .request: return "request"
        case .guardrailBlocked: return "guardrailBlocked"
        case .authentication: return "authentication"
        case .credit: return "credit"
        case .budgetExceeded: return "budgetExceeded"
        case .notFound: return "notFound"
        case .rateLimit: return "rateLimit"
        case .service: return "service"
        case .regionUnavailable: return "regionUnavailable"
        case .other: return "other"
        case .transport: return "transport"
        case .configuration: return "configuration"
        }
    }

    func testEachGatewayCodeMapsToItsCase() {
        let expected: [(String, String)] = [
            ("invalid_request", "request"),
            // nrouter/auto refusals: fix the body, never retry.
            ("cost_band_unsatisfiable", "request"),
            ("fallback_not_allowed", "request"),
            ("image_input_unsupported", "request"),
            ("guardrail_blocked", "guardrailBlocked"),
            ("invalid_api_key", "authentication"),
            ("insufficient_credits", "credit"),
            ("budget_exceeded", "budgetExceeded"),
            ("model_not_found", "notFound"),
            ("rate_limit_exceeded", "rateLimit"),
            ("repeated_failed_request", "rateLimit"),
            ("tpm_limit_exceeded", "rateLimit"),
            ("credit_check_failed", "service"),
            ("service_unavailable", "service"),
            ("rate_limit_unavailable", "service"),
            ("model_unavailable_in_region", "regionUnavailable"),
            ("model_unavailable_for_organization", "regionUnavailable"),
            ("organization_details_required", "regionUnavailable"),
            ("nrouter_unavailable_in_region", "regionUnavailable"),
            ("model_denied_by_org", "other"),
            ("model_denied_by_team", "other"),
            ("model_denied_by_key", "other"),
            // 403 key default host in "only" mode, $0 charged.
            ("model_not_on_key_host", "other"),
            ("host_not_allowed_for_key", "other"),
            ("byok_plan_required", "credit"),
            ("card_required", "credit"),
            ("insufficient_promo_credit", "credit"),
            ("insufficient_hack_credit", "credit"),
            ("pot_spend_limit_exceeded", "rateLimit"),
            ("pot_route_feature_unsupported", "request"),
            ("byok_fair_use_exceeded", "rateLimit"),
            ("byok_credential_rejected", "authentication"),
            ("byok_credential_unavailable", "other"),
            ("waf_method_not_allowed", "request"),
            ("waf_uri_too_long", "request"),
            ("waf_malformed_path", "request"),
            ("waf_malformed_headers", "request"),
            ("waf_ambiguous_length", "request"),
            ("waf_headers_too_large", "request"),
            ("waf_unsupported_media_type", "request"),
            ("waf_body_too_large", "request"),
            ("waf_body_too_complex", "request"),
            ("waf_body_read_timeout", "request"),
        ]
        for (code, want) in expected {
            let error = NRouterError.fromCode(NRouterErrorBody(message: "boom", code: code))
            XCTAssertEqual(caseName(error), want, "code \(code) mapped wrong")
        }
    }

    func testGuardrailMisconfigured422IsANonRetryableRequestError() {
        let error = NRouterError.fromCode(
            NRouterErrorBody(
                message: "guardrail rule 7f9c2a1e-0000-4000-8000-000000000001 is misconfigured; fix it in the dashboard",
                code: "guardrail_misconfigured",
                status: 422
            )
        )
        XCTAssertEqual(caseName(error), "request")
        XCTAssertEqual(error.body?.code, "guardrail_misconfigured")
        XCTAssertEqual(error.body?.status, 422)
        XCTAssertFalse(error.isRetryable)
    }

    func testCodeless422IsARequestError() {
        let error = NRouterError.fromCode(NRouterErrorBody(message: "x", status: 422))
        XCTAssertEqual(caseName(error), "request")
        XCTAssertFalse(error.isRetryable)
    }

    func testAFourZeroTwoCardRequiredIsACreditError() {
        let error = NRouterError.fromCode(
            NRouterErrorBody(
                message: "add a card to this organization's billing to use the API",
                code: "card_required",
                status: 402
            )
        )
        XCTAssertEqual(caseName(error), "credit")
    }

    func testPotRefusalsPreserveCodeStatusAndLimitSourcePotWindow() {
        for code in ["insufficient_promo_credit", "insufficient_hack_credit"] {
            let err = NRouterError.fromCode(
                NRouterErrorBody(message: "pot refused", code: code, status: 402)
            )
            XCTAssertEqual(caseName(err), "credit", code)
            XCTAssertEqual(err.body?.code, code)
            XCTAssertEqual(err.body?.status, 402)
            XCTAssertFalse(err.isRetryable, code)
        }

        let potMeta = NRouterResponseMeta { name in
            switch name {
            case "x-nr-request-id": return "req-pot-win-swift"
            case "x-nr-limit-source": return "pot_window"
            default: return nil
            }
        }
        let potBody = NRouter.errorBody(
            status: 429,
            payload: [
                "error": [
                    "message": "Daily promotional credit spend limit reached",
                    "type": "rate_limit_error",
                    "code": "pot_spend_limit_exceeded",
                ]
            ],
            meta: potMeta
        )
        let potErr = NRouterError.fromCode(potBody)
        XCTAssertEqual(caseName(potErr), "rateLimit")
        XCTAssertEqual(potErr.body?.code, "pot_spend_limit_exceeded")
        XCTAssertEqual(potErr.body?.status, 429)
        XCTAssertEqual(potErr.limitSource, "pot_window")
        XCTAssertEqual(potErr.body?.requestID, "req-pot-win-swift")
        XCTAssertTrue(potErr.isRetryable)
    }

    func testACodelessFourZeroTwoSeparatesBudgetFromShortfall() {
        // Two of the three 402s are budget ceilings, whose fix is the OPPOSITE
        // of a shortfall's.
        let budget = NRouterError.fromCode(
            NRouterErrorBody(message: "budget exceeded: spend 5.00", status: 402)
        )
        XCTAssertEqual(caseName(budget), "budgetExceeded")

        let shortfall = NRouterError.fromCode(
            NRouterErrorBody(message: "insufficient credits: 0.01 available", status: 402)
        )
        XCTAssertEqual(caseName(shortfall), "credit")

        let codedBudget = NRouterError.fromCode(
            NRouterErrorBody(
                message: "Key budget exceeded",
                code: "budget_exceeded",
                type: "budget_exceeded",
                status: 402,
                requestID: "req-budget-402",
                limitSource: "budget"
            )
        )
        XCTAssertEqual(caseName(codedBudget), "budgetExceeded")
        XCTAssertEqual(codedBudget.limitSource, "budget")
        XCTAssertFalse(codedBudget.isRetryable)
    }

    func testACodelessFourZeroFourIsOnlyModelNotFoundWhenItNamesAModel() {
        let model = NRouterError.fromCode(
            NRouterErrorBody(message: "model 'x' not found", status: 404)
        )
        XCTAssertEqual(caseName(model), "notFound")

        // A missing video job or MCP server is also a 404.
        let other = NRouterError.fromCode(
            NRouterErrorBody(message: "unknown video job", status: 404)
        )
        XCTAssertEqual(caseName(other), "other")
    }

    func testAnUnknownCodeIsNeverReclassified() {
        let error = NRouterError.fromCode(
            NRouterErrorBody(message: "boom", code: "some_future_code")
        )
        XCTAssertEqual(caseName(error), "other")
    }

    func testOnlyTransientFailuresAreRetryable() {
        for code in ["rate_limit_exceeded", "service_unavailable", "credit_check_failed", "rate_limit_unavailable"] {
            XCTAssertTrue(
                NRouterError.fromCode(NRouterErrorBody(message: "x", code: code)).isRetryable,
                "\(code) should be retryable"
            )
        }
        for code in [
            "invalid_request", "guardrail_blocked", "invalid_api_key",
            "insufficient_credits", "model_not_found",
        ] {
            XCTAssertFalse(
                NRouterError.fromCode(NRouterErrorBody(message: "x", code: code)).isRetryable,
                "\(code) must not be advertised as retryable"
            )
        }
        XCTAssertTrue(NRouterError.transport("dns").isRetryable)
        // A local configuration failure is PERMANENT. Marking it retryable
        // makes a caller's retry loop spin forever without ever sending.
        XCTAssertFalse(NRouterError.configuration("no key").isRetryable)
    }

    func testAnUnpricedResponseReportsNoCostRatherThanZero() {
        let meta = NRouterResponseMeta { name in
            switch name {
            case "x-nr-cost-status": return "unpriced"
            case "x-nr-request-id": return "req_1"
            default: return nil
            }
        }
        XCTAssertNil(meta.cost, "unpriced must not become a number")
        XCTAssertFalse(meta.isPriced)
        XCTAssertEqual(meta.requestID, "req_1")
    }

    func testAPricedResponseParsesItsNumbers() {
        let meta = NRouterResponseMeta { name in
            switch name {
            case "x-nr-request-cost": return "0.00042"
            case "x-nr-cost-status": return "exact"
            case "x-nr-input-tokens": return "11"
            case "x-nr-output-tokens": return "22"
            case "x-nr-response-cache": return "hit"
            case "x-nr-response-cache-age": return "7"
            default: return nil
            }
        }
        XCTAssertEqual(meta.cost, 0.00042)
        XCTAssertTrue(meta.isPriced)
        XCTAssertEqual(meta.inputTokens, 11)
        XCTAssertEqual(meta.outputTokens, 22)
        XCTAssertEqual(meta.responseCache, "hit")
        XCTAssertEqual(meta.responseCacheAge, 7)
    }

    func testAKeyWithoutThePrefixIsRefusedBeforeAnyRequest() throws {
        XCTAssertThrowsError(try NRouter.resolveAPIKey("sk-openai-nope"))
        XCTAssertEqual(try NRouter.resolveAPIKey("sk-nrouter-abc"), "sk-nrouter-abc")
        XCTAssertThrowsError(try NRouter(apiKey: "bad-key"))
    }

    func testTheErrorEnvelopeIsReadNestedOrBare() {
        let meta = NRouterResponseMeta()
        let nested = NRouter.errorBody(
            status: 429,
            payload: ["error": ["message": "slow down", "code": "tpm_limit_exceeded"]],
            meta: meta
        )
        XCTAssertEqual(nested.code, "tpm_limit_exceeded")
        XCTAssertEqual(nested.message, "slow down")

        // A proxy that unwraps the envelope must not downgrade a typed error.
        let bare = NRouter.errorBody(
            status: 429,
            payload: ["message": "slow down", "code": "tpm_limit_exceeded"],
            meta: meta
        )
        XCTAssertEqual(bare.code, "tpm_limit_exceeded")
    }

    func testACodelessFourHundredIsSplitOnTheMessage() {
        // The gateway's MAIN error path emits {"error":{"type","message"}} with
        // no code, so this is the ordinary shape. Calling every codeless 400 a
        // request error makes .guardrailBlocked unreachable.
        let guardrail = NRouterError.fromCode(
            NRouterErrorBody(message: "blocked by guardrail 'pii'", status: 400)
        )
        XCTAssertEqual(caseName(guardrail), "guardrailBlocked")

        let malformed = NRouterError.fromCode(
            NRouterErrorBody(message: "invalid request: messages must be an array", status: 400)
        )
        XCTAssertEqual(caseName(malformed), "request")
    }

    func testACodeStillWinsOverTheStatus() {
        // The WAF and upstream passthrough DO send a code; it must beat status,
        // which cannot separate the two 429s.
        let error = NRouterError.fromCode(
            NRouterErrorBody(message: "slow down", code: "tpm_limit_exceeded", status: 429)
        )
        XCTAssertEqual(caseName(error), "rateLimit")
        XCTAssertEqual(error.body?.code, "tpm_limit_exceeded")
    }

    func testTheRealGatewayEnvelopeClassifies() {
        // Byte-for-byte what GatewayError::into_response emits.
        let payload: [String: Any] = [
            "error": ["type": "gateway_error", "message": "blocked by guardrail 'pii'"]
        ]
        let body = NRouter.errorBody(status: 400, payload: payload, meta: NRouterResponseMeta())
        XCTAssertNil(body.code, "the gateway sends no code on this path")
        XCTAssertEqual(caseName(NRouterError.fromCode(body)), "guardrailBlocked")
    }

    func testMultipartBodyCarriesTheNamedFilePart() async throws {
        // The gateway requires multipart/form-data with a binary `file` part
        // here; sent as JSON the endpoint is unreachable, which is what the
        // generic post(_:_:) helper would have done. Capture the REAL request
        // the SDK builds — asserting on a body the test rebuilt itself would
        // pass no matter what the SDK sent.
        StubProtocol.captured = nil
        StubProtocol.response = (
            200,
            ["content-type": "application/json"],
            Data(#"{"text":"hello"}"#.utf8)
        )
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [StubProtocol.self]
        let client = try NRouter(apiKey: "sk-nrouter-test", session: URLSession(configuration: config))

        let result = try await client.audioTranscriptions(
            file: Data("fake-audio".utf8),
            fileName: "speech.mp3",
            fields: ["model": "whisper-1"]
        )

        let request = try XCTUnwrap(StubProtocol.captured)
        let contentType = try XCTUnwrap(request.value(forHTTPHeaderField: "Content-Type"))
        XCTAssertTrue(contentType.hasPrefix("multipart/form-data; boundary="), contentType)

        let body = String(data: try XCTUnwrap(StubProtocol.capturedBody), encoding: .utf8) ?? ""
        XCTAssertTrue(body.contains(#"name="file""#), "no file part: \(body)")
        // The extension is load-bearing: providers pick their decoder from it.
        XCTAssertTrue(body.contains("speech.mp3"), "file name not sent: \(body)")
        XCTAssertTrue(body.contains(#"name="model""#), "no model field: \(body)")
        XCTAssertTrue(body.contains("fake-audio"), "file bytes not sent")
        XCTAssertEqual(result.body["text"] as? String, "hello")
    }

    func testMessagesStreamYieldsAnthropicDeltaAndForcesStreamTrue() async throws {
        StubProtocol.captured = nil
        StubProtocol.response = (
            200,
            ["content-type": "text/event-stream", "x-nr-request-id": "req_stream"],
            Data(
                (
                    "event: content_block_delta\n" +
                    "data: {\"type\":\"content_block_delta\",\"delta\":{\"type\":\"text_delta\",\"text\":\"Claude\"}}\n\n" +
                    "event: message_stop\n" +
                    "data: {\"type\":\"message_stop\"}\n\n"
                ).utf8
            )
        )
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [StubProtocol.self]
        let client = try NRouter(apiKey: "sk-nrouter-test", session: URLSession(configuration: config))
        let original: [String: Any] = ["model": "claude"]

        let response = try await client.messagesStream(original)
        var chunks: [NRouter.StreamChunk] = []
        for try await chunk in response.chunks { chunks.append(chunk) }

        XCTAssertEqual(chunks.map(\.delta).joined(), "Claude")
        XCTAssertEqual(response.meta.requestID, "req_stream")
        XCTAssertNil(original["stream"], "the helper must not mutate the caller's dictionary")
        let sent = try JSONSerialization.jsonObject(with: XCTUnwrap(StubProtocol.capturedBody))
            as? [String: Any]
        XCTAssertEqual(sent?["stream"] as? Bool, true)
    }

    // covers: SDK-10, SDK-12
    func testStreamGuardrailEventThrowsTypedFailure() async throws {
        StubProtocol.response = (
            200,
            ["content-type": "text/event-stream", "x-nr-request-id": "req_blocked"],
            Data(
                "event: error\ndata: {\"error\":{\"type\":\"guardrail_blocked\",\"message\":\"the response was withheld by an output guardrail\"}}\n\n".utf8
            )
        )
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [StubProtocol.self]
        let client = try NRouter(apiKey: "sk-nrouter-test", session: URLSession(configuration: config))
        let response = try await client.messagesStream([:])

        do {
            for try await _ in response.chunks {}
            XCTFail("an in-band guardrail error must not end as a clean stream")
        } catch let NRouterError.guardrailBlocked(body) {
            XCTAssertEqual(body.code, "guardrail_blocked")
            XCTAssertEqual(body.requestID, "req_blocked")
        }
    }

    // covers: spec errors.guardrail_misconfigured — a type-only stream error frame
    // keeps the code and types as a non-retryable request error.
    func testStreamTypeOnlyGuardrailMisconfiguredFrameIsARequestError() async throws {
        StubProtocol.response = (
            200,
            ["content-type": "text/event-stream", "x-nr-request-id": "req_stream_misconfigured"],
            Data(
                "event: error\ndata: {\"error\":{\"type\":\"guardrail_misconfigured\",\"message\":\"guardrail rule 7f9c2a1e-0000-4000-8000-000000000001 is misconfigured; fix it in the dashboard\"}}\n\n".utf8
            )
        )
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [StubProtocol.self]
        let client = try NRouter(apiKey: "sk-nrouter-test", session: URLSession(configuration: config))
        let response = try await client.chatCompletionsStream(["model": "nrouter/auto"])

        do {
            for try await _ in response.chunks {}
            XCTFail("an in-band guardrail_misconfigured error must not end as a clean stream")
        } catch let error as NRouterError {
            XCTAssertEqual(caseName(error), "request")
            XCTAssertEqual(error.body?.code, "guardrail_misconfigured")
            XCTAssertEqual(error.body?.requestID, "req_stream_misconfigured")
            XCTAssertFalse(error.isRetryable)
        }
    }

    func testStreamHandlesKeepaliveCrBoundariesAndTrailingEvent() async throws {
        StubProtocol.response = (
            200,
            ["content-type": "text/event-stream", "x-nr-request-id": "req_stream_robust"],
            Data(
                (
                    ": keep-alive\r\r" +
                    "data: ping\r\r" +
                    "data: {\"choices\":[{\"delta\":{\"content\":\"  def foo():\"}}]}\n\n" +
                    "data: [DONE]"
                ).utf8
            )
        )
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [StubProtocol.self]
        let client = try NRouter(apiKey: "sk-nrouter-test", session: URLSession(configuration: config))
        let response = try await client.chatCompletionsStream([:])
        var chunks: [NRouter.StreamChunk] = []
        for try await chunk in response.chunks { chunks.append(chunk) }

        XCTAssertEqual(chunks.count, 1)
        XCTAssertEqual(chunks[0].delta, "  def foo():")
    }

    func testCancellingBufferedCallStopsURLSessionTask() async throws {
        StubProtocol.hangs = true
        StubProtocol.stopped = false
        defer { StubProtocol.hangs = false }
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [StubProtocol.self]
        let client = try NRouter(apiKey: "sk-nrouter-test", session: URLSession(configuration: config))
        let task = Task { try await client.chatCompletions(["model": "m"]) }
        try await Task.sleep(for: .milliseconds(100))
        task.cancel()
        _ = await task.result
        try await Task.sleep(for: .milliseconds(100))
        XCTAssertTrue(StubProtocol.stopped, "cancellation did not stop the billed URLSession task")
    }

    func testNoRenderingOfTheClientPrintsTheAPIKey() throws {
        // A struct reflects its stored properties, so print(), dump() and the
        // debugger all show `apiKey` unless all three protocols are supplied.
        // That is a credential leak from an ordinary log line (Rule #5).
        let client = try NRouter(apiKey: "sk-nrouter-SECRET123")

        let described = String(describing: client)
        let debugged = String(reflecting: client)
        var dumped = ""
        dump(client, to: &dumped)

        for (label, rendered) in [
            ("description", described), ("debugDescription", debugged), ("dump", dumped),
        ] {
            XCTAssertFalse(
                rendered.contains("SECRET123"),
                "the api key leaked into \(label): \(rendered)"
            )
        }
        XCTAssertTrue(described.contains("sk-nrouter-...T123"), described)
    }

    func testMultipartEscapesHostileFilenames() async throws {
        // A Unix filename may contain a quote, and CR/LF would end the header
        // line early — letting a chosen filename inject extra multipart parts.
        StubProtocol.captured = nil
        StubProtocol.response = (200, ["content-type": "application/json"], Data("{}".utf8))
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [StubProtocol.self]
        let client = try NRouter(
            apiKey: "sk-nrouter-test",
            session: URLSession(configuration: config)
        )

        _ = try await client.audioTranscriptions(
            file: Data("x".utf8),
            fileName: "eeee\"\r\nContent-Disposition: form-data; name=\"injected\"\r\n\r\nowned\r\n--x.mp3",
            fields: [:]
        )

        let body = String(
            data: try XCTUnwrap(StubProtocol.capturedBody), encoding: .utf8
        ) ?? ""
        XCTAssertFalse(
            body.contains("name=\"injected\""),
            "a filename injected a multipart part: \(body)"
        )
        // The quote survives, escaped, rather than terminating the parameter.
        XCTAssertTrue(body.contains("\\\""), body)
    }

    func testMultipartRejectsHeaderInjectionThroughBoundary() async throws {
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [StubProtocol.self]
        let client = try NRouter(
            apiKey: "sk-nrouter-test",
            session: URLSession(configuration: config)
        )

        do {
            _ = try await client.multipart(
                "/audio/transcriptions",
                file: Data("audio".utf8),
                fileName: "speech.mp3",
                boundary: "safe\r\nX-Injected: true"
            )
            XCTFail("a boundary containing CR/LF reached URLSession")
        } catch let NRouterError.configuration(message) {
            XCTAssertTrue(message.contains("boundary"), message)
        } catch {
            XCTFail("wrong error for hostile multipart boundary: \(error)")
        }
    }

    func testANonJSONOrMalformedTwoHundredIsAFailure() async throws {
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [StubProtocol.self]
        let client = try NRouter(
            apiKey: "sk-nrouter-test",
            session: URLSession(configuration: config)
        )

        // /v1/audio/speech returns audio. Parsed as JSON it becomes [:] — the
        // caller is billed and receives nothing while the call reports 200.
        StubProtocol.response = (200, ["content-type": "audio/mpeg"], Data("ID3binary".utf8))
        do {
            _ = try await client.post("/audio/speech", [:])
            XCTFail("a non-JSON 2xx reported success")
        } catch let error as NRouterError {
            XCTAssertTrue(error.errorDescription?.contains("bytes(_:_:)") == true,
                          error.errorDescription ?? "")
        }

        // Truncated mid-stream, on a request that WAS billed.
        StubProtocol.response = (
            200, ["content-type": "application/json"], Data(#"{"choices":[{"#.utf8)
        )
        do {
            _ = try await client.chatCompletions([:])
            XCTFail("a malformed JSON 2xx reported success")
        } catch let error as NRouterError {
            XCTAssertTrue(error.errorDescription?.contains("billed") == true,
                          error.errorDescription ?? "")
        }
    }

    func testBytesReturnsTheRawBodyANonJSONEndpointSent() async throws {
        StubProtocol.response = (200, ["content-type": "audio/mpeg"], Data("binary-audio".utf8))
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [StubProtocol.self]
        let client = try NRouter(
            apiKey: "sk-nrouter-test",
            session: URLSession(configuration: config)
        )
        let raw = try await client.bytes("/audio/speech", [:])
        XCTAssertEqual(String(data: raw.data, encoding: .utf8), "binary-audio")
        XCTAssertEqual(raw.statusCode, 200)

        // GET bytes without body
        let rawGet = try await client.bytes("/videos/123/content")
        XCTAssertEqual(rawGet.statusCode, 200)
    }

    func testAllRemainingEndpoints() async throws {
        StubProtocol.response = (200, ["content-type": "application/json"], Data(#"{"status":"ok"}"#.utf8))
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [StubProtocol.self]
        let client = try NRouter(
            apiKey: "sk-nrouter-test",
            session: URLSession(configuration: config)
        )

        _ = try await client.completions(["model": "legacy"])
        XCTAssertEqual(StubProtocol.captured?.url?.path, "/v1/completions")

        _ = try await client.imagesGenerations(["model": "image-1"])
        XCTAssertEqual(StubProtocol.captured?.url?.path, "/v1/images/generations")

        _ = try await client.countTokens(["model": "claude-sonnet", "messages": []])
        XCTAssertEqual(StubProtocol.captured?.url?.path, "/v1/messages/count_tokens")

        _ = try await client.model("provider/model one")
        XCTAssertEqual(URLComponents(url: StubProtocol.captured!.url!, resolvingAgainstBaseURL: false)?.percentEncodedPath, "/v1/models/provider/model%20one")

        _ = try await client.createVideo(["model": "video-1", "prompt": "ocean"])
        XCTAssertEqual(StubProtocol.captured?.url?.path, "/v1/videos")

        _ = try await client.retrieveVideo("video/one")
        XCTAssertEqual(URLComponents(url: StubProtocol.captured!.url!, resolvingAgainstBaseURL: false)?.percentEncodedPath, "/v1/videos/video%2Fone")

        StubProtocol.response = (200, ["content-type": "audio/mpeg"], Data("audio".utf8))
        _ = try await client.audioSpeech(["model": "tts-1", "input": "hi"])
        XCTAssertEqual(StubProtocol.captured?.url?.path, "/v1/audio/speech")

        StubProtocol.response = (200, ["content-type": "video/mp4"], Data("video".utf8))
        _ = try await client.downloadVideoContent("video/one")
        XCTAssertEqual(URLComponents(url: StubProtocol.captured!.url!, resolvingAgainstBaseURL: false)?.percentEncodedPath, "/v1/videos/video%2Fone/content")

        StubProtocol.response = (200, ["content-type": "application/json"], Data(#"{"status":"ok"}"#.utf8))

        _ = try await client.embeddings(["model": "text-embedding-3", "input": "hi"])
        XCTAssertEqual(StubProtocol.captured?.url?.path, "/v1/embeddings")

        _ = try await client.decisions(["model": "google/gemini-decision-1", "input": "hi", "questions": [:]])
        XCTAssertEqual(StubProtocol.captured?.url?.path, "/v1/decisions")

        _ = try await client.messages(["model": "claude-sonnet", "messages": []])
        XCTAssertEqual(StubProtocol.captured?.url?.path, "/v1/messages")

        _ = try await client.responses(["model": "gpt-4o", "input": "hi"])
        XCTAssertEqual(StubProtocol.captured?.url?.path, "/v1/responses")

        _ = try await client.models()
        XCTAssertEqual(StubProtocol.captured?.url?.path, "/v1/models")

        _ = try await client.get("/custom-get")
        XCTAssertEqual(StubProtocol.captured?.url?.path, "/v1/custom-get")

        _ = try await client.audioTranslations(file: Data("speech".utf8), fileName: "speech.mp3")
        XCTAssertEqual(StubProtocol.captured?.url?.path, "/v1/audio/translations")
    }

    func testBytesErrorPathThrowsTypedError() async throws {
        StubProtocol.response = (
            402,
            ["content-type": "application/json"],
            Data(#"{"error":{"code":"insufficient_credits","message":"out of credits"}}"#.utf8)
        )
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [StubProtocol.self]
        let client = try NRouter(
            apiKey: "sk-nrouter-test",
            session: URLSession(configuration: config)
        )

        do {
            _ = try await client.bytes("/audio/speech", [:])
            XCTFail("bytes did not throw on 402")
        } catch let error as NRouterError {
            if case .credit(let body) = error {
                XCTAssertEqual(body.code, "insufficient_credits")
            } else {
                XCTFail("wrong error case: \(error)")
            }
        }
    }

    func testResponseMetaAllFieldsAndDebugDescription() {
        let headers: [String: String] = [
            "x-nr-request-id": "req-123",
            "x-nr-request-cost": "0.005",
            "x-nr-cost-status": "exact",
            "x-nr-model": "gpt-4o",
            "x-nr-input-tokens": "10",
            "x-nr-output-tokens": "20",
            "x-nr-total-tokens": "30",
            "x-nr-cache-read-tokens": "5",
            "x-nr-cache-write-tokens": "2",
            "x-nr-limit-source": "key",
            "x-nr-auth-reason": "active",
            "x-nr-response-cache": "hit",
            "x-nr-response-cache-age": "60",
            "x-nr-compression": "applied",
            "x-nr-routing": "fallback:1",
            "x-nr-attempts": "2",
            "x-nr-budget-warning": "org soft_budget 80.00/100.00",
            "x-nr-guardrails": "pass",
        ]
        let http = HTTPURLResponse(
            url: URL(string: "https://api.nrouter.ai/v1/chat/completions")!,
            statusCode: 200,
            httpVersion: "HTTP/1.1",
            headerFields: headers
        )!
        let meta = NRouterResponseMeta(response: http)
        XCTAssertEqual(meta.requestID, "req-123")
        XCTAssertEqual(meta.cost, 0.005)
        XCTAssertEqual(meta.costStatus, "exact")
        XCTAssertEqual(meta.model, "gpt-4o")
        XCTAssertEqual(meta.inputTokens, 10)
        XCTAssertEqual(meta.outputTokens, 20)
        XCTAssertEqual(meta.totalTokens, 30)
        XCTAssertEqual(meta.cacheReadTokens, 5)
        XCTAssertEqual(meta.cacheWriteTokens, 2)
        XCTAssertEqual(meta.limitSource, "key")
        XCTAssertEqual(meta.authReason, "active")
        XCTAssertEqual(meta.responseCache, "hit")
        XCTAssertEqual(meta.responseCacheAge, 60)
        XCTAssertEqual(meta.compression, "applied")
        XCTAssertEqual(meta.routing, "fallback:1")
        XCTAssertEqual(meta.attempts, 2)
        XCTAssertEqual(meta.budgetWarning, "org soft_budget 80.00/100.00")
        XCTAssertEqual(meta.guardrails, "pass")
        XCTAssertTrue(meta.isPriced)
    }

    func testCompressionRoutingAndAttemptsParsedAndOptional() {
        let present = NRouterResponseMeta { name in
            switch name {
            case "x-nr-compression": return "applied"
            case "x-nr-routing": return "direct"
            case "x-nr-attempts": return "1"
            default: return nil
            }
        }
        XCTAssertEqual(present.compression, "applied")
        XCTAssertEqual(present.routing, "direct")
        XCTAssertEqual(present.attempts, 1)

        let absent = NRouterResponseMeta { _ in nil }
        XCTAssertNil(absent.compression)
        XCTAssertNil(absent.routing)
        XCTAssertNil(absent.attempts)
    }

    func testBaseURLTrailingSlashIsNormalised() throws {
        let client = try NRouter(apiKey: "sk-nrouter-abc", baseURL: "https://api.nrouter.ai/v1/")
        XCTAssertEqual(client.baseURL, "https://api.nrouter.ai/v1")
    }

    func testCleartextIsLimitedToLoopbackAndRejectsCredentials() {
        for allowed in [
            "http://127.0.0.1:4000/v1",
            "http://[::1]:4000/v1",
            "http://localhost:4000/v1",
            "https://api.nrouter.ai/v1",
        ] {
            XCTAssertNoThrow(try NRouter.validateGatewayBaseURL(allowed))
        }

        for refused in [
            "http://api.nrouter.ai/v1",
            "http://192.0.2.10:4000/v1",
            "ftp://127.0.0.1/v1",
            "https://user:pass@api.nrouter.ai/v1",
            "not-a-url",
        ] {
            XCTAssertThrowsError(try NRouter.validateGatewayBaseURL(refused))
        }
    }

    // MARK: - Transport deadlines

    func testDefaultTimeoutsAreDeclaredAndWiredIntoTheDefaultSessions() {
        // The VALUES, so a silent change to any of them is a failing test.
        XCTAssertEqual(NRouter.defaultRequestTimeout, 180)
        XCTAssertEqual(NRouter.defaultResourceTimeout, 600)
        XCTAssertEqual(NRouter.defaultStreamingResourceTimeout, 86_400)

        // ...and that they reach the sessions. A constant nobody wires in is
        // decoration, and this SDK shipped `URLSession.shared` for exactly as
        // long as nothing asserted otherwise.
        let buffered = NRouter.makeDefaultSession().configuration
        XCTAssertEqual(buffered.timeoutIntervalForRequest, NRouter.defaultRequestTimeout)
        XCTAssertEqual(buffered.timeoutIntervalForResource, NRouter.defaultResourceTimeout)

        let streaming = NRouter.makeDefaultStreamingSession().configuration
        XCTAssertEqual(streaming.timeoutIntervalForRequest, NRouter.defaultRequestTimeout)
        XCTAssertEqual(
            streaming.timeoutIntervalForResource,
            NRouter.defaultStreamingResourceTimeout
        )

        // The two defaults this SDK deliberately left behind: `URLSession.shared`
        // carries a 60 s request timeout — below the gateway's own worst honest
        // case, so it aborted requests the gateway went on to bill — and a
        // seven-day resource timeout, which is not a bound.
        XCTAssertNotEqual(buffered.timeoutIntervalForRequest, 60)
        XCTAssertNotEqual(buffered.timeoutIntervalForResource, 7 * 24 * 60 * 60)
    }

    func testTheDefaultDeadlineReachesTheOutgoingRequest() async throws {
        // `URLRequest(url:)` starts at Foundation's 60 s and a request-level
        // timeout wins over the session configuration, so a session carrying
        // 180 s proves nothing on its own — the number has to arrive on the
        // request. Injecting a session whose configuration says 180 and reading
        // it back off the captured request is what proves the copy happens.
        StubProtocol.captured = nil
        StubProtocol.response = (200, ["content-type": "application/json"], Data("{}".utf8))
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [StubProtocol.self]
        config.timeoutIntervalForRequest = NRouter.defaultRequestTimeout
        let client = try NRouter(
            apiKey: "sk-nrouter-test",
            session: URLSession(configuration: config)
        )

        _ = try await client.chatCompletions(["model": "gpt-5.4-mini"])

        let request = try XCTUnwrap(StubProtocol.captured)
        XCTAssertEqual(request.timeoutInterval, NRouter.defaultRequestTimeout)
    }

    func testAnInjectedSessionOverridesTheDefaultDeadline() async throws {
        // The injection point survives the change: a caller who supplies a
        // session gets THEIR deadline on the wire, not the SDK's.
        StubProtocol.captured = nil
        StubProtocol.response = (200, ["content-type": "application/json"], Data("{}".utf8))
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [StubProtocol.self]
        config.timeoutIntervalForRequest = 7
        config.timeoutIntervalForResource = 11
        let client = try NRouter(
            apiKey: "sk-nrouter-test",
            session: URLSession(configuration: config)
        )

        _ = try await client.chatCompletions(["model": "gpt-5.4-mini"])

        let request = try XCTUnwrap(StubProtocol.captured)
        XCTAssertEqual(request.timeoutInterval, 7)
        XCTAssertNotEqual(request.timeoutInterval, NRouter.defaultRequestTimeout)
    }

    func testOneInjectedSessionAlsoCoversStreamingAndBinary() async throws {
        // A single injected `session:` replaces BOTH defaults, so a caller who
        // sets one deadline does not silently keep the SDK's on the streaming
        // and binary paths — the surface where the two differ most.
        StubProtocol.captured = nil
        StubProtocol.response = (200, ["content-type": "audio/mpeg"], Data([0x49, 0x44]))
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [StubProtocol.self]
        config.timeoutIntervalForRequest = 9
        let client = try NRouter(
            apiKey: "sk-nrouter-test",
            session: URLSession(configuration: config)
        )

        _ = try await client.audioSpeech(["model": "tts-1", "input": "hi"])

        let request = try XCTUnwrap(StubProtocol.captured)
        XCTAssertEqual(request.timeoutInterval, 9)
    }

    func testStreamingAndBinaryAreNotCappedByTheBufferedCeiling() throws {
        // The property that keeps a paid response intact: a whole-request
        // ceiling severs an SSE stream mid-generation and truncates a long
        // /v1/videos/{id}/content download, both of them already billed. The
        // streaming session's ceiling must therefore be strictly larger, while
        // the stall bound stays identical on both.
        let buffered = NRouter.makeDefaultSession().configuration
        let streaming = NRouter.makeDefaultStreamingSession().configuration
        XCTAssertGreaterThan(
            streaming.timeoutIntervalForResource,
            buffered.timeoutIntervalForResource
        )
        XCTAssertEqual(streaming.timeoutIntervalForRequest, buffered.timeoutIntervalForRequest)
    }

    func testNRouterMemory() async throws {
        let mem = NRouterMemory()
        try await mem.add(["role": "user", "content": "Hello"])
        try await mem.add(["role": "assistant", "content": "Hi!"])
        let msgs = try await mem.messages()
        XCTAssertEqual(msgs.count, 2)

        // Forbidden tenancy keys rejected
        do {
            try await mem.add(["role": "user", "content": "evil", "organization_id": "org_123"])
            XCTFail("expected error on tenancy key")
        } catch {}

        try await mem.clear()
        let cleared = try await mem.messages()
        XCTAssertEqual(cleared.count, 0)

        // Developer role & Tool role
        try await mem.add(["role": "developer", "content": "system prompt"])
        try await mem.add(["role": "tool", "content": "tool result"])

        // Assistant with tool_calls and null content
        try await mem.add(["role": "assistant", "content": NSNull(), "tool_calls": [["id": "c1"]]])
        let updated = try await mem.messages()
        XCTAssertEqual(updated.count, 3)
        XCTAssertEqual(updated[0]["role"] as? String, "developer")
        XCTAssertEqual(updated[1]["role"] as? String, "tool")
        XCTAssertEqual(updated[2]["role"] as? String, "assistant")

        // Windowing via messages
        let windowed = try await mem.messages(maxMessages: 2, preserveSystem: true)
        XCTAssertEqual(windowed.count, 2)
        XCTAssertEqual(windowed[0]["role"] as? String, "developer")
    }

    func testSlidingWindow() {
        let msgs: [ChatMessage] = [
            ["role": "system", "content": "sys"],
            ["role": "user", "content": "1"],
            ["role": "assistant", "content": "2"],
            ["role": "user", "content": "3"],
            ["role": "assistant", "content": "4"],
        ]
        let pruned = slidingWindow(messages: msgs, maxMessages: 3, preserveSystem: true)
        XCTAssertEqual(pruned.count, 3)
        XCTAssertEqual(pruned[0]["role"] as? String, "system")
        XCTAssertEqual(pruned[1]["content"] as? String, "3")
        XCTAssertEqual(pruned[2]["content"] as? String, "4")
    }

    func testPromptHelpersAndConflicts() throws {
        let sel = try promptTemplate("tpl_123", variables: ["customer": "Acme"])
        XCTAssertEqual(sel.templateID, "tpl_123")
        XCTAssertEqual(sel.variables?["customer"] as? String, "Acme")

        XCTAssertThrowsError(try promptTemplate("  "))

        let merged = sel.withVersion("  ver_456  ").withVariables(["customer": "Beta", "user": "Alice"])
        XCTAssertEqual(merged.versionID, "ver_456")
        XCTAssertEqual(merged.variables?["customer"] as? String, "Beta")
        XCTAssertEqual(merged.variables?["user"] as? String, "Alice")

        var body: [String: Any] = [:]
        merged.apply(to: &body)
        XCTAssertEqual(body[promptTemplateIDField] as? String, "tpl_123")
        XCTAssertEqual(body[promptVersionIDField] as? String, "ver_456")
        XCTAssertNotNil(body[promptVariablesField])
        XCTAssertEqual(promptWireFields, ["nrouter_prompt_template_id", "nrouter_prompt_version_id", "nrouter_prompt_variables"])

        let conflicts = systemVariableConflicts([
            "user_id": "u1",
            "custom": "v",
            "org_name": "orgX",
            "timestamp": 123,
        ])
        XCTAssertEqual(conflicts, ["org_name", "timestamp", "user_id"])
    }

    func testPromptVersionPinIsTrimmedClearedWhenBlankAndNeverSentAlone() throws {
        XCTAssertEqual(try promptTemplate("tpl", versionID: "  ver  ").versionID, "ver")
        XCTAssertNil(try promptTemplate("tpl", versionID: "   ").versionID)
        XCTAssertNil(try promptTemplate("tpl").versionID)

        let pinned = try promptTemplate("tpl", variables: ["a": "1"], versionID: "ver")
        XCTAssertEqual(pinned.withVersion("next").variables?["a"] as? String, "1")
        XCTAssertNil(pinned.withVersion("   ").versionID)
        XCTAssertNil(pinned.withVersion(nil).versionID)

        var cleared: [String: Any] = [:]
        try promptTemplate("tpl").apply(to: &cleared)
        XCTAssertEqual(Array(cleared.keys), ["nrouter_prompt_template_id"])

        var alone: [String: Any] = [:]
        promptVariables(["a": "1"]).withVersion("ver").apply(to: &alone)
        XCTAssertEqual(Array(alone.keys), ["nrouter_prompt_variables"])
    }

    func testRenderPrompt() throws {
        // 1. Whitespace tolerance & type formatting
        let tpl = "Hello {{name}}! Age: {{  age  }}, active: {{ active }}."
        let out = try renderPrompt(tpl, variables: ["name": "Alice", "age": 30, "active": true])
        XCTAssertEqual(out, "Hello Alice! Age: 30, active: true.")

        // 2. Single-pass non-recursive expansion
        let tpl2 = "Value: {{a}}"
        let out2 = try renderPrompt(tpl2, variables: ["a": "{{b}}", "b": "final"])
        XCTAssertEqual(out2, "Value: {{b}}")

        // 3. Metacharacter safety ($1, $&, escapes)
        let tpl3 = "Price: {{price}}, Path: {{path}}"
        let out3 = try renderPrompt(tpl3, variables: ["price": "$100", "path": "C:\\test\\1"])
        XCTAssertEqual(out3, "Price: $100, Path: C:\\test\\1")

        // 4. Non-strict preserves missing tokens
        let tpl4 = "Greeting: {{hello}}, missing: {{world}}"
        let out4 = try renderPrompt(tpl4, variables: ["hello": "hi"])
        XCTAssertEqual(out4, "Greeting: hi, missing: {{world}}")

        // 5. Strict throws error on missing tokens
        XCTAssertThrowsError(try renderPrompt(tpl4, variables: ["hello": "hi"], options: NRouterRenderPromptOptions(strict: true)))

        // 6. System variables override
        let tpl5 = "Model: {{model}}, User: {{user}}"
        let out5 = try renderPrompt(
            tpl5,
            variables: ["model": "caller-model", "user": "alice"],
            options: NRouterRenderPromptOptions(systemVariables: ["model": "claude-3-7-sonnet"])
        )
        XCTAssertEqual(out5, "Model: claude-3-7-sonnet, User: alice")
    }


    func testResponseMetaHelpers() {
        var meta = NRouterResponseMeta()
        meta.budgetWarning = "org soft_budget 80.50/100.00"
        meta.responseCache = "hit"
        meta.responseCacheAge = 42

        let bw = meta.parseBudgetWarning()
        XCTAssertNotNil(bw)
        XCTAssertEqual(bw?.scope, "org")
        XCTAssertEqual(bw?.spend, 80.50)
        XCTAssertEqual(bw?.ceiling, 100.00)

        XCTAssertTrue(meta.isCacheHit)
        XCTAssertFalse(meta.isCacheMiss)
        XCTAssertFalse(meta.isCacheBypass)
        XCTAssertEqual(meta.cacheAgeSeconds, 42)

        let bypassMeta = NRouterResponseMeta { name in
            name == "x-nr-response-cache" ? "bypass" : nil
        }
        XCTAssertEqual(bypassMeta.responseCache, "bypass")
        XCTAssertTrue(bypassMeta.isCacheBypass)
        XCTAssertFalse(bypassMeta.isCacheHit)
        XCTAssertFalse(bypassMeta.isCacheMiss)
        XCTAssertNil(bypassMeta.responseCacheAge)
        XCTAssertEqual(bypassMeta.cacheAgeSeconds, 0)

        let extra = try! buildExtraBody(
            NRouterFeatureOptions(
                promptTemplateID: "tpl-1",
                promptVersionID: "ver-1",
                promptVariables: ["user": "alice"],
                webSearch: true,
                cache: false,
                fallbacks: ["openai/gpt-5.4-nano"],
                optimize: "cost",
                costBand: "low",
                guardrails: ["pii-block"],
                host: "azure"
            )
        )
        XCTAssertEqual(extra["nrouter_prompt_template_id"] as? String, "tpl-1")
        XCTAssertEqual(extra["nrouter_prompt_version_id"] as? String, "ver-1")
        XCTAssertEqual(extra["nrouter_web_search"] as? Bool, true)
        XCTAssertEqual(extra["nrouter_cache"] as? Bool, false)
        XCTAssertEqual(extra["nrouter_fallbacks"] as? [String], ["openai/gpt-5.4-nano"])
        XCTAssertEqual(extra["nrouter_optimize"] as? String, "cost")
        XCTAssertEqual(extra["nrouter_cost_band"] as? String, "low")
        XCTAssertEqual(extra["nrouter_guardrails"] as? [String], ["pii-block"])
        XCTAssertEqual(extra["nrouter_host"] as? String, "azure")

        let defaultCacheExtra = try! buildExtraBody(NRouterFeatureOptions(cache: true))
        XCTAssertNil(defaultCacheExtra["nrouter_cache"])
        XCTAssertThrowsError(try buildExtraBody(NRouterFeatureOptions(optimize: "turbo")))
        XCTAssertThrowsError(try buildExtraBody(NRouterFeatureOptions(costBand: "ultra")))
        XCTAssertThrowsError(try buildExtraBody(NRouterFeatureOptions(promptVersionID: "v1")))
        XCTAssertThrowsError(try vetExtra(["organization_id": "org_1"]))
    }

    func testMediaAudioAndVideoHelpers() async throws {
        for fmt in ["mp3", "opus", "aac", "flac", "wav", "pcm"] {
            XCTAssertNoThrow(try validateAudioFormat(fmt))
        }
        XCTAssertThrowsError(try validateAudioFormat("unsupported_fmt"))

        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [StubProtocol.self]
        let client = try NRouter(apiKey: "sk-nrouter-test", session: URLSession(configuration: config))
        StubProtocol.response = (
            200,
            ["content-type": "application/json"],
            """
            {"id": "vid_abc", "status": "completed", "output": "https://example.com/video.mp4"}
            """.data(using: .utf8)!
        )
        let video = try await client.waitForVideo("vid_abc", pollInterval: 0.01, timeout: 1.0)
        XCTAssertEqual(video.body["status"] as? String, "completed")
    }

    func testSamplingPolicy() throws {
        XCTAssertTrue(isClaudeModel("claude-3-opus", provider: nil))
        XCTAssertTrue(isClaudeModel("sonnet-4-5", provider: nil))
        XCTAssertTrue(isClaudeModel("haiku-3-5", provider: nil))
        XCTAssertTrue(isClaudeModel("opus-4", provider: nil))
        XCTAssertTrue(isClaudeModel("custom-model", provider: "anthropic"))
        XCTAssertFalse(isClaudeModel("gpt-4o", provider: "openai"))

        let empty = try buildSamplingParams(advanced: false, model: "claude-3", temperature: 0.7, topP: 0.9)
        XCTAssertTrue(empty.isEmpty)

        // Claude model with topP suppresses temperature
        let claude = try buildSamplingParams(advanced: true, model: "claude-3-opus", temperature: 0.7, topP: 0.9)
        XCTAssertNil(claude["temperature"])
        XCTAssertEqual(claude["top_p"], 0.9)

        // GPT model keeps both
        let gpt = try buildSamplingParams(advanced: true, model: "gpt-4o", provider: "openai", temperature: 0.7, topP: 0.9)
        XCTAssertEqual(gpt["temperature"], 0.7)
        XCTAssertEqual(gpt["top_p"], 0.9)

        XCTAssertThrowsError(try buildSamplingParams(advanced: true, model: "gpt-4o", temperature: -1.0))
        XCTAssertThrowsError(try buildSamplingParams(advanced: true, model: "gpt-4o", topP: 1.5))

        let normalized = NRouter.normalizeAnthropicMessages([
            "model": "claude-sonnet-4-5",
            "system": "Initial system",
            "messages": [
                ["role": "system", "content": "Turn system"],
                ["role": "user", "content": "Hello"]
            ],
            "max_completion_tokens": 1024,
            "stop": "Human:"
        ])
        XCTAssertEqual(normalized["system"] as? String, "Initial system\n\nTurn system")
        XCTAssertEqual((normalized["messages"] as? [[String: Any]])?.count, 1)
        XCTAssertEqual(normalized["max_tokens"] as? Int, 1024)
        XCTAssertEqual(normalized["stop_sequences"] as? [String], ["Human:"])
    }

    func testDiagnoseReasoningExhaustion() {
        let report = diagnoseReasoningExhaustion(finishReason: "length", outputTokens: 1000, reasoningTokens: 1000, content: "")
        XCTAssertTrue(report.exhausted)
        XCTAssertEqual(report.reasoningTokens, 1000)

        let normal = diagnoseReasoningExhaustion(finishReason: "stop", outputTokens: 50, reasoningTokens: 10, content: "ok")
        XCTAssertFalse(normal.exhausted)
    }

    func testParseRetryAfter() {
        let now = Date(timeIntervalSince1970: 1770000000)
        XCTAssertEqual(parseRetryAfter("120", now: now), 120)
        XCTAssertEqual(parseRetryAfter("0", now: now), 0)
        XCTAssertEqual(parseRetryAfter("  45  ", now: now), 45)
        XCTAssertEqual(parseRetryAfter("9999999999", now: now), maxRetryAfterSeconds)
        XCTAssertNil(parseRetryAfter(nil))
        XCTAssertNil(parseRetryAfter(""))
        XCTAssertNil(parseRetryAfter("invalid"))

        // HTTP-date future
        let futureDate = Date(timeIntervalSince1970: 1770000060)
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.timeZone = TimeZone(secondsFromGMT: 0)
        formatter.dateFormat = "EEE, dd MMM yyyy HH:mm:ss 'GMT'"
        let futureString = formatter.string(from: futureDate)
        XCTAssertEqual(parseRetryAfter(futureString, now: now), 60)

        // HTTP-date past
        let pastDate = Date(timeIntervalSince1970: 1769999900)
        let pastString = formatter.string(from: pastDate)
        XCTAssertEqual(parseRetryAfter(pastString, now: now), 0)
    }

    func testComputeJitteredBackoff() {
        // Base delay exponential
        let d0 = computeJitteredBackoff(attempt: 0, baseDelay: 1.0, maxDelay: 10.0, jitterFactor: 0.0)
        XCTAssertEqual(d0, 1.0)

        let d2 = computeJitteredBackoff(attempt: 2, baseDelay: 1.0, maxDelay: 10.0, jitterFactor: 0.0)
        XCTAssertEqual(d2, 4.0)

        // Attempt clamp prevents overflow
        let dHuge = computeJitteredBackoff(attempt: 100, baseDelay: 1.0, maxDelay: 8.0, jitterFactor: 0.0)
        XCTAssertEqual(dHuge, 8.0)

        // Retry-After priority
        let dRetry = computeJitteredBackoff(attempt: 0, maxDelay: 10.0, retryAfterSeconds: 5, jitterFactor: 0.0)
        XCTAssertEqual(dRetry, 5.0)

        // Retry-After: 3600 is a server-mandated floor and never clamped to maxDelay (30s)
        let dRetryFloor = computeJitteredBackoff(attempt: 0, maxDelay: 30.0, retryAfterSeconds: 3600, jitterFactor: 0.5)
        XCTAssertTrue(dRetryFloor >= 3600.0 && dRetryFloor <= 5400.0, "Retry-After: 3600 was clamped: \(dRetryFloor)")

        // Jitter bounds
        let dJitter = computeJitteredBackoff(attempt: 1, baseDelay: 1.0, jitterFactor: 0.4)
        XCTAssertTrue(dJitter >= 1.2 && dJitter <= 2.0, "dJitter \(dJitter) out of range [1.2, 2.0]")
    }

    func testRedactKeysMasksTokens() {
        let raw = "Unauthorized using sk-nrouter-CONFIDENTIAL_KEY_99 and sk-ANTHROPIC_SECRET_123"
        let masked = redactKeys(raw)
        XCTAssertFalse(masked.contains("CONFIDENTIAL_KEY_99"))
        XCTAssertFalse(masked.contains("ANTHROPIC_SECRET_123"))
        XCTAssertTrue(masked.contains("sk-nrouter-***"))
        XCTAssertTrue(masked.contains("sk-***"))

        let second = redactKeys(masked)
        XCTAssertEqual(masked, second)
    }

    func testErrorEnvelopeAndFormatError() {
        let jsonStr = """
        {
            "error": {
                "message": "Model not available with key sk-nrouter-MYSECRETKEY123",
                "code": "model_not_found",
                "param": "model",
                "type": "invalid_request_error"
            }
        }
        """
        let data = Data(jsonStr.utf8)
        let env = parseGatewayErrorEnvelope(data: data)
        XCTAssertEqual(env.code, "model_not_found")
        XCTAssertEqual(env.param, "model")
        XCTAssertEqual(env.type, "invalid_request_error")
        XCTAssertFalse(env.message?.contains("MYSECRETKEY123") ?? true)
        XCTAssertTrue(env.message?.contains("sk-nrouter-***") ?? false)

        let body = NRouterErrorBody(
            message: "Rate limit reached using sk-nrouter-LEAKEDSECRET1",
            code: "rate_limit_exceeded",
            param: "messages[0]",
            type: "rate_limit_error",
            status: 429,
            requestID: "req_12345",
            limitSource: "rpm",
            retryAfter: 60
        )
        let err = NRouterError.fromCode(body)
        let formatted = formatError(err)
        XCTAssertTrue(formatted.contains("[rate_limit]"))
        XCTAssertTrue(formatted.contains("HTTP 429"))
        XCTAssertTrue(formatted.contains("code=rate_limit_exceeded"))
        XCTAssertTrue(formatted.contains("param=messages[0]"))
        XCTAssertTrue(formatted.contains("requestId=req_12345"))
        XCTAssertTrue(formatted.contains("limitSource=rpm"))
        XCTAssertTrue(formatted.contains("retryAfter=60s"))
        XCTAssertFalse(formatted.contains("LEAKEDSECRET1"))
        XCTAssertTrue(formatted.contains("sk-nrouter-***"))

        let desc = err.description
        XCTAssertFalse(desc.contains("LEAKEDSECRET1"))
        XCTAssertTrue(desc.contains("sk-nrouter-***"))
    }

    func testTraceRoutingAndContext() async throws {
        // 1. CRLF rejection
        XCTAssertThrowsError(try NRouter(apiKey: "sk-nrouter-test", traceId: "tr\r\nbad"))
        XCTAssertThrowsError(try NRouter(apiKey: "sk-nrouter-test", sessionId: "ses\nbad"))

        // 2. HTTP header transmission
        StubProtocol.captured = nil
        StubProtocol.response = (
            200,
            ["content-type": "application/json", "x-nr-request-id": "req-trace-999"],
            Data(#"{"data":[]}"#.utf8)
        )
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [StubProtocol.self]
        let client = try NRouter(
            apiKey: "sk-nrouter-test",
            session: URLSession(configuration: config),
            traceId: "tr-client-123",
            sessionId: "ses-client-456"
        )

        XCTAssertEqual(client.traceId, "tr-client-123")
        XCTAssertEqual(client.sessionId, "ses-client-456")

        let res = try await client.models()
        let request = try XCTUnwrap(StubProtocol.captured)
        XCTAssertEqual(request.value(forHTTPHeaderField: "x-nr-client-language"), "swift")
        XCTAssertEqual(request.value(forHTTPHeaderField: "x-nr-trace-id"), "tr-client-123")
        XCTAssertEqual(request.value(forHTTPHeaderField: "x-nr-session-id"), "ses-client-456")

        // 3. extractTraceHeaders
        let th = extractTraceHeaders(res.meta)
        XCTAssertEqual(th["x-nr-request-id"], "req-trace-999")

        let thDict = extractTraceHeaders(["x-nr-trace-id": "tr-srv-1", "x-nr-session-id": "ses-srv-2"])
        XCTAssertEqual(thDict["x-nr-trace-id"], "tr-srv-1")
        XCTAssertEqual(thDict["x-nr-session-id"], "ses-srv-2")

        // 4. withTraceContext
        let orig = ["authorization": "Bearer token"]
        let ctx = try withTraceContext(headers: orig, traceId: "tr-child", sessionId: "ses-child")
        XCTAssertEqual(ctx["x-nr-trace-id"], "tr-child")
        XCTAssertEqual(ctx["x-nr-session-id"], "ses-child")
        XCTAssertEqual(ctx["authorization"], "Bearer token")

        XCTAssertThrowsError(try withTraceContext(headers: orig, traceId: "tr\nbad"))
        XCTAssertThrowsError(try withTraceContext(headers: orig, sessionId: "ses\rbad"))
    }

    // AUTO-55, COST-16, COST-50, AUTO-14, AUTO-70
    func testNRouterAutoWireRoundTripAndErrors() async throws {
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [StubProtocol.self]
        let client = try NRouter(
            apiKey: "sk-nrouter-test",
            session: URLSession(configuration: config)
        )

        StubProtocol.captured = nil
        StubProtocol.capturedBody = nil
        StubProtocol.response = (
            200,
            [
                "content-type": "application/json",
                "x-nr-request-id": "req-auto-swift-1",
                "x-nr-model": "gpt-4o-mini",
                "x-nr-routing": "fallback:1",
                "x-nr-attempts": "2",
                "x-nr-funding-source": "credits",
            ],
            Data(#"{"id":"chatcmpl-auto-swift","model":"gpt-4o-mini","choices":[{"message":{"role":"assistant","content":"ok"}}]}"#.utf8)
        )

        let response = try await client.chatCompletions([
            "model": "nrouter/auto",
            "nrouter_optimize": "cost",
            "nrouter_cost_band": "low",
            "nrouter_fallbacks": ["gpt-4o-mini", "claude-haiku-4-5"],
            "messages": [["role": "user", "content": "hello"]],
        ])

        let capturedReq = try XCTUnwrap(StubProtocol.captured)
        XCTAssertEqual(capturedReq.url?.path, "/v1/chat/completions")
        let sent = try XCTUnwrap(
            JSONSerialization.jsonObject(with: XCTUnwrap(StubProtocol.capturedBody)) as? [String: Any]
        )
        XCTAssertEqual(sent["model"] as? String, "nrouter/auto")
        XCTAssertEqual(sent["nrouter_optimize"] as? String, "cost")
        XCTAssertEqual(sent["nrouter_cost_band"] as? String, "low")
        XCTAssertEqual(sent["nrouter_fallbacks"] as? [String], ["gpt-4o-mini", "claude-haiku-4-5"])

        XCTAssertEqual(response.meta.requestID, "req-auto-swift-1")
        XCTAssertEqual(response.meta.model, "gpt-4o-mini")
        XCTAssertEqual(response.meta.routing, "fallback:1")
        XCTAssertEqual(response.meta.attempts, 2)
        XCTAssertEqual(response.meta.fundingSource, "credits")

        // 400 cost_band_unsatisfiable
        StubProtocol.response = (
            400,
            [
                "content-type": "application/json",
                "x-nr-request-id": "req-auto-swift-err-1",
            ],
            Data(#"{"error":{"code":"cost_band_unsatisfiable","type":"invalid_request_error","message":"no eligible model fits cost band low"}}"#.utf8)
        )
        do {
            _ = try await client.chatCompletions([
                "model": "nrouter/auto",
                "nrouter_optimize": "cost",
                "nrouter_cost_band": "low",
                "messages": [["role": "user", "content": "hello"]],
            ])
            XCTFail("Expected .request error for cost_band_unsatisfiable")
        } catch let err as NRouterError {
            if case let .request(body) = err {
                XCTAssertEqual(body.code, "cost_band_unsatisfiable")
                XCTAssertEqual(body.status, 400)
                XCTAssertEqual(body.requestID, "req-auto-swift-err-1")
                XCTAssertFalse(err.isRetryable)
            } else {
                XCTFail("Expected .request, got \(err)")
            }
        }

        // 400 image_input_unsupported
        StubProtocol.response = (
            400,
            [
                "content-type": "application/json",
                "x-nr-request-id": "req-auto-swift-err-2",
            ],
            Data(#"{"error":{"code":"image_input_unsupported","type":"invalid_request_error","message":"selected model does not support image input"}}"#.utf8)
        )
        do {
            _ = try await client.chatCompletions([
                "model": "nrouter/auto",
                "messages": [["role": "user", "content": "describe image"]],
            ])
            XCTFail("Expected .request error for image_input_unsupported")
        } catch let err as NRouterError {
            if case let .request(body) = err {
                XCTAssertEqual(body.code, "image_input_unsupported")
                XCTAssertEqual(body.status, 400)
                XCTAssertEqual(body.requestID, "req-auto-swift-err-2")
                XCTAssertFalse(err.isRetryable)
            } else {
                XCTFail("Expected .request, got \(err)")
            }
        }

        // 409 byok_credential_unavailable
        StubProtocol.response = (
            409,
            [
                "content-type": "application/json",
                "x-nr-request-id": "req-auto-swift-err-3",
            ],
            Data(#"{"error":{"code":"byok_credential_unavailable","type":"conflict_error","message":"byok credential unavailable for provider"}}"#.utf8)
        )
        do {
            _ = try await client.chatCompletions([
                "model": "nrouter/auto",
                "messages": [["role": "user", "content": "hello"]],
            ])
            XCTFail("Expected .other error for byok_credential_unavailable")
        } catch let err as NRouterError {
            if case let .other(body) = err {
                XCTAssertEqual(body.code, "byok_credential_unavailable")
                XCTAssertEqual(body.status, 409)
                XCTAssertEqual(body.requestID, "req-auto-swift-err-3")
                XCTAssertFalse(err.isRetryable)
            } else {
                XCTFail("Expected .other, got \(err)")
            }
        }
    }

    func testModelIDRejectsTraversalAndInjectionBeforeNetworkIO() async throws {
        StubProtocol.captured = nil
        StubProtocol.response = (200, ["content-type": "application/json"], Data(#"{"id":"ok"}"#.utf8))
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [StubProtocol.self]
        let client = try NRouter(
            apiKey: "sk-nrouter-test",
            session: URLSession(configuration: config)
        )

        let badIDs = [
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
            "openai/gpt\u{0000}",
            "openai/gpt%00",
            "openai/gpt\u{007f}",
        ]
        for bad in badIDs {
            do {
                _ = try await client.model(bad)
                XCTFail("Expected NRouterError.configuration for \(bad)")
            } catch let error as NRouterError {
                if case .configuration = error {
                    // expected
                } else {
                    XCTFail("Expected .configuration for \(bad), got \(error)")
                }
            }
        }
        XCTAssertNil(StubProtocol.captured, "invalid model IDs must not perform network IO")

        _ = try await client.model("gpt-5.4-nano")
        XCTAssertEqual(StubProtocol.captured?.url?.path, "/v1/models/gpt-5.4-nano")

        _ = try await client.model("openai/gpt-5.4-nano")
        XCTAssertEqual(StubProtocol.captured?.url?.path, "/v1/models/openai/gpt-5.4-nano")
    }

    func testHTTP429And503PropagateRetryAfterAcrossSendBytesAndStream() async throws {
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [StubProtocol.self]
        let session = URLSession(configuration: config)
        let client = try NRouter(apiKey: "sk-nrouter-test", session: session)

        let body429 = Data(#"{"error":{"code":"rate_limit_exceeded","message":"rate limit exceeded"}}"#.utf8)
        let headers429 = [
            "content-type": "application/json",
            "Retry-After": "30",
            "x-nr-request-id": "req-rl-swift",
            "x-nr-limit-source": "key",
        ]
        let body503 = Data(#"{"error":{"code":"rate_limit_unavailable","message":"rate limiter unavailable"}}"#.utf8)
        let headers503 = [
            "content-type": "application/json",
            "Retry-After": "1",
            "x-nr-request-id": "req-503-swift",
        ]

        // 1. send() — 429 with Retry-After: 30
        StubProtocol.response = (429, headers429, body429)
        do {
            _ = try await client.chatCompletions(["model": "openai/gpt-5.4-nano"])
            XCTFail("Expected .rateLimit for send() 429")
        } catch let error as NRouterError {
            guard case .rateLimit = error else { return XCTFail("Expected .rateLimit, got \(error)") }
            XCTAssertEqual(error.retryAfter, 30)
            XCTAssertEqual(error.body?.retryAfter, 30)
            XCTAssertEqual(error.limitSource, "key")
            XCTAssertTrue(error.isRetryable)
        }

        let cooldown = Data(#"{"error":{"code":"repeated_failed_request","message":"check the request before trying again"}}"#.utf8)
        StubProtocol.response = (429, [
            "content-type": "application/json",
            "Retry-After": "60",
            "x-nr-limit-source": "repeated_failure",
        ], cooldown)
        do {
            _ = try await client.chatCompletions(["model": "openai/gpt-5.4-nano"])
            XCTFail("Expected .rateLimit for the repeated failure cooldown")
        } catch let error as NRouterError {
            guard case .rateLimit = error else { return XCTFail("Expected .rateLimit, got \(error)") }
            XCTAssertEqual(error.body?.status, 429)
            XCTAssertEqual(error.body?.code, "repeated_failed_request")
            XCTAssertEqual(error.retryAfter, 60)
            XCTAssertEqual(error.limitSource, "repeated_failure")
            XCTAssertFalse(error.isRetryable)
        }

        // 2. send() — 503 with Retry-After: 1
        StubProtocol.response = (503, headers503, body503)
        do {
            _ = try await client.chatCompletions(["model": "openai/gpt-5.4-nano"])
            XCTFail("Expected .service for send() 503")
        } catch let error as NRouterError {
            guard case .service = error else { return XCTFail("Expected .service, got \(error)") }
            XCTAssertEqual(error.retryAfter, 1)
            XCTAssertEqual(error.body?.retryAfter, 1)
            XCTAssertTrue(error.isRetryable)
        }

        // 3. bytes() — 429 with Retry-After: 30 and 503 with Retry-After: 1
        StubProtocol.response = (429, headers429, body429)
        do {
            _ = try await client.bytes("/audio/speech", ["model": "openai/gpt-4o-mini-tts"])
            XCTFail("Expected .rateLimit for bytes() 429")
        } catch let error as NRouterError {
            guard case .rateLimit = error else { return XCTFail("Expected .rateLimit, got \(error)") }
            XCTAssertEqual(error.retryAfter, 30)
        }

        StubProtocol.response = (503, headers503, body503)
        do {
            _ = try await client.bytes("/audio/speech", ["model": "openai/gpt-4o-mini-tts"])
            XCTFail("Expected .service for bytes() 503")
        } catch let error as NRouterError {
            guard case .service = error else { return XCTFail("Expected .service, got \(error)") }
            XCTAssertEqual(error.retryAfter, 1)
        }

        // 4. stream() — 429 with Retry-After: 30 and 503 with Retry-After: 1
        StubProtocol.response = (429, headers429, body429)
        do {
            _ = try await client.chatCompletionsStream(["model": "openai/gpt-5.4-nano"])
            XCTFail("Expected .rateLimit for stream() 429")
        } catch let error as NRouterError {
            guard case .rateLimit = error else { return XCTFail("Expected .rateLimit, got \(error)") }
            XCTAssertEqual(error.retryAfter, 30)
        }

        StubProtocol.response = (503, headers503, body503)
        do {
            _ = try await client.chatCompletionsStream(["model": "openai/gpt-5.4-nano"])
            XCTFail("Expected .service for stream() 503")
        } catch let error as NRouterError {
            guard case .service = error else { return XCTFail("Expected .service, got \(error)") }
            XCTAssertEqual(error.retryAfter, 1)
        }

        // 5. 402 budget_exceeded without Retry-After keeps retryAfter == nil and isRetryable == false
        StubProtocol.response = (
            402,
            ["content-type": "application/json", "x-nr-limit-source": "budget"],
            Data(#"{"error":{"code":"budget_exceeded","message":"budget exceeded"}}"#.utf8)
        )
        do {
            _ = try await client.chatCompletions(["model": "openai/gpt-5.4-nano"])
            XCTFail("Expected .budgetExceeded for 402")
        } catch let error as NRouterError {
            guard case .budgetExceeded = error else { return XCTFail("Expected .budgetExceeded, got \(error)") }
            XCTAssertNil(error.retryAfter)
            XCTAssertEqual(error.limitSource, "budget")
            XCTAssertFalse(error.isRetryable)
        }
    }
}

/// Captures the request the SDK actually builds, so assertions are about the
/// SDK's behaviour rather than the test's own construction.
final class StubProtocol: URLProtocol {
    nonisolated(unsafe) static var captured: URLRequest?
    nonisolated(unsafe) static var capturedBody: Data?
    nonisolated(unsafe) static var response: (Int, [String: String], Data) = (200, [:], Data())
    nonisolated(unsafe) static var hangs = false
    nonisolated(unsafe) static var stopped = false

    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }

    override func startLoading() {
        Self.captured = request
        // URLSession moves an httpBody onto a stream; read it back out or the
        // body reads as nil and the assertions below would be vacuous.
        if let body = request.httpBody {
            Self.capturedBody = body
        } else if let stream = request.httpBodyStream {
            stream.open()
            var data = Data()
            let size = 4096
            let buffer = UnsafeMutablePointer<UInt8>.allocate(capacity: size)
            while stream.hasBytesAvailable {
                let read = stream.read(buffer, maxLength: size)
                if read <= 0 { break }
                data.append(buffer, count: read)
            }
            buffer.deallocate()
            stream.close()
            Self.capturedBody = data
        }

        let (status, headers, payload) = Self.response
        let http = HTTPURLResponse(
            url: request.url!,
            statusCode: status,
            httpVersion: "HTTP/1.1",
            headerFields: headers
        )!
        client?.urlProtocol(self, didReceive: http, cacheStoragePolicy: .notAllowed)
        if Self.hangs { return }
        client?.urlProtocol(self, didLoad: payload)
        client?.urlProtocolDidFinishLoading(self)
    }

    override func stopLoading() { Self.stopped = true }
}

extension ContractTests {
    func testParsesFundingSourceAndAllowanceReset() {
        let meta = NRouterResponseMeta { name in
            switch name {
            case "x-nr-funding-source": return "allowance"
            case "x-nr-allowance-reset": return "86400"
            default: return nil
            }
        }
        XCTAssertEqual("allowance", meta.fundingSource)
        XCTAssertEqual(86400, meta.allowanceReset)
    }

    func testPlanLimitsMapToCreditError() {
        let meta1 = NRouterResponseMeta { name in name == "x-nr-limit-source" ? "plan_allowance_exhausted" : nil }
        let err1Body = NRouter.errorBody(status: 402, payload: [:], meta: meta1)
        let err1 = NRouterError.fromCode(err1Body)
        if case let .credit(b) = err1 {
            XCTAssertEqual("plan_allowance_exhausted", b.code)
        } else {
            XCTFail("Expected .credit")
        }

        let meta2 = NRouterResponseMeta { name in name == "x-nr-limit-source" ? "plan_required" : nil }
        let err2Body = NRouter.errorBody(status: 402, payload: [:], meta: meta2)
        let err2 = NRouterError.fromCode(err2Body)
        if case let .credit(b) = err2 {
            XCTAssertEqual("plan_required", b.code)
        } else {
            XCTFail("Expected .credit")
        }
    }

    func testTagsAndCompressClientOptionsAndCRLFRejection() throws {
        let client = try NRouter(
            apiKey: "sk-nrouter-test",
            tags: "env:prod,project:ios",
            compress: "on"
        )
        XCTAssertEqual(client.tags, "env:prod,project:ios")
        XCTAssertEqual(client.compress, "on")

        let offClient = try NRouter(apiKey: "sk-nrouter-test", compress: "off")
        XCTAssertEqual(offClient.compress, "off")

        XCTAssertThrowsError(try NRouter(apiKey: "sk-nrouter-test", tags: "tag\r\nbad"))
        XCTAssertThrowsError(try NRouter(apiKey: "sk-nrouter-test", compress: "compress\nbad"))
    }

    func testGuardrailBlockedClassificationAndMetadata() {
        var meta = NRouterResponseMeta()
        meta.requestID = "req-gr-swift-1"
        meta.guardrails = "blocked"

        let errBody = NRouter.errorBody(
            status: 400,
            payload: ["error": ["message": "Blocked by guardrails"]],
            meta: meta
        )
        let err = NRouterError.fromCode(errBody)
        if case .guardrailBlocked = err {
            XCTAssertEqual(err.guardrails, "blocked")
            XCTAssertEqual(err.requestID, "req-gr-swift-1")
            XCTAssertEqual(err.meta?.guardrails, "blocked")
        } else {
            XCTFail("Expected .guardrailBlocked, got \(err)")
        }
    }

    func testCreateDecisionValidatesPreEgressAndDecodesTypedAnswers() async throws {
        StubProtocol.captured = nil
        StubProtocol.response = (
            200,
            ["content-type": "application/json", "x-nr-request-id": "req_dec_swift_1"],
            Data(#"{"id":"dec_sw_1","object":"decision","model":"google/gemini-decision-1","answers":{"escalate":{"type":"noul","probability":0.82,"confidence":0.64},"intent":{"type":"choice","choice":"refund","probabilities":{"refund":0.91,"support":0.09},"confidence":0.82},"severity":{"type":"rubric","score":0.875,"probabilities":{"low":0.05,"medium":0.2,"high":0.75},"confidence":0.75}},"usage":{"input_tokens":16,"output_tokens":0,"total_tokens":16}}"#.utf8)
        )
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [StubProtocol.self]
        let client = try NRouter(
            apiKey: "sk-nrouter-test",
            session: URLSession(configuration: config)
        )

        let invalid = DecisionRequest(
            model: "google/gemini-decision-1",
            input: "hello",
            state: ["turn": 1],
            questions: ["escalate": .noul(instructions: "Should we escalate?")]
        )
        do {
            _ = try await client.createDecision(invalid)
            XCTFail("Expected pre-egress NRouterError.configuration")
        } catch let error as NRouterError {
            guard case .configuration = error else {
                return XCTFail("Expected .configuration, got \(error)")
            }
        }
        XCTAssertNil(StubProtocol.captured)

        let req = DecisionRequest(
            model: "google/gemini-decision-1",
            input: "Customer billed twice",
            questions: [
                "escalate": .noul(instructions: "Should we escalate?"),
                "intent": .choice(instructions: "Primary intent", criteria: ["refund": "Refund", "support": "Support"]),
                "severity": .rubric(instructions: "Severity", criteria: ["low", "medium", "high"]),
            ]
        )
        let resp = try await client.createDecision(req)
        XCTAssertEqual(resp.id, "dec_sw_1")
        XCTAssertEqual(resp.object, "decision")
        XCTAssertEqual(resp.meta.requestID, "req_dec_swift_1")
        if case let .noul(probability, _) = resp.answers["escalate"] {
            XCTAssertGreaterThan(probability, 0.8)
        } else {
            XCTFail("Expected noul answer")
        }
        if case let .choice(choice, _, _) = resp.answers["intent"] {
            XCTAssertEqual(choice, "refund")
        } else {
            XCTFail("Expected choice answer")
        }
        if case let .rubric(score, _, _) = resp.answers["severity"] {
            XCTAssertGreaterThan(score, 0.8)
        } else {
            XCTFail("Expected rubric answer")
        }
        XCTAssertEqual(resp.usage.totalTokens, 16)
        XCTAssertEqual(StubProtocol.captured?.url?.path, "/v1/decisions")
    }

    func testGuardrailStatusClosedSevenTokensAndErrorClassification() {
        XCTAssertEqual(
            GuardrailStatus.allCases.map(\.rawValue),
            ["none", "monitor", "redacted", "pass", "partial", "blocked", "unavailable"]
        )
        for status in GuardrailStatus.allCases {
            let meta = NRouterResponseMeta { $0 == "x-nr-guardrails" ? status.rawValue : nil }
            XCTAssertEqual(meta.guardrails, status.rawValue)
            XCTAssertEqual(meta.guardrailStatus, status)
        }
        let unknownMeta = NRouterResponseMeta { $0 == "x-nr-guardrails" ? "Blocked" : nil }
        XCTAssertNil(unknownMeta.guardrailStatus)
        XCTAssertNil(NRouterResponseMeta { _ in nil }.guardrailStatus)

        let notFound = NRouterError.fromCode(
            NRouterErrorBody(
                message: "guardrail \"missing\" is not owned by this organization",
                code: "guardrail_not_found",
                status: 400
            )
        )
        if case .request(let body) = notFound {
            XCTAssertEqual(body.code, "guardrail_not_found")
            XCTAssertFalse(notFound.isRetryable)
        } else {
            XCTFail("Expected .request for guardrail_not_found, got \(notFound)")
        }

        let misconfigured = NRouterError.fromCode(
            NRouterErrorBody(
                message: "guardrail rule is misconfigured",
                code: "guardrail_misconfigured",
                status: 422
            )
        )
        if case .request(let body) = misconfigured {
            XCTAssertEqual(body.code, "guardrail_misconfigured")
            XCTAssertFalse(misconfigured.isRetryable)
        } else {
            XCTFail("Expected .request for guardrail_misconfigured, got \(misconfigured)")
        }

        let unavailable = NRouterError.fromCode(
            NRouterErrorBody(
                message: "guardrail check temporarily unavailable",
                code: "service_unavailable",
                status: 503,
                guardrails: GuardrailStatus.unavailable.rawValue
            )
        )
        if case .service(let body) = unavailable {
            XCTAssertEqual(body.code, "service_unavailable")
            XCTAssertEqual(body.guardrails, "unavailable")
            XCTAssertTrue(unavailable.isRetryable)
        } else {
            XCTFail("Expected .service for guardrail capacity 503, got \(unavailable)")
        }
    }

    func testCompressionStatusClosedFourTokens() {
        XCTAssertEqual(
            CompressionStatus.allCases.map(\.rawValue),
            ["applied", "not_requested", "off", "skipped"]
        )
        for status in CompressionStatus.allCases {
            let meta = NRouterResponseMeta { $0 == "x-nr-compression" ? status.rawValue : nil }
            XCTAssertEqual(meta.compression, status.rawValue)
            XCTAssertEqual(meta.compressionStatus, status)
        }
        let wrongCase = NRouterResponseMeta { $0 == "x-nr-compression" ? "Applied" : nil }
        XCTAssertNil(wrongCase.compressionStatus)
        let unknown = NRouterResponseMeta { $0 == "x-nr-compression" ? "unknown" : nil }
        XCTAssertNil(unknown.compressionStatus)
        XCTAssertNil(NRouterResponseMeta { _ in nil }.compressionStatus)
    }

    func testQ22OwedToSpecErrorsNonRetryableCostSafetyTagsRetryAfterAndRedaction() throws {
        // 12 OWED_TO_SPEC codes
        let codes: [(String, Int, String)] = [
            ("body_too_large", 502, "other"),
            ("company_sign_in_required", 401, "authentication"),
            ("context_ceiling_missing", 400, "request"),
            ("key_blocked", 401, "authentication"),
            ("key_model_not_allowed", 403, "other"),
            ("max_output_tokens_too_small", 400, "request"),
            ("not_found", 404, "other"),
            ("org_web_search_disabled", 403, "other"),
            ("payload_too_large", 413, "request"),
            ("platform_maintenance", 503, "service"),
            ("timeout", 504, "other"),
            ("upstream_error", 502, "service"),
        ]
        for (code, status, kind) in codes {
            let err = NRouterError.fromCode(NRouterErrorBody(message: "refused", code: code, status: status))
            switch (kind, err) {
            case ("other", .other), ("authentication", .authentication),
                 ("request", .request), ("service", .service):
                break
            default:
                XCTFail("Unexpected classification \(err) for \(code)")
            }
        }

        // 408, 504, timeout, waf_body_read_timeout, body_too_large are NEVER retryable
        XCTAssertFalse(NRouterError.fromCode(NRouterErrorBody(message: "timeout", code: "timeout", status: 504)).isRetryable)
        XCTAssertFalse(NRouterError.fromCode(NRouterErrorBody(message: "504", status: 504)).isRetryable)
        XCTAssertFalse(NRouterError.fromCode(NRouterErrorBody(message: "408", code: "waf_body_read_timeout", status: 408)).isRetryable)
        XCTAssertFalse(NRouterError.fromCode(NRouterErrorBody(message: "408", status: 408)).isRetryable)
        XCTAssertFalse(NRouterError.fromCode(NRouterErrorBody(message: "big", code: "body_too_large", status: 502)).isRetryable)
        XCTAssertTrue(NRouterError.fromCode(NRouterErrorBody(message: "maint", code: "platform_maintenance", status: 503)).isRetryable)

        // Cost parsing safety (Rule #28)
        for bad in ["NaN", "nan", "Infinity", "inf", "-Infinity", "-0.01", "1e-999", "0.0001e-999"] {
            let meta = NRouterResponseMeta { name in
                if name == "x-nr-request-cost" { return bad }
                if name == "x-nr-cost-status" { return "exact" }
                return nil
            }
            XCTAssertNil(meta.cost, "must reject \(bad)")
            XCTAssertFalse(meta.isPriced, "must not mark priced for \(bad)")
        }

        // nrouter_tags builder & validation
        XCTAssertTrue(extraBodyFields.contains("nrouter_tags"))
        let extra = try buildExtraBody(NRouterFeatureOptions(tags: ["env": "prod", "team": "core"]))
        XCTAssertEqual(extra["nrouter_tags"] as? [String: String], ["env": "prod", "team": "core"])
        var tooMany: [String: String] = [:]
        for i in 1...17 { tooMany["k\(i)"] = "v" }
        XCTAssertThrowsError(try buildExtraBody(NRouterFeatureOptions(tags: tooMany)))

        // Retry-After ceil + RFC 850 + asctime
        let now = Date(timeIntervalSince1970: 1893456000.2) // 2030-01-01T00:00:00.200Z
        XCTAssertEqual(parseRetryAfter("Tue, 01 Jan 2030 00:00:02 GMT", now: now), 2)
        XCTAssertEqual(parseRetryAfter("Tuesday, 01-Jan-30 00:00:05 GMT", now: now), 5)
        XCTAssertEqual(parseRetryAfter("Tue Jan  1 00:00:05 2030", now: now), 5)
        XCTAssertNil(parseRetryAfter("Tue Feb 31 00:00:05 2030", now: now))

        // Redaction without trailing \b
        XCTAssertEqual(redactKeys("token sk-abcdef123_!"), "token sk-***!")
        XCTAssertEqual(redactKeys("token sk-abcdef123-"), "token sk-***")
    }

    func testTraceAndTraceStagesHeaderSerializationAndValidation() async throws {
        XCTAssertEqual(NRouter.traceHeader, "x-nr-trace")
        XCTAssertEqual(NRouter.traceStagesHeader, "x-nr-trace-stages")
        XCTAssertEqual(TraceLevel.allCases.map(\.rawValue), ["off", "stages", "verbose"])

        StubProtocol.captured = nil
        StubProtocol.response = (
            200,
            ["content-type": "application/json", "x-nr-request-id": "req-trace-cap"],
            Data(#"{"data":[]}"#.utf8)
        )
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [StubProtocol.self]
        let client = try NRouter(
            apiKey: "sk-nrouter-test",
            session: URLSession(configuration: config),
            trace: TraceLevel.stages.rawValue,
            traceStages: TraceLevel.off.rawValue
        )
        XCTAssertEqual(client.trace, "stages")
        XCTAssertEqual(client.traceStages, "off")
        _ = try await client.models()
        let request = try XCTUnwrap(StubProtocol.captured)
        XCTAssertEqual(request.value(forHTTPHeaderField: "x-nr-trace"), "stages")
        XCTAssertEqual(request.value(forHTTPHeaderField: "x-nr-trace-stages"), "off")

        XCTAssertThrowsError(try NRouter(apiKey: "sk-nrouter-test", trace: "stages\r\nX-Bad: 1"))
        XCTAssertThrowsError(try NRouter(apiKey: "sk-nrouter-test", traceStages: "invalid"))
    }
}

