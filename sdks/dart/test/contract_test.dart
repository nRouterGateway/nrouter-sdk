import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:nrouter/nrouter.dart';
import 'package:test/test.dart';

/// The gateway contract this SDK must keep, asserted against the values in
/// `spec/nrouter-sdk-spec.json`.
void main() {
  group('constants', () {
    test('match the spec', () {
      expect(NRouter.defaultBaseUrl, 'https://api.nrouter.ai/v1');
      expect(NRouter.envKey, 'NROUTER_API_KEY');
      expect(NRouter.keyPrefix, 'sk-nrouter-');
    });

    test('usesMessagesWire', () {
      expect(NRouter.usesMessagesWire('claude-3-5-sonnet-20241022'), isTrue);
      expect(NRouter.usesMessagesWire('anthropic/claude-3-haiku'), isTrue);
      expect(NRouter.usesMessagesWire('my-model', provider: 'anthropic'), isTrue);
      expect(NRouter.usesMessagesWire('gpt-4o'), isFalse);
      expect(NRouter.usesMessagesWire('meta-llama/llama-3'), isFalse);
    });

    test('every spec header is read', () {
      const expected = [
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
        'x-nr-auth-reason',
        'x-nr-response-cache',
        'x-nr-response-cache-age',
        'x-nr-compression',
        'x-nr-routing',
        'x-nr-attempts',
        'x-nr-intent',
        'x-nr-budget-warning',
        'x-nr-guardrails',
        'x-nr-funding-source',
        'x-nr-byok-fallback',
        'x-nr-pot-fallback',
        'x-nr-allowance-reset',
        'x-nr-model-deprecated',
        'x-nr-deprecation-notice',
      ];
      expect(NRouterResponseMeta.headerNames.length, expected.length);
      for (final name in expected) {
        expect(NRouterResponseMeta.headerNames, contains(name),
            reason: '$name is not read by this SDK');
      }
    });

    test('latency and trace reach the metadata', () {
      // Both are advertised in headerNames, so both owe a real parse site.
      final meta = NRouterResponseMeta.fromHeaders({
        'x-nr-latency-ms': '318',
        'x-nr-trace-id': '4bf92f3577b34da6a3ce929d0e0e4736',
      });
      expect(meta.latencyMs, 318);
      expect(meta.traceId, '4bf92f3577b34da6a3ce929d0e0e4736');

      // Whole milliseconds only: a fractional or garbage value is a mangled
      // header, not a latency a caller should chart.
      for (final hostile in ['4.5', 'not-a-number', '']) {
        expect(
          NRouterResponseMeta.fromHeaders({'x-nr-latency-ms': hostile}).latencyMs,
          isNull,
          reason: "x-nr-latency-ms: '$hostile'",
        );
      }
    });
  });

  group('error mapping', () {
    NRouterError build(String code) => NRouterError.fromCode(
          NRouterErrorBody(message: 'boom', code: code),
        );

    test('each gateway code maps to its type', () {
      expect(build('invalid_request'), isA<NRouterRequestError>());
      expect(build('cost_band_unsatisfiable'), isA<NRouterRequestError>());
      expect(build('image_input_unsupported'), isA<NRouterRequestError>());
      expect(build('fallback_not_allowed'), isA<NRouterRequestError>());
      expect(build('waf_method_not_allowed'), isA<NRouterRequestError>());
      expect(build('waf_uri_too_long'), isA<NRouterRequestError>());
      expect(build('waf_malformed_path'), isA<NRouterRequestError>());
      expect(build('waf_malformed_headers'), isA<NRouterRequestError>());
      expect(build('waf_ambiguous_length'), isA<NRouterRequestError>());
      expect(build('waf_headers_too_large'), isA<NRouterRequestError>());
      expect(build('waf_unsupported_media_type'), isA<NRouterRequestError>());
      expect(build('waf_body_too_large'), isA<NRouterRequestError>());
      expect(build('waf_body_too_complex'), isA<NRouterRequestError>());
      expect(build('waf_body_read_timeout'), isA<NRouterRequestError>());
      expect(build('guardrail_blocked'), isA<NRouterGuardrailBlockedError>());
      expect(build('invalid_api_key'), isA<NRouterAuthenticationError>());
      expect(build('insufficient_credits'), isA<NRouterCreditError>());
      expect(build('budget_exceeded'), isA<NRouterBudgetExceededError>());
      expect(build('model_not_found'), isA<NRouterNotFoundError>());
      expect(build('rate_limit_exceeded'), isA<NRouterRateLimitError>());
      expect(build('repeated_failed_request'), isA<NRouterRateLimitError>());
      expect(build('tpm_limit_exceeded'), isA<NRouterRateLimitError>());
      expect(build('credit_check_failed'), isA<NRouterServiceError>());
      expect(build('service_unavailable'), isA<NRouterServiceError>());
      expect(build('rate_limit_unavailable'), isA<NRouterServiceError>());
      expect(build('model_unavailable_in_region'), isA<NRouterRegionUnavailableError>());
      expect(build('model_unavailable_for_organization'), isA<NRouterRegionUnavailableError>());
      expect(build('organization_details_required'), isA<NRouterRegionUnavailableError>());
      expect(build('nrouter_unavailable_in_region'), isA<NRouterRegionUnavailableError>());
      expect(build('model_denied_by_org'), isA<NRouterOtherError>());
      expect(build('model_denied_by_team'), isA<NRouterOtherError>());
      expect(build('model_denied_by_key'), isA<NRouterOtherError>());
      expect(build('model_not_on_key_host'), isA<NRouterOtherError>());
      expect(build('host_not_allowed_for_key'), isA<NRouterOtherError>());
      expect(build('byok_plan_required'), isA<NRouterCreditError>());
      expect(build('byok_fair_use_exceeded'), isA<NRouterRateLimitError>());
      expect(build('byok_credential_rejected'), isA<NRouterAuthenticationError>());
      expect(build('byok_credential_unavailable'), isA<NRouterOtherError>());
      expect(build('card_required'), isA<NRouterCreditError>());
      expect(build('insufficient_promo_credit'), isA<NRouterCreditError>());
      expect(build('insufficient_hack_credit'), isA<NRouterCreditError>());
      expect(build('pot_spend_limit_exceeded'), isA<NRouterRateLimitError>());
      expect(build('pot_route_feature_unsupported'), isA<NRouterRequestError>());
    });

    test('pot refusals preserve code, status, and x-nr-limit-source: pot_window', () {
      for (final code in ['insufficient_promo_credit', 'insufficient_hack_credit']) {
        final err = NRouterError.fromCode(
          NRouterErrorBody(message: 'pot refused', code: code, status: 402),
        );
        expect(err, isA<NRouterCreditError>(), reason: code);
        expect(err.body?.code, code);
        expect(err.body?.status, 402);
        expect(err.isRetryable, isFalse, reason: code);
      }

      final potLimit = NRouterError.fromCode(
        NRouter.errorBodyFrom(
          429,
          {
            'error': {
              'message': 'Daily promotional credit spend limit reached',
              'type': 'rate_limit_error',
              'code': 'pot_spend_limit_exceeded',
            }
          },
          NRouterResponseMeta.fromHeaders({
            'x-nr-request-id': 'req-pot-win-429',
            'x-nr-limit-source': 'pot_window',
          }),
        ),
      );
      expect(potLimit, isA<NRouterRateLimitError>());
      expect(potLimit.body?.code, 'pot_spend_limit_exceeded');
      expect(potLimit.body?.status, 429);
      expect(potLimit.limitSource, 'pot_window');
      expect(potLimit.isRetryable, isTrue);
    });

    test('guardrail_misconfigured 422 is a non-retryable request error', () {
      final error = NRouterError.fromCode(
        const NRouterErrorBody(
          message: 'guardrail rule 7f9c2a1e-0000-4000-8000-000000000001 is misconfigured; fix it in the dashboard',
          code: 'guardrail_misconfigured',
          status: 422,
        ),
      );
      expect(error, isA<NRouterRequestError>());
      expect(error.body?.code, 'guardrail_misconfigured');
      expect(error.body?.status, 422);
      expect(error.isRetryable, isFalse);
    });

    test('a codeless 422 is a request error', () {
      final error = NRouterError.fromCode(
        const NRouterErrorBody(message: 'x', status: 422),
      );
      expect(error, isA<NRouterRequestError>());
      expect(error.isRetryable, isFalse);
    });

    test('a 402 card_required is a credit error', () {
      final error = NRouterError.fromCode(
        NRouterErrorBody(
          message: "add a card to this organization's billing to use the API",
          code: 'card_required',
          status: 402,
        ),
      );
      expect(error, isA<NRouterCreditError>());
      expect(error.body?.code, 'card_required');
      expect(error.body?.status, 402);
    });

    test('a codeless 400 is split on the message', () {
      // The gateway's MAIN error path emits {"error":{"type","message"}} with
      // no code, so this is the ordinary shape. Calling every codeless 400 a
      // request error makes NRouterGuardrailBlockedError unreachable.
      expect(
        NRouterError.fromCode(
          const NRouterErrorBody(
              message: "blocked by guardrail 'pii'", status: 400),
        ),
        isA<NRouterGuardrailBlockedError>(),
      );
      expect(
        NRouterError.fromCode(
          const NRouterErrorBody(
              message: 'invalid request: bad shape', status: 400),
        ),
        isA<NRouterRequestError>(),
      );
    });

    test('the real gateway envelope classifies without a code', () {
      // Byte-for-byte what GatewayError::into_response emits.
      final body = NRouter.errorBodyFrom(
        400,
        {
          'error': {
            'type': 'gateway_error',
            'message': "blocked by guardrail 'pii'"
          }
        },
        const NRouterResponseMeta(),
      );
      expect(body.code, isNull,
          reason: 'the gateway sends no code on this path');
      expect(NRouterError.fromCode(body), isA<NRouterGuardrailBlockedError>());
    });

    test('a codeless 402 separates a budget ceiling from a shortfall', () {
      // Two of the three 402s are budget ceilings, whose fix is the OPPOSITE
      // of a shortfall's.
      expect(
        NRouterError.fromCode(
          const NRouterErrorBody(
              message: 'budget exceeded: spend 5.00', status: 402),
        ),
        isA<NRouterBudgetExceededError>(),
      );
      expect(
        NRouterError.fromCode(
          const NRouterErrorBody(message: 'insufficient credits', status: 402),
        ),
        isA<NRouterCreditError>(),
      );
      final codedBudget = NRouterError.fromCode(
        NRouter.errorBodyFrom(
          402,
          {
            'error': {
              'message': 'Key budget exceeded',
              'type': 'budget_exceeded',
              'code': 'budget_exceeded',
            }
          },
          NRouterResponseMeta.fromHeaders({
            'x-nr-request-id': 'req-budget-402',
            'x-nr-limit-source': 'budget',
          }),
        ),
      );
      expect(codedBudget, isA<NRouterBudgetExceededError>());
      expect(codedBudget.limitSource, 'budget');
      expect(codedBudget.isRetryable, isFalse);
    });

    test('a codeless 404 is only model_not_found when it names a model', () {
      expect(
        NRouterError.fromCode(
          const NRouterErrorBody(message: "model 'x' not found", status: 404),
        ),
        isA<NRouterNotFoundError>(),
      );
      // A missing video job or MCP server is also a 404.
      expect(
        NRouterError.fromCode(
          const NRouterErrorBody(message: 'unknown video job', status: 404),
        ),
        isA<NRouterOtherError>(),
      );
    });

    test('an unknown code is never reclassified', () {
      expect(build('some_future_code'), isA<NRouterOtherError>());
    });

    test('only transient failures are retryable', () {
      for (final code in [
        'rate_limit_exceeded',
        'service_unavailable',
        'credit_check_failed',
        'rate_limit_unavailable',
      ]) {
        expect(build(code).isRetryable, isTrue, reason: code);
      }
      for (final code in [
        'invalid_request',
        'cost_band_unsatisfiable',
        'guardrail_blocked',
        'invalid_api_key',
        'insufficient_credits',
        'model_not_found',
      ]) {
        expect(build(code).isRetryable, isFalse,
            reason: '$code must not be advertised as retryable');
      }
      expect(const NRouterTransportError('dns').isRetryable, isTrue);
      // A local configuration failure is PERMANENT. Marking it retryable makes
      // a caller's retry loop spin forever without ever sending.
      expect(const NRouterConfigurationError('no key').isRetryable, isFalse);
    });
  });

  group('response metadata', () {
    test('an unpriced response reports no cost rather than zero', () {
      final meta = NRouterResponseMeta.fromHeaders({
        'x-nr-cost-status': 'unpriced',
        'x-nr-request-id': 'req_1',
      });
      expect(meta.cost, isNull, reason: 'unpriced must not become a number');
      expect(meta.isPriced, isFalse);
      expect(meta.requestId, 'req_1');
    });

    test('a byok response is never reported as platform-priced', () {
      final byokAbsent = NRouterResponseMeta.fromHeaders({
        'x-nr-cost-status': 'byok',
        'x-nr-funding-source': 'byok',
        'x-nr-request-id': 'req_byok_1',
      });
      expect(byokAbsent.cost, isNull);
      expect(byokAbsent.isPriced, isFalse);

      final byokWithRogueCost = NRouterResponseMeta.fromHeaders({
        'x-nr-cost-status': 'byok',
        'x-nr-request-cost': '0.00123',
      });
      expect(byokWithRogueCost.isPriced, isFalse);
    });

    test('a priced response parses its numbers', () {
      final meta = NRouterResponseMeta.fromHeaders({
        'x-nr-request-cost': '0.00042',
        'x-nr-cost-status': 'exact',
        'x-nr-input-tokens': '11',
        'x-nr-response-cache': 'hit',
        'x-nr-response-cache-age': '7',
        'x-nr-budget-warning': 'org soft_budget 80.00/100.00',
        'x-nr-guardrails': 'pass',
      });
      expect(meta.cost, 0.00042);
      expect(meta.isPriced, isTrue);
      expect(meta.inputTokens, 11);
      expect(meta.responseCache, 'hit');
      expect(meta.responseCacheAge, 7);
      expect(meta.budgetWarning, 'org soft_budget 80.00/100.00');
      expect(meta.guardrails, 'pass');
    });

    test('parses compression, routing, and attempts headers when present', () {
      final meta = NRouterResponseMeta.fromHeaders({
        'x-nr-compression': 'applied',
        'x-nr-routing': 'fallback:1',
        'x-nr-attempts': '2',
      });
      expect(meta.compression, 'applied');
      expect(meta.routing, 'fallback:1');
      expect(meta.attempts, 2);

      final byokMeta = NRouterResponseMeta.fromHeaders({
        'x-nr-funding-source': 'credits',
        'x-nr-byok-fallback': 'plan_inactive',
      });
      expect(byokMeta.fundingSource, 'credits');
      expect(byokMeta.byokFallback, 'plan_inactive');

      final promoMeta = NRouterResponseMeta.fromHeaders({
        'x-nr-funding-source': 'promo',
      });
      expect(promoMeta.fundingSource, 'promo');
      expect(promoMeta.potFallback, isNull);

      final hackMeta = NRouterResponseMeta.fromHeaders({
        'x-nr-funding-source': 'hack',
      });
      expect(hackMeta.fundingSource, 'hack');
      expect(hackMeta.potFallback, isNull);

      final potFallbackMeta = NRouterResponseMeta.fromHeaders({
        'x-nr-funding-source': 'credits',
        'x-nr-pot-fallback': 'window_day',
        'x-nr-limit-source': 'pot_window',
      });
      expect(potFallbackMeta.fundingSource, 'credits');
      expect(potFallbackMeta.potFallback, 'window_day');
      expect(potFallbackMeta.limitSource, 'pot_window');
    });

    test('compression, routing, and attempts are null when missing', () {
      final meta = NRouterResponseMeta.fromHeaders({});
      expect(meta.compression, isNull);
      expect(meta.routing, isNull);
      expect(meta.attempts, isNull);
    });
  });

  group('key handling', () {
    test('a key without the prefix is refused before any request', () {
      expect(() => NRouter(apiKey: 'sk-openai-nope'),
          throwsA(isA<NRouterConfigurationError>()));
      expect(
          () => NRouter(apiKey: ''), throwsA(isA<NRouterConfigurationError>()));
      expect(NRouter.validateApiKey('sk-nrouter-abc'), 'sk-nrouter-abc');
    });

    test('toString never prints the api key', () {
      // A logged client must be useful without being dangerous (Rule #5).
      final rendered = NRouter(apiKey: 'sk-nrouter-SECRET123').toString();
      expect(rendered, isNot(contains('SECRET123')));
      expect(rendered, contains('sk-nrouter-...T123'));
    });

    test('a trailing slash on the base URL is normalised', () {
      final client = NRouter(
        apiKey: 'sk-nrouter-abc',
        baseUrl: 'https://api.nrouter.ai/v1/',
      );
      expect(client.baseUrl, 'https://api.nrouter.ai/v1');
    });

    test('cleartext is limited to loopback development gateways and rejects credentials', () {
      for (final allowed in [
        'http://127.0.0.1:4000/v1',
        'http://[::1]:4000/v1',
        'http://localhost:4000/v1',
        'https://api.nrouter.ai/v1',
      ]) {
        expect(() => NRouter(apiKey: 'sk-nrouter-abc', baseUrl: allowed), returnsNormally);
      }

      for (final refused in [
        'http://api.nrouter.ai/v1',
        'http://192.0.2.10:4000/v1',
        'ftp://127.0.0.1/v1',
        'https://user:pass@api.nrouter.ai/v1',
        'not-a-url',
      ]) {
        expect(
          () => NRouter(apiKey: 'sk-nrouter-abc', baseUrl: refused),
          throwsA(isA<NRouterConfigurationError>()),
        );
      }
    });
  });

  group('transport deadlines', () {
    test('the declared defaults are the ones a client gets', () {
      expect(NRouter.defaultTimeout, const Duration(seconds: 600));
      expect(NRouter.defaultStreamTimeout, const Duration(seconds: 180));
      expect(NRouter.defaultBodyIdleTimeout, const Duration(seconds: 130));

      final client = NRouter(apiKey: 'sk-nrouter-test');
      expect(client.timeout, NRouter.defaultTimeout);
      expect(client.streamTimeout, NRouter.defaultStreamTimeout);
      expect(client.bodyIdleTimeout, NRouter.defaultBodyIdleTimeout);
      client.close();
    });

    test('post-header body stalls fail for binary and streaming responses',
        () async {
      for (final streaming in [false, true]) {
        final body = StreamController<List<int>>();
        final mock = MockClient.streaming((request, requestBody) async {
          await requestBody.drain<void>();
          return http.StreamedResponse(
            body.stream,
            200,
            headers: {
              'content-type':
                  streaming ? 'text/event-stream' : 'application/octet-stream',
            },
          );
        });
        final client = NRouter(
          apiKey: 'sk-nrouter-test',
          httpClient: mock,
          bodyIdleTimeout: const Duration(milliseconds: 75),
        );

        final stopwatch = Stopwatch()..start();
        final Future<void> call;
        if (streaming) {
          call = client.responsesStream({}).drain<void>();
          body.add(utf8.encode('data: {"delta":"first"}\n\n'));
        } else {
          call = client.bytes('/videos/v/content').then((_) {});
          body.add(utf8.encode('first'));
        }

        await expectLater(
          call.timeout(
            const Duration(seconds: 1),
            onTimeout: () => throw StateError(
              'post-header body stall was left unbounded',
            ),
          ),
          throwsA(isA<NRouterTransportError>()),
        );
        stopwatch.stop();
        expect(stopwatch.elapsed, lessThan(const Duration(seconds: 2)));
        await body.close();
      }

      final active = MockClient.streaming((request, requestBody) async {
        await requestBody.drain<void>();
        return http.StreamedResponse(
          () async* {
            for (var i = 0; i < 5; i++) {
              yield utf8.encode('data: {"delta":"$i"}\n\n');
              await Future<void>.delayed(const Duration(milliseconds: 50));
            }
            yield utf8.encode('data: [DONE]\n\n');
          }(),
          200,
          headers: {'content-type': 'text/event-stream'},
        );
      });
      final activeClient = NRouter(
        apiKey: 'sk-nrouter-test',
        httpClient: active,
        bodyIdleTimeout: const Duration(milliseconds: 150),
      );
      final stopwatch = Stopwatch()..start();
      final chunks = await activeClient.responsesStream({}).toList();
      stopwatch.stop();
      expect(chunks, hasLength(5));
      expect(stopwatch.elapsed, greaterThan(const Duration(milliseconds: 150)));
    });

    test('a buffered call that never answers fails instead of hanging',
        () async {
      // package:http applies NO timeout of its own, so without this bound the
      // future below never completes and the caller hangs forever.
      final mock = MockClient((request) async {
        await Future<void>.delayed(const Duration(seconds: 30));
        return http.Response('{}', 200);
      });
      final client = NRouter(
        apiKey: 'sk-nrouter-test',
        httpClient: mock,
        timeout: const Duration(seconds: 1),
      );

      await expectLater(
        client.chatCompletions({'model': 'gpt-5.4-mini'}),
        throwsA(
          isA<NRouterTransportError>().having(
            (e) => e.message,
            'message',
            allOf(contains('within 1s'),
                contains('may already have been billed')),
          ),
        ),
      );
    });

    test('an injected client keeps the caller timeout, not the SDK default',
        () async {
      // The injection point survives the change: `httpClient` cannot carry a
      // deadline (package:http's Client interface has none), so `timeout:` is
      // the separate knob — and a 1 s bound firing proves the 600 s default is
      // not silently in force behind the injected client.
      final stopwatch = Stopwatch()..start();
      final mock = MockClient((request) async {
        await Future<void>.delayed(const Duration(seconds: 30));
        return http.Response('{}', 200);
      });
      final client = NRouter(
        apiKey: 'sk-nrouter-test',
        httpClient: mock,
        timeout: const Duration(seconds: 1),
      );
      expect(client.timeout, const Duration(seconds: 1));

      await expectLater(
        client.models(),
        throwsA(isA<NRouterTransportError>()),
      );
      stopwatch.stop();
      expect(stopwatch.elapsed, lessThan(const Duration(seconds: 10)));
    });

    test('a stream body outlives the buffered ceiling', () async {
      // The property that keeps a paid response intact. `timeout` here is
      // shorter than the gap before the first token, so a whole-request ceiling
      // would sever a stream the customer is already being billed for. Only the
      // wait for RESPONSE HEADERS is bounded, by `streamTimeout`.
      final mock = MockClient.streaming((request, bodyStream) async {
        await bodyStream.drain<void>();
        return http.StreamedResponse(
          () async* {
            await Future<void>.delayed(const Duration(milliseconds: 300));
            yield utf8.encode(
                'event: content_block_delta\ndata: {"delta":{"type":"text_delta","text":"hello"}}\n\n');
            yield utf8.encode(
                'event: message_stop\ndata: {"type":"message_stop"}\n\n');
          }(),
          200,
          headers: {'content-type': 'text/event-stream'},
        );
      });
      final client = NRouter(
        apiKey: 'sk-nrouter-test',
        httpClient: mock,
        timeout: const Duration(milliseconds: 10),
        streamTimeout: const Duration(seconds: 5),
      );

      final chunks = await client.messagesStream({'model': 'claude'}).toList();

      expect(chunks.single.delta, 'hello');
    });

    test('a stream whose headers never arrive fails on streamTimeout',
        () async {
      final mock = MockClient.streaming((request, bodyStream) async {
        await bodyStream.drain<void>();
        await Future<void>.delayed(const Duration(seconds: 30));
        return http.StreamedResponse(const Stream.empty(), 200);
      });
      final client = NRouter(
        apiKey: 'sk-nrouter-test',
        httpClient: mock,
        streamTimeout: const Duration(seconds: 1),
      );

      await expectLater(
        client.messagesStream({'model': 'claude'}).drain<void>(),
        throwsA(
          isA<NRouterTransportError>().having(
            (e) => e.message,
            'message',
            contains('start streaming within 1s'),
          ),
        ),
      );
    });
  });

  group('over the wire', () {
    test('messagesStream parses incremental Anthropic deltas', () async {
      late http.BaseRequest seen;
      final mock = MockClient.streaming((request, bodyStream) async {
        await bodyStream.drain<void>();
        seen = request;
        return http.StreamedResponse(
          Stream.fromIterable([
            utf8.encode(
                'event: content_block_delta\ndata: {"type":"content_block_delta","delta":{"type":"text_delta","text":"hel'),
            utf8.encode(
                'lo"}}\n\nevent: message_stop\ndata: {"type":"message_stop"}\n\n'),
          ]),
          200,
          headers: {
            'content-type': 'text/event-stream',
            'x-nr-request-id': 'req_stream',
          },
        );
      });
      final client = NRouter(apiKey: 'sk-nrouter-test', httpClient: mock);

      final chunks = await client.messagesStream({'model': 'claude'}).toList();

      expect(seen.headers['Accept'], 'text/event-stream');
      expect(jsonDecode((seen as http.Request).body)['stream'], isTrue);
      expect(chunks, hasLength(1));
      expect(chunks.single.delta, 'hello');
      expect(chunks.single.meta.requestId, 'req_stream');
    });

    // covers: SDK-10, SDK-12
    test('stream surfaces an in-band guardrail error as typed', () async {
      final mock = MockClient.streaming((request, bodyStream) async {
        await bodyStream.drain<void>();
        return http.StreamedResponse(
          Stream.value(utf8.encode(
            'event: error\ndata: {"error":{"type":"guardrail_blocked","message":"withheld by guardrail"}}\n\n',
          )),
          200,
          headers: {'content-type': 'text/event-stream'},
        );
      });
      final client = NRouter(apiKey: 'sk-nrouter-test', httpClient: mock);

      await expectLater(
        client.messagesStream({}).drain<void>(),
        throwsA(isA<NRouterGuardrailBlockedError>()),
      );
    });

    // covers: spec errors.guardrail_misconfigured — a type-only stream error
    // frame keeps the code and types as a non-retryable request error.
    test('stream types a type-only guardrail_misconfigured frame as a request error', () async {
      final mock = MockClient.streaming((request, bodyStream) async {
        await bodyStream.drain<void>();
        return http.StreamedResponse(
          Stream.value(utf8.encode(
            'event: error\ndata: {"error":{"type":"guardrail_misconfigured","message":"guardrail rule 7f9c2a1e-0000-4000-8000-000000000001 is misconfigured; fix it in the dashboard"}}\n\n',
          )),
          200,
          headers: {
            'content-type': 'text/event-stream',
            'x-nr-request-id': 'req_stream_misconfigured',
          },
        );
      });
      final client = NRouter(apiKey: 'sk-nrouter-test', httpClient: mock);

      Object? caught;
      try {
        await client.chatCompletionsStream({'model': 'nrouter/auto'}).drain<void>();
      } catch (error) {
        caught = error;
      }
      expect(caught, isA<NRouterRequestError>());
      final error = caught as NRouterRequestError;
      expect(error.body?.code, 'guardrail_misconfigured');
      expect(error.body?.requestId, 'req_stream_misconfigured');
      expect(error.isRetryable, isFalse);
    });

    // covers: spec errors.model_not_on_key_host, errors.host_not_allowed_for_key
    // — a type-only in-band stream frame keeps the code and is not retryable.
    for (final code in ['model_not_on_key_host', 'host_not_allowed_for_key']) {
      test('stream keeps the code of a type-only $code frame', () async {
        final mock = MockClient.streaming((request, bodyStream) async {
          await bodyStream.drain<void>();
          return http.StreamedResponse(
            Stream.value(utf8.encode(
              'event: error\ndata: {"error":{"type":"$code","message":"refused by the key default host"}}\n\n',
            )),
            200,
            headers: {'content-type': 'text/event-stream'},
          );
        });
        final client = NRouter(apiKey: 'sk-nrouter-test', httpClient: mock);

        Object? caught;
        try {
          await client.chatCompletionsStream({'model': 'm'}).drain<void>();
        } catch (error) {
          caught = error;
        }
        expect(caught, isA<NRouterOtherError>());
        final error = caught as NRouterOtherError;
        expect(error.body?.code, code);
        expect(error.isRetryable, isFalse);
      });
    }

    test('stream rejects EOF without a protocol terminator', () async {
      final mock = MockClient.streaming((request, bodyStream) async {
        await bodyStream.drain<void>();
        return http.StreamedResponse(
          Stream.value(utf8.encode('data: {"delta":"partial"}\n\n')),
          200,
          headers: {'content-type': 'text/event-stream'},
        );
      });
      final client = NRouter(apiKey: 'sk-nrouter-test', httpClient: mock);

      await expectLater(
        client.responsesStream({}).drain<void>(),
        throwsA(isA<NRouterTransportError>()),
      );
    });

    test('stream handles non-JSON keepalives, CR-only boundaries, and trailing event', () async {
      final mock = MockClient.streaming((request, bodyStream) async {
        await bodyStream.drain<void>();
        return http.StreamedResponse(
          Stream.value(utf8.encode(
            ': keep-alive\r\r'
            'data: ping\r\r'
            'data: {"choices":[{"delta":{"content":"  def foo():"}}]}\n\n'
            'data: [DONE]',
          )),
          200,
          headers: {'content-type': 'text/event-stream'},
        );
      });
      final client = NRouter(apiKey: 'sk-nrouter-test', httpClient: mock);

      final chunks = await client.chatCompletionsStream({}).toList();
      expect(chunks, hasLength(1));
      expect(chunks.single.delta, '  def foo():');
    });

    test('a call carries the key and returns the gateway metadata', () async {
      late http.Request seen;
      final mock = MockClient((request) async {
        seen = request;
        return http.Response(
          jsonEncode({'choices': []}),
          200,
          headers: {
            'content-type': 'application/json',
            'x-nr-request-id': 'req_42',
            'x-nr-request-cost': '0.00042',
            'x-nr-cost-status': 'exact',
            'x-nr-input-tokens': '11',
          },
        );
      });

      final client = NRouter(apiKey: 'sk-nrouter-test', httpClient: mock);
      final result =
          await client.chatCompletions({'model': 'claude-sonnet-4-5'});

      expect(seen.headers['Authorization'], 'Bearer sk-nrouter-test');
      expect(seen.url.path, '/v1/chat/completions');
      expect(result.meta.requestId, 'req_42');
      expect(result.meta.cost, 0.00042);
      expect(result.meta.inputTokens, 11);
    });

    test('a non-JSON 2xx refuses instead of reporting an empty success',
        () async {
      // /v1/audio/speech returns audio. Decoded as JSON it becomes {} — the
      // caller is billed and receives nothing, while the call reports 200.
      final mock = MockClient((request) async => http.Response(
            'binary-audio',
            200,
            headers: {
              'content-type': 'audio/mpeg',
              'x-nr-request-cost': '0.004'
            },
          ));
      final client = NRouter(apiKey: 'sk-nrouter-test', httpClient: mock);
      await expectLater(
        client.post('/audio/speech', {}),
        throwsA(isA<NRouterTransportError>()),
      );
    });

    test('bytes returns the raw body a non-JSON endpoint sent', () async {
      final mock = MockClient((request) async => http.Response(
            'binary-audio',
            200,
            headers: {
              'content-type': 'audio/mpeg',
              'x-nr-request-cost': '0.004'
            },
          ));
      final client = NRouter(apiKey: 'sk-nrouter-test', httpClient: mock);
      final raw = await client.bytes('/audio/speech', {});
      expect(String.fromCharCodes(raw.bytes), 'binary-audio');
      expect(raw.meta.cost, 0.004);
    });

    test('a 2xx with unparseable JSON is a failure, not an empty success',
        () async {
      // Truncated mid-stream. The request was BILLED; returning {} reports
      // success with nothing in it.
      final mock = MockClient((request) async => http.Response(
            '{"choices":[{"message":',
            200,
            headers: {
              'content-type': 'application/json',
              'x-nr-request-cost': '0.004',
            },
          ));
      final client = NRouter(apiKey: 'sk-nrouter-test', httpClient: mock);
      await expectLater(
        client.chatCompletions({}),
        throwsA(isA<NRouterTransportError>()),
      );
    });

    test('audio transcriptions sends multipart with a named file part',
        () async {
      // The gateway requires multipart/form-data with a binary `file` here;
      // sent as JSON the endpoint is unreachable.
      late http.BaseRequest seen;
      String body = '';
      final mock = MockClient.streaming((request, bodyStream) async {
        seen = request;
        body = String.fromCharCodes(await bodyStream.toBytes());
        return http.StreamedResponse(
          Stream.value(utf8.encode('{"text":"hello"}')),
          200,
          headers: {'content-type': 'application/json'},
        );
      });

      final client = NRouter(apiKey: 'sk-nrouter-test', httpClient: mock);
      final result = await client.audioTranscriptions(
        utf8.encode('fake-audio'),
        'speech.mp3',
        fields: {'model': 'whisper-1'},
      );

      expect(seen.headers['content-type'], startsWith('multipart/form-data'));
      expect(body, contains('name="file"'));
      // The extension is load-bearing: providers pick their decoder from it.
      expect(body, contains('speech.mp3'));
      expect(body, contains('name="model"'));
      expect(body, contains('fake-audio'));
      expect(result.body['text'], 'hello');
    });

    test('a gateway error becomes its typed exception with metadata', () async {
      final mock = MockClient((request) async => http.Response(
            jsonEncode({
              'error': {'message': 'slow down', 'code': 'tpm_limit_exceeded'}
            }),
            429,
            headers: {
              'content-type': 'application/json',
              'x-nr-request-id': 'req_9',
              'x-nr-limit-source': 'tpm',
            },
          ));

      final client = NRouter(apiKey: 'sk-nrouter-test', httpClient: mock);

      await expectLater(
        client.chatCompletions({}),
        throwsA(
          isA<NRouterRateLimitError>()
              .having((e) => e.body?.code, 'code', 'tpm_limit_exceeded')
              .having((e) => e.body?.limitSource, 'limitSource', 'tpm')
              .having((e) => e.body?.requestId, 'requestId', 'req_9')
              .having((e) => e.isRetryable, 'isRetryable', isTrue),
        ),
      );
    });

    test('the repeated failure cooldown keeps its headers and suppresses retry',
        () async {
      var calls = 0;
      final mock = MockClient((request) async {
        calls++;
        expect(request.method, 'POST');
        return http.Response(
          '{"error":{"code":"repeated_failed_request","message":"check the request before trying again"}}',
          429,
          headers: {
            'content-type': 'application/json',
            'x-nr-limit-source': 'repeated_failure',
            'retry-after': '60',
          },
        );
      });
      final client = NRouter(apiKey: 'sk-nrouter-test', httpClient: mock);
      await expectLater(
        client.chatCompletions({}),
        throwsA(isA<NRouterRateLimitError>()
            .having((e) => e.body?.status, 'status', 429)
            .having((e) => e.body?.code, 'code', 'repeated_failed_request')
            .having((e) => e.body?.limitSource, 'limitSource', 'repeated_failure')
            .having((e) => e.body?.retryAfter, 'retryAfter', 60)
            .having((e) => e.isRetryable, 'isRetryable', isFalse)),
      );
      expect(calls, 1);
    });

    test('a bare error envelope still yields a typed error with its code',
        () async {
      // A proxy that unwraps `error` must not downgrade a typed error. Assert
      // the CODE, not just the type — the HTTP-status fallback would produce
      // the same type for a 402 even if the bare envelope were ignored.
      final mock = MockClient((request) async => http.Response(
            jsonEncode(
                {'message': 'no credits', 'code': 'insufficient_credits'}),
            402,
            headers: {'content-type': 'application/json'},
          ));

      final client = NRouter(apiKey: 'sk-nrouter-test', httpClient: mock);
      await expectLater(
        client.chatCompletions({}),
        throwsA(
          isA<NRouterCreditError>()
              .having((e) => e.body?.code, 'code', 'insufficient_credits')
              .having((e) => e.body?.message, 'message', 'no credits'),
        ),
      );
    });

    test('named helpers cover every remaining gateway operation', () async {
      late http.Request seen;
      final mock = MockClient((request) async {
        seen = request;
        final binary = request.url.path == '/v1/audio/speech' ||
            request.url.path.endsWith('/content');
        return http.Response(
          binary ? 'bytes' : '{}',
          200,
          headers: {
            'content-type':
                binary ? 'application/octet-stream' : 'application/json'
          },
        );
      });
      final client = NRouter(apiKey: 'sk-nrouter-test', httpClient: mock);

      await client.completions({});
      expect(seen.url.path, '/v1/completions');
      await client.imagesGenerations({});
      expect(seen.url.path, '/v1/images/generations');
      await client.countTokens({});
      expect(seen.url.path, '/v1/messages/count_tokens');
      await client.model('provider/model one');
      expect(seen.url.toString(), contains('/v1/models/provider/model%20one'));
      await client.createVideo({});
      expect(seen.url.path, '/v1/videos');
      await client.retrieveVideo('video/one');
      expect(seen.url.toString(), contains('/v1/videos/video%2Fone'));
      await client.audioSpeech({});
      expect(seen.url.path, '/v1/audio/speech');
      await client.downloadVideoContent('video/one');
      expect(seen.url.toString(), contains('/v1/videos/video%2Fone/content'));
    });

    test('NRouterMemory manages messages and rejects forbidden tenancy keys', () async {
      final mem = NRouterMemory();
      await mem.add({'role': 'user', 'content': 'Hello'});
      await mem.add({'role': 'assistant', 'content': 'Hi!'});
      final msgs = await mem.messages();
      expect(msgs.length, 2);

      expect(
        () => mem.add({'role': 'user', 'content': 'evil', 'organization_id': 'org_123'}),
        throwsA(isA<NRouterConfigurationError>()),
      );

      await mem.clear();
      final cleared = await mem.messages();
      expect(cleared.length, 0);

      // Developer and tool roles
      await mem.add({'role': 'developer', 'content': 'sys prompt'});
      await mem.add({'role': 'tool', 'content': 'tool res'});

      // Assistant with tool_calls and null content
      await mem.add({'role': 'assistant', 'content': null, 'tool_calls': [{'id': 'c1'}]});
      final updated = await mem.messages();
      expect(updated.length, 3);
      expect(updated[0]['role'], 'developer');
      expect(updated[1]['role'], 'tool');
      expect(updated[2]['role'], 'assistant');

      // Sliding window via messages
      final windowed = await mem.messages(maxMessages: 2, preserveSystem: true);
      expect(windowed.length, 2);
      expect(windowed[0]['role'], 'developer');
      expect(windowed[1]['role'], 'assistant');
    });

    test('slidingWindow helper prunes messages and preserves system', () {
      final msgs = [
        {'role': 'system', 'content': 'sys'},
        {'role': 'user', 'content': '1'},
        {'role': 'assistant', 'content': '2'},
        {'role': 'user', 'content': '3'},
        {'role': 'assistant', 'content': '4'},
      ];
      final pruned = slidingWindow(msgs, 3, preserveSystem: true);
      expect(pruned.length, 3);
      expect(pruned[0]['role'], 'system');
      expect(pruned[1]['content'], '3');
      expect(pruned[2]['content'], '4');
    });

    test('prompt helpers and system variable conflicts', () {
      final sel = promptTemplate('tpl_123', {'customer': 'Acme'});
      expect(sel.templateId, 'tpl_123');
      expect(sel.variables['customer'], 'Acme');

      expect(() => promptTemplate('   '), throwsA(isA<NRouterConfigurationError>()));

      final merged = sel.withVersion('  ver_456  ').withVariables({'customer': 'Beta', 'user': 'Alice'});
      expect(merged.versionId, 'ver_456');
      expect(merged.variables['customer'], 'Beta');
      expect(merged.variables['user'], 'Alice');

      final extra = <String, dynamic>{};
      merged.applyTo(extra);
      expect(extra[promptTemplateIdField], 'tpl_123');
      expect(extra[promptVersionIdField], 'ver_456');
      expect(promptWireFields, ['nrouter_prompt_template_id', 'nrouter_prompt_version_id', 'nrouter_prompt_variables']);

      final conflicts = systemVariableConflicts({
        'user_id': 'u1',
        'custom': 'val',
        'org_name': 'orgX',
        'timestamp': 123,
      });
      expect(conflicts, ['org_name', 'timestamp', 'user_id']);
    });

    test('prompt version pin is trimmed, cleared when blank and never sent alone', () {
      expect(promptTemplate('tpl', null, '  ver  ').versionId, 'ver');
      expect(promptTemplate('tpl', null, '   ').versionId, isNull);
      expect(promptTemplate('tpl').versionId, isNull);

      final pinned = promptTemplate('tpl', {'a': '1'}, 'ver');
      expect(pinned.withVersion('next').variables, {'a': '1'});
      expect(pinned.withVersion('   ').versionId, isNull);
      expect(pinned.withVersion(null).versionId, isNull);

      final cleared = <String, dynamic>{};
      promptTemplate('tpl').applyTo(cleared);
      expect(cleared, {'nrouter_prompt_template_id': 'tpl'});

      final alone = <String, dynamic>{};
      promptVariables({'a': '1'}).withVersion('ver').applyTo(alone);
      expect(alone, {
        'nrouter_prompt_variables': {'a': '1'},
      });
    });

    test('renderPrompt safely interpolates variables', () {
      // 1. Whitespace tolerance & type formatting
      final tpl = 'Hello {{name}}! Age: {{  age  }}, active: {{ active }}.';
      final out = renderPrompt(tpl, {'name': 'Alice', 'age': 30, 'active': true});
      expect(out, 'Hello Alice! Age: 30, active: true.');

      // 2. Single-pass non-recursive expansion
      final tpl2 = 'Value: {{a}}';
      final out2 = renderPrompt(tpl2, {'a': '{{b}}', 'b': 'final'});
      expect(out2, 'Value: {{b}}');

      // 3. Metacharacter safety ($1, $&, escapes)
      final tpl3 = 'Price: {{price}}, Path: {{path}}';
      final out3 = renderPrompt(tpl3, {'price': r'$100', 'path': r'C:\test\1'});
      expect(out3, r'Price: $100, Path: C:\test\1');

      // 4. Non-strict preserves missing tokens
      final tpl4 = 'Greeting: {{hello}}, missing: {{world}}';
      final out4 = renderPrompt(tpl4, {'hello': 'hi'});
      expect(out4, 'Greeting: hi, missing: {{world}}');

      // 5. Strict throws error on missing tokens
      expect(
        () => renderPrompt(tpl4, {'hello': 'hi'}, const RenderPromptOptions(strict: true)),
        throwsA(isA<NRouterConfigurationError>()),
      );

      // 6. System variables override
      final tpl5 = 'Model: {{model}}, User: {{user}}';
      final out5 = renderPrompt(
        tpl5,
        {'model': 'caller-model', 'user': 'alice'},
        const RenderPromptOptions(systemVariables: {'model': 'claude-3-7-sonnet'}),
      );
      expect(out5, 'Model: claude-3-7-sonnet, User: alice');
    });


    test('media audio validation and video polling', () async {
      for (final fmt in ['mp3', 'opus', 'aac', 'flac', 'wav', 'pcm', 'MP3']) {
        expect(() => validateAudioFormat(fmt), returnsNormally);
      }
      expect(
        () => validateAudioFormat('unsupported_fmt'),
        throwsA(isA<NRouterConfigurationError>()),
      );

      final client = NRouter(
        apiKey: 'sk-nrouter-test',
        baseUrl: 'http://127.0.0.1:9/v1',
        httpClient: MockClient((req) async {
          return http.Response(
            '{"id":"vid_123","status":"completed"}',
            200,
            headers: {'content-type': 'application/json'},
          );
        }),
      );

      final video = await client.waitForVideo('vid_123', pollInterval: const Duration(milliseconds: 10));
      expect(video.body['status'], 'completed');
    });

    test('sampling policy adheres to Claude rules', () {
      expect(isClaudeModel('claude-3-opus'), isTrue);
      expect(isClaudeModel('sonnet-4-5'), isTrue);
      expect(isClaudeModel('haiku-3-5'), isTrue);
      expect(isClaudeModel('opus-4'), isTrue);
      expect(isClaudeModel('custom-model', 'anthropic'), isTrue);
      expect(isClaudeModel('gpt-4o', 'openai'), isFalse);

      final empty = buildSamplingParams(advanced: false, model: 'claude-3', temperature: 0.7, topP: 0.9);
      expect(empty.isEmpty, isTrue);

      final claude = buildSamplingParams(advanced: true, model: 'claude-3-opus', temperature: 0.7, topP: 0.9);
      expect(claude.containsKey('temperature'), isFalse);
      expect(claude['top_p'], 0.9);

      final gpt = buildSamplingParams(advanced: true, model: 'gpt-4o', provider: 'openai', temperature: 0.7, topP: 0.9);
      expect(gpt['temperature'], 0.7);
      expect(gpt['top_p'], 0.9);

      expect(
        () => buildSamplingParams(advanced: true, model: 'gpt-4o', temperature: -1.0),
        throwsA(isA<NRouterConfigurationError>()),
      );
      expect(
        () => buildSamplingParams(advanced: true, model: 'gpt-4o', topP: 1.5),
        throwsA(isA<NRouterConfigurationError>()),
      );

      final normalized = NRouter.normalizeAnthropicMessages({
        'model': 'claude-sonnet-4-5',
        'system': 'Initial system',
        'messages': [
          {'role': 'system', 'content': 'Turn system'},
          {'role': 'user', 'content': 'Hello'},
        ],
        'max_completion_tokens': 1024,
        'stop': 'Human:',
      });
      expect(normalized['system'], 'Initial system\n\nTurn system');
      expect((normalized['messages'] as List).length, 1);
      expect(normalized['max_tokens'], 1024);
      expect(normalized['stop_sequences'], ['Human:']);
    });

    test('over the wire retry-after parsing and jittered backoff bounds', () {
      final now = DateTime.utc(2026, 8, 27, 12, 0, 0);

      // Delta-seconds
      expect(parseRetryAfter('45', now), 45);
      expect(parseRetryAfter('  120  ', now), 120);
      expect(parseRetryAfter('999999', now), maxRetryAfterSeconds);

      // Invalid delta
      expect(parseRetryAfter('-10', now), isNull);
      expect(parseRetryAfter('12.5', now), isNull);
      expect(parseRetryAfter('not-a-number', now), isNull);
      expect(parseRetryAfter(null, now), isNull);
      expect(parseRetryAfter('', now), isNull);

      // HTTP-date
      expect(
        parseRetryAfter('Thu, 27 Aug 2026 12:01:00 GMT', now),
        60,
      );
      expect(
        parseRetryAfter('Thu, 27 Aug 2026 11:59:00 GMT', now),
        0,
      );

      // computeJitteredBackoff
      final d0 = computeJitteredBackoff(
        attempt: 0,
        baseDelay: const Duration(seconds: 1),
        maxDelay: const Duration(seconds: 10),
        jitterFactor: 0.0,
      );
      expect(d0.inMilliseconds, 1000);

      final d2 = computeJitteredBackoff(
        attempt: 2,
        baseDelay: const Duration(seconds: 1),
        maxDelay: const Duration(seconds: 10),
        jitterFactor: 0.0,
      );
      expect(d2.inMilliseconds, 4000);

      final dHuge = computeJitteredBackoff(
        attempt: 100,
        baseDelay: const Duration(seconds: 1),
        maxDelay: const Duration(seconds: 8),
        jitterFactor: 0.0,
      );
      expect(dHuge.inMilliseconds, 8000);

      final dRetry = computeJitteredBackoff(
        attempt: 0,
        retryAfterSeconds: 5,
        maxDelay: const Duration(seconds: 10),
        jitterFactor: 0.0,
      );
      expect(dRetry.inMilliseconds, 5000);

      final dRetryFloor = computeJitteredBackoff(
        attempt: 0,
        retryAfterSeconds: 3600,
        maxDelay: const Duration(seconds: 30),
        jitterFactor: 0.5,
      );
      expect(dRetryFloor.inMilliseconds, greaterThanOrEqualTo(3600000));
      expect(dRetryFloor.inMilliseconds, lessThanOrEqualTo(5400000));
    });

    test('redacts keys and formats gateway error envelopes', () {
      const msg = 'Invalid key sk-nrouter-live-12345678 or sk-ant-api03-abcdef123';
      final redacted = redactKeys(msg);
      expect(redacted, contains('sk-nrouter-***'));
      expect(redacted, contains('sk-***'));
      expect(redactKeys(redacted), redacted); // idempotent

      final parsed = parseGatewayErrorEnvelope({
        'error': {
          'message': 'Failed with sk-nrouter-test-abcdef',
          'code': 'invalid_request_error',
          'param': 'model',
          'type': 'invalid_request_error',
        }
      });
      expect(parsed.code, 'invalid_request_error');
      expect(parsed.param, 'model');
      expect(parsed.type, 'invalid_request_error');
      expect(parsed.message, contains('sk-nrouter-***'));

      final err = NRouterError.fromCode(const NRouterErrorBody(
        message: 'model secret-key sk-nrouter-live-999 not found',
        code: 'model_not_found',
        param: 'model',
        type: 'invalid_request_error',
        status: 404,
        requestId: 'req_123',
      ));
      expect(err.body!.param, 'model');
      expect(err.body!.type, 'invalid_request_error');
      final formatted = formatNRouterError(err);
      expect(formatted, contains('HTTP 404'));
      expect(formatted, contains('code=model_not_found'));
      expect(formatted, contains('param=model'));
      expect(formatted, contains('requestId=req_123'));
      expect(formatted, contains('sk-nrouter-***'));
      expect(err.toString(), contains('sk-nrouter-***'));
    });

    test('trace routing and context injection', () async {
      // 1. CRLF rejection
      expect(
        () => NRouter(apiKey: 'sk-nrouter-test', traceId: 'tr\r\nbad'),
        throwsA(isA<NRouterConfigurationError>()),
      );
      expect(
        () => NRouter(apiKey: 'sk-nrouter-test', sessionId: 'ses\nbad'),
        throwsA(isA<NRouterConfigurationError>()),
      );

      // 2. HTTP header transmission
      String? receivedLang;
      String? receivedTrace;
      String? receivedSess;

      final mockClient = MockClient((request) async {
        receivedLang = request.headers['x-nr-client-language'];
        receivedTrace = request.headers['x-nr-trace-id'];
        receivedSess = request.headers['x-nr-session-id'];
        return http.Response(
          '{"data": []}',
          200,
          headers: {'content-type': 'application/json', 'x-nr-request-id': 'req-dart-999'},
        );
      });

      final client = NRouter(
        apiKey: 'sk-nrouter-test',
        httpClient: mockClient,
        traceId: 'tr-dart-123',
        sessionId: 'ses-dart-456',
      );

      expect(client.traceId, 'tr-dart-123');
      expect(client.sessionId, 'ses-dart-456');

      final res = await client.models();
      expect(receivedLang, 'dart');
      expect(receivedTrace, 'tr-dart-123');
      expect(receivedSess, 'ses-dart-456');

      // 3. extractTraceHeaders
      final th = extractTraceHeaders(res.meta);
      expect(th['x-nr-request-id'], 'req-dart-999');

      final thMap = extractTraceHeadersFromMap({
        'x-nr-trace-id': 'tr-srv-1',
        'x-nr-session-id': 'ses-srv-2',
      });
      expect(thMap['x-nr-trace-id'], 'tr-srv-1');
      expect(thMap['x-nr-session-id'], 'ses-srv-2');

      // 4. withTraceContext
      final orig = {'authorization': 'Bearer token'};
      final ctx = withTraceContext(orig, traceId: 'tr-sub', sessionId: 'ses-sub');
      expect(ctx['x-nr-trace-id'], 'tr-sub');
      expect(ctx['x-nr-session-id'], 'ses-sub');
      expect(ctx['authorization'], 'Bearer token');

      expect(
        () => withTraceContext(orig, traceId: 'tr\rbad'),
        throwsA(isA<NRouterConfigurationError>()),
      );
      expect(
        () => withTraceContext(orig, sessionId: 'ses\nbad'),
        throwsA(isA<NRouterConfigurationError>()),
      );
    });
    test('parses fundingSource and allowanceReset', () {
      final meta = NRouterResponseMeta.fromHeaders({
        'x-nr-funding-source': 'allowance',
        'x-nr-allowance-reset': '86400',
      });
      expect(meta.fundingSource, 'allowance');
      expect(meta.allowanceReset, 86400);
    });

    test('plan limits map to CreditError', () {
      final meta1 = NRouterResponseMeta.fromHeaders({'x-nr-limit-source': 'plan_allowance_exhausted'});
      final err1 = NRouterError.fromCode(NRouterErrorBody(
        message: 'msg',
        code: meta1.limitSource,
        status: 402,
        limitSource: meta1.limitSource,
      ));
      expect(err1, isA<NRouterCreditError>());
      expect(err1.body?.code, 'plan_allowance_exhausted');

      final meta2 = NRouterResponseMeta.fromHeaders({'x-nr-limit-source': 'plan_required'});
      final err2 = NRouterError.fromCode(NRouterErrorBody(
        message: 'msg',
        code: meta2.limitSource,
        status: 402,
        limitSource: meta2.limitSource,
      ));
      expect(err2, isA<NRouterCreditError>());
      expect(err2.body?.code, 'plan_required');
    });

    test('tags and compress headers are sent and reject CRLF', () async {
      expect(
        () => NRouter(apiKey: 'sk-nrouter-test', tags: 'tag\nbad'),
        throwsA(isA<NRouterConfigurationError>()),
      );
      expect(
        () => NRouter(apiKey: 'sk-nrouter-test', compress: 'comp\rbad'),
        throwsA(isA<NRouterConfigurationError>()),
      );

      final client = MockClient((req) async {
        expect(req.headers['x-nr-tags'], 'env:prod,app:core');
        expect(req.headers['x-nr-compress'], 'on');
        expect(req.headers['x-nr-client-language'], 'dart');
        return http.Response(
          jsonEncode({'choices': []}),
          200,
          headers: {'content-type': 'application/json', 'x-nr-request-id': 'req-1'},
        );
      });

      final nr = NRouter(
        apiKey: 'sk-nrouter-test',
        httpClient: client,
        tags: 'env:prod,app:core',
        compress: 'on',
      );
      final res = await nr.post('/test', {'foo': 'bar'});
      expect(res.meta.requestId, 'req-1');

      final offClient = MockClient((req) async {
        expect(req.headers['x-nr-compress'], 'off');
        return http.Response(
          jsonEncode({'choices': []}),
          200,
          headers: {'content-type': 'application/json', 'x-nr-request-id': 'req-2'},
        );
      });
      final nrOff = NRouter(
        apiKey: 'sk-nrouter-test',
        httpClient: offClient,
        compress: 'off',
      );
      final resOff = await nrOff.post('/test', {'foo': 'bar'});
      expect(resOff.meta.requestId, 'req-2');
    });

    test('guardrail blocked error preserves guardrails and meta', () {
      final meta = NRouterResponseMeta.fromHeaders({
        'x-nr-request-id': 'req-guard-1',
        'x-nr-guardrails': 'blocked',
      });
      final err = NRouterError.fromCode(NRouterErrorBody(
        message: 'Request blocked by safety policy',
        status: 400,
        guardrails: 'blocked',
        meta: meta,
      ));

      expect(err, isA<NRouterGuardrailBlockedError>());
      expect(err.guardrails, 'blocked');
      expect(err.meta?.requestId, 'req-guard-1');
      expect(err.meta?.guardrails, 'blocked');
      expect(err.requestId, 'req-guard-1');
    });

    test('response meta cacheAgeSeconds and isPriced', () {
      final metaPriced = NRouterResponseMeta.fromHeaders({
        'x-nr-request-cost': '0.0025',
        'x-nr-cost-status': 'exact',
        'x-nr-response-cache-age': '42',
      });
      expect(metaPriced.isPriced, isTrue);
      expect(metaPriced.cacheAgeSeconds, 42);

      final metaByok = NRouterResponseMeta.fromHeaders({
        'x-nr-request-cost': '0',
        'x-nr-cost-status': 'byok',
      });
      expect(metaByok.isPriced, isFalse);

      final metaUnpriced = NRouterResponseMeta.fromHeaders({});
      expect(metaUnpriced.isPriced, isFalse);
      expect(metaUnpriced.cacheAgeSeconds, 0);
    });

    test('nrouter_optimize passes through on the wire and cost_band_unsatisfiable throws NRouterRequestError', () async {
      final seenStrategies = <String?>[];
      final mock = MockClient((request) async {
        final decoded = jsonDecode(request.body) as Map<String, dynamic>;
        seenStrategies.add(decoded['nrouter_optimize'] as String?);
        if (decoded['nrouter_cost_band'] == 'low' &&
            decoded['nrouter_optimize'] == 'cost') {
          return http.Response(
            jsonEncode({
              'error': {
                'type': 'invalid_request_error',
                'code': 'cost_band_unsatisfiable',
                'message': 'zero eligible models in low band',
              }
            }),
            400,
            headers: {
              'content-type': 'application/json',
              'x-nr-request-id': 'req_band_0',
            },
          );
        }
        return http.Response(
          jsonEncode({'choices': []}),
          200,
          headers: {
            'content-type': 'application/json',
            'x-nr-request-id': 'req_auto_ok',
          },
        );
      });

      final client = NRouter(apiKey: 'sk-nrouter-test', httpClient: mock);
      for (final strategy in ['quality', 'balanced', 'cost']) {
        final res = await client.chatCompletions({
          'model': 'nrouter/auto',
          'messages': [
            {'role': 'user', 'content': 'hello'}
          ],
          'nrouter_optimize': strategy,
        });
        expect(res.meta.requestId, 'req_auto_ok');
      }
      expect(seenStrategies, ['quality', 'balanced', 'cost']);

      await expectLater(
        client.chatCompletions({
          'model': 'nrouter/auto',
          'messages': [
            {'role': 'user', 'content': 'hello'}
          ],
          'nrouter_optimize': 'cost',
          'nrouter_cost_band': 'low',
        }),
        throwsA(
          isA<NRouterRequestError>()
              .having((e) => e.body?.code, 'code', 'cost_band_unsatisfiable')
              .having((e) => e.isRetryable, 'isRetryable', isFalse),
        ),
      );
    });

    // AUTO-55, COST-16, COST-50, AUTO-14, AUTO-70
    test('nrouter/auto wire round-trip forwards routing fields, extracts meta, and classifies wire errors', () async {
      final seenRequests = <Map<String, dynamic>>[];
      var callIndex = 0;
      final mock = MockClient((request) async {
        final decoded = jsonDecode(request.body) as Map<String, dynamic>;
        seenRequests.add(decoded);
        callIndex++;
        if (callIndex == 1) {
          return http.Response(
            jsonEncode({'id': 'chatcmpl-auto', 'choices': []}),
            200,
            headers: {
              'content-type': 'application/json',
              'x-nr-request-id': 'req_auto_wire_200',
              'x-nr-model': 'openai/gpt-4o-mini',
              'x-nr-routing': 'auto:cost',
              'x-nr-attempts': '2',
              'x-nr-funding-source': 'credits',
            },
          );
        }
        if (callIndex == 2) {
          return http.Response(
            jsonEncode({
              'error': {
                'type': 'invalid_request_error',
                'code': 'image_input_unsupported',
                'message': 'selected route does not support image input',
              }
            }),
            400,
            headers: {
              'content-type': 'application/json',
              'x-nr-request-id': 'req_auto_img_400',
            },
          );
        }
        if (callIndex == 3) {
          return http.Response(
            jsonEncode({
              'error': {
                'type': 'invalid_request_error',
                'code': 'fallback_not_allowed',
                'message': 'nrouter_fallbacks is not allowed with nrouter/auto',
              }
            }),
            400,
            headers: {
              'content-type': 'application/json',
              'x-nr-request-id': 'req_auto_fb_400',
            },
          );
        }
        return http.Response(
          jsonEncode({
            'error': {
              'type': 'conflict_error',
              'code': 'byok_credential_unavailable',
              'message': 'BYOK credential unavailable for provider',
            }
          }),
          409,
          headers: {
            'content-type': 'application/json',
            'x-nr-request-id': 'req_auto_byok_409',
          },
        );
      });

      final client = NRouter(apiKey: 'sk-nrouter-test', httpClient: mock);

      // 1. Successful 200 round-trip with nrouter_optimize, nrouter_cost_band, nrouter_fallbacks
      final ok = await client.chatCompletions({
        'model': 'nrouter/auto',
        'messages': [
          {'role': 'user', 'content': 'hello'}
        ],
        'nrouter_optimize': 'cost',
        'nrouter_cost_band': 'low',
        'nrouter_fallbacks': ['openai/gpt-4o-mini', 'anthropic/claude-3-5-haiku'],
      });
      expect(seenRequests[0]['model'], 'nrouter/auto');
      expect(seenRequests[0]['nrouter_optimize'], 'cost');
      expect(seenRequests[0]['nrouter_cost_band'], 'low');
      expect(seenRequests[0]['nrouter_fallbacks'],
          ['openai/gpt-4o-mini', 'anthropic/claude-3-5-haiku']);
      expect(ok.meta.requestId, 'req_auto_wire_200');
      expect(ok.meta.model, 'openai/gpt-4o-mini');
      expect(ok.meta.routing, 'auto:cost');
      expect(ok.meta.attempts, 2);
      expect(ok.meta.fundingSource, 'credits');

      // 2. 400 image_input_unsupported
      await expectLater(
        client.chatCompletions({
          'model': 'nrouter/auto',
          'messages': [
            {'role': 'user', 'content': 'describe image'}
          ],
          'nrouter_optimize': 'quality',
        }),
        throwsA(
          isA<NRouterRequestError>()
              .having((e) => e.body?.code, 'code', 'image_input_unsupported')
              .having((e) => e.body?.status, 'status', 400)
              .having((e) => e.isRetryable, 'isRetryable', isFalse),
        ),
      );

      // 3. 400 fallback_not_allowed
      await expectLater(
        client.chatCompletions({
          'model': 'nrouter/auto',
          'messages': [
            {'role': 'user', 'content': 'hello'}
          ],
          'nrouter_optimize': 'balanced',
          'nrouter_fallbacks': ['openai/gpt-4o-mini'],
        }),
        throwsA(
          isA<NRouterRequestError>()
              .having((e) => e.body?.code, 'code', 'fallback_not_allowed')
              .having((e) => e.body?.status, 'status', 400)
              .having((e) => e.isRetryable, 'isRetryable', isFalse),
        ),
      );

      // 4. 409 byok_credential_unavailable
      await expectLater(
        client.chatCompletions({
          'model': 'nrouter/auto',
          'messages': [
            {'role': 'user', 'content': 'hello'}
          ],
          'nrouter_optimize': 'cost',
          'nrouter_cost_band': 'mid',
        }),
        throwsA(
          isA<NRouterOtherError>()
              .having((e) => e.body?.code, 'code', 'byok_credential_unavailable')
              .having((e) => e.body?.status, 'status', 409)
              .having((e) => e.isRetryable, 'isRetryable', isFalse),
        ),
      );
    });

    test('model() rejects traversal and injection before network IO', () async {
      final seen = <String>[];
      final mock = MockClient((request) async {
        seen.add(request.url.path);
        return http.Response(
          '{"id":"ok","object":"model","created":0,"owned_by":"nrouter"}',
          200,
          headers: {'content-type': 'application/json'},
        );
      });
      final client = NRouter(apiKey: 'sk-nrouter-test', httpClient: mock);

      const badIds = [
        '',
        '  ',
        '.',
        '..',
        '/openai/gpt-5.4-nano',
        'openai/gpt-5.4-nano/',
        'openai//gpt-5.4-nano',
        'openai/ /gpt-5.4-nano',
        'openai/../secret',
        'openai/%2e%2e/admin',
        'openai/%2E%2E/admin',
        '%2e',
        '%2e%2e',
        'openai/%2f/admin',
        'openai%2f..%2fadmin',
        'openai\\secret',
        'openai/%5c../admin',
        'openai/gpt?x=1',
        'openai/gpt%3Fx=1',
        'openai/gpt#frag',
        'openai/gpt%23frag',
        'openai/gpt\n',
        'openai/gpt\x00',
        'openai/gpt%00',
        'openai/gpt\x7f',
      ];
      for (final bad in badIds) {
        await expectLater(
          client.model(bad),
          throwsA(isA<NRouterConfigurationError>()),
        );
      }
      expect(seen, isEmpty);

      await client.model('gpt-5.4-nano');
      await client.model('openai/gpt-5.4-nano');
      expect(seen, ['/v1/models/gpt-5.4-nano', '/v1/models/openai/gpt-5.4-nano']);
    });

    test('decisions hits wire and createDecision validates and decodes typed answers',
        () async {
      final seen = <String>[];
      final mock = MockClient((request) async {
        seen.add(request.url.path);
        return http.Response(
          jsonEncode({
            'id': 'dec_dart_1',
            'object': 'decision',
            'model': 'google/gemini-decision-1',
            'answers': {
              'escalate': {
                'type': 'noul',
                'probability': 0.85,
                'confidence': 0.70,
              },
              'intent': {
                'type': 'choice',
                'choice': 'refund',
                'probabilities': {'refund': 0.9, 'support': 0.1},
                'confidence': 0.8,
              },
              'severity': {
                'type': 'rubric',
                'score': 0.75,
                'probabilities': {'low': 0.1, 'medium': 0.3, 'high': 0.6},
                'confidence': 0.7,
              },
            },
            'usage': {
              'input_tokens': 14,
              'output_tokens': 0,
              'total_tokens': 14,
            },
          }),
          200,
          headers: {
            'content-type': 'application/json',
            'x-nr-request-id': 'req_dec_dart_1',
          },
        );
      });
      final client = NRouter(apiKey: 'sk-nrouter-test', httpClient: mock);

      // Raw transport wrapper hits /v1/decisions.
      await client.decisions({
        'model': 'google/gemini-decision-1',
        'input': 'ping',
        'questions': <String, dynamic>{},
      });
      expect(seen, ['/v1/decisions']);
      seen.clear();

      // Pre-egress check refuses both input and state before any HTTP call.
      final invalid = DecisionRequest(
        model: 'google/gemini-decision-1',
        input: 'hello',
        state: const {'turn': 1},
        questions: {
          'escalate': DecisionQuestion.noul(instructions: 'Should we escalate?'),
        },
      );
      await expectLater(
        client.createDecision(invalid),
        throwsA(isA<NRouterConfigurationError>()),
      );
      expect(seen, isEmpty);

      final req = DecisionRequest(
        model: 'google/gemini-decision-1',
        input: 'Customer billed twice and demands a refund',
        questions: {
          'escalate': DecisionQuestion.noul(instructions: 'Should we escalate?'),
          'intent': DecisionQuestion.choice(
            instructions: 'Primary intent',
            criteria: {'refund': 'Refund', 'support': 'Support'},
          ),
          'severity': DecisionQuestion.rubric(
            instructions: 'Severity',
            criteria: ['low', 'medium', 'high'],
          ),
        },
      );
      final resp = await client.createDecision(req);
      expect(resp.id, 'dec_dart_1');
      expect(resp.object, 'decision');
      expect(resp.meta.requestId, 'req_dec_dart_1');
      expect((resp.answers['escalate']! as NoulAnswer).probability, 0.85);
      expect((resp.answers['intent']! as ChoiceAnswer).choice, 'refund');
      expect((resp.answers['severity']! as RubricAnswer).score, 0.75);
      expect(resp.usage.totalTokens, 14);
      expect(seen, ['/v1/decisions']);
    });
  });

  group('response cache bypass and feature options', () {
    test('parses x-nr-response-cache bypass and exposes isCacheBypass', () {
      final hit = NRouterResponseMeta.fromHeaders({
        'x-nr-response-cache': 'hit',
        'x-nr-response-cache-age': '12',
      });
      expect(hit.isCacheHit, isTrue);
      expect(hit.isCacheMiss, isFalse);
      expect(hit.isCacheBypass, isFalse);
      expect(hit.cacheAgeSeconds, 12);

      final miss = NRouterResponseMeta.fromHeaders({
        'x-nr-response-cache': 'miss',
      });
      expect(miss.isCacheHit, isFalse);
      expect(miss.isCacheMiss, isTrue);
      expect(miss.isCacheBypass, isFalse);

      final bypass = NRouterResponseMeta.fromHeaders({
        'x-nr-response-cache': 'bypass',
      });
      expect(bypass.responseCache, 'bypass');
      expect(bypass.isCacheBypass, isTrue);
      expect(bypass.isCacheHit, isFalse);
      expect(bypass.isCacheMiss, isFalse);
      expect(bypass.responseCacheAge, isNull);
      expect(bypass.cacheAgeSeconds, 0);
    });

    test('buildExtraBody maps all 10 extra_body_fields and validates inputs', () {
      final extra = buildExtraBody(const NRouterFeatureOptions(
        promptTemplateId: 'tpl-1',
        promptVersionId: 'ver-1',
        promptVariables: {'user': 'alice'},
        webSearch: true,
        cache: false,
        fallbacks: ['openai/gpt-5.4-nano'],
        optimize: 'cost',
        costBand: 'low',
        guardrails: ['pii-block'],
        host: 'azure',
      ));
      expect(extra['nrouter_prompt_template_id'], 'tpl-1');
      expect(extra['nrouter_prompt_version_id'], 'ver-1');
      expect(extra['nrouter_prompt_variables'], {'user': 'alice'});
      expect(extra['nrouter_web_search'], isTrue);
      expect(extra['nrouter_cache'], isFalse);
      expect(extra['nrouter_fallbacks'], ['openai/gpt-5.4-nano']);
      expect(extra['nrouter_optimize'], 'cost');
      expect(extra['nrouter_cost_band'], 'low');
      expect(extra['nrouter_guardrails'], ['pii-block']);
      expect(extra['nrouter_host'], 'azure');

      expect(
        buildExtraBody(const NRouterFeatureOptions(cache: true))
            .containsKey('nrouter_cache'),
        isFalse,
      );
      expect(
        () => buildExtraBody(const NRouterFeatureOptions(optimize: 'turbo')),
        throwsA(isA<NRouterConfigurationError>()),
      );
      expect(
        () => buildExtraBody(const NRouterFeatureOptions(costBand: 'ultra')),
        throwsA(isA<NRouterConfigurationError>()),
      );
      expect(
        () => buildExtraBody(const NRouterFeatureOptions(promptVersionId: 'v1')),
        throwsA(isA<NRouterConfigurationError>()),
      );
      expect(
        () => vetExtra({'organization_id': 'org_1'}),
        throwsA(isA<NRouterConfigurationError>()),
      );
    });

    test('GuardrailStatus closed 7 tokens and guardrail error classification', () {
      expect(
        GuardrailStatus.values,
        ['none', 'monitor', 'redacted', 'pass', 'partial', 'blocked', 'unavailable'],
      );
      for (final token in GuardrailStatus.values) {
        final meta = NRouterResponseMeta.fromHeaders({'x-nr-guardrails': token});
        expect(meta.guardrails, token);
      }
      expect(NRouterResponseMeta.fromHeaders({}).guardrails, isNull);

      final notFound = NRouterError.fromCode(const NRouterErrorBody(
        message: 'guardrail "missing" is not owned by this organization',
        code: 'guardrail_not_found',
        status: 400,
      ));
      expect(notFound, isA<NRouterRequestError>());
      expect(notFound.isRetryable, isFalse);

      final misconfigured = NRouterError.fromCode(const NRouterErrorBody(
        message: 'guardrail rule is misconfigured',
        code: 'guardrail_misconfigured',
        status: 422,
      ));
      expect(misconfigured, isA<NRouterRequestError>());
      expect(misconfigured.isRetryable, isFalse);

      final blocked = NRouterError.fromCode(const NRouterErrorBody(
        message: 'request blocked by a guardrail',
        code: 'guardrail_blocked',
        status: 400,
        guardrails: GuardrailStatus.blocked,
      ));
      expect(blocked, isA<NRouterGuardrailBlockedError>());
      expect(blocked.isRetryable, isFalse);

      final unavailable = NRouterError.fromCode(const NRouterErrorBody(
        message: 'guardrail check temporarily unavailable',
        code: 'service_unavailable',
        status: 503,
        guardrails: GuardrailStatus.unavailable,
      ));
      expect(unavailable, isA<NRouterServiceError>());
      expect(unavailable.guardrails, GuardrailStatus.unavailable);
      expect(unavailable.isRetryable, isTrue);
    });

    test('CompressionStatus closed 4 tokens and case-sensitive parsing', () {
      expect(
        CompressionStatus.values,
        ['applied', 'not_requested', 'off', 'skipped'],
      );
      for (final token in CompressionStatus.values) {
        final meta = NRouterResponseMeta.fromHeaders({'x-nr-compression': token});
        expect(meta.compression, token);
        expect(meta.compressionStatus, token);
      }
      expect(CompressionStatus.parse('Applied'), isNull);
      expect(CompressionStatus.parse('unknown'), isNull);
      expect(CompressionStatus.parse(null), isNull);
      final emptyMeta = NRouterResponseMeta.fromHeaders({});
      expect(emptyMeta.compression, isNull);
      expect(emptyMeta.compressionStatus, isNull);
    });

    test('Q22 12 OWED_TO_SPEC codes, non-retryable 408/504, cost safety, tags, Retry-After, and redaction', () {
      expect(
        NRouterError.fromCode(const NRouterErrorBody(message: 'x', code: 'body_too_large', status: 502)),
        isA<NRouterOtherError>(),
      );
      expect(
        NRouterError.fromCode(const NRouterErrorBody(message: 'x', code: 'company_sign_in_required', status: 401)),
        isA<NRouterAuthenticationError>(),
      );
      expect(
        NRouterError.fromCode(const NRouterErrorBody(message: 'x', code: 'context_ceiling_missing', status: 400)),
        isA<NRouterRequestError>(),
      );
      expect(
        NRouterError.fromCode(const NRouterErrorBody(message: 'x', code: 'key_blocked', status: 401)),
        isA<NRouterAuthenticationError>(),
      );
      expect(
        NRouterError.fromCode(const NRouterErrorBody(message: 'x', code: 'key_model_not_allowed', status: 403)),
        isA<NRouterOtherError>(),
      );
      expect(
        NRouterError.fromCode(const NRouterErrorBody(message: 'x', code: 'max_output_tokens_too_small', status: 400)),
        isA<NRouterRequestError>(),
      );
      expect(
        NRouterError.fromCode(const NRouterErrorBody(message: 'x', code: 'not_found', status: 404)),
        isA<NRouterOtherError>(),
      );
      expect(
        NRouterError.fromCode(const NRouterErrorBody(message: 'x', code: 'org_web_search_disabled', status: 403)),
        isA<NRouterOtherError>(),
      );
      expect(
        NRouterError.fromCode(const NRouterErrorBody(message: 'x', code: 'payload_too_large', status: 413)),
        isA<NRouterRequestError>(),
      );
      expect(
        NRouterError.fromCode(const NRouterErrorBody(message: 'x', code: 'platform_maintenance', status: 503)),
        isA<NRouterServiceError>(),
      );
      expect(
        NRouterError.fromCode(const NRouterErrorBody(message: 'x', code: 'timeout', status: 504)),
        isA<NRouterOtherError>(),
      );
      expect(
        NRouterError.fromCode(const NRouterErrorBody(message: 'x', code: 'upstream_error', status: 502)),
        isA<NRouterServiceError>(),
      );

      // 408, 504, timeout, waf_body_read_timeout, body_too_large are NEVER retryable
      expect(
        NRouterError.fromCode(const NRouterErrorBody(message: 'x', code: 'timeout', status: 504)).isRetryable,
        isFalse,
      );
      expect(
        NRouterError.fromCode(const NRouterErrorBody(message: 'x', status: 504)).isRetryable,
        isFalse,
      );
      expect(
        NRouterError.fromCode(const NRouterErrorBody(message: 'x', code: 'waf_body_read_timeout', status: 408)).isRetryable,
        isFalse,
      );
      expect(
        NRouterError.fromCode(const NRouterErrorBody(message: 'x', status: 408)).isRetryable,
        isFalse,
      );
      expect(
        NRouterError.fromCode(const NRouterErrorBody(message: 'x', code: 'body_too_large', status: 502)).isRetryable,
        isFalse,
      );
      expect(
        NRouterError.fromCode(const NRouterErrorBody(message: 'x', code: 'platform_maintenance', status: 503)).isRetryable,
        isTrue,
      );

      // Cost parsing safety (Rule #28)
      for (final bad in ['NaN', 'Infinity', '-Infinity', '-0.01', '1e-999', '0.0001e-999']) {
        final m = NRouterResponseMeta.fromHeaders({
          'x-nr-request-cost': bad,
          'x-nr-cost-status': 'exact',
        });
        expect(m.cost, isNull, reason: 'must reject $bad');
        expect(m.isPriced, isFalse, reason: 'must not mark priced for $bad');
      }

      // nrouter_tags builder & validation
      expect(extraBodyFields, contains('nrouter_tags'));
      final extra = buildExtraBody(const NRouterFeatureOptions(tags: {'env': 'prod', 'team': 'core'}));
      expect(extra['nrouter_tags'], {'env': 'prod', 'team': 'core'});
      final tooMany = {for (var i = 0; i < 17; i++) 'k$i': 'v'};
      expect(
        () => buildExtraBody(NRouterFeatureOptions(tags: tooMany)),
        throwsA(isA<NRouterConfigurationError>()),
      );

      // Retry-After ceil + RFC 850 + asctime + invalid date rejection
      final now = DateTime.utc(2030, 1, 1, 0, 0, 0, 200);
      expect(parseRetryAfter('Tue, 01 Jan 2030 00:00:02 GMT', now), 2);
      expect(parseRetryAfter('Tuesday, 01-Jan-30 00:00:05 GMT', now), 5);
      expect(parseRetryAfter('Tue Jan  1 00:00:05 2030', now), 5);
      expect(parseRetryAfter('Tue Feb 31 00:00:05 2030', now), isNull);

      // Redaction without trailing \b
      expect(redactKeys('token sk-abcdef123_!'), 'token sk-***!');
      expect(redactKeys('token sk-abcdef123-'), 'token sk-***');
    });

    test('trace and traceStages serialize x-nr-trace and x-nr-trace-stages headers', () async {
      expect(NRouter.traceHeader, 'x-nr-trace');
      expect(NRouter.traceStagesHeader, 'x-nr-trace-stages');
      expect(TraceLevel.values, ['off', 'stages', 'verbose']);

      String? seenTrace;
      String? seenStages;
      final mock = MockClient((req) async {
        seenTrace = req.headers['x-nr-trace'];
        seenStages = req.headers['x-nr-trace-stages'];
        return http.Response(
          '{"data":[]}',
          200,
          headers: {'content-type': 'application/json'},
        );
      });
      final client = NRouter(
        apiKey: 'sk-nrouter-test',
        httpClient: mock,
        trace: TraceLevel.stages,
        traceStages: TraceLevel.off,
      );
      expect(client.trace, 'stages');
      expect(client.traceStages, 'off');
      await client.models();
      expect(seenTrace, 'stages');
      expect(seenStages, 'off');

      expect(
        () => NRouter(apiKey: 'sk-nrouter-test', trace: 'stages\r\nX-Inject: 1'),
        throwsA(isA<NRouterConfigurationError>()),
      );
      expect(
        () => NRouter(apiKey: 'sk-nrouter-test', traceStages: 'invalid'),
        throwsA(isA<NRouterConfigurationError>()),
      );
    });
  });
}
