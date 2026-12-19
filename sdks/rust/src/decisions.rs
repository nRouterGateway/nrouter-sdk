//! Typed request and response shapes for `POST /v1/decisions`.

use serde_json::{Map, Value};
use std::collections::BTreeMap;

use crate::errors::NRouterError;

const MAX_QUESTIONS: usize = 1000;
const MAX_QUESTION_KEY_LEN: usize = 128;
const MIN_CRITERIA_ITEMS: usize = 2;
const MAX_CRITERIA_ITEMS: usize = 255;

/// A closed-set question on `POST /v1/decisions`.
#[derive(Debug, Clone, PartialEq)]
pub enum DecisionQuestion {
    Noul {
        instructions: String,
        criteria: Option<BTreeMap<String, String>>,
    },
    Choice {
        instructions: String,
        criteria: BTreeMap<String, Option<String>>,
    },
    Rubric {
        instructions: String,
        criteria: Vec<String>,
    },
}

impl DecisionQuestion {
    /// Convert this question into its canonical JSON object wire representation.
    pub fn to_value(&self) -> Value {
        let mut obj = Map::new();
        match self {
            DecisionQuestion::Noul {
                instructions,
                criteria,
            } => {
                obj.insert("type".into(), Value::String("noul".into()));
                obj.insert("instructions".into(), Value::String(instructions.clone()));
                if let Some(map) = criteria {
                    let crit: Map<String, Value> = map
                        .iter()
                        .map(|(k, v)| (k.clone(), Value::String(v.clone())))
                        .collect();
                    obj.insert("criteria".into(), Value::Object(crit));
                }
            }
            DecisionQuestion::Choice {
                instructions,
                criteria,
            } => {
                obj.insert("type".into(), Value::String("choice".into()));
                obj.insert("instructions".into(), Value::String(instructions.clone()));
                let crit: Map<String, Value> = criteria
                    .iter()
                    .map(|(k, v)| {
                        (
                            k.clone(),
                            match v {
                                Some(desc) => Value::String(desc.clone()),
                                None => Value::Null,
                            },
                        )
                    })
                    .collect();
                obj.insert("criteria".into(), Value::Object(crit));
            }
            DecisionQuestion::Rubric {
                instructions,
                criteria,
            } => {
                obj.insert("type".into(), Value::String("rubric".into()));
                obj.insert("instructions".into(), Value::String(instructions.clone()));
                obj.insert(
                    "criteria".into(),
                    Value::Array(criteria.iter().cloned().map(Value::String).collect()),
                );
            }
        }
        Value::Object(obj)
    }
}

/// Typed request payload for `POST /v1/decisions`.
#[derive(Debug, Clone, Default)]
pub struct DecisionRequest {
    pub model: String,
    pub input: Option<Value>,
    pub state: Option<Value>,
    pub questions: BTreeMap<String, DecisionQuestion>,
    pub user: Option<String>,
    pub metadata: Option<BTreeMap<String, Value>>,
    pub nrouter_host: Option<String>,
    pub nrouter_guardrails: Option<Vec<String>>,
}

