import 'dart:convert';

import 'package:http/http.dart' as http;

import 'decisions.dart';
import 'errors.dart';
import 'meta.dart';

/// A body paired with the metadata the gateway reported for it.
class NRouterResponse {
  const NRouterResponse({
    required this.body,
    required this.meta,
    required this.statusCode,
  });

  final Map<String, dynamic> body;
  final NRouterResponseMeta meta;
  final int statusCode;
}

/// One decoded server-sent event from a streaming text request.
class NRouterStreamChunk {
  const NRouterStreamChunk({
    required this.event,
    required this.delta,
    required this.data,
    required this.meta,
  });

  final String event;
  final String delta;
  final Map<String, dynamic> data;
  final NRouterResponseMeta meta;
}

/// Raw bytes paired with the metadata and status reported by the gateway.
typedef NRouterBinaryResponse = ({
  List<int> bytes,
  NRouterResponseMeta meta,
  int statusCode,
});

/// nRouter client — one API key for models across six provider clouds.
///
/// The gateway speaks the OpenAI wire format, so request and response bodies
/// are the shapes you already know. This client adds the two things a raw
/// `http` call does not: key validation before egress, and the `x-nr-*`
/// metadata (cost, tokens, cache outcome) handed back beside every body.
///
/// ```dart
/// final client = NRouter(apiKey: myKey);
/// final result = await client.chatCompletions({
///   'model': 'gpt-5.5',
///   'messages': [{'role': 'user', 'content': 'Hello!'}],
/// });
/// // Unpriced is unknown, not free. Never render a null cost as 0.
/// print(result.meta.cost != null ? 'cost \$${result.meta.cost}' : 'unpriced');
/// client.close();
/// ```
///
/// ### Flutter: do not ship a customer key in the app
///
/// Anything compiled into an app bundle is readable by anyone who downloads it.
/// For a shipped Flutter app, mint a short-lived key on your own backend and
/// pass it here. There is deliberately no environment fallback in this package:
/// `Platform.environment` needs `dart:io`, which does not exist on Flutter web,
/// and it is empty on mobile anyway — a fallback that quietly resolves to
/// nothing is worse than none.
class NRouter {
  /// The gateway's customer surface. A dynamic value: override it for stage.
  static const String defaultBaseUrl = 'https://api.nrouter.ai/v1';

  /// The environment variable the server-side SDKs read. Named here so tooling
  /// and docs agree; this package never reads it (see the class doc).
  static const String envKey = 'NROUTER_API_KEY';

  /// Every customer key carries this prefix.
  static const String keyPrefix = 'sk-nrouter-';

  /// Request-body field for pinning the serving host (`nrouter_host`).
  static const String hostField = 'nrouter_host';

  /// Wire header name for per-request trace detail cap (`off`, `stages`, or `verbose`).
  static const String traceHeader = 'x-nr-trace';

  /// Wire header name for per-request stage-level trace emission cap (`off`, `stages`, or `verbose`).
  static const String traceStagesHeader = 'x-nr-trace-stages';

  static const Set<String> _validTraceWireValues = {
    'off',
    'stages',
    'verbose',
    '0',
    '1',
    'true',
    'false',
  };

  /// Validates a per-request trace detail cap for `x-nr-trace` or `x-nr-trace-stages`.
  static String formatTrace(String value, {String optionName = 'trace'}) {
    if (value.contains('\r') || value.contains('\n')) {
      throw NRouterConfigurationError(
        '$optionName must not contain CRLF characters',
      );
    }
    final trimmed = value.trim();
    if (!_validTraceWireValues.contains(trimmed)) {
      throw NRouterConfigurationError(
        '$optionName must be one of "off", "stages", or "verbose" '
        '(aliases: "0", "1", "true", "false"); got "$trimmed".',
      );
    }
    return trimmed;
  }

  static final RegExp _hostKeyRegex = RegExp(r'^[a-z0-9][a-z0-9_-]*$');

  /// Validates a lowercase host key for `nrouter_host` / `x-nr-host`
  /// (`^[a-z0-9][a-z0-9_-]*$`, no CRLF). The host set is open.
  static String formatHost(String host) {
    if (host.contains('\r') ||
        host.contains('\n') ||
        !_hostKeyRegex.hasMatch(host)) {
      throw const NRouterConfigurationError(
        r'host must be a lowercase host key matching ^[a-z0-9][a-z0-9_-]*$; '
        'it maps onto the gateway field nrouter_host and header x-nr-host.',
      );
    }
    return host;
  }

  /// Builds an extra-body map pinning `nrouter_host`.
  static Map<String, dynamic> hostExtraBody(String host) =>
      <String, dynamic>{hostField: formatHost(host)};

  /// True when a model family is served on /v1/messages rather than /v1/chat/completions.
  static bool usesMessagesWire(String model, {String? provider}) {
    final m = model.toLowerCase();
    if (m.contains('claude') ||
        m.contains('anthropic') ||
        m.contains('haiku') ||
        m.contains('sonnet') ||
        m.contains('opus')) {
      return true;
    }
    if (provider != null && provider.toLowerCase().contains('anthropic')) {
      return true;
    }
    return false;
  }

