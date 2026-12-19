// TypeSafe Jev System One decision example via POST /v1/decisions.
// Run with: NROUTER_API_KEY=sk-nrouter-... dart run sdks/dart/demo/jev_system_one.dart
import 'dart:io';

import 'package:nrouter/nrouter.dart';

Future<void> main() async {
  final apiKey = Platform.environment['NROUTER_API_KEY'];
  if (apiKey == null || apiKey.isEmpty) {
    stderr.writeln('Set NROUTER_API_KEY before running this example.');
    exit(1);
  }
  final baseUrl =
      Platform.environment['NROUTER_BASE_URL'] ?? NRouter.defaultBaseUrl;
  final client = NRouter(apiKey: apiKey, baseUrl: baseUrl);

  try {
    final response = await client.createDecision(
      DecisionRequest(
        model: NRouterModels.MODEL_TYPESAFE_JEV,
        input: 'Production payment requests return HTTP 500 in two regions.',
        questions: {
          'page_oncall': DecisionQuestion.noul(
            instructions: 'Does this incident require immediate on-call paging?',
          ),
          'queue': DecisionQuestion.choice(
            instructions: 'Route this incident to the owning queue.',
            criteria: const {
              'sre_oncall': 'Production outages and 5xx errors.',
              'billing': 'Invoice, payment settlement, or charge questions.',
              'general_support': 'General customer questions.',
            },
          ),
          'severity': DecisionQuestion.rubric(
            instructions: 'Rate incident severity.',
            criteria: const [
              '0: Minor cosmetic issue.',
              '1: Single-user workflow degradation.',
              '2: Multi-region production 500 outage.',
            ],
          ),
        },
      ),
    );

    print('Decision ID: ${response.id}');
    print('Answers: ${response.answers}');
    print('Request ID: ${response.meta.requestId}');
    print('Served model: ${response.meta.model}');
    print(response.meta.cost != null
        ? 'Exact cost: \$${response.meta.cost!.toStringAsFixed(6)}'
        : 'Cost status: ${response.meta.costStatus}');
  } finally {
    client.close();
  }
}