impl DecisionRequest {
    /// Validate the request pre-egress before sending anything on the wire.
    pub fn validate(&self) -> Result<(), NRouterError> {
        if self.model.trim().is_empty() {
            return Err(NRouterError::Configuration(
                "decisions request requires a non-empty model".into(),
            ));
        }
        if self.input.is_some() == self.state.is_some() {
            return Err(NRouterError::Configuration(
                "decisions request requires exactly one of input or state (mutually exclusive)"
                    .into(),
            ));
        }
        if self.questions.is_empty() || self.questions.len() > MAX_QUESTIONS {
            return Err(NRouterError::Configuration(format!(
                "decisions request questions must contain 1..={MAX_QUESTIONS} entries"
            )));
        }
        for (key, q) in &self.questions {
            if key.is_empty() || key.len() > MAX_QUESTION_KEY_LEN {
                return Err(NRouterError::Configuration(format!(
                    "decision question key '{key}' must be 1..={MAX_QUESTION_KEY_LEN} characters"
                )));
            }
            match q {
                DecisionQuestion::Noul {
                    instructions,
                    criteria,
                } => {
                    if instructions.trim().is_empty() {
                        return Err(NRouterError::Configuration(format!(
                            "decision question '{key}' requires non-empty instructions"
                        )));
                    }
                    if let Some(map) = criteria {
                        if map.len() > 2 {
                            return Err(NRouterError::Configuration(format!(
                                "decision question '{key}' (noul) criteria may have at most 2 keys"
                            )));
                        }
                    }
                }
                DecisionQuestion::Choice {
                    instructions,
                    criteria,
                } => {
                    if instructions.trim().is_empty() {
                        return Err(NRouterError::Configuration(format!(
                            "decision question '{key}' requires non-empty instructions"
                        )));
                    }
                    if !(MIN_CRITERIA_ITEMS..=MAX_CRITERIA_ITEMS).contains(&criteria.len()) {
                        return Err(NRouterError::Configuration(format!(
                            "decision question '{key}' (choice) must define {MIN_CRITERIA_ITEMS}..={MAX_CRITERIA_ITEMS} options"
                        )));
                    }
                }
                DecisionQuestion::Rubric {
                    instructions,
                    criteria,
                } => {
                    if instructions.trim().is_empty() {
                        return Err(NRouterError::Configuration(format!(
                            "decision question '{key}' requires non-empty instructions"
                        )));
                    }
                    if !(MIN_CRITERIA_ITEMS..=MAX_CRITERIA_ITEMS).contains(&criteria.len()) {
                        return Err(NRouterError::Configuration(format!(
                            "decision question '{key}' (rubric) must define {MIN_CRITERIA_ITEMS}..={MAX_CRITERIA_ITEMS} levels"
                        )));
                    }
                    if criteria.iter().any(|lvl| lvl.trim().is_empty()) {
                        return Err(NRouterError::Configuration(format!(
                            "decision question '{key}' (rubric) criteria entries must be non-empty"
                        )));
                    }
                }
            }
        }
        Ok(())
    }

    /// Serialize this request to its canonical JSON wire payload after validation.
    pub fn to_value(&self) -> Result<Value, NRouterError> {
        self.validate()?;
        let mut obj = Map::new();
        obj.insert("model".into(), Value::String(self.model.clone()));
        if let Some(input) = &self.input {
            obj.insert("input".into(), input.clone());
        }
        if let Some(state) = &self.state {
            obj.insert("state".into(), state.clone());
        }
        let questions_map: Map<String, Value> = self
            .questions
            .iter()
            .map(|(k, q)| (k.clone(), q.to_value()))
            .collect();
        obj.insert("questions".into(), Value::Object(questions_map));
        if let Some(user) = &self.user {
            obj.insert("user".into(), Value::String(user.clone()));
        }
        if let Some(metadata) = &self.metadata {
            let meta: Map<String, Value> = metadata
                .iter()
                .map(|(k, v)| (k.clone(), v.clone()))
                .collect();
            obj.insert("metadata".into(), Value::Object(meta));
        }
        if let Some(host) = &self.nrouter_host {
            obj.insert("nrouter_host".into(), Value::String(host.clone()));
        }
        if let Some(guardrails) = &self.nrouter_guardrails {
            obj.insert(
                "nrouter_guardrails".into(),
                Value::Array(guardrails.iter().cloned().map(Value::String).collect()),
            );
        }
        Ok(Value::Object(obj))
    }
}

/// One keyed answer in `DecisionResponse`.
#[derive(Debug, Clone, PartialEq)]
pub enum DecisionAnswer {
    Noul {
        probability: f64,
        confidence: f64,
    },
    Choice {
        choice: String,
        probabilities: BTreeMap<String, f64>,
        confidence: f64,
    },
    Rubric {
        score: f64,
        probabilities: BTreeMap<String, f64>,
        confidence: f64,
    },
}

/// Token usage returned by `POST /v1/decisions`.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct DecisionUsage {
    pub input_tokens: u64,
    pub output_tokens: u64,
    pub total_tokens: u64,
    pub cached_input_tokens: u64,
}

/// Canonical response envelope from `POST /v1/decisions`.
#[derive(Debug, Clone, PartialEq)]
pub struct DecisionResponse {
    pub id: String,
    pub object: String,
    pub model: String,
    pub answers: BTreeMap<String, DecisionAnswer>,
    pub usage: DecisionUsage,
}

