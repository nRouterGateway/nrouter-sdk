package ai.nrouter.sdk;

import java.net.http.HttpHeaders;
import java.util.List;

/** The customer-visible x-nr-* response headers; the set is fixed by spec/nrouter-sdk-spec.json. */
public final class NRouterResponseMeta {
    /** Closed-set wire tokens for the {@code x-nr-guardrails} response header. */
    public static final class GuardrailStatus {
        public static final String NONE = "none";
        public static final String MONITOR = "monitor";
        public static final String REDACTED = "redacted";
        public static final String PASS = "pass";
        public static final String PARTIAL = "partial";
        public static final String BLOCKED = "blocked";
        public static final String UNAVAILABLE = "unavailable";

        public static final List<String> VALUES = List.of(
                NONE, MONITOR, REDACTED, PASS, PARTIAL, BLOCKED, UNAVAILABLE);

        private GuardrailStatus() {}
    }

    /** Closed-set wire tokens for the {@code x-nr-compression} response header. */
    public static final class CompressionStatus {
        public static final String APPLIED = "applied";
        public static final String NOT_REQUESTED = "not_requested";
        public static final String OFF = "off";
        public static final String SKIPPED = "skipped";

        public static final List<String> VALUES = List.of(
                APPLIED, NOT_REQUESTED, OFF, SKIPPED);

        /** Exact case-sensitive parser; returns {@code null} for absent or unrecognized tokens. */
        public static String parse(String value) {
            if (value == null) {
                return null;
            }
            return VALUES.contains(value) ? value : null;
        }

        private CompressionStatus() {}
    }

    /** Every customer-visible response header this SDK parses. */
    public static final List<String> HEADER_NAMES = List.of(
            "x-nr-request-id",
            "x-nr-latency-ms",
            "x-nr-trace-id",
            "x-nr-request-cost",
            "x-nr-cost-status",
            "x-nr-model",
            "x-nr-host",
            "x-nr-input-tokens",
            "x-nr-output-tokens",
            "x-nr-total-tokens",
            "x-nr-cache-read-tokens",
            "x-nr-cache-write-tokens",
            "x-nr-limit-source",
            "x-nr-budget-warning",
            "x-nr-guardrails",
            "x-nr-auth-reason",
            "x-nr-response-cache",
            "x-nr-response-cache-age",
            "x-nr-compression",
            "x-nr-routing",
            "x-nr-attempts",
            "x-nr-intent",
            "x-nr-funding-source",
            "x-nr-byok-fallback",
            "x-nr-pot-fallback",
            "x-nr-allowance-reset",
            "x-nr-model-deprecated",
            "x-nr-deprecation-notice");

    private final String requestId;
    private final Long latencyMs;
    private final String traceId;
    private final Double cost;
    private final String costStatus;
    private final String model;
    private final String host;
    private final Long inputTokens;
    private final Long outputTokens;
    private final Long totalTokens;
    private final Long cacheReadTokens;
    private final Long cacheWriteTokens;
    private final String limitSource;
    private final String budgetWarning;
    private final String guardrails;
    private final String authReason;
    private final String responseCache;
    private final Long responseCacheAge;
    private final String compression;
    private final String routing;
    private final Long attempts;
    private final String intent;
    private final String fundingSource;
    private final String byokFallback;
    private final String potFallback;
    private final Long allowanceReset;
    private final Boolean modelDeprecated;
    private final String deprecationNotice;

    private NRouterResponseMeta(HttpHeaders headers) {
        requestId = value(headers, "x-nr-request-id");
        // integer(), not decimal(): the gateway sends whole milliseconds, so a
        // fractional or garbage value is a mangled header rather than a
        // latency a caller should chart.
        latencyMs = integer(headers, "x-nr-latency-ms");
        traceId = value(headers, "x-nr-trace-id");
        cost = decimal(headers, "x-nr-request-cost");
        costStatus = value(headers, "x-nr-cost-status");
        model = value(headers, "x-nr-model");
        host = value(headers, "x-nr-host");
        inputTokens = integer(headers, "x-nr-input-tokens");
        outputTokens = integer(headers, "x-nr-output-tokens");
        totalTokens = integer(headers, "x-nr-total-tokens");
        cacheReadTokens = integer(headers, "x-nr-cache-read-tokens");
        cacheWriteTokens = integer(headers, "x-nr-cache-write-tokens");
        limitSource = value(headers, "x-nr-limit-source");
        budgetWarning = value(headers, "x-nr-budget-warning");
        guardrails = value(headers, "x-nr-guardrails");
        authReason = value(headers, "x-nr-auth-reason");
        responseCache = value(headers, "x-nr-response-cache");
        responseCacheAge = integer(headers, "x-nr-response-cache-age");
        compression = value(headers, "x-nr-compression");
        routing = value(headers, "x-nr-routing");
        attempts = integer(headers, "x-nr-attempts");
        intent = value(headers, "x-nr-intent");
        fundingSource = value(headers, "x-nr-funding-source");
        byokFallback = value(headers, "x-nr-byok-fallback");
        potFallback = value(headers, "x-nr-pot-fallback");
        allowanceReset = integer(headers, "x-nr-allowance-reset");
        modelDeprecated = flag(headers, "x-nr-model-deprecated");
        deprecationNotice = value(headers, "x-nr-deprecation-notice");
    }

