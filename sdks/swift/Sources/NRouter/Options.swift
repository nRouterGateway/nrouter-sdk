import Foundation

public let webSearchField = "nrouter_web_search"
public let cacheField = "nrouter_cache"
public let fallbacksField = "nrouter_fallbacks"
public let optimizeField = "nrouter_optimize"
public let costBandField = "nrouter_cost_band"
public let guardrailsField = "nrouter_guardrails"
public let hostField = "nrouter_host"
public let tagsField = "nrouter_tags"

public let extraBodyFields: [String] = [
    promptTemplateIDField,
    promptVersionIDField,
    promptVariablesField,
    webSearchField,
    cacheField,
    fallbacksField,
    optimizeField,
    costBandField,
    guardrailsField,
    hostField,
    tagsField,
]

public let maxFallbacks = 4
public let maxGuardrails = 8
public let maxTags = 16
public let maxTagKeyBytes = 64
public let maxTagValueBytes = 256
public let optimizeValues: [String] = ["quality", "balanced", "cost"]
public let costBandValues: [String] = ["low", "mid", "high"]

private let tenancyKeys: Set<String> = [
    "organizationid",
    "orgid",
    "teamid",
    "userid",
    "nrouterorg",
]

/// Typed per-request options mapping onto the closed set of gateway `extra_body_fields`.
public struct NRouterFeatureOptions: @unchecked Sendable {
    public var promptTemplateID: String?
    public var promptVersionID: String?
    public var promptVariables: [String: Any]?
    public var webSearch: Bool?
    public var cache: Bool?
    public var fallbacks: [String]?
    public var optimize: String?
    public var costBand: String?
    public var guardrails: [String]?
    public var host: String?
    public var tags: [String: String]?

    public init(
        promptTemplateID: String? = nil,
        promptVersionID: String? = nil,
        promptVariables: [String: Any]? = nil,
        webSearch: Bool? = nil,
        cache: Bool? = nil,
        fallbacks: [String]? = nil,
        optimize: String? = nil,
        costBand: String? = nil,
        guardrails: [String]? = nil,
        host: String? = nil,
        tags: [String: String]? = nil
    ) {
        self.promptTemplateID = promptTemplateID
        self.promptVersionID = promptVersionID
        self.promptVariables = promptVariables
        self.webSearch = webSearch
        self.cache = cache
        self.fallbacks = fallbacks
        self.optimize = optimize
        self.costBand = costBand
        self.guardrails = guardrails
        self.host = host
        self.tags = tags
    }
}

private func normalizeOptionNames(
    _ entries: [String],
    field: String,
    ceiling: Int
) throws -> [String] {
    var out: [String] = []
    out.reserveCapacity(entries.count)
    for entry in entries {
        let trimmed = entry.trimmingCharacters(in: .whitespacesAndNewlines)
        if trimmed.isEmpty {
            throw NRouterError.configuration(
                "\(field) contains an empty entry; every entry must be a non-empty name."
            )
        }
        out.append(trimmed)
    }
    if out.count > ceiling {
        throw NRouterError.configuration(
            "\(field) carries \(out.count) entries; the gateway accepts at most \(ceiling)."
        )
    }
    return out
}

/// Map `NRouterFeatureOptions` onto the exact gateway `extra_body_fields`.
public func buildExtraBody(_ options: NRouterFeatureOptions) throws -> [String: Any] {
    var out: [String: Any] = [:]
    let trimmedTemplateID = options.promptTemplateID?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
    if !trimmedTemplateID.isEmpty, let rawTemplateID = options.promptTemplateID {
        out[promptTemplateIDField] = rawTemplateID
    }
    let trimmedVersionID = options.promptVersionID?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
    if !trimmedVersionID.isEmpty {
        if trimmedTemplateID.isEmpty {
            throw NRouterError.configuration(
                "promptVersionID requires promptTemplateID; the gateway refuses nrouter_prompt_version_id without nrouter_prompt_template_id."
            )
        }
        out[promptVersionIDField] = trimmedVersionID
    }
    if let vars = options.promptVariables, !vars.isEmpty {
        out[promptVariablesField] = vars
    }
    if let webSearch = options.webSearch {
        out[webSearchField] = webSearch
    }
    if options.cache == false {
        out[cacheField] = false
    }
    if let fallbacks = options.fallbacks, !fallbacks.isEmpty {
        out[fallbacksField] = try normalizeOptionNames(fallbacks, field: "fallbacks", ceiling: maxFallbacks)
    }
    if let optimize = options.optimize {
        guard optimizeValues.contains(optimize) else {
            throw NRouterError.configuration(
                "optimize must be \"quality\", \"balanced\", or \"cost\"; it maps onto the gateway field nrouter_optimize and applies to nrouter/auto only."
            )
        }
        out[optimizeField] = optimize
    }
    if let costBand = options.costBand {
        guard costBandValues.contains(costBand) else {
            throw NRouterError.configuration(
                "costBand must be \"low\", \"mid\", or \"high\"; it maps onto the gateway field nrouter_cost_band and applies to cost-mode nrouter/auto requests only."
            )
        }
        out[costBandField] = costBand
    }
    if let guardrails = options.guardrails, !guardrails.isEmpty {
        out[guardrailsField] = try normalizeOptionNames(guardrails, field: "guardrails", ceiling: maxGuardrails)
    }
    if let host = options.host {
        out[hostField] = try NRouter.formatHost(host)
    }
    if let tags = options.tags, !tags.isEmpty {
        out[tagsField] = try validateTags(tags)
    }
    return out
}

private func validateTags(_ tags: [String: String]) throws -> [String: String] {
    if tags.count > maxTags {
        throw NRouterError.configuration(
            "tags carries \(tags.count) entries; the gateway accepts at most \(maxTags) entries for nrouter_tags."
        )
    }
    for (key, value) in tags {
        if key.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            throw NRouterError.configuration("tags contains an empty key; every tag key must be non-empty.")
        }
        if key.utf8.count > maxTagKeyBytes {
            throw NRouterError.configuration("tag key \"\(key)\" exceeds \(maxTagKeyBytes) UTF-8 bytes.")
        }
        if value.utf8.count > maxTagValueBytes {
            throw NRouterError.configuration("tag value for \"\(key)\" exceeds \(maxTagValueBytes) UTF-8 bytes.")
        }
    }
    return tags
}

/// Refuse body keys that attempt to spoof tenancy or pollute prototypes.
public func vetExtra(_ extra: [String: Any]) throws {
    for key in extra.keys {
        let norm = key.lowercased().replacingOccurrences(of: "_", with: "")
        if tenancyKeys.contains(norm) {
            throw NRouterError.configuration(
                "extra must not carry the tenancy field \"\(key)\". The gateway resolves organization, team, and user from the authenticated API key alone."
            )
        }
        if key == "__proto__" {
            throw NRouterError.configuration("extra must not carry a \"__proto__\" key.")
        }
    }
}