  // --- transport deadlines --------------------------------------------------
  //
  // `package:http` applies NO timeout of any kind: a `Client` that connects to
  // a gateway which then goes silent leaves the future pending forever, and on
  // Flutter that is a spinner nobody can cancel. There is no socket-level knob
  // to set either — the package exposes none — so the bound has to be applied
  // to the FUTURE or response stream, which is what the constants below do.
  //
  // Both are explicit decisions — name it, or you have chosen infinity — sized
  // against the gateway's own budget rather than picked for feel. The gateway's
  // worst HONEST case before a first byte is roughly 410 s: up to three
  // provider attempts, each with a 10 s connect timeout and a 120 s
  // between-bytes read timeout, plus at most 20 s of cumulative backoff. A
  // client deadline below that aborts a request the gateway is about to
  // answer — and the customer is billed anyway, because the provider tokens
  // were already spent.
  //
  // Neither ever RETRIES. Waiting is bounded here; re-sending is not done at
  // all. The gateway reserves credit ONCE per customer request and owns retry
  // and failover, so a client retry of a billed POST is a second call and a
  // second bill with nothing to dedupe on.

  /// Whole-request ceiling for BUFFERED calls — JSON `POST`/`GET` and
  /// multipart upload — 600 s.
  ///
  /// Above the gateway's ~410 s worst honest case with margin, and the same
  /// order as the OpenAI and Anthropic clients' own 600 s defaults, so a
  /// caller migrating from either is not surprised.
  static const Duration defaultTimeout = Duration(seconds: 600);

  /// Time-to-RESPONSE-HEADERS bound for streaming and binary calls — 180 s.
  ///
  /// [stream] and [bytes] use this only for the first response headers. Their
  /// bodies use [defaultBodyIdleTimeout], so a working long response remains
  /// open while a live-but-silent connection is cut.
  static const Duration defaultStreamTimeout = Duration(seconds: 180);

  /// Maximum silence between response body chunks for every manually streamed
  /// response, including SSE, binary downloads, multipart, and error bodies.
  /// Ten seconds of margin over the gateway's 120 s upstream read timeout lets
  /// its structured error arrive before the SDK's transport error races it.
  static const Duration defaultBodyIdleTimeout = Duration(seconds: 130);

  /// Build a client. The key is validated up front so a malformed one fails
  /// here rather than as a 401 that reads like a revoked credential.
  ///
  /// [timeout], [streamTimeout], and [bodyIdleTimeout] are separate from
  /// [httpClient] on purpose:
  /// `package:http`'s `Client` interface carries no timeout, so injecting one
  /// cannot supply the bound and would silently restore the unbounded default.
  static String _normalizeBaseUrl(String url) {
    final trimmed = url.trim();
    if (trimmed.contains('\r') || trimmed.contains('\n') || trimmed.contains('\t')) {
      throw NRouterConfigurationError('Base URL contains invalid control characters or whitespace');
    }
    final uri = Uri.tryParse(trimmed);
    if (uri == null || !uri.hasScheme || uri.host.isEmpty) {
      throw NRouterConfigurationError("Invalid base URL '$url'");
    }
    if (uri.userInfo.isNotEmpty) {
      throw NRouterConfigurationError('nRouter gateway URL must not contain credentials');
    }
    final scheme = uri.scheme.toLowerCase();
    if (scheme != 'http' && scheme != 'https') {
      throw NRouterConfigurationError("Invalid base URL scheme '$scheme'");
    }
    final host = uri.host.toLowerCase();
    final isLoopback = host == 'localhost' ||
        host == '127.0.0.1' ||
        host == '::1' ||
        host == '0.0.0.0' ||
        host.endsWith('.local');
    if (scheme == 'http' && !isLoopback) {
      throw NRouterConfigurationError(
        'nRouter gateway URL must use HTTPS; HTTP is allowed only for loopback development',
      );
    }
    return trimmed.endsWith('/') ? trimmed.substring(0, trimmed.length - 1) : trimmed;
  }

  NRouter({
    required String apiKey,
    String baseUrl = defaultBaseUrl,
    http.Client? httpClient,
    this.timeout = defaultTimeout,
    this.streamTimeout = defaultStreamTimeout,
    this.bodyIdleTimeout = defaultBodyIdleTimeout,
    this.traceId,
    this.sessionId,
    this.tags,
    this.compress,
    String? host,
    String? trace,
    String? traceStages,
  })  : _apiKey = validateApiKey(apiKey),
        baseUrl = _normalizeBaseUrl(baseUrl),
        _http = httpClient ?? http.Client(),
        _ownsClient = httpClient == null,
        host = host == null ? null : formatHost(host),
        trace = trace == null ? null : formatTrace(trace, optionName: 'trace'),
        traceStages = traceStages == null
            ? null
            : formatTrace(traceStages, optionName: 'traceStages') {
    if (traceId != null && (traceId!.contains('\r') || traceId!.contains('\n'))) {
      throw NRouterConfigurationError('traceId must not contain CRLF characters');
    }
    if (sessionId != null && (sessionId!.contains('\r') || sessionId!.contains('\n'))) {
      throw NRouterConfigurationError('sessionId must not contain CRLF characters');
    }
    if (tags != null && (tags!.contains('\r') || tags!.contains('\n'))) {
      throw NRouterConfigurationError('tags must not contain CRLF characters');
    }
    if (compress != null && (compress!.contains('\r') || compress!.contains('\n'))) {
      throw NRouterConfigurationError('compress must not contain CRLF characters');
    }
  }

