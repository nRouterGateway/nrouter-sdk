package ai.nrouter.sdk;

import static org.junit.jupiter.api.Assertions.*;

import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.io.OutputStream;
import java.net.Authenticator;
import java.net.CookieHandler;
import java.net.InetSocketAddress;
import java.net.ProxySelector;
import java.net.http.HttpClient;
import java.net.http.HttpHeaders;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.net.http.WebSocket;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.Executor;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.stream.Collectors;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLParameters;
import org.junit.jupiter.api.Test;

class NRouterHttpClientTest {
    private static final class SeenRequest {
        final String method;
        final String path;
        final String authorization;
        final String accept;
        final String contentType;
        final byte[] body;

        SeenRequest(String method, String path, String authorization, String accept, String contentType, byte[] body) {
            this.method = method;
            this.path = path;
            this.authorization = authorization;
            this.accept = accept;
            this.contentType = contentType;
            this.body = body;
        }
    }

    /**
     * Delegates to a real client while recording the {@link HttpRequest} it was
     * handed.
     *
     * <p>This exists because the behavioural tests below cannot decide the
     * question on their own: today's JDK stops the per-request timer once
     * response HEADERS arrive, so a slow BODY survives whether or not the SDK
     * set a timeout, and a behavioural assertion stays green under the mutation
     * it is supposed to catch. What the SDK actually promises is a property of
     * the request it builds, so assert that directly.
     */
    private static final class RecordingHttpClient extends HttpClient {
        private final HttpClient delegate;
        final List<HttpRequest> sent = new CopyOnWriteArrayList<>();

        RecordingHttpClient(HttpClient delegate) {
            this.delegate = delegate;
        }

        @Override
        public <T> HttpResponse<T> send(HttpRequest request, HttpResponse.BodyHandler<T> handler)
                throws IOException, InterruptedException {
            sent.add(request);
            return delegate.send(request, handler);
        }

        @Override
        public <T> CompletableFuture<HttpResponse<T>> sendAsync(
                HttpRequest request, HttpResponse.BodyHandler<T> handler) {
            sent.add(request);
            return delegate.sendAsync(request, handler);
        }

        @Override
        public <T> CompletableFuture<HttpResponse<T>> sendAsync(
                HttpRequest request,
                HttpResponse.BodyHandler<T> handler,
                HttpResponse.PushPromiseHandler<T> pushPromiseHandler) {
            sent.add(request);
            return delegate.sendAsync(request, handler, pushPromiseHandler);
        }

        @Override public Optional<CookieHandler> cookieHandler() { return delegate.cookieHandler(); }
        @Override public Optional<Duration> connectTimeout() { return delegate.connectTimeout(); }
        @Override public Redirect followRedirects() { return delegate.followRedirects(); }
        @Override public Optional<ProxySelector> proxy() { return delegate.proxy(); }
        @Override public SSLContext sslContext() { return delegate.sslContext(); }
        @Override public SSLParameters sslParameters() { return delegate.sslParameters(); }
        @Override public Optional<Authenticator> authenticator() { return delegate.authenticator(); }
        @Override public Version version() { return delegate.version(); }
        @Override public Optional<Executor> executor() { return delegate.executor(); }
        @Override public WebSocket.Builder newWebSocketBuilder() { return delegate.newWebSocketBuilder(); }
    }

