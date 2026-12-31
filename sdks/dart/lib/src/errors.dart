import 'dart:math' show Random;

import 'meta.dart';

/// Why the gateway refused a request.
///
/// Subclasses map one-to-one to the `errors` block of
/// `spec/nrouter-sdk-spec.json`. The gateway's stable [NRouterErrorBody.code]
/// decides the type — not the HTTP status, which cannot separate
/// `invalid_request` from `guardrail_blocked` (both 400) nor
/// `rate_limit_exceeded` from `tpm_limit_exceeded` (both 429).
sealed class NRouterError implements Exception {
  const NRouterError(String message, [this.body]) : _rawMessage = message;

  final String _rawMessage;

  String get message => redactKeys(_rawMessage);

  /// The gateway payload, or `null` when the request never reached it.
  final NRouterErrorBody? body;

  /// On a 429: duration in whole seconds to wait before retrying.
  int? get retryAfter => body?.retryAfter;

  /// Request ID from gateway.
  String? get requestId => body?.requestId ?? body?.meta?.requestId;

  /// On a 429: limit source header.
  String? get limitSource => body?.limitSource ?? body?.meta?.limitSource;

  /// On a 401: auth reason.
  String? get authReason => body?.authReason ?? body?.meta?.authReason;

  /// On a guardrail refusal: 'blocked'.
  String? get guardrails => body?.guardrails ?? body?.meta?.guardrails;

  /// Full response metadata if available.
  NRouterResponseMeta? get meta => body?.meta;

  /// Classify a gateway refusal.
  ///
  /// Three signals, in order, because no single one is sufficient:
  ///
  /// 1. `code`, when present — the only thing separating `rate_limit_exceeded`
  ///    from `tpm_limit_exceeded`. The gateway's WAF and its upstream
  ///    passthrough send one.
  /// 2. status, otherwise. The gateway's main error path emits
  ///    `{"error":{"type","message"}}` with **no code at all**, so this is the
  ///    ordinary case, not the fallback it looks like.
  /// 3. the message, to split the two 400s. With no code the message is the
  ///    only signal present; calling every 400 a request error makes
  ///    [NRouterGuardrailBlockedError] unreachable and tells a caller to fix a
  ///    body that was never the problem.
  factory NRouterError.fromCode(NRouterErrorBody body) {
    switch (body.code) {
      case 'invalid_request':
      case 'input_too_large':
      case 'max_output_tokens_too_large':
      case 'max_output_tokens_too_small':
      case 'context_ceiling_missing':
      case 'payload_too_large':
      case 'fallback_not_allowed':
      case 'guardrail_not_found':
      case 'image_input_unsupported':
      case 'pot_route_feature_unsupported':
      case 'cost_band_unsatisfiable':
      case 'waf_method_not_allowed':
      case 'waf_uri_too_long':
      case 'waf_malformed_path':
      case 'waf_malformed_headers':
      case 'waf_ambiguous_length':
      case 'waf_headers_too_large':
      case 'waf_unsupported_media_type':
      case 'waf_body_too_large':
      case 'waf_body_too_complex':
      case 'waf_body_read_timeout':
        return (body.guardrails == 'blocked' || body.type == 'guardrail_blocked')
            ? NRouterGuardrailBlockedError(body)
            : NRouterRequestError(body);
      case 'guardrail_misconfigured':
        // A tenant guardrail rule that applies to the request cannot be
        // enforced (422): permanent until the rule is fixed, never retryable,
        // and never a content refusal.
        return NRouterRequestError(body);
      case 'guardrail_blocked':
        return NRouterGuardrailBlockedError(body);
      case 'invalid_api_key':
      case 'company_sign_in_required':
      case 'key_blocked':
      case 'byok_credential_rejected':
        return NRouterAuthenticationError(body);
      case 'insufficient_credits':
      case 'plan_allowance_exhausted':
      case 'plan_required':
      case 'insufficient_promo_credit':
      case 'insufficient_hack_credit':
      case 'byok_plan_required':
      case 'card_required':
        return NRouterCreditError(body);
      case 'budget_exceeded':
        return NRouterBudgetExceededError(body);
      case 'model_not_found':
        return NRouterNotFoundError(body);
      case 'rate_limit_exceeded':
      case 'tpm_limit_exceeded':
      case 'pot_spend_limit_exceeded':
      case 'byok_fair_use_exceeded':
      case 'repeated_failed_request':
        return NRouterRateLimitError(body);
      case 'credit_check_failed':
      case 'service_unavailable':
      case 'rate_limit_unavailable':
      case 'platform_maintenance':
      case 'upstream_error':
        return NRouterServiceError(body);
      case 'model_unavailable_in_region':
      case 'model_unavailable_for_organization':
      case 'organization_details_required':
      case 'nrouter_unavailable_in_region':
        return NRouterRegionUnavailableError(body);
      case 'model_denied_by_org':
      case 'model_denied_by_team':
      case 'model_denied_by_key':
      case 'model_not_on_key_host':
      case 'host_not_allowed_for_key':
      case 'key_model_not_allowed':
      case 'org_web_search_disabled':
      case 'not_found':
      case 'body_too_large':
      case 'timeout':
      case 'byok_credential_unavailable':
        // 403 policy/permission refusals, 404 non-model not_found, 409 BYOK
        // credential unavailable, 502 body_too_large, and 504 timeout: no
        // dedicated type, so NRouterOtherError carries the code and status.
        return NRouterOtherError(body);
      case null:
        if (body.type == 'guardrail_blocked') {
          return NRouterGuardrailBlockedError(body);
        }
        if (body.type == 'service_unavailable') {
          return NRouterServiceError(body);
        }
        switch (body.status) {
          case 400:
            return (body.guardrails == 'blocked' ||
                    body.message.toLowerCase().contains('guardrail'))
                ? NRouterGuardrailBlockedError(body)
                : NRouterRequestError(body);
          case 405:
          case 408:
          case 413:
          case 414:
          case 415:
          case 422:
          case 431:
            return NRouterRequestError(body);
          case 401:
            return NRouterAuthenticationError(body);
          case 403:
          case 409:
            // A permission or credential-state refusal with no code: the base type keeps the status.
            return NRouterOtherError(body);
          case 402:
            // The gateway's own wording is the only discriminator, and it is
            // stable: GatewayError::{BudgetExceeded, ScopedBudgetExceeded}
            // both start their Display with "budget". Their fix is the
            // OPPOSITE of a shortfall's — raise the budget, not top up.
            return body.message.trimLeft().toLowerCase().startsWith('budget')
                ? NRouterBudgetExceededError(body)
                : NRouterCreditError(body);
          case 404:
            // Scoped to MODELS. A 404 is also a missing video job or an
            // unknown MCP server; calling those `model_not_found` is a wrong
            // answer with a confident code.
            return body.message.toLowerCase().contains('model')
                ? NRouterNotFoundError(body)
                : NRouterOtherError(body);
          case 429:
            return NRouterRateLimitError(body);
          case 502:
          case 503:
            return NRouterServiceError(body);
          case 504:
            return NRouterOtherError(body);
          default:
            return NRouterOtherError(body);
        }
      default:
        // An unrecognised code is preserved, never forced into a neighbouring
        // type — guessing here tells a caller to retry something permanent.
        return NRouterOtherError(body);
    }
  }

