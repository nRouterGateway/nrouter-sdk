package ai.nrouter.sdk

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertTrue

class ByokHostAndRedactionTest {

    @Test
    fun `response meta parses x-nr-host`() {
        assertTrue("x-nr-host" in NRouterResponseMeta.HEADER_NAMES)
        val meta = NRouterResponseMeta.fromLookup { name ->
            when (name) {
                "x-nr-request-id" -> "req_host_kt"
                "x-nr-host" -> "google"
                "x-nr-cost-status" -> "byok"
                else -> null
            }
        }
        assertEquals("google", meta.host)
        assertEquals("byok", meta.costStatus)
        assertNull(NRouterResponseMeta.fromLookup { null }.host)
    }

    @Test
    fun `formatHost, hostExtraBody, and withHost accept open lowercase keys and reject invalid shapes`() {
        for (valid in listOf("google", "azure", "deepinfra", "future-host_2")) {
            assertEquals(valid, NRouter.formatHost(valid))
            assertEquals(mapOf("nrouter_host" to valid), NRouter.hostExtraBody(valid))
            val client = NRouter(apiKey = "sk-nrouter-test1234").withHost(valid)
            assertEquals(valid, client.host)
        }
        for (bad in listOf("", "Google", " google", "google\r\n", "google\n", "-google", "_google", "google/v1")) {
            assertFailsWith<IllegalArgumentException>(bad) { NRouter.formatHost(bad) }
            assertFailsWith<IllegalArgumentException>(bad) {
                NRouter(apiKey = "sk-nrouter-test1234", host = bad)
            }
        }
    }

    @Test
    fun `redactKeys masks Meta LLM keys standalone and in Bearer headers idempotently`() {
        val metaKey = "LLM|1234567890123456|AbCdEfGhIjKlMnOpQrStUvWxYz"
        val raw = "meta=$metaKey auth=Bearer $metaKey key=sk-nrouter-SECRET123456"
        val redacted = redactKeys(raw)

        assertFalse(redacted.contains("1234567890123456"), redacted)
        assertFalse(redacted.contains("AbCdEfGhIjKlMnOpQrStUvWxYz"), redacted)
        assertFalse(redacted.contains("SECRET123456"), redacted)
        assertTrue(redacted.contains("meta=LLM|***"), redacted)
        assertEquals(redacted, redactKeys(redacted))
    }
}