    @Test
    void publishesTheCompleteResponseHeaderContract() {
        // NAMED, never a magic count. The literal that used to sit here rotted
        // the day the gateway shipped x-nr-latency-ms and x-nr-trace-id, and a
        // number cannot say WHICH header went missing. Enumerating both
        // directions catches an addition, a removal and a rename.
        List<String> expected = List.of(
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
        assertEquals(expected.size(), NRouterResponseMeta.HEADER_NAMES.size());
        assertEquals(
                (long) expected.size(),
                NRouterResponseMeta.HEADER_NAMES.stream().distinct().count());
        for (String name : expected) {
            assertTrue(
                    NRouterResponseMeta.HEADER_NAMES.contains(name),
                    name + " is not read by this SDK");
        }
        assertTrue(expected.containsAll(NRouterResponseMeta.HEADER_NAMES));
    }

    @Test
    void latencyAndTraceReachTheMetadata() {
        // Both are advertised in HEADER_NAMES, so both owe a real parse site.
        // latencyMs is a Long: the gateway sends WHOLE milliseconds, so a
        // fractional value is a mangled header, not a latency to chart.
        NRouterResponseMeta meta = NRouterResponseMeta.fromHeaders(HttpHeaders.of(
                Map.of(
                        "x-nr-latency-ms", List.of("318"),
                        "x-nr-trace-id", List.of("4bf92f3577b34da6a3ce929d0e0e4736")),
                (a, b) -> true));
        assertEquals(Long.valueOf(318L), meta.latencyMs());
        assertEquals("4bf92f3577b34da6a3ce929d0e0e4736", meta.traceId());

        NRouterResponseMeta mangled = NRouterResponseMeta.fromHeaders(HttpHeaders.of(
                Map.of("x-nr-latency-ms", List.of("4.5")), (a, b) -> true));
        assertNull(mangled.latencyMs());

        NRouterResponseMeta byokFb = NRouterResponseMeta.fromHeaders(HttpHeaders.of(
                Map.of(
                        "x-nr-funding-source", List.of("credits"),
                        "x-nr-byok-fallback", List.of("plan_inactive")),
                (a, b) -> true));
        assertEquals("credits", byokFb.fundingSource());
        assertEquals("plan_inactive", byokFb.byokFallback());

        assertEquals(
                NRouterException.Kind.CREDIT,
                NRouterException.gateway("refused", "byok_plan_required", 402, null).kind());
        NRouterException cardRequired = NRouterException.gateway(
                "add a card to this organization's billing to use the API", "card_required", 402, null);
        assertEquals(NRouterException.Kind.CREDIT, cardRequired.kind());
        assertEquals("card_required", cardRequired.code());
        assertEquals(402, cardRequired.status());
        assertFalse(cardRequired.isRetryable());
        assertEquals(
                NRouterException.Kind.RATE_LIMIT,
                NRouterException.gateway("refused", "byok_fair_use_exceeded", 429, null).kind());
        NRouterResponseMeta repeatedFailureMeta = NRouterResponseMeta.fromHeaders(HttpHeaders.of(
                Map.of("x-nr-limit-source", List.of("repeated_failure")), (a, b) -> true));
        NRouterException repeatedFailure = NRouterException.gateway(
                "This request repeatedly failed", "repeated_failed_request", 429, repeatedFailureMeta, 60L);
        assertEquals(NRouterException.Kind.RATE_LIMIT, repeatedFailure.kind());
        assertEquals("repeated_failed_request", repeatedFailure.code());
        assertEquals("repeated_failure", repeatedFailure.meta().limitSource());
        assertEquals(60L, repeatedFailure.retryAfter().orElseThrow().longValue());
        assertFalse(repeatedFailure.isRetryable());
        assertTrue(NRouterException.gateway("Too many requests", "rate_limit_exceeded", 429, null).isRetryable());
        assertEquals(
                NRouterException.Kind.AUTHENTICATION,
                NRouterException.gateway("refused", "byok_credential_rejected", 401, null).kind());
        assertEquals(
                NRouterException.Kind.OTHER,
                NRouterException.gateway("refused", "byok_credential_unavailable", 409, null).kind());
        NRouterException rlUnavailable = NRouterException.gateway("refused", "rate_limit_unavailable", 503, null);
        assertEquals(NRouterException.Kind.SERVICE, rlUnavailable.kind());
        assertTrue(rlUnavailable.isRetryable());

        // Promotional and hackathon pot headers and error codes
        NRouterResponseMeta promoMeta = NRouterResponseMeta.fromHeaders(HttpHeaders.of(
                Map.of("x-nr-funding-source", List.of("promo")), (a, b) -> true));
        assertEquals("promo", promoMeta.fundingSource());
        assertNull(promoMeta.potFallback());

        NRouterResponseMeta hackMeta = NRouterResponseMeta.fromHeaders(HttpHeaders.of(
                Map.of("x-nr-funding-source", List.of("hack")), (a, b) -> true));
        assertEquals("hack", hackMeta.fundingSource());
        assertNull(hackMeta.potFallback());

        NRouterResponseMeta potFbMeta = NRouterResponseMeta.fromHeaders(HttpHeaders.of(
                Map.of(
                        "x-nr-funding-source", List.of("credits"),
                        "x-nr-pot-fallback", List.of("window_day"),
                        "x-nr-limit-source", List.of("pot_window")),
                (a, b) -> true));
        assertEquals("credits", potFbMeta.fundingSource());
        assertEquals("window_day", potFbMeta.potFallback());
        assertEquals("pot_window", potFbMeta.limitSource());

        for (String potCode : List.of("insufficient_promo_credit", "insufficient_hack_credit")) {
            NRouterException potErr = NRouterException.gateway("pot refused", potCode, 402, null);
            assertEquals(NRouterException.Kind.CREDIT, potErr.kind(), potCode);
            assertEquals(potCode, potErr.code());
            assertEquals(402, potErr.status());
            assertFalse(potErr.isRetryable(), potCode);
        }

        NRouterException potLimitErr = NRouterException.gateway(
                "Daily promotional credit spend limit reached", "pot_spend_limit_exceeded", 429, potFbMeta);
        assertEquals(NRouterException.Kind.RATE_LIMIT, potLimitErr.kind());
        assertEquals("pot_spend_limit_exceeded", potLimitErr.code());
        assertEquals(429, potLimitErr.status());
        assertEquals("pot_window", potLimitErr.meta().limitSource());
        assertTrue(potLimitErr.isRetryable());

        NRouterException potFeatErr = NRouterException.gateway(
                "feature unsupported on pot", "pot_route_feature_unsupported", 400, null);
        assertEquals(NRouterException.Kind.REQUEST, potFeatErr.kind());
        assertFalse(potFeatErr.isRetryable());
    }

    @Test
    void messagesUsesRealPathAndReturnsMetadata() throws Exception {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/messages", exchange -> {
            assertEquals("Bearer sk-nrouter-test", exchange.getRequestHeaders().getFirst("Authorization"));
            byte[] body = "{\"content\":[{\"text\":\"ok\"}]}".getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("content-type", "application/json");
            exchange.getResponseHeaders().set("x-nr-request-id", "req_java");
            exchange.getResponseHeaders().set("x-nr-request-cost", "0.00042");
            exchange.sendResponseHeaders(200, body.length);
            exchange.getResponseBody().write(body);
            exchange.close();
        });
        server.start();
        try {
            String base = "http://127.0.0.1:" + server.getAddress().getPort() + "/v1";
            NRouterHttpResponse response = NRouter.httpClient("sk-nrouter-test", base)
                    .messages(Map.of("model", "claude"));
            assertEquals("req_java", response.meta().requestId());
            assertEquals(0.00042, response.meta().cost());
            assertEquals("ok", response.body().at("/content/0/text").asText());
        } finally {
            server.stop(0);
        }
    }

    @Test
    void gatewayFailuresAreTypedAndKeepResponseContext() throws Exception {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/messages", exchange -> {
            byte[] body = ("{\"error\":{\"type\":\"guardrail_blocked\"," +
                    "\"message\":\"the response was withheld by an output guardrail\"}}")
                    .getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("content-type", "application/json");
            exchange.getResponseHeaders().set("x-nr-request-id", "req_blocked");
            exchange.sendResponseHeaders(400, body.length);
            exchange.getResponseBody().write(body);
            exchange.close();
        });
        server.start();
        try {
            String base = "http://127.0.0.1:" + server.getAddress().getPort() + "/v1";
            NRouterException error = assertThrows(NRouterException.class, () ->
                    NRouter.httpClient("sk-nrouter-test", base).messages(Map.of()));
            assertEquals(NRouterException.Kind.GUARDRAIL_BLOCKED, error.kind());
            assertEquals("guardrail_blocked", error.code());
            assertEquals("req_blocked", error.meta().requestId());
            assertFalse(error.isRetryable());
        } finally {
            server.stop(0);
        }
    }

    @Test
    void everyGatewayOperationAndStreamHasANamedWireHelper() throws Exception {
        List<SeenRequest> seen = new CopyOnWriteArrayList<>();
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1", exchange -> {
            byte[] requestBody = exchange.getRequestBody().readAllBytes();
            seen.add(new SeenRequest(
                    exchange.getRequestMethod(),
                    exchange.getRequestURI().getRawPath(),
                    exchange.getRequestHeaders().getFirst("Authorization"),
                    exchange.getRequestHeaders().getFirst("Accept"),
                    exchange.getRequestHeaders().getFirst("Content-Type"),
                    requestBody));
            boolean binary = exchange.getRequestURI().getPath().equals("/v1/audio/speech")
                    || exchange.getRequestURI().getPath().endsWith("/content");
            boolean stream = new String(requestBody, StandardCharsets.UTF_8).contains("\"stream\":true");
            byte[] responseBody = binary
                    ? new byte[] {0, 1, 2, (byte) 255}
                    : (stream ? "data: {\"delta\":\"ok\"}\n\ndata: [DONE]\n\n" : "{\"ok\":true}")
                            .getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set(
                    "content-type",
                    binary ? "application/octet-stream" : (stream ? "text/event-stream" : "application/json"));
            exchange.getResponseHeaders().set("x-nr-request-id", "req_java_matrix");
            exchange.sendResponseHeaders(200, responseBody.length);
            exchange.getResponseBody().write(responseBody);
            exchange.close();
        });
        server.start();
        try {
            String base = "http://127.0.0.1:" + server.getAddress().getPort() + "/v1";
            NRouterHttpClient client = NRouter.httpClient("sk-nrouter-test", base);
            Map<String, Object> json = Map.of("model", "test");
            client.chatCompletions(json);
            client.completions(json);
            client.embeddings(json);
            client.imagesGenerations(json);
            client.createVideo(json);
            assertArrayEquals(new byte[] {0, 1, 2, (byte) 255}, client.audioSpeech(json).body());
            client.audioTranscriptions("sample.wav", new byte[] {7, 8}, Map.of("model", "test"));
            client.models();
            client.model("anthropic/claude sonnet:1");
            client.messages(json);
            client.countTokens(json);
            client.responses(json);
            client.audioTranslations("sample.wav", new byte[] {9, 10}, Map.of("model", "test"));
            client.retrieveVideo("vid/unsafe");
            assertEquals(4, client.downloadVideoContent("vid/unsafe").body().length);

            try (NRouterStreamResponse stream = client.chatCompletionsStream(json)) {
                assertEquals(4, stream.lines().count());
                assertEquals("req_java_matrix", stream.meta().requestId());
            }
            try (NRouterStreamResponse stream = client.completionsStream(json)) {
                assertEquals(4, stream.lines().count());
            }
            try (NRouterStreamResponse stream = client.messagesStream(json)) {
                assertEquals(4, stream.lines().count());
            }
            try (NRouterStreamResponse stream = client.responsesStream(json)) {
                assertEquals(4, stream.lines().count());
            }

            List<String> wires = new ArrayList<>();
            for (SeenRequest request : seen) {
                wires.add(request.method + " " + request.path);
                assertEquals("Bearer sk-nrouter-test", request.authorization);
            }
            assertEquals(List.of(
                    "POST /v1/chat/completions",
                    "POST /v1/completions",
                    "POST /v1/embeddings",
                    "POST /v1/images/generations",
                    "POST /v1/videos",
                    "POST /v1/audio/speech",
                    "POST /v1/audio/transcriptions",
                    "GET /v1/models",
                    "GET /v1/models/anthropic/claude%20sonnet%3A1",
                    "POST /v1/messages",
                    "POST /v1/messages/count_tokens",
                    "POST /v1/responses",
                    "POST /v1/audio/translations",
                    "GET /v1/videos/vid%2Funsafe",
                    "GET /v1/videos/vid%2Funsafe/content",
                    "POST /v1/chat/completions",
                    "POST /v1/completions",
                    "POST /v1/messages",
                    "POST /v1/responses"), wires);
            assertTrue(seen.get(6).contentType.startsWith("multipart/form-data; boundary=nrouter-"));
            assertEquals("application/octet-stream", seen.get(5).accept);
            assertEquals("application/octet-stream", seen.get(14).accept);
            assertEquals("application/json", seen.get(6).accept);
            String multipart = new String(seen.get(6).body, StandardCharsets.ISO_8859_1);
            assertTrue(multipart.contains("filename=\"sample.wav\""));
            assertTrue(multipart.contains("name=\"model\"\r\n\r\ntest"));
            for (int index = 15; index < seen.size(); index++) {
                assertEquals("text/event-stream", seen.get(index).accept);
                assertTrue(new String(seen.get(index).body, StandardCharsets.UTF_8).contains("\"stream\":true"));
            }
        } finally {
            server.stop(0);
        }
    }

    @Test
    void multipartRefusesHeaderInjectionBeforeNetworkIO() {
        NRouterHttpClient client = NRouter.httpClient("sk-nrouter-test", "http://127.0.0.1:1/v1");
        assertThrows(IllegalArgumentException.class, () ->
                client.audioTranscriptions("safe.wav\r\nX-Evil: yes", new byte[] {1}, Map.of()));
        assertThrows(IllegalArgumentException.class, () ->
                client.audioTranslations("safe.wav", new byte[] {1}, Map.of("bad\r\nname", "x")));
    }

    @Test
    void malformedJsonSuccessKeepsBillingContext() throws Exception {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/models", exchange -> {
            byte[] body = "not-json".getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("content-type", "text/plain");
            exchange.getResponseHeaders().set("x-nr-request-id", "req_billed_bad_json");
            exchange.getResponseHeaders().set("x-nr-request-cost", "0.0042");
            exchange.sendResponseHeaders(200, body.length);
            exchange.getResponseBody().write(body);
            exchange.close();
        });
        server.start();
        try {
            String base = "http://127.0.0.1:" + server.getAddress().getPort() + "/v1";
            NRouterException error = assertThrows(
                    NRouterException.class,
                    () -> NRouter.httpClient("sk-nrouter-test", base).models());
            assertEquals(NRouterException.Kind.TRANSPORT, error.kind());
            assertEquals(200, error.status());
            assertEquals("req_billed_bad_json", error.meta().requestId());
            assertEquals(0.0042, error.meta().cost());
            assertTrue(error.getMessage().contains("may have been billed"));
        } finally {
            server.stop(0);
        }
    }

    // covers: SDK-10, SDK-12
    @Test
    void guardrailErrorInsideSuccessfulStreamIsTypedLazily() throws Exception {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/messages", exchange -> {
            byte[] body = ("event: error\n"
                    + "data: {\"error\":{\n"
                    + "data: \"type\":\"guardrail_blocked\",\"message\":\"withheld\"}}\n\n")
                    .getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("content-type", "text/event-stream");
            exchange.getResponseHeaders().set("x-nr-request-id", "req_stream_blocked");
            exchange.sendResponseHeaders(200, body.length);
            exchange.getResponseBody().write(body);
            exchange.close();
        });
        server.start();
        try {
            String base = "http://127.0.0.1:" + server.getAddress().getPort() + "/v1";
            try (NRouterStreamResponse stream = NRouter.httpClient("sk-nrouter-test", base)
                    .messagesStream(Map.of("model", "claude"))) {
                NRouterException error = assertThrows(NRouterException.class, () ->
                        stream.lines().forEach(ignored -> { }));
                assertEquals(NRouterException.Kind.GUARDRAIL_BLOCKED, error.kind());
                assertEquals(200, error.status());
                assertEquals("req_stream_blocked", error.meta().requestId());
            }
        } finally {
            server.stop(0);
        }
    }

    @Test
    void keyOnlyHostStreamFrameWithCodeOnlyInTypeKeepsTheCode() throws Exception {
        for (String code : new String[] {"model_not_on_key_host", "host_not_allowed_for_key"}) {
            HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
            server.createContext("/v1/messages", exchange -> {
                byte[] body = ("event: error\n"
                        + "data: {\"error\":{\"type\":\"" + code + "\",\"message\":\"refused\"}}\n\n")
                        .getBytes(StandardCharsets.UTF_8);
                exchange.getResponseHeaders().set("content-type", "text/event-stream");
                exchange.sendResponseHeaders(200, body.length);
                exchange.getResponseBody().write(body);
                exchange.close();
            });
            server.start();
            try {
                String base = "http://127.0.0.1:" + server.getAddress().getPort() + "/v1";
                try (NRouterStreamResponse stream = NRouter.httpClient("sk-nrouter-test", base)
                        .messagesStream(Map.of("model", "claude"))) {
                    NRouterException error = assertThrows(NRouterException.class, () ->
                            stream.lines().forEach(ignored -> { }));
                    assertEquals(code, error.code(), code);
                    assertEquals(NRouterException.Kind.OTHER, error.kind(), code);
                    assertFalse(error.isRetryable(), code);
                }
            } finally {
                server.stop(0);
            }
        }
    }

    @Test
    void pathParametersRejectDotTraversalBeforeNetworkIO() {
        NRouterHttpClient client = NRouter.httpClient("sk-nrouter-test", "http://127.0.0.1:1/v1");
        for (String bad : new String[] {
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
                "openai/gpt\0",
                "openai/gpt%00",
                "openai/gpt\u007f"
        }) {
            assertThrows(IllegalArgumentException.class, () -> client.model(bad), "expected rejection for: " + bad);
        }
        assertThrows(IllegalArgumentException.class, () -> client.retrieveVideo(".."));
        assertThrows(IllegalArgumentException.class, () -> client.downloadVideoContent("."));
    }

    @Test
    void wafEdgeRefusalCodesMapToRequestKind() {
        Map<String, Integer> wafCodes = Map.of(
                "waf_method_not_allowed", 405,
                "waf_uri_too_long", 414,
                "waf_malformed_path", 400,
                "waf_malformed_headers", 400,
                "waf_ambiguous_length", 400,
                "waf_headers_too_large", 431,
                "waf_unsupported_media_type", 415,
                "waf_body_too_large", 413,
                "waf_body_too_complex", 400,
                "waf_body_read_timeout", 408);
        for (Map.Entry<String, Integer> entry : wafCodes.entrySet()) {
            NRouterException err = NRouterException.gateway(
                    "edge refusal", entry.getKey(), entry.getValue(), null);
            assertEquals(NRouterException.Kind.REQUEST, err.kind(), entry.getKey());
            assertEquals(entry.getKey(), err.code());
            assertEquals(entry.getValue(), err.status());
        }
    }

    @Test
    void nonJsonProxyFailureDoesNotExposeItsBody() throws Exception {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/models", exchange -> {
            byte[] body = "proxy at http://10.0.0.7 failed with sk-nrouter-secret"
                    .getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("x-nr-request-id", "req_proxy_failure");
            exchange.sendResponseHeaders(502, body.length);
            exchange.getResponseBody().write(body);
            exchange.close();
        });
        server.start();
        try {
            String base = "http://127.0.0.1:" + server.getAddress().getPort() + "/v1";
            NRouterException error = assertThrows(
                    NRouterException.class,
                    () -> NRouter.httpClient("sk-nrouter-test", base).models());
            assertEquals(NRouterException.Kind.SERVICE, error.kind());
            assertEquals("nRouter request failed with HTTP 502", error.getMessage());
            assertEquals("req_proxy_failure", error.meta().requestId());
        } finally {
            server.stop(0);
        }
    }

    @Test
    void lazyStreamReadFailureIsTypedAndKeepsMetadata() throws Exception {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/messages", exchange -> {
            byte[] partial = "data: {\"partial\":true}\n".getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("content-type", "text/event-stream");
            exchange.getResponseHeaders().set("x-nr-request-id", "req_broken_stream");
            exchange.sendResponseHeaders(200, partial.length + 100);
            exchange.getResponseBody().write(partial);
            exchange.getResponseBody().flush();
            exchange.close();
        });
        server.start();
        try {
            String base = "http://127.0.0.1:" + server.getAddress().getPort() + "/v1";
            try (NRouterStreamResponse stream = NRouter.httpClient("sk-nrouter-test", base)
                    .messagesStream(Map.of("model", "claude"))) {
                NRouterException error = assertThrows(NRouterException.class, () ->
                        stream.lines().forEach(ignored -> { }));
                assertEquals(NRouterException.Kind.TRANSPORT, error.kind());
                assertEquals(200, error.status());
                assertEquals("req_broken_stream", error.meta().requestId());
                assertTrue(error.getMessage().contains("may have been billed"));
            }
        } finally {
            server.stop(0);
        }
    }

    @Test
    void defaultTransportBoundsConnectAndBufferedRequestTime() {
        // HttpClient.newHttpClient() carries NEITHER, so a stall hung the caller
        // forever. Assert the values, not that a builder was called.
        NRouterHttpClient client = NRouter.httpClient("sk-nrouter-test", "http://127.0.0.1:1/v1");
        assertEquals(
                Optional.of(Duration.ofSeconds(15)),
                client.httpClient().connectTimeout());
        assertEquals(Duration.ofMinutes(23), client.requestTimeout());
        // The common Java ceiling must cover the gateway's worst honest wait
        // for a first byte plus its 900s healthy streaming SLA. Cutting below
        // their sum aborts a call the gateway may still complete and bill.
        assertTrue(client.requestTimeout().compareTo(
                NRouterHttpClient.GATEWAY_MAX_TIME_TO_FIRST_BYTE.plus(
                        NRouterHttpClient.GATEWAY_STREAMING_DEADLINE)) > 0);
    }

    @Test
    void aStalledServerCutsABufferedRequestInsteadOfHangingForever() throws Exception {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/models", exchange -> {
            try {
                Thread.sleep(5_000);
            } catch (InterruptedException interrupted) {
                Thread.currentThread().interrupt();
            }
            exchange.sendResponseHeaders(200, 0);
            exchange.close();
        });
        server.start();
        try {
            String base = "http://127.0.0.1:" + server.getAddress().getPort() + "/v1";
            NRouterHttpClient client = NRouter.httpClient(
                    "sk-nrouter-test", base, NRouterHttpClient.defaultHttpClient(), Duration.ofMillis(400));
            long started = System.nanoTime();
            NRouterException error = assertThrows(NRouterException.class, client::models);
            long elapsedMillis = (System.nanoTime() - started) / 1_000_000;
            assertEquals(NRouterException.Kind.TRANSPORT, error.kind());
            assertTrue(elapsedMillis < 4_000, "the buffered request was not cut: " + elapsedMillis + "ms");
        } finally {
            server.stop(0);
        }
    }

    @Test
    void aSlowStreamingBodyIsNeverCutByTheBufferedRequestTimeout() throws Exception {
        // SSE is long BY DESIGN. A whole-exchange ceiling on this path would
        // kill a healthy completion the gateway has already billed for.
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/messages", exchange -> {
            exchange.getResponseHeaders().set("content-type", "text/event-stream");
            exchange.getResponseHeaders().set("x-nr-request-id", "req_slow_stream");
            exchange.sendResponseHeaders(200, 0);
            try (OutputStream out = exchange.getResponseBody()) {
                out.write("data: {\"delta\":\"one\"}\n\n".getBytes(StandardCharsets.UTF_8));
                out.flush();
                Thread.sleep(1_200);
                out.write("data: {\"delta\":\"two\"}\n\ndata: [DONE]\n\n".getBytes(StandardCharsets.UTF_8));
                out.flush();
            } catch (InterruptedException interrupted) {
                Thread.currentThread().interrupt();
            }
            exchange.close();
        });
        server.start();
        try {
            String base = "http://127.0.0.1:" + server.getAddress().getPort() + "/v1";
            NRouterHttpClient client = NRouter.httpClient(
                    "sk-nrouter-test", base, NRouterHttpClient.defaultHttpClient(), Duration.ofMillis(200));
            try (NRouterStreamResponse stream = client.messagesStream(Map.of("model", "claude"))) {
                List<String> lines = stream.lines().collect(Collectors.toList());
                assertEquals("req_slow_stream", stream.meta().requestId());
                assertTrue(lines.contains("data: {\"delta\":\"two\"}"),
                        "the stream was cut before its second frame: " + lines);
                assertTrue(lines.contains("data: [DONE]"), "the stream never reached [DONE]: " + lines);
            }
        } finally {
            server.stop(0);
        }
    }

    @Test
    void aSlowBinaryDownloadIsNeverCutByTheBufferedRequestTimeout() throws Exception {
        // Generated audio and video are large and slow, and already paid for.
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/audio/speech", exchange -> {
            exchange.getResponseHeaders().set("content-type", "application/octet-stream");
            exchange.sendResponseHeaders(200, 0);
            try (OutputStream out = exchange.getResponseBody()) {
                out.write(new byte[] {1, 2});
                out.flush();
                Thread.sleep(1_200);
                out.write(new byte[] {3, 4});
                out.flush();
            } catch (InterruptedException interrupted) {
                Thread.currentThread().interrupt();
            }
            exchange.close();
        });
        server.start();
        try {
            String base = "http://127.0.0.1:" + server.getAddress().getPort() + "/v1";
            NRouterHttpClient client = NRouter.httpClient(
                    "sk-nrouter-test", base, NRouterHttpClient.defaultHttpClient(), Duration.ofMillis(200));
            assertArrayEquals(new byte[] {1, 2, 3, 4}, client.audioSpeech(Map.of("model", "tts")).body());
        } finally {
            server.stop(0);
        }
    }

    @Test
    void anInjectedTransportFullyOverridesTheDefaults() throws Exception {
        HttpClient injected = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(3)).build();
        NRouterHttpClient client = NRouter.httpClient(
                "sk-nrouter-test", "http://127.0.0.1:1/v1", injected, Duration.ofSeconds(7));
        assertSame(injected, client.httpClient());
        assertEquals(Optional.of(Duration.ofSeconds(3)), client.httpClient().connectTimeout());
        assertEquals(Duration.ofSeconds(7), client.requestTimeout());

        // And it is the transport actually used, not merely stored.
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/models", exchange -> {
            byte[] body = "{\"ok\":true}".getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("content-type", "application/json");
            exchange.sendResponseHeaders(200, body.length);
            exchange.getResponseBody().write(body);
            exchange.close();
        });
        server.start();
        try {
            String base = "http://127.0.0.1:" + server.getAddress().getPort() + "/v1";
            NRouterHttpResponse response = NRouter
                    .httpClient("sk-nrouter-test", base, injected, Duration.ofSeconds(7))
                    .models();
            assertTrue(response.body().get("ok").asBoolean());
        } finally {
            server.stop(0);
        }
    }

    @Test
    void aNonPositiveRequestTimeoutIsRefusedRatherThanMeaningUnbounded() {
        HttpClient injected = HttpClient.newHttpClient();
        assertThrows(IllegalArgumentException.class, () ->
                NRouter.httpClient("sk-nrouter-test", "http://127.0.0.1:1/v1", injected, Duration.ZERO));
        assertThrows(IllegalArgumentException.class, () ->
                NRouter.httpClient("sk-nrouter-test", "http://127.0.0.1:1/v1", injected, Duration.ofSeconds(-1)));
    }

    @Test
    void postHeaderBodyStallsFailForBinaryAndStreamingResponses() throws Exception {
        for (boolean streaming : List.of(false, true)) {
            CountDownLatch release = new CountDownLatch(1);
            HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
            server.createContext("/v1", exchange -> {
                exchange.getRequestBody().readAllBytes();
                exchange.getResponseHeaders().set(
                        "content-type", streaming ? "text/event-stream" : "application/octet-stream");
                exchange.sendResponseHeaders(200, 0);
                exchange.getResponseBody().write(streaming
                        ? "data: {\"delta\":\"first\"}\n\n".getBytes(StandardCharsets.UTF_8)
                        : new byte[] {1});
                exchange.getResponseBody().flush();
                try {
                    release.await();
                } catch (InterruptedException interrupted) {
                    Thread.currentThread().interrupt();
                }
                exchange.close();
            });
            server.start();
            ExecutorService worker = Executors.newSingleThreadExecutor();
            try {
                String base = "http://127.0.0.1:" + server.getAddress().getPort() + "/v1";
                NRouterHttpClient client = new NRouterHttpClient(
                        "sk-nrouter-test",
                        base,
                        NRouterHttpClient.defaultHttpClient(),
                        Duration.ofMinutes(23),
                        Duration.ofMillis(75));
                Future<?> call = worker.submit(() -> {
                    if (streaming) {
                        try (NRouterStreamResponse response = client.responsesStream(Map.of())) {
                            response.lines().forEach(ignored -> { });
                        }
                    } else {
                        client.audioSpeech(Map.of("model", "tts"));
                    }
                });

                ExecutionException failure = assertThrows(
                        ExecutionException.class, () -> call.get(1, TimeUnit.SECONDS));
                NRouterException error = assertInstanceOf(NRouterException.class, failure.getCause());
                assertEquals(NRouterException.Kind.TRANSPORT, error.kind());
                assertTrue(error.getMessage().contains("idle"));
            } finally {
                release.countDown();
                worker.shutdownNow();
                server.stop(0);
            }
        }
    }

    @Test
    void activeStreamOutlivesOneIdleInterval() throws Exception {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/responses", exchange -> {
            exchange.getRequestBody().readAllBytes();
            exchange.getResponseHeaders().set("content-type", "text/event-stream");
            exchange.sendResponseHeaders(200, 0);
            for (int i = 0; i < 20; i++) {
                exchange.getResponseBody().write(("data: {\"delta\":\"" + i + "\"}\n\n")
                        .getBytes(StandardCharsets.UTF_8));
                exchange.getResponseBody().flush();
                try {
                    Thread.sleep(20);
                } catch (InterruptedException interrupted) {
                    Thread.currentThread().interrupt();
                    break;
                }
            }
            exchange.getResponseBody().write("data: [DONE]\n\n".getBytes(StandardCharsets.UTF_8));
            exchange.close();
        });
        server.start();
        try {
            String base = "http://127.0.0.1:" + server.getAddress().getPort() + "/v1";
            NRouterHttpClient client = new NRouterHttpClient(
                    "sk-nrouter-test",
                    base,
                    NRouterHttpClient.defaultHttpClient(),
                    Duration.ofMinutes(23),
                    Duration.ofMillis(250));
            try (NRouterStreamResponse response = client.responsesStream(Map.of())) {
                assertTrue(response.lines().collect(Collectors.toList()).contains("data: [DONE]"));
            }
        } finally {
            server.stop(0);
        }
    }

    @Test
    void streamingHeaderWaitIsBoundedBeforeTheBodyWrapperExists() throws Exception {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/responses", exchange -> {
            exchange.getRequestBody().readAllBytes();
            try {
                Thread.sleep(2_000);
            } catch (InterruptedException interrupted) {
                Thread.currentThread().interrupt();
            }
            exchange.close();
        });
        server.start();
        try {
            String base = "http://127.0.0.1:" + server.getAddress().getPort() + "/v1";
            NRouterHttpClient client = new NRouterHttpClient(
                    "sk-nrouter-test",
                    base,
                    NRouterHttpClient.defaultHttpClient(),
                    Duration.ofMillis(75),
                    Duration.ofSeconds(1));
            NRouterException error = assertThrows(
                    NRouterException.class, () -> client.responsesStream(Map.of()));
            assertEquals(NRouterException.Kind.TRANSPORT, error.kind());
            assertTrue(error.getMessage().contains("headers"));
        } finally {
            server.stop(0);
        }
    }

    @Test
    void onlyBufferedRequestsCarryAWholeRequestTimeout() throws Exception {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1", exchange -> {
            boolean binary = exchange.getRequestURI().getPath().equals("/v1/audio/speech")
                    || exchange.getRequestURI().getPath().endsWith("/content");
            boolean stream = new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8)
                    .contains("\"stream\":true");
            byte[] body = binary
                    ? new byte[] {1}
                    : (stream ? "data: [DONE]\n\n" : "{\"ok\":true}").getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set(
                    "content-type",
                    binary ? "application/octet-stream" : (stream ? "text/event-stream" : "application/json"));
            exchange.sendResponseHeaders(200, body.length);
            exchange.getResponseBody().write(body);
            exchange.close();
        });
        server.start();
        try {
            String base = "http://127.0.0.1:" + server.getAddress().getPort() + "/v1";
            RecordingHttpClient recorder = new RecordingHttpClient(NRouterHttpClient.defaultHttpClient());
            Duration ceiling = Duration.ofSeconds(42);
            NRouterHttpClient client = NRouter.httpClient("sk-nrouter-test", base, recorder, ceiling);

            client.chatCompletions(Map.of("model", "test"));                       // buffered JSON POST
            client.models();                                                       // buffered JSON GET
            client.audioTranscriptions("a.wav", new byte[] {1}, Map.of());         // buffered multipart
            client.audioSpeech(Map.of("model", "tts"));                            // binary download
            client.downloadVideoContent("vid");                                    // binary download
            try (NRouterStreamResponse stream = client.messagesStream(Map.of("model", "claude"))) {
                stream.lines().forEach(ignored -> { });
            }

            List<Optional<Duration>> timeouts = new ArrayList<>();
            for (HttpRequest request : recorder.sent) {
                timeouts.add(request.timeout());
            }
            assertEquals(
                    List.of(
                            Optional.of(ceiling),   // POST /v1/chat/completions
                            Optional.of(ceiling),   // GET  /v1/models
                            Optional.of(ceiling),   // POST /v1/audio/transcriptions
                            Optional.empty(),       // POST /v1/audio/speech
                            Optional.empty(),       // GET  /v1/videos/vid/content
                            Optional.empty()),      // POST /v1/messages (SSE)
                    timeouts);
        } finally {
            server.stop(0);
        }
    }

    @Test
    void cleartextIsLimitedToLoopbackAndRejectsCredentials() {
        for (String allowed : List.of(
                "http://127.0.0.1:4000/v1",
                "http://[::1]:4000/v1",
                "http://localhost:4000/v1",
                "https://api.nrouter.ai/v1"
        )) {
            assertDoesNotThrow(() -> NRouter.httpClient("sk-nrouter-test", allowed));
        }

        for (String refused : List.of(
                "http://api.nrouter.ai/v1",
                "http://192.0.2.10:4000/v1",
                "ftp://127.0.0.1/v1",
                "https://user:pass@api.nrouter.ai/v1",
                "not-a-url"
        )) {
            assertThrows(IllegalArgumentException.class, () -> NRouter.httpClient("sk-nrouter-test", refused));
        }
    }

    @Test
    void retryAfterParsingAndJitteredBackoffBounds() {
        java.time.Instant now = java.time.Instant.ofEpochSecond(1770000000);

        // Delta-seconds
        assertEquals(45L, NRouterException.parseRetryAfter("45", now));
        assertEquals(120L, NRouterException.parseRetryAfter("  120  ", now));
        assertEquals(NRouterException.MAX_RETRY_AFTER_SECONDS, NRouterException.parseRetryAfter("999999", now));

        // Invalid
        assertNull(NRouterException.parseRetryAfter("-10", now));
        assertNull(NRouterException.parseRetryAfter("12.5", now));
        assertNull(NRouterException.parseRetryAfter("invalid", now));
        assertNull(NRouterException.parseRetryAfter(null, now));
        assertNull(NRouterException.parseRetryAfter("", now));

        // HTTP-date future (60s)
        assertEquals(60L, NRouterException.parseRetryAfter("Mon, 02 Feb 2026 02:41:00 GMT", now));

        // HTTP-date past (clamps to 0)
        assertEquals(0L, NRouterException.parseRetryAfter("Mon, 02 Feb 2026 02:39:00 GMT", now));

        // computeJitteredBackoff
        Duration d0 = NRouterException.computeJitteredBackoff(0, Duration.ofSeconds(1), Duration.ofSeconds(10), null);
        assertTrue(d0.toMillis() >= 500 && d0.toMillis() <= 1000);

        Duration d2 = NRouterException.computeJitteredBackoff(2, Duration.ofSeconds(1), Duration.ofSeconds(10), null);
        assertTrue(d2.toMillis() >= 2000 && d2.toMillis() <= 4000);

        Duration dHuge = NRouterException.computeJitteredBackoff(100, Duration.ofSeconds(1), Duration.ofSeconds(8), null);
        assertTrue(dHuge.toMillis() >= 4000 && dHuge.toMillis() <= 8000);

        Duration dRetry = NRouterException.computeJitteredBackoff(0, Duration.ofSeconds(1), Duration.ofSeconds(10), 5L);
        assertTrue(dRetry.toMillis() >= 5000 && dRetry.toMillis() <= 7500);

        Duration dRetryFloor = NRouterException.computeJitteredBackoff(0, Duration.ofMillis(500), Duration.ofSeconds(30), 3600L);
        assertTrue(dRetryFloor.toMillis() >= 3_600_000L && dRetryFloor.toMillis() <= 5_400_000L,
                "Retry-After: 3600 must not be clamped to 30s, got " + dRetryFloor.toMillis());
    }

    @Test
    void budgetExceeded402EnvelopeMapsToBudgetExceededKind() throws Exception {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/models", exchange -> {
            byte[] body = ("{\"error\":{\"message\":\"Key budget exceeded\"," +
                    "\"type\":\"budget_exceeded\",\"code\":\"budget_exceeded\"}}")
                    .getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("content-type", "application/json");
            exchange.getResponseHeaders().set("x-nr-request-id", "req_budget_402");
            exchange.getResponseHeaders().set("x-nr-limit-source", "budget");
            exchange.sendResponseHeaders(402, body.length);
            exchange.getResponseBody().write(body);
            exchange.close();
        });
        server.start();
        try {
            String base = "http://127.0.0.1:" + server.getAddress().getPort() + "/v1";
            NRouterException error = assertThrows(NRouterException.class, () ->
                    NRouter.httpClient("sk-nrouter-test", base).models());
            assertEquals(NRouterException.Kind.BUDGET_EXCEEDED, error.kind());
            assertEquals("budget_exceeded", error.code());
            assertEquals(402, error.status());
            assertEquals("budget", error.limitSource());
            assertEquals("req_budget_402", error.requestId());
            assertFalse(error.isRetryable());
        } finally {
            server.stop(0);
        }
    }

    @Test
    void redactsKeysAndFormatsGatewayErrorEnvelopes() {
        String msg = "Invalid key sk-nrouter-live-12345678 or sk-ant-api03-abcdef123";
        String redacted = NRouterException.redactKeys(msg);
        assertTrue(redacted.contains("sk-nrouter-***"));
        assertTrue(redacted.contains("sk-***"));
        assertEquals(redacted, NRouterException.redactKeys(redacted)); // idempotent

        String json = "{\"error\":{\"message\":\"Failed with sk-nrouter-test-abcdef\",\"code\":\"invalid_request_error\",\"param\":\"model\",\"type\":\"invalid_request_error\"}}";
        NRouterException.NRouterErrorEnvelope envelope = NRouterException.parseGatewayErrorEnvelope(json);
        assertEquals("invalid_request_error", envelope.code());
        assertEquals("model", envelope.param());
        assertEquals("invalid_request_error", envelope.type());
        assertTrue(envelope.message().contains("sk-nrouter-***"));

        java.net.http.HttpHeaders headers = java.net.http.HttpHeaders.of(java.util.Map.of("x-nr-request-id", java.util.List.of("req_123")), (a, b) -> true);
        NRouterResponseMeta meta = NRouterResponseMeta.fromHeaders(headers);
        NRouterException ex = NRouterException.gateway("model secret-key sk-nrouter-live-999 not found", "model_not_found", "model", "invalid_request_error", 404, meta, null);
        assertEquals("model", ex.param());
        assertEquals("invalid_request_error", ex.type());
        String formatted = NRouterException.formatError(ex);
        assertTrue(formatted.contains("[not_found]"));
        assertTrue(formatted.contains("HTTP 404"));
        assertTrue(formatted.contains("code=model_not_found"));
        assertTrue(formatted.contains("param=model"));
        assertTrue(formatted.contains("req_id=req_123"));
        assertTrue(formatted.contains("sk-nrouter-***"));
        assertTrue(ex.toString().contains("sk-nrouter-***"));
    }

    @Test
    void modelDenyCodesKeepCodeAndStatusAsOtherKind() {
        for (String code : new String[] {"model_denied_by_org", "model_denied_by_team", "model_denied_by_key"}) {
            NRouterException ex = NRouterException.gateway("model denied", code, null, null, 403, null, null);
            assertEquals(NRouterException.Kind.OTHER, ex.kind());
            assertEquals(code, ex.code());
            assertEquals(403, ex.status());
        }
    }

    @Test
    void regionRefusalsHaveTheirOwnKind() {
        for (String code : new String[] {"model_unavailable_in_region", "model_unavailable_for_organization",
                "organization_details_required", "nrouter_unavailable_in_region"}) {
            NRouterException ex = NRouterException.gateway("not available", code, null, null, 403, null, null);
            assertEquals(NRouterException.Kind.REGION_UNAVAILABLE, ex.kind(), code);
            assertEquals(code, ex.code());
            assertEquals(403, ex.status());
            assertFalse(ex.isRetryable(), code);
        }
    }

    @Test
    void keyOnlyHostRefusalsKeepCodeAndStatusAsOtherKind() {
        // 403, $0 charged: the key's default host is in "only" mode and either the
        // model is not served there or the request pinned a different host.
        for (String code : new String[] {"model_not_on_key_host", "host_not_allowed_for_key"}) {
            NRouterException ex = NRouterException.gateway("host refused", code, null, null, 403, null, null);
            assertEquals(NRouterException.Kind.OTHER, ex.kind(), code);
            assertEquals(code, ex.code());
            assertEquals(403, ex.status());
            assertFalse(ex.isRetryable(), code);
        }
    }

    @Test
    void nrouterAutoRoutingRefusalsMapToNonRetryableRequestKind() {
        // nrouter/auto 400s: the caller must change the body (cost band, fallbacks,
        // image input); retrying the same request can never succeed.
        for (String code : new String[] {"cost_band_unsatisfiable", "fallback_not_allowed", "image_input_unsupported"}) {
            NRouterException ex = NRouterException.gateway("auto refused", code, null, "invalid_request_error", 400, null, null);
            assertEquals(NRouterException.Kind.REQUEST, ex.kind(), code);
            assertEquals(code, ex.code());
            assertFalse(ex.isRetryable(), code);
        }
    }

    @Test
    void guardrailMisconfigured422IsANonRetryableRequestSentOnce() throws IOException {
        for (String code : new String[] {"guardrail_misconfigured"}) {
            List<String> bodies = new CopyOnWriteArrayList<>();
            HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
            server.createContext("/v1/chat/completions", exchange -> {
                bodies.add(new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8));
                byte[] out = ("{\"error\":{\"type\":\"invalid_request_error\",\"code\":\"" + code
                        + "\",\"message\":\"guardrail rule 7f9c2a1e-0000-4000-8000-000000000001 is misconfigured; fix it in the dashboard\"}}")
                        .getBytes(StandardCharsets.UTF_8);
                exchange.getResponseHeaders().set("Content-Type", "application/json");
                exchange.sendResponseHeaders(422, out.length);
                try (OutputStream os = exchange.getResponseBody()) {
                    os.write(out);
                }
            });
            server.start();
            try {
                String base = "http://127.0.0.1:" + server.getAddress().getPort() + "/v1";
                NRouterHttpClient client = NRouter.httpClient("sk-nrouter-test", base);
                NRouterException error = assertThrows(NRouterException.class, () -> client.chatCompletions(Map.of(
                        "model", "nrouter/auto",
                        "messages", List.of(Map.of("role", "user", "content", "hi")))));
                assertEquals(1, bodies.size(), "a guardrail_misconfigured refusal is never retried");
                assertEquals(code, error.code());
                assertEquals(422, error.status());
                assertFalse(error.isRetryable());
                assertEquals(NRouterException.Kind.REQUEST, error.kind(), code);
            } finally {
                server.stop(0);
            }
        }
    }

    @Test
    void codeless422MapsToRequestKind() {
        NRouterException error = NRouterException.gateway("x", null, null, null, 422, null, null);
        assertEquals(NRouterException.Kind.REQUEST, error.kind());
        assertFalse(error.isRetryable());
    }

    @Test
    void nrouterAutoForwardsOptionsReadsRoutingHeadersAndSurfacesCostBandRefusal() throws IOException {
        List<String> bodies = new CopyOnWriteArrayList<>();
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/chat/completions", exchange -> {
            String body = new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8);
            bodies.add(body);
            byte[] out;
            int status;
            if (body.contains("\"nrouter_cost_band\":\"low\"")) {
                status = 400;
                out = "{\"error\":{\"message\":\"no candidate fits the low cost band\",\"type\":\"invalid_request_error\",\"code\":\"cost_band_unsatisfiable\"}}"
                        .getBytes(StandardCharsets.UTF_8);
            } else {
                status = 200;
                out = "{\"id\":\"chatcmpl-auto\",\"model\":\"gpt-4o-mini\",\"choices\":[]}".getBytes(StandardCharsets.UTF_8);
                exchange.getResponseHeaders().set("x-nr-model", "gpt-4o-mini");
                exchange.getResponseHeaders().set("x-nr-routing", "fallback:1");
                exchange.getResponseHeaders().set("x-nr-attempts", "2");
                exchange.getResponseHeaders().set("x-nr-funding-source", "credits");
            }
            exchange.getResponseHeaders().set("Content-Type", "application/json");
            exchange.getResponseHeaders().set("x-nr-request-id", "req_auto_" + status);
            exchange.sendResponseHeaders(status, out.length);
            exchange.getResponseBody().write(out);
            exchange.close();
        });
        server.start();
        try {
            String base = "http://127.0.0.1:" + server.getAddress().getPort() + "/v1";
            NRouterHttpClient client = NRouter.httpClient("sk-nrouter-test", base);

            NRouterHttpResponse ok = client.chatCompletions(Map.of(
                    "model", "nrouter/auto",
                    "messages", List.of(Map.of("role", "user", "content", "hi")),
                    "nrouter_optimize", "quality",
                    "nrouter_cost_band", "high",
                    "nrouter_fallbacks", List.of("gpt-4o-mini")));
            assertEquals("gpt-4o-mini", ok.meta().model());
            assertEquals("fallback:1", ok.meta().routing());
            assertEquals(Long.valueOf(2L), ok.meta().attempts());
            assertEquals("credits", ok.meta().fundingSource());
            String sent = bodies.get(0);
            assertTrue(sent.contains("\"model\":\"nrouter/auto\""), sent);
            assertTrue(sent.contains("\"nrouter_optimize\":\"quality\""), sent);
            assertTrue(sent.contains("\"nrouter_cost_band\":\"high\""), sent);
            assertTrue(sent.contains("\"nrouter_fallbacks\":[\"gpt-4o-mini\"]"), sent);

            NRouterException error = assertThrows(NRouterException.class, () -> client.chatCompletions(Map.of(
                    "model", "nrouter/auto",
                    "messages", List.of(Map.of("role", "user", "content", "hi")),
                    "nrouter_optimize", "cost",
                    "nrouter_cost_band", "low")));
            assertEquals(NRouterException.Kind.REQUEST, error.kind());
            assertEquals("cost_band_unsatisfiable", error.code());
            assertEquals(400, error.status());
            assertEquals("req_auto_400", error.requestId());
            assertFalse(error.isRetryable());
            assertEquals(2, bodies.size(), "a cost_band_unsatisfiable refusal is never retried by the SDK");
        } finally {
            server.stop(0);
        }
    }

    @Test
    void propagatesTraceContextAndRejectsCrlf() throws IOException {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/chat/completions", exchange -> {
            byte[] body = "{\"id\":\"chatcmpl-test\",\"choices\":[]}".getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("Content-Type", "application/json");
            exchange.getResponseHeaders().set("x-nr-request-id", "req_trace_999");
            exchange.sendResponseHeaders(200, body.length);
            exchange.getResponseBody().write(body);
            exchange.close();
        });
        server.start();
        try {
            String base = "http://127.0.0.1:" + server.getAddress().getPort() + "/v1";
            RecordingHttpClient recorder = new RecordingHttpClient(NRouterHttpClient.defaultHttpClient());
            NRouterHttpClient client = NRouter.httpClient("sk-nrouter-test", base, recorder, Duration.ofSeconds(10), "trace-abc-123", "sess-xyz-789");

            assertEquals("trace-abc-123", client.traceId());
            assertEquals("sess-xyz-789", client.sessionId());

            NRouterHttpResponse resp = client.chatCompletions(Map.of("model", "test"));
            assertNotNull(resp);

            assertFalse(recorder.sent.isEmpty());
            HttpRequest sentReq = recorder.sent.get(0);
            assertEquals("java", sentReq.headers().firstValue("x-nr-client-language").orElse(null));
            assertEquals("trace-abc-123", sentReq.headers().firstValue("x-nr-trace-id").orElse(null));
            assertEquals("sess-xyz-789", sentReq.headers().firstValue("x-nr-session-id").orElse(null));

            // Test withTraceId / withSessionId immutability
            NRouterHttpClient modified = client.withTraceId("trace-new").withSessionId("sess-new");
            assertEquals("trace-new", modified.traceId());
            assertEquals("sess-new", modified.sessionId());
            assertEquals("trace-abc-123", client.traceId()); // original unchanged

            // CRLF rejection
            assertThrows(IllegalArgumentException.class, () ->
                    NRouter.httpClient("sk-nrouter-test", base, recorder, Duration.ofSeconds(10), "trace\r\ninjected", "sess"));
            assertThrows(IllegalArgumentException.class, () ->
                    NRouter.httpClient("sk-nrouter-test", base, recorder, Duration.ofSeconds(10), "trace", "sess\ninjected"));

            // Trace headers extraction
            Map<String, String> extracted = NRouter.extractTraceHeaders(resp.meta());
            assertEquals("req_trace_999", extracted.get("x-nr-request-id"));

            Map<String, String> headerMap = Map.of(
                    "x-nr-request-id", "req_1",
                    "x-nr-trace-id", "tr_1",
                    "x-nr-session-id", "sess_1",
                    "other-header", "value"
            );
            Map<String, String> extractedMap = NRouter.extractTraceHeaders(headerMap);
            assertEquals(3, extractedMap.size());
            assertEquals("req_1", extractedMap.get("x-nr-request-id"));
            assertEquals("tr_1", extractedMap.get("x-nr-trace-id"));
            assertEquals("sess_1", extractedMap.get("x-nr-session-id"));

            // Trace context injection
            Map<String, String> injected = NRouter.withTraceContext(Map.of("existing", "val"), "tr_2", "sess_2");
            assertEquals("val", injected.get("existing"));
            assertEquals("tr_2", injected.get("x-nr-trace-id"));
            assertEquals("sess_2", injected.get("x-nr-session-id"));

            assertThrows(IllegalArgumentException.class, () ->
                    NRouter.withTraceContext(Map.of(), "bad\r\ntrace", "sess"));
        } finally {
            server.stop(0);
        }
    }
    @Test
    void parsesFundingSourceAndAllowanceReset() {
        NRouterResponseMeta meta = NRouterResponseMeta.fromHeaders(HttpHeaders.of(
            Map.of(
                "x-nr-funding-source", List.of("allowance"),
                "x-nr-allowance-reset", List.of("86400")
            ),
            (name, value) -> true
        ));
        assertEquals("allowance", meta.fundingSource());
        assertEquals(Long.valueOf(86400L), meta.allowanceReset());
    }

    @Test
    void parsesCompressionRoutingAndAttempts() {
        NRouterResponseMeta meta = NRouterResponseMeta.fromHeaders(HttpHeaders.of(
                Map.of(
                        "x-nr-compression", List.of("applied"),
                        "x-nr-routing", List.of("fallback:1"),
                        "x-nr-attempts", List.of("2")
                ),
                (name, value) -> true
        ));
        assertEquals("applied", meta.compression());
        assertEquals("fallback:1", meta.routing());
        assertEquals(Long.valueOf(2L), meta.attempts());

        NRouterResponseMeta emptyMeta = NRouterResponseMeta.fromHeaders(HttpHeaders.of(
                Map.of(),
                (name, value) -> true
        ));
        assertNull(emptyMeta.compression());
        assertNull(emptyMeta.routing());
        assertNull(emptyMeta.attempts());

        NRouterResponseMeta mangledMeta = NRouterResponseMeta.fromHeaders(HttpHeaders.of(
                Map.of("x-nr-attempts", List.of("not-a-number")),
                (name, value) -> true
        ));
        assertNull(mangledMeta.attempts());
    }

    @Test
    void planLimitsMapToCreditError() {
        NRouterResponseMeta meta1 = NRouterResponseMeta.fromHeaders(HttpHeaders.of(Map.of("x-nr-limit-source", List.of("plan_allowance_exhausted")), (n,v) -> true));
        NRouterException err1 = NRouterException.gateway("msg", null, 402, meta1);
        assertEquals(NRouterException.Kind.CREDIT, err1.kind());
        assertEquals("plan_allowance_exhausted", err1.code());

        NRouterResponseMeta meta2 = NRouterResponseMeta.fromHeaders(HttpHeaders.of(Map.of("x-nr-limit-source", List.of("plan_required")), (n,v) -> true));
        NRouterException err2 = NRouterException.gateway("msg", null, 402, meta2);
        assertEquals(NRouterException.Kind.CREDIT, err2.kind());
        assertEquals("plan_required", err2.code());

        NRouterException oldErr = NRouterException.gateway("msg", null, 402, null);
        assertEquals(NRouterException.Kind.CREDIT, oldErr.kind());
        // Code stays null if not specified, which is fine, but it classifies correctly.
    }

    @Test
    void tagsAndCompressConfigurationAndHeaders() throws IOException {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/chat/completions", exchange -> {
            byte[] res = "{}".getBytes(StandardCharsets.UTF_8);
            exchange.sendResponseHeaders(200, res.length);
            exchange.getResponseBody().write(res);
            exchange.close();
        });
        server.start();

        try {
            RecordingHttpClient recording = new RecordingHttpClient(NRouterHttpClient.defaultHttpClient());
            String baseUrl = "http://127.0.0.1:" + server.getAddress().getPort();
            NRouterHttpClient client = NRouter.httpClient(
                    "sk-nrouter-test-key",
                    baseUrl,
                    recording,
                    Duration.ofSeconds(5),
                    "trace-123",
                    "sess-456",
                    "{\"team\":\"billing\"}",
                    true);

            assertEquals("{\"team\":\"billing\"}", client.tags());
            assertTrue(client.compress());

            client.chatCompletions(Map.of("model", "test-model"));

            assertFalse(recording.sent.isEmpty());
            HttpRequest sent = recording.sent.get(0);
            assertEquals("Bearer sk-nrouter-test-key", sent.headers().firstValue("Authorization").orElse(null));
            assertEquals("java", sent.headers().firstValue("x-nr-client-language").orElse(null));
            assertEquals("trace-123", sent.headers().firstValue("x-nr-trace-id").orElse(null));
            assertEquals("sess-456", sent.headers().firstValue("x-nr-session-id").orElse(null));
            assertEquals("{\"team\":\"billing\"}", sent.headers().firstValue("x-nr-tags").orElse(null));
            assertEquals("on", sent.headers().firstValue("x-nr-compress").orElse(null));

            // Test withTags and withCompress copy builders — explicit false MUST emit x-nr-compress: off
            NRouterHttpClient modified = client.withTags("{\"team\":\"ml\"}").withCompress(false);
            assertEquals("{\"team\":\"ml\"}", modified.tags());
            assertFalse(modified.compress());
            modified.chatCompletions(Map.of("model", "test-model"));
            assertEquals(2, recording.sent.size());
            HttpRequest sentOff = recording.sent.get(1);
            assertEquals("{\"team\":\"ml\"}", sentOff.headers().firstValue("x-nr-tags").orElse(null));
            assertEquals("off", sentOff.headers().firstValue("x-nr-compress").orElse(null));

            // Unset (null) compress MUST omit x-nr-compress so org/key policy applies.
            NRouterHttpClient unset = client.withCompress(null);
            assertNull(unset.compress());
            unset.chatCompletions(Map.of("model", "test-model"));
            assertEquals(3, recording.sent.size());
            assertFalse(recording.sent.get(2).headers().firstValue("x-nr-compress").isPresent());

            // Test CRLF rejection in tags
            assertThrows(IllegalArgumentException.class, () -> client.withTags("bad\r\ntags"));
        } finally {
            server.stop(0);
        }
    }

    // covers: SDK-10, SDK-8
    @Test
    void exceptionConvenienceGettersAndGuardrailClassification() {
        NRouterResponseMeta meta = NRouterResponseMeta.fromHeaders(HttpHeaders.of(
                Map.of(
                        "x-nr-request-id", List.of("req-999"),
                        "x-nr-limit-source", List.of("plan_allowance_exhausted"),
                        "x-nr-auth-reason", List.of("key_expired"),
                        "x-nr-guardrails", List.of("blocked")
                ),
                (n, v) -> true
        ));

        NRouterException ex = NRouterException.gateway("Request blocked", null, 400, meta);
        assertEquals("req-999", ex.requestId());
        assertEquals("plan_allowance_exhausted", ex.limitSource());
        assertEquals("key_expired", ex.authReason());
        assertEquals("blocked", ex.guardrails());
        assertEquals("guardrail_blocked", ex.code());
        assertEquals(NRouterException.Kind.GUARDRAIL_BLOCKED, ex.kind());
    }

    @Test
    void decisionsHitsWireAndCreateDecisionValidatesAndDecodes() throws Exception {
        java.util.List<String> paths = new java.util.ArrayList<>();
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/decisions", exchange -> {
            paths.add(exchange.getRequestURI().getPath());
            byte[] res = ("{\"id\":\"dec_java_1\",\"object\":\"decision\",\"model\":\"google/gemini-decision-1\","
                    + "\"answers\":{"
                    + "\"escalate\":{\"type\":\"noul\",\"probability\":0.81,\"confidence\":0.62},"
                    + "\"intent\":{\"type\":\"choice\",\"choice\":\"refund\",\"probabilities\":{\"refund\":0.9,\"support\":0.1},\"confidence\":0.8},"
                    + "\"severity\":{\"type\":\"rubric\",\"score\":0.75,\"probabilities\":{\"low\":0.1,\"medium\":0.3,\"high\":0.6},\"confidence\":0.7}"
                    + "},"
                    + "\"usage\":{\"input_tokens\":14,\"output_tokens\":0,\"total_tokens\":14}}")
                    .getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("content-type", "application/json");
            exchange.getResponseHeaders().set("x-nr-request-id", "req_dec_java_1");
            exchange.sendResponseHeaders(200, res.length);
            exchange.getResponseBody().write(res);
            exchange.close();
        });
        server.start();
        try {
            String base = "http://127.0.0.1:" + server.getAddress().getPort() + "/v1";
            NRouterHttpClient client = NRouter.httpClient("sk-nrouter-test", base);

            // Pre-egress check rejects mutually exclusive input + state before HTTP.
            NRouterDecisions.DecisionRequest invalid = NRouterDecisions.DecisionRequest.builder()
                    .model("google/gemini-decision-1")
                    .input("hello")
                    .state(Map.of("turn", 1))
                    .putQuestion("escalate", NRouterDecisions.DecisionQuestion.noul("Should we escalate?"))
                    .build();
            assertThrows(IllegalArgumentException.class, () -> client.createDecision(invalid));
            assertTrue(paths.isEmpty());

            NRouterDecisions.DecisionRequest req = NRouterDecisions.DecisionRequest.builder()
                    .model("google/gemini-decision-1")
                    .input("Customer reports duplicate charge and requests refund.")
                    .putQuestion("escalate", NRouterDecisions.DecisionQuestion.noul("Should we escalate?"))
                    .putQuestion("intent", NRouterDecisions.DecisionQuestion.choice(
                            "Primary intent",
                            Map.of("refund", "Refund request", "support", "Technical issue")))
                    .putQuestion("severity", NRouterDecisions.DecisionQuestion.rubric(
                            "Severity",
                            List.of("low", "medium", "high")))
                    .build();
            NRouterDecisions.DecisionResponse resp = client.createDecision(req);
            assertEquals("dec_java_1", resp.id());
            assertEquals("decision", resp.object());
            assertEquals("req_dec_java_1", resp.meta().requestId());
            assertEquals("noul", resp.answers().get("escalate").type());
            assertEquals(0.81, resp.answers().get("escalate").probability());
            assertEquals("refund", resp.answers().get("intent").choice());
            assertEquals(0.75, resp.answers().get("severity").score());
            assertEquals(14L, resp.usage().totalTokens());
            assertEquals(List.of("/v1/decisions"), paths);
        } finally {
            server.stop(0);
        }
    }

    @Test
    void serializesAndValidatesTraceAndTraceStagesHeaders() throws IOException {
        assertEquals("x-nr-trace", NRouter.TRACE_HEADER);
        assertEquals("x-nr-trace-stages", NRouter.TRACE_STAGES_HEADER);
        assertEquals(List.of("off", "stages", "verbose"), NRouter.TRACE_LEVEL_VALUES);

        List<String> seenTrace = new CopyOnWriteArrayList<>();
        List<String> seenStages = new CopyOnWriteArrayList<>();
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/models", exchange -> {
            seenTrace.add(exchange.getRequestHeaders().getFirst("x-nr-trace"));
            seenStages.add(exchange.getRequestHeaders().getFirst("x-nr-trace-stages"));
            byte[] res = "{\"data\":[]}".getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("content-type", "application/json");
            exchange.sendResponseHeaders(200, res.length);
            exchange.getResponseBody().write(res);
            exchange.close();
        });
        server.start();
        try {
            String base = "http://127.0.0.1:" + server.getAddress().getPort() + "/v1";
            NRouterHttpClient client = NRouter.httpClient("sk-nrouter-test", base)
                    .withTrace(NRouter.TraceLevel.STAGES)
                    .withTraceStages(NRouter.TraceLevel.OFF);
            assertEquals("stages", client.trace());
            assertEquals("off", client.traceStages());
            client.models();
            assertEquals(List.of("stages"), seenTrace);
            assertEquals(List.of("off"), seenStages);

            assertThrows(IllegalArgumentException.class, () -> client.withTrace("stages\r\nX-Bad: 1"));
            assertThrows(IllegalArgumentException.class, () -> client.withTraceStages("invalid"));
        } finally {
            server.stop(0);
        }
    }
}