  final String _apiKey;
  final http.Client _http;
  final bool _ownsClient;

  /// Optional client-side trace ID for caller sub-agent propagation only.
  /// The gateway strips and never adopts inbound `x-nr-trace-id`, always emitting its own root trace ID.
  final String? traceId;

  /// Optional multi-turn session ID forwarded via `x-nr-session-id` (any string up to 256 bytes;
  /// powers Sessions tab, never refused, forwarded upstream, echoed, or used as identity).
  final String? sessionId;

  /// Optional request tags forwarding to gateway.
  final String? tags;

  /// Optional prompt compression toggle forwarded via `x-nr-compress` ('on' or 'off').
  final String? compress;

  /// Optional host pin forwarded via `x-nr-host`.
  final String? host;

  /// Optional per-request trace detail cap forwarded via `x-nr-trace` (`off`, `stages`, or `verbose`).
  final String? trace;

  /// Optional per-request stage-level trace cap forwarded via `x-nr-trace-stages` (`off`, `stages`, or `verbose`).
  final String? traceStages;

  /// Whole-request ceiling applied to buffered JSON and multipart calls.
  final Duration timeout;

  /// Time-to-response-headers ceiling applied to streaming and binary calls.
  final Duration streamTimeout;

  /// Gap-between-body-chunks ceiling for streamed response bodies.
  final Duration bodyIdleTimeout;

  Map<String, String> _buildHeaders([Map<String, String>? extra]) {
    return <String, String>{
      'Authorization': 'Bearer $_apiKey',
      'x-nr-client-language': 'dart',
      if (traceId != null) 'x-nr-trace-id': traceId!,
      if (sessionId != null) 'x-nr-session-id': sessionId!,
      if (tags != null) 'x-nr-tags': tags!,
      if (compress != null) 'x-nr-compress': compress!,
      if (host != null) 'x-nr-host': host!,
      if (trace != null) traceHeader: trace!,
      if (traceStages != null) traceStagesHeader: traceStages!,
      if (extra != null) ...extra,
    };
  }

  /// The one place a deadline turns into an error, so every path says the same
  /// thing — including that the request may already have been BILLED. The
  /// gateway reserves credit before it calls a provider, so a blind re-send
  /// after a timeout is a second call and a second bill.
  static NRouterTransportError _timedOut(Duration bound, String what) =>
      NRouterTransportError(
        'nRouter did not $what within ${bound.inSeconds}s. package:http applies '
        'no timeout of its own, so this bound is the SDK default; pass '
        '`timeout:`, `streamTimeout:`, or `bodyIdleTimeout:` to change it. The request may already '
        'have been billed — do not re-send it blindly.',
      );

  http.StreamedResponse _withBodyIdleTimeout(
    http.StreamedResponse response,
  ) {
    final bounded = response.stream.timeout(
      bodyIdleTimeout,
      onTimeout: (sink) {
        sink.addError(_timedOut(bodyIdleTimeout, 'receive response bytes for'));
        sink.close();
      },
    );
    return http.StreamedResponse(
      bounded,
      response.statusCode,
      contentLength: response.contentLength,
      request: response.request,
      headers: response.headers,
      isRedirect: response.isRedirect,
      persistentConnection: response.persistentConnection,
      reasonPhrase: response.reasonPhrase,
    );
  }

  /// The gateway this client talks to, with any trailing slash removed.
  final String baseUrl;

  /// Never the key. Dart's default `toString` is already opaque, but this is
  /// stated rather than relied upon — and it makes a logged client useful
  /// without making it dangerous (Rule #5).
  @override
  String toString() {
    final tail =
        _apiKey.length >= 4 ? _apiKey.substring(_apiKey.length - 4) : '';
    return 'NRouter(baseUrl: $baseUrl, apiKey: $keyPrefix...$tail)';
  }

  /// Validate a key's shape, returning it unchanged.
  static String validateApiKey(String apiKey) {
    if (apiKey.isEmpty) {
      throw const NRouterConfigurationError('No nRouter API key was supplied.');
    }
    if (!apiKey.startsWith(keyPrefix)) {
      throw const NRouterConfigurationError(
        "nRouter API keys start with '$keyPrefix'; got one that does not.",
      );
    }
    return apiKey;
  }

  /// `POST /chat/completions`
  Future<NRouterResponse> chatCompletions(Map<String, dynamic> body) =>
      post('/chat/completions', body);

  /// `POST /completions` — the legacy text-completions wire.
  Future<NRouterResponse> completions(Map<String, dynamic> body) =>
      post('/completions', body);

  /// `POST /embeddings`
  Future<NRouterResponse> embeddings(Map<String, dynamic> body) =>
      post('/embeddings', body);

  /// `POST /decisions`
  Future<NRouterResponse> decisions(Map<String, dynamic> body) =>
      post('/decisions', body);

