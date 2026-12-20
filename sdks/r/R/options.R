#' Request extra-body option builders for nRouter
#'
#' Maps typed R arguments onto the closed set of gateway \code{extra_body_fields}.
#'
#' @name nrouter-options
NULL

WEB_SEARCH_FIELD <- "nrouter_web_search"
CACHE_FIELD <- "nrouter_cache"
FALLBACKS_FIELD <- "nrouter_fallbacks"
OPTIMIZE_FIELD <- "nrouter_optimize"
COST_BAND_FIELD <- "nrouter_cost_band"
GUARDRAILS_FIELD <- "nrouter_guardrails"
HOST_FIELD <- "nrouter_host"

#' Every gateway request-body field supported by this SDK
#' @export
NROUTER_EXTRA_BODY_FIELDS <- c(
  "nrouter_prompt_template_id",
  "nrouter_prompt_version_id",
  "nrouter_prompt_variables",
  WEB_SEARCH_FIELD,
  CACHE_FIELD,
  FALLBACKS_FIELD,
  OPTIMIZE_FIELD,
  COST_BAND_FIELD,
  GUARDRAILS_FIELD,
  HOST_FIELD
)

NROUTER_MAX_FALLBACKS <- 4L
NROUTER_MAX_GUARDRAILS <- 8L
NROUTER_OPTIMIZE_VALUES <- c("quality", "balanced", "cost")
NROUTER_COST_BAND_VALUES <- c("low", "mid", "high")
NROUTER_TENANCY_KEYS <- c("organizationid", "orgid", "teamid", "userid", "nrouterorg")

nrouter_normalize_option_names <- function(entries, field, ceiling) {
  if (!is.character(entries)) {
    stop(nrouter_configuration_condition(paste0(field, " must be a character vector.")))
  }
  out <- character(length(entries))
  for (i in seq_along(entries)) {
    entry <- entries[[i]]
    if (is.na(entry) || !nzchar(trimws(entry))) {
      stop(nrouter_configuration_condition(paste0(
        field, " contains an empty entry; every entry must be a non-empty name."
      )))
    }
    out[[i]] <- trimws(entry)
  }
  if (length(out) > ceiling) {
    stop(nrouter_configuration_condition(paste0(
      field, " carries ", length(out), " entries; the gateway accepts at most ", ceiling, "."
    )))
  }
  as.list(out)
}

