package ai.nrouter.sdk

public const val WEB_SEARCH_FIELD: String = "nrouter_web_search"
public const val CACHE_FIELD: String = "nrouter_cache"
public const val FALLBACKS_FIELD: String = "nrouter_fallbacks"
public const val OPTIMIZE_FIELD: String = "nrouter_optimize"
public const val COST_BAND_FIELD: String = "nrouter_cost_band"
public const val GUARDRAILS_FIELD: String = "nrouter_guardrails"
public const val HOST_FIELD: String = "nrouter_host"
public const val TAGS_FIELD: String = "nrouter_tags"

public const val MAX_FALLBACKS: Int = 4
public const val MAX_GUARDRAILS: Int = 8
public const val MAX_TAGS: Int = 16
public const val MAX_TAG_KEY_BYTES: Int = 64
public const val MAX_TAG_VALUE_BYTES: Int = 256

public val EXTRA_BODY_FIELDS: List<String> = listOf(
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
    TAGS_FIELD,
)

public val OPTIMIZE_VALUES: List<String> = listOf("quality", "balanced", "cost")
public val COST_BAND_VALUES: List<String> = listOf("low", "mid", "high")

private val TENANCY_KEYS: Set<String> = setOf(
    "organizationid",
    "orgid",
    "teamid",
    "userid",
    "nrouterorg",
)

private val HOST_KEY_REGEX: Regex = Regex("^[a-z0-9][a-z0-9_-]*$")

/**
 * Typed per-request options mapping onto the closed set of gateway `extra_body_fields`.
 *
 * Inherited by `nrouter-sdk-android` as well as JVM Kotlin callers.
 */
public data class NRouterFeatureOptions(
    val promptTemplateId: String? = null,
    val promptVersionId: String? = null,
    val promptVariables: Map<String, Any?>? = null,
    val webSearch: Boolean? = null,
    val cache: Boolean? = null,
    val fallbacks: List<String>? = null,
    val optimize: String? = null,
    val costBand: String? = null,
    val guardrails: List<String>? = null,
    val host: String? = null,
    val tags: Map<String, String>? = null,
)

private fun normalizeOptionNames(
    entries: List<String>,
    field: String,
    ceiling: Int,
): List<String> {
    val out = ArrayList<String>(entries.size)
    for (entry in entries) {
        val trimmed = entry.trim()
        if (trimmed.isEmpty()) {
            throw NRouterError.Configuration(
                "$field contains an empty entry; every entry must be a non-empty name."
            )
        }
        out.add(trimmed)
    }
    if (out.size > ceiling) {
        throw NRouterError.Configuration(
            "$field carries ${out.size} entries; the gateway accepts at most $ceiling."
        )
    }
    return out
}

/**
 * Map [NRouterFeatureOptions] onto the exact gateway `extra_body_fields`.
 */
public fun buildExtraBody(options: NRouterFeatureOptions): Map<String, Any> {
    val out = LinkedHashMap<String, Any>()
    val trimmedTemplateId = options.promptTemplateId?.trim().orEmpty()
    if (trimmedTemplateId.isNotEmpty()) {
        out[PROMPT_TEMPLATE_ID_FIELD] = options.promptTemplateId!!
    }
    val trimmedVersionId = options.promptVersionId?.trim().orEmpty()
    if (trimmedVersionId.isNotEmpty()) {
        if (trimmedTemplateId.isEmpty()) {
            throw NRouterError.Configuration(
                "promptVersionId requires promptTemplateId; the gateway refuses " +
                    "nrouter_prompt_version_id without nrouter_prompt_template_id."
            )
        }
        out[PROMPT_VERSION_ID_FIELD] = trimmedVersionId
    }
    if (!options.promptVariables.isNullOrEmpty()) {
        out[PROMPT_VARIABLES_FIELD] = LinkedHashMap(options.promptVariables)
    }
    if (options.webSearch != null) {
        out[WEB_SEARCH_FIELD] = options.webSearch
    }
    if (options.cache == false) {
        out[CACHE_FIELD] = false
    }
    if (!options.fallbacks.isNullOrEmpty()) {
        out[FALLBACKS_FIELD] = normalizeOptionNames(options.fallbacks, "fallbacks", MAX_FALLBACKS)
    }
    if (options.optimize != null) {
        if (options.optimize !in OPTIMIZE_VALUES) {
            throw NRouterError.Configuration(
                "optimize must be \"quality\", \"balanced\", or \"cost\"; it maps onto the " +
                    "gateway field nrouter_optimize and applies to nrouter/auto only."
            )
        }
        out[OPTIMIZE_FIELD] = options.optimize
    }
    if (options.costBand != null) {
        if (options.costBand !in COST_BAND_VALUES) {
            throw NRouterError.Configuration(
                "costBand must be \"low\", \"mid\", or \"high\"; it maps onto the gateway " +
                    "field nrouter_cost_band and applies to cost-mode nrouter/auto requests only."
            )
        }
        out[COST_BAND_FIELD] = options.costBand
    }
    if (!options.guardrails.isNullOrEmpty()) {
        out[GUARDRAILS_FIELD] = normalizeOptionNames(options.guardrails, "guardrails", MAX_GUARDRAILS)
    }
    if (options.host != null) {
        if (options.host.contains('\r') || options.host.contains('\n') || !HOST_KEY_REGEX.matches(options.host)) {
            throw NRouterError.Configuration(
                "host must be a lowercase host key matching ^[a-z0-9][a-z0-9_-]*$; " +
                    "it maps onto the gateway field nrouter_host and header x-nr-host."
            )
        }
        out[HOST_FIELD] = options.host
    }
    if (!options.tags.isNullOrEmpty()) {
        out[TAGS_FIELD] = validateTags(options.tags)
    }
    return out
}

private fun validateTags(tags: Map<String, String>): Map<String, String> {
    if (tags.size > MAX_TAGS) {
        throw NRouterError.Configuration(
            "tags carries ${tags.size} entries; the gateway accepts at most $MAX_TAGS entries for nrouter_tags."
        )
    }
    val out = LinkedHashMap<String, String>(tags.size)
    for ((key, value) in tags) {
        if (key.isBlank()) {
            throw NRouterError.Configuration("tags contains an empty key; every tag key must be non-empty.")
        }
        if (key.toByteArray(Charsets.UTF_8).size > MAX_TAG_KEY_BYTES) {
            throw NRouterError.Configuration("tag key \"$key\" exceeds $MAX_TAG_KEY_BYTES UTF-8 bytes.")
        }
        if (value.toByteArray(Charsets.UTF_8).size > MAX_TAG_VALUE_BYTES) {
            throw NRouterError.Configuration("tag value for \"$key\" exceeds $MAX_TAG_VALUE_BYTES UTF-8 bytes.")
        }
        out[key] = value
    }
    return out
}

/**
 * Refuse body keys that attempt to spoof tenancy or pollute prototypes.
 */
public fun vetExtra(extra: Map<String, Any?>?) {
    if (extra == null) return
    for (key in extra.keys) {
        val norm = key.lowercase(java.util.Locale.ROOT).replace("_", "")
        if (norm in TENANCY_KEYS) {
            throw NRouterError.Configuration(
                "extra must not carry the tenancy field \"$key\". The gateway resolves " +
                    "organization, team, and user from the authenticated API key alone."
            )
        }
        if (key == "__proto__") {
            throw NRouterError.Configuration("extra must not carry a \"__proto__\" key.")
        }
    }
}
