package ai.nrouter.sdk;

import com.openai.client.OpenAIClient;
import com.openai.client.okhttp.OpenAIOkHttpClient;
import com.openai.core.Timeout;
import java.net.http.HttpClient;
import java.time.Duration;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/**
 * Factory for an OpenAI-compatible client pre-configured for nRouter.
 *
 * openai-java builds clients through a builder that returns the {@link OpenAIClient}
 * interface directly, so there's no class to subclass the way the Python/JS SDKs do —
 * this factory validates the key and returns the real client instead.
 */
public final class NRouter {

    private static final String DEFAULT_BASE_URL = "https://api.nrouter.ai/v1";
    private static final String ENV_KEY = "NROUTER_API_KEY";
    private static final String KEY_PREFIX = "sk-nrouter-";
    public static final String PROMPT_TEMPLATE_ID_FIELD = "nrouter_prompt_template_id";
    public static final String PROMPT_VERSION_ID_FIELD = "nrouter_prompt_version_id";
    public static final String PROMPT_VARIABLES_FIELD = "nrouter_prompt_variables";
    public static final String WEB_SEARCH_FIELD = "nrouter_web_search";
    public static final String CACHE_FIELD = "nrouter_cache";
    public static final String FALLBACKS_FIELD = "nrouter_fallbacks";
    public static final String OPTIMIZE_FIELD = "nrouter_optimize";
    public static final String COST_BAND_FIELD = "nrouter_cost_band";
    public static final String GUARDRAILS_FIELD = "nrouter_guardrails";
    public static final String HOST_FIELD = "nrouter_host";
    public static final String TAGS_FIELD = "nrouter_tags";
    /** Wire header name for per-request trace detail cap ({@code off}, {@code stages}, or {@code verbose}). */
    public static final String TRACE_HEADER = "x-nr-trace";
    /** Wire header name for per-request stage-level trace emission cap ({@code off}, {@code stages}, or {@code verbose}). */
    public static final String TRACE_STAGES_HEADER = "x-nr-trace-stages";
    /** Canonical per-request trace detail cap tokens for {@code x-nr-trace} and {@code x-nr-trace-stages}. */
    public static final java.util.List<String> TRACE_LEVEL_VALUES =
            Collections.unmodifiableList(Arrays.asList("off", "stages", "verbose"));
    private static final Set<String> VALID_TRACE_WIRE_VALUES =
            Set.of("off", "stages", "verbose", "0", "1", "true", "false");

    /** Canonical trace detail cap levels for {@code x-nr-trace} and {@code x-nr-trace-stages}. */
    public enum TraceLevel {
        OFF("off"),
        STAGES("stages"),
        VERBOSE("verbose");

        private final String wireValue;

        TraceLevel(String wireValue) {
            this.wireValue = wireValue;
        }

        public String wireValue() {
            return wireValue;
        }
    }
    public static final java.util.List<String> EXTRA_BODY_FIELDS =
            Collections.unmodifiableList(Arrays.asList(
                    PROMPT_TEMPLATE_ID_FIELD,
                    PROMPT_VERSION_ID_FIELD,
                    PROMPT_VARIABLES_FIELD,
                    WEB_SEARCH_FIELD,
                    CACHE_FIELD,
                    FALLBACKS_FIELD,
                    OPTIMIZE_FIELD,
                    COST_BAND_FIELD,
                    GUARDRAILS_FIELD,
                    HOST_FIELD,
                    TAGS_FIELD));
    private static final java.util.regex.Pattern HOST_KEY_PATTERN =
            java.util.regex.Pattern.compile("^[a-z0-9][a-z0-9_-]*$");
    /** The gateway accepts at most this many per-request fallback models. */
    public static final int MAX_FALLBACKS = 4;
    /** The gateway accepts at most this many distinct per-request guardrails. */
    public static final int MAX_GUARDRAILS = 8;
    /** The gateway accepts at most this many per-request tags. */
    public static final int MAX_TAGS = 16;
    /** Maximum UTF-8 byte length for a tag key. */
    public static final int MAX_TAG_KEY_BYTES = 64;
    /** Maximum UTF-8 byte length for a tag value. */
    public static final int MAX_TAG_VALUE_BYTES = 256;
    public static final java.util.List<String> OPTIMIZE_VALUES =
            Collections.unmodifiableList(Arrays.asList("quality", "balanced", "cost"));
    public static final java.util.List<String> COST_BAND_VALUES =
            Collections.unmodifiableList(Arrays.asList("low", "mid", "high"));
    public static final java.util.List<String> PROMPT_WIRE_FIELDS =
            Collections.unmodifiableList(Arrays.asList(
                    PROMPT_TEMPLATE_ID_FIELD, PROMPT_VERSION_ID_FIELD, PROMPT_VARIABLES_FIELD));
    public static final java.util.List<String> SYSTEM_VARIABLE_NAMES =
            Collections.unmodifiableList(Arrays.asList("org_name", "model", "timestamp", "user_id"));