  /// Whether retrying the identical request could plausibly succeed.
  ///
  /// False for every permanent 4xx and for HTTP 408/504/`body_too_large`:
  /// retrying there burns quota or risks double-billing.
  bool get isRetryable {
    final status = body?.status;
    final code = body?.code;
    if (status == 408 ||
        status == 504 ||
        code == 'body_too_large' ||
        code == 'repeated_failed_request' ||
        code == 'timeout' ||
        code == 'waf_body_read_timeout') {
      return false;
    }
    if (status == 425) return true;
    return this is NRouterRateLimitError ||
        this is NRouterServiceError ||
        this is NRouterTransportError;
  }

  @override
  String toString() {
    final code = body?.code;
    final raw = code != null ? '$message ($code)' : message;
    return redactKeys(raw);
  }
}

String _describe(NRouterErrorBody body) => body.message;

/// `invalid_request` (400) — invalid JSON or request shape.
final class NRouterRequestError extends NRouterError {
  NRouterRequestError(NRouterErrorBody body) : super(_describe(body), body);
}

/// `guardrail_blocked` (400) — a guardrail rule denied the request.
final class NRouterGuardrailBlockedError extends NRouterError {
  NRouterGuardrailBlockedError(NRouterErrorBody body)
      : super(_describe(body), body);
}

/// `invalid_api_key` (401) — virtual-key authentication refused.
final class NRouterAuthenticationError extends NRouterError {
  NRouterAuthenticationError(NRouterErrorBody body)
      : super(_describe(body), body);
}

/// `insufficient_credits` (402) — the credit reserve failed.
final class NRouterCreditError extends NRouterError {
  NRouterCreditError(NRouterErrorBody body) : super(_describe(body), body);
}

