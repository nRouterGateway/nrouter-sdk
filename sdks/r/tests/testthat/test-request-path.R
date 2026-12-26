test_that("messages sends the real path, bearer key, JSON body, and reads metadata", {
  skip_if_not_installed("webfakes")
  skip_if_not(webfakes_available(), "webfakes background process not available")
  app <- webfakes::new_app()
  app$use(webfakes::mw_json())
  app$post("/v1/messages", function(req, res) {
    res$set_header("x-nr-request-id", "req_path")
    res$set_header("x-nr-request-cost", "0.00042")
    res$send_json(list(
      auth = req$get_header("Authorization"),
      model = req$json$model
    ))
  })
  process <- webfakes::new_app_process(app)
  on.exit(process$stop(), add = TRUE)
  client <- nrouter_client(
    api_key = "sk-nrouter-test",
    base_url = process$url("/v1")
  )

  result <- nrouter_messages(client, list(model = "claude-test", messages = list()))

  expect_equal(unname(unlist(result$body$auth)), "Bearer sk-nrouter-test")
  expect_equal(unname(unlist(result$body$model)), "claude-test")
  expect_equal(result$meta$request_id, "req_path")
  expect_equal(result$meta$cost, 0.00042)
})

test_that("multipart sends the named audio route, auth, and form content type", {
  skip_if_not_installed("webfakes")
  skip_if_not(webfakes_available(), "webfakes background process not available")
  app <- webfakes::new_app()
  app$post("/v1/audio/transcriptions", function(req, res) {
    res$set_header("x-nr-request-id", "req_audio")
    res$send_json(list(
      auth = req$get_header("Authorization"),
      content_type = req$get_header("Content-Type")
    ))
  })
  process <- webfakes::new_app_process(app)
  on.exit(process$stop(), add = TRUE)
  audio <- tempfile(fileext = ".mp3")
  on.exit(unlink(audio), add = TRUE)
  writeBin(charToRaw("fake-audio"), audio)
  client <- nrouter_client(
    api_key = "sk-nrouter-test",
    base_url = process$url("/v1")
  )

  result <- nrouter_audio_transcriptions(
    client,
    audio,
    fields = list(model = "whisper-test")
  )

  expect_equal(unname(unlist(result$body$auth)), "Bearer sk-nrouter-test")
  content_type <- unname(unlist(result$body$content_type))
  expect_true(startsWith(content_type, "multipart/form-data; boundary="))
  expect_equal(result$meta$request_id, "req_audio")
})

test_that("request sends client-language and trace routing headers", {
  skip_if_not_installed("webfakes")
  skip_if_not(webfakes_available(), "webfakes background process not available")
  app <- webfakes::new_app()
  app$use(webfakes::mw_json())
  app$post("/v1/chat/completions", function(req, res) {
    res$set_header("x-nr-request-id", "req_trace_test")
    res$send_json(list(
      lang = req$get_header("x-nr-client-language"),
      trace = req$get_header("x-nr-trace-id"),
      session = req$get_header("x-nr-session-id")
    ))
  })
  process <- webfakes::new_app_process(app)
  on.exit(process$stop(), add = TRUE)
  client <- nrouter_client(
    api_key = "sk-nrouter-test",
    base_url = process$url("/v1"),
    trace_id = "trace_wire_1",
    session_id = "session_wire_1"
  )

  result <- nrouter_chat_completions(client, list(model = "test-model"))

  expect_equal(unname(unlist(result$body$lang)), "r")
  expect_equal(unname(unlist(result$body$trace)), "trace_wire_1")
  expect_equal(unname(unlist(result$body$session)), "session_wire_1")
  expect_equal(result$meta$request_id, "req_trace_test")
})

