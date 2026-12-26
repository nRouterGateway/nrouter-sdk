package nrouter

import (
	"regexp"
	"strings"
)

// ExtraBodyFields are the fields the gateway reads from request bodies.
//
// The set is CLOSED — spec/nrouter-sdk-spec.json `extra_body_fields` is the
// whole of it, and the gateway forwards everything else to the provider
// verbatim. A field this SDK invents is not an error a caller ever sees; it is
// a dead option that looks live.
var ExtraBodyFields = []string{
	"nrouter_prompt_template_id",
	"nrouter_prompt_version_id",
	"nrouter_prompt_variables",
	"nrouter_web_search",
	"nrouter_cache",
	"nrouter_fallbacks",
	"nrouter_optimize",
	"nrouter_cost_band",
	"nrouter_guardrails",
	"nrouter_host",
	"nrouter_tags",
}

// Published ceilings, from the spec's extra_body_fields entries.
//
// Enforced here rather than left to the gateway: the gateway refuses an
// over-long list with a 400 the caller pays a round trip for, and that refusal
// names the wire field rather than the Go field they set.
const (
	MaxFallbacks     = 4
	MaxGuardrails    = 8
	MaxTags          = 16
	MaxTagKeyBytes   = 64
	MaxTagValueBytes = 256

	// OptimizeQuality, OptimizeBalanced, and OptimizeCost are the selection
	// strategies accepted by FeatureOptions.Optimize on nrouter/auto requests.
	OptimizeQuality  = "quality"
	OptimizeBalanced = "balanced"
	OptimizeCost     = "cost"

	// Example canonical upstream host keys accepted by FeatureOptions.Host
	// (nrouter_host) and WithHost (x-nr-host). The host set is open — FormatHost
	// validates shape (^[a-z0-9][a-z0-9_-]*$) and the gateway decides whether a
	// host is known and serves the requested model.
	HostOpenAI    = "openai"
	HostAnthropic = "anthropic"
	HostAzure     = "azure"
	HostBedrock   = "bedrock"
	HostVertex    = "vertex"
	HostGoogle    = "google"
	HostAlibaba   = "alibaba"
	HostDeepInfra = "deepinfra"
	HostMeta      = "meta"
	HostTypeSafe  = "typesafe"
	HostDeepSeek  = "deepseek"
	HostMistral   = "mistral"
	HostGroq      = "groq"
	HostTogether  = "together"
)

// ValidHosts lists the 14 canonical upstream host key examples in spec order.
// Hosts are an open set; FormatHost accepts any valid lowercase host key.
var ValidHosts = []string{
	HostOpenAI,
	HostAnthropic,
	HostAzure,
	HostVertex,
	HostBedrock,
	HostGoogle,
	HostDeepInfra,
	HostMeta,
	HostAlibaba,
	HostDeepSeek,
	HostMistral,
	HostGroq,
	HostTogether,
	HostTypeSafe,
}

var hostKeyRe = regexp.MustCompile(`^[a-z0-9][a-z0-9_-]*$`)

var forbiddenTenancyKeys = map[string]struct{}{
	"organizationid": {},
	"orgid":          {},
	"teamid":         {},
	"userid":         {},
	"nrouterorg":     {},
}

