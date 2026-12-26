//! nRouter request option helpers.

use serde_json::{Map, Value};

use crate::NRouterError;

pub const PROMPT_TEMPLATE_ID_FIELD: &str = "nrouter_prompt_template_id";
pub const PROMPT_VERSION_ID_FIELD: &str = "nrouter_prompt_version_id";
pub const PROMPT_VARIABLES_FIELD: &str = "nrouter_prompt_variables";
pub const WEB_SEARCH_FIELD: &str = "nrouter_web_search";
pub const CACHE_FIELD: &str = "nrouter_cache";
pub const FALLBACKS_FIELD: &str = "nrouter_fallbacks";
pub const GUARDRAILS_FIELD: &str = "nrouter_guardrails";
pub const OPTIMIZE_FIELD: &str = "nrouter_optimize";
pub const COST_BAND_FIELD: &str = "nrouter_cost_band";
pub const HOST_FIELD: &str = "nrouter_host";
pub const TAGS_FIELD: &str = "nrouter_tags";
pub const EXTRA_BODY_FIELDS: [&str; 11] = [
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
];

pub const MAX_FALLBACKS: usize = 4;
pub const MAX_GUARDRAILS: usize = 8;
pub const MAX_TAGS: usize = 16;
pub const MAX_TAG_KEY_BYTES: usize = 64;
pub const MAX_TAG_VALUE_BYTES: usize = 256;
/// Wire header name for per-request trace detail cap (`off` | `stages` | `verbose`).
pub const TRACE_HEADER: &str = "x-nr-trace";
/// Wire header name for per-request stage-level trace emission cap (`off` | `stages` | `verbose`).
pub const TRACE_STAGES_HEADER: &str = "x-nr-trace-stages";
/// Canonical per-request trace detail cap tokens for `x-nr-trace` and `x-nr-trace-stages`.
pub const TRACE_LEVEL_VALUES: [&str; 3] = ["off", "stages", "verbose"];
pub const OPTIMIZE_VALUES: [&str; 3] = ["quality", "balanced", "cost"];

/// Canonical per-request trace detail cap for `x-nr-trace` and `x-nr-trace-stages`.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum TraceLevel {
    Off,
    Stages,
    Verbose,
}

impl TraceLevel {
    pub const ALL: [Self; 3] = [Self::Off, Self::Stages, Self::Verbose];

    pub const fn as_str(&self) -> &'static str {
        match self {
            Self::Off => "off",
            Self::Stages => "stages",
            Self::Verbose => "verbose",
        }
    }
}

impl std::fmt::Display for TraceLevel {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(self.as_str())
    }
}

impl From<TraceLevel> for String {
    fn from(level: TraceLevel) -> Self {
        level.as_str().to_string()
    }
}

/// Validate a per-request trace detail cap value for `x-nr-trace` or `x-nr-trace-stages`.
pub fn validate_trace_value(value: &str, option_name: &str) -> Result<String, NRouterError> {
    if value.contains('\r') || value.contains('\n') {
        return Err(NRouterError::Configuration(format!(
            "{option_name} must not contain CRLF characters"
        )));
    }
    let trimmed = value.trim();
    match trimmed {
        "off" | "stages" | "verbose" | "0" | "1" | "true" | "false" => Ok(trimmed.to_string()),
        _ => Err(NRouterError::Configuration(format!(
            "{option_name} must be one of \"off\", \"stages\", or \"verbose\" (aliases: \"0\", \"1\", \"true\", \"false\"); got {trimmed:?}"
        ))),
    }
}
pub const COST_BAND_VALUES: &[&str] = &["low", "mid", "high"];
/// Example canonical upstream host keys accepted by `nrouter_host` and `x-nr-host`.
/// The host set is open — `validate_host` checks shape (`^[a-z0-9][a-z0-9_-]*$`)
/// and the gateway decides whether a host is known and serves the model.
pub const HOST_VALUES: [&str; 14] = [
    "openai",
    "anthropic",
    "azure",
    "vertex",
    "bedrock",
    "google",
    "deepinfra",
    "meta",
    "alibaba",
    "deepseek",
    "mistral",
    "groq",
    "together",
    "typesafe",
];

const TENANCY_KEYS: [&str; 5] = ["organizationid", "orgid", "teamid", "userid", "nrouterorg"];

