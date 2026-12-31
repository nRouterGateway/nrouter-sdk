package ai.nrouter.sdk

/**
 * Why the gateway refused a request.
 *
 * Subclasses map one-to-one to the `errors` block of
 * `spec/nrouter-sdk-spec.json`. The gateway's stable [NRouterErrorBody.code]
 * decides the type — not the HTTP status, which cannot separate
 * `invalid_request` from `guardrail_blocked` (both 400) nor
 * `rate_limit_exceeded` from `tpm_limit_exceeded` (both 429).
 */
public sealed class NRouterError(
    message: String,
    /** The gateway payload, or `null` when the request never reached it. */
    public val body: NRouterErrorBody? = null,
    cause: Throwable? = null,
) : Exception(redactKeys(message), cause) {

    /** `invalid_request` (400) — invalid JSON or request shape. */
    public class Request(body: NRouterErrorBody) : NRouterError(body.describe(), body)

    /** `guardrail_blocked` (400) — a guardrail rule denied the request. */
    public class GuardrailBlocked(body: NRouterErrorBody) : NRouterError(body.describe(), body)

    /** `invalid_api_key` (401) — virtual-key authentication refused. */
    public class Authentication(body: NRouterErrorBody) : NRouterError(body.describe(), body)

    /** `insufficient_credits` (402) — the credit reserve failed. Top up. */
    public class Credit(body: NRouterErrorBody) : NRouterError(body.describe(), body)

    /**
     * A BUDGET ceiling (402), not a shortfall.
     *
     * Three conditions share 402 and two are budget ceilings, whose fix is the
     * OPPOSITE of a credit shortfall's: raise the budget, not top up. Telling a
     * customer whose budget is exhausted to add money is a wrong answer
     * delivered confidently.
     */
    public class BudgetExceeded(body: NRouterErrorBody) : NRouterError(body.describe(), body)


    /** `model_not_found` (404) — alias absent or invisible to this tenant. */
    public class NotFound(body: NRouterErrorBody) : NRouterError(body.describe(), body)

    /** `rate_limit_exceeded` / `tpm_limit_exceeded` (429). */
    public class RateLimit(body: NRouterErrorBody) : NRouterError(body.describe(), body)

    /** `credit_check_failed` / `service_unavailable` (503). */
    public class Service(body: NRouterErrorBody) : NRouterError(body.describe(), body)

    /**
     * A 403 about where a model, or nRouter itself, may be used. `body.code` names which of the
     * four. Never retryable.
     */
    public class RegionUnavailable(body: NRouterErrorBody) : NRouterError(body.describe(), body)

    /** A code this SDK version does not know. Deliberately not re-classified. */
    public class Other(body: NRouterErrorBody) : NRouterError(body.describe(), body)

    /**
     * The request left this process and got no answer — DNS, TLS, a dropped
     * connection, a timeout. Retryable.
     *
     * [cause] is the exception that ended the call, kept so an intermittent
     * failure can be diagnosed: the message names its class and, when it wraps
     * another, the root cause (`UnknownHostException`, `SSLHandshakeException`,
     * `SocketTimeoutException`, ...). The message is redacted like every other,
     * and so is the attached cause: it is the original exception unless a
     * message reachable through its cause chain or suppressed exceptions
     * carries a key (or there are too many to inspect), in which case it is a
     * redacted copy that keeps each class name and stack trace but not the
     * original exception types. `@JvmOverloads` keeps the
     * one-argument constructor that code compiled against earlier versions
     * links to.
     */
    public class Transport @JvmOverloads constructor(message: String, cause: Throwable? = null) :
        NRouterError(redactKeys(transportMessage(message, cause)), cause = redactedCause(cause))

    public class Configuration(message: String) : NRouterError(redactKeys(message))

    /**
     * Whether retrying the identical request could plausibly succeed.
     *
     * False for every permanent 4xx: retrying there burns quota and cannot
     * change the answer.
     */
    public val isRetryable: Boolean
        get() {
            val status = body?.status
            val code = body?.code
            if (status == 408 || status == 504
                || code == "body_too_large"
                || code == "repeated_failed_request"
                || code == "timeout"
                || code == "waf_body_read_timeout"
            ) {
                return false
            }
            if (status == 425) return true
            return this is RateLimit || this is Service || this is Transport
        }

    public val requestId: String? get() = body?.requestId
    public val limitSource: String? get() = body?.limitSource
    public val authReason: String? get() = body?.authReason
    public val retryAfter: Long? get() = body?.retryAfter
    public val guardrails: String? get() = body?.guardrails
    public val meta: NRouterResponseMeta? get() = body?.meta

    public companion object {
        /**
         * Classify a gateway refusal.
         *
         * Three signals, in order, because no single one is sufficient:
         *
         * 1. **`code`**, when present — the only thing separating
         *    `rate_limit_exceeded` from `tpm_limit_exceeded`. The gateway's WAF
         *    and its upstream passthrough send one.
         * 2. **status**, otherwise. The gateway's main error path emits
         *    `{"error":{"type","message"}}` with **no code at all**, so this is
         *    the ordinary case, not the fallback it looks like.
         * 3. **the message**, to split the two 400s. With no code the message is
         *    the only signal present; calling every 400 a request error makes
         *    [GuardrailBlocked] unreachable and tells a caller to fix a body
         *    that was never the problem.
         */
        @JvmStatic
        public fun fromCode(body: NRouterErrorBody): NRouterError = when (body.code) {
            "invalid_request",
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
            "waf_body_read_timeout",
            -> Request(body)
            "guardrail_blocked" -> GuardrailBlocked(body)
            "invalid_api_key", "company_sign_in_required", "key_blocked", "byok_credential_rejected" -> Authentication(body)
            "insufficient_credits", "plan_allowance_exhausted", "plan_required",
            "insufficient_promo_credit", "insufficient_hack_credit",
            "byok_plan_required", "card_required",
            -> Credit(body)
            "budget_exceeded" -> BudgetExceeded(body)
            "model_not_found" -> NotFound(body)
            "rate_limit_exceeded", "tpm_limit_exceeded", "pot_spend_limit_exceeded",
            "byok_fair_use_exceeded", "repeated_failed_request",
            -> RateLimit(body)
            "credit_check_failed", "service_unavailable", "rate_limit_unavailable",
            "platform_maintenance", "upstream_error",
            -> Service(body)
            "model_unavailable_in_region",
            "model_unavailable_for_organization",
            "organization_details_required",
            "nrouter_unavailable_in_region",
            -> RegionUnavailable(body)
            // 403 policy/permission refusals, 404 non-model not_found,
            // 409 BYOK credential unavailable, 502 body_too_large, and
            // 504 timeout: no dedicated class, so Other carries code + status.
            "model_denied_by_org", "model_denied_by_team", "model_denied_by_key",
            "model_not_on_key_host", "host_not_allowed_for_key",
            "key_model_not_allowed", "org_web_search_disabled",
            "not_found", "body_too_large", "timeout",
            "byok_credential_unavailable",
            -> Other(body)
            null -> when {
                body.type == "guardrail_blocked" -> GuardrailBlocked(body)
                body.type == "service_unavailable" -> Service(body)
                else -> when (body.status) {
                    400 -> if (body.guardrails == "blocked" || body.message.contains("guardrail", ignoreCase = true)) {
                        GuardrailBlocked(body)
                    } else {
                        Request(body)
                    }
                    405, 408, 413, 414, 415, 422, 431 -> Request(body)
                    401 -> Authentication(body)
                    // A permission or credential-state refusal with no code: Other keeps the status.
                    403, 409 -> Other(body)
                    // The gateway's own wording is the only discriminator, and it
                    // is stable: GatewayError::{BudgetExceeded,
                    // ScopedBudgetExceeded} both start their Display with "budget".
                    402 -> if (body.message.trimStart().startsWith("budget", ignoreCase = true)) {
                        BudgetExceeded(body)
                    } else {
                        Credit(body)
                    }
                    // Scoped to MODELS. A 404 is also a missing video job or an
                    // unknown MCP server; calling those `model_not_found` is a
                    // wrong answer with a confident code.
                    404 -> if (body.message.contains("model", ignoreCase = true)) {
                        NotFound(body)
                    } else {
                        Other(body)
                    }
                    429 -> RateLimit(body)
                    502, 503 -> Service(body)
                    504 -> Other(body)
                    else -> Other(body)
                }
            }
            else -> Other(body)
        }

        public const val MAX_RETRY_AFTER_SECONDS: Long = 86400L

        private val RFC850_DATE_REGEX: Regex = Regex(
            """^(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),\s+(\d{2}-[A-Za-z]{3}-\d{2}\s+\d{2}:\d{2}:\d{2})\s+(?:GMT|UTC)$"""
        )
        private val ASCTIME_DATE_REGEX: Regex = Regex(
            """^(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\s+([A-Za-z]{3})\s+(\d{1,2})\s+(\d{2}:\d{2}:\d{2})\s+(\d{4})$"""
        )
        private val RFC850_FORMATTER: java.time.format.DateTimeFormatter =
            java.time.format.DateTimeFormatter.ofPattern("dd-MMM-uu HH:mm:ss", java.util.Locale.US)
                .withResolverStyle(java.time.format.ResolverStyle.STRICT)
        private val ASCTIME_FORMATTER: java.time.format.DateTimeFormatter =
            java.time.format.DateTimeFormatter.ofPattern("MMM d HH:mm:ss uuuu", java.util.Locale.US)
                .withResolverStyle(java.time.format.ResolverStyle.STRICT)

        /**
         * Parses an RFC 9110 Retry-After header value (delta-seconds or HTTP-date).
         */
        @JvmStatic
        public fun parseRetryAfter(raw: String?): Long? =
            parseRetryAfter(raw, java.time.Instant.now())

        /**
         * Parses an RFC 9110 Retry-After header value relative to [nowEpochSeconds].
         */
        @JvmStatic
        public fun parseRetryAfter(raw: String?, nowEpochSeconds: Long): Long? =
            parseRetryAfter(raw, java.time.Instant.ofEpochSecond(nowEpochSeconds))

        /**
         * Parses an RFC 9110 Retry-After header value relative to [now] using ceil rounding.
         */
        @JvmStatic
        public fun parseRetryAfter(raw: String?, now: java.time.Instant): Long? {
            if (raw.isNullOrBlank()) return null
            val trimmed = raw.trim()
            if (trimmed.all { it.isDigit() }) {
                val seconds = trimmed.toLongOrNull() ?: return MAX_RETRY_AFTER_SECONDS
                return seconds.coerceIn(0L, MAX_RETRY_AFTER_SECONDS)
            }
            val parsedInstant = parseHttpDate(trimmed, now) ?: return null
            val diffMs = parsedInstant.toEpochMilli() - now.toEpochMilli()
            if (diffMs <= 0L) return 0L
            val seconds = (diffMs + 999L) / 1000L
            return seconds.coerceAtMost(MAX_RETRY_AFTER_SECONDS)
        }

        private fun parseHttpDate(trimmed: String, now: java.time.Instant): java.time.Instant? {
            try {
                val candidate = if (trimmed.endsWith(" UTC")) {
                    trimmed.substring(0, trimmed.length - 3) + "GMT"
                } else {
                    trimmed
                }
                return java.time.ZonedDateTime.parse(
                    candidate,
                    java.time.format.DateTimeFormatter.RFC_1123_DATE_TIME,
                ).toInstant()
            } catch (_: Exception) {
            }

            RFC850_DATE_REGEX.matchEntire(trimmed)?.let { m ->
                return try {
                    var dt = java.time.LocalDateTime.parse(m.groupValues[1], RFC850_FORMATTER)
                    val nowYear = now.atZone(java.time.ZoneOffset.UTC).year
                    if (dt.year - nowYear > 50) {
                        dt = dt.minusYears(100)
                    }
                    dt.toInstant(java.time.ZoneOffset.UTC)
                } catch (_: Exception) {
                    null
                }
            }

            ASCTIME_DATE_REGEX.matchEntire(trimmed)?.let { m ->
                return try {
                    val normalized = "${m.groupValues[1]} ${m.groupValues[2]} ${m.groupValues[3]} ${m.groupValues[4]}"
                    java.time.LocalDateTime.parse(normalized, ASCTIME_FORMATTER)
                        .toInstant(java.time.ZoneOffset.UTC)
                } catch (_: Exception) {
                    null
                }
            }
            return null
        }

        /**
         * Computes a bounded jittered exponential backoff duration in milliseconds.
         *
         * Honors `retryAfterSeconds` as a server-mandated floor when non-null and > 0
         * (bounded only by `MAX_RETRY_AFTER_SECONDS`, never clamped to `maxDelayMs`, and jittered upward).
         * Clamps `attempt` to [0, 30] to prevent arithmetic overflow on 2^N.
         * Jitter factor distributes delays to avoid thundering herds.
         */
        @JvmStatic
        @JvmOverloads
        public fun computeJitteredBackoff(
            attempt: Int,
            baseDelayMs: Long = 500L,
            maxDelayMs: Long = 30000L,
            retryAfterSeconds: Long? = null,
            jitterFactor: Double = 0.5,
        ): Long {
            val safeAttempt = attempt.coerceIn(0, 30)
            val safeJitter = jitterFactor.coerceIn(0.0, 1.0)

            if (retryAfterSeconds != null && retryAfterSeconds > 0) {
                val boundedSeconds = retryAfterSeconds.coerceAtMost(MAX_RETRY_AFTER_SECONDS)
                val retryMs = boundedSeconds * 1000L
                val mult = 1.0 + Math.random() * safeJitter
                return (retryMs * mult).toLong().coerceAtLeast(retryMs)
            }

            val exp = 1L shl safeAttempt
            val rawMs = (baseDelayMs * exp).coerceAtMost(maxDelayMs)
            val mult = (1.0 - safeJitter) + Math.random() * safeJitter
            return (rawMs * mult).toLong().coerceAtLeast(0L)
        }
    }
}

