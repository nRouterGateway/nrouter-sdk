package ai.nrouter.sdk;

import static org.junit.jupiter.api.Assertions.*;

import org.junit.jupiter.api.Test;

class NRouterExceptionRedactionTest {

    private static final String SAMPLE_JWT =
            "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c";

    @Test
    void redactKeysMasksBearerJwtAndKeysIdempotently() {
        String raw = "Authorization: Bearer abcDEF_123.456~+/== "
                + "alt=bearer lowercase_token_99 "
                + "jwt=" + SAMPLE_JWT + " "
                + "key=sk-nrouter-SECRET123456 "
                + "upstream=sk-UPSTREAM987654";

        String redacted = NRouterException.redactKeys(raw);
        assertFalse(redacted.contains("abcDEF_123"), redacted);
        assertFalse(redacted.contains("lowercase_token_99"), redacted);
        assertFalse(redacted.contains("eyJhbGciOi"), redacted);
        assertFalse(redacted.contains("SECRET123456"), redacted);
        assertFalse(redacted.contains("UPSTREAM987654"), redacted);

        assertTrue(redacted.contains("Authorization: Bearer [REDACTED]"), redacted);
        assertTrue(redacted.contains("alt=Bearer [REDACTED]"), redacted);
        assertTrue(redacted.contains("jwt=[REDACTED_JWT]"), redacted);
        assertTrue(redacted.contains("key=sk-nrouter-***"), redacted);
        assertTrue(redacted.contains("upstream=sk-***"), redacted);

        assertEquals(redacted, NRouterException.redactKeys(redacted));
    }

    @Test
    void constructionTimeRedactsSecretsInGetMessageAndFormatError() {
        String raw = "Authorization: Bearer secretToken_99 jwt=" + SAMPLE_JWT + " key=sk-nrouter-SECRET123456";
        NRouterResponseMeta meta = NRouterResponseMeta.fromHeaders(
                java.net.http.HttpHeaders.of(
                        java.util.Map.of("x-nr-request-id", java.util.List.of("req_redact_java")),
                        (k, v) -> true));

        NRouterException gw = NRouterException.gateway(raw, "invalid_api_key", 401, meta);
        NRouterException tr = NRouterException.transport(raw);
        NRouterException cfg = NRouterException.configuration(raw);

        for (NRouterException err : new NRouterException[] {gw, tr, cfg}) {
            String msg = err.getMessage();
            assertNotNull(msg);
            assertFalse(msg.contains("secretToken_99"), msg);
            assertFalse(msg.contains("eyJhbGciOi"), msg);
            assertFalse(msg.contains("SECRET123456"), msg);
            assertTrue(msg.contains("Bearer [REDACTED]"), msg);
            assertTrue(msg.contains("[REDACTED_JWT]"), msg);
            assertTrue(msg.contains("sk-nrouter-***"), msg);

            String formatted = NRouterException.formatError(err);
            assertFalse(formatted.contains("secretToken_99"), formatted);
            assertFalse(formatted.contains("eyJhbGciOi"), formatted);
            assertFalse(formatted.contains("SECRET123456"), formatted);
        }
    }
}
