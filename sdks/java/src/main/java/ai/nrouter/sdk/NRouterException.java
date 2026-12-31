package ai.nrouter.sdk;

/** Typed gateway refusal for the native Java HTTP surface. */
public final class NRouterException extends RuntimeException {
    public enum Kind {
        REQUEST, GUARDRAIL_BLOCKED, AUTHENTICATION, CREDIT, BUDGET_EXCEEDED,
        NOT_FOUND, RATE_LIMIT, SERVICE, OTHER, TRANSPORT, CONFIGURATION,
        /** A 403 about where a model, or nRouter itself, may be used; {@code code()} names which. Never retryable. */
        REGION_UNAVAILABLE
    }

    private final Kind kind;
    private final String code;
    private final String param;
    private final String type;
    private final int status;
    private final NRouterResponseMeta meta;
    private final Long retryAfter;

    NRouterException(Kind kind, String message, String code, int status, NRouterResponseMeta meta) {
        this(kind, message, code, null, null, status, meta, null);
    }

    NRouterException(Kind kind, String message, String code, int status, NRouterResponseMeta meta, Long retryAfter) {
        this(kind, message, code, null, null, status, meta, retryAfter);
    }

    NRouterException(Kind kind, String message, String code, String param, String type, int status, NRouterResponseMeta meta, Long retryAfter) {
        super(redactKeys(message));
        this.kind = kind;
        this.code = code;
        this.param = param;
        this.type = type;
        this.status = status;
        this.meta = meta;
        this.retryAfter = retryAfter;
    }

    static NRouterException gateway(String message, String code, int status, NRouterResponseMeta meta) {
        return gateway(message, code, null, null, status, meta, null);
    }

    static NRouterException gateway(String message, String code, int status, NRouterResponseMeta meta, Long retryAfter) {
        return gateway(message, code, null, null, status, meta, retryAfter);
    }

    static NRouterException gateway(String message, String code, String param, String type, int status, NRouterResponseMeta meta, Long retryAfter) {
        if (code == null && status == 402 && meta != null) {
            String ls = meta.limitSource();
            if ("plan_allowance_exhausted".equals(ls) || "plan_required".equals(ls)) {
                code = ls;
            }
        }
        if (code == null && status == 400 && meta != null && "blocked".equals(meta.guardrails())) {
            code = "guardrail_blocked";
        }
        return new NRouterException(classify(code, type, message, status, meta), message, code, param, type, status, meta, retryAfter);
    }

    static NRouterException transport(String message) {
        return new NRouterException(Kind.TRANSPORT, redactKeys(message), null, null, null, 0, null, null);
    }

    static NRouterException transport(String message, int status, NRouterResponseMeta meta) {
        return new NRouterException(Kind.TRANSPORT, redactKeys(message), null, null, null, status, meta, null);
    }

    static NRouterException configuration(String message) {
        return new NRouterException(Kind.CONFIGURATION, redactKeys(message), "configuration_error", null, null, 0, null, null);
    }