  /// Validate and send a typed `POST /v1/decisions` request.
  Future<DecisionResponse> createDecision(DecisionRequest request) async =>
      DecisionResponse.fromResponse(await decisions(request.toJson()));

  /// Normalizes messages body for the Anthropic Messages wire: extracts system messages into top-level system,
  /// maps max_completion_tokens to max_tokens, and normalizes stop sequences.
  static Map<String, dynamic> normalizeAnthropicMessages(Map<String, dynamic> body) {
    final out = Map<String, dynamic>.from(body);

    if (out['messages'] is List) {
      final messages = out['messages'] as List;
      final cleaned = <dynamic>[];
      final systemChunks = <String>[];

      final existingSys = out['system'];
      if (existingSys is String && existingSys.isNotEmpty) {
        systemChunks.add(existingSys);
      }

      for (final turn in messages) {
        if (turn is Map) {
          final role = (turn['role'] as String? ?? '').toLowerCase();
          if (role == 'system' || role == 'developer') {
            final contentStr = turn['content'];
            if (contentStr is String && contentStr.isNotEmpty) {
              systemChunks.add(contentStr);
            } else if (contentStr is List) {
              for (final part in contentStr) {
                if (part is Map && part['type'] == 'text') {
                  final text = part['text'];
                  if (text is String && text.isNotEmpty) {
                    systemChunks.add(text);
                  }
                }
              }
            }
            continue;
          }
        }
        cleaned.add(turn);
      }

      out['messages'] = cleaned;
      if (systemChunks.isNotEmpty) {
        out['system'] = systemChunks.join('\n\n');
      }
    }

    if (out.containsKey('max_completion_tokens')) {
      final maxComp = out.remove('max_completion_tokens');
      if (!out.containsKey('max_tokens')) {
        out['max_tokens'] = maxComp;
      }
    }
    if (!out.containsKey('max_tokens')) {
      out['max_tokens'] = 4096;
    }

    if (out.containsKey('stop')) {
      final stopVal = out.remove('stop');
      if (!out.containsKey('stop_sequences')) {
        if (stopVal is String && stopVal.isNotEmpty) {
          out['stop_sequences'] = [stopVal];
        } else if (stopVal is List) {
          final valid = stopVal.whereType<String>().where((s) => s.isNotEmpty).toList();
          if (valid.isNotEmpty) {
            out['stop_sequences'] = valid;
          }
        }
      }
    }

    return out;
  }

  /// `POST /messages` — the Anthropic wire format the gateway also serves.
  Future<NRouterResponse> messages(Map<String, dynamic> body) =>
      post('/messages', normalizeAnthropicMessages(body));

  /// `POST /responses`
  Future<NRouterResponse> responses(Map<String, dynamic> body) =>
      post('/responses', body);

  /// Incrementally stream `POST /chat/completions` as server-sent events.
  Stream<NRouterStreamChunk> chatCompletionsStream(Map<String, dynamic> body) =>
      stream('/chat/completions', body);

  /// Incrementally stream the legacy `POST /completions` wire.
  Stream<NRouterStreamChunk> completionsStream(Map<String, dynamic> body) =>
      stream('/completions', body);

  /// Incrementally stream the native Anthropic `POST /messages` wire.
  Stream<NRouterStreamChunk> messagesStream(Map<String, dynamic> body) =>
      stream('/messages', normalizeAnthropicMessages(body));

  /// Incrementally stream `POST /responses`.
  Stream<NRouterStreamChunk> responsesStream(Map<String, dynamic> body) =>
      stream('/responses', body);

  /// Open a JSON POST as a cold, cancellable SSE stream.
  Stream<NRouterStreamChunk> stream(
    String path,
    Map<String, dynamic> body,
  ) async* {
    final uri = Uri.parse(
      '$baseUrl/${path.startsWith('/') ? path.substring(1) : path}',
    );
    final request = http.Request('POST', uri)
      ..headers.addAll(_buildHeaders({
        'Content-Type': 'application/json',
        'Accept': 'text/event-stream',
      }))
      ..body = jsonEncode(<String, dynamic>{...body, 'stream': true});

    final http.StreamedResponse response;
    try {
      // The wait for RESPONSE HEADERS and every later gap between body chunks
      // are bounded separately. A long generation keeps running while bytes
      // arrive; only a live-but-silent stream is cut.
      response = _withBodyIdleTimeout(
        await _http.send(request).timeout(
              streamTimeout,
              onTimeout: () =>
                  throw _timedOut(streamTimeout, 'start streaming'),
            ),
      );
    } on NRouterError {
      rethrow;
    } on Exception catch (e) {
      throw NRouterTransportError(e.toString());
    }

    final meta = NRouterResponseMeta.fromHeaders(response.headers);
    if (response.statusCode < 200 || response.statusCode >= 300) {
      final buffered = await http.Response.fromStream(response);
      Map<String, dynamic> parsed = <String, dynamic>{};
      try {
        final decoded = jsonDecode(buffered.body);
        if (decoded is Map<String, dynamic>) parsed = decoded;
      } on FormatException {
        // Preserve the typed status fallback for non-JSON intermediary errors.
      }
      throw NRouterError.fromCode(
        errorBodyFrom(
          response.statusCode,
          parsed,
          meta,
          parseRetryAfter(response.headers['retry-after']),
        ),
      );
    }

    final contentType = (response.headers['content-type'] ?? '').toLowerCase();
    if (!contentType.contains('text/event-stream')) {
      await response.stream.listen((_) {}).cancel();
      throw NRouterTransportError(
        'nRouter returned ${response.statusCode} with content-type '
        "'$contentType', which is not an SSE stream.",
      );
    }

    var buffer = '';
    var terminated = false;
    try {
      await for (final text in response.stream.transform(utf8.decoder)) {
        buffer = (buffer + text).replaceAll('\r\n', '\n').replaceAll('\r', '\n');
        var boundary = buffer.indexOf('\n\n');
        while (boundary >= 0) {
          final frame = buffer.substring(0, boundary);
          buffer = buffer.substring(boundary + 2);
          final result = _parseSseFrame(frame, meta, response.statusCode);
          if (result.terminal) {
            terminated = true;
            return;
          }
          if (result.chunk != null) yield result.chunk!;
          boundary = buffer.indexOf('\n\n');
        }
      }
      if (!terminated && buffer.trim().isNotEmpty) {
        final result = _parseSseFrame(buffer, meta, response.statusCode);
        if (result.terminal) {
          terminated = true;
          return;
        }
        if (result.chunk != null) yield result.chunk!;
      }
    } on NRouterError {
      rethrow;
    } on Exception catch (e) {
      throw NRouterTransportError('the stream failed while being read: $e');
    }
    if (!terminated) {
      throw const NRouterTransportError(
        'the stream ended before its terminal event',
      );
    }
  }

