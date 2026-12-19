import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:nrouter/nrouter.dart';
import 'package:test/test.dart';

void main() {
  group('BYOK host parity & Meta LLM key redaction', () {
    test('NRouterResponseMeta parses x-nr-host', () {
      expect(NRouterResponseMeta.headerNames, contains('x-nr-host'));
      final meta = NRouterResponseMeta.fromHeaders({
        'x-nr-request-id': 'req_host_dart',
        'x-nr-host': 'google',
        'x-nr-cost-status': 'byok',
      });
      expect(meta.host, 'google');
      expect(meta.costStatus, 'byok');
      expect(NRouterResponseMeta.fromHeaders({}).host, isNull);
    });

    test('formatHost, hostExtraBody, and client x-nr-host header support open hosts',
        () async {
      for (final valid in ['google', 'azure', 'deepinfra', 'future-host_2']) {
        expect(NRouter.formatHost(valid), valid);
        expect(NRouter.hostExtraBody(valid), {'nrouter_host': valid});
      }
      for (final bad in [
        '',
        'Google',
        ' google',
        'google\r\n',
        'google\n',
        '-google',
        '_google',
        'google/v1',
      ]) {
        expect(
          () => NRouter.formatHost(bad),
          throwsA(isA<NRouterConfigurationError>()),
          reason: bad,
        );
        expect(
          () => NRouter(apiKey: 'sk-nrouter-test1234', host: bad),
          throwsA(isA<NRouterConfigurationError>()),
          reason: bad,
        );
      }

      String? seenHost;
      final mock = MockClient((request) async {
        seenHost = request.headers['x-nr-host'];
        return http.Response(
          jsonEncode({'id': 'chatcmpl_1', 'choices': []}),
          200,
          headers: {
            'content-type': 'application/json',
            'x-nr-request-id': 'req_host_dart_2',
            'x-nr-host': 'google',
          },
        );
      });
      final client = NRouter(
        apiKey: 'sk-nrouter-test1234',
        httpClient: mock,
        host: 'google',
      );
      final res = await client.chatCompletions({
        'model': 'google/gemini-2.5-flash',
        'messages': [
          {'role': 'user', 'content': 'hi'}
        ],
        ...NRouter.hostExtraBody('google'),
      });
      expect(seenHost, 'google');
      expect(res.meta.host, 'google');
      client.close();
    });

    test('redactKeys masks Meta LLM|* keys standalone and in Bearer idempotently',
        () {
      const metaKey = 'LLM|1234567890123456|AbCdEfGhIjKlMnOpQrStUvWxYz';
      const raw =
          'meta=$metaKey auth=Bearer $metaKey key=sk-nrouter-SECRET123456';
      final redacted = redactKeys(raw);

      expect(redacted, isNot(contains('1234567890123456')));
      expect(redacted, isNot(contains('AbCdEfGhIjKlMnOpQrStUvWxYz')));
      expect(redacted, isNot(contains('SECRET123456')));
      expect(redacted, contains('meta=LLM|***'));
      expect(redactKeys(redacted), redacted);
    });
  });
}