    private static final Set<String> TENANCY_KEYS =
            Set.of("organizationid", "orgid", "teamid", "userid", "nrouterorg");

    private NRouter() {
    }

    /** True when a model family is served on /v1/messages rather than /v1/chat/completions. */
    public static boolean usesMessagesWire(String model) {
        return usesMessagesWire(model, null);
    }

    /** True when a model family is served on /v1/messages rather than /v1/chat/completions. */
    public static boolean usesMessagesWire(String model, String provider) {
        if (model != null) {
            String m = model.toLowerCase();
            if (m.contains("claude") || m.contains("anthropic") || m.contains("haiku") || m.contains("sonnet") || m.contains("opus")) {
                return true;
            }
        }
        if (provider != null && provider.toLowerCase().contains("anthropic")) {
            return true;
        }
        return false;
    }

    /** Reads the API key from the {@code NROUTER_API_KEY} environment variable. */
    public static OpenAIClient create() {
        return create(System.getenv(ENV_KEY));
    }

    public static OpenAIClient create(String apiKey) {
        return create(apiKey, DEFAULT_BASE_URL);
    }

    public static OpenAIClient create(String apiKey, String baseUrl) {
        String resolved = resolveApiKey(apiKey);
        return OpenAIOkHttpClient.builder()
                .apiKey(resolved)
                .baseUrl(baseUrl != null ? baseUrl : DEFAULT_BASE_URL)
                // Both Java surfaces share one timeout profile, including the
                // margin beyond the gateway's longest healthy stream.
                .timeout(OPENAI_TIMEOUT)
                // NOT the library default of 2. The gateway reserves credit once
                // per customer request and owns retry and failover; a client-side
                // retry of a billed POST is a second call and a second bill, with
                // no idempotency key to deduplicate on.
                .maxRetries(0)
                .build();
    }

    /**
     * The timeout profile for the vendor OpenAI-compatible surface.
     *
     * <p>{@code request} is a whole-exchange ceiling and {@code read} is the gap
     * between bytes; the OkHttp-backed client can express both, so it does. The
     * native {@link NRouterHttpClient} can only express the connect and
     * whole-exchange halves and therefore handles long-lived response bodies
     * separately.
     */
    private static final Timeout OPENAI_TIMEOUT = Timeout.builder()
            .connect(NRouterHttpClient.DEFAULT_CONNECT_TIMEOUT)
            .read(NRouterHttpClient.DEFAULT_READ_TIMEOUT)
            .write(NRouterHttpClient.DEFAULT_WRITE_TIMEOUT)
            .request(NRouterHttpClient.DEFAULT_REQUEST_TIMEOUT)
            .build();

    static Timeout timeoutProfile() {
        return OPENAI_TIMEOUT;
    }

    /** Native Java 11 surface with raw nRouter metadata and typed errors. */
    public static NRouterHttpClient httpClient(String apiKey) {
        return httpClient(apiKey, DEFAULT_BASE_URL);
    }