    private static Kind classify(String code, String type, String message, int status, NRouterResponseMeta meta) {
        if (code != null) {
            switch (code) {
                case "invalid_request":
                case "input_too_large":
                case "max_output_tokens_too_large":
                case "max_output_tokens_too_small":
                case "context_ceiling_missing":
                case "payload_too_large":
                case "fallback_not_allowed":
                case "guardrail_not_found":
                case "guardrail_misconfigured":
                case "image_input_unsupported":
                case "pot_route_feature_unsupported":
                case "cost_band_unsatisfiable":
                case "waf_method_not_allowed":
                case "waf_uri_too_long":
                case "waf_malformed_path":
                case "waf_malformed_headers":
                case "waf_ambiguous_length":
                case "waf_headers_too_large":
                case "waf_unsupported_media_type":
                case "waf_body_too_large":
                case "waf_body_too_complex":
                case "waf_body_read_timeout": return Kind.REQUEST;
                case "guardrail_blocked": return Kind.GUARDRAIL_BLOCKED;
                case "invalid_api_key":
                case "company_sign_in_required":
                case "key_blocked":
                case "byok_credential_rejected": return Kind.AUTHENTICATION;
                case "insufficient_credits":
                case "plan_allowance_exhausted":
                case "plan_required":
                case "insufficient_promo_credit":
                case "insufficient_hack_credit":
                case "byok_plan_required":
                case "card_required": return Kind.CREDIT;
                case "budget_exceeded": return Kind.BUDGET_EXCEEDED;
                case "model_not_found": return Kind.NOT_FOUND;
                case "rate_limit_exceeded":
                case "tpm_limit_exceeded":
                case "pot_spend_limit_exceeded":
                case "byok_fair_use_exceeded":
                case "repeated_failed_request": return Kind.RATE_LIMIT;
                case "credit_check_failed":
                case "service_unavailable":
                case "rate_limit_unavailable":
                case "platform_maintenance":
                case "upstream_error": return Kind.SERVICE;
                case "model_unavailable_in_region":
                case "model_unavailable_for_organization":
                case "organization_details_required":
                case "nrouter_unavailable_in_region": return Kind.REGION_UNAVAILABLE;
                // 403 permission/policy refusals, 404 non-model not_found,
                // 409 BYOK credential unavailable, 502 body_too_large and
                // 504 timeout: no dedicated kind, so OTHER carries code + status.
                case "model_denied_by_org":
                case "model_denied_by_team":
                case "model_denied_by_key":
                case "model_not_on_key_host":
                case "host_not_allowed_for_key":
                case "key_model_not_allowed":
                case "org_web_search_disabled":
                case "not_found":
                case "body_too_large":
                case "timeout":
                case "byok_credential_unavailable": return Kind.OTHER;
                default: return Kind.OTHER;
            }
        }
        if (type != null) {
            if ("guardrail_blocked".equals(type)) {
                return Kind.GUARDRAIL_BLOCKED;
            }
            if ("service_unavailable".equals(type)) {
                return Kind.SERVICE;
            }
        }
        String lower = message == null ? "" : message.trim().toLowerCase(java.util.Locale.ROOT);
        switch (status) {
            case 400:
                if (lower.contains("guardrail") || (meta != null && "blocked".equals(meta.guardrails()))) {
                    return Kind.GUARDRAIL_BLOCKED;
                }
                return Kind.REQUEST;
            case 405:
            case 408:
            case 413:
            case 414:
            case 415:
            case 422:
            case 431:
                return Kind.REQUEST;
            case 401: return Kind.AUTHENTICATION;
            case 402: return lower.startsWith("budget") ? Kind.BUDGET_EXCEEDED : Kind.CREDIT;
            case 403:
            case 409: return Kind.OTHER; // permission or credential-state refusal: the base kind keeps the status
            case 404: return lower.contains("model") ? Kind.NOT_FOUND : Kind.OTHER;
            case 425: return Kind.SERVICE;
            case 429: return Kind.RATE_LIMIT;
            case 502:
            case 503: return Kind.SERVICE;
            case 504: return Kind.OTHER;
            default: return Kind.OTHER;
        }
    }

    public Kind kind() { return kind; }
    public String code() { return code; }
    public String param() { return param; }
    public String type() { return type; }
    public int status() { return status; }
    public NRouterResponseMeta meta() { return meta; }
    public java.util.Optional<Long> retryAfter() { return java.util.Optional.ofNullable(retryAfter); }
    public String requestId() { return meta != null ? meta.requestId() : null; }
    public String limitSource() { return meta != null ? meta.limitSource() : null; }
    public String authReason() { return meta != null ? meta.authReason() : null; }
    public String guardrails() { return meta != null ? meta.guardrails() : null; }
    public boolean isRetryable() {
        if (status == 408 || status == 504
                || "body_too_large".equals(code)
                || "repeated_failed_request".equals(code)
                || "timeout".equals(code)
                || "waf_body_read_timeout".equals(code)) {
            return false;
        }
        if (status == 425) {
            return true;
        }
        return kind == Kind.RATE_LIMIT || kind == Kind.SERVICE || kind == Kind.TRANSPORT;
    }

    public static final long MAX_RETRY_AFTER_SECONDS = 86400L;

    private static final java.util.regex.Pattern RFC850_DATE_PATTERN =
            java.util.regex.Pattern.compile("^(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),\\s+(\\d{2}-[A-Za-z]{3}-\\d{2}\\s+\\d{2}:\\d{2}:\\d{2})\\s+(?:GMT|UTC)$");
    private static final java.util.regex.Pattern ASCTIME_DATE_PATTERN =
            java.util.regex.Pattern.compile("^(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\\s+([A-Za-z]{3})\\s+(\\d{1,2})\\s+(\\d{2}:\\d{2}:\\d{2})\\s+(\\d{4})$");
    private static final java.time.format.DateTimeFormatter RFC850_FORMATTER =
            java.time.format.DateTimeFormatter.ofPattern("dd-MMM-uu HH:mm:ss", java.util.Locale.US)
                    .withResolverStyle(java.time.format.ResolverStyle.STRICT);
    private static final java.time.format.DateTimeFormatter ASCTIME_FORMATTER =
            java.time.format.DateTimeFormatter.ofPattern("MMM d HH:mm:ss uuuu", java.util.Locale.US)
                    .withResolverStyle(java.time.format.ResolverStyle.STRICT);