  /// `POST /images/generations`
  Future<NRouterResponse> imagesGenerations(Map<String, dynamic> body) =>
      post('/images/generations', body);

  /// `POST /messages/count_tokens` — counts input without generating.
  Future<NRouterResponse> countTokens(Map<String, dynamic> body) =>
      post('/messages/count_tokens', body);

  /// `POST /audio/transcriptions` — Whisper-style speech to text.
  ///
  /// multipart/form-data, not JSON: the gateway requires a binary `file` part
  /// here, so the JSON helpers cannot reach this endpoint at all.
  ///
  /// [fileName] must carry the real extension — the upstream providers pick
  /// their decoder from it, so `audio` is rejected where `speech.mp3` is not.
  Future<NRouterResponse> audioTranscriptions(
    List<int> file,
    String fileName, {
    Map<String, String> fields = const {},
  }) =>
      multipart('/audio/transcriptions', file, fileName, fields: fields);

  /// `POST /audio/translations` — speech in any language to English text.
  Future<NRouterResponse> audioTranslations(
    List<int> file,
    String fileName, {
    Map<String, String> fields = const {},
  }) =>
      multipart('/audio/translations', file, fileName, fields: fields);

  /// `POST /audio/speech` — generated audio plus response metadata.
  Future<NRouterBinaryResponse> audioSpeech(Map<String, dynamic> body) =>
      bytes('/audio/speech', body);

  /// Any multipart `POST` under the gateway's `/v1` root.
  Future<NRouterResponse> multipart(
    String path,
    List<int> file,
    String fileName, {
    Map<String, String> fields = const {},
    String filePartName = 'file',
  }) async {
    final uri = Uri.parse(
      '$baseUrl/${path.startsWith('/') ? path.substring(1) : path}',
    );
    final request = http.MultipartRequest('POST', uri)
      ..headers.addAll(_buildHeaders())
      ..fields.addAll(fields)
      ..files.add(
        http.MultipartFile.fromBytes(filePartName, file, filename: fileName),
      );

    http.Response response;
    try {
      // A multipart POST is buffered: `send` completes only once the file has
      // been uploaded AND the response headers are back, so the whole-request
      // ceiling is the right header bound here. The JSON body then receives
      // the independent between-chunks idle bound used by every response body.
      final boundedMultipartResponse = _withBodyIdleTimeout(
        await _http.send(request).timeout(
              timeout,
              onTimeout: () => throw _timedOut(timeout, 'answer'),
            ),
      );
      response = await http.Response.fromStream(boundedMultipartResponse);
    } on NRouterError {
      rethrow;
    } on Exception catch (e) {
      throw NRouterTransportError(e.toString());
    }

    final meta = NRouterResponseMeta.fromHeaders(response.headers);
    if (response.statusCode >= 200 && response.statusCode < 300) {
      // A raw FormatException escapes the documented NRouterError hierarchy, so
      // a caller catching the SDK's errors would miss response corruption
      // entirely — on a request that was billed.
      final Object? decoded;
      try {
        decoded = jsonDecode(response.body);
      } on FormatException catch (e) {
        throw NRouterTransportError(
          'nRouter returned ${response.statusCode} with unparseable JSON '
          '(${e.message}); the request was billed but the body did not arrive '
          'intact.',
        );
      }
      if (decoded is! Map<String, dynamic>) {
        throw NRouterTransportError(
          'nRouter returned ${response.statusCode} with a JSON body that is not '
          'an object; the request was billed but the body did not arrive intact.',
        );
      }
      return NRouterResponse(
        body: decoded,
        meta: meta,
        statusCode: response.statusCode,
      );
    }
    Map<String, dynamic> parsed;
    try {
      final decoded = jsonDecode(response.body);
      parsed = decoded is Map<String, dynamic> ? decoded : <String, dynamic>{};
    } on FormatException {
      parsed = <String, dynamic>{};
    }
    throw NRouterError.fromCode(
      errorBodyFrom(
        response.statusCode,
        parsed,
        meta,
        parseRetryAfter(response.headers['retry-after']),
      ),
    );
  }