#[derive(Debug, Clone, Default)]
pub struct FeatureOptions {
    pub prompt_template_id: Option<String>,
    /// Pin a specific prompt version UUID for `prompt_template_id`. Requires `prompt_template_id`.
    pub prompt_version_id: Option<String>,
    pub prompt_variables: Option<Map<String, Value>>,
    /// Enable or disable built-in web search grounding (`nrouter_web_search`).
    pub web_search: Option<bool>,
    pub fallbacks: Vec<String>,
    pub guardrails: Vec<String>,
    pub guardrail_ids: Vec<String>,
    pub cache: Option<bool>,
    /// Strategy for a request on `nrouter/auto` only: `"balanced"` (the
    /// organization default across all price bands with no ceiling),
    /// `"quality"` (zero cost weight across all price bands), or `"cost"`
    /// (restricted to the `cost_band` ceiling). All three score every eligible
    /// model with one formula; a model is always selected. Pairing it with any
    /// other model is refused by the gateway with 400 `invalid_request`.
    pub optimize: Option<String>,
    /// Cost-band ceiling for cost-mode `nrouter/auto` only: `"low"`, `"mid"`
    /// (default), or `"high"`. Refused by the gateway with 400
    /// `invalid_request` on Direct models or under `"quality"` or `"balanced"`,
    /// and 400 `cost_band_unsatisfiable` when zero eligible models fit the
    /// ceiling.
    pub cost_band: Option<String>,
    /// Pin the upstream host offering for this request (`"openai"`,
    /// `"anthropic"`, `"azure"`, `"bedrock"`, `"vertex"`, `"alibaba"`,
    /// `"deepinfra"`, `"meta"`, `"typesafe"`, `"deepseek"`, `"mistral"`,
    /// `"groq"`, or `"together"`).
    pub host: Option<String>,
    /// Custom spend tags sent as `nrouter_tags` (up to 16 pairs, key <= 64 UTF-8
    /// bytes, value <= 256 UTF-8 bytes). Empty map is omitted.
    pub tags: Option<std::collections::BTreeMap<String, String>>,
}

fn is_valid_host_key(host: &str) -> bool {
    let bytes = host.as_bytes();
    let Some(&first) = bytes.first() else {
        return false;
    };
    if !(first.is_ascii_lowercase() || first.is_ascii_digit()) {
        return false;
    }
    bytes[1..]
        .iter()
        .all(|&b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'_' || b == b'-')
}

pub fn validate_host(host: &str) -> Result<&str, NRouterError> {
    if host.contains('\r') || host.contains('\n') || !is_valid_host_key(host) {
        return Err(NRouterError::Configuration(
            "host must be a lowercase host key matching ^[a-z0-9][a-z0-9_-]*$ (e.g. \
             \"openai\", \"anthropic\", \"azure\", \"vertex\", \"bedrock\", \"google\", \
             \"deepinfra\"); it maps onto the gateway field nrouter_host and header x-nr-host."
                .into(),
        ));
    }
    Ok(host)
}

fn normalize_names(
    values: &[String],
    argument: &str,
    ceiling: usize,
) -> Result<Vec<Value>, NRouterError> {
    let mut out = Vec::with_capacity(values.len());
    for entry in values {
        let trimmed = entry.trim();
        if trimmed.is_empty() {
            return Err(NRouterError::Configuration(format!(
                "{argument} contains an empty entry. Every entry must be a non-empty name."
            )));
        }
        out.push(Value::String(trimmed.to_string()));
    }
    if out.len() > ceiling {
        return Err(NRouterError::Configuration(format!(
            "{argument} carries {} entries; the gateway accepts at most {ceiling}.",
            out.len()
        )));
    }
    Ok(out)
}

