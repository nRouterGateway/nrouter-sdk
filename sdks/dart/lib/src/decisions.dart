import 'client.dart';
import 'errors.dart';
import 'meta.dart';

const int decisionsMaxQuestions = 1000;
const int decisionsMaxQuestionKeyLength = 128;
const int decisionsMinCriteriaItems = 2;
const int decisionsMaxCriteriaItems = 255;

/// Closed-set question definition for `POST /v1/decisions`.
sealed class DecisionQuestion {
  const DecisionQuestion({required this.instructions});

  final String instructions;

  Map<String, dynamic> toJson();

  factory DecisionQuestion.noul({
    required String instructions,
    Map<String, String>? criteria,
  }) =>
      NoulQuestion(instructions: instructions, criteria: criteria);

  factory DecisionQuestion.choice({
    required String instructions,
    required Map<String, String?> criteria,
  }) =>
      ChoiceQuestion(instructions: instructions, criteria: criteria);

  factory DecisionQuestion.rubric({
    required String instructions,
    required List<String> criteria,
  }) =>
      RubricQuestion(instructions: instructions, criteria: criteria);
}

final class NoulQuestion extends DecisionQuestion {
  const NoulQuestion({required super.instructions, this.criteria});

  final Map<String, String>? criteria;

  @override
  Map<String, dynamic> toJson() => {
        'type': 'noul',
        'instructions': instructions,
        if (criteria != null) 'criteria': criteria,
      };
}

final class ChoiceQuestion extends DecisionQuestion {
  const ChoiceQuestion({required super.instructions, required this.criteria});

  final Map<String, String?> criteria;

  @override
  Map<String, dynamic> toJson() => {
        'type': 'choice',
        'instructions': instructions,
        'criteria': criteria,
      };
}

final class RubricQuestion extends DecisionQuestion {
  const RubricQuestion({required super.instructions, required this.criteria});

  final List<String> criteria;

  @override
  Map<String, dynamic> toJson() => {
        'type': 'rubric',
        'instructions': instructions,
        'criteria': criteria,
      };
}

/// Typed request payload for `POST /v1/decisions`.
final class DecisionRequest {
  const DecisionRequest({
    required this.model,
    this.input,
    this.state,
    required this.questions,
    this.user,
    this.metadata,
    this.nrouterHost,
    this.nrouterGuardrails,
  });

  final String model;
  final Object? input;
  final Object? state;
  final Map<String, DecisionQuestion> questions;
  final String? user;
  final Map<String, Object?>? metadata;
  final String? nrouterHost;
  final List<String>? nrouterGuardrails;

  void validate() {
    if (model.trim().isEmpty) {
      throw const NRouterConfigurationError(
          'decisions request requires a non-empty model');
    }
    final hasInput = input != null;
    final hasState = state != null;
    if (hasInput == hasState) {
      throw const NRouterConfigurationError(
          'decisions request requires exactly one of input or state (mutually exclusive)');
    }
    if (questions.isEmpty || questions.length > decisionsMaxQuestions) {
      throw const NRouterConfigurationError(
          'decisions request questions must contain 1..$decisionsMaxQuestions entries');
    }
    for (final entry in questions.entries) {
      final key = entry.key;
      final q = entry.value;
      if (key.isEmpty || key.length > decisionsMaxQuestionKeyLength) {
        throw NRouterConfigurationError(
            "decision question key '$key' must be 1..$decisionsMaxQuestionKeyLength characters");
      }
      if (q.instructions.trim().isEmpty) {
        throw NRouterConfigurationError(
            "decision question '$key' requires non-empty instructions");
      }
      switch (q) {
        case NoulQuestion(:final criteria):
          if (criteria != null && criteria.length > 2) {
            throw NRouterConfigurationError(
                "decision question '$key' (noul) criteria may have at most 2 keys");
          }
        case ChoiceQuestion(:final criteria):
          if (criteria.length < decisionsMinCriteriaItems ||
              criteria.length > decisionsMaxCriteriaItems) {
            throw NRouterConfigurationError(
                "decision question '$key' (choice) must define $decisionsMinCriteriaItems..$decisionsMaxCriteriaItems options");
          }
        case RubricQuestion(:final criteria):
          if (criteria.length < decisionsMinCriteriaItems ||
              criteria.length > decisionsMaxCriteriaItems) {
            throw NRouterConfigurationError(
                "decision question '$key' (rubric) must define $decisionsMinCriteriaItems..$decisionsMaxCriteriaItems levels");
          }
          if (criteria.any((lvl) => lvl.trim().isEmpty)) {
            throw NRouterConfigurationError(
                "decision question '$key' (rubric) criteria entries must be non-empty");
          }
      }
    }
  }

