# The gateway contract this SDK must keep, asserted against the values in
# spec/nrouter-sdk-spec.json.

test_that("constants match the spec", {
  expect_equal(nrouter_default_base_url(), "https://api.nrouter.ai/v1")
  expect_equal(nrouter_env_key(), "NROUTER_API_KEY")
  expect_equal(nrouter_key_prefix(), "sk-nrouter-")
})

test_that("nrouter_uses_messages_wire routes correctly", {
  expect_true(nrouter_uses_messages_wire("claude-3-5-sonnet-20241022"))
  expect_true(nrouter_uses_messages_wire("anthropic/claude-3-haiku"))
  expect_true(nrouter_uses_messages_wire("my-model", provider = "anthropic"))
  expect_false(nrouter_uses_messages_wire("gpt-4o"))
  expect_false(nrouter_uses_messages_wire("meta-llama/llama-3"))
})

test_that("every spec header is read", {
  expected <- c(
    "x-nr-request-id", "x-nr-latency-ms", "x-nr-trace-id",
    "x-nr-request-cost", "x-nr-cost-status", "x-nr-model", "x-nr-host",
    "x-nr-input-tokens", "x-nr-output-tokens", "x-nr-total-tokens",
    "x-nr-cache-read-tokens", "x-nr-cache-write-tokens", "x-nr-limit-source",
    "x-nr-auth-reason", "x-nr-response-cache", "x-nr-response-cache-age",
    "x-nr-compression", "x-nr-routing", "x-nr-attempts", "x-nr-intent",
    "x-nr-budget-warning", "x-nr-guardrails", "x-nr-funding-source", "x-nr-byok-fallback", "x-nr-pot-fallback",
    "x-nr-allowance-reset", "x-nr-model-deprecated", "x-nr-deprecation-notice"
  )
  expect_length(nrouter_header_names(), length(expected))
  for (name in expected) {
    expect_true(name %in% nrouter_header_names(), info = name)
  }
})

test_that("latency and trace reach the metadata", {
  # Both are advertised by nrouter_header_names(), so both owe a real parse
  # site — a name in that list the parser ignores is a promise the SDK does
  # not keep.
  meta <- nrouter_meta(list(
    "x-nr-latency-ms" = "318",
    "x-nr-trace-id" = "4bf92f3577b34da6a3ce929d0e0e4736"
  ))
  expect_equal(meta$latency_ms, 318)
  expect_equal(meta$trace_id, "4bf92f3577b34da6a3ce929d0e0e4736")

  # Whole milliseconds only, matching every other SDK. "4.5" is the case that
  # matters: as.numeric would accept it and as.integer would silently truncate
  # it to 4, turning a mangled header into a plausible measurement.
  for (hostile in c("4.5", "not-a-number", "-1", "1e3", "")) {
    expect_null(nrouter_meta(list("x-nr-latency-ms" = hostile))$latency_ms,
                info = hostile)
  }
  expect_null(nrouter_meta(list())$latency_ms)
  expect_null(nrouter_meta(list())$trace_id)

  byok_meta <- nrouter_meta(list(
    "x-nr-funding-source" = "credits",
    "x-nr-byok-fallback"  = "plan_inactive"
  ))
  expect_equal(byok_meta$funding_source, "credits")
  expect_equal(byok_meta$byok_fallback, "plan_inactive")

  promo_meta <- nrouter_meta(list("x-nr-funding-source" = "promo"))
  expect_equal(promo_meta$funding_source, "promo")
  expect_null(promo_meta$pot_fallback)

  hack_meta <- nrouter_meta(list("x-nr-funding-source" = "hack"))
  expect_equal(hack_meta$funding_source, "hack")
  expect_null(hack_meta$pot_fallback)

  pot_fb_meta <- nrouter_meta(list(
    "x-nr-funding-source" = "credits",
    "x-nr-pot-fallback"   = "window_day",
    "x-nr-limit-source"   = "pot_window"
  ))
  expect_equal(pot_fb_meta$funding_source, "credits")
  expect_equal(pot_fb_meta$pot_fallback, "window_day")
  expect_equal(pot_fb_meta$limit_source, "pot_window")
})

test_that("each gateway code maps to its condition class", {
  expected <- list(
    # AUTO-55, COST-16, COST-50, AUTO-14, AUTO-70
    invalid_request          = "nrouter_request_error",
    cost_band_unsatisfiable  = "nrouter_request_error",
    image_input_unsupported  = "nrouter_request_error",
    fallback_not_allowed     = "nrouter_request_error",
    guardrail_blocked        = "nrouter_guardrail_blocked_error",
    invalid_api_key          = "nrouter_authentication_error",
    insufficient_credits     = "nrouter_credit_error",
    budget_exceeded          = "nrouter_budget_exceeded_error",
    model_not_found          = "nrouter_not_found_error",
    rate_limit_exceeded      = "nrouter_rate_limit_error",
    repeated_failed_request  = "nrouter_rate_limit_error",
    tpm_limit_exceeded       = "nrouter_rate_limit_error",
    credit_check_failed      = "nrouter_service_error",
    service_unavailable      = "nrouter_service_error",
    rate_limit_unavailable   = "nrouter_service_error",
    model_unavailable_in_region = "nrouter_region_unavailable_error",
    model_unavailable_for_organization = "nrouter_region_unavailable_error",
    organization_details_required = "nrouter_region_unavailable_error",
    nrouter_unavailable_in_region = "nrouter_region_unavailable_error",
    model_denied_by_org      = "nrouter_other_error",
    model_denied_by_team     = "nrouter_other_error",
    model_denied_by_key      = "nrouter_other_error",
    model_not_on_key_host    = "nrouter_other_error",
    host_not_allowed_for_key = "nrouter_other_error",
    byok_plan_required       = "nrouter_credit_error",
    card_required            = "nrouter_credit_error",
    insufficient_promo_credit = "nrouter_credit_error",
    insufficient_hack_credit  = "nrouter_credit_error",
    pot_spend_limit_exceeded  = "nrouter_rate_limit_error",
    pot_route_feature_unsupported = "nrouter_request_error",
    byok_fair_use_exceeded   = "nrouter_rate_limit_error",
    byok_credential_rejected = "nrouter_authentication_error",
    byok_credential_unavailable = "nrouter_other_error",
    waf_method_not_allowed   = "nrouter_request_error",
    waf_uri_too_long         = "nrouter_request_error",
    waf_malformed_path       = "nrouter_request_error",
    waf_malformed_headers    = "nrouter_request_error",
    waf_ambiguous_length     = "nrouter_request_error",
    waf_headers_too_large    = "nrouter_request_error",
    waf_unsupported_media_type = "nrouter_request_error",
    waf_body_too_large       = "nrouter_request_error",
    waf_body_too_complex     = "nrouter_request_error",
    waf_body_read_timeout    = "nrouter_request_error"
  )
  for (code in names(expected)) {
    cond <- nrouter_condition("boom", code = code)
    expect_true(
      expected[[code]] %in% class(cond),
      info = paste(code, "->", paste(class(cond), collapse = ", "))
    )
    expect_true("nrouter_error" %in% class(cond))
  }
})