    /** Native Java 11 surface pointed at a custom gateway. */
    public static NRouterHttpClient httpClient(String apiKey, String baseUrl) {
        return new NRouterHttpClient(
                resolveApiKey(apiKey),
                baseUrl != null ? baseUrl : DEFAULT_BASE_URL);
    }

    /**
     * Native Java 11 surface over a transport you built — proxy, connection
     * pool, executor, TLS. The SDK's own defaults are what you are replacing;
     * nothing here is layered back on top of yours.
     */
    public static NRouterHttpClient httpClient(String apiKey, String baseUrl, HttpClient http) {
        return httpClient(apiKey, baseUrl, http, NRouterHttpClient.DEFAULT_REQUEST_TIMEOUT);
    }

    /**
     * Native Java 11 surface over your transport and your whole-exchange
     * ceiling. The ceiling still applies only to buffered requests: SSE and
     * binary downloads are never bounded by a total.
     */
    public static NRouterHttpClient httpClient(
            String apiKey, String baseUrl, HttpClient http, Duration requestTimeout) {
        return new NRouterHttpClient(
                resolveApiKey(apiKey),
                baseUrl != null ? baseUrl : DEFAULT_BASE_URL,
                http,
                requestTimeout);
    }

    /**
     * Native Java 11 surface over custom transport, timeouts, and tracing/session context.
     */
    public static NRouterHttpClient httpClient(
            String apiKey,
            String baseUrl,
            HttpClient http,
            Duration requestTimeout,
            String traceId,
            String sessionId) {
        return httpClient(apiKey, baseUrl, http, requestTimeout, traceId, sessionId, null, null);
    }

    /**
     * Native Java 11 surface over custom transport, timeouts, tracing/session context, tags, and compression.
     */
    public static NRouterHttpClient httpClient(
            String apiKey,
            String baseUrl,
            HttpClient http,
            Duration requestTimeout,
            String traceId,
            String sessionId,
            String tags,
            Boolean compress) {
        return httpClient(apiKey, baseUrl, http, requestTimeout, traceId, sessionId, tags, compress, null);
    }

    /**
     * Native Java 11 surface over custom transport, timeouts, tracing/session context, tags, compression, and host pin.
     */
    public static NRouterHttpClient httpClient(
            String apiKey,
            String baseUrl,
            HttpClient http,
            Duration requestTimeout,
            String traceId,
            String sessionId,
            String tags,
            Boolean compress,
            String host) {
        return new NRouterHttpClient(
                resolveApiKey(apiKey),
                baseUrl != null ? baseUrl : DEFAULT_BASE_URL,
                http != null ? http : NRouterHttpClient.defaultHttpClient(),
                requestTimeout != null ? requestTimeout : NRouterHttpClient.DEFAULT_REQUEST_TIMEOUT,
                NRouterHttpClient.DEFAULT_BODY_IDLE_TIMEOUT,
                traceId,
                sessionId,
                tags,
                compress,
                host);
    }

    /**
     * Validates a trace detail cap for {@code x-nr-trace} or {@code x-nr-trace-stages}.
     */
    public static String formatTrace(String value, String optionName) {
        String name = (optionName == null || optionName.isEmpty()) ? "trace" : optionName;
        if (value == null || value.contains("\r") || value.contains("\n")) {
            throw new IllegalArgumentException(name + " must not contain CRLF characters");
        }
        String trimmed = value.trim();
        if (!VALID_TRACE_WIRE_VALUES.contains(trimmed)) {
            throw new IllegalArgumentException(
                    name + " must be one of \"off\", \"stages\", or \"verbose\" "
                            + "(aliases: \"0\", \"1\", \"true\", \"false\"); got \"" + trimmed + "\".");
        }
        return trimmed;
    }

    /**
     * Validates a lowercase host key for {@code nrouter_host} and {@code x-nr-host}
     * ({@code ^[a-z0-9][a-z0-9_-]*$}, no CRLF). The host set is open.
     */
    public static String formatHost(String host) {
        if (host == null || host.contains("\r") || host.contains("\n")
                || !HOST_KEY_PATTERN.matcher(host).matches()) {
            throw new IllegalArgumentException(
                    "host must be a lowercase host key matching ^[a-z0-9][a-z0-9_-]*$; "
                            + "it maps onto the gateway field nrouter_host and header x-nr-host.");
        }
        return host;
    }

