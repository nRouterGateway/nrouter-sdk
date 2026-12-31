import Foundation

/// Why the gateway refused a request.
///
/// Cases map one-to-one to the `errors` block of `spec/nrouter-sdk-spec.json`.
/// The gateway's stable `code` decides the case — not the HTTP status, which
/// cannot separate `invalid_request` from `guardrail_blocked` (both 400) nor
/// `rate_limit_exceeded` from `tpm_limit_exceeded` (both 429).
public enum NRouterError: Error, Equatable {
    /// `invalid_request` (400)
    case request(NRouterErrorBody)
    /// `guardrail_blocked` (400)
    case guardrailBlocked(NRouterErrorBody)
    /// `invalid_api_key` (401)
    case authentication(NRouterErrorBody)
    /// `insufficient_credits` (402) — the credit reserve failed. Top up.
    case credit(NRouterErrorBody)
    /// A BUDGET ceiling (402), not a shortfall.
    ///
    /// Three conditions share 402 and two are budget ceilings, whose fix is the
    /// OPPOSITE of a shortfall's: raise the budget, not top up. Telling a
    /// customer whose budget is exhausted to add money is a wrong answer
    /// delivered confidently.
    case budgetExceeded(NRouterErrorBody)
    /// `model_not_found` (404)
    case notFound(NRouterErrorBody)
    /// `rate_limit_exceeded` / `tpm_limit_exceeded` (429)
    case rateLimit(NRouterErrorBody)
    /// `credit_check_failed` / `service_unavailable` (503)
    case service(NRouterErrorBody)
    /// A 403 about where a model, or nRouter itself, may be used. `code` names
    /// which of the four. Never retryable.
    case regionUnavailable(NRouterErrorBody)
    /// A code this SDK version does not know. Deliberately not re-classified.
    case other(NRouterErrorBody)
    /// The request left this process and got no answer — DNS, TLS, a dropped
    /// connection, a timeout. Retryable.
    case transport(String)
    /// The SDK refused before sending anything: no key, or a key that is not
    /// shaped like an nRouter key.
    ///
    /// Separate from `.transport` on purpose. Both are raised locally, but this
    /// one is PERMANENT — a caller retrying on `isRetryable` would spin forever
    /// without ever making a request.
    case configuration(String)

