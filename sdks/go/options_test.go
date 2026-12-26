package nrouter

import (
	"errors"
	"strings"
	"testing"
)

func TestBuildExtraBody(t *testing.T) {
	// Normal extra body
	cacheOff := false
	body, err := BuildExtraBody(FeatureOptions{
		PromptTemplateID: "tpl_123",
		PromptVariables:  map[string]any{"customer": "Acme"},
		Cache:            &cacheOff,
	})
	if err != nil {
		t.Fatalf("BuildExtraBody failed: %v", err)
	}
	if body["nrouter_prompt_template_id"] != "tpl_123" {
		t.Errorf("expected tpl_123, got %v", body["nrouter_prompt_template_id"])
	}
	if body["nrouter_cache"] != false {
		t.Errorf("expected nrouter_cache to be false")
	}
}

// The per-request overrides the gateway added on 2026-09-17 (74b6970).
//
// `GuardrailIDs` used to be REFUSED here, and that was correct while no
// gateway read a per-request guardrail field: the SDK sending one bought the
// caller an opaque provider rejection. Now that `nrouter_guardrails` is read,
// a refusal would make a shipped safety control unreachable from Go alone.
func TestBuildExtraBodyMapsGuardrailsAndFallbacks(t *testing.T) {
	body, err := BuildExtraBody(FeatureOptions{
		Guardrails: []string{"pii-strict", "gr_1"},
		Fallbacks:  []string{"gpt-4o-mini", "claude-haiku"},
	})
	if err != nil {
		t.Fatalf("BuildExtraBody failed: %v", err)
	}
	guardrails, ok := body["nrouter_guardrails"].([]string)
	if !ok || len(guardrails) != 2 || guardrails[0] != "pii-strict" {
		t.Errorf("expected nrouter_guardrails to carry both names, got %v", body["nrouter_guardrails"])
	}
	fallbacks, ok := body["nrouter_fallbacks"].([]string)
	if !ok || len(fallbacks) != 2 || fallbacks[1] != "claude-haiku" {
		t.Errorf("expected nrouter_fallbacks to carry both models, got %v", body["nrouter_fallbacks"])
	}
}

// Empty means NO SELECTION, so the key is omitted rather than sent as an empty
// array. An empty array on the wire is a caller asking for something; it is not
// what a zero-valued slice means.
func TestBuildExtraBodyOmitsEmptyOverrides(t *testing.T) {
	body, err := BuildExtraBody(FeatureOptions{
		Guardrails: []string{},
		Fallbacks:  []string{},
	})
	if err != nil {
		t.Fatalf("BuildExtraBody failed: %v", err)
	}
	if len(body) != 0 {
		t.Errorf("expected an empty extra body, got %v", body)
	}
}

func TestBuildExtraBodyMapsOptimizeAndRefusesOtherValues(t *testing.T) {
	for _, v := range []string{OptimizeQuality, OptimizeBalanced, OptimizeCost} {
		body, err := BuildExtraBody(FeatureOptions{Optimize: v})
		if err != nil || body["nrouter_optimize"] != v {
			t.Errorf("Optimize %q: body %v, err %v", v, body, err)
		}
	}
	body, err := BuildExtraBody(FeatureOptions{})
	if err != nil || len(body) != 0 {
		t.Errorf("empty Optimize must be omitted, got %v, %v", body, err)
	}
	_, err = BuildExtraBody(FeatureOptions{Optimize: "cheap"})
	if err == nil {
		t.Fatalf("expected an unknown Optimize value to be refused")
	}
	var e *Error
	if !errors.As(err, &e) || e.Kind != KindConfiguration {
		t.Errorf("expected KindConfiguration, got %T (%v)", err, err)
	}
	if !strings.Contains(err.Error(), "balanced") {
		t.Errorf("expected Optimize refusal to mention balanced, got %q", err.Error())
	}
}

