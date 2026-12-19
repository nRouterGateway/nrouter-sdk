package ai.nrouter.sdk.android

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import ai.nrouter.sdk.NRouterResponseMeta
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertTrue

@RunWith(RobolectricTestRunner::class)
class ByokHostAndRedactionTest {

    private val context: Context get() = ApplicationProvider.getApplicationContext()

    @Test
    fun `Android create forwards host pin and validates shape`() {
        val client = NRouterAndroid.create(context, apiKey = "sk-nrouter-test1234", host = "google")
        assertEquals("google", client.host)

        assertFailsWith<IllegalArgumentException> {
            NRouterAndroid.create(context, apiKey = "sk-nrouter-test1234", host = "bad\r\nhost")
        }
    }

    @Test
    fun `Android delegates x-nr-host meta and Meta LLM key redaction to Kotlin core`() {
        val meta = NRouterResponseMeta.fromLookup { if (it == "x-nr-host") "google" else null }
        assertEquals("google", meta.host)

        val metaKey = "LLM|1234567890123456|AbCdEfGhIjKlMnOpQrStUvWxYz"
        val redacted = NRouterAndroid.redactKeys("meta=$metaKey auth=Bearer $metaKey")
        assertFalse(redacted.contains("1234567890123456"), redacted)
        assertFalse(redacted.contains("AbCdEfGhIjKlMnOpQrStUvWxYz"), redacted)
        assertTrue(redacted.contains("meta=LLM|***"), redacted)
        assertEquals(redacted, NRouterAndroid.redactKeys(redacted))
    }
}