    /// Classify a gateway refusal.
    ///
    /// Three signals, in order, because no single one is sufficient:
    ///
    /// 1. `code`, when present — the only thing separating
    ///    `rate_limit_exceeded` from `tpm_limit_exceeded`. The gateway's WAF
    ///    and its upstream passthrough send one.
    /// 2. status, otherwise. The gateway's main error path emits
    ///    `{"error":{"type","message"}}` with **no code at all**, so this is the
    ///    ordinary case, not the fallback it looks like.
    /// 3. the message, to split the two 400s. With no code the message is the
    ///    only signal present; calling every 400 a request error makes
    ///    `.guardrailBlocked` unreachable and tells a caller to fix a body that
    ///    was never the problem.
    public static func fromCode(_ body: NRouterErrorBody) -> NRouterError {
        switch body.code {
        case "invalid_request",
             "input_too_large",
             "max_output_tokens_too_large",
             "max_output_tokens_too_small",
             "context_ceiling_missing",
             "payload_too_large",
             "fallback_not_allowed",
             "guardrail_not_found",
             "guardrail_misconfigured",
             "image_input_unsupported",
             "pot_route_feature_unsupported",
             "cost_band_unsatisfiable",
             "waf_method_not_allowed",
             "waf_uri_too_long",
             "waf_malformed_path",
             "waf_malformed_headers",
             "waf_ambiguous_length",
             "waf_headers_too_large",
             "waf_unsupported_media_type",
             "waf_body_too_large",
             "waf_body_too_complex",
             "waf_body_read_timeout":
            return .request(body)
        case "guardrail_blocked": return .guardrailBlocked(body)
        case "invalid_api_key", "company_sign_in_required", "key_blocked", "byok_credential_rejected":
            return .authentication(body)
        case "insufficient_credits", "plan_allowance_exhausted", "plan_required",
             "insufficient_promo_credit", "insufficient_hack_credit",
             "byok_plan_required", "card_required":
            return .credit(body)
        case "budget_exceeded": return .budgetExceeded(body)
        case "model_not_found": return .notFound(body)
        case "rate_limit_exceeded", "tpm_limit_exceeded", "pot_spend_limit_exceeded",
             "byok_fair_use_exceeded", "repeated_failed_request":
            return .rateLimit(body)
        case "credit_check_failed", "service_unavailable", "rate_limit_unavailable",
             "platform_maintenance", "upstream_error":
            return .service(body)
        case "model_unavailable_in_region",
             "model_unavailable_for_organization",
             "organization_details_required",
             "nrouter_unavailable_in_region":
            return .regionUnavailable(body)
        // 403 policy/permission refusals, 404 non-model not_found, 409 BYOK
        // credential unavailable, 502 body_too_large, and 504 timeout: no
        // dedicated case, so `.other` carries the code and the status.
        case "model_denied_by_org", "model_denied_by_team", "model_denied_by_key",
             "model_not_on_key_host", "host_not_allowed_for_key",
             "key_model_not_allowed", "org_web_search_disabled",
             "not_found", "body_too_large", "timeout",
             "byok_credential_unavailable":
            return .other(body)
        case .some: return .other(body)
        case nil:
            if body.type == "guardrail_blocked" {
                return .guardrailBlocked(body)
            }
            if body.type == "service_unavailable" {
                return .service(body)
            }
            switch body.status {
            case 400:
                return (body.guardrails == "blocked" || body.message.lowercased().contains("guardrail"))
                    ? .guardrailBlocked(body)
                    : .request(body)
            case 405, 408, 413, 414, 415, 422, 431: return .request(body)
            case 401: return .authentication(body)
            // A permission or credential-state refusal with no code: `.other` keeps the status.
            case 403, 409: return .other(body)
            case 402:
                // The gateway's own wording is the only discriminator, and it
                // is stable: GatewayError::{BudgetExceeded,
                // ScopedBudgetExceeded} both start their Display with "budget".
                return body.message.trimmingCharacters(in: .whitespaces)
                    .lowercased().hasPrefix("budget")
                    ? .budgetExceeded(body)
                    : .credit(body)
            case 404:
                // Scoped to MODELS. A 404 is also a missing video job or an
                // unknown MCP server; calling those `model_not_found` is a
                // wrong answer with a confident code.
                return body.message.lowercased().contains("model")
                    ? .notFound(body)
                    : .other(body)
            case 429: return .rateLimit(body)
            case 502, 503: return .service(body)
            case 504: return .other(body)
            default: return .other(body)
            }
        }
    }

    /// The gateway payload, when the request actually reached the gateway.
    public var body: NRouterErrorBody? {
        switch self {
        case let .request(b), let .guardrailBlocked(b), let .authentication(b),
             let .credit(b), let .budgetExceeded(b), let .notFound(b),
             let .rateLimit(b), let .service(b), let .regionUnavailable(b),
             let .other(b):
            return b
        case .transport, .configuration:
            return nil
        }
    }

    public var requestID: String? { body?.requestID }
    public var limitSource: String? { body?.limitSource }
    public var authReason: String? { body?.authReason }
    public var retryAfter: UInt64? { body?.retryAfter }
    public var guardrails: String? { body?.guardrails }
    public var meta: NRouterResponseMeta? { body?.meta }