test_that("guardrail_misconfigured 422 is a non-retryable request error", {
  cond <- nrouter_condition(
    "guardrail rule 7f9c2a1e-0000-4000-8000-000000000001 is misconfigured; fix it in the dashboard",
    code = "guardrail_misconfigured", status = 422
  )
  expect_true("nrouter_request_error" %in% class(cond))
  expect_equal(cond$code, "guardrail_misconfigured")
  expect_equal(cond$status, 422)
  expect_false(nrouter_is_retryable(cond))
})

test_that("a codeless 422 is a request error", {
  cond <- nrouter_condition("x", status = 422)
  expect_true("nrouter_request_error" %in% class(cond))
  expect_false(nrouter_is_retryable(cond))
})

test_that("a 402 card_required is a credit error", {
  cond <- nrouter_condition(
    "add a card to this organization's billing to use the API",
    code = "card_required", status = 402
  )
  caught <- tryCatch(stop(cond), nrouter_credit_error = function(e) e)
  expect_true("nrouter_credit_error" %in% class(caught))
  expect_equal(caught$code, "card_required")
  expect_equal(caught$status, 402)
})

test_that("pot refusals preserve code, status, and x-nr-limit-source pot_window", {
  for (code in c("insufficient_promo_credit", "insufficient_hack_credit")) {
    cond <- nrouter_condition("pot refused", code = code, status = 402L)
    expect_true("nrouter_credit_error" %in% class(cond), info = code)
    expect_equal(cond$code, code)
    expect_equal(cond$status, 402L)
    expect_false(nrouter_is_retryable(cond), info = code)
  }

  pot_meta <- nrouter_meta(list(
    "x-nr-request-id"   = "req-pot-win-r",
    "x-nr-limit-source" = "pot_window"
  ))
  pot_cond <- nrouter_error_from_payload(
    429L,
    list(error = list(
      message = "Daily promotional credit spend limit reached",
      type = "rate_limit_error",
      code = "pot_spend_limit_exceeded"
    )),
    pot_meta
  )
  expect_true("nrouter_rate_limit_error" %in% class(pot_cond))
  expect_equal(pot_cond$code, "pot_spend_limit_exceeded")
  expect_equal(pot_cond$limit_source, "pot_window")
  expect_equal(pot_cond$request_id, "req-pot-win-r")
  expect_true(nrouter_is_retryable(pot_cond))
})

test_that("repeated failure cooldown exposes its measured source and wait", {
  meta <- nrouter_meta(list(
    "x-nr-limit-source" = "repeated_failure",
    "retry-after" = "60"
  ))
  cond <- nrouter_error_from_payload(429L, list(error = list(
    message = "This request repeatedly failed",
    code = "repeated_failed_request"
  )), meta)
  expect_s3_class(cond, "nrouter_rate_limit_error")
  expect_equal(cond$code, "repeated_failed_request")
  expect_equal(cond$limit_source, "repeated_failure")
  expect_equal(cond$retry_after, 60)
  expect_false(nrouter_is_retryable(cond))
  expect_true(nrouter_is_retryable(nrouter_condition(
    "Slow down", code = "rate_limit_exceeded", status = 429L
  )))
})

test_that("an unknown code is never reclassified", {
  cond <- nrouter_condition("boom", code = "some_future_code")
  expect_true("nrouter_other_error" %in% class(cond))
  expect_false("nrouter_request_error" %in% class(cond))
})

test_that("only transient failures are retryable", {
  for (code in c("rate_limit_exceeded", "service_unavailable", "credit_check_failed", "rate_limit_unavailable")) {
    expect_true(nrouter_is_retryable(nrouter_condition("x", code = code)), info = code)
  }
  for (code in c("invalid_request", "cost_band_unsatisfiable", "image_input_unsupported",
                 "fallback_not_allowed", "byok_credential_unavailable", "guardrail_blocked",
                 "invalid_api_key", "insufficient_credits", "model_not_found")) {
    expect_false(nrouter_is_retryable(nrouter_condition("x", code = code)), info = code)
  }
  expect_true(nrouter_is_retryable(nrouter_transport_condition("dns")))
  # A local configuration failure is PERMANENT. Marking it retryable makes a
  # caller's retry loop spin forever without ever sending.
  expect_false(nrouter_is_retryable(nrouter_configuration_condition("no key")))
})

test_that("an unpriced response reports no cost rather than zero", {
  meta <- nrouter_meta(list(
    "x-nr-cost-status" = "unpriced",
    "x-nr-request-id"  = "req_1"
  ))
  expect_null(meta$cost)
  expect_false(nrouter_is_priced(meta))
  expect_equal(meta$request_id, "req_1")
})

test_that("a byok response is never platform-priced and prints byok instead of unpriced", {
  byok_meta <- nrouter_meta(list(
    "x-nr-cost-status"    = "byok",
    "x-nr-funding-source" = "byok",
    "x-nr-request-id"     = "req_byok_1"
  ))
  expect_null(byok_meta$cost)
  expect_false(nrouter_is_priced(byok_meta))
  rendered <- paste(capture.output(print(byok_meta)), collapse = "\n")
  expect_true(grepl("byok (billed by your provider)", rendered, fixed = TRUE))
  expect_false(grepl("$0", rendered, fixed = TRUE))
  expect_false(grepl("unpriced", rendered, fixed = TRUE))

  byok_with_cost <- nrouter_meta(list(
    "x-nr-cost-status"  = "byok",
    "x-nr-request-cost" = "0.00123"
  ))
  expect_false(nrouter_is_priced(byok_with_cost))
})