    public static Long parseRetryAfter(String raw) {
        return parseRetryAfter(raw, java.time.Instant.now());
    }

    public static Long parseRetryAfter(String raw, java.time.Instant now) {
        if (raw == null) return null;
        String trimmed = raw.trim();
        if (trimmed.isEmpty()) return null;

        try {
            long delta = Long.parseLong(trimmed);
            if (delta < 0) return null;
            return Math.min(delta, MAX_RETRY_AFTER_SECONDS);
        } catch (NumberFormatException ignored) {}

        java.time.Instant parsedInstant = parseHttpDate(trimmed, now);
        if (parsedInstant == null) return null;
        long diffMs = parsedInstant.toEpochMilli() - now.toEpochMilli();
        if (diffMs <= 0L) return 0L;
        long seconds = (diffMs + 999L) / 1000L;
        return Math.min(seconds, MAX_RETRY_AFTER_SECONDS);
    }

    private static java.time.Instant parseHttpDate(String trimmed, java.time.Instant now) {
        try {
            String candidate = trimmed.endsWith(" UTC")
                    ? trimmed.substring(0, trimmed.length() - 3) + "GMT"
                    : trimmed;
            return java.time.ZonedDateTime.parse(candidate, java.time.format.DateTimeFormatter.RFC_1123_DATE_TIME)
                    .toInstant();
        } catch (Exception ignored) {}

        java.util.regex.Matcher rfc850 = RFC850_DATE_PATTERN.matcher(trimmed);
        if (rfc850.matches()) {
            try {
                java.time.LocalDateTime dt = java.time.LocalDateTime.parse(rfc850.group(1), RFC850_FORMATTER);
                int nowYear = now.atZone(java.time.ZoneOffset.UTC).getYear();
                if (dt.getYear() - nowYear > 50) {
                    dt = dt.minusYears(100);
                }
                return dt.toInstant(java.time.ZoneOffset.UTC);
            } catch (Exception ignored) {
                return null;
            }
        }

        java.util.regex.Matcher asctime = ASCTIME_DATE_PATTERN.matcher(trimmed);
        if (asctime.matches()) {
            try {
                String normalized = asctime.group(1) + " " + asctime.group(2) + " "
                        + asctime.group(3) + " " + asctime.group(4);
                java.time.LocalDateTime dt = java.time.LocalDateTime.parse(normalized, ASCTIME_FORMATTER);
                return dt.toInstant(java.time.ZoneOffset.UTC);
            } catch (Exception ignored) {
                return null;
            }
        }
        return null;
    }

    public static java.time.Duration computeJitteredBackoff(int attempt, java.time.Duration baseDelay, java.time.Duration maxDelay, Long retryAfterSeconds) {
        int safeAttempt = Math.max(0, Math.min(attempt, 30));
        if (baseDelay == null || baseDelay.isNegative() || baseDelay.isZero()) {
            baseDelay = java.time.Duration.ofMillis(500);
        }
        if (maxDelay == null || maxDelay.isNegative() || maxDelay.isZero()) {
            maxDelay = java.time.Duration.ofSeconds(30);
        }
        if (retryAfterSeconds != null && retryAfterSeconds > 0) {
            long boundedSeconds = Math.min(retryAfterSeconds, MAX_RETRY_AFTER_SECONDS);
            long retryMs = boundedSeconds * 1000L;
            double factor = 1.0 + 0.5 * Math.random();
            return java.time.Duration.ofMillis(Math.max(retryMs, (long) (retryMs * factor)));
        }
        long exp = 1L << safeAttempt;
        long rawMs = baseDelay.toMillis() * exp;
        long cappedMs = Math.min(rawMs, maxDelay.toMillis());
        double factor = 0.5 + 0.5 * Math.random();
        return java.time.Duration.ofMillis((long) (cappedMs * factor));
    }