    /** Builds an extra-body map pinning {@code nrouter_host}. */
    public static Map<String, Object> hostExtraBody(String host) {
        Map<String, Object> out = new LinkedHashMap<>();
        out.put(HOST_FIELD, formatHost(host));
        return out;
    }

    /** Extracts trace routing headers from response metadata. */
    public static Map<String, String> extractTraceHeaders(NRouterResponseMeta meta) {
        return NRouterResponseMeta.extractTraceHeaders(meta);
    }

    /** Extracts trace routing headers from a headers map. */
    public static Map<String, String> extractTraceHeaders(Map<String, String> headers) {
        return NRouterResponseMeta.extractTraceHeaders(headers);
    }

    /** Injects trace and session context into an existing headers map. */
    public static Map<String, String> withTraceContext(Map<String, String> headers, String traceId, String sessionId) {
        return NRouterResponseMeta.withTraceContext(headers, traceId, sessionId);
    }

    public static Map<String, Object> buildExtraBody(
            String promptTemplateId,
            Map<String, String> promptVariables,
            java.util.List<String> guardrailIds,
            Boolean cache) {
        return buildExtraBody(promptTemplateId, null, promptVariables, guardrailIds, cache);
    }

    public static Map<String, Object> buildExtraBody(
            String promptTemplateId,
            String promptVersionId,
            Map<String, String> promptVariables,
            java.util.List<String> guardrailIds,
            Boolean cache) {
        return buildExtraBody(promptTemplateId, promptVersionId, promptVariables, guardrailIds, cache, null);
    }

    public static Map<String, Object> buildExtraBody(
            String promptTemplateId,
            String promptVersionId,
            Map<String, String> promptVariables,
            java.util.List<String> guardrailIds,
            Boolean cache,
            String host) {
        return buildExtraBody(FeatureOptions.builder()
                .promptTemplateId(promptTemplateId)
                .promptVersionId(promptVersionId)
                .promptVariables(promptVariables)
                .guardrails(guardrailIds)
                .cache(cache)
                .host(host)
                .build());
    }

    /**
     * Maps typed {@link FeatureOptions} onto the closed set of gateway {@code extra_body_fields}.
     */
    public static Map<String, Object> buildExtraBody(FeatureOptions options) {
        Map<String, Object> out = new LinkedHashMap<>();
        if (options == null) {
            return out;
        }
        boolean hasTemplateId = options.promptTemplateId() != null && !options.promptTemplateId().isBlank();
        if (hasTemplateId) {
            out.put(PROMPT_TEMPLATE_ID_FIELD, options.promptTemplateId());
        }
        if (options.promptVersionId() != null && !options.promptVersionId().isBlank()) {
            if (!hasTemplateId) {
                throw new IllegalArgumentException(
                        "promptVersionId requires promptTemplateId; the gateway refuses nrouter_prompt_version_id without nrouter_prompt_template_id.");
            }
            out.put(PROMPT_VERSION_ID_FIELD, options.promptVersionId().trim());
        }
        if (options.promptVariables() != null && !options.promptVariables().isEmpty()) {
            out.put(PROMPT_VARIABLES_FIELD, new LinkedHashMap<>(options.promptVariables()));
        }
        if (options.webSearch() != null) {
            out.put(WEB_SEARCH_FIELD, options.webSearch());
        }
        if (Boolean.FALSE.equals(options.cache())) {
            out.put(CACHE_FIELD, false);
        }
        if (options.fallbacks() != null && !options.fallbacks().isEmpty()) {
            out.put(FALLBACKS_FIELD, overrideNames(options.fallbacks(), "fallbacks", MAX_FALLBACKS, false));
        }
        if (options.optimize() != null && !options.optimize().isEmpty()) {
            if (!OPTIMIZE_VALUES.contains(options.optimize())) {
                throw new IllegalArgumentException(
                        "optimize must be \"quality\", \"balanced\", or \"cost\"; it maps onto the gateway field nrouter_optimize and applies to nrouter/auto only.");
            }
            out.put(OPTIMIZE_FIELD, options.optimize());
        }
        if (options.costBand() != null && !options.costBand().isEmpty()) {
            if (!COST_BAND_VALUES.contains(options.costBand())) {
                throw new IllegalArgumentException(
                        "costBand must be \"low\", \"mid\", or \"high\"; it maps onto the gateway field nrouter_cost_band and applies to cost-mode nrouter/auto requests only.");
            }
            out.put(COST_BAND_FIELD, options.costBand());
        }
        if (options.guardrails() != null && !options.guardrails().isEmpty()) {
            out.put(GUARDRAILS_FIELD, overrideNames(options.guardrails(), "guardrailIds", MAX_GUARDRAILS, true));
        }
        if (options.host() != null && !options.host().isEmpty()) {
            out.put(HOST_FIELD, formatHost(options.host()));
        }
        if (options.tags() != null && !options.tags().isEmpty()) {
            out.put(TAGS_FIELD, validateTags(options.tags()));
        }
        return out;
    }