/** The parsed gateway error payload plus the metadata worth acting on. */
public data class NRouterErrorBody(
    val message: String,
    val code: String? = null,
    val param: String? = null,
    val type: String? = null,
    val status: Int? = null,
    val requestId: String? = null,
    /**
     * On a 429: which limit measured the refusal. Never guessed — absent means
     * the gateway did not say, and a guess sends a customer to raise the wrong
     * limit.
     */
    val limitSource: String? = null,
    /** On a 401: the gateway's stable reason, e.g. `key_route_not_allowed`. */
    val authReason: String? = null,
    /** On a 429: duration in whole seconds to wait before retrying. */
    val retryAfter: Long? = null,
    /** Posture of the guardrail chain when reported by the gateway. */
    val guardrails: String? = null,
    /** Parsed response metadata when available. */
    val meta: NRouterResponseMeta? = null,
) {
    internal fun describe(): String = if (code != null) "${redactKeys(message)} ($code)" else redactKeys(message)
}

private val META_KEY_REGEX: Regex = Regex("""LLM\|[A-Za-z0-9._|-]{8,}""")
private val BEARER_REGEX: Regex = Regex("""(?i)\bBearer\s+[A-Za-z0-9._~+/-]+=*""")
private val JWT_REGEX: Regex = Regex("""\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+""")
private val NROUTER_KEY_REGEX: Regex = Regex("""\bsk-nrouter-[A-Za-z0-9._-]{4,}""")
private val GENERIC_KEY_REGEX: Regex = Regex("""\bsk-[A-Za-z0-9._-]{6,}""")