  Map<String, dynamic> toJson() {
    validate();
    return {
      'model': model,
      if (input != null) 'input': input,
      if (state != null) 'state': state,
      'questions': {
        for (final entry in questions.entries) entry.key: entry.value.toJson(),
      },
      if (user != null) 'user': user,
      if (metadata != null) 'metadata': metadata,
      if (nrouterHost != null) 'nrouter_host': nrouterHost,
      if (nrouterGuardrails != null) 'nrouter_guardrails': nrouterGuardrails,
    };
  }
}

/// One keyed answer in [DecisionResponse].
sealed class DecisionAnswer {
  const DecisionAnswer({required this.confidence});

  final double confidence;

  static Map<String, double> _parseProbs(Map<String, dynamic> obj) {
    final raw = obj['probabilities'];
    if (raw is! Map) return const {};
    return {
      for (final entry in raw.entries)
        entry.key.toString(): (entry.value as num).toDouble(),
    };
  }

  factory DecisionAnswer.fromJson(Map<String, dynamic> json) {
    final confidence = (json['confidence'] as num?)?.toDouble() ?? 0.0;
    final type = json['type']?.toString() ?? '';
    switch (type) {
      case 'noul':
        return NoulAnswer(
          probability: (json['probability'] as num?)?.toDouble() ?? 0.0,
          confidence: confidence,
        );
      case 'choice':
        return ChoiceAnswer(
          choice: json['choice']?.toString() ?? '',
          probabilities: _parseProbs(json),
          confidence: confidence,
        );
      case 'rubric':
        return RubricAnswer(
          score: (json['score'] as num?)?.toDouble() ?? 0.0,
          probabilities: _parseProbs(json),
          confidence: confidence,
        );
      default:
        throw NRouterTransportError("Unknown decision answer type '$type'");
    }
  }
}

final class NoulAnswer extends DecisionAnswer {
  const NoulAnswer({required this.probability, required super.confidence});
  final double probability;
}

final class ChoiceAnswer extends DecisionAnswer {
  const ChoiceAnswer({
    required this.choice,
    required this.probabilities,
    required super.confidence,
  });
  final String choice;
  final Map<String, double> probabilities;
}

final class RubricAnswer extends DecisionAnswer {
  const RubricAnswer({
    required this.score,
    required this.probabilities,
    required super.confidence,
  });
  final double score;
  final Map<String, double> probabilities;
}

final class DecisionUsage {
  const DecisionUsage({
    required this.inputTokens,
    required this.outputTokens,
    required this.totalTokens,
    this.cachedInputTokens = 0,
  });

  final int inputTokens;
  final int outputTokens;
  final int totalTokens;
  final int cachedInputTokens;

  factory DecisionUsage.fromJson(Map<String, dynamic>? json) => DecisionUsage(
        inputTokens: (json?['input_tokens'] as num?)?.toInt() ?? 0,
        outputTokens: (json?['output_tokens'] as num?)?.toInt() ?? 0,
        totalTokens: (json?['total_tokens'] as num?)?.toInt() ?? 0,
        cachedInputTokens:
            (json?['cached_input_tokens'] as num?)?.toInt() ?? 0,
      );
}

final class DecisionResponse {
  const DecisionResponse({
    required this.id,
    required this.object,
    required this.model,
    required this.answers,
    required this.usage,
    required this.meta,
  });

  final String id;
  final String object;
  final String model;
  final Map<String, DecisionAnswer> answers;
  final DecisionUsage usage;
  final NRouterResponseMeta meta;

  factory DecisionResponse.fromResponse(NRouterResponse response) {
    final root = response.body;
    final rawAnswers = root['answers'];
    final parsedAnswers = <String, DecisionAnswer>{};
    if (rawAnswers is Map) {
      for (final entry in rawAnswers.entries) {
        final v = entry.value;
        if (v is Map<String, dynamic>) {
          parsedAnswers[entry.key.toString()] = DecisionAnswer.fromJson(v);
        } else if (v is Map) {
          parsedAnswers[entry.key.toString()] = DecisionAnswer.fromJson(
              v.map((k, val) => MapEntry(k.toString(), val)));
        }
      }
    }
    final rawUsage = root['usage'];
    final usageMap = rawUsage is Map<String, dynamic>
        ? rawUsage
        : rawUsage is Map
            ? rawUsage.map((k, v) => MapEntry(k.toString(), v))
            : null;
    return DecisionResponse(
      id: root['id']?.toString() ?? '',
      object: root['object']?.toString() ?? 'decision',
      model: root['model']?.toString() ?? '',
      answers: Map.unmodifiable(parsedAnswers),
      usage: DecisionUsage.fromJson(usageMap),
      meta: response.meta,
    );
  }
}