  /// `GET /models` — what this key is allowed to route to.
  Future<NRouterResponse> models() => get('/models');

  static bool _hasForbiddenModelChars(String value, {required bool rejectSlash}) {
    for (final code in value.codeUnits) {
      if (code <= 0x1F || code == 0x7F || code == 0x5C || code == 0x3F || code == 0x23 || (rejectSlash && code == 0x2F)) {
        return true;
      }
    }
    return false;
  }

  static String _decodePercentOnce(String value) {
    final bytes = utf8.encode(value);
    final out = <int>[];
    int hexVal(int b) {
      if (b >= 0x30 && b <= 0x39) return b - 0x30;
      if (b >= 0x41 && b <= 0x46) return b - 0x41 + 10;
      if (b >= 0x61 && b <= 0x66) return b - 0x61 + 10;
      return -1;
    }

    for (var i = 0; i < bytes.length; i++) {
      if (bytes[i] == 0x25 && i + 2 < bytes.length) {
        final hi = hexVal(bytes[i + 1]);
        final lo = hexVal(bytes[i + 2]);
        if (hi >= 0 && lo >= 0) {
          out.add((hi << 4) | lo);
          i += 2;
          continue;
        }
      }
      out.add(bytes[i]);
    }
    return utf8.decode(out, allowMalformed: true);
  }

  static void _validateModelId(String modelId) {
    if (modelId.trim().isEmpty) {
      throw const NRouterConfigurationError('modelId must not be empty.');
    }
    if (_hasForbiddenModelChars(modelId, rejectSlash: false)) {
      throw const NRouterConfigurationError('modelId contains forbidden characters.');
    }
    for (final segment in modelId.split('/')) {
      if (segment.trim().isEmpty || segment == '.' || segment == '..') {
        throw const NRouterConfigurationError('modelId contains invalid or dot-path segments.');
      }
      final decoded = _decodePercentOnce(segment);
      if (decoded.trim().isEmpty ||
          decoded == '.' ||
          decoded == '..' ||
          _hasForbiddenModelChars(decoded, rejectSlash: true)) {
        throw const NRouterConfigurationError(
          'modelId contains percent-encoded traversal or separator characters.',
        );
      }
    }
  }

  /// `GET /models/{model_id}` — one model visible to this key.
  Future<NRouterResponse> model(String modelId) async {
    _validateModelId(modelId);
    return get('/models/${modelId.split('/').map(Uri.encodeComponent).join('/')}');
  }

  /// `POST /videos` — starts a video generation job.
  Future<NRouterResponse> createVideo(Map<String, dynamic> body) =>
      post('/videos', body);

  /// `GET /videos/{id}` — polls one video generation job.
  Future<NRouterResponse> retrieveVideo(String videoId) =>
      get('/videos/${Uri.encodeComponent(videoId)}');

  /// `GET /videos/{id}/content` — generated video bytes.
  Future<NRouterBinaryResponse> downloadVideoContent(String videoId) =>
      bytes('/videos/${Uri.encodeComponent(videoId)}/content');

  /// Any `POST` path under the gateway's `/v1` root.
  Future<NRouterResponse> post(String path, Map<String, dynamic> body) =>
      _send('POST', path, body);

  /// Any `GET` path under the gateway's `/v1` root.
  Future<NRouterResponse> get(String path) => _send('GET', path, null);

  /// Raw bytes plus metadata, for the endpoints that do not return JSON.
  ///
  /// `/v1/audio/speech` returns audio, `/v1/videos/{id}/content` returns a
  /// video, and `stream: true` returns SSE. The JSON helpers refuse those
  /// rather than handing back an empty body for a request you were billed for;
  /// this is the method that returns them.
  Future<NRouterBinaryResponse> bytes(
    String path, [
    Map<String, dynamic>? body,
  ]) async {
    final uri = Uri.parse(
      '$baseUrl/${path.startsWith('/') ? path.substring(1) : path}',
    );
    final headers = _buildHeaders(
      body != null ? {'Content-Type': 'application/json'} : null,
    );

    // Sent through `send` rather than `get`/`post` so the header wait and the
    // body read are two separate waits. Generated audio and video are large:
    // a whole-request ceiling truncates a download that has already been
    // billed, so only the wait for headers is bounded.
    final request = http.Request(body == null ? 'GET' : 'POST', uri)
      ..headers.addAll(headers);
    if (body != null) request.body = jsonEncode(body);

    http.Response response;
    try {
      final boundedBinaryResponse = _withBodyIdleTimeout(
        await _http.send(request).timeout(
              streamTimeout,
              onTimeout: () =>
                  throw _timedOut(streamTimeout, 'send headers for'),
            ),
      );
      response = await http.Response.fromStream(boundedBinaryResponse);
    } on NRouterError {
      rethrow;
    } on Exception catch (e) {
      throw NRouterTransportError(e.toString());
    }

    final meta = NRouterResponseMeta.fromHeaders(response.headers);
    if (response.statusCode >= 200 && response.statusCode < 300) {
      return (
        bytes: response.bodyBytes,
        meta: meta,
        statusCode: response.statusCode
      );
    }
    Map<String, dynamic> parsed;
    try {
      final decoded = jsonDecode(response.body);
      parsed = decoded is Map<String, dynamic> ? decoded : <String, dynamic>{};
    } on FormatException {
      parsed = <String, dynamic>{};
    }
    throw NRouterError.fromCode(
      errorBodyFrom(
        response.statusCode,
        parsed,
        meta,
        parseRetryAfter(response.headers['retry-after']),
      ),
    );
  }