test_that("a priced response parses its numbers", {
  meta <- nrouter_meta(list(
    "x-nr-request-cost"      = "0.00042",
    "x-nr-cost-status"       = "exact",
    "x-nr-input-tokens"      = "11",
    "x-nr-response-cache"    = "hit",
    "x-nr-response-cache-age" = "7",
    "x-nr-budget-warning"     = "org soft_budget 80.00/100.00",
    "x-nr-guardrails"         = "pass"
  ))
  expect_equal(meta$cost, 0.00042)
  expect_true(nrouter_is_priced(meta))
  expect_equal(meta$input_tokens, 11)
  expect_equal(meta$response_cache, "hit")
  expect_equal(meta$response_cache_age, 7)
  expect_equal(meta$budget_warning, "org soft_budget 80.00/100.00")
  expect_equal(meta$guardrails, "pass")
})

test_that("header lookup is case-insensitive", {
  # httr returns headers lowercased, but a proxy may not.
  meta <- nrouter_meta(list("X-NR-Request-Id" = "req_2"))
  expect_equal(meta$request_id, "req_2")
})

test_that("a key without the prefix is refused before any request", {
  expect_error(nrouter_resolve_api_key("sk-openai-nope"),
               class = "nrouter_configuration_error")
  expect_equal(nrouter_resolve_api_key("sk-nrouter-abc"), "sk-nrouter-abc")
})

test_that("a trailing slash on the base URL is normalised", {
  client <- nrouter_client(api_key = "sk-nrouter-abc", base_url = "https://api.nrouter.ai/v1/")
  expect_equal(client$base_url, "https://api.nrouter.ai/v1")
})

test_that("the error envelope is read nested or bare", {
  meta <- nrouter_meta(list("x-nr-limit-source" = "tpm"))

  nested <- nrouter_error_from_payload(
    429, list(error = list(message = "slow down", code = "tpm_limit_exceeded")), meta
  )
  expect_true("nrouter_rate_limit_error" %in% class(nested))
  expect_equal(nested$code, "tpm_limit_exceeded")
  expect_equal(nested$limit_source, "tpm")

  # A proxy that unwraps `error` must not downgrade a typed error. Assert the
  # CODE, not only the class: the status fallback yields the same class for 429.
  bare <- nrouter_error_from_payload(
    429, list(message = "slow down", code = "tpm_limit_exceeded"), meta
  )
  expect_equal(bare$code, "tpm_limit_exceeded")
})

test_that("a caught nRouter error can be handled by family or by kind", {
  cond <- nrouter_condition("no credits", code = "insufficient_credits", status = 402)
  caught_family <- tryCatch(stop(cond), nrouter_error = function(e) "family")
  caught_kind <- tryCatch(stop(cond), nrouter_credit_error = function(e) "kind")
  expect_equal(caught_family, "family")
  expect_equal(caught_kind, "kind")
})

test_that("a codeless 400 is split on the message", {
  # The gateway's MAIN error path emits {"error":{"type","message"}} with no
  # code, so this is the ordinary shape. Calling every codeless 400 a request
  # error makes nrouter_guardrail_blocked_error unreachable.
  guardrail <- nrouter_condition("blocked by guardrail 'pii'", status = 400)
  expect_true("nrouter_guardrail_blocked_error" %in% class(guardrail))

  malformed <- nrouter_condition("invalid request: bad shape", status = 400)
  expect_true("nrouter_request_error" %in% class(malformed))
  expect_false("nrouter_guardrail_blocked_error" %in% class(malformed))
})

test_that("the real gateway envelope classifies without a code", {
  # Byte-for-byte what GatewayError::into_response emits.
  payload <- list(error = list(type = "gateway_error",
                               message = "blocked by guardrail 'pii'"))
  cond <- nrouter_error_from_payload(400, payload, nrouter_meta(list()))
  expect_null(cond$code)
  expect_true("nrouter_guardrail_blocked_error" %in% class(cond))
})

test_that("a codeless 402 separates a budget ceiling from a shortfall", {
  # Two of the three 402s are budget ceilings, whose fix is the OPPOSITE of a
  # shortfall's: raise the budget, not top up.
  budget <- nrouter_condition("budget exceeded: spend 5.00", status = 402)
  expect_true("nrouter_budget_exceeded_error" %in% class(budget))

  shortfall <- nrouter_condition("insufficient credits: 0.01 available", status = 402)
  expect_true("nrouter_credit_error" %in% class(shortfall))
})

test_that("a codeless 404 is only model_not_found when it names a model", {
  model <- nrouter_condition("model 'x' not found", status = 404)
  expect_true("nrouter_not_found_error" %in% class(model))

  # A missing video job or MCP server is also a 404.
  other <- nrouter_condition("unknown video job", status = 404)
  expect_true("nrouter_other_error" %in% class(other))
  expect_false("nrouter_not_found_error" %in% class(other))
})

test_that("printing a client never discloses its key", {
  # R's default list printer shows every element, so an interactive `client`
  # would display the full key — a credential that spends real credits, leaked
  # by an ordinary session transcript (Rule #5).
  client <- nrouter_client(api_key = "sk-nrouter-SECRET123")
  rendered <- paste(capture.output(print(client)), collapse = "\n")
  expect_false(grepl("SECRET123", rendered, fixed = TRUE))
  expect_true(grepl("sk-nrouter-...T123", rendered, fixed = TRUE))
})

test_that("named helpers cover every remaining gateway operation", {
  expect_equal(nrouter:::nrouter_endpoint_path("completions"), "/completions")
  expect_equal(nrouter:::nrouter_endpoint_path("images_generations"), "/images/generations")
  expect_equal(nrouter:::nrouter_endpoint_path("count_tokens"), "/messages/count_tokens")
  expect_equal(
    nrouter:::nrouter_endpoint_path("model", "provider/model one"),
    "/models/provider/model%20one"
  )
  expect_equal(nrouter:::nrouter_endpoint_path("create_video"), "/videos")
  expect_equal(nrouter:::nrouter_endpoint_path("retrieve_video", "video/one"), "/videos/video%2Fone")
  expect_equal(nrouter:::nrouter_endpoint_path("audio_speech"), "/audio/speech")
  expect_equal(
    nrouter:::nrouter_endpoint_path("download_video_content", "video/one"),
    "/videos/video%2Fone/content"
  )
})

