import 'errors.dart';

/// Closed-set wire tokens for the `x-nr-guardrails` response header.
abstract final class GuardrailStatus {
  static const String none = 'none';
  static const String monitor = 'monitor';
  static const String redacted = 'redacted';
  static const String pass = 'pass';
  static const String partial = 'partial';
  static const String blocked = 'blocked';
  static const String unavailable = 'unavailable';

  static const List<String> values = [
    none,
    monitor,
    redacted,
    pass,
    partial,
    blocked,
    unavailable,
  ];
}

/// Closed-set wire tokens for the `x-nr-compression` response header.
abstract final class CompressionStatus {
  static const String applied = 'applied';
  static const String notRequested = 'not_requested';
  static const String off = 'off';
  static const String skipped = 'skipped';

  static const List<String> values = [
    applied,
    notRequested,
    off,
    skipped,
  ];

  /// Exact case-sensitive wire parser; returns null for absent or unknown tokens.
  static String? parse(String? value) {
    if (value == null) return null;
    return values.contains(value) ? value : null;
  }
}

/// Canonical per-request trace detail cap tokens for `x-nr-trace` and `x-nr-trace-stages`.
abstract final class TraceLevel {
  static const String off = 'off';
  static const String stages = 'stages';
  static const String verbose = 'verbose';

  static const List<String> values = [off, stages, verbose];

  /// Exact case-sensitive wire parser; returns null for absent or unknown canonical tokens.
  static String? parse(String? value) {
    if (value == null) return null;
    return values.contains(value) ? value : null;
  }
}

/// Per-request metadata carried on the `x-nr-*` response headers.
///
/// Every field is nullable on purpose. The gateway omits a header rather than
/// sending a placeholder, and the two omissions that matter most are
/// `x-nr-request-cost` — ABSENT when the model is unpriced, never `0` — and
/// `x-nr-limit-source`, absent when nothing measured a refusal.
class NRouterResponseMeta {
  const NRouterResponseMeta({
    this.requestId,
    this.latencyMs,
    this.traceId,
    this.cost,
    this.costStatus,
    this.model,
    this.host,
    this.inputTokens,
    this.outputTokens,
    this.totalTokens,
    this.cacheReadTokens,
    this.cacheWriteTokens,
    this.limitSource,
    this.budgetWarning,
    this.guardrails,
    this.authReason,
    this.responseCache,
    this.responseCacheAge,
    this.compression,
    this.routing,
    this.attempts,
    this.intent,
    this.fundingSource,
    this.byokFallback,
    this.potFallback,
    this.allowanceReset,
    this.modelDeprecated,
    this.deprecationNotice,
  });

  /// Present on every response; the join key for a spend row or a log line.
  final String? requestId;

  /// Milliseconds the gateway measured from edge arrival to response headers
  /// ready.
  ///
  /// TIME TO HEADERS, not time to the last byte: on a streamed response the
  /// headers are ready before the first token, so this is never a
  /// total-generation figure.
  final int? latencyMs;

  /// The gateway's own OpenTelemetry root trace id, `null` when no valid trace exists.
  ///
  /// The gateway strips and never adopts an inbound caller `x-nr-trace-id` and
  /// always emits its own root trace id on responses.
  final String? traceId;

  /// Exact USD cost. `null` when unpriced — rendering that as `0` would report
  /// a free request, which no enabled model is.
  final double? cost;

  /// `exact`, `unpriced`, `byok`, or `pending` (a stream: the cost arrives in the final usage chunk).
  final String? costStatus;

  final String? model;

  /// Lowercase key of the host that served the request (`x-nr-host`, e.g.
  /// `azure`, `bedrock`, `google`, `deepinfra`); `null` on pre-provider refusals.
  final String? host;
  final int? inputTokens;
  final int? outputTokens;
  final int? totalTokens;
  final int? cacheReadTokens;
  final int? cacheWriteTokens;

  /// On a 429, which limit measured the refusal.
  final String? limitSource;

  /// Set when this request crossed a soft budget you configured; it still
  /// served. `<scope> soft_budget <spend>/<ceiling>`, e.g.
  /// `org soft_budget 80.00/100.00`.
  final String? budgetWarning;

  /// Posture of the PRE-CALL guardrail chain: `none`, `monitor`, `redacted`,
  /// `pass`, `partial`, `blocked` or `unavailable`, matched exactly and
  /// case-sensitively. `redacted` means an enforcing chain REWROTE part of the
  /// prompt before the provider saw it and the request then served; `partial`
  /// means only that some content went uninspected, never that anything was
  /// rewritten.
  ///
  /// `null` means the gateway made NO guardrail claim about this response —
  /// never "no guardrail applied", which is the explicit `none`. Posture only
  /// by design: policy name, policy id, detector family, rule count and (for
  /// `partial`) which channel went uninspected are deliberately withheld.
  final String? guardrails;