/** Redacts nRouter keys, provider API keys, Meta LLM|* keys, Bearer tokens, and JWTs to prevent credential leaks. */
public fun redactKeys(input: String): String {
    var masked = input.replace(META_KEY_REGEX, "LLM|***")
    masked = masked.replace(BEARER_REGEX, "Bearer [REDACTED]")
    masked = masked.replace(JWT_REGEX, "[REDACTED_JWT]")
    masked = masked.replace(NROUTER_KEY_REGEX, "sk-nrouter-***")
    return masked.replace(GENERIC_KEY_REGEX) { m ->
        if (m.value.startsWith("sk-nrouter")) m.value else "sk-***"
    }
}

/**
 * The message of a [NRouterError.Transport]: [message], then the class of the
 * exception that ended the call and, when that one wraps another, the root
 * cause's class and message. The walk is capped at [MAX_CAUSE_DEPTH] links, so
 * a cyclic cause chain ends there instead of looping.
 */
internal fun transportMessage(message: String, cause: Throwable?): String {
    if (cause == null) return message
    val root = causeChain(cause).last()
    val detail = if (root === cause) {
        cause.javaClass.name
    } else {
        val rootMessage = root.message?.let { ": $it" }.orEmpty()
        "${cause.javaClass.name}, caused by ${root.javaClass.name}$rootMessage"
    }
    return "$message ($detail)"
}