    private static final java.util.regex.Pattern META_KEY_PATTERN =
            java.util.regex.Pattern.compile("LLM\\|[A-Za-z0-9._|-]{8,}");
    private static final java.util.regex.Pattern BEARER_PATTERN =
            java.util.regex.Pattern.compile("(?i)\\bBearer\\s+[A-Za-z0-9._~+/-]+=*");
    private static final java.util.regex.Pattern JWT_PATTERN =
            java.util.regex.Pattern.compile("\\beyJ[A-Za-z0-9_-]{10,}\\.[A-Za-z0-9_-]{10,}\\.[A-Za-z0-9_-]+");
    private static final java.util.regex.Pattern NROUTER_KEY_PATTERN =
            java.util.regex.Pattern.compile("\\bsk-nrouter-[A-Za-z0-9._-]{4,}");
    private static final java.util.regex.Pattern GENERIC_KEY_PATTERN =
            java.util.regex.Pattern.compile("\\bsk-[A-Za-z0-9._-]{6,}");

    public static String redactKeys(String input) {
        if (input == null) return null;
        String masked = META_KEY_PATTERN.matcher(input).replaceAll("LLM|***");
        masked = BEARER_PATTERN.matcher(masked).replaceAll("Bearer [REDACTED]");
        masked = JWT_PATTERN.matcher(masked).replaceAll("[REDACTED_JWT]");
        masked = NROUTER_KEY_PATTERN.matcher(masked).replaceAll("sk-nrouter-***");
        java.util.regex.Matcher m = GENERIC_KEY_PATTERN.matcher(masked);
        StringBuilder sb = new StringBuilder();
        while (m.find()) {
            String token = m.group();
            if (token.startsWith("sk-nrouter")) {
                m.appendReplacement(sb, java.util.regex.Matcher.quoteReplacement(token));
            } else {
                m.appendReplacement(sb, "sk-***");
            }
        }
        m.appendTail(sb);
        return sb.toString();
    }

    public static String formatError(NRouterException e) {
        if (e == null) return "";
        StringBuilder sb = new StringBuilder();
        sb.append("[").append(e.kind() != null ? e.kind().name().toLowerCase(java.util.Locale.ROOT) : "unknown").append("]");
        if (e.status() > 0) {
            sb.append(" HTTP ").append(e.status());
        }
        if (e.code() != null && !e.code().isBlank()) {
            sb.append(" code=").append(e.code());
        }
        if (e.param() != null && !e.param().isBlank()) {
            sb.append(" param=").append(e.param());
        }
        if (e.type() != null && !e.type().isBlank()) {
            sb.append(" type=").append(e.type());
        }
        if (e.meta() != null && e.meta().requestId() != null && !e.meta().requestId().isBlank()) {
            sb.append(" req_id=").append(e.meta().requestId());
        }
        String msg = e.getMessage();
        if (msg != null && !msg.isBlank()) {
            sb.append(" : ").append(redactKeys(msg));
        }
        return sb.toString();
    }

    @Override
    public String toString() {
        return formatError(this);
    }

    public static final class NRouterErrorEnvelope {
        private final String code;
        private final String message;
        private final String param;
        private final String type;

        public NRouterErrorEnvelope(String code, String message, String param, String type) {
            this.code = code;
            this.message = message;
            this.param = param;
            this.type = type;
        }

        public String code() { return code; }
        public String message() { return message; }
        public String param() { return param; }
        public String type() { return type; }
    }

    private static final com.fasterxml.jackson.databind.ObjectMapper SHARED_MAPPER =
            new com.fasterxml.jackson.databind.ObjectMapper();

    public static NRouterErrorEnvelope parseGatewayErrorEnvelope(String jsonString) {
        if (jsonString == null || jsonString.isBlank()) {
            return new NRouterErrorEnvelope(null, null, null, null);
        }
        try {
            com.fasterxml.jackson.databind.JsonNode parsed = SHARED_MAPPER.readTree(jsonString);
            com.fasterxml.jackson.databind.JsonNode node = parsed != null && parsed.has("error") ? parsed.get("error") : parsed;
            if (node == null) {
                return new NRouterErrorEnvelope(null, null, null, null);
            }
            String code = node.hasNonNull("code") ? node.get("code").asText() : (parsed.hasNonNull("code") ? parsed.get("code").asText() : null);
            String message = node.hasNonNull("message") ? node.get("message").asText() : (parsed.hasNonNull("message") ? parsed.get("message").asText() : null);
            String param = node.hasNonNull("param") ? node.get("param").asText() : (parsed.hasNonNull("param") ? parsed.get("param").asText() : null);
            String type = node.hasNonNull("type") ? node.get("type").asText() : (parsed.hasNonNull("type") ? parsed.get("type").asText() : null);
            return new NRouterErrorEnvelope(code, redactKeys(message), param, type);
        } catch (Exception ignored) {
            return new NRouterErrorEnvelope(null, redactKeys(jsonString), null, null);
        }
    }
}

