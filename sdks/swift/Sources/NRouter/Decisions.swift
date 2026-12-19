import Foundation

public enum NRouterDecisions {
    public static let maxQuestions = 1000
    public static let maxQuestionKeyLength = 128
    public static let minCriteriaItems = 2
    public static let maxCriteriaItems = 255
}

/// Closed-set question definition for `POST /v1/decisions`.
public enum DecisionQuestion: Sendable, Equatable {
    case noul(instructions: String, criteria: [String: String]? = nil)
    case choice(instructions: String, criteria: [String: String?])
    case rubric(instructions: String, criteria: [String])

    public var instructions: String {
        switch self {
        case let .noul(instructions, _),
             let .choice(instructions, _),
             let .rubric(instructions, _):
            return instructions
        }
    }

    public func toWireObject() -> [String: Any] {
        switch self {
        case let .noul(instructions, criteria):
            var out: [String: Any] = [
                "type": "noul",
                "instructions": instructions,
            ]
            if let criteria {
                out["criteria"] = criteria
            }
            return out
        case let .choice(instructions, criteria):
            var critObj: [String: Any] = [:]
            for (k, v) in criteria {
                critObj[k] = v ?? NSNull()
            }
            return [
                "type": "choice",
                "instructions": instructions,
                "criteria": critObj,
            ]
        case let .rubric(instructions, criteria):
            return [
                "type": "rubric",
                "instructions": instructions,
                "criteria": criteria,
            ]
        }
    }
}

/// Typed request payload for `POST /v1/decisions`.
public struct DecisionRequest {
    public var model: String
    public var input: Any?
    public var state: Any?
    public var questions: [String: DecisionQuestion]
    public var user: String?
    public var metadata: [String: Any]?
    public var nrouterHost: String?
    public var nrouterGuardrails: [String]?

    public init(
        model: String,
        input: Any? = nil,
        state: Any? = nil,
        questions: [String: DecisionQuestion],
        user: String? = nil,
        metadata: [String: Any]? = nil,
        nrouterHost: String? = nil,
        nrouterGuardrails: [String]? = nil
    ) {
        self.model = model
        self.input = input
        self.state = state
        self.questions = questions
        self.user = user
        self.metadata = metadata
        self.nrouterHost = nrouterHost
        self.nrouterGuardrails = nrouterGuardrails
    }

    /// Validate request fields pre-egress before sending any HTTP call.
    public func validate() throws {
        if model.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            throw NRouterError.configuration("decisions request requires a non-empty model")
        }
        let hasInput = input != nil
        let hasState = state != nil
        if hasInput == hasState {
            throw NRouterError.configuration(
                "decisions request requires exactly one of input or state (mutually exclusive)"
            )
        }
        if questions.isEmpty || questions.count > NRouterDecisions.maxQuestions {
            throw NRouterError.configuration(
                "decisions request questions must contain 1...\(NRouterDecisions.maxQuestions) entries"
            )
        }
        for (key, q) in questions {
            if key.isEmpty || key.count > NRouterDecisions.maxQuestionKeyLength {
                throw NRouterError.configuration(
                    "decision question key '\(key)' must be 1...\(NRouterDecisions.maxQuestionKeyLength) characters"
                )
            }
            if q.instructions.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                throw NRouterError.configuration(
                    "decision question '\(key)' requires non-empty instructions"
                )
            }
            switch q {
            case let .noul(_, criteria):
                if let criteria, criteria.count > 2 {
                    throw NRouterError.configuration(
                        "decision question '\(key)' (noul) criteria may have at most 2 keys"
                    )
                }
            case let .choice(_, criteria):
                if criteria.count < NRouterDecisions.minCriteriaItems
                    || criteria.count > NRouterDecisions.maxCriteriaItems {
                    throw NRouterError.configuration(
                        "decision question '\(key)' (choice) must define \(NRouterDecisions.minCriteriaItems)...\(NRouterDecisions.maxCriteriaItems) options"
                    )
                }
            case let .rubric(_, criteria):
                if criteria.count < NRouterDecisions.minCriteriaItems
                    || criteria.count > NRouterDecisions.maxCriteriaItems {
                    throw NRouterError.configuration(
                        "decision question '\(key)' (rubric) must define \(NRouterDecisions.minCriteriaItems)...\(NRouterDecisions.maxCriteriaItems) levels"
                    )
                }
                if criteria.contains(where: { $0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }) {
                    throw NRouterError.configuration(
                        "decision question '\(key)' (rubric) criteria entries must be non-empty"
                    )
                }
            }
        }
    }

    public func toWireBody() throws -> [String: Any] {
        try validate()
        var body: [String: Any] = ["model": model]
        if let input { body["input"] = input }
        if let state { body["state"] = state }
        var qObj: [String: Any] = [:]
        for (k, q) in questions {
            qObj[k] = q.toWireObject()
        }
        body["questions"] = qObj
        if let user { body["user"] = user }
        if let metadata { body["metadata"] = metadata }
        if let nrouterHost { body["nrouter_host"] = nrouterHost }
        if let nrouterGuardrails { body["nrouter_guardrails"] = nrouterGuardrails }
        return body
    }
}

