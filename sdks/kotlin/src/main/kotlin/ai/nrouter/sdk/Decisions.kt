package ai.nrouter.sdk

import org.json.JSONArray
import org.json.JSONObject

public object NRouterDecisions {
    public const val MAX_QUESTIONS: Int = 1000
    public const val MAX_QUESTION_KEY_LENGTH: Int = 128
    public const val MIN_CRITERIA_ITEMS: Int = 2
    public const val MAX_CRITERIA_ITEMS: Int = 255
}

/** Closed-set question definition for `POST /v1/decisions`. */
public sealed class DecisionQuestion {
    public abstract val instructions: String
    public abstract fun toJson(): JSONObject

    public data class Noul(
        override val instructions: String,
        val criteria: Map<String, String>? = null,
    ) : DecisionQuestion() {
        override fun toJson(): JSONObject = JSONObject().apply {
            put("type", "noul")
            put("instructions", instructions)
            criteria?.let { put("criteria", JSONObject(it)) }
        }
    }

    public data class Choice(
        override val instructions: String,
        val criteria: Map<String, String?>,
    ) : DecisionQuestion() {
        override fun toJson(): JSONObject = JSONObject().apply {
            put("type", "choice")
            put("instructions", instructions)
            val critObj = JSONObject()
            criteria.forEach { (k, v) -> critObj.put(k, v ?: JSONObject.NULL) }
            put("criteria", critObj)
        }
    }

    public data class Rubric(
        override val instructions: String,
        val criteria: List<String>,
    ) : DecisionQuestion() {
        override fun toJson(): JSONObject = JSONObject().apply {
            put("type", "rubric")
            put("instructions", instructions)
            put("criteria", JSONArray(criteria))
        }
    }
}

/** Typed request payload for `POST /v1/decisions`. */
public data class DecisionRequest(
    val model: String,
    val input: Any? = null,
    val state: Any? = null,
    val questions: Map<String, DecisionQuestion>,
    val user: String? = null,
    val metadata: Map<String, Any?>? = null,
    val nrouterHost: String? = null,
    val nrouterGuardrails: List<String>? = null,
) {
    /** Validate request fields pre-egress before sending any HTTP call. */
    public fun validate() {
        if (model.trim().isEmpty()) {
            throw NRouterError.Configuration("decisions request requires a non-empty model")
        }
        val hasInput = input != null
        val hasState = state != null
        if (hasInput == hasState) {
            throw NRouterError.Configuration(
                "decisions request requires exactly one of input or state (mutually exclusive)",
            )
        }
        if (questions.isEmpty() || questions.size > NRouterDecisions.MAX_QUESTIONS) {
            throw NRouterError.Configuration(
                "decisions request questions must contain 1..${NRouterDecisions.MAX_QUESTIONS} entries",
            )
        }
        for ((key, q) in questions) {
            if (key.isEmpty() || key.length > NRouterDecisions.MAX_QUESTION_KEY_LENGTH) {
                throw NRouterError.Configuration(
                    "decision question key '$key' must be 1..${NRouterDecisions.MAX_QUESTION_KEY_LENGTH} characters",
                )
            }
            if (q.instructions.trim().isEmpty()) {
                throw NRouterError.Configuration(
                    "decision question '$key' requires non-empty instructions",
                )
            }
            when (q) {
                is DecisionQuestion.Noul -> {
                    val crit = q.criteria
                    if (crit != null && crit.size > 2) {
                        throw NRouterError.Configuration(
                            "decision question '$key' (noul) criteria may have at most 2 keys",
                        )
                    }
                }
                is DecisionQuestion.Choice -> {
                    val n = q.criteria.size
                    if (n < NRouterDecisions.MIN_CRITERIA_ITEMS || n > NRouterDecisions.MAX_CRITERIA_ITEMS) {
                        throw NRouterError.Configuration(
                            "decision question '$key' (choice) must define ${NRouterDecisions.MIN_CRITERIA_ITEMS}..${NRouterDecisions.MAX_CRITERIA_ITEMS} options",
                        )
                    }
                }
                is DecisionQuestion.Rubric -> {
                    val n = q.criteria.size
                    if (n < NRouterDecisions.MIN_CRITERIA_ITEMS || n > NRouterDecisions.MAX_CRITERIA_ITEMS) {
                        throw NRouterError.Configuration(
                            "decision question '$key' (rubric) must define ${NRouterDecisions.MIN_CRITERIA_ITEMS}..${NRouterDecisions.MAX_CRITERIA_ITEMS} levels",
                        )
                    }
                    if (q.criteria.any { it.trim().isEmpty() }) {
                        throw NRouterError.Configuration(
                            "decision question '$key' (rubric) criteria entries must be non-empty",
                        )
                    }
                }
            }
        }
    }

    public fun toJson(): JSONObject {
        validate()
        return JSONObject().apply {
            put("model", model)
            input?.let { put("input", it) }
            state?.let { put("state", it) }
            val qObj = JSONObject()
            questions.forEach { (k, q) -> qObj.put(k, q.toJson()) }
            put("questions", qObj)
            user?.let { put("user", it) }
            metadata?.let { put("metadata", JSONObject(it)) }
            nrouterHost?.let { put("nrouter_host", it) }
            nrouterGuardrails?.let { put("nrouter_guardrails", JSONArray(it)) }
        }
    }
}