// FeatureOptions holds caller-supplied nRouter-specific feature toggles.
//
// GuardrailIDs used to live here as a REFUSAL, and that was correct while it
// lasted: measured 2026-08-28, no gateway read any per-request guardrail field,
// so sending one bought the caller an opaque provider rejection. The gateway
// added real per-request overrides on 2026-09-17, so the refusal now inverts
// its own reason and is gone. They are NOT renames of it:
//
//   - Fallbacks REPLACES the organization's fallback policy for this one call;
//     it is not merged with it, and the primary stays whatever `model` names.
//   - Guardrails is ADD-ONLY. It adds to what the key, team and organization
//     already assign and to the platform moderation floor, and can never
//     remove, relax or replace any of them.
type FeatureOptions struct {
	PromptTemplateID string
	// PromptVersionID pins a specific prompt version UUID for PromptTemplateID.
	// Requires PromptTemplateID; setting it without PromptTemplateID is refused locally.
	PromptVersionID string
	PromptVariables map[string]any
	// WebSearch enables or disables built-in web search grounding (nrouter_web_search).
	WebSearch *bool
	// Fallbacks is up to MaxFallbacks model names tried in order when the
	// primary cannot be served.
	Fallbacks []string
	// Guardrails is up to MaxGuardrails guardrail ids or names owned by this
	// organization.
	Guardrails []string
	// Optimize is the strategy for a request on nrouter/auto only: "balanced"
	// (the organization default across all price bands with no ceiling),
	// "quality" (zero cost weight across all price bands), or "cost"
	// (restricted to the CostBand ceiling). All three score every eligible
	// model with one formula; a model is always selected. Empty omits it.
	// Pairing it with any other model is refused by the gateway with 400
	// invalid_request.
	Optimize string
	// CostBand is the cost-band ceiling for cost-mode nrouter/auto only:
	// "low" (< $1 / 1M blended), "mid" (< $7 / 1M blended, default), or
	// "high" (all bands including $7+ / 1M blended). Empty omits it. Sending
	// it on a Direct model or under "quality" or "balanced" is refused by the
	// gateway with 400 invalid_request.
	CostBand string
	// Host pins the upstream host offering for this request ("openai",
	// "anthropic", "azure", "bedrock", "vertex", "alibaba", "deepinfra",
	// "meta", "typesafe", "deepseek", "mistral", "groq", or "together").
	// Empty omits it.
	Host  string
	Cache *bool
	// Tags is a custom spend-tag map sent as nrouter_tags (up to 16 pairs,
	// key <= 64 UTF-8 bytes, value <= 256 UTF-8 bytes). Empty map is omitted.
	Tags map[string]string
}

// FormatHost validates the shape of a lowercase upstream host key for
// nrouter_host / x-nr-host (`^[a-z0-9][a-z0-9_-]*$`, no CRLF). The host set is
// open so future hosts do not require an SDK release; the gateway refuses
// unknown hosts with 400 invalid_request.
func FormatHost(host string) (string, error) {
	if strings.ContainsAny(host, "\r\n") {
		return "", configErr("Host must not contain CRLF characters")
	}
	if !hostKeyRe.MatchString(host) {
		return "", configErr(`Host must be a lowercase host key matching ^[a-z0-9][a-z0-9_-]*$ (e.g. "openai", "anthropic", "azure", "vertex", "bedrock", "google", "deepinfra"); it maps onto the gateway field nrouter_host and header x-nr-host`)
	}
	return host, nil
}

