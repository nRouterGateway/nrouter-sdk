package nrouter

import (
	"bytes"
	"context"
	"encoding/json"
	"net/http"
	"strings"
)

const (
	maxDecisionQuestions      = 1000
	maxDecisionQuestionKeyLen = 128
	minDecisionCriteriaItems  = 2
	maxDecisionCriteriaItems  = 255
)

// DecisionQuestion configures one closed-set question on POST /v1/decisions.
type DecisionQuestion struct {
	Type         string `json:"type"`
	Instructions string `json:"instructions"`
	Criteria     any    `json:"criteria,omitempty"`
}

// NewNoulQuestion constructs a boolean probability ("noul") decision question.
func NewNoulQuestion(instructions string) DecisionQuestion {
	return DecisionQuestion{Type: "noul", Instructions: instructions}
}

// NewChoiceQuestion constructs a mutually-exclusive categorical ("choice") decision question.
func NewChoiceQuestion(instructions string, criteria map[string]string) DecisionQuestion {
	return DecisionQuestion{Type: "choice", Instructions: instructions, Criteria: criteria}
}

// NewRubricQuestion constructs an ordered-scale ("rubric") decision question.
func NewRubricQuestion(instructions string, criteria []string) DecisionQuestion {
	return DecisionQuestion{Type: "rubric", Instructions: instructions, Criteria: criteria}
}

// DecisionRequest is the typed request payload for POST /v1/decisions.
type DecisionRequest struct {
	Model             string                      `json:"model"`
	Input             any                         `json:"input,omitempty"`
	State             any                         `json:"state,omitempty"`
	Questions         map[string]DecisionQuestion `json:"questions"`
	User              string                      `json:"user,omitempty"`
	Metadata          map[string]any              `json:"metadata,omitempty"`
	NRouterHost       string                      `json:"nrouter_host,omitempty"`
	NRouterGuardrails []string                    `json:"nrouter_guardrails,omitempty"`
}

// DecisionAnswer is one keyed answer inside DecisionResponse.Answers.
type DecisionAnswer struct {
	Type          string             `json:"type"`
	Probability   *float64           `json:"probability,omitempty"`
	Choice        string             `json:"choice,omitempty"`
	Score         *float64           `json:"score,omitempty"`
	Probabilities map[string]float64 `json:"probabilities,omitempty"`
	Confidence    float64            `json:"confidence"`
}

// DecisionUsage reports token consumption for POST /v1/decisions.
type DecisionUsage struct {
	InputTokens       int `json:"input_tokens"`
	OutputTokens      int `json:"output_tokens"`
	TotalTokens       int `json:"total_tokens"`
	CachedInputTokens int `json:"cached_input_tokens,omitempty"`
}

// DecisionResponse is the canonical response payload from POST /v1/decisions.
type DecisionResponse struct {
	ID      string                    `json:"id"`
	Object  string                    `json:"object"`
	Model   string                    `json:"model"`
	Answers map[string]DecisionAnswer `json:"answers"`
	Usage   DecisionUsage             `json:"usage"`
}