test_that("the nrouter_chat default model is callable on the wire it posts to", {
  # `nrouter_chat()` calls `nrouter_chat_completions()`, which posts to
  # `/chat/completions` unconditionally — this package has no per-model wire
  # switch. The gateway resolves a provider endpoint PER WIRE, and a provider
  # declaring no endpoint for a wire answers 404 `model_unavailable_on_route`:
  # the model exists, just not on the route it was asked for. Anthropic declares
  # Messages only, so an Anthropic-family default here is a 404 for a brand-new
  # customer who called `nrouter_chat(messages)` with no model at all. Derive the
  # gateway side rather than trusting this comment:
  #
  #   cd nrouter-rust-gateway
  #   grep -n "fn endpoints" -A 12 src/sdk/providers/anthropic/transformation.rs
  #   # => messages: Some(...), responses: NULL, chat_completions: NULL
  default_model <- formals(nrouter_chat)$model
  expect_type(default_model, "character")
  expect_false(
    grepl("^(anthropic/|claude-)", default_model),
    info = paste0(
      default_model, " is an Anthropic-family id, served on /v1/messages ONLY, ",
      "but nrouter_chat() posts to /v1/chat/completions."
    )
  )
})

test_that("nrouter_create_memory stores messages and validates tenancy/roles", {
  mem <- nrouter_create_memory()
  mem$add(list(role = "user", content = "Hello"))
  mem$add(list(role = "assistant", content = "Hi!"))
  msgs <- mem$messages()
  expect_equal(length(msgs), 2L)

  # Rejects tenancy field
  expect_error(
    mem$add(list(role = "user", content = "evil", organization_id = "org_1")),
    class = "nrouter_configuration_error"
  )

  # Rejects unknown role
  expect_error(
    mem$add(list(role = "unknown_role", content = "text")),
    class = "nrouter_configuration_error"
  )

  # Accepts developer and tool roles
  mem$add(list(role = "developer", content = "system instructions"))
  mem$add(list(role = "tool", content = "tool result"))

  # Accepts assistant with tool_calls and null content
  mem$add(list(role = "assistant", content = NULL, tool_calls = list(list(id = "c1"))))

  all_msgs <- mem$messages()
  expect_equal(length(all_msgs), 5L)
  expect_equal(all_msgs[[3]]$role, "developer")
  expect_equal(all_msgs[[4]]$role, "tool")
  expect_equal(all_msgs[[5]]$role, "assistant")

  # Clear
  mem$clear()
  expect_equal(length(mem$messages()), 0L)
})

test_that("nrouter_sliding_window prunes and preserves system prompt", {
  msgs <- list(
    list(role = "system", content = "sys"),
    list(role = "user", content = "1"),
    list(role = "assistant", content = "2"),
    list(role = "user", content = "3"),
    list(role = "assistant", content = "4")
  )

  pruned <- nrouter_sliding_window(msgs, max_messages = 3, preserve_system = TRUE)
  expect_equal(length(pruned), 3L)
  expect_equal(pruned[[1]]$role, "system")
  expect_equal(pruned[[2]]$content, "3")
  expect_equal(pruned[[3]]$content, "4")

  no_preserve <- nrouter_sliding_window(msgs, max_messages = 2, preserve_system = FALSE)
  expect_equal(length(no_preserve), 2L)
  expect_equal(no_preserve[[1]]$content, "3")
  expect_equal(no_preserve[[2]]$content, "4")
})

test_that("nrouter prompt helpers and system variable conflicts", {
  sel <- nrouter_prompt_template("tpl_123", list(customer = "Acme"), version_id = "  ver_456  ")
  expect_equal(sel$template_id, "tpl_123")
  expect_equal(sel$version_id, "ver_456")
  expect_equal(sel$variables$customer, "Acme")

  expect_error(nrouter_prompt_template("   "))

  merged <- nrouter_with_variables(sel, list(customer = "Beta", user = "Alice"))
  expect_equal(merged$version_id, "ver_456")
  expect_equal(merged$variables$customer, "Beta")
  expect_equal(merged$variables$user, "Alice")

  conflicts <- nrouter_system_variable_conflicts(list(
    user_id = "u1",
    custom = "val",
    org_name = "orgX",
    timestamp = 123
  ))
  expect_equal(conflicts, c("org_name", "timestamp", "user_id"))
})

test_that("prompt version pin is named, optional and must be a string", {
  expect_equal(
    nrouter:::PROMPT_WIRE_FIELDS,
    c("nrouter_prompt_template_id", "nrouter_prompt_version_id", "nrouter_prompt_variables")
  )
  expect_null(nrouter_prompt_template("tpl")$version_id)
  expect_null(nrouter_prompt_template("tpl", version_id = "   ")$version_id)
  expect_null(nrouter_prompt_variables(list(a = "1"))$version_id)
  expect_error(
    nrouter_prompt_template("tpl", version_id = 7),
    "version_id must be a UUID string"
  )
})

test_that("nrouter_render_prompt safely interpolates variables", {
  # 1. Whitespace tolerance & type formatting
  tpl <- "Hello {{name}}! Age: {{  age  }}, active: {{ active }}."
  out <- nrouter_render_prompt(tpl, list(name = "Alice", age = 30, active = TRUE))
  expect_equal(out, "Hello Alice! Age: 30, active: TRUE.")

  # 2. Single pass non-recursive
  tpl2 <- "Value: {{a}}"
  out2 <- nrouter_render_prompt(tpl2, list(a = "{{b}}", b = "final"))
  expect_equal(out2, "Value: {{b}}")

  # 3. Metacharacter safety ($1, escapes)
  tpl3 <- "Price: {{price}}, Path: {{path}}"
  out3 <- nrouter_render_prompt(tpl3, list(price = "$100", path = "C:\\test\\1"))
  expect_equal(out3, "Price: $100, Path: C:\\test\\1")

  # 4. Non-strict preserves missing tokens
  tpl4 <- "Greeting: {{hello}}, missing: {{world}}"
  out4 <- nrouter_render_prompt(tpl4, list(hello = "hi"))
  expect_equal(out4, "Greeting: hi, missing: {{world}}")

  # 5. Strict throws error on missing tokens
  expect_error(nrouter_render_prompt(tpl4, list(hello = "hi"), strict = TRUE))

  # 6. System variables override
  tpl5 <- "Model: {{model}}, User: {{user}}"
  out5 <- nrouter_render_prompt(
    tpl5,
    list(model = "caller-model", user = "alice"),
    system_variables = list(model = "claude-3-7-sonnet")
  )
  expect_equal(out5, "Model: claude-3-7-sonnet, User: alice")
})