    private static Map<String, String> validateTags(Map<String, String> tags) {
        if (tags.size() > MAX_TAGS) {
            throw new IllegalArgumentException(
                    "tags carries " + tags.size() + " entries; the gateway accepts at most "
                            + MAX_TAGS + " entries for nrouter_tags.");
        }
        Map<String, String> out = new LinkedHashMap<>();
        for (Map.Entry<String, String> entry : tags.entrySet()) {
            String key = entry.getKey();
            String value = entry.getValue();
            if (key == null || key.isBlank()) {
                throw new IllegalArgumentException("tags contains an empty key; every tag key must be non-empty.");
            }
            if (value == null) {
                throw new IllegalArgumentException("tags value for \"" + key + "\" must be a non-null string.");
            }
            if (key.getBytes(java.nio.charset.StandardCharsets.UTF_8).length > MAX_TAG_KEY_BYTES) {
                throw new IllegalArgumentException(
                        "tag key \"" + key + "\" exceeds " + MAX_TAG_KEY_BYTES + " UTF-8 bytes.");
            }
            if (value.getBytes(java.nio.charset.StandardCharsets.UTF_8).length > MAX_TAG_VALUE_BYTES) {
                throw new IllegalArgumentException(
                        "tag value for \"" + key + "\" exceeds " + MAX_TAG_VALUE_BYTES + " UTF-8 bytes.");
            }
            out.put(key, value);
        }
        return Collections.unmodifiableMap(out);
    }

    /** Typed builder for all 11 gateway {@code extra_body_fields}. */
    public static final class FeatureOptions {
        private final String promptTemplateId;
        private final String promptVersionId;
        private final Map<String, ?> promptVariables;
        private final Boolean webSearch;
        private final Boolean cache;
        private final java.util.List<String> fallbacks;
        private final String optimize;
        private final String costBand;
        private final java.util.List<String> guardrails;
        private final String host;
        private final Map<String, String> tags;

        private FeatureOptions(Builder b) {
            this.promptTemplateId = b.promptTemplateId;
            this.promptVersionId = b.promptVersionId;
            this.promptVariables = b.promptVariables == null ? null
                    : Collections.unmodifiableMap(new LinkedHashMap<>(b.promptVariables));
            this.webSearch = b.webSearch;
            this.cache = b.cache;
            this.fallbacks = b.fallbacks == null ? null : java.util.List.copyOf(b.fallbacks);
            this.optimize = b.optimize;
            this.costBand = b.costBand;
            this.guardrails = b.guardrails == null ? null : java.util.List.copyOf(b.guardrails);
            this.host = b.host;
            this.tags = b.tags == null ? null : Collections.unmodifiableMap(new LinkedHashMap<>(b.tags));
        }

        public static Builder builder() { return new Builder(); }