private const val MAX_CAUSE_DEPTH = 16

private fun causeChain(cause: Throwable): List<Throwable> =
    generateSequence(cause) { it.cause?.takeIf { next -> next !== it } }
        .take(MAX_CAUSE_DEPTH)
        .toList()

/** How many throwables [redactedCause] inspects before it stops trusting the graph. */
private const val MAX_CAUSE_NODES = 64

/**
 * Every throwable reachable from [root] through `cause` AND `suppressed`, or
 * `null` when there are more than [MAX_CAUSE_NODES] — a graph that cannot be
 * inspected in full cannot be declared clean.
 */
private fun reachable(root: Throwable): List<Throwable>? {
    val seen = java.util.Collections.newSetFromMap(java.util.IdentityHashMap<Throwable, Boolean>())
    val queue = ArrayDeque<Throwable>()
    queue.add(root)
    while (queue.isNotEmpty()) {
        val t = queue.removeFirst()
        if (!seen.add(t)) continue
        if (seen.size > MAX_CAUSE_NODES) return null
        t.cause?.let { queue.add(it) }
        t.suppressed.forEach { queue.add(it) }
    }
    return seen.toList()
}

/**
 * The cause a [NRouterError.Transport] attaches. Its message, its cause chain
 * and its suppressed exceptions are all printed by every logger, so a key in
 * any of them would leak around [redactKeys].
 *
 * The original exception is kept — a caller can still match on its type — only
 * when every throwable reachable through `cause` and `suppressed` is inspected
 * and none carries a key. Otherwise (a key anywhere, or a graph too large to
 * inspect in full) the cause is a tree of [RedactedCause] copies: the original
 * class names and stack traces survive in them, the original TYPES do not. That
 * trade is deliberate: a key never reaches a log to keep an `is IOException`.
 */