#' Build an nRouter extra-body list from typed feature options
#'
#' @param prompt_template_id Optional prompt template UUID string.
#' @param prompt_version_id Optional prompt version UUID string (requires prompt_template_id).
#' @param prompt_variables Optional named list of template variables.
#' @param web_search Optional logical enabling/disabling built-in web search.
#' @param cache Optional logical; pass \code{FALSE} to bypass response cache (\code{nrouter_cache = FALSE}).
#' @param fallbacks Optional character vector of up to 4 fallback model IDs.
#' @param optimize Optional strategy for \code{nrouter/auto}: \code{"quality"}, \code{"balanced"}, or \code{"cost"}.
#' @param cost_band Optional cost band for cost-mode \code{nrouter/auto}: \code{"low"}, \code{"mid"}, or \code{"high"}.
#' @param guardrails Optional character vector of up to 8 add-only guardrail IDs or names.
#' @param host Optional lowercase host key (e.g. \code{"openai"}, \code{"azure"}, \code{"bedrock"}).
#' @return A named list containing the corresponding gateway \code{extra_body_fields}.
#' @export
nrouter_build_extra_body <- function(
  prompt_template_id = NULL,
  prompt_version_id = NULL,
  prompt_variables = NULL,
  web_search = NULL,
  cache = NULL,
  fallbacks = NULL,
  optimize = NULL,
  cost_band = NULL,
  guardrails = NULL,
  host = NULL
) {
  out <- list()

  trimmed_template <- ""
  if (!is.null(prompt_template_id)) {
    if (!is.character(prompt_template_id) || length(prompt_template_id) != 1L || is.na(prompt_template_id)) {
      stop(nrouter_configuration_condition("prompt_template_id must be a UUID string."))
    }
    trimmed_template <- trimws(prompt_template_id)
    if (nzchar(trimmed_template)) {
      out[[PROMPT_TEMPLATE_ID_FIELD]] <- prompt_template_id
    }
  }

  if (!is.null(prompt_version_id)) {
    if (!is.character(prompt_version_id) || length(prompt_version_id) != 1L || is.na(prompt_version_id)) {
      stop(nrouter_configuration_condition("prompt_version_id must be a UUID string."))
    }
    trimmed_version <- trimws(prompt_version_id)
    if (nzchar(trimmed_version)) {
      if (!nzchar(trimmed_template)) {
        stop(nrouter_configuration_condition(
          "prompt_version_id requires prompt_template_id; the gateway refuses nrouter_prompt_version_id without nrouter_prompt_template_id."
        ))
      }
      out[[PROMPT_VERSION_ID_FIELD]] <- trimmed_version
    }
  }

  if (!is.null(prompt_variables) && length(prompt_variables) > 0L) {
    out[[PROMPT_VARIABLES_FIELD]] <- as.list(prompt_variables)
  }

  if (!is.null(web_search)) {
    if (!is.logical(web_search) || length(web_search) != 1L || is.na(web_search)) {
      stop(nrouter_configuration_condition("web_search must be a single logical value."))
    }
    out[[WEB_SEARCH_FIELD]] <- web_search
  }

  if (!is.null(cache)) {
    if (!is.logical(cache) || length(cache) != 1L || is.na(cache)) {
      stop(nrouter_configuration_condition("cache must be a single logical value."))
    }
    if (identical(cache, FALSE)) {
      out[[CACHE_FIELD]] <- FALSE
    }
  }

  if (!is.null(fallbacks) && length(fallbacks) > 0L) {
    out[[FALLBACKS_FIELD]] <- nrouter_normalize_option_names(fallbacks, "fallbacks", NROUTER_MAX_FALLBACKS)
  }

  if (!is.null(optimize)) {
    if (!is.character(optimize) || length(optimize) != 1L || !(optimize %in% NROUTER_OPTIMIZE_VALUES)) {
      stop(nrouter_configuration_condition(
        'optimize must be "quality", "balanced", or "cost"; it maps onto nrouter_optimize and applies to nrouter/auto only.'
      ))
    }
    out[[OPTIMIZE_FIELD]] <- optimize
  }

  if (!is.null(cost_band)) {
    if (!is.character(cost_band) || length(cost_band) != 1L || !(cost_band %in% NROUTER_COST_BAND_VALUES)) {
      stop(nrouter_configuration_condition(
        'cost_band must be "low", "mid", or "high"; it maps onto nrouter_cost_band and applies to cost-mode nrouter/auto requests only.'
      ))
    }
    out[[COST_BAND_FIELD]] <- cost_band
  }

  if (!is.null(guardrails) && length(guardrails) > 0L) {
    out[[GUARDRAILS_FIELD]] <- nrouter_normalize_option_names(guardrails, "guardrails", NROUTER_MAX_GUARDRAILS)
  }

  if (!is.null(host)) {
    out[[HOST_FIELD]] <- nrouter_format_host(host)
  }

  out
}

#' Reject forbidden tenancy or prototype keys in an extra-body list
#'
#' @param extra Named list of extra request-body fields.
#' @return Invisible \code{TRUE} if valid; throws a configuration condition otherwise.
#' @export
nrouter_vet_extra <- function(extra) {
  if (is.null(extra) || length(extra) == 0L) {
    return(invisible(TRUE))
  }
  nms <- names(extra)
  if (is.null(nms)) {
    return(invisible(TRUE))
  }
  for (k in nms) {
    norm <- gsub("_", "", tolower(k), fixed = TRUE)
    if (norm %in% NROUTER_TENANCY_KEYS) {
      stop(nrouter_configuration_condition(paste0(
        'extra must not carry the tenancy field "', k,
        '". The gateway resolves organization, team, and user from the authenticated API key alone.'
      )))
    }
    if (identical(k, "__proto__")) {
      stop(nrouter_configuration_condition('extra must not carry a "__proto__" key.'))
    }
  }
  invisible(TRUE)
}