    /// Whether retrying the identical request could plausibly succeed.
    ///
    /// False for every permanent 4xx: retrying there burns quota and cannot
    /// change the answer.
    public var isRetryable: Bool {
        if let status = body?.status, status == 408 || status == 504 {
            return false
        }
        if let code = body?.code,
           code == "body_too_large" || code == "timeout"
               || code == "waf_body_read_timeout" || code == "repeated_failed_request" {
            return false
        }
        if let status = body?.status, status == 425 {
            return true
        }
        switch self {
        case .rateLimit, .service, .transport: return true
        default: return false
        }
    }
}

/// The parsed gateway error payload plus the metadata worth acting on.
public struct NRouterErrorBody: Equatable, Sendable {
    public var message: String
    public var code: String?
    public var param: String?
    public var type: String?
    public var status: Int?
    public var requestID: String?
    /// On a 429: which limit measured the refusal. Never guessed — absent means
    /// the gateway did not say, and a guess sends a customer to raise the
    /// wrong limit.
    public var limitSource: String?
    /// On a 401: the gateway's stable reason, e.g. `key_route_not_allowed`.
    public var authReason: String?
    /// On a 429: wait duration in seconds from Retry-After header.
    public var retryAfter: UInt64?
    /// Posture of the guardrail chain when reported by the gateway.
    public var guardrails: String?
    /// Parsed response metadata when available.
    public var meta: NRouterResponseMeta?

    public init(
        message: String,
        code: String? = nil,
        param: String? = nil,
        type: String? = nil,
        status: Int? = nil,
        requestID: String? = nil,
        limitSource: String? = nil,
        authReason: String? = nil,
        retryAfter: UInt64? = nil,
        guardrails: String? = nil,
        meta: NRouterResponseMeta? = nil
    ) {
        self.message = redactKeys(message)
        self.code = code
        self.param = param
        self.type = type
        self.status = status
        self.requestID = requestID
        self.limitSource = limitSource
        self.authReason = authReason
        self.retryAfter = retryAfter
        self.guardrails = guardrails
        self.meta = meta
    }
}

/// Max Retry-After ceiling (24 hours).
public let maxRetryAfterSeconds: UInt64 = 86400

/// Parses an RFC 9110 Retry-After header value (delta-seconds or HTTP-date: IMF-fixdate, RFC 850, or asctime).
public func parseRetryAfter(_ raw: String?, now: Date = Date()) -> UInt64? {
    guard let raw = raw?.trimmingCharacters(in: .whitespacesAndNewlines), !raw.isEmpty else {
        return nil
    }
    if let seconds = UInt64(raw) {
        return min(seconds, maxRetryAfterSeconds)
    }
    guard let date = parseHttpDate(raw, now: now) else {
        return nil
    }
    let delta = date.timeIntervalSince(now)
    if delta <= 0 {
        return 0
    }
    let seconds = UInt64(ceil(delta))
    return min(seconds, maxRetryAfterSeconds)
}

private func parseHttpDate(_ raw: String, now: Date) -> Date? {
    var calendar = Calendar(identifier: .gregorian)
    calendar.timeZone = TimeZone(secondsFromGMT: 0)!

    func makeFormatter(_ format: String) -> DateFormatter {
        let formatter = DateFormatter()
        formatter.calendar = calendar
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.timeZone = TimeZone(secondsFromGMT: 0)
        formatter.isLenient = false
        formatter.dateFormat = format
        return formatter
    }

    // 1. IMF-fixdate (RFC 1123): Sun, 06 Nov 1994 08:49:37 GMT (also accept UTC / numeric TZ)
    for fmt in ["EEE, dd MMM yyyy HH:mm:ss 'GMT'", "EEE, dd MMM yyyy HH:mm:ss 'UTC'", "EEE, dd MMM yyyy HH:mm:ss Z"] {
        if let d = makeFormatter(fmt).date(from: raw) {
            return d
        }
    }

    // 2. Obsolete RFC 850: Sunday, 06-Nov-94 08:49:37 GMT
    for fmt in ["EEEE, dd-MMM-yy HH:mm:ss 'GMT'", "EEEE, dd-MMM-yy HH:mm:ss 'UTC'"] {
        let formatter = makeFormatter(fmt)
        let nowYear = calendar.component(.year, from: now)
        // RFC 9110 §5.6.7 two-digit year pivot: interpret within [nowYear - 49, nowYear + 50].
        formatter.twoDigitStartDate = calendar.date(from: DateComponents(year: nowYear - 49, month: 1, day: 1))
        if let d = formatter.date(from: raw) {
            return d
        }
    }

    // 3. Obsolete ANSI C asctime(): Sun Nov  6 08:49:37 1994
    let parts = raw.split(whereSeparator: \.isWhitespace).map(String.init)
    if parts.count == 5,
       ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].contains(parts[0]) {
        let normalized = "\(parts[1]) \(parts[2]) \(parts[3]) \(parts[4])"
        if let d = makeFormatter("MMM d HH:mm:ss yyyy").date(from: normalized) {
            return d
        }
    }
    return nil
}