internal fun redactedCause(cause: Throwable?): Throwable? {
    if (cause == null) return null
    val all = reachable(cause)
    val leaks = all == null || all.any { t -> t.message?.let { redactKeys(it) != it } == true }
    if (!leaks) return cause
    return redactedCopy(cause)
}

/**
 * A redacted copy of [root], its cause chain and its suppressed exceptions.
 *
 * One copy per original throwable, found by identity, so a graph that shares a
 * node through several paths (a diamond through `cause` and `suppressed`) costs
 * one copy per node rather than one per path. A back edge to a node still being
 * copied (a cycle) is left out, as is anything past [MAX_CAUSE_DEPTH] levels or
 * [MAX_CAUSE_NODES] copies: left out, never attached raw.
 */
private fun redactedCopy(root: Throwable): Throwable {
    val copies = java.util.IdentityHashMap<Throwable, Throwable>()
    val inProgress = java.util.Collections.newSetFromMap(java.util.IdentityHashMap<Throwable, Boolean>())
    var budget = MAX_CAUSE_NODES
    fun copy(t: Throwable, depth: Int): Throwable? {
        copies[t]?.let { return it }
        if (t in inProgress || budget <= 0 || depth >= MAX_CAUSE_DEPTH) return null
        budget--
        inProgress.add(t)
        val redacted = RedactedCause(t, t.cause?.let { copy(it, depth + 1) })
        t.suppressed.forEach { s -> copy(s, depth + 1)?.let { if (it !== redacted) redacted.addSuppressed(it) } }
        inProgress.remove(t)
        copies[t] = redacted
        return redacted
    }
    return copy(root, 0) ?: RedactedCause(root, null)
}

/**
 * A redacted stand-in for one throwable: the original class name and redacted
 * message as its message, and the original stack trace.
 */
internal class RedactedCause(original: Throwable, cause: Throwable?) :
    Exception("${original.javaClass.name}: ${redactKeys(original.message.orEmpty())}", cause) {
    init {
        stackTrace = original.stackTrace
    }
}

/** Structured gateway error envelope. */
public data class NRouterErrorEnvelope(
    val code: String? = null,
    val message: String? = null,
    val param: String? = null,
    val type: String? = null,
)

/** Parses a gateway error JSON payload into a structured [NRouterErrorEnvelope]. */
public fun parseGatewayErrorEnvelope(jsonString: String): NRouterErrorEnvelope {
    if (jsonString.isBlank()) return NRouterErrorEnvelope()
    return try {
        val raw = org.json.JSONObject(jsonString)
        val node = raw.optJSONObject("error") ?: raw
        val msg = node.optString("message").ifEmpty { raw.optString("message").ifEmpty { null } }
        NRouterErrorEnvelope(
            code = node.optString("code").ifEmpty { raw.optString("code").ifEmpty { null } },
            message = msg?.let(::redactKeys),
            param = node.optString("param").ifEmpty { raw.optString("param").ifEmpty { null } },
            type = node.optString("type").ifEmpty { raw.optString("type").ifEmpty { null } },
        )
    } catch (_: Exception) {
        NRouterErrorEnvelope(message = redactKeys(jsonString))
    }
}

/** Formats an [NRouterError] into a human-readable, log-safe diagnostic string. */
public fun formatError(error: NRouterError): String {
    val body = error.body
    val kind = error::class.simpleName?.lowercase(java.util.Locale.ROOT) ?: "error"
    val parts = mutableListOf<String>()
    parts.add("[$kind]")
    if (body?.status != null && body.status > 0) {
        parts.add("HTTP ${body.status}")
    }
    if (!body?.code.isNullOrBlank()) {
        parts.add("code=${body?.code}")
    }
    if (!body?.param.isNullOrBlank()) {
        parts.add("param=${body?.param}")
    }
    if (!body?.type.isNullOrBlank()) {
        parts.add("type=${body?.type}")
    }
    if (!body?.requestId.isNullOrBlank()) {
        parts.add("req_id=${body?.requestId}")
    }
    val msg = error.message
    if (!msg.isNullOrBlank()) {
        parts.add(": ${redactKeys(msg)}")
    }
    return parts.joinToString(" ")
}