/// A BUDGET ceiling (402), not a shortfall.
///
/// Three conditions share 402 and two are budget ceilings, whose fix is the
/// OPPOSITE of a shortfall's: raise the budget, not top up.
final class NRouterBudgetExceededError extends NRouterError {
  NRouterBudgetExceededError(NRouterErrorBody body)
      : super(_describe(body), body);
}

/// A 403 about where a model, or nRouter itself, may be used. `body.code` names
/// which of the four. Never retryable.
final class NRouterRegionUnavailableError extends NRouterError {
  NRouterRegionUnavailableError(NRouterErrorBody body)
      : super(_describe(body), body);
}

/// `model_not_found` (404) — alias absent or invisible to this tenant.
final class NRouterNotFoundError extends NRouterError {
  NRouterNotFoundError(NRouterErrorBody body) : super(_describe(body), body);
}

/// `rate_limit_exceeded` / `tpm_limit_exceeded` (429).
final class NRouterRateLimitError extends NRouterError {
  NRouterRateLimitError(NRouterErrorBody body) : super(_describe(body), body);
}

/// `credit_check_failed` / `service_unavailable` (503).
final class NRouterServiceError extends NRouterError {
  NRouterServiceError(NRouterErrorBody body) : super(_describe(body), body);
}

/// A code this SDK version does not know. Deliberately not re-classified.
final class NRouterOtherError extends NRouterError {
  NRouterOtherError(NRouterErrorBody body) : super(_describe(body), body);
}

/// The request left this process and got no answer — DNS, TLS, a dropped
/// connection, a timeout. Retryable.
final class NRouterTransportError extends NRouterError {
  const NRouterTransportError(super.message);
}

/// The SDK refused before sending anything: no key, or a key that is not shaped
/// like an nRouter key.
///
/// Separate from [NRouterTransportError] on purpose. Both are raised locally,
/// but this one is PERMANENT — a caller retrying on [NRouterError.isRetryable]
/// would spin forever without ever making a request.
final class NRouterConfigurationError extends NRouterError {
  const NRouterConfigurationError(super.message);
}

/// The parsed gateway error payload plus the metadata worth acting on.
class NRouterErrorBody {
  const NRouterErrorBody({
    required String message,
    this.code,
    this.param,
    this.type,
    this.status,
    this.requestId,
    this.limitSource,
    this.authReason,
    this.retryAfter,
    this.guardrails,
    this.meta,
  }) : _rawMessage = message;

  final String _rawMessage;

  String get message => redactKeys(_rawMessage);
  final String? code;
  final String? param;
  final String? type;
  final int? status;
  final String? requestId;

  /// On a 429: which limit measured the refusal. Never guessed — absent means
  /// the gateway did not say, and a guess sends a customer to raise the wrong
  /// limit.
  final String? limitSource;

  /// On a 401: the gateway's stable reason, e.g. `key_route_not_allowed`.
  final String? authReason;

  /// On a 429: duration in whole seconds to wait before retrying.
  final int? retryAfter;

  /// On a guardrail refusal: 'blocked'.
  final String? guardrails;

  /// Full response metadata if available.
  final NRouterResponseMeta? meta;
}

final _metaKeyRegex = RegExp(r'LLM\|[A-Za-z0-9._|-]{8,}');
final _bearerRegex =
    RegExp(r'\bBearer\s+[A-Za-z0-9._~+/-]+=*', caseSensitive: false);
final _jwtRegex =
    RegExp(r'\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+');
final _nrouterKeyRegex = RegExp(r'\bsk-nrouter-[A-Za-z0-9._-]{4,}');
final _genericKeyRegex = RegExp(r'\bsk-[A-Za-z0-9._-]{6,}');

/// Redacts nRouter keys, provider API keys, Meta LLM|* keys, Bearer tokens, and JWTs to prevent credential leaks.
String redactKeys(String s) {
  var masked = s.replaceAll(_metaKeyRegex, 'LLM|***');
  masked = masked.replaceAll(_bearerRegex, 'Bearer [REDACTED]');
  masked = masked.replaceAll(_jwtRegex, '[REDACTED_JWT]');
  masked = masked.replaceAll(_nrouterKeyRegex, 'sk-nrouter-***');
  return masked.replaceAllMapped(_genericKeyRegex, (m) {
    final token = m.group(0)!;
    if (token.startsWith('sk-nrouter')) return token;
    return 'sk-***';
  });
}