# AUTO-55, COST-16, COST-50, AUTO-14, AUTO-70
test_that("chat_completions forwards nrouter_optimize strategies on the wire", {
  skip_if_not_installed("webfakes")
  skip_if_not(webfakes_available(), "webfakes background process not available")
  app <- webfakes::new_app()
  app$use(webfakes::mw_json())
  app$post("/v1/chat/completions", function(req, res) {
    mode <- req$json$nrouter_cost_band
    if (!is.null(mode) && identical(mode, "unsatisfiable")) {
      res$set_status(400L)
      res$set_header("x-nr-request-id", "req_cost_band_400")
      res$send_json(list(error = list(
        type = "invalid_request_error",
        code = "cost_band_unsatisfiable",
        message = "zero eligible models in low band"
      )), auto_unbox = TRUE)
      return()
    }
    if (!is.null(req$json$trigger_image_err) && isTRUE(req$json$trigger_image_err)) {
      res$set_status(400L)
      res$set_header("x-nr-request-id", "req_image_400")
      res$send_json(list(error = list(
        type = "invalid_request_error",
        code = "image_input_unsupported",
        message = "selected route does not support image input"
      )), auto_unbox = TRUE)
      return()
    }
    res$set_header("x-nr-request-id", "req_optimize_test")
    res$set_header("x-nr-model", "openai/gpt-4o-mini")
    res$set_header("x-nr-routing", paste0("auto:", req$json$nrouter_optimize))
    res$set_header("x-nr-funding-source", "credits")
    res$send_json(list(
      model = req$json$model,
      nrouter_optimize = req$json$nrouter_optimize,
      nrouter_cost_band = req$json$nrouter_cost_band,
      nrouter_fallbacks = req$json$nrouter_fallbacks
    ))
  })
  process <- webfakes::new_app_process(app)
  on.exit(process$stop(), add = TRUE)
  client <- nrouter_client(
    api_key = "sk-nrouter-test",
    base_url = process$url("/v1")
  )

  for (strategy in c("quality", "balanced", "cost")) {
    result <- nrouter_chat_completions(client, list(
      model = "nrouter/auto",
      messages = list(list(role = "user", content = "hello")),
      nrouter_optimize = strategy,
      nrouter_cost_band = "low",
      nrouter_fallbacks = list("openai/gpt-4o-mini", "anthropic/claude-3-5-haiku")
    ))
    expect_equal(unname(unlist(result$body$model)), "nrouter/auto")
    expect_equal(unname(unlist(result$body$nrouter_optimize)), strategy)
    expect_equal(unname(unlist(result$body$nrouter_cost_band)), "low")
    expect_equal(
      unname(unlist(result$body$nrouter_fallbacks)),
      c("openai/gpt-4o-mini", "anthropic/claude-3-5-haiku")
    )
    expect_equal(result$meta$model, "openai/gpt-4o-mini")
    expect_equal(result$meta$routing, paste0("auto:", strategy))
    expect_equal(result$meta$funding_source, "credits")
  }

  err_band <- tryCatch(
    {
      nrouter_chat_completions(client, list(
        model = "nrouter/auto",
        messages = list(list(role = "user", content = "hello")),
        nrouter_optimize = "cost",
        nrouter_cost_band = "unsatisfiable"
      ))
      NULL
    },
    error = function(e) e
  )
  expect_s3_class(err_band, "nrouter_request_error")
  expect_equal(err_band$code, "cost_band_unsatisfiable")
  expect_equal(err_band$status, 400L)
  expect_false(nrouter_is_retryable(err_band))

  err_img <- tryCatch(
    {
      nrouter_chat_completions(client, list(
        model = "nrouter/auto",
        messages = list(list(role = "user", content = "describe image")),
        nrouter_optimize = "quality",
        trigger_image_err = TRUE
      ))
      NULL
    },
    error = function(e) e
  )
  expect_s3_class(err_img, "nrouter_request_error")
  expect_equal(err_img$code, "image_input_unsupported")
  expect_equal(err_img$status, 400L)
  expect_false(nrouter_is_retryable(err_img))
})

test_that("nrouter_decision_request validates pre-egress invariants", {
  expect_error(
    nrouter_decision_request(
      model = "",
      input = "hello",
      questions = list(q = nrouter_noul_question("Check?"))
    ),
    class = "nrouter_configuration_error"
  )
  expect_error(
    nrouter_decision_request(
      model = "google/gemini-decision-1",
      input = "hello",
      state = list(turn = 1),
      questions = list(q = nrouter_noul_question("Check?"))
    ),
    class = "nrouter_configuration_error"
  )
  expect_error(
    nrouter_decision_request(
      model = "google/gemini-decision-1",
      input = "hello",
      questions = list(
        q = nrouter_choice_question("Route?", list(only_one = "desc"))
      )
    ),
    class = "nrouter_configuration_error"
  )
  expect_error(
    nrouter_decision_request(
      model = "google/gemini-decision-1",
      input = "hello",
      questions = list(
        q = nrouter_rubric_question("Score?", c("only one"))
      )
    ),
    class = "nrouter_configuration_error"
  )

  payload <- nrouter_decision_request(
    model = "google/gemini-decision-1",
    input = "Customer asks for refund after double charge",
    questions = list(
      escalate = nrouter_noul_question("Should we escalate?"),
      intent = nrouter_choice_question("Primary intent", list(refund = "Refund", support = "Support")),
      severity = nrouter_rubric_question("Severity", c("low", "medium", "high"))
    )
  )
  expect_equal(payload$model, "google/gemini-decision-1")
  expect_equal(payload$questions$escalate$type, "noul")
  expect_equal(payload$questions$intent$type, "choice")
  expect_equal(payload$questions$severity$type, "rubric")
})