func TestBuildExtraBodyMapsCostBandAndRefusesOtherValues(t *testing.T) {
	for _, v := range []string{"low", "mid", "high"} {
		body, err := BuildExtraBody(FeatureOptions{CostBand: v})
		if err != nil || body["nrouter_cost_band"] != v {
			t.Errorf("CostBand %q: body %v, err %v", v, body, err)
		}
	}
	body, err := BuildExtraBody(FeatureOptions{})
	if err != nil || len(body) != 0 {
		t.Errorf("empty CostBand must be omitted, got %v, %v", body, err)
	}
	if _, err := BuildExtraBody(FeatureOptions{CostBand: "ultra"}); err == nil {
		t.Errorf("expected an unknown CostBand value to be refused")
	}
}

func TestBuildExtraBodyCombinesAutoOptionsAndRejectsBlankFallbacks(t *testing.T) {
	body, err := BuildExtraBody(FeatureOptions{
		Optimize:  "cost",
		CostBand:  "low",
		Fallbacks: []string{"gpt-4o-mini", "claude-haiku-4-5", "gemini-2.5-flash", "deepseek/deepseek-chat"},
	})
	if err != nil {
		t.Fatalf("unexpected error combining nrouter/auto options: %v", err)
	}
	if body["nrouter_optimize"] != "cost" {
		t.Errorf("nrouter_optimize = %v; want cost", body["nrouter_optimize"])
	}
	if body["nrouter_cost_band"] != "low" {
		t.Errorf("nrouter_cost_band = %v; want low", body["nrouter_cost_band"])
	}
	fb, ok := body["nrouter_fallbacks"].([]string)
	if !ok || len(fb) != 4 || fb[3] != "deepseek/deepseek-chat" {
		t.Errorf("nrouter_fallbacks = %#v; want 4 items", body["nrouter_fallbacks"])
	}

	_, err = BuildExtraBody(FeatureOptions{Fallbacks: []string{"   "}})
	var e *Error
	if !errors.As(err, &e) || e.Kind != KindConfiguration {
		t.Errorf("blank fallback entry must fail with KindConfiguration, got %#v", err)
	}
}

func TestBuildExtraBodyMapsHostAndRefusesInvalidShapes(t *testing.T) {
	if len(ValidHosts) != 14 {
		t.Fatalf("expected 14 canonical hosts in ValidHosts, got %d", len(ValidHosts))
	}
	for _, h := range append(append([]string{}, ValidHosts...), "a-host-added-later", "new_host2") {
		body, err := BuildExtraBody(FeatureOptions{Host: h})
		if err != nil || body["nrouter_host"] != h {
			t.Errorf("Host %q: body %v, err %v", h, body, err)
		}
		if _, err := New("sk-nrouter-test1234", WithHost(h)); err != nil {
			t.Errorf("New WithHost(%q) failed: %v", h, err)
		}
	}
	for _, invalid := range []string{"Azure", " azure", "azure\r\n", "azure\n", "az ure", "-azure", "_azure", "azure/x"} {
		if _, err := BuildExtraBody(FeatureOptions{Host: invalid}); err == nil {
			t.Errorf("expected invalid Host %q to be refused", invalid)
		}
		if _, err := New("sk-nrouter-test1234", WithHost(invalid)); err == nil {
			t.Errorf("expected New WithHost(%q) to be refused", invalid)
		}
	}
}

// Refused locally, before egress. The gateway refuses an over-long list with a
// 400 naming `fallback_not_allowed`, which costs a round trip and does not name
// the Go field the caller set.
func TestBuildExtraBodyRefusesOverlongOverrides(t *testing.T) {
	if _, err := BuildExtraBody(FeatureOptions{
		Fallbacks: []string{"a", "b", "c", "d", "e"},
	}); err == nil {
		t.Errorf("expected 5 fallbacks to be refused (the ceiling is 4)")
	}
	tooMany := make([]string, 9)
	for i := range tooMany {
		tooMany[i] = "g"
	}
	if _, err := BuildExtraBody(FeatureOptions{Guardrails: tooMany}); err == nil {
		t.Errorf("expected 9 guardrails to be refused (the ceiling is 8)")
	}
}

