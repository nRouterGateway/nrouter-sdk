import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:nrouter/nrouter.dart';
import 'package:test/test.dart';

void main() {
  const sampleJwt =
      'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c';

  group('redaction parity', () {
    test('redactKeys masks Bearer tokens, JWTs, and API keys idempotently', () {
      const raw = 'Authorization: Bearer abcDEF_123.456~+/== '
          'alt=bearer lowercase_token_99 '
          'jwt=$sampleJwt '
          'key=sk-nrouter-SECRET123456 '
          'upstream=sk-UPSTREAM987654';

      final redacted = redactKeys(raw);
      expect(redacted, isNot(contains('abcDEF_123')));
      expect(redacted, isNot(contains('lowercase_token_99')));
      expect(redacted, isNot(contains('eyJhbGciOi')));
      expect(redacted, isNot(contains('SECRET123456')));
      expect(redacted, isNot(contains('UPSTREAM987654')));

      expect(redacted, contains('Authorization: Bearer [REDACTED]'));
      expect(redacted, contains('alt=Bearer [REDACTED]'));
      expect(redacted, contains('jwt=[REDACTED_JWT]'));
      expect(redacted, contains('key=sk-nrouter-***'));
      expect(redacted, contains('upstream=sk-***'));

      expect(redactKeys(redacted), redacted);
    });

    test('const constructors are preserved and .message redacts at read time', () {
      const raw =
          'Bearer secretToken_99 jwt=$sampleJwt key=sk-nrouter-SECRET123456';
      const body = NRouterErrorBody(
        message: raw,
        code: 'invalid_api_key',
        status: 401,
      );
      const transport = NRouterTransportError(raw);
      const config = NRouterConfigurationError(raw);

      for (final msg in [body.message, transport.message, config.message]) {
        expect(msg, isNot(contains('secretToken_99')));
        expect(msg, isNot(contains('eyJhbGciOi')));
        expect(msg, isNot(contains('SECRET123456')));
        expect(msg, contains('Bearer [REDACTED]'));
        expect(msg, contains('[REDACTED_JWT]'));
        expect(msg, contains('sk-nrouter-***'));
      }

      final fromBody = NRouterError.fromCode(body);
      expect(fromBody.message, isNot(contains('secretToken_99')));
      expect(fromBody.message, isNot(contains('eyJhbGciOi')));
      expect(fromBody.message, isNot(contains('SECRET123456')));
    });

    test('SSE error frames redact secrets before raising NRouterError', () async {
      const secretPayload =
          'Bearer sseSecret_99 jwt=$sampleJwt key=sk-nrouter-SSESECRET99';
      var callCount = 0;
      final client = NRouter(
        apiKey: 'sk-nrouter-test',
        baseUrl: 'https://api.nrouter.ai/v1',
        httpClient: MockClient.streaming((request, bodyStream) async {
          callCount += 1;
          final sse = callCount == 1
              ? 'event: error\ndata: $secretPayload\n\n'
              : 'event: error\ndata: ${jsonEncode({'error': {'code': 'guardrail_blocked', 'message': secretPayload}})}\n\n';
          return http.StreamedResponse(
            Stream.fromIterable([utf8.encode(sse)]),
            200,
            headers: {
              'content-type': 'text/event-stream',
              'x-nr-request-id': 'req_sse_redact',
            },
          );
        }),
      );

      // Non-JSON SSE error frame
      await expectLater(
        () => client.stream('/chat/completions', {'model': 'gpt-5.4-mini'}).toList(),
        throwsA(
          isA<NRouterError>().having(
            (e) => e.message,
            'message',
            allOf(
              isNot(contains('sseSecret_99')),
              isNot(contains('eyJhbGciOi')),
              isNot(contains('SSESECRET99')),
              contains('Bearer [REDACTED]'),
              contains('[REDACTED_JWT]'),
              contains('sk-nrouter-***'),
            ),
          ),
        ),
      );

      // JSON SSE error frame
      await expectLater(
        () => client.stream('/chat/completions', {'model': 'gpt-5.4-mini'}).toList(),
        throwsA(
          isA<NRouterGuardrailBlockedError>().having(
            (e) => e.message,
            'message',
            allOf(
              isNot(contains('sseSecret_99')),
              isNot(contains('eyJhbGciOi')),
              isNot(contains('SSESECRET99')),
              contains('Bearer [REDACTED]'),
              contains('[REDACTED_JWT]'),
              contains('sk-nrouter-***'),
            ),
          ),
        ),
      );
    });
  });
}