test_that("Claude model detection and sampling parameter policy match spec", {
  expect_true(nrouter_is_claude_model("claude-3-5-sonnet"))
  expect_true(nrouter_is_claude_model("anthropic/claude-3-haiku"))
  expect_true(nrouter_is_claude_model("haiku-20240307"))
  expect_true(nrouter_is_claude_model("sonnet-3.7"))
  expect_true(nrouter_is_claude_model("opus-4"))
  expect_true(nrouter_is_claude_model("my-model", "anthropic"))
  expect_false(nrouter_is_claude_model("gpt-4o"))
  expect_false(nrouter_is_claude_model("meta-llama/llama-3"))

  # Non-advanced returns empty
  expect_equal(nrouter_build_sampling_params(FALSE, "claude-3-5-sonnet", temperature = 0.7), list())

  # Claude suppresses temperature when top_p is set and non-neutral
  params <- nrouter_build_sampling_params(TRUE, "claude-3-5-sonnet", temperature = 0.7, top_p = 0.9)
  expect_null(params$temperature)
  expect_equal(params$top_p, 0.9)

  # Claude keeps temperature when top_p is neutral (1.0)
  params_neutral <- nrouter_build_sampling_params(TRUE, "claude-3-5-sonnet", temperature = 0.7, top_p = 1.0)
  expect_equal(params_neutral$temperature, 0.7)
  expect_null(params_neutral$top_p)

  # Non-Claude keeps both
  params_gpt <- nrouter_build_sampling_params(TRUE, "gpt-4o", temperature = 0.7, top_p = 0.9)
  expect_equal(params_gpt$temperature, 0.7)
  expect_equal(params_gpt$top_p, 0.9)
})

test_that("nrouter_normalize_anthropic_messages normalizes payload correctly", {
  body <- list(
    model = "claude-3-5-sonnet",
    system = "Base prompt.",
    max_completion_tokens = 1000L,
    stop = "STOP_HERE",
    messages = list(
      list(role = "system", content = "Extra system instructions."),
      list(role = "user", content = "Hello Claude")
    )
  )

  norm <- nrouter_normalize_anthropic_messages(body)

  expect_equal(norm$system, "Base prompt.\n\nExtra system instructions.")
  expect_equal(norm$max_tokens, 1000L)
  expect_false("max_completion_tokens" %in% names(norm))
  expect_equal(norm$stop_sequences, list("STOP_HERE"))
  expect_false("stop" %in% names(norm))
  expect_null(norm[["stop"]])
  expect_equal(length(norm$messages), 1L)
  expect_equal(norm$messages[[1]]$role, "user")
  expect_equal(norm$messages[[1]]$content, "Hello Claude")
})

test_that("media audio validation and video polling match spec", {
  for (fmt in VALID_AUDIO_FORMATS) {
    expect_equal(nrouter_validate_audio_format(fmt), fmt)
    expect_equal(nrouter_validate_audio_format(paste0("  ", toupper(fmt), "  ")), fmt)
  }
  expect_error(nrouter_validate_audio_format("unsupported_fmt"), class = "nrouter_configuration_error")
  expect_error(nrouter_validate_audio_format(""), class = "nrouter_configuration_error")
  expect_error(nrouter_validate_audio_format(123), class = "nrouter_configuration_error")

  expect_error(nrouter_wait_for_video(list(), ""), class = "nrouter_configuration_error")
})

test_that("cleartext is limited to loopback development gateways and rejects credentials", {
  for (allowed in c(
    "http://127.0.0.1:4000/v1",
    "http://[::1]:4000/v1",
    "http://localhost:4000/v1",
    "https://api.nrouter.ai/v1"
  )) {
    client <- nrouter_client(api_key = "sk-nrouter-abc", base_url = allowed)
    expect_equal(client$base_url, sub("/+$", "", allowed))
  }

  for (refused in c(
    "http://api.nrouter.ai/v1",
    "http://192.0.2.10:4000/v1",
    "ftp://127.0.0.1/v1",
    "https://user:pass@api.nrouter.ai/v1",
    "not-a-url"
  )) {
    expect_error(
      nrouter_client(api_key = "sk-nrouter-abc", base_url = refused),
      class = "nrouter_configuration_error"
    )
  }
})

test_that("retry-after parsing and jittered backoff match contract", {
  expect_equal(NROUTER_MAX_RETRY_AFTER_SECONDS, 86400L)
  expect_equal(nrouter_parse_retry_after("120"), 120L)
  expect_equal(nrouter_parse_retry_after("  60  "), 60L)
  expect_equal(nrouter_parse_retry_after("99999999"), 86400L)
  expect_null(nrouter_parse_retry_after(NULL))
  expect_null(nrouter_parse_retry_after(""))
  expect_null(nrouter_parse_retry_after("invalid-value"))

  # HTTP-date parsing
  now <- as.POSIXct("2026-09-05 12:00:00 GMT", tz = "GMT")
  future_date <- "Sat, 05 Sep 2026 12:02:00 GMT"
  past_date <- "Sat, 05 Sep 2026 11:59:00 GMT"
  expect_equal(nrouter_parse_retry_after(future_date, now = now), 120L)
  expect_equal(nrouter_parse_retry_after(past_date, now = now), 0L)

  # Condition receives retry_after
  cond <- nrouter_condition("rate limited", status = 429, retry_after = 120L)
  expect_equal(cond$retry_after, 120L)

  # Jittered backoff computation
  b0 <- nrouter_compute_jittered_backoff(0, base_delay_seconds = 1.0, jitter_factor = 0.0)
  expect_equal(b0, 1.0)

  b_retry <- nrouter_compute_jittered_backoff(0, retry_after_seconds = 5.0, jitter_factor = 0.0)
  expect_equal(b_retry, 5.0)

  b_retry_floor <- nrouter_compute_jittered_backoff(0, max_delay_seconds = 30.0, retry_after_seconds = 3600.0, jitter_factor = 0.5)
  expect_true(b_retry_floor >= 3600.0 && b_retry_floor <= 5400.0)

  budget_meta <- nrouter_meta(list("x-nr-request-id" = "req-budget-402", "x-nr-limit-source" = "budget"))
  budget_cond <- nrouter_error_from_payload(
    402L,
    list(error = list(message = "Key budget exceeded", type = "budget_exceeded", code = "budget_exceeded")),
    budget_meta
  )
  expect_true("nrouter_budget_exceeded_error" %in% class(budget_cond))
  expect_equal(budget_cond$code, "budget_exceeded")
  expect_equal(budget_cond$limit_source, "budget")
  expect_false(nrouter_is_retryable(budget_cond))

  b_jitter <- nrouter_compute_jittered_backoff(2, base_delay_seconds = 1.0, max_delay_seconds = 10.0, jitter_factor = 0.5)
  expect_true(b_jitter >= 2.0 && b_jitter <= 4.0)
})