// BuildExtraBody produces the nRouter extra body map.
//
// A nil or empty override slice is OMITTED rather than sent as an empty array:
// on this wire omission and emptiness mean different things, and a zero-valued
// slice is a caller asking for nothing, not a caller asking for an empty list.
func BuildExtraBody(opts FeatureOptions) (map[string]any, error) {
	extra := make(map[string]any)
	trimmedTemplateID := strings.TrimSpace(opts.PromptTemplateID)
	if trimmedTemplateID != "" {
		extra["nrouter_prompt_template_id"] = trimmedTemplateID
	}
	if trimmedVersionID := strings.TrimSpace(opts.PromptVersionID); trimmedVersionID != "" {
		if trimmedTemplateID == "" {
			return nil, configErr("PromptVersionID requires PromptTemplateID; the gateway refuses nrouter_prompt_version_id without nrouter_prompt_template_id")
		}
		extra["nrouter_prompt_version_id"] = trimmedVersionID
	}
	if len(opts.PromptVariables) > 0 {
		extra["nrouter_prompt_variables"] = opts.PromptVariables
	}
	if opts.WebSearch != nil {
		extra["nrouter_web_search"] = *opts.WebSearch
	}
	if opts.Cache != nil && !*opts.Cache {
		extra["nrouter_cache"] = false
	}
	if len(opts.Fallbacks) > 0 {
		names, err := overrideNames(opts.Fallbacks, "Fallbacks", MaxFallbacks)
		if err != nil {
			return nil, err
		}
		extra["nrouter_fallbacks"] = names
	}
	if opts.Optimize != "" {
		if opts.Optimize != OptimizeQuality && opts.Optimize != OptimizeBalanced && opts.Optimize != OptimizeCost {
			return nil, configErr(`Optimize must be "quality", "balanced", or "cost"; it maps onto the gateway field nrouter_optimize and applies to the model nrouter/auto only`)
		}
		extra["nrouter_optimize"] = opts.Optimize
	}
	if opts.CostBand != "" {
		if opts.CostBand != "low" && opts.CostBand != "mid" && opts.CostBand != "high" {
			return nil, configErr(`CostBand must be "low", "mid", or "high"; it maps onto the gateway field nrouter_cost_band and applies to cost-mode nrouter/auto requests only`)
		}
		extra["nrouter_cost_band"] = opts.CostBand
	}
	if len(opts.Guardrails) > 0 {
		names, err := overrideNames(opts.Guardrails, "Guardrails", MaxGuardrails)
		if err != nil {
			return nil, err
		}
		extra["nrouter_guardrails"] = names
	}
	if opts.Host != "" {
		h, err := FormatHost(opts.Host)
		if err != nil {
			return nil, err
		}
		extra["nrouter_host"] = h
	}
	if len(opts.Tags) > 0 {
		tags, err := normalizeBodyTags(opts.Tags)
		if err != nil {
			return nil, err
		}
		extra["nrouter_tags"] = tags
	}
	return extra, nil
}

func normalizeBodyTags(tags map[string]string) (map[string]string, error) {
	if len(tags) > MaxTags {
		return nil, configErr("Tags carries %d entries; the gateway accepts at most %d tag pairs for nrouter_tags", len(tags), MaxTags)
	}
	out := make(map[string]string, len(tags))
	for rawKey, val := range tags {
		key := strings.TrimSpace(rawKey)
		if key == "" {
			return nil, configErr("Tags contains an empty key; every key must be non-empty for nrouter_tags")
		}
		if strings.ContainsAny(key, "\r\n") || strings.ContainsAny(val, "\r\n") {
			return nil, configErr("Tags must not contain CRLF characters")
		}
		if len(key) > MaxTagKeyBytes {
			return nil, configErr("Tags key %q exceeds %d bytes for nrouter_tags", key, MaxTagKeyBytes)
		}
		if len(val) > MaxTagValueBytes {
			return nil, configErr("Tags[%q] value exceeds %d bytes for nrouter_tags", key, MaxTagValueBytes)
		}
		out[key] = val
	}
	return out, nil
}

// overrideNames normalizes one override list, or refuses it.
//
// An empty entry is REFUSED rather than trimmed away. Dropping one leaves the
// caller with a shorter list than they wrote and nothing saying so: for
// guardrails that is a safety control the request was never inspected by, and
// for fallbacks it is a chain shorter than the one they reasoned about.
func overrideNames(value []string, field string, ceiling int) ([]string, error) {
	out := make([]string, 0, len(value))
	for _, entry := range value {
		trimmed := strings.TrimSpace(entry)
		if trimmed == "" {
			return nil, configErr("%s contains an empty entry; every entry must be a non-empty name", field)
		}
		out = append(out, trimmed)
	}
	if len(out) > ceiling {
		return nil, configErr("%s carries %d entries; the gateway accepts at most %d, and sends a 400 for the whole request before any provider call", field, len(out), ceiling)
	}
	return out, nil
}

// VetExtra verifies that caller-supplied extra keys do not contain forbidden tenancy keys or __proto__.
func VetExtra(extra map[string]any) error {
	for k := range extra {
		norm := strings.ToLower(strings.ReplaceAll(strings.ReplaceAll(k, "_", ""), "-", ""))
		if _, ok := forbiddenTenancyKeys[norm]; ok {
			return configErr("extra must not carry the tenancy field %q. The gateway resolves organization, team, and user from the authenticated API key alone.", k)
		}
		if k == "__proto__" {
			return configErr("extra must not carry a \"__proto__\" key")
		}
	}
	return nil
}
