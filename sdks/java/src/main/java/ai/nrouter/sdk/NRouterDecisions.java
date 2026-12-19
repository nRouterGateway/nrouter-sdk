package ai.nrouter.sdk;

import com.fasterxml.jackson.databind.JsonNode;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Typed request and response shapes for {@code POST /v1/decisions}.
 */
public final class NRouterDecisions {
    public static final int MAX_QUESTIONS = 1000;
    public static final int MAX_QUESTION_KEY_LENGTH = 128;
    public static final int MIN_CRITERIA_ITEMS = 2;
    public static final int MAX_CRITERIA_ITEMS = 255;

    private NRouterDecisions() {
    }

    /** A closed-set question on {@code POST /v1/decisions} ({@code noul}, {@code choice}, or {@code rubric}). */
    public static final class DecisionQuestion {
        private final String type;
        private final String instructions;
        private final Map<String, String> choiceCriteria;
        private final List<String> rubricCriteria;

        private DecisionQuestion(
                String type,
                String instructions,
                Map<String, String> choiceCriteria,
                List<String> rubricCriteria) {
            this.type = type;
            this.instructions = instructions;
            this.choiceCriteria = choiceCriteria;
            this.rubricCriteria = rubricCriteria;
        }

        public static DecisionQuestion noul(String instructions) {
            return new DecisionQuestion("noul", instructions, null, null);
        }

        public static DecisionQuestion noul(String instructions, Map<String, String> criteria) {
            Map<String, String> copy = criteria == null ? null : Collections.unmodifiableMap(new LinkedHashMap<>(criteria));
            return new DecisionQuestion("noul", instructions, copy, null);
        }

        public static DecisionQuestion choice(String instructions, Map<String, String> criteria) {
            Map<String, String> copy = criteria == null ? Map.of() : Collections.unmodifiableMap(new LinkedHashMap<>(criteria));
            return new DecisionQuestion("choice", instructions, copy, null);
        }

        public static DecisionQuestion rubric(String instructions, List<String> criteria) {
            List<String> copy = criteria == null ? List.of() : Collections.unmodifiableList(new ArrayList<>(criteria));
            return new DecisionQuestion("rubric", instructions, null, copy);
        }

        public String type() { return type; }
        public String instructions() { return instructions; }

        public Map<String, Object> toMap() {
            Map<String, Object> map = new LinkedHashMap<>();
            map.put("type", type);
            map.put("instructions", instructions);
            if ("noul".equals(type) && choiceCriteria != null) {
                map.put("criteria", choiceCriteria);
            } else if ("choice".equals(type)) {
                map.put("criteria", choiceCriteria != null ? choiceCriteria : Map.of());
            } else if ("rubric".equals(type)) {
                map.put("criteria", rubricCriteria != null ? rubricCriteria : List.of());
            }
            return Collections.unmodifiableMap(map);
        }
    }

    /** Typed request payload for {@code POST /v1/decisions}. */
    public static final class DecisionRequest {
        private final String model;
        private final Object input;
        private final Object state;
        private final Map<String, DecisionQuestion> questions;
        private final String user;
        private final Map<String, Object> metadata;
        private final String nrouterHost;
        private final List<String> nrouterGuardrails;

        private DecisionRequest(Builder builder) {
            this.model = builder.model;
            this.input = builder.input;
            this.state = builder.state;
            this.questions = Collections.unmodifiableMap(new LinkedHashMap<>(builder.questions));
            this.user = builder.user;
            this.metadata = builder.metadata == null ? null : Collections.unmodifiableMap(new LinkedHashMap<>(builder.metadata));
            this.nrouterHost = builder.nrouterHost;
            this.nrouterGuardrails = builder.nrouterGuardrails == null ? null : Collections.unmodifiableList(new ArrayList<>(builder.nrouterGuardrails));
        }

        public static Builder builder() { return new Builder(); }