/// Computes a bounded jittered exponential backoff duration in seconds.
///
/// Honors `retryAfterSeconds` as a server-mandated floor when present and > 0
/// (bounded only by `maxRetryAfterSeconds`, never clamped to `maxDelay`, and jittered upward).
/// Clamps `attempt` to 30 to avoid floating point overflow.
public func computeJitteredBackoff(
    attempt: UInt32,
    baseDelay: TimeInterval = 0.5,
    maxDelay: TimeInterval = 30.0,
    retryAfterSeconds: UInt64? = nil,
    jitterFactor: Double = 0.5
) -> TimeInterval {
    let safeAttempt = min(attempt, 30)
    let safeJitter = max(0.0, min(jitterFactor, 1.0))

    if let ra = retryAfterSeconds, ra > 0 {
        let boundedSeconds = min(ra, maxRetryAfterSeconds)
        let retryDelay = Double(boundedSeconds)
        let multiplier = 1.0 + Double.random(in: 0.0...1.0) * safeJitter
        return max(retryDelay, retryDelay * multiplier)
    }

    let exponentialMultiplier = Double(1 << safeAttempt)
    let rawDelay = min(maxDelay, baseDelay * exponentialMultiplier)
    let multiplier = (1.0 - safeJitter) + Double.random(in: 0.0...1.0) * safeJitter
    return max(0.0, rawDelay * multiplier)
}

extension NRouterError: LocalizedError, CustomStringConvertible {
    public var errorDescription: String? {
        switch self {
        case let .transport(message):
            return "nRouter transport error: \(redactKeys(message))"
        case let .configuration(message):
            return "nRouter configuration error: \(redactKeys(message))"
        default:
            guard let body else { return "nRouter request failed" }
            let msg = redactKeys(body.message)
            guard let code = body.code else { return msg }
            return "\(msg) (\(code))"
        }
    }

    public var description: String {
        errorDescription ?? "nRouter error"
    }
}