test_that("redacts keys and formats gateway error envelopes", {
  msg <- "Invalid key sk-nrouter-live-12345678 or sk-ant-api03-abcdef123"
  redacted <- nrouter_redact_keys(msg)
  expect_true(grepl("sk-nrouter-\\*\\*\\*", redacted))
  expect_true(grepl("sk-\\*\\*\\*", redacted))
  expect_equal(redacted, nrouter_redact_keys(redacted)) # idempotent

  json <- '{"error":{"message":"Failed with sk-nrouter-test-abcdef","code":"invalid_request_error","param":"model","type":"invalid_request_error"}}'
  envelope <- nrouter_parse_gateway_error_envelope(json)
  expect_equal(envelope$code, "invalid_request_error")
  expect_equal(envelope$param, "model")
  expect_equal(envelope$type, "invalid_request_error")
  expect_true(grepl("sk-nrouter-\\*\\*\\*", envelope$message))

  cond <- nrouter_condition(
    message    = "model secret-key sk-nrouter-live-999 not found",
    code       = "model_not_found",
    param      = "model",
    type       = "invalid_request_error",
    status     = 404,
    request_id = "req_123"
  )
  expect_equal(cond$param, "model")
  expect_equal(cond$type, "invalid_request_error")
  formatted <- nrouter_format_error(cond)
  expect_true(grepl("\\[not_found\\]", formatted))
  expect_true(grepl("HTTP 404", formatted))
  expect_true(grepl("code=model_not_found", formatted))
  expect_true(grepl("param=model", formatted))
  expect_true(grepl("req_id=req_123", formatted))
  expect_true(grepl("sk-nrouter-\\*\\*\\*", formatted))
  expect_true(grepl("sk-nrouter-\\*\\*\\*", cond$message))
})

test_that("propagates trace context and rejects crlf", {
  # Client fields and CRLF rejection
  client <- nrouter_client(
    api_key = "sk-nrouter-test",
    trace_id = "tr_abc",
    session_id = "sess_xyz"
  )
  expect_equal(client$trace_id, "tr_abc")
  expect_equal(client$session_id, "sess_xyz")

  expect_error(
    nrouter_client(api_key = "sk-nrouter-test", trace_id = "bad\r\ntrace"),
    class = "nrouter_configuration_error"
  )
  expect_error(
    nrouter_client(api_key = "sk-nrouter-test", session_id = "bad\nsession"),
    class = "nrouter_configuration_error"
  )

  # Header generation
  hdrs <- nrouter:::nrouter_request_headers(client)
  expect_equal(hdrs[["x-nr-client-language"]], "r")
  expect_equal(hdrs[["x-nr-trace-id"]], "tr_abc")
  expect_equal(hdrs[["x-nr-session-id"]], "sess_xyz")

  # Trace headers extraction
  meta <- nrouter_meta(list("x-nr-request-id" = "req_trace_999"))
  ext_meta <- nrouter_extract_trace_headers(meta)
  expect_equal(ext_meta[["x-nr-request-id"]], "req_trace_999")

  header_map <- list(
    "x-nr-request-id" = "req_1",
    "x-nr-trace-id" = "tr_1",
    "x-nr-session-id" = "sess_1",
    "other" = "val"
  )
  ext_map <- nrouter_extract_trace_headers(header_map)
  expect_equal(length(ext_map), 3L)
  expect_equal(ext_map[["x-nr-request-id"]], "req_1")
  expect_equal(ext_map[["x-nr-trace-id"]], "tr_1")
  expect_equal(ext_map[["x-nr-session-id"]], "sess_1")

  # Trace context injection
  injected <- nrouter_with_trace_context(list(keep = "yes"), trace_id = "tr_2", session_id = "sess_2")
  expect_equal(injected$keep, "yes")
  expect_equal(injected[["x-nr-trace-id"]], "tr_2")
  expect_equal(injected[["x-nr-session-id"]], "sess_2")

  expect_error(
    nrouter_with_trace_context(list(), trace_id = "injected\r\ntrace"),
    class = "nrouter_configuration_error"
  )
})



test_that("parses funding_source and allowance_reset", {
  meta <- nrouter_meta(list(
    "x-nr-funding-source" = "allowance",
    "x-nr-allowance-reset" = "86400"
  ))
  expect_equal(meta$funding_source, "allowance")
  expect_equal(meta$allowance_reset, 86400)
})

test_that("parses compression, routing, and attempts headers", {
  meta <- nrouter_meta(list(
    "x-nr-compression" = "applied",
    "x-nr-routing"     = "fallback:1",
    "x-nr-attempts"    = "2"
  ))
  expect_equal(meta$compression, "applied")
  expect_equal(meta$routing, "fallback:1")
  expect_equal(meta$attempts, 2)

  empty_meta <- nrouter_meta(list())
  expect_null(empty_meta$compression)
  expect_null(empty_meta$routing)
  expect_null(empty_meta$attempts)

  for (hostile in c("not-an-int", "1.5", "-1", "")) {
    expect_null(nrouter_meta(list("x-nr-attempts" = hostile))$attempts, info = hostile)
  }
})

test_that("plan limits map to credit error", {
  err1 <- nrouter_condition(
    message = "msg",
    code = NULL,
    status = "402",
    limit_source = "plan_allowance_exhausted"
  )
  expect_s3_class(err1, "nrouter_credit_error")
  expect_equal(err1$code, "plan_allowance_exhausted")

  err2 <- nrouter_condition(
    message = "msg",
    code = NULL,
    status = "402",
    limit_source = "plan_required"
  )
  expect_s3_class(err2, "nrouter_credit_error")
  expect_equal(err2$code, "plan_required")
})