        public void validate() {
            if (model == null || model.trim().isEmpty()) {
                throw new IllegalArgumentException("decisions request requires a non-empty model");
            }
            boolean hasInput = input != null;
            boolean hasState = state != null;
            if (hasInput == hasState) {
                throw new IllegalArgumentException(
                        "decisions request requires exactly one of input or state (mutually exclusive)");
            }
            if (questions.isEmpty() || questions.size() > MAX_QUESTIONS) {
                throw new IllegalArgumentException(
                        "decisions request questions must contain 1.." + MAX_QUESTIONS + " entries");
            }
            for (Map.Entry<String, DecisionQuestion> entry : questions.entrySet()) {
                String key = entry.getKey();
                DecisionQuestion q = entry.getValue();
                if (key == null || key.isEmpty() || key.length() > MAX_QUESTION_KEY_LENGTH) {
                    throw new IllegalArgumentException(
                            "decision question key '" + key + "' must be 1.." + MAX_QUESTION_KEY_LENGTH + " characters");
                }
                if (q == null || q.instructions == null || q.instructions.trim().isEmpty()) {
                    throw new IllegalArgumentException(
                            "decision question '" + key + "' requires non-empty instructions");
                }
                if ("noul".equals(q.type)) {
                    if (q.choiceCriteria != null && q.choiceCriteria.size() > 2) {
                        throw new IllegalArgumentException(
                                "decision question '" + key + "' (noul) criteria may have at most 2 keys");
                    }
                } else if ("choice".equals(q.type)) {
                    int n = q.choiceCriteria == null ? 0 : q.choiceCriteria.size();
                    if (n < MIN_CRITERIA_ITEMS || n > MAX_CRITERIA_ITEMS) {
                        throw new IllegalArgumentException(
                                "decision question '" + key + "' (choice) must define "
                                        + MIN_CRITERIA_ITEMS + ".." + MAX_CRITERIA_ITEMS + " options");
                    }
                } else if ("rubric".equals(q.type)) {
                    int n = q.rubricCriteria == null ? 0 : q.rubricCriteria.size();
                    if (n < MIN_CRITERIA_ITEMS || n > MAX_CRITERIA_ITEMS) {
                        throw new IllegalArgumentException(
                                "decision question '" + key + "' (rubric) must define "
                                        + MIN_CRITERIA_ITEMS + ".." + MAX_CRITERIA_ITEMS + " levels");
                    }
                    for (String lvl : q.rubricCriteria) {
                        if (lvl == null || lvl.trim().isEmpty()) {
                            throw new IllegalArgumentException(
                                    "decision question '" + key + "' (rubric) criteria entries must be non-empty");
                        }
                    }
                }
            }
        }

        public Map<String, Object> toMap() {
            validate();
            Map<String, Object> out = new LinkedHashMap<>();
            out.put("model", model);
            if (input != null) {
                out.put("input", input);
            }
            if (state != null) {
                out.put("state", state);
            }
            Map<String, Object> qs = new LinkedHashMap<>();
            for (Map.Entry<String, DecisionQuestion> entry : questions.entrySet()) {
                qs.put(entry.getKey(), entry.getValue().toMap());
            }
            out.put("questions", qs);
            if (user != null) {
                out.put("user", user);
            }
            if (metadata != null) {
                out.put("metadata", metadata);
            }
            if (nrouterHost != null) {
                out.put("nrouter_host", nrouterHost);
            }
            if (nrouterGuardrails != null) {
                out.put("nrouter_guardrails", nrouterGuardrails);
            }
            return Collections.unmodifiableMap(out);
        }

        public static final class Builder {
            private String model;
            private Object input;
            private Object state;
            private final Map<String, DecisionQuestion> questions = new LinkedHashMap<>();
            private String user;
            private Map<String, Object> metadata;
            private String nrouterHost;
            private List<String> nrouterGuardrails;

            public Builder model(String model) { this.model = model; return this; }
            public Builder input(Object input) { this.input = input; return this; }
            public Builder state(Object state) { this.state = state; return this; }
            public Builder putQuestion(String key, DecisionQuestion question) { this.questions.put(key, question); return this; }
            public Builder questions(Map<String, DecisionQuestion> questions) {
                this.questions.clear();
                if (questions != null) {
                    this.questions.putAll(questions);
                }
                return this;
            }
            public Builder user(String user) { this.user = user; return this; }
            public Builder metadata(Map<String, Object> metadata) { this.metadata = metadata; return this; }
            public Builder nrouterHost(String nrouterHost) { this.nrouterHost = nrouterHost; return this; }
            public Builder nrouterGuardrails(List<String> nrouterGuardrails) { this.nrouterGuardrails = nrouterGuardrails; return this; }