  /// On a 401, the gateway's stable reason.
  final String? authReason;

  /// `hit`, `miss`, or `bypass`; absent when the response cache did not participate.
  final String? responseCache;

  /// Age in seconds of a response-cache hit.
  final int? responseCacheAge;

  /// Prompt compression outcome for this request: applied, not_requested, off, or skipped.
  final String? compression;

  /// Which chain entry answered: direct for the first entry, fallback:<n> for the entry n fallbacks deep. Absent on cache hits and refusals.
  final String? routing;

  /// Provider calls made for this request, retries and failovers alike. Absent on cache hits and refusals.
  final int? attempts;

  /// The top intent category evaluated by the preflight chain, if intent routing was requested.
  final String? intent;

  /// How this response was funded.
  final String? fundingSource;
  /// Why a saved provider key attempt fell back to prepaid credits when BYOK
  /// credit fallback is enabled (e.g. `credential_rejected`, `rate_limited`,
  /// `plan_inactive`); `null` on every other response.
  final String? byokFallback;
  /// Why promo/hack credit did not fund a request charged to prepaid credits
  /// under the organization's paid fallback (e.g. `pot_empty`, `window_day`);
  /// `null` on every other response.
  final String? potFallback;
  /// When the current usage allowance resets.
  final int? allowanceReset;
  /// True when the served model carries a retirement date in the gateway catalog.
  final bool? modelDeprecated;
  /// Human-readable retirement warning when `x-nr-model-deprecated` is `true`.
  final String? deprecationNotice;

  /// Every header this SDK reads, exactly as the spec names them.
  static const List<String> headerNames = [
    'x-nr-request-id',
    'x-nr-latency-ms',
    'x-nr-trace-id',
    'x-nr-request-cost',
    'x-nr-cost-status',
    'x-nr-model',
    'x-nr-host',
    'x-nr-input-tokens',
    'x-nr-output-tokens',
    'x-nr-total-tokens',
    'x-nr-cache-read-tokens',
    'x-nr-cache-write-tokens',
    'x-nr-limit-source',
    'x-nr-budget-warning',
    'x-nr-guardrails',
    'x-nr-auth-reason',
    'x-nr-response-cache',
    'x-nr-response-cache-age',
    'x-nr-compression',
    'x-nr-routing',
    'x-nr-attempts',
    'x-nr-intent',
    'x-nr-funding-source',
    'x-nr-byok-fallback',
    'x-nr-pot-fallback',
    'x-nr-allowance-reset',
    'x-nr-model-deprecated',
    'x-nr-deprecation-notice',
  ];

  /// Parse from a header map keyed by lowercase name.
  ///
  /// An unparseable numeric header stays `null` rather than defaulting: a zero
  /// here would be indistinguishable from a real zero.
  factory NRouterResponseMeta.fromHeaders(Map<String, String> headers) {
    String? get(String name) => headers[name];
    int? asInt(String name) => int.tryParse(get(name) ?? '');
    bool? asBool(String name) {
      final raw = get(name)?.trim();
      if (raw == 'true') return true;
      if (raw == 'false') return false;
      return null;
    }
    final rawCost = get('x-nr-request-cost');

    return NRouterResponseMeta(
      requestId: get('x-nr-request-id'),
      // asInt, not a raw read: the gateway sends whole milliseconds, so a
      // fractional or garbage value is a mangled header rather than a latency
      // a caller should chart.
      latencyMs: asInt('x-nr-latency-ms'),
      traceId: get('x-nr-trace-id'),
      cost: _parseMoney(rawCost),
      costStatus: get('x-nr-cost-status'),
      model: get('x-nr-model'),
      host: get('x-nr-host'),
      inputTokens: asInt('x-nr-input-tokens'),
      outputTokens: asInt('x-nr-output-tokens'),
      totalTokens: asInt('x-nr-total-tokens'),
      cacheReadTokens: asInt('x-nr-cache-read-tokens'),
      cacheWriteTokens: asInt('x-nr-cache-write-tokens'),
      limitSource: get('x-nr-limit-source'),
      budgetWarning: get('x-nr-budget-warning'),
      guardrails: get('x-nr-guardrails'),
      authReason: get('x-nr-auth-reason'),
      responseCache: get('x-nr-response-cache'),
      responseCacheAge: asInt('x-nr-response-cache-age'),
      compression: get('x-nr-compression'),
      routing: get('x-nr-routing'),
      attempts: asInt('x-nr-attempts'),
      intent: get('x-nr-intent'),
      fundingSource: get('x-nr-funding-source'),
      byokFallback: get('x-nr-byok-fallback'),
      potFallback: get('x-nr-pot-fallback'),
      allowanceReset: asInt('x-nr-allowance-reset'),
      modelDeprecated: asBool('x-nr-model-deprecated'),
      deprecationNotice: get('x-nr-deprecation-notice'),
    );
  }