// ValidateDecisionRequest validates a DecisionRequest before any network call.
func ValidateDecisionRequest(req *DecisionRequest) error {
	if req == nil {
		return configErr("decisions request must not be nil")
	}
	if strings.TrimSpace(req.Model) == "" {
		return configErr("decisions request requires a non-empty model")
	}
	hasInput := req.Input != nil
	hasState := req.State != nil
	if hasInput == hasState {
		return configErr("decisions request requires exactly one of input or state (mutually exclusive)")
	}
	if len(req.Questions) < 1 || len(req.Questions) > maxDecisionQuestions {
		return configErr("decisions request questions must contain 1..=%d entries", maxDecisionQuestions)
	}
	for key, q := range req.Questions {
		if len(key) == 0 || len(key) > maxDecisionQuestionKeyLen {
			return configErr("decision question key %q must be 1..=%d characters", key, maxDecisionQuestionKeyLen)
		}
		if strings.TrimSpace(q.Instructions) == "" {
			return configErr("decision question %q requires non-empty instructions", key)
		}
		switch q.Type {
		case "noul":
			if q.Criteria != nil {
				switch c := q.Criteria.(type) {
				case map[string]string:
					if len(c) > 2 {
						return configErr("decision question %q (noul) criteria must be omitted, nil, or a 2-key map", key)
					}
				case map[string]*string:
					if len(c) > 2 {
						return configErr("decision question %q (noul) criteria must be omitted, nil, or a 2-key map", key)
					}
				case map[string]any:
					if len(c) > 2 {
						return configErr("decision question %q (noul) criteria must be omitted, nil, or a 2-key map", key)
					}
				default:
					return configErr("decision question %q (noul) criteria must be omitted, nil, or a 2-key map", key)
				}
			}
		case "choice":
			switch c := q.Criteria.(type) {
			case map[string]string:
				if len(c) < minDecisionCriteriaItems || len(c) > maxDecisionCriteriaItems {
					return configErr("decision question %q (choice) requires %d..=%d criteria options", key, minDecisionCriteriaItems, maxDecisionCriteriaItems)
				}
			case map[string]*string:
				if len(c) < minDecisionCriteriaItems || len(c) > maxDecisionCriteriaItems {
					return configErr("decision question %q (choice) requires %d..=%d criteria options", key, minDecisionCriteriaItems, maxDecisionCriteriaItems)
				}
			case map[string]any:
				if len(c) < minDecisionCriteriaItems || len(c) > maxDecisionCriteriaItems {
					return configErr("decision question %q (choice) requires %d..=%d criteria options", key, minDecisionCriteriaItems, maxDecisionCriteriaItems)
				}
			default:
				return configErr("decision question %q (choice) requires a criteria map", key)
			}
		case "rubric", "score":
			switch levels := q.Criteria.(type) {
			case []string:
				if len(levels) < minDecisionCriteriaItems || len(levels) > maxDecisionCriteriaItems {
					return configErr("decision question %q (%s) requires %d..=%d criteria levels", key, q.Type, minDecisionCriteriaItems, maxDecisionCriteriaItems)
				}
				for _, lvl := range levels {
					if strings.TrimSpace(lvl) == "" {
						return configErr("decision question %q (%s) criteria entries must be non-empty", key, q.Type)
					}
				}
			case []any:
				if len(levels) < minDecisionCriteriaItems || len(levels) > maxDecisionCriteriaItems {
					return configErr("decision question %q (%s) requires %d..=%d criteria levels", key, q.Type, minDecisionCriteriaItems, maxDecisionCriteriaItems)
				}
				for _, item := range levels {
					lvl, ok := item.(string)
					if !ok || strings.TrimSpace(lvl) == "" {
						return configErr("decision question %q (%s) criteria entries must be non-empty strings", key, q.Type)
					}
				}
			default:
				return configErr("decision question %q (%s) requires a criteria slice of level strings", key, q.Type)
			}
		default:
			return configErr("decision question %q has unsupported type %q", key, q.Type)
		}
	}
	return nil
}

// CreateDecision validates req pre-egress and posts to /decisions, decoding a typed DecisionResponse.
func (c *Client) CreateDecision(ctx context.Context, req DecisionRequest) (*Response[DecisionResponse], error) {
	if err := ValidateDecisionRequest(&req); err != nil {
		return nil, err
	}
	encoded, err := json.Marshal(req)
	if err != nil {
		return nil, configErr("decision request body is not JSON-encodable: %v", err)
	}
	httpReq, err := c.request(ctx, http.MethodPost, "/decisions", bytes.NewReader(encoded))
	if err != nil {
		return nil, err
	}
	httpReq.Header.Set("Content-Type", "application/json")
	rawResp, err := c.sendJSON(httpReq)
	if err != nil {
		return nil, err
	}
	reEncoded, err := json.Marshal(rawResp.Body)
	if err != nil {
		return nil, err
	}
	var typed DecisionResponse
	if err := json.Unmarshal(reEncoded, &typed); err != nil {
		return nil, err
	}
	return &Response[DecisionResponse]{Body: typed, Meta: rawResp.Meta}, nil
}