            public DecisionRequest build() { return new DecisionRequest(this); }
        }
    }

    /** One keyed answer from {@code POST /v1/decisions}. */
    public static final class DecisionAnswer {
        private final String type;
        private final Double probability;
        private final String choice;
        private final Double score;
        private final Map<String, Double> probabilities;
        private final double confidence;

        private DecisionAnswer(
                String type,
                Double probability,
                String choice,
                Double score,
                Map<String, Double> probabilities,
                double confidence) {
            this.type = type;
            this.probability = probability;
            this.choice = choice;
            this.score = score;
            this.probabilities = probabilities;
            this.confidence = confidence;
        }

        public static DecisionAnswer fromJson(JsonNode node) {
            String type = node.path("type").asText("");
            double confidence = node.path("confidence").asDouble(0.0);
            Double probability = node.hasNonNull("probability") ? node.path("probability").asDouble() : null;
            String choice = node.hasNonNull("choice") ? node.path("choice").asText() : null;
            Double score = node.hasNonNull("score") ? node.path("score").asDouble() : null;
            Map<String, Double> probs = new LinkedHashMap<>();
            JsonNode probsNode = node.get("probabilities");
            if (probsNode != null && probsNode.isObject()) {
                probsNode.fields().forEachRemaining(e -> probs.put(e.getKey(), e.getValue().asDouble()));
            }
            return new DecisionAnswer(type, probability, choice, score, Collections.unmodifiableMap(probs), confidence);
        }

        public String type() { return type; }
        public Double probability() { return probability; }
        public String choice() { return choice; }
        public Double score() { return score; }
        public Map<String, Double> probabilities() { return probabilities; }
        public double confidence() { return confidence; }
    }

    /** Token usage for a {@code POST /v1/decisions} response. */
    public static final class DecisionUsage {
        private final long inputTokens;
        private final long outputTokens;
        private final long totalTokens;
        private final long cachedInputTokens;

        private DecisionUsage(long inputTokens, long outputTokens, long totalTokens, long cachedInputTokens) {
            this.inputTokens = inputTokens;
            this.outputTokens = outputTokens;
            this.totalTokens = totalTokens;
            this.cachedInputTokens = cachedInputTokens;
        }

        public static DecisionUsage fromJson(JsonNode node) {
            return new DecisionUsage(
                    node.path("input_tokens").asLong(0L),
                    node.path("output_tokens").asLong(0L),
                    node.path("total_tokens").asLong(0L),
                    node.path("cached_input_tokens").asLong(0L));
        }

        public long inputTokens() { return inputTokens; }
        public long outputTokens() { return outputTokens; }
        public long totalTokens() { return totalTokens; }
        public long cachedInputTokens() { return cachedInputTokens; }
    }

    /** Canonical response envelope from {@code POST /v1/decisions}. */
    public static final class DecisionResponse {
        private final String id;
        private final String object;
        private final String model;
        private final Map<String, DecisionAnswer> answers;
        private final DecisionUsage usage;
        private final NRouterResponseMeta meta;

        private DecisionResponse(
                String id,
                String object,
                String model,
                Map<String, DecisionAnswer> answers,
                DecisionUsage usage,
                NRouterResponseMeta meta) {
            this.id = id;
            this.object = object;
            this.model = model;
            this.answers = answers;
            this.usage = usage;
            this.meta = meta;
        }

        public static DecisionResponse fromHttpResponse(NRouterHttpResponse response) {
            JsonNode root = response.body();
            Map<String, DecisionAnswer> answers = new LinkedHashMap<>();
            JsonNode answersNode = root.get("answers");
            if (answersNode != null && answersNode.isObject()) {
                answersNode.fields().forEachRemaining(e -> answers.put(e.getKey(), DecisionAnswer.fromJson(e.getValue())));
            }
            return new DecisionResponse(
                    root.path("id").asText(""),
                    root.path("object").asText("decision"),
                    root.path("model").asText(""),
                    Collections.unmodifiableMap(answers),
                    DecisionUsage.fromJson(root.path("usage")),
                    response.meta());
        }

        public String id() { return id; }
        public String object() { return object; }
        public String model() { return model; }
        public Map<String, DecisionAnswer> answers() { return answers; }
        public DecisionUsage usage() { return usage; }
        public NRouterResponseMeta meta() { return meta; }
    }
}