// ExtraBodyFields IS the spec's field set. Hand-listed here because Go has no
// runtime access to the spec file from a unit test without embedding it, so
// the binding is held by conformance/check_conformance.py's option-builder pin
// as well — this half catches a constant that drifts from what the builder can
// actually emit.
func TestPromptVersionIDAndWebSearch(t *testing.T) {
	wsOn := true
	body, err := BuildExtraBody(FeatureOptions{
		PromptTemplateID: "tpl_123",
		PromptVersionID:  "  ver_456  ",
		WebSearch:        &wsOn,
	})
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if body["nrouter_prompt_version_id"] != "ver_456" {
		t.Errorf("expected ver_456, got %v", body["nrouter_prompt_version_id"])
	}
	if body["nrouter_web_search"] != true {
		t.Errorf("expected web search true, got %v", body["nrouter_web_search"])
	}

	// Bare PromptVersionID without PromptTemplateID must fail with configuration error
	if _, err := BuildExtraBody(FeatureOptions{PromptVersionID: "ver_456"}); err == nil {
		t.Errorf("expected bare PromptVersionID without PromptTemplateID to be refused")
	}
	// Whitespace-only PromptVersionID is omitted cleanly
	emptyBody, err := BuildExtraBody(FeatureOptions{PromptVersionID: "   "})
	if err != nil {
		t.Fatalf("unexpected error for blank PromptVersionID: %v", err)
	}
	if len(emptyBody) != 0 {
		t.Errorf("expected empty extra body, got %v", emptyBody)
	}
}

func TestWebSearchFalseIsSentAndBlankTemplateDoesNotSatisfyAVersionPin(t *testing.T) {
	wsOff := false
	body, err := BuildExtraBody(FeatureOptions{WebSearch: &wsOff})
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if len(body) != 1 || body["nrouter_web_search"] != false {
		t.Errorf("expected only nrouter_web_search=false, got %v", body)
	}

	_, err = BuildExtraBody(FeatureOptions{PromptTemplateID: "   ", PromptVersionID: "ver"})
	var sdkErr *Error
	if !errors.As(err, &sdkErr) || sdkErr.Kind != KindConfiguration {
		t.Errorf("expected a configuration error for a blank template id, got %v", err)
	}
}

func TestExtraBodyFieldsCoversEveryEmittableField(t *testing.T) {
	cacheOff := false
	wsOn := true
	body, err := BuildExtraBody(FeatureOptions{
		PromptTemplateID: "tpl",
		PromptVersionID:  "ver",
		PromptVariables:  map[string]any{"k": "v"},
		WebSearch:        &wsOn,
		Guardrails:       []string{"g"},
		Fallbacks:        []string{"m"},
		Optimize:         "cost",
		CostBand:         "mid",
		Host:             HostAzure,
		Cache:            &cacheOff,
		Tags:             map[string]string{"env": "prod"},
	})
	if err != nil {
		t.Fatalf("BuildExtraBody failed: %v", err)
	}
	declared := make(map[string]bool, len(ExtraBodyFields))
	for _, f := range ExtraBodyFields {
		declared[f] = true
	}
	for key := range body {
		if !declared[key] {
			t.Errorf("BuildExtraBody emits %q, which ExtraBodyFields does not declare", key)
		}
	}
	for _, f := range ExtraBodyFields {
		if _, ok := body[f]; !ok {
			t.Errorf("ExtraBodyFields declares %q, which BuildExtraBody never emits", f)
		}
	}
}

func TestVetExtra(t *testing.T) {
	err := VetExtra(map[string]any{
		"safe_key": "val",
	})
	if err != nil {
		t.Fatalf("expected safe extra to pass, got: %v", err)
	}

	for _, bad := range []string{"organization_id", "orgId", "TEAM_ID", "user_id", "nrouter_org", "__proto__"} {
		err := VetExtra(map[string]any{bad: "evil"})
		if err == nil {
			t.Errorf("expected %s to be rejected by VetExtra", bad)
		}
	}
}