  /// Release the underlying HTTP client, when this instance created it.
  void close() {
    if (_ownsClient) _http.close();
  }

  Future<NRouterResponse> _send(
    String method,
    String path,
    Map<String, dynamic>? body,
  ) async {
    final uri = Uri.parse(
      '$baseUrl/${path.startsWith('/') ? path.substring(1) : path}',
    );
    final headers = _buildHeaders(
      body != null ? {'Content-Type': 'application/json'} : null,
    );

    http.Response response;
    try {
      response = await (method == 'GET'
              ? _http.get(uri, headers: headers)
              : _http.post(uri, headers: headers, body: jsonEncode(body)))
          .timeout(timeout,
              onTimeout: () => throw _timedOut(timeout, 'answer'));
    } on NRouterError {
      rethrow;
    } on Exception catch (e) {
      throw NRouterTransportError(e.toString());
    }

    final meta = NRouterResponseMeta.fromHeaders(response.headers);

    if (response.statusCode >= 200 && response.statusCode < 300) {
      // A 2xx that is not JSON is a REAL RESPONSE you were billed for —
      // /v1/audio/speech returns audio, video content returns bytes,
      // stream:true returns SSE. Parsing those as JSON yields an empty map, so
      // the caller pays and receives nothing while the call reports success.
      // Refuse loudly instead.
      final contentType =
          (response.headers['content-type'] ?? '').toLowerCase();
      if (!contentType.contains('json')) {
        throw NRouterTransportError(
          'nRouter returned ${response.statusCode} with content-type '
          "'$contentType', which is not JSON. Use bytes() for binary or "
          'streaming endpoints (/v1/audio/speech, /v1/videos/{id}/content, or '
          'stream: true); the JSON helpers would report success with an empty '
          'body.',
        );
      }
      // A 2xx whose JSON does not parse is NOT an empty response — it is a
      // truncated or corrupted one, for a request that was billed. Returning
      // {} here reports success with nothing in it.
      final Object? decoded;
      try {
        decoded = jsonDecode(response.body);
      } on FormatException catch (e) {
        throw NRouterTransportError(
          'nRouter returned ${response.statusCode} with unparseable JSON '
          '(${e.message}); the request was billed but the body did not arrive '
          'intact.',
        );
      }
      if (decoded is! Map<String, dynamic>) {
        throw NRouterTransportError(
          'nRouter returned ${response.statusCode} with a JSON body that is not '
          'an object; the request was billed but the body did not arrive intact.',
        );
      }
      return NRouterResponse(
        body: decoded,
        meta: meta,
        statusCode: response.statusCode,
      );
    }
    Map<String, dynamic> parsed;
    try {
      final decoded = jsonDecode(response.body);
      parsed = decoded is Map<String, dynamic> ? decoded : <String, dynamic>{};
    } on FormatException {
      parsed = <String, dynamic>{};
    }
    throw NRouterError.fromCode(
      errorBodyFrom(
        response.statusCode,
        parsed,
        meta,
        parseRetryAfter(response.headers['retry-after']),
      ),
    );
  }

  /// Pull the gateway's stable `code` and message out of an error payload.
  ///
  /// The gateway nests them under `error`; a bare object is accepted too, so a
  /// proxy that reshapes the envelope cannot downgrade a typed error into a
  /// generic one.
  static NRouterErrorBody errorBodyFrom(
    int status,
    Map<String, dynamic> payload,
    NRouterResponseMeta meta, [
    int? retryAfter,
  ]) {
    final nested = payload['error'];
    final node = nested is Map<String, dynamic> ? nested : payload;
    final message = node['message'];
    final code = node['code'];
    final param = node['param'];
    final type = node['type'];
    var parsedCode = code is String ? code : null;
    if (parsedCode == null && status == 402 && (meta.limitSource == 'plan_allowance_exhausted' || meta.limitSource == 'plan_required')) {
      parsedCode = meta.limitSource;
    }
    return NRouterErrorBody(
      message: message is String ? redactKeys(message) : 'nRouter request failed',
      code: parsedCode,
      param: param is String ? param : null,
      type: type is String ? type : null,
      status: status,
      requestId: meta.requestId,
      limitSource: meta.limitSource,
      authReason: meta.authReason,
      retryAfter: retryAfter,
      guardrails: meta.guardrails,
      meta: meta,
    );
  }
}

typedef _SseResult = ({NRouterStreamChunk? chunk, bool terminal});