/// Structured gateway error envelope.
class NRouterErrorEnvelope {
  const NRouterErrorEnvelope({
    this.code,
    this.message,
    this.param,
    this.type,
  });

  final String? code;
  final String? message;
  final String? param;
  final String? type;
}

/// Parses a gateway error JSON payload into a structured NRouterErrorEnvelope.
NRouterErrorEnvelope parseGatewayErrorEnvelope(Map<String, dynamic> raw) {
  final nested = raw['error'];
  final node = nested is Map<String, dynamic> ? nested : raw;
  final msg = node['message'] as String? ?? raw['message'] as String?;
  return NRouterErrorEnvelope(
    code: node['code'] as String? ?? raw['code'] as String?,
    message: msg != null ? redactKeys(msg) : null,
    param: node['param'] as String? ?? raw['param'] as String?,
    type: node['type'] as String? ?? raw['type'] as String?,
  );
}

String _toSnakeCase(String s) {
  final sb = StringBuffer();
  for (var i = 0; i < s.length; i++) {
    final c = s[i];
    if (i > 0 && c.toUpperCase() == c && c.toLowerCase() != c) {
      final prev = s[i - 1];
      if (prev.toLowerCase() == prev && prev.toUpperCase() != prev) {
        sb.write('_');
      }
    }
    sb.write(c.toLowerCase());
  }
  return sb.toString();
}

/// Formats an NRouterError into a human-readable, log-safe diagnostic string,
/// masking all API keys.
String formatNRouterError(NRouterError error) {
  final parts = <String>[];
  final rawName = error.runtimeType.toString();
  final kind = rawName.startsWith('NRouter') && rawName.endsWith('Error')
      ? rawName.substring(7, rawName.length - 5)
      : rawName;
  parts.add('[${_toSnakeCase(kind)}]');

  final b = error.body;
  if (b != null) {
    if (b.status != null) parts.add('HTTP ${b.status}');
    if (b.code != null) parts.add('code=${b.code}');
    if (b.param != null) parts.add('param=${b.param}');
    if (b.requestId != null) parts.add('requestId=${b.requestId}');
    if (b.limitSource != null) parts.add('limitSource=${b.limitSource}');
    if (b.guardrails != null) parts.add('guardrails=${b.guardrails}');
    if (b.retryAfter != null) parts.add('retryAfter=${b.retryAfter}s');
    parts.add(': ${redactKeys(b.message)}');
  } else {
    parts.add(': ${redactKeys(error.message)}');
  }
  return parts.join(' ');
}

/// Max Retry-After ceiling (24 hours).
const int maxRetryAfterSeconds = 86400;

final _jitterRandom = Random();

/// Parses an RFC 9110 Retry-After header value (delta-seconds or HTTP-date: IMF-fixdate, RFC 850, or asctime).
int? parseRetryAfter(String? raw, [DateTime? now]) {
  if (raw == null) return null;
  final trimmed = raw.trim();
  if (trimmed.isEmpty) return null;

  if (RegExp(r'^\d+$').hasMatch(trimmed)) {
    final delta = int.tryParse(trimmed);
    if (delta == null) return maxRetryAfterSeconds;
    return delta > maxRetryAfterSeconds ? maxRetryAfterSeconds : delta;
  }

  final current = (now ?? DateTime.now()).toUtc();
  final dt = _parseHttpDate(trimmed, current);
  if (dt != null) {
    final diffMs = dt.difference(current).inMilliseconds;
    if (diffMs <= 0) return 0;
    final seconds = (diffMs + 999) ~/ 1000;
    return seconds > maxRetryAfterSeconds ? maxRetryAfterSeconds : seconds;
  }
  return null;
}

const _httpMonths = <String, int>{
  'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'may': 5, 'jun': 6,
  'jul': 7, 'aug': 8, 'sep': 9, 'oct': 10, 'nov': 11, 'dec': 12,
};

DateTime? _strictUtcDate(
    int year, int month, int day, int hour, int min, int sec) {
  if (month < 1 || month > 12 || day < 1 || day > 31) return null;
  if (hour < 0 || hour > 23 || min < 0 || min > 59 || sec < 0 || sec > 59) {
    return null;
  }
  final dt = DateTime.utc(year, month, day, hour, min, sec);
  if (dt.year != year || dt.month != month || dt.day != day) return null;
  return dt;
}

