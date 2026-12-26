import 'dart:convert' show utf8;

import 'client.dart';
import 'errors.dart';
import 'prompts.dart';

const webSearchField = 'nrouter_web_search';
const cacheField = 'nrouter_cache';
const fallbacksField = 'nrouter_fallbacks';
const optimizeField = 'nrouter_optimize';
const costBandField = 'nrouter_cost_band';
const guardrailsField = 'nrouter_guardrails';
const hostField = 'nrouter_host';
const tagsField = 'nrouter_tags';

const extraBodyFields = [
  promptTemplateIdField,
  promptVersionIdField,
  promptVariablesField,
  webSearchField,
  cacheField,
  fallbacksField,
  optimizeField,
  costBandField,
  guardrailsField,
  hostField,
  tagsField,
];

const maxFallbacks = 4;
const maxGuardrails = 8;
const maxTags = 16;
const maxTagKeyBytes = 64;
const maxTagValueBytes = 256;
const optimizeValues = ['quality', 'balanced', 'cost'];
const costBandValues = ['low', 'mid', 'high'];

const _tenancyKeys = {
  'organizationid',
  'orgid',
  'teamid',
  'userid',
  'nrouterorg',
};

/// Typed per-request options mapping onto the closed set of gateway `extra_body_fields`.
class NRouterFeatureOptions {
  const NRouterFeatureOptions({
    this.promptTemplateId,
    this.promptVersionId,
    this.promptVariables,
    this.webSearch,
    this.cache,
    this.fallbacks,
    this.optimize,
    this.costBand,
    this.guardrails,
    this.host,
    this.tags,
  });

  final String? promptTemplateId;
  final String? promptVersionId;
  final Map<String, dynamic>? promptVariables;
  final bool? webSearch;
  final bool? cache;
  final List<String>? fallbacks;
  final String? optimize;
  final String? costBand;
  final List<String>? guardrails;
  final String? host;
  final Map<String, String>? tags;
}

List<String> _normalizeOptionNames(
  List<String> entries,
  String field,
  int ceiling,
) {
  final out = <String>[];
  for (final entry in entries) {
    final trimmed = entry.trim();
    if (trimmed.isEmpty) {
      throw NRouterConfigurationError(
        '$field contains an empty entry; every entry must be a non-empty name.',
      );
    }
    out.add(trimmed);
  }
  if (out.length > ceiling) {
    throw NRouterConfigurationError(
      '$field carries ${out.length} entries; the gateway accepts at most $ceiling.',
    );
  }
  return out;
}

/// Map [NRouterFeatureOptions] onto the exact gateway `extra_body_fields`.
Map<String, dynamic> buildExtraBody(NRouterFeatureOptions options) {
  final out = <String, dynamic>{};
  final trimmedTemplateId = options.promptTemplateId?.trim() ?? '';
  if (trimmedTemplateId.isNotEmpty) {
    out[promptTemplateIdField] = options.promptTemplateId;
  }
  final trimmedVersionId = options.promptVersionId?.trim() ?? '';
  if (trimmedVersionId.isNotEmpty) {
    if (trimmedTemplateId.isEmpty) {
      throw const NRouterConfigurationError(
        'promptVersionId requires promptTemplateId; the gateway refuses '
        'nrouter_prompt_version_id without nrouter_prompt_template_id.',
      );
    }
    out[promptVersionIdField] = trimmedVersionId;
  }
  if (options.promptVariables != null && options.promptVariables!.isNotEmpty) {
    out[promptVariablesField] = Map<String, dynamic>.from(options.promptVariables!);
  }
  if (options.webSearch != null) {
    out[webSearchField] = options.webSearch;
  }
  if (options.cache == false) {
    out[cacheField] = false;
  }
  if (options.fallbacks != null && options.fallbacks!.isNotEmpty) {
    out[fallbacksField] =
        _normalizeOptionNames(options.fallbacks!, 'fallbacks', maxFallbacks);
  }
  if (options.optimize != null) {
    if (!optimizeValues.contains(options.optimize)) {
      throw const NRouterConfigurationError(
        'optimize must be "quality", "balanced", or "cost"; it maps onto the '
        'gateway field nrouter_optimize and applies to nrouter/auto only.',
      );
    }
    out[optimizeField] = options.optimize;
  }
  if (options.costBand != null) {
    if (!costBandValues.contains(options.costBand)) {
      throw const NRouterConfigurationError(
        'costBand must be "low", "mid", or "high"; it maps onto the gateway '
        'field nrouter_cost_band and applies to cost-mode nrouter/auto requests only.',
      );
    }
    out[costBandField] = options.costBand;
  }
  if (options.guardrails != null && options.guardrails!.isNotEmpty) {
    out[guardrailsField] =
        _normalizeOptionNames(options.guardrails!, 'guardrails', maxGuardrails);
  }
  if (options.host != null) {
    out[hostField] = NRouter.formatHost(options.host!);
  }
  if (options.tags != null && options.tags!.isNotEmpty) {
    out[tagsField] = _validateTags(options.tags!);
  }
  return out;
}

Map<String, String> _validateTags(Map<String, String> tags) {
  if (tags.length > maxTags) {
    throw NRouterConfigurationError(
      'tags carries ${tags.length} entries; the gateway accepts at most $maxTags entries for nrouter_tags.',
    );
  }
  final out = <String, String>{};
  for (final entry in tags.entries) {
    if (entry.key.trim().isEmpty) {
      throw const NRouterConfigurationError(
        'tags contains an empty key; every tag key must be non-empty.',
      );
    }
    if (utf8.encode(entry.key).length > maxTagKeyBytes) {
      throw NRouterConfigurationError(
        'tag key "${entry.key}" exceeds $maxTagKeyBytes UTF-8 bytes.',
      );
    }
    if (utf8.encode(entry.value).length > maxTagValueBytes) {
      throw NRouterConfigurationError(
        'tag value for "${entry.key}" exceeds $maxTagValueBytes UTF-8 bytes.',
      );
    }
    out[entry.key] = entry.value;
  }
  return out;
}

/// Refuse body keys that attempt to spoof tenancy or pollute prototypes.
void vetExtra(Map<String, dynamic> extra) {
  for (final key in extra.keys) {
    final norm = key.toLowerCase().replaceAll('_', '');
    if (_tenancyKeys.contains(norm)) {
      throw NRouterConfigurationError(
        'extra must not carry the tenancy field "$key". The gateway resolves '
        'organization, team, and user from the authenticated API key alone.',
      );
    }
    if (key == '__proto__') {
      throw const NRouterConfigurationError(
        'extra must not carry a "__proto__" key.',
      );
    }
  }
}