  /// True when the gateway priced this request (`costStatus == 'exact'`).
  bool get isPriced =>
      cost != null && cost!.isFinite && cost! >= 0 && costStatus == 'exact';

  bool get isCacheHit => responseCache == 'hit';
  bool get isCacheMiss => responseCache == 'miss';
  bool get isCacheBypass => responseCache == 'bypass';
  int get cacheAgeSeconds => responseCacheAge ?? 0;

  /// Exact case-sensitive parsed value of `x-nr-compression`, or null if absent/unknown.
  String? get compressionStatus => CompressionStatus.parse(compression);

  BudgetWarningInfo? parseBudgetWarning() {
    final raw = budgetWarning?.trim();
    if (raw == null || raw.isEmpty) return null;
    final parts = raw.split(RegExp(r'\s+'));
    if (parts.length != 3 || parts[1] != 'soft_budget') return null;
    final scope = parts[0];
    final amounts = parts[2].split('/');
    if (amounts.length != 2) return null;
    final spend = double.tryParse(amounts[0]);
    final ceiling = double.tryParse(amounts[1]);
    if (spend == null || ceiling == null || spend < 0 || ceiling <= 0 || !spend.isFinite || !ceiling.isFinite) {
      return null;
    }
    return BudgetWarningInfo(scope: scope, spend: spend, ceiling: ceiling);
  }
}

final _unsignedDecimalRegex =
    RegExp(r'^[0-9]+(?:\.[0-9]+)?(?:[eE][-+]?[0-9]+)?$');
final _nonZeroDigitRegex = RegExp(r'[1-9]');

double? _parseMoney(String? raw) {
  if (raw == null) return null;
  final trimmed = raw.trim();
  if (trimmed.isEmpty || !_unsignedDecimalRegex.hasMatch(trimmed)) return null;
  final parsed = double.tryParse(trimmed);
  if (parsed == null || !parsed.isFinite || parsed < 0) return null;
  if (parsed == 0) {
    final expIdx = trimmed.indexOf(RegExp(r'[eE]'));
    final significand = expIdx >= 0 ? trimmed.substring(0, expIdx) : trimmed;
    if (_nonZeroDigitRegex.hasMatch(significand)) return null;
  }
  return parsed;
}

class BudgetWarningInfo {
  final String scope;
  final double spend;
  final double ceiling;

  const BudgetWarningInfo({
    required this.scope,
    required this.spend,
    required this.ceiling,
  });

  @override
  bool operator ==(Object other) =>
      identical(this, other) ||
      other is BudgetWarningInfo &&
          runtimeType == other.runtimeType &&
          scope == other.scope &&
          spend == other.spend &&
          ceiling == other.ceiling;

  @override
  int get hashCode => scope.hashCode ^ spend.hashCode ^ ceiling.hashCode;
}

/// Extract trace routing headers (e.g. `x-nr-request-id`) from response metadata.
Map<String, String> extractTraceHeaders(NRouterResponseMeta meta) {
  final out = <String, String>{};
  if (meta.requestId != null && meta.requestId!.isNotEmpty) {
    out['x-nr-request-id'] = meta.requestId!;
  }
  return out;
}

/// Extract trace routing headers from an arbitrary map of HTTP headers.
Map<String, String> extractTraceHeadersFromMap(Map<String, String> headers) {
  final out = <String, String>{};
  for (final entry in headers.entries) {
    final kl = entry.key.toLowerCase();
    if (kl == 'x-nr-request-id' || kl == 'x-nr-trace-id' || kl == 'x-nr-session-id') {
      out[kl] = entry.value;
    }
  }
  return out;
}

/// Inject trace context headers, validating that traceId and sessionId do not contain CRLF characters.
Map<String, String> withTraceContext(
  Map<String, String> headers, {
  String? traceId,
  String? sessionId,
}) {
  if (traceId != null && (traceId.contains('\r') || traceId.contains('\n'))) {
    throw NRouterConfigurationError('traceId must not contain CRLF characters');
  }
  if (sessionId != null && (sessionId.contains('\r') || sessionId.contains('\n'))) {
    throw NRouterConfigurationError('sessionId must not contain CRLF characters');
  }
  final out = <String, String>{};
  for (final entry in headers.entries) {
    if (!entry.value.contains('\r') && !entry.value.contains('\n')) {
      out[entry.key] = entry.value;
    }
  }
  if (traceId != null && traceId.isNotEmpty) {
    out['x-nr-trace-id'] = traceId;
  }
  if (sessionId != null && sessionId.isNotEmpty) {
    out['x-nr-session-id'] = sessionId;
  }
  return out;
}