fn parse_probs(obj: &Map<String, Value>, key: &str) -> Result<BTreeMap<String, f64>, NRouterError> {
    let raw = obj
        .get("probabilities")
        .and_then(Value::as_object)
        .ok_or_else(|| {
            NRouterError::Transport(format!(
                "decision answer '{key}' missing object field 'probabilities'"
            ))
        })?;
    let mut out = BTreeMap::new();
    for (label, val) in raw {
        let f = val.as_f64().ok_or_else(|| {
            NRouterError::Transport(format!(
                "decision answer '{key}' probability '{label}' is not a number"
            ))
        })?;
        out.insert(label.clone(), f);
    }
    Ok(out)
}

impl DecisionResponse {
    /// Parse a canonical `POST /v1/decisions` JSON response body.
    pub fn from_value(value: Value) -> Result<Self, NRouterError> {
        let obj = value.as_object().ok_or_else(|| {
            NRouterError::Transport("decision response body must be a JSON object".into())
        })?;
        let id = obj
            .get("id")
            .and_then(Value::as_str)
            .unwrap_or("")
            .to_string();
        let object = obj
            .get("object")
            .and_then(Value::as_str)
            .unwrap_or("decision")
            .to_string();
        let model = obj
            .get("model")
            .and_then(Value::as_str)
            .unwrap_or("")
            .to_string();

        let answers_obj = obj
            .get("answers")
            .and_then(Value::as_object)
            .ok_or_else(|| {
                NRouterError::Transport("decision response missing object field 'answers'".into())
            })?;
        let mut answers = BTreeMap::new();
        for (key, ans_val) in answers_obj {
            let a = ans_val.as_object().ok_or_else(|| {
                NRouterError::Transport(format!("decision answer '{key}' must be a JSON object"))
            })?;
            let ans_type = a.get("type").and_then(Value::as_str).ok_or_else(|| {
                NRouterError::Transport(format!("decision answer '{key}' missing string 'type'"))
            })?;
            let confidence = a.get("confidence").and_then(Value::as_f64).ok_or_else(|| {
                NRouterError::Transport(format!(
                    "decision answer '{key}' missing number 'confidence'"
                ))
            })?;
            let parsed = match ans_type {
                "noul" => DecisionAnswer::Noul {
                    probability: a
                        .get("probability")
                        .and_then(Value::as_f64)
                        .ok_or_else(|| {
                            NRouterError::Transport(format!(
                                "decision answer '{key}' (noul) missing number 'probability'"
                            ))
                        })?,
                    confidence,
                },
                "choice" => DecisionAnswer::Choice {
                    choice: a
                        .get("choice")
                        .and_then(Value::as_str)
                        .ok_or_else(|| {
                            NRouterError::Transport(format!(
                                "decision answer '{key}' (choice) missing string 'choice'"
                            ))
                        })?
                        .to_string(),
                    probabilities: parse_probs(a, key)?,
                    confidence,
                },
                "rubric" => DecisionAnswer::Rubric {
                    score: a.get("score").and_then(Value::as_f64).ok_or_else(|| {
                        NRouterError::Transport(format!(
                            "decision answer '{key}' (rubric) missing number 'score'"
                        ))
                    })?,
                    probabilities: parse_probs(a, key)?,
                    confidence,
                },
                other => {
                    return Err(NRouterError::Transport(format!(
                        "decision answer '{key}' has unknown type '{other}'"
                    )))
                }
            };
            answers.insert(key.clone(), parsed);
        }

        let usage_obj = obj.get("usage").and_then(Value::as_object);
        let usage = DecisionUsage {
            input_tokens: usage_obj
                .and_then(|u| u.get("input_tokens"))
                .and_then(Value::as_u64)
                .unwrap_or(0),
            output_tokens: usage_obj
                .and_then(|u| u.get("output_tokens"))
                .and_then(Value::as_u64)
                .unwrap_or(0),
            total_tokens: usage_obj
                .and_then(|u| u.get("total_tokens"))
                .and_then(Value::as_u64)
                .unwrap_or(0),
            cached_input_tokens: usage_obj
                .and_then(|u| u.get("cached_input_tokens"))
                .and_then(Value::as_u64)
                .unwrap_or(0),
        };

        Ok(DecisionResponse {
            id,
            object,
            model,
            answers,
            usage,
        })
    }
}