_SseResult _parseSseFrame(
  String frame,
  NRouterResponseMeta meta,
  int status,
) {
  var event = '';
  final dataLines = <String>[];
  for (final rawLine in frame.split('\n')) {
    final line = rawLine.endsWith('\r')
        ? rawLine.substring(0, rawLine.length - 1)
        : rawLine;
    if (line.isEmpty || line.startsWith(':')) continue;
    final separator = line.indexOf(':');
    final name = separator < 0 ? line : line.substring(0, separator);
    var value = separator < 0 ? '' : line.substring(separator + 1);
    if (value.startsWith(' ')) value = value.substring(1);
    if (name == 'event') event = value;
    if (name == 'data') dataLines.add(value);
  }
  if (dataLines.isEmpty) return (chunk: null, terminal: false);
  final encoded = dataLines.join('\n').trim();
  if (encoded.isEmpty) return (chunk: null, terminal: false);
  if (encoded == '[DONE]') return (chunk: null, terminal: true);

  Object? decoded;
  try {
    decoded = jsonDecode(encoded);
  } on FormatException {
    if (event == 'error') {
      throw NRouterError.fromCode(NRouterErrorBody(
        message: redactKeys(encoded),
        status: status,
        requestId: meta.requestId,
        limitSource: meta.limitSource,
        authReason: meta.authReason,
        guardrails: meta.guardrails,
        meta: meta,
      ));
    }
    return (chunk: null, terminal: false);
  }
  if (decoded is! Map<String, dynamic>) {
    return (chunk: null, terminal: false);
  }

  if (event == 'error' || decoded['error'] != null) {
    final nested = decoded['error'];
    final node = nested is Map<String, dynamic> ? nested : decoded;
    final type = node['type'];
    final code = node['code'];
    final promoted = code is String
        ? code
        : type is String && _knownErrorCode(type)
            ? type
            : null;
    throw NRouterError.fromCode(NRouterErrorBody(
      message: redactKeys(node['message'] is String
          ? node['message'] as String
          : 'nRouter stream failed'),
      code: promoted,
      param: node['param'] is String ? node['param'] as String : null,
      type: type is String ? type : null,
      status: status,
      requestId: meta.requestId,
      limitSource: meta.limitSource,
      authReason: meta.authReason,
      guardrails: meta.guardrails,
      meta: meta,
    ));
  }

  final type = decoded['type'];
  if (type == 'message_stop' || type == 'response.completed') {
    return (chunk: null, terminal: true);
  }
  return (
    chunk: NRouterStreamChunk(
      event: event,
      delta: _streamDelta(decoded),
      data: decoded,
      meta: meta,
    ),
    terminal: false,
  );
}

String _streamDelta(Map<String, dynamic> data) {
  final direct = data['delta'];
  if (direct is String) return direct;
  if (direct is Map<String, dynamic> && direct['text'] is String) {
    return direct['text'] as String;
  }
  final choices = data['choices'];
  if (choices is! List || choices.isEmpty || choices.first is! Map) return '';
  final choice = Map<String, dynamic>.from(choices.first as Map);
  if (choice['text'] is String) return choice['text'] as String;
  final delta = choice['delta'];
  return delta is Map && delta['content'] is String
      ? delta['content'] as String
      : '';
}

bool _knownErrorCode(String code) => const {
      'invalid_request',
      'guardrail_blocked',
      'invalid_api_key',
      'company_sign_in_required',
      'key_blocked',
      'insufficient_credits',
      'budget_exceeded',
      'plan_allowance_exhausted',
      'plan_required',
      'model_not_found',
      'not_found',
      'rate_limit_exceeded',
      'tpm_limit_exceeded',
      'credit_check_failed',
      'service_unavailable',
      'rate_limit_unavailable',
      'platform_maintenance',
      'upstream_error',
      'body_too_large',
      'timeout',
      'input_too_large',
      'max_output_tokens_too_large',
      'max_output_tokens_too_small',
      'context_ceiling_missing',
      'payload_too_large',
      'fallback_not_allowed',
      'guardrail_not_found',
      'guardrail_misconfigured',
      'image_input_unsupported',
      'cost_band_unsatisfiable',
      'insufficient_promo_credit',
      'insufficient_hack_credit',
      'pot_spend_limit_exceeded',
      'pot_route_feature_unsupported',
      'model_denied_by_org',
      'model_unavailable_in_region',
      'model_unavailable_for_organization',
      'organization_details_required',
      'nrouter_unavailable_in_region',
      'model_denied_by_team',
      'model_denied_by_key',
      'model_not_on_key_host',
      'host_not_allowed_for_key',
      'key_model_not_allowed',
      'org_web_search_disabled',
      'byok_plan_required',
      'card_required',
      'byok_fair_use_exceeded',
      'repeated_failed_request',
      'byok_credential_rejected',
      'byok_credential_unavailable',
      'waf_method_not_allowed',
      'waf_uri_too_long',
      'waf_malformed_path',
      'waf_malformed_headers',
      'waf_ambiguous_length',
      'waf_headers_too_large',
      'waf_unsupported_media_type',
      'waf_body_too_large',
      'waf_body_too_complex',
      'waf_body_read_timeout',
    }.contains(code);