pub fn build_extra_body(opts: &FeatureOptions) -> Result<Map<String, Value>, NRouterError> {
    if !opts.guardrail_ids.is_empty() {
        return Err(NRouterError::Configuration(
            "guardrail_ids is not supported: use FeatureOptions.guardrails (or .guardrails(...), \
             mapping to nrouter_guardrails) to pass up to 8 organization-owned guardrail IDs or \
             names in addition to assigned guardrails."
                .into(),
        ));
    }

    let mut out = Map::new();
    let has_template_id = opts
        .prompt_template_id
        .as_deref()
        .is_some_and(|s| !s.trim().is_empty());
    if let Some(template_id) = opts.prompt_template_id.as_deref() {
        if !template_id.trim().is_empty() {
            out.insert(
                PROMPT_TEMPLATE_ID_FIELD.into(),
                Value::String(template_id.into()),
            );
        }
    }
    if let Some(version_id) = opts.prompt_version_id.as_deref() {
        let trimmed = version_id.trim();
        if !trimmed.is_empty() {
            if !has_template_id {
                return Err(NRouterError::Configuration(
                    "prompt_version_id requires prompt_template_id; the gateway refuses \
                     nrouter_prompt_version_id without nrouter_prompt_template_id."
                        .into(),
                ));
            }
            out.insert(
                PROMPT_VERSION_ID_FIELD.into(),
                Value::String(trimmed.into()),
            );
        }
    }
    if let Some(vars) = &opts.prompt_variables {
        if !vars.is_empty() {
            out.insert(PROMPT_VARIABLES_FIELD.into(), Value::Object(vars.clone()));
        }
    }
    if let Some(web_search) = opts.web_search {
        out.insert(WEB_SEARCH_FIELD.into(), Value::Bool(web_search));
    }
    if opts.cache == Some(false) {
        out.insert(CACHE_FIELD.into(), Value::Bool(false));
    }
    if !opts.fallbacks.is_empty() {
        out.insert(
            FALLBACKS_FIELD.into(),
            Value::Array(normalize_names(
                &opts.fallbacks,
                "fallbacks",
                MAX_FALLBACKS,
            )?),
        );
    }
    if let Some(optimize) = opts.optimize.as_deref() {
        if !OPTIMIZE_VALUES.contains(&optimize) {
            return Err(NRouterError::Configuration(
                "optimize must be \"quality\", \"balanced\", or \"cost\"; it maps onto the gateway field \
                 nrouter_optimize and applies to the model nrouter/auto only."
                    .into(),
            ));
        }
        out.insert(OPTIMIZE_FIELD.into(), Value::String(optimize.into()));
    }
    if let Some(cost_band) = opts.cost_band.as_deref() {
        if !COST_BAND_VALUES.contains(&cost_band) {
            return Err(NRouterError::Configuration(
                "cost_band must be \"low\", \"mid\", or \"high\"; it maps onto the gateway field \
                 nrouter_cost_band and applies to cost-mode nrouter/auto requests only."
                    .into(),
            ));
        }
        out.insert(COST_BAND_FIELD.into(), Value::String(cost_band.into()));
    }
    if !opts.guardrails.is_empty() {
        out.insert(
            GUARDRAILS_FIELD.into(),
            Value::Array(normalize_names(
                &opts.guardrails,
                "guardrails",
                MAX_GUARDRAILS,
            )?),
        );
    }
    if let Some(host) = opts.host.as_deref() {
        validate_host(host)?;
        out.insert(HOST_FIELD.into(), Value::String(host.into()));
    }
    if let Some(tags) = &opts.tags {
        if !tags.is_empty() {
            if tags.len() > MAX_TAGS {
                return Err(NRouterError::Configuration(format!(
                    "tags carries {} entries; the gateway accepts at most {MAX_TAGS} tag pairs for nrouter_tags.",
                    tags.len()
                )));
            }
            let mut tag_map = Map::with_capacity(tags.len());
            for (raw_key, val) in tags {
                let key = raw_key.trim();
                if key.is_empty() {
                    return Err(NRouterError::Configuration(
                        "tags contains an empty key; every key must be non-empty for nrouter_tags."
                            .into(),
                    ));
                }
                if key.contains('\r')
                    || key.contains('\n')
                    || val.contains('\r')
                    || val.contains('\n')
                {
                    return Err(NRouterError::Configuration(
                        "tags must not contain carriage return or line feed characters.".into(),
                    ));
                }
                if key.len() > MAX_TAG_KEY_BYTES {
                    return Err(NRouterError::Configuration(format!(
                        "tags key \"{key}\" exceeds the {MAX_TAG_KEY_BYTES}-byte limit for nrouter_tags."
                    )));
                }
                if val.len() > MAX_TAG_VALUE_BYTES {
                    return Err(NRouterError::Configuration(format!(
                        "tags[\"{key}\"] value exceeds the {MAX_TAG_VALUE_BYTES}-byte limit for nrouter_tags."
                    )));
                }
                tag_map.insert(key.to_string(), Value::String(val.clone()));
            }
            out.insert(TAGS_FIELD.into(), Value::Object(tag_map));
        }
    }
    Ok(out)
}

pub fn vet_extra(extra: &Map<String, Value>) -> Result<(), NRouterError> {
    for key in extra.keys() {
        if TENANCY_KEYS.contains(&normalize_key(key).as_str()) {
            return Err(NRouterError::Configuration(format!(
                "extra must not carry the tenancy field \"{key}\". The gateway resolves \
                 organization, team, and user from the authenticated API key alone."
            )));
        }
        if key == "__proto__" {
            return Err(NRouterError::Configuration(
                "extra must not carry a \"__proto__\" key.".into(),
            ));
        }
    }
    Ok(())
}

fn normalize_key(key: &str) -> String {
    key.to_ascii_lowercase().replace('_', "")
}