/// One keyed answer in `DecisionResponse`.
public enum DecisionAnswer: Sendable, Equatable {
    case noul(probability: Double, confidence: Double)
    case choice(choice: String, probabilities: [String: Double], confidence: Double)
    case rubric(score: Double, probabilities: [String: Double], confidence: Double)

    static func parseProbs(_ obj: [String: Any]) -> [String: Double] {
        guard let raw = obj["probabilities"] as? [String: Any] else { return [:] }
        var out: [String: Double] = [:]
        for (k, v) in raw {
            if let d = (v as? NSNumber)?.doubleValue {
                out[k] = d
            }
        }
        return out
    }

    static func fromDictionary(_ obj: [String: Any]) throws -> DecisionAnswer {
        let confidence = (obj["confidence"] as? NSNumber)?.doubleValue ?? 0.0
        let type = obj["type"] as? String ?? ""
        switch type {
        case "noul":
            let prob = (obj["probability"] as? NSNumber)?.doubleValue ?? 0.0
            return .noul(probability: prob, confidence: confidence)
        case "choice":
            let choice = obj["choice"] as? String ?? ""
            return .choice(choice: choice, probabilities: parseProbs(obj), confidence: confidence)
        case "rubric":
            let score = (obj["score"] as? NSNumber)?.doubleValue ?? 0.0
            return .rubric(score: score, probabilities: parseProbs(obj), confidence: confidence)
        default:
            throw NRouterError.transport("Unknown decision answer type '\(type)'")
        }
    }
}

public struct DecisionUsage: Sendable, Equatable {
    public let inputTokens: Int
    public let outputTokens: Int
    public let totalTokens: Int
    public let cachedInputTokens: Int

    public init(inputTokens: Int, outputTokens: Int, totalTokens: Int, cachedInputTokens: Int = 0) {
        self.inputTokens = inputTokens
        self.outputTokens = outputTokens
        self.totalTokens = totalTokens
        self.cachedInputTokens = cachedInputTokens
    }
}

public struct DecisionResponse: Sendable {
    public let id: String
    public let object: String
    public let model: String
    public let answers: [String: DecisionAnswer]
    public let usage: DecisionUsage
    public let meta: NRouterResponseMeta

    public static func fromResponse(_ response: NRouter.Response) throws -> DecisionResponse {
        let root = response.body
        var answers: [String: DecisionAnswer] = [:]
        if let rawAnswers = root["answers"] as? [String: Any] {
            for (k, v) in rawAnswers {
                if let item = v as? [String: Any] {
                    answers[k] = try DecisionAnswer.fromDictionary(item)
                }
            }
        }
        let u = root["usage"] as? [String: Any]
        let usage = DecisionUsage(
            inputTokens: (u?["input_tokens"] as? NSNumber)?.intValue ?? 0,
            outputTokens: (u?["output_tokens"] as? NSNumber)?.intValue ?? 0,
            totalTokens: (u?["total_tokens"] as? NSNumber)?.intValue ?? 0,
            cachedInputTokens: (u?["cached_input_tokens"] as? NSNumber)?.intValue ?? 0
        )
        return DecisionResponse(
            id: root["id"] as? String ?? "",
            object: root["object"] as? String ?? "decision",
            model: root["model"] as? String ?? "",
            answers: answers,
            usage: usage,
            meta: response.meta
        )
    }
}