test_that("tags and compress headers are sent and reject CRLF", {
  expect_error(
    nrouter_client(api_key = "sk-nrouter-test", tags = "tag\nbad"),
    class = "nrouter_configuration_error"
  )
  expect_error(
    nrouter_client(api_key = "sk-nrouter-test", compress = "comp\rbad"),
    class = "nrouter_configuration_error"
  )

  client <- nrouter_client(
    api_key = "sk-nrouter-test",
    tags = "env:prod,app:core",
    compress = "on"
  )
  hdrs <- nrouter_request_headers(client)
  expect_equal(hdrs[["x-nr-tags"]], "env:prod,app:core")
  expect_equal(hdrs[["x-nr-compress"]], "on")
  expect_equal(hdrs[["x-nr-client-language"]], "r")

  client_off <- nrouter_client(
    api_key = "sk-nrouter-test",
    compress = "off"
  )
  expect_equal(nrouter_request_headers(client_off)[["x-nr-compress"]], "off")
})

test_that("guardrail blocked error preserves guardrails and meta", {
  meta <- nrouter_meta(list(
    "x-nr-request-id" = "req_guard_1",
    "x-nr-guardrails" = "blocked"
  ))
  err <- nrouter_condition(
    message = "Request blocked by safety policy",
    status = 400,
    meta = meta
  )

  expect_s3_class(err, "nrouter_guardrail_blocked_error")
  expect_equal(err$guardrails, "blocked")
  expect_equal(err$request_id, "req_guard_1")
  expect_equal(err$meta$request_id, "req_guard_1")
  expect_true(grepl("guardrails=blocked", nrouter_format_error(err)))
})

test_that("response meta cache_age_seconds and is_priced work as properties and functions", {
  meta_priced <- nrouter_meta(list(
    "x-nr-request-cost" = "0.0025",
    "x-nr-cost-status" = "exact",
    "x-nr-response-cache-age" = "42"
  ))
  expect_true(meta_priced$is_priced)
  expect_true(nrouter_is_priced(meta_priced))
  expect_equal(meta_priced$cache_age_seconds, 42)
  expect_equal(nrouter_cache_age_seconds(meta_priced), 42)

  meta_byok <- nrouter_meta(list(
    "x-nr-request-cost" = "0",
    "x-nr-cost-status" = "byok"
  ))
  expect_false(meta_byok$is_priced)
  expect_false(nrouter_is_priced(meta_byok))

  meta_unpriced <- nrouter_meta(list())
  expect_false(meta_unpriced$is_priced)
  expect_false(nrouter_is_priced(meta_unpriced))
  expect_equal(meta_unpriced$cache_age_seconds, 0)
  expect_equal(nrouter_cache_age_seconds(meta_unpriced), 0)
})

test_that("nrouter_model rejects traversal and injection before network IO", {
  client <- nrouter_client(api_key = "sk-nrouter-test", base_url = "http://127.0.0.1:1/v1")
  bad_ids <- c(
    "",
    "  ",
    ".",
    "..",
    "/openai/gpt-5.4-nano",
    "openai/gpt-5.4-nano/",
    "openai//gpt-5.4-nano",
    "openai/ /gpt-5.4-nano",
    "openai/../secret",
    "openai/%2e%2e/admin",
    "openai/%2E%2E/admin",
    "%2e",
    "%2e%2e",
    "openai/%2f/admin",
    "openai%2f..%2fadmin",
    "openai\\secret",
    "openai/%5c../admin",
    "openai/gpt?x=1",
    "openai/gpt%3Fx=1",
    "openai/gpt#frag",
    "openai/gpt%23frag",
    "openai/gpt\n",
    "openai/gpt%00"
  )
  for (bad in bad_ids) {
    expect_error(
      nrouter:::nrouter_endpoint_path("model", bad),
      class = "nrouter_configuration_error"
    )
    expect_error(
      nrouter_model(client, bad),
      class = "nrouter_configuration_error"
    )
  }
  expect_equal(
    nrouter:::nrouter_endpoint_path("model", "gpt-5.4-nano"),
    "/models/gpt-5.4-nano"
  )
  expect_equal(
    nrouter:::nrouter_endpoint_path("model", "openai/gpt-5.4-nano"),
    "/models/openai/gpt-5.4-nano"
  )
})

test_that("nrouter_is_cache_bypass handles bypass, hit, and miss", {
  hit <- nrouter_meta(list("x-nr-response-cache" = "hit", "x-nr-response-cache-age" = "15"))
  expect_true(nrouter_is_cache_hit(hit))
  expect_false(nrouter_is_cache_miss(hit))
  expect_false(nrouter_is_cache_bypass(hit))
  expect_equal(nrouter_cache_age_seconds(hit), 15)

  miss <- nrouter_meta(list("x-nr-response-cache" = "miss"))
  expect_false(nrouter_is_cache_hit(miss))
  expect_true(nrouter_is_cache_miss(miss))
  expect_false(nrouter_is_cache_bypass(miss))

  bypass <- nrouter_meta(list("x-nr-response-cache" = "bypass"))
  expect_equal(bypass$response_cache, "bypass")
  expect_true(nrouter_is_cache_bypass(bypass))
  expect_false(nrouter_is_cache_hit(bypass))
  expect_false(nrouter_is_cache_miss(bypass))
  expect_null(bypass$response_cache_age)
  expect_equal(nrouter_cache_age_seconds(bypass), 0)
})

test_that("nrouter_build_extra_body maps all 10 extra_body_fields and validates inputs", {
  extra <- nrouter_build_extra_body(
    prompt_template_id = "tpl-1",
    prompt_version_id = "ver-1",
    prompt_variables = list(user = "alice"),
    web_search = TRUE,
    cache = FALSE,
    fallbacks = c("openai/gpt-5.4-nano"),
    optimize = "cost",
    cost_band = "low",
    guardrails = c("pii-block"),
    host = "azure"
  )
  expect_equal(extra$nrouter_prompt_template_id, "tpl-1")
  expect_equal(extra$nrouter_prompt_version_id, "ver-1")
  expect_equal(extra$nrouter_prompt_variables, list(user = "alice"))
  expect_identical(extra$nrouter_web_search, TRUE)
  expect_identical(extra$nrouter_cache, FALSE)
  expect_equal(extra$nrouter_fallbacks, list("openai/gpt-5.4-nano"))
  expect_equal(extra$nrouter_optimize, "cost")
  expect_equal(extra$nrouter_cost_band, "low")
  expect_equal(extra$nrouter_guardrails, list("pii-block"))
  expect_equal(extra$nrouter_host, "azure")

  expect_null(nrouter_build_extra_body(cache = TRUE)$nrouter_cache)
  expect_error(nrouter_build_extra_body(optimize = "turbo"), class = "nrouter_configuration_error")
  expect_error(nrouter_build_extra_body(cost_band = "ultra"), class = "nrouter_configuration_error")
  expect_error(nrouter_build_extra_body(prompt_version_id = "v1"), class = "nrouter_configuration_error")
  expect_error(nrouter_vet_extra(list(organization_id = "org_1")), class = "nrouter_configuration_error")
})