test_that("nrouter_create_decision sends POST /v1/decisions and parses answers", {
  skip_if_not_installed("webfakes")
  skip_if_not(webfakes_available(), "webfakes background process not available")

  app <- webfakes::new_app()
  app$use(webfakes::mw_json())
  app$post("/v1/decisions", function(req, res) {
    res$set_header("content-type", "application/json")
    res$set_header("x-nr-request-id", "req_dec_r_1")
    res$send_json(list(
      id = "dec_r_1",
      object = "decision",
      model = "google/gemini-decision-1",
      answers = list(
        escalate = list(type = "noul", probability = 0.86, confidence = 0.72),
        intent = list(
          type = "choice",
          choice = "refund",
          probabilities = list(refund = 0.9, support = 0.1),
          confidence = 0.8
        ),
        severity = list(
          type = "rubric",
          score = 0.75,
          probabilities = list(low = 0.1, medium = 0.3, high = 0.6),
          confidence = 0.7
        )
      ),
      usage = list(input_tokens = 15, output_tokens = 0, total_tokens = 15)
    ), auto_unbox = TRUE)
  })
  process <- webfakes::new_app_process(app)
  on.exit(process$stop(), add = TRUE)

  client <- nrouter_client(
    api_key = "sk-nrouter-test",
    base_url = paste0(process$url(), "/v1")
  )
  req <- nrouter_decision_request(
    model = "google/gemini-decision-1",
    input = "Customer asks for refund after double charge",
    questions = list(
      escalate = nrouter_noul_question("Should we escalate?"),
      intent = nrouter_choice_question("Primary intent", list(refund = "Refund", support = "Support")),
      severity = nrouter_rubric_question("Severity", c("low", "medium", "high"))
    )
  )
  resp <- nrouter_create_decision(client, req)
  expect_equal(resp$body$object, "decision")
  expect_equal(resp$body$answers$intent$choice, "refund")
  expect_equal(resp$meta$request_id, "req_dec_r_1")
})

test_that("trace and trace_stages serialize x-nr-trace and x-nr-trace-stages headers", {
  skip_if_not_installed("webfakes")
  skip_if_not(webfakes_available(), "webfakes background process not available")
  expect_equal(NROUTER_TRACE_HEADER, "x-nr-trace")
  expect_equal(NROUTER_TRACE_STAGES_HEADER, "x-nr-trace-stages")
  expect_equal(unlist(NROUTER_TRACE_LEVEL, use.names = FALSE), c("off", "stages", "verbose"))

  app <- webfakes::new_app()
  app$get("/v1/models", function(req, res) {
    res$set_header("content-type", "application/json")
    res$send_json(list(
      trace = req$get_header("x-nr-trace"),
      trace_stages = req$get_header("x-nr-trace-stages")
    ), auto_unbox = TRUE)
  })
  process <- webfakes::new_app_process(app)
  on.exit(process$stop(), add = TRUE)

  client <- nrouter_client(
    api_key = "sk-nrouter-test",
    base_url = paste0(process$url(), "/v1"),
    trace = NROUTER_TRACE_LEVEL$STAGES,
    trace_stages = NROUTER_TRACE_LEVEL$OFF
  )
  expect_equal(client$trace, "stages")
  expect_equal(client$trace_stages, "off")
  result <- nrouter_models(client)
  expect_equal(unname(unlist(result$body$trace)), "stages")
  expect_equal(unname(unlist(result$body$trace_stages)), "off")

  expect_error(
    nrouter_client(api_key = "sk-nrouter-test", trace = "stages\r\nX-Inject: 1"),
    class = "nrouter_configuration_error"
  )
  expect_error(
    nrouter_client(api_key = "sk-nrouter-test", trace_stages = "invalid"),
    class = "nrouter_configuration_error"
  )
})
