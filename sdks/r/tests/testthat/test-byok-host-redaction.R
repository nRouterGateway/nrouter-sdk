test_that("nrouter_meta parses x-nr-host", {
  expect_true("x-nr-host" %in% nrouter_header_names())
  meta <- nrouter_meta(list(
    "x-nr-request-id" = "req_host_r",
    "x-nr-host" = "google",
    "x-nr-cost-status" = "byok"
  ))
  expect_equal(meta$host, "google")
  expect_equal(meta$cost_status, "byok")
  expect_null(nrouter_meta(list())$host)
})

test_that("nrouter_format_host, nrouter_host_extra_body, and client host validate open lowercase keys", {
  for (valid in c("google", "azure", "deepinfra", "future-host_2")) {
    expect_equal(nrouter_format_host(valid), valid)
    expect_equal(nrouter_host_extra_body(valid), list(nrouter_host = valid))
    client <- nrouter_client(api_key = "sk-nrouter-test1234", host = valid)
    expect_equal(client$host, valid)
    hdrs <- nrouter_request_headers(client)
    expect_equal(hdrs[["x-nr-host"]], valid)
  }

  for (bad in c("", "Google", " google", "google\r\n", "google\n", "-google", "_google", "google/v1")) {
    expect_error(nrouter_format_host(bad), class = "nrouter_configuration_error")
    expect_error(nrouter_client(api_key = "sk-nrouter-test1234", host = bad), class = "nrouter_configuration_error")
  }
})

test_that("nrouter_redact_keys masks Meta LLM|* keys standalone and in Bearer idempotently", {
  meta_key <- "LLM|1234567890123456|AbCdEfGhIjKlMnOpQrStUvWxYz"
  raw <- paste0("meta=", meta_key, " auth=Bearer ", meta_key, " key=sk-nrouter-SECRET123456")
  redacted <- nrouter_redact_keys(raw)

  expect_false(grepl("1234567890123456", redacted, fixed = TRUE))
  expect_false(grepl("AbCdEfGhIjKlMnOpQrStUvWxYz", redacted, fixed = TRUE))
  expect_false(grepl("SECRET123456", redacted, fixed = TRUE))
  expect_true(grepl("meta=LLM|***", redacted, fixed = TRUE))
  expect_equal(redacted, nrouter_redact_keys(redacted))
})