        public String promptTemplateId() { return promptTemplateId; }
        public String promptVersionId() { return promptVersionId; }
        public Map<String, ?> promptVariables() { return promptVariables; }
        public Boolean webSearch() { return webSearch; }
        public Boolean cache() { return cache; }
        public java.util.List<String> fallbacks() { return fallbacks; }
        public String optimize() { return optimize; }
        public String costBand() { return costBand; }
        public java.util.List<String> guardrails() { return guardrails; }
        public String host() { return host; }
        public Map<String, String> tags() { return tags; }

        public static final class Builder {
            private String promptTemplateId;
            private String promptVersionId;
            private Map<String, ?> promptVariables;
            private Boolean webSearch;
            private Boolean cache;
            private java.util.List<String> fallbacks;
            private String optimize;
            private String costBand;
            private java.util.List<String> guardrails;
            private String host;
            private Map<String, String> tags;

            public Builder promptTemplateId(String promptTemplateId) { this.promptTemplateId = promptTemplateId; return this; }
            public Builder promptVersionId(String promptVersionId) { this.promptVersionId = promptVersionId; return this; }
            public Builder promptVariables(Map<String, ?> promptVariables) { this.promptVariables = promptVariables; return this; }
            public Builder webSearch(Boolean webSearch) { this.webSearch = webSearch; return this; }
            public Builder cache(Boolean cache) { this.cache = cache; return this; }
            public Builder fallbacks(java.util.List<String> fallbacks) { this.fallbacks = fallbacks; return this; }
            public Builder optimize(String optimize) { this.optimize = optimize; return this; }
            public Builder costBand(String costBand) { this.costBand = costBand; return this; }
            public Builder guardrails(java.util.List<String> guardrails) { this.guardrails = guardrails; return this; }
            public Builder host(String host) { this.host = host; return this; }
            public Builder tags(Map<String, String> tags) { this.tags = tags; return this; }
            public FeatureOptions build() { return new FeatureOptions(this); }
        }
    }

    /**
     * Validates a per-request override list (fallbacks or add-only guardrails).
     * A blank entry is refused rather than dropped, because silently shortening
     * the list drops a safety control or fallback the caller asked for.
     */
    private static java.util.List<String> overrideNames(
            java.util.List<String> entries, String field, int ceiling, boolean requireDistinct) {
        java.util.List<String> names = new java.util.ArrayList<>();
        for (String entry : entries) {
            if (entry == null || entry.isBlank()) {
                throw new IllegalArgumentException(
                        field + " contains an empty entry; every entry must be a non-empty name.");
            }
            String name = entry.strip();
            if (requireDistinct && names.contains(name)) {
                throw new IllegalArgumentException(
                        field + " names \"" + name + "\" twice; entries must be distinct.");
            }
            names.add(name);
        }
        if (names.size() > ceiling) {
            throw new IllegalArgumentException(
                    field + " carries " + names.size() + " entries; the gateway accepts at most "
                            + ceiling + " entries.");
        }
        return Collections.unmodifiableList(names);
    }

    public static void vetExtra(Map<String, ?> extra) {
        if (extra == null) {
            return;
        }
        for (String key : extra.keySet()) {
            if (TENANCY_KEYS.contains(normalizeKey(key))) {
                throw new IllegalArgumentException(
                        "extraBody must not carry the tenancy field \"" + key
                                + "\". The gateway resolves organization, team, and user from the API key.");
            }
            if ("__proto__".equals(key)) {
                throw new IllegalArgumentException("extraBody must not carry a \"__proto__\" key.");
            }
        }
    }

    public static PromptSelection promptTemplate(String templateId) {
        return promptTemplate(templateId, null);
    }

    public static PromptSelection promptTemplate(String templateId, Map<String, String> variables) {
        return promptTemplate(templateId, variables, null);
    }