final _imfDateRegex = RegExp(
  r'^(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun),\s+(\d{1,2})\s+([A-Za-z]{3})\s+(\d{4})\s+(\d{2}):(\d{2}):(\d{2})\s+(GMT|UTC|[+-]\d{4})$',
);
final _rfc850DateRegex = RegExp(
  r'^(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),\s+(\d{2})-([A-Za-z]{3})-(\d{2})\s+(\d{2}):(\d{2}):(\d{2})\s+(GMT|UTC)$',
);
final _asctimeDateRegex = RegExp(
  r'^(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\s+([A-Za-z]{3})\s+(\d{1,2})\s+(\d{2}):(\d{2}):(\d{2})\s+(\d{4})$',
);

DateTime? _parseHttpDate(String raw, DateTime now) {
  final imf = _imfDateRegex.firstMatch(raw);
  if (imf != null) {
    final day = int.tryParse(imf.group(1)!);
    final month = _httpMonths[imf.group(2)!.toLowerCase()];
    final year = int.tryParse(imf.group(3)!);
    final hour = int.tryParse(imf.group(4)!);
    final min = int.tryParse(imf.group(5)!);
    final sec = int.tryParse(imf.group(6)!);
    final tz = imf.group(7)!;
    if (day == null ||
        month == null ||
        year == null ||
        hour == null ||
        min == null ||
        sec == null) {
      return null;
    }
    final base = _strictUtcDate(year, month, day, hour, min, sec);
    if (base == null) return null;
    if (tz == 'GMT' || tz == 'UTC') return base;
    final sign = tz[0] == '-' ? -1 : 1;
    final offH = int.tryParse(tz.substring(1, 3));
    final offM = int.tryParse(tz.substring(3, 5));
    if (offH == null || offM == null || offH > 23 || offM > 59) return null;
    final offset = Duration(hours: offH, minutes: offM) * sign;
    return base.subtract(offset);
  }

  final rfc850 = _rfc850DateRegex.firstMatch(raw);
  if (rfc850 != null) {
    final day = int.tryParse(rfc850.group(1)!);
    final month = _httpMonths[rfc850.group(2)!.toLowerCase()];
    final yy = int.tryParse(rfc850.group(3)!);
    final hour = int.tryParse(rfc850.group(4)!);
    final min = int.tryParse(rfc850.group(5)!);
    final sec = int.tryParse(rfc850.group(6)!);
    if (day == null ||
        month == null ||
        yy == null ||
        hour == null ||
        min == null ||
        sec == null) {
      return null;
    }
    var year = (now.year ~/ 100) * 100 + yy;
    if (year - now.year > 50) {
      year -= 100;
    } else if (now.year - year >= 50) {
      year += 100;
    }
    return _strictUtcDate(year, month, day, hour, min, sec);
  }

  final asctime = _asctimeDateRegex.firstMatch(raw);
  if (asctime != null) {
    final month = _httpMonths[asctime.group(1)!.toLowerCase()];
    final day = int.tryParse(asctime.group(2)!);
    final hour = int.tryParse(asctime.group(3)!);
    final min = int.tryParse(asctime.group(4)!);
    final sec = int.tryParse(asctime.group(5)!);
    final year = int.tryParse(asctime.group(6)!);
    if (day == null ||
        month == null ||
        year == null ||
        hour == null ||
        min == null ||
        sec == null) {
      return null;
    }
    return _strictUtcDate(year, month, day, hour, min, sec);
  }

  return null;
}

/// Computes a bounded jittered exponential backoff duration.
Duration computeJitteredBackoff({
  required int attempt,
  Duration baseDelay = const Duration(milliseconds: 500),
  Duration maxDelay = const Duration(seconds: 30),
  int? retryAfterSeconds,
  double jitterFactor = 0.5,
}) {
  final safeAttempt = attempt.clamp(0, 30);
  final safeJitter = jitterFactor.clamp(0.0, 1.0);

  if (retryAfterSeconds != null && retryAfterSeconds > 0) {
    final boundedSeconds = retryAfterSeconds > maxRetryAfterSeconds
        ? maxRetryAfterSeconds
        : retryAfterSeconds;
    final retryMs = boundedSeconds * 1000;
    final mult = 1.0 + _jitterRandom.nextDouble() * safeJitter;
    final computedMs = (retryMs * mult).round();
    return Duration(milliseconds: computedMs < retryMs ? retryMs : computedMs);
  }

  final exponentialMs = baseDelay.inMilliseconds * (1 << safeAttempt);
  final boundedMs = exponentialMs > maxDelay.inMilliseconds ? maxDelay.inMilliseconds : exponentialMs;
  final mult = (1.0 - safeJitter) + _jitterRandom.nextDouble() * safeJitter;
  return Duration(milliseconds: (boundedMs * mult).round());
}