/// Redacts nRouter keys, provider API keys, Meta LLM|* keys, Bearer tokens, and JWTs from arbitrary strings.
public func redactKeys(_ string: String) -> String {
    var masked = string

    if let metaRegex = try? NSRegularExpression(pattern: "LLM\\|[A-Za-z0-9._|-]{8,}") {
        let range = NSRange(masked.startIndex..<masked.endIndex, in: masked)
        masked = metaRegex.stringByReplacingMatches(in: masked, range: range, withTemplate: "LLM|***")
    }

    if let bearerRegex = try? NSRegularExpression(pattern: "(?i)\\bBearer\\s+[A-Za-z0-9._~+/-]+=*") {
        let range = NSRange(masked.startIndex..<masked.endIndex, in: masked)
        masked = bearerRegex.stringByReplacingMatches(in: masked, range: range, withTemplate: "Bearer [REDACTED]")
    }

    if let jwtRegex = try? NSRegularExpression(pattern: "\\beyJ[A-Za-z0-9_-]{10,}\\.[A-Za-z0-9_-]{10,}\\.[A-Za-z0-9_-]+") {
        let range = NSRange(masked.startIndex..<masked.endIndex, in: masked)
        masked = jwtRegex.stringByReplacingMatches(in: masked, range: range, withTemplate: "[REDACTED_JWT]")
    }

    if let nrouterRegex = try? NSRegularExpression(pattern: "sk-nrouter-[A-Za-z0-9._-]{4,}") {
        let range = NSRange(masked.startIndex..<masked.endIndex, in: masked)
        masked = nrouterRegex.stringByReplacingMatches(in: masked, range: range, withTemplate: "sk-nrouter-***")
    }

    guard let genericRegex = try? NSRegularExpression(pattern: "\\bsk-[A-Za-z0-9._-]{6,}") else {
        return masked
    }
    let genericRange = NSRange(masked.startIndex..<masked.endIndex, in: masked)
    let matches = genericRegex.matches(in: masked, range: genericRange)
    for match in matches.reversed() {
        if let r = Range(match.range, in: masked) {
            let token = String(masked[r])
            if !token.starts(with: "sk-nrouter") {
                masked.replaceSubrange(r, with: "sk-***")
            }
        }
    }
    return masked
}

/// Structured gateway error envelope.
public struct NRouterErrorEnvelope: Equatable, Sendable {
    public var code: String?
    public var message: String?
    public var param: String?
    public var type: String?

    public init(code: String? = nil, message: String? = nil, param: String? = nil, type: String? = nil) {
        self.code = code
        self.message = message
        self.param = param
        self.type = type
    }
}

/// Parses a gateway error JSON payload into a structured NRouterErrorEnvelope.
public func parseGatewayErrorEnvelope(data: Data) -> NRouterErrorEnvelope {
    guard let json = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else {
        let text = String(data: data, encoding: .utf8)
        return NRouterErrorEnvelope(message: text.map(redactKeys))
    }
    let node = (json["error"] as? [String: Any]) ?? json
    let msg = (node["message"] as? String) ?? (json["message"] as? String)
    let code = (node["code"] as? String) ?? (json["code"] as? String)
    let param = (node["param"] as? String) ?? (json["param"] as? String)
    let type = (node["type"] as? String) ?? (json["type"] as? String)
    return NRouterErrorEnvelope(
        code: code,
        message: msg.map(redactKeys),
        param: param,
        type: type
    )
}

/// Formats an NRouterError into a human-readable, log-safe diagnostic string,
/// masking all API keys.
public func formatError(_ error: NRouterError) -> String {
    var parts: [String] = []
    switch error {
    case .request: parts.append("[request]")
    case .guardrailBlocked: parts.append("[guardrail_blocked]")
    case .authentication: parts.append("[authentication]")
    case .credit: parts.append("[credit]")
    case .budgetExceeded: parts.append("[budget_exceeded]")
    case .notFound: parts.append("[not_found]")
    case .rateLimit: parts.append("[rate_limit]")
    case .service: parts.append("[service]")
    case .regionUnavailable: parts.append("[region_unavailable]")
    case .other: parts.append("[other]")
    case .transport: parts.append("[transport]")
    case .configuration: parts.append("[configuration]")
    }

    if let b = error.body {
        if let status = b.status { parts.append("HTTP \(status)") }
        if let code = b.code { parts.append("code=\(code)") }
        if let param = b.param { parts.append("param=\(param)") }
        if let reqId = b.requestID { parts.append("requestId=\(reqId)") }
        if let src = b.limitSource { parts.append("limitSource=\(src)") }
        if let ra = b.retryAfter { parts.append("retryAfter=\(ra)s") }
        parts.append(": \(redactKeys(b.message))")
    } else {
        parts.append(": \(redactKeys(error.localizedDescription))")
    }
    return parts.joined(separator: " ")
}