    public static PromptSelection promptTemplate(
            String templateId, Map<String, String> variables, String versionId) {
        if (templateId == null || templateId.trim().isEmpty()) {
            throw new IllegalArgumentException(
                    "promptTemplate requires a template id. Use promptVariables() to render the assigned prompt.");
        }
        String trimmedVersion = (versionId != null && !versionId.trim().isEmpty()) ? versionId.trim() : null;
        return new PromptSelection(templateId.trim(), trimmedVersion, variables);
    }

    public static PromptSelection promptVariables(Map<String, String> variables) {
        return new PromptSelection(null, null, variables);
    }

    public static PromptSelection withVariables(PromptSelection selection, Map<String, String> more) {
        Map<String, String> merged = new LinkedHashMap<>();
        if (selection.variables() != null) {
            merged.putAll(selection.variables());
        }
        if (more != null) {
            merged.putAll(more);
        }
        return new PromptSelection(selection.templateId(), selection.versionId(), merged);
    }

    public static Map<String, Object> promptExtraBody(PromptSelection selection) {
        return buildExtraBody(selection.templateId(), selection.versionId(), selection.variables(), null, null);
    }

    public static java.util.List<String> systemVariableConflicts(Map<String, String> variables) {
        if (variables == null || variables.isEmpty()) {
            return Collections.emptyList();
        }
        java.util.List<String> conflicts = new java.util.ArrayList<>();
        for (String name : SYSTEM_VARIABLE_NAMES) {
            if (variables.containsKey(name)) {
                conflicts.add(name);
            }
        }
        return conflicts;
    }

    public static boolean isClaudeModel(String model, String provider) {
        return containsIgnoreCase(model, "claude")
                || containsIgnoreCase(model, "anthropic")
                || containsIgnoreCase(model, "haiku")
                || containsIgnoreCase(model, "sonnet")
                || containsIgnoreCase(model, "opus")
                || containsIgnoreCase(provider, "anthropic");
    }

    public static Map<String, Double> buildSamplingParams(
            boolean advanced,
            String model,
            String provider,
            Double temperature,
            Double topP) {
        if (!advanced) {
            return Collections.emptyMap();
        }
        if (temperature != null) {
            requireUsable("temperature", temperature, null);
        }
        if (topP != null) {
            requireUsable("top_p", topP, 1.0);
        }
        boolean topPSet = topP != null && topP.doubleValue() != 1.0;
        boolean suppressTemperature = topPSet && isClaudeModel(model, provider);
        Map<String, Double> out = new LinkedHashMap<>();
        if (temperature != null && !suppressTemperature) {
            out.put("temperature", temperature);
        }
        if (topPSet) {
            out.put("top_p", topP);
        }
        return out;
    }

    public static final class PromptSelection {
        private final String templateId;
        private final String versionId;
        private final Map<String, String> variables;

        private PromptSelection(String templateId, String versionId, Map<String, String> variables) {
            this.templateId = templateId;
            this.versionId = versionId;
            this.variables = variables == null ? null : Collections.unmodifiableMap(new LinkedHashMap<>(variables));
        }

        public String templateId() {
            return templateId;
        }

        public String versionId() {
            return versionId;
        }

        public Map<String, String> variables() {
            return variables;
        }
    }

    private static String resolveApiKey(String apiKey) {
        if (apiKey == null || !apiKey.startsWith(KEY_PREFIX)) {
            throw new IllegalArgumentException(
                    "nRouter API keys must start with '" + KEY_PREFIX
                            + "'; pass apiKey or set " + ENV_KEY + ".");
        }
        return apiKey;
    }

    private static String normalizeKey(String key) {
        return key.toLowerCase(Locale.ROOT).replace("_", "");
    }

    private static boolean containsIgnoreCase(String value, String needle) {
        return value != null && value.toLowerCase(Locale.ROOT).contains(needle);
    }

    private static void requireUsable(String name, double value, Double max) {
        if (!Double.isFinite(value)) {
            throw new IllegalArgumentException(name + " must be a finite number.");
        }
        if (value < 0 || (max != null && value > max)) {
            String range = max == null ? "0 or greater" : "between 0 and " + max;
            throw new IllegalArgumentException(name + " must be " + range + ", got " + value + ".");
        }
    }
}