/** One keyed answer in [DecisionResponse]. */
public sealed class DecisionAnswer {
    public abstract val confidence: Double

    public data class Noul(
        val probability: Double,
        override val confidence: Double,
    ) : DecisionAnswer()

    public data class Choice(
        val choice: String,
        val probabilities: Map<String, Double>,
        override val confidence: Double,
    ) : DecisionAnswer()

    public data class Rubric(
        val score: Double,
        val probabilities: Map<String, Double>,
        override val confidence: Double,
    ) : DecisionAnswer()

    internal companion object {
        private fun parseProbs(obj: JSONObject): Map<String, Double> {
            val raw = obj.optJSONObject("probabilities") ?: return emptyMap()
            val out = LinkedHashMap<String, Double>()
            val keys = raw.keys()
            while (keys.hasNext()) {
                val k = keys.next()
                out[k] = raw.optDouble(k, 0.0)
            }
            return out
        }

        fun fromJson(obj: JSONObject): DecisionAnswer {
            val confidence = obj.optDouble("confidence", 0.0)
            return when (val type = obj.optString("type", "")) {
                "noul" -> Noul(
                    probability = obj.optDouble("probability", 0.0),
                    confidence = confidence,
                )
                "choice" -> Choice(
                    choice = obj.optString("choice", ""),
                    probabilities = parseProbs(obj),
                    confidence = confidence,
                )
                "rubric" -> Rubric(
                    score = obj.optDouble("score", 0.0),
                    probabilities = parseProbs(obj),
                    confidence = confidence,
                )
                else -> throw NRouterError.Configuration("Unknown decision answer type: '$type'")
            }
        }
    }
}

public data class DecisionUsage(
    val inputTokens: Long,
    val outputTokens: Long,
    val totalTokens: Long,
    val cachedInputTokens: Long = 0L,
)

public data class DecisionResponse(
    val id: String,
    val obj: String,
    val model: String,
    val answers: Map<String, DecisionAnswer>,
    val usage: DecisionUsage,
    val meta: NRouterResponseMeta,
) {
    internal companion object {
        fun fromResponse(response: NRouter.Response): DecisionResponse {
            val root = response.body
            val answersObj = root.optJSONObject("answers")
            val parsedAnswers = LinkedHashMap<String, DecisionAnswer>()
            if (answersObj != null) {
                val keys = answersObj.keys()
                while (keys.hasNext()) {
                    val key = keys.next()
                    val item = answersObj.optJSONObject(key) ?: continue
                    parsedAnswers[key] = DecisionAnswer.fromJson(item)
                }
            }
            val usageObj = root.optJSONObject("usage")
            val usage = DecisionUsage(
                inputTokens = usageObj?.optLong("input_tokens", 0L) ?: 0L,
                outputTokens = usageObj?.optLong("output_tokens", 0L) ?: 0L,
                totalTokens = usageObj?.optLong("total_tokens", 0L) ?: 0L,
                cachedInputTokens = usageObj?.optLong("cached_input_tokens", 0L) ?: 0L,
            )
            return DecisionResponse(
                id = root.optString("id", ""),
                obj = root.optString("object", "decision"),
                model = root.optString("model", ""),
                answers = parsedAnswers,
                usage = usage,
                meta = response.meta,
            )
        }
    }
}