test_that("NROUTER_GUARDRAIL_STATUS closed 7 tokens and guardrail error codes classify accurately", {
  expect_equal(
    unname(NROUTER_GUARDRAIL_STATUS),
    c("none", "monitor", "redacted", "pass", "partial", "blocked", "unavailable")
  )
  for (token in unname(NROUTER_GUARDRAIL_STATUS)) {
    meta <- nrouter_meta(list("x-nr-guardrails" = token))
    expect_equal(meta$guardrails, token)
  }
  expect_null(nrouter_meta(list())$guardrails)

  not_found <- nrouter_error_from_payload(
    400L,
    list(error = list(message = 'guardrail "missing" is not owned by this organization', code = "guardrail_not_found")),
    nrouter_meta(list())
  )
  expect_s3_class(not_found, "nrouter_request_error")
  expect_equal(not_found$code, "guardrail_not_found")
  expect_false(nrouter_is_retryable(not_found))

  misconfigured <- nrouter_error_from_payload(
    422L,
    list(error = list(message = "guardrail rule is misconfigured", code = "guardrail_misconfigured")),
    nrouter_meta(list())
  )
  expect_s3_class(misconfigured, "nrouter_request_error")
  expect_false(nrouter_is_retryable(misconfigured))

  blocked <- nrouter_error_from_payload(
    400L,
    list(error = list(message = "request blocked by a guardrail", code = "guardrail_blocked")),
    nrouter_meta(list("x-nr-guardrails" = NROUTER_GUARDRAIL_STATUS[["blocked"]]))
  )
  expect_s3_class(blocked, "nrouter_guardrail_blocked_error")
  expect_equal(blocked$guardrails, "blocked")
  expect_false(nrouter_is_retryable(blocked))

  unavailable <- nrouter_error_from_payload(
    503L,
    list(error = list(message = "guardrail check temporarily unavailable", code = "service_unavailable")),
    nrouter_meta(list("x-nr-guardrails" = NROUTER_GUARDRAIL_STATUS[["unavailable"]]))
  )
  expect_s3_class(unavailable, "nrouter_service_error")
  expect_equal(unavailable$guardrails, "unavailable")
  expect_true(nrouter_is_retryable(unavailable))
})

test_that("NROUTER_COMPRESSION_STATUS closed 4 tokens parse case-sensitively", {
  expect_equal(
    unname(NROUTER_COMPRESSION_STATUS),
    c("applied", "not_requested", "off", "skipped")
  )
  for (token in unname(NROUTER_COMPRESSION_STATUS)) {
    meta <- nrouter_meta(list("x-nr-compression" = token))
    expect_equal(meta$compression, token)
    expect_equal(nrouter_parse_compression_status(meta$compression), token)
  }
  expect_null(nrouter_parse_compression_status("Applied"))
  expect_null(nrouter_parse_compression_status("unknown"))
  expect_null(nrouter_parse_compression_status(NULL))
  expect_null(nrouter_meta(list())$compression)
})

test_that("Q22 12 new spec codes, retry safety, cost guards, strict HTTP-date, redaction, and nrouter_tags", {
  cases <- list(
    list(code = "body_too_large", status = 502L, cls = "nrouter_other_error", retry = FALSE),
    list(code = "company_sign_in_required", status = 401L, cls = "nrouter_authentication_error", retry = FALSE),
    list(code = "context_ceiling_missing", status = 400L, cls = "nrouter_request_error", retry = FALSE),
    list(code = "key_blocked", status = 401L, cls = "nrouter_authentication_error", retry = FALSE),
    list(code = "key_model_not_allowed", status = 403L, cls = "nrouter_other_error", retry = FALSE),
    list(code = "max_output_tokens_too_small", status = 400L, cls = "nrouter_request_error", retry = FALSE),
    list(code = "not_found", status = 404L, cls = "nrouter_other_error", retry = FALSE),
    list(code = "org_web_search_disabled", status = 403L, cls = "nrouter_other_error", retry = FALSE),
    list(code = "payload_too_large", status = 413L, cls = "nrouter_request_error", retry = FALSE),
    list(code = "platform_maintenance", status = 503L, cls = "nrouter_service_error", retry = TRUE),
    list(code = "timeout", status = 504L, cls = "nrouter_other_error", retry = FALSE),
    list(code = "upstream_error", status = 502L, cls = "nrouter_service_error", retry = TRUE),
    list(code = "waf_body_read_timeout", status = 408L, cls = "nrouter_request_error", retry = FALSE)
  )
  for (tc in cases) {
    cond <- nrouter_condition("msg", code = tc$code, status = tc$status)
    expect_s3_class(cond, tc$cls)
    expect_identical(nrouter_is_retryable(cond), tc$retry, info = tc$code)
  }

  # Cost safety (Rule #28) & integer token/cache-age parsing
  for (bad in c("NaN", "Inf", "-Inf", "-0.01", "1e-999")) {
    meta <- nrouter_meta(list(
      "x-nr-request-cost" = bad,
      "x-nr-cost-status" = "exact",
      "x-nr-input-tokens" = "12.5",
      "x-nr-response-cache-age" = "3.7"
    ))
    expect_null(meta$cost, info = bad)
    expect_false(meta$is_priced, info = bad)
    expect_null(meta$input_tokens)
    expect_null(meta$response_cache_age)
  }

  # Strict Retry-After HTTP-date parsing (no lenient fallback hot-loop)
  expect_null(nrouter_parse_retry_after("12.5"))
  expect_null(nrouter_parse_retry_after("2020-01-01"))
  expect_null(nrouter_parse_retry_after("not-a-date"))

  # Redaction without trailing \b misses trailing _ / -
  expect_equal(nrouter_redact_keys("bad key sk-abcdef_!"), "bad key sk-***!")
  expect_equal(nrouter_redact_keys("bad key sk-123456-!"), "bad key sk-***!")

  # nrouter_tags option builder
  extra <- nrouter_build_extra_body(tags = list(env = "prod"))
  expect_equal(extra$nrouter_tags, list(env = "prod"))
  expect_error(nrouter_build_extra_body(tags = setNames(as.list(rep("v", 17)), paste0("k", 1:17))))
})
