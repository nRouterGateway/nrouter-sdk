test_that("nrouter_redact_keys masks Bearer tokens, JWTs, and API keys idempotently", {
  jwt <- "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
  raw <- paste0(
    "Authorization: Bearer abcDEF_123.456~+/== ",
    "alt=bearer lowercase_token_99 ",
    "jwt=", jwt, " ",
    "key=sk-nrouter-SECRET123456 ",
    "upstream=sk-UPSTREAM987654"
  )

  redacted <- nrouter_redact_keys(raw)
  expect_false(grepl("abcDEF_123", redacted, fixed = TRUE))
  expect_false(grepl("lowercase_token_99", redacted, fixed = TRUE))
  expect_false(grepl("eyJhbGciOi", redacted, fixed = TRUE))
  expect_false(grepl("SECRET123456", redacted, fixed = TRUE))
  expect_false(grepl("UPSTREAM987654", redacted, fixed = TRUE))

  expect_true(grepl("Authorization: Bearer [REDACTED]", redacted, fixed = TRUE))
  expect_true(grepl("alt=Bearer [REDACTED]", redacted, fixed = TRUE))
  expect_true(grepl("jwt=[REDACTED_JWT]", redacted, fixed = TRUE))
  expect_true(grepl("key=sk-nrouter-***", redacted, fixed = TRUE))
  expect_true(grepl("upstream=sk-***", redacted, fixed = TRUE))

  expect_equal(nrouter_redact_keys(redacted), redacted)
})

test_that("conditions redact at construction and format_error includes auth_reason", {
  jwt <- "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
  raw <- paste0("Bearer secretToken_99 jwt=", jwt, " key=sk-nrouter-SECRET123456")

  conds <- list(
    nrouter_condition(
      message = raw,
      code = "invalid_api_key",
      status = 401,
      auth_reason = "key_blocked"
    ),
    nrouter_configuration_condition(raw),
    nrouter_transport_condition(raw)
  )

  for (cnd in conds) {
    msg <- conditionMessage(cnd)
    expect_false(grepl("secretToken_99", msg, fixed = TRUE))
    expect_false(grepl("eyJhbGciOi", msg, fixed = TRUE))
    expect_false(grepl("SECRET123456", msg, fixed = TRUE))
    expect_true(grepl("Bearer [REDACTED]", msg, fixed = TRUE))
    expect_true(grepl("[REDACTED_JWT]", msg, fixed = TRUE))
    expect_true(grepl("sk-nrouter-***", msg, fixed = TRUE))
  }

  formatted <- nrouter_format_error(conds[[1]])
  expect_true(grepl("auth_reason=key_blocked", formatted, fixed = TRUE))
  expect_false(grepl("secretToken_99", formatted, fixed = TRUE))
  expect_false(grepl("eyJhbGciOi", formatted, fixed = TRUE))
})
