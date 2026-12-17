package ai.nrouter.sdk

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class RedactionTest {

    private val sampleJwt =
        "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"

    @Test
    fun `redactKeys masks Bearer tokens, JWTs, and API keys idempotently`() {
        val raw = "Authorization: Bearer abcDEF_123.456~+/== " +
            "alt=bearer lowercase_token_99 " +
            "jwt=$sampleJwt " +
            "key=sk-nrouter-SECRET123456 " +
            "upstream=sk-UPSTREAM987654"

        val redacted = redactKeys(raw)
        assertFalse(redacted.contains("abcDEF_123"), redacted)
        assertFalse(redacted.contains("lowercase_token_99"), redacted)
        assertFalse(redacted.contains("eyJhbGciOi"), redacted)
        assertFalse(redacted.contains("SECRET123456"), redacted)
        assertFalse(redacted.contains("UPSTREAM987654"), redacted)

        assertTrue(redacted.contains("Authorization: Bearer [REDACTED]"), redacted)
        assertTrue(redacted.contains("alt=Bearer [REDACTED]"), redacted)
        assertTrue(redacted.contains("jwt=[REDACTED_JWT]"), redacted)
        assertTrue(redacted.contains("key=sk-nrouter-***"), redacted)
        assertTrue(redacted.contains("upstream=sk-***"), redacted)

        assertEquals(redacted, redactKeys(redacted))
    }

    @Test
    fun `construction-time redaction masks secrets in message and formatError`() {
        val raw = "Authorization: Bearer secretToken_99 jwt=$sampleJwt key=sk-nrouter-SECRET123456"
        val body = NRouterErrorBody(message = raw, code = "invalid_api_key", status = 401)
        val errors = listOf(
            NRouterError.fromCode(body),
            NRouterError.Transport(raw),
            NRouterError.Configuration(raw),
        )

        for (err in errors) {
            val msg = err.message.orEmpty()
            assertFalse(msg.contains("secretToken_99"), msg)
            assertFalse(msg.contains("eyJhbGciOi"), msg)
            assertFalse(msg.contains("SECRET123456"), msg)
            assertTrue(msg.contains("Bearer [REDACTED]"), msg)
            assertTrue(msg.contains("[REDACTED_JWT]"), msg)
            assertTrue(msg.contains("sk-nrouter-***"), msg)

            val formatted = formatError(err)
            assertFalse(formatted.contains("secretToken_99"), formatted)
            assertFalse(formatted.contains("eyJhbGciOi"), formatted)
            assertFalse(formatted.contains("SECRET123456"), formatted)
        }
    }
}