    public static NRouterResponseMeta fromHeaders(HttpHeaders headers) {
        return new NRouterResponseMeta(headers);
    }

    private static String value(HttpHeaders headers, String name) {
        return headers.firstValue(name).orElse(null);
    }

    private static Boolean flag(HttpHeaders headers, String name) {
        String raw = value(headers, name);
        if (raw == null) {
            return null;
        }
        String trimmed = raw.trim();
        if ("true".equals(trimmed)) {
            return Boolean.TRUE;
        }
        if ("false".equals(trimmed)) {
            return Boolean.FALSE;
        }
        return null;
    }

    private static final java.util.regex.Pattern UNSIGNED_DECIMAL =
            java.util.regex.Pattern.compile("^[0-9]+(?:\\.[0-9]+)?(?:[eE][-+]?[0-9]+)?$");
    private static final java.util.regex.Pattern NON_ZERO_DIGIT =
            java.util.regex.Pattern.compile("[1-9]");

    private static Double decimal(HttpHeaders headers, String name) {
        String raw = value(headers, name);
        if (raw == null) {
            return null;
        }
        String trimmed = raw.trim();
        if (trimmed.isEmpty() || !UNSIGNED_DECIMAL.matcher(trimmed).matches()) {
            return null;
        }
        try {
            double parsed = Double.parseDouble(trimmed);
            if (!Double.isFinite(parsed) || parsed < 0.0) {
                return null;
            }
            if (parsed == 0.0) {
                int expIdx = trimmed.indexOf('e');
                if (expIdx < 0) {
                    expIdx = trimmed.indexOf('E');
                }
                String significand = expIdx >= 0 ? trimmed.substring(0, expIdx) : trimmed;
                if (NON_ZERO_DIGIT.matcher(significand).find()) {
                    return null;
                }
            }
            return parsed;
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static Long integer(HttpHeaders headers, String name) {
        try { return Long.valueOf(value(headers, name)); } catch (RuntimeException ignored) { return null; }
    }

    public String requestId() { return requestId; }
    /**
     * Milliseconds the gateway measured from edge arrival to response headers
     * ready. TIME TO HEADERS, not time to the last byte: on a streamed response
     * the headers precede the first token, so this is never a total-generation
     * figure.
     */
    public Long latencyMs() { return latencyMs; }
    /**
     * The gateway's OpenTelemetry trace id, {@code null} when no valid trace
     * exists. A caller may SEND {@code x-nr-trace-id} (and
     * {@code x-nr-session-id}) to correlate its own spans; the gateway
     * overwrites the response value with its own, so join on this one rather
     * than assuming it echoes what was sent.
     */
    public String traceId() { return traceId; }
    public Double cost() { return cost; }
    public String costStatus() { return costStatus; }
    public String model() { return model; }
    /** Lowercase key of the host that served the request ({@code x-nr-host}), or {@code null} on pre-provider refusals. */
    public String host() { return host; }
    public Long inputTokens() { return inputTokens; }
    public Long outputTokens() { return outputTokens; }
    public Long totalTokens() { return totalTokens; }
    public Long cacheReadTokens() { return cacheReadTokens; }
    public Long cacheWriteTokens() { return cacheWriteTokens; }
    public String limitSource() { return limitSource; }
    /** Set when this request crossed a soft budget you configured (it still served): {@code <scope> soft_budget <spend>/<ceiling>}. */
    public String budgetWarning() { return budgetWarning; }
    /**
     * Posture of the PRE-CALL guardrail chain: {@code none}, {@code monitor},
     * {@code redacted}, {@code pass}, {@code partial}, {@code blocked} or
     * {@code unavailable}, matched exactly and case-sensitively.
     *
     * <p>{@code redacted} means an enforcing chain REWROTE part of the prompt
     * (PII or keyword redaction) before the provider saw it, and the request
     * then served; {@code partial} means only that some content went
     * uninspected, never that anything was rewritten.
     *
     * <p>{@code null} means the gateway made NO guardrail claim about this
     * response, never "no guardrail applied" — that is the explicit
     * {@code none}. Posture only by design: policy name, policy id, detector
     * family, rule count and (for {@code partial}) which channel went
     * uninspected are all deliberately withheld.
     */
    public String guardrails() { return guardrails; }
    public String authReason() { return authReason; }
    public String responseCache() { return responseCache; }
    public Long responseCacheAge() { return responseCacheAge; }
    public String compression() { return compression; }
    public String routing() { return routing; }
    public Long attempts() { return attempts; }
    public String intent() { return intent; }
    public String fundingSource() { return fundingSource; }
    /**
     * Why a saved provider key attempt fell back to prepaid credits when BYOK
     * credit fallback is enabled (e.g. {@code credential_rejected},
     * {@code rate_limited}, {@code plan_inactive}); {@code null} on every other
     * response.
     */
    public String byokFallback() { return byokFallback; }
    /**
     * Why promo/hack credit did not fund a request charged to prepaid credits
     * under the organization's paid fallback (e.g. {@code pot_empty},
     * {@code window_day}); {@code null} on every other response.
     */
    public String potFallback() { return potFallback; }
    public Long allowanceReset() { return allowanceReset; }
    public Boolean modelDeprecated() { return modelDeprecated; }
    public String deprecationNotice() { return deprecationNotice; }
    public boolean isPriced() { return cost != null && Double.isFinite(cost) && cost >= 0.0 && "exact".equals(costStatus); }
    public boolean isCacheHit() { return "hit".equals(responseCache); }
    public boolean isCacheMiss() { return "miss".equals(responseCache); }
    public boolean isCacheBypass() { return "bypass".equals(responseCache); }
    public long cacheAgeSeconds() { return responseCacheAge != null ? responseCacheAge : 0L; }

    public static final class BudgetWarningInfo {
        private final String scope;
        private final double spend;
        private final double ceiling;

        public BudgetWarningInfo(String scope, double spend, double ceiling) {
            this.scope = scope;
            this.spend = spend;
            this.ceiling = ceiling;
        }

        public String scope() { return scope; }
        public double spend() { return spend; }
        public double ceiling() { return ceiling; }
    }

    /** Exact case-sensitive parsed value of {@code x-nr-compression}, or null if absent/unknown. */
    public String compressionStatus() {
        return CompressionStatus.parse(compression);
    }

    public BudgetWarningInfo parseBudgetWarning() {
        if (budgetWarning == null || budgetWarning.trim().isEmpty()) {
            return null;
        }
        String[] parts = budgetWarning.trim().split("\\s+");
        if (parts.length != 3 || !"soft_budget".equals(parts[1])) {
            return null;
        }
        String scope = parts[0];
        String[] amounts = parts[2].split("/");
        if (amounts.length != 2) {
            return null;
        }
        try {
            double spend = Double.parseDouble(amounts[0]);
            double ceiling = Double.parseDouble(amounts[1]);
            if (Double.isNaN(spend) || Double.isInfinite(spend) || spend < 0 ||
                Double.isNaN(ceiling) || Double.isInfinite(ceiling) || ceiling <= 0) {
                return null;
            }
            return new BudgetWarningInfo(scope, spend, ceiling);
        } catch (NumberFormatException e) {
            return null;
        }
    }

    /** Extract trace routing headers from response metadata. */
    public static java.util.Map<String, String> extractTraceHeaders(NRouterResponseMeta meta) {
        java.util.Map<String, String> out = new java.util.LinkedHashMap<>();
        if (meta != null && meta.requestId() != null && !meta.requestId().isEmpty()) {
            out.put("x-nr-request-id", meta.requestId());
        }
        return out;
    }

    /** Extract trace routing headers from a header map. */
    public static java.util.Map<String, String> extractTraceHeaders(java.util.Map<String, String> headers) {
        java.util.Map<String, String> out = new java.util.LinkedHashMap<>();
        if (headers == null) {
            return out;
        }
        for (java.util.Map.Entry<String, String> entry : headers.entrySet()) {
            String kl = entry.getKey().toLowerCase(java.util.Locale.ROOT);
            if ("x-nr-request-id".equals(kl) || "x-nr-trace-id".equals(kl) || "x-nr-session-id".equals(kl)) {
                out.put(kl, entry.getValue());
            }
        }
        return out;
    }

    /** Inject trace context headers, rejecting CRLF characters. */
    public static java.util.Map<String, String> withTraceContext(
            java.util.Map<String, String> headers, String traceId, String sessionId) {
        if (traceId != null && (traceId.contains("\r") || traceId.contains("\n"))) {
            throw new IllegalArgumentException("traceId must not contain CRLF characters");
        }
        if (sessionId != null && (sessionId.contains("\r") || sessionId.contains("\n"))) {
            throw new IllegalArgumentException("sessionId must not contain CRLF characters");
        }
        java.util.Map<String, String> out = new java.util.LinkedHashMap<>();
        if (headers != null) {
            for (java.util.Map.Entry<String, String> entry : headers.entrySet()) {
                if (!entry.getValue().contains("\r") && !entry.getValue().contains("\n")) {
                    out.put(entry.getKey(), entry.getValue());
                }
            }
        }
        if (traceId != null && !traceId.isEmpty()) {
            out.put("x-nr-trace-id", traceId);
        }
        if (sessionId != null && !sessionId.isEmpty()) {
            out.put("x-nr-session-id", sessionId);
        }
        return out;
    }
}

