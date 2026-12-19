package ai.nrouter.sdk;

import static org.junit.jupiter.api.Assertions.*;

import java.net.http.HttpHeaders;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

class ByokHostAndRedactionTest {

    @Test
    void responseMetaParsesXNrHost() {
        assertTrue(NRouterResponseMeta.HEADER_NAMES.contains("x-nr-host"));
        NRouterResponseMeta meta = NRouterResponseMeta.fromHeaders(HttpHeaders.of(
                Map.of(
                        "x-nr-request-id", List.of("req_host_java"),
                        "x-nr-host", List.of("google"),
                        "x-nr-cost-status", List.of("byok")),
                (a, b) -> true));
        assertEquals("google", meta.host());
        assertEquals("byok", meta.costStatus());

        NRouterResponseMeta empty = NRouterResponseMeta.fromHeaders(
                HttpHeaders.of(Map.of(), (a, b) -> true));
        assertNull(empty.host());
    }

    @Test
    void formatHostAndExtraBodyAndWithHostValidateOpenRegex() {
        for (String valid : List.of("google", "azure", "deepinfra", "future-host_2")) {
            assertEquals(valid, NRouter.formatHost(valid));
            assertEquals(Map.of("nrouter_host", valid), NRouter.hostExtraBody(valid));
            assertEquals(
                    Map.of("nrouter_host", valid),
                    NRouter.buildExtraBody(null, null, null, null, null, valid));
            NRouterHttpClient client = NRouter.httpClient("sk-nrouter-test1234567890").withHost(valid);
            assertEquals(valid, client.host());
        }

        for (String bad : List.of("", "Google", " google", "google\r\n", "google\n", "-google", "_google", "google/v1")) {
            assertThrows(IllegalArgumentException.class, () -> NRouter.formatHost(bad), bad);
            assertThrows(
                    IllegalArgumentException.class,
                    () -> NRouter.httpClient("sk-nrouter-test1234567890").withHost(bad),
                    bad);
        }
    }

    @Test
    void redactKeysMasksMetaLLMKeysIdempotently() {
        String metaKey = "LLM|" + "1234567890123456|" + "AbCdEfGhIjKlMnOpQrStUvWxYz";
        String syntheticKey = "sk-" + "nrouter-" + "SECRET123456";
        String raw = "meta=" + metaKey + " auth=Bearer " + metaKey + " key=" + syntheticKey;
        String redacted = NRouterException.redactKeys(raw);

        assertFalse(redacted.contains("1234567890123456"), redacted);
        assertFalse(redacted.contains("AbCdEfGhIjKlMnOpQrStUvWxYz"), redacted);
        assertFalse(redacted.contains("SECRET123456"), redacted);
        assertTrue(redacted.contains("meta=LLM|***"), redacted);
        assertEquals(redacted, NRouterException.redactKeys(redacted));
    }

    @Test
    void httpClientToStringRedactsApiKey() {
        String longTestKey = "sk-" + "nrouter-" + "supersecretvalue" + "9876";
        NRouterHttpClient client = NRouter.httpClient(longTestKey, "https://api.nrouter.ai/v1");
        String repr = client.toString();
        assertFalse(repr.contains("supersecretvalue"), repr);
        assertTrue(repr.contains("sk-nrouter-...9876"), repr);
        assertTrue(repr.contains("https://api.nrouter.ai/v1"), repr);

        String shortTestKey = "sk-" + "nrouter-" + "1234";
        NRouterHttpClient shortKeyClient = NRouter.httpClient(shortTestKey, "https://api.nrouter.ai/v1");
        String shortRepr = shortKeyClient.toString();
        assertFalse(shortRepr.contains(shortTestKey), shortRepr);
        assertTrue(shortRepr.contains("sk-nrouter-***"), shortRepr);
    }
}
