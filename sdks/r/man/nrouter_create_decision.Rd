% Generated for nrouter typed decisions helpers
\name{nrouter_create_decision}
\alias{nrouter_create_decision}
\alias{nrouter_decision_request}
\alias{nrouter_noul_question}
\alias{nrouter_choice_question}
\alias{nrouter_rubric_question}
\title{Typed helpers for POST /v1/decisions}
\usage{
nrouter_noul_question(instructions, criteria = NULL)

nrouter_choice_question(instructions, criteria)

nrouter_rubric_question(instructions, criteria)

nrouter_decision_request(
  model,
  questions,
  input = NULL,
  state = NULL,
  user = NULL,
  metadata = NULL,
  nrouter_host = NULL,
  nrouter_guardrails = NULL
)

nrouter_create_decision(client, request)
}
\arguments{
\item{instructions}{Natural-language question instructions.}

\item{criteria}{Type-specific closed-set criteria.}

\item{model}{Decision model id.}

\item{questions}{Named list of typed decision questions.}

\item{input}{Input payload (mutually exclusive with \code{state}).}

\item{state}{Structured state payload (mutually exclusive with \code{input}).}

\item{user}{Optional end-user identifier.}

\item{metadata}{Optional metadata pairs.}

\item{nrouter_host}{Optional routing host preference.}

\item{nrouter_guardrails}{Optional list/vector of guardrail ids.}

\item{client}{An \code{nrouter_client}.}

\item{request}{Validated payload list.}
}
\value{
Question or request payloads, or a response list with \code{body}, \code{meta}, and \code{status_code}.
}
\description{
Construct, validate pre-egress, and submit typed \code{noul}, \code{choice}, and \code{rubric} decisions to \code{POST /v1/decisions}.
}
