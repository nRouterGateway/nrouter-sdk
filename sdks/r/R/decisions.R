#' Construct a typed noul (yes/no/probability) question for POST /v1/decisions
#'
#' @param instructions Natural-language question instructions.
#' @param criteria Optional named list/vector with at most 2 label overrides.
#' @return A named list representing a \code{noul} decision question.
#' @export
nrouter_noul_question <- function(instructions, criteria = NULL) {
  out <- list(type = "noul", instructions = instructions)
  if (!is.null(criteria)) {
    out$criteria <- criteria
  }
  out
}

#' Construct a typed choice question for POST /v1/decisions
#'
#' @param instructions Natural-language question instructions.
#' @param criteria Named list/character vector of 2..255 choice options.
#' @return A named list representing a \code{choice} decision question.
#' @export
nrouter_choice_question <- function(instructions, criteria) {
  list(type = "choice", instructions = instructions, criteria = criteria)
}

#' Construct a typed rubric question for POST /v1/decisions
#'
#' @param instructions Natural-language question instructions.
#' @param criteria Character vector/list of 2..255 ordered rubric level descriptions.
#' @return A named list representing a \code{rubric} decision question.
#' @export
nrouter_rubric_question <- function(instructions, criteria) {
  list(type = "rubric", instructions = instructions, criteria = as.list(criteria))
}

#' Build and validate a typed POST /v1/decisions request payload
#'
#' Refuses missing model, missing or simultaneous \code{input}/\code{state},
#' invalid question counts/keys, and malformed \code{noul}/\code{choice}/\code{rubric}
#' criteria pre-egress with \code{nrouter_configuration_error}.
#'
#' @param model Decision model id (e.g. \code{"google/gemini-decision-1"} or \code{"typesafe/jev"}).
#' @param questions Named list of typed questions from \code{nrouter_*_question()}.
#' @param input Input payload (string, named list, or multimodal parts list); mutually exclusive with \code{state}.
#' @param state Structured state payload; mutually exclusive with \code{input}.
#' @param user Optional end-user identifier.
#' @param metadata Optional named list of metadata pairs.
#' @param nrouter_host Optional routing host preference.
#' @param nrouter_guardrails Optional character vector/list of guardrail ids.
#' @return Validated named list suitable for \code{nrouter_decisions()}.
#' @export
nrouter_decision_request <- function(model,
                                     questions,
                                     input = NULL,
                                     state = NULL,
                                     user = NULL,
                                     metadata = NULL,
                                     nrouter_host = NULL,
                                     nrouter_guardrails = NULL) {
  if (!is.character(model) || length(model) != 1L || !nzchar(trimws(model))) {
    stop(nrouter_configuration_condition("decisions request requires a non-empty model"))
  }
  has_input <- !is.null(input)
  has_state <- !is.null(state)
  if (has_input == has_state) {
    stop(nrouter_configuration_condition(
      "decisions request requires exactly one of input or state (mutually exclusive)"
    ))
  }
  if (!is.list(questions) || length(questions) < 1L || length(questions) > 1000L) {
    stop(nrouter_configuration_condition(
      "decisions request questions must contain 1..1000 entries"
    ))
  }
  q_names <- names(questions)
  if (is.null(q_names) || any(!nzchar(q_names)) || any(nchar(q_names) > 128L)) {
    stop(nrouter_configuration_condition(
      "decision question keys must be 1..128 characters"
    ))
  }
  for (key in q_names) {
    q <- questions[[key]]
    if (!is.list(q) || !is.character(q$instructions) || !nzchar(trimws(q$instructions[[1L]]))) {
      stop(nrouter_configuration_condition(
        sprintf("decision question '%s' requires non-empty instructions", key)
      ))
    }
    qtype <- q$type
    if (identical(qtype, "noul")) {
      if (!is.null(q$criteria) && length(q$criteria) > 2L) {
        stop(nrouter_configuration_condition(
          sprintf("decision question '%s' (noul) criteria may have at most 2 keys", key)
        ))
      }
    } else if (identical(qtype, "choice")) {
      if (is.null(q$criteria) || length(q$criteria) < 2L || length(q$criteria) > 255L) {
        stop(nrouter_configuration_condition(
          sprintf("decision question '%s' (choice) must define 2..255 options", key)
        ))
      }
    } else if (identical(qtype, "rubric")) {
      if (is.null(q$criteria) || length(q$criteria) < 2L || length(q$criteria) > 255L) {
        stop(nrouter_configuration_condition(
          sprintf("decision question '%s' (rubric) must define 2..255 levels", key)
        ))
      }
      if (any(vapply(q$criteria, function(x) !is.character(x) || !nzchar(trimws(x)), logical(1L)))) {
        stop(nrouter_configuration_condition(
          sprintf("decision question '%s' (rubric) criteria entries must be non-empty", key)
        ))
      }
    } else {
      stop(nrouter_configuration_condition(
        sprintf("decision question '%s' has unsupported type '%s'", key, as.character(qtype))
      ))
    }
  }

  payload <- list(model = model, questions = questions)
  if (has_input) payload$input <- input
  if (has_state) payload$state <- state
  if (!is.null(user)) payload$user <- user
  if (!is.null(metadata)) payload$metadata <- metadata
  if (!is.null(nrouter_host)) payload$nrouter_host <- nrouter_host
  if (!is.null(nrouter_guardrails)) payload$nrouter_guardrails <- as.list(nrouter_guardrails)
  payload
}

#' Validate and send a typed POST /v1/decisions request
#'
#' @param client An \code{nrouter_client}.
#' @param request Validated payload or arguments from \code{nrouter_decision_request()}.
#' @return A list with \code{body}, \code{meta} and \code{status_code}.
#' @export
nrouter_create_decision <- function(client, request) {
  if (!is.list(request)) {
    stop(nrouter_configuration_condition("decisions request must be a named list"))
  }
  validated <- nrouter_decision_request(
    model = request$model,
    questions = request$questions,
    input = request$input,
    state = request$state,
    user = request$user,
    metadata = request$metadata,
    nrouter_host = request$nrouter_host,
    nrouter_guardrails = request$nrouter_guardrails
  )
  nrouter_decisions(client, validated)
}
