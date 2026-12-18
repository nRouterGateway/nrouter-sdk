// Model discovery for nRouter, extracted from the client so the transport and
// the discovery logic can be reasoned about (and tested) separately.
//
// Everything here is built on ONE decision, and it is load-bearing: discovery
// goes through the inherited vendor client's own request pipeline, and reads
// the RAW response body rather than the vendor SDK's parsed page object. The
// two halves of that decision are documented on `RawRequester` and on `list()`
// respectively; neither is an implementation detail to be "cleaned up".

/**
 * One model as the gateway describes it.
 *
 * The index signature is deliberate: the gateway may add descriptive fields
 * (context window, modality, provider attribution) and a closed type would
 * discard them silently, leaving a caller unable to read a field they can see
 * in the JSON. Only `id` is guaranteed — it is the only field the wire format
 * requires and the only one this SDK depends on.
 */
export type NRouterModel = {
  id: string;
  object?: string;
  created?: number;
  owned_by?: string;
  nrouter_endpoints?: string[];
  [key: string]: unknown;
};

/** The `/models` envelope: `data` plus whatever else the gateway sends. */
export type NRouterModelList = {
  data: NRouterModel[];
  object?: string;
  [key: string]: unknown;
};

/**
 * Gateway-level capabilities returned by `GET /capabilities`.
 */
export type NRouterCapabilities = {
  gateway: string;
  providers: string[];
  models: string[];
  endpoints: string[];
  mcp_servers?: string[];
  [key: string]: unknown;
};

// BEGIN GENERATED: model-catalog-snapshot
// Generated from spec/model-catalog-snapshot.json (snapshot version: 2026-12-14, schema_version: 1, catalog_revision: 1).
// Do not edit by hand; run `node scripts/generate-model-constants.mjs` to regenerate.
// Naming rule: `MODEL_` + uppercase model id with non-alphanumeric runs replaced by `_`.

export const MODEL_ALIBABA_QWEN2_5_72B_INSTRUCT = 'alibaba/qwen2.5-72b-instruct';
export const MODEL_ALIBABA_QWEN3_14B = 'alibaba/qwen3-14b';
export const MODEL_ALIBABA_QWEN3_235B_A22B_2507 = 'alibaba/qwen3-235b-a22b-2507';
export const MODEL_ALIBABA_QWEN3_235B_A22B_INSTRUCT_2507 = 'alibaba/qwen3-235b-a22b-instruct-2507';
export const MODEL_ALIBABA_QWEN3_30B_A3B = 'alibaba/qwen3-30b-a3b';
export const MODEL_ALIBABA_QWEN3_32B = 'alibaba/qwen3-32b';
export const MODEL_ALIBABA_QWEN3_5_122B_A10B = 'alibaba/qwen3.5-122b-a10b';
export const MODEL_ALIBABA_QWEN3_5_27B = 'alibaba/qwen3.5-27b';
export const MODEL_ALIBABA_QWEN3_5_35B_A3B = 'alibaba/qwen3.5-35b-a3b';
export const MODEL_ALIBABA_QWEN3_5_397B_A17B = 'alibaba/qwen3.5-397b-a17b';
export const MODEL_ALIBABA_QWEN3_5_9B = 'alibaba/qwen3.5-9b';
export const MODEL_ALIBABA_QWEN3_5_FLASH = 'alibaba/qwen3.5-flash';
export const MODEL_ALIBABA_QWEN3_5_PLUS = 'alibaba/qwen3.5-plus';
export const MODEL_ALIBABA_QWEN3_6_27B = 'alibaba/qwen3.6-27b';
export const MODEL_ALIBABA_QWEN3_6_35B_A3B = 'alibaba/qwen3.6-35b-a3b';
export const MODEL_ALIBABA_QWEN3_6_FLASH = 'alibaba/qwen3.6-flash';
export const MODEL_ALIBABA_QWEN3_6_PLUS = 'alibaba/qwen3.6-plus';
export const MODEL_ALIBABA_QWEN3_7_FLASH = 'alibaba/qwen3.7-flash';
export const MODEL_ALIBABA_QWEN3_7_MAX = 'alibaba/qwen3.7-max';
export const MODEL_ALIBABA_QWEN3_7_MAX_PREVIEW = 'alibaba/qwen3.7-max-preview';
export const MODEL_ALIBABA_QWEN3_7_PLUS = 'alibaba/qwen3.7-plus';
export const MODEL_ALIBABA_QWEN3_8_27B = 'alibaba/qwen3.8-27b';
export const MODEL_ALIBABA_QWEN3_8_2_4T_A95B = 'alibaba/qwen3.8-2.4t-a95b';
export const MODEL_ALIBABA_QWEN3_8_FLASH = 'alibaba/qwen3.8-flash';
export const MODEL_ALIBABA_QWEN3_8_MAX = 'alibaba/qwen3.8-max';
export const MODEL_ALIBABA_QWEN3_8_MAX_0902 = 'alibaba/qwen3.8-max-0902';
export const MODEL_ALIBABA_QWEN3_CODER_30B_A3B = 'alibaba/qwen3-coder-30b-a3b';
export const MODEL_ALIBABA_QWEN3_CODER_480B_A35B = 'alibaba/qwen3-coder-480b-a35b';
export const MODEL_ALIBABA_QWEN3_CODER_480B_A35B_INSTRUCT_TURBO = 'alibaba/qwen3-coder-480b-a35b-instruct-turbo';
export const MODEL_ALIBABA_QWEN3_CODER_FLASH = 'alibaba/qwen3-coder-flash';
export const MODEL_ALIBABA_QWEN3_NEXT_80B_A3B = 'alibaba/qwen3-next-80b-a3b';
export const MODEL_ALIBABA_QWEN3_NEXT_80B_A3B_INSTRUCT = 'alibaba/qwen3-next-80b-a3b-instruct';
export const MODEL_ALIBABA_QWEN3_VL_235B_A22B = 'alibaba/qwen3-vl-235b-a22b';
export const MODEL_ALIBABA_QWEN3_VL_235B_A22B_INSTRUCT = 'alibaba/qwen3-vl-235b-a22b-instruct';
export const MODEL_ALIBABA_QWEN3_VL_30B_A3B_INSTRUCT = 'alibaba/qwen3-vl-30b-a3b-instruct';
export const MODEL_ALIBABA_QWEN3_VL_PLUS = 'alibaba/qwen3-vl-plus';
export const MODEL_ALIBABA_QWEN4_MAX = 'alibaba/qwen4-max';
export const MODEL_ALIBABA_QWEN_FLASH = 'alibaba/qwen-flash';
export const MODEL_ALIBABA_QWEN_FLASH_CHARACTER = 'alibaba/qwen-flash-character';
export const MODEL_ALIBABA_QWEN_MAX = 'alibaba/qwen-max';
export const MODEL_ALIBABA_QWEN_MT_FLASH = 'alibaba/qwen-mt-flash';
export const MODEL_ALIBABA_QWEN_MT_LITE = 'alibaba/qwen-mt-lite';
export const MODEL_ALIBABA_QWEN_MT_PLUS = 'alibaba/qwen-mt-plus';
/** @deprecated Model `alibaba/qwen-plus` is retired. */
export const MODEL_ALIBABA_QWEN_PLUS = 'alibaba/qwen-plus';
export const MODEL_ALIBABA_QWEN_PLUS_CHARACTER = 'alibaba/qwen-plus-character';
export const MODEL_ALIBABA_QWEN_PLUS_CHARACTER_JA = 'alibaba/qwen-plus-character-ja';
export const MODEL_ALIBABA_QWEN_VL_OCR = 'alibaba/qwen-vl-ocr';
export const MODEL_AMAZON_NOVA_2_LITE = 'amazon/nova-2-lite';
export const MODEL_AMAZON_NOVA_LITE_V1 = 'amazon/nova-lite-v1';
export const MODEL_AMAZON_NOVA_MICRO_V1 = 'amazon/nova-micro-v1';
export const MODEL_AMAZON_NOVA_PRO_V1 = 'amazon/nova-pro-v1';
export const MODEL_ANTHROPIC_CLAUDE_FABLE_5 = 'anthropic/claude-fable-5';
export const MODEL_ANTHROPIC_CLAUDE_FABLE_5_1 = 'anthropic/claude-fable-5-1';
export const MODEL_ANTHROPIC_CLAUDE_FABLE_5_2 = 'anthropic/claude-fable-5-2';
export const MODEL_ANTHROPIC_CLAUDE_HAIKU_4_5 = 'anthropic/claude-haiku-4-5';
export const MODEL_ANTHROPIC_CLAUDE_HAIKU_5_5 = 'anthropic/claude-haiku-5-5';
export const MODEL_ANTHROPIC_CLAUDE_OPUS_4_5 = 'anthropic/claude-opus-4-5';
export const MODEL_ANTHROPIC_CLAUDE_OPUS_4_6 = 'anthropic/claude-opus-4-6';
export const MODEL_ANTHROPIC_CLAUDE_OPUS_4_7 = 'anthropic/claude-opus-4-7';
export const MODEL_ANTHROPIC_CLAUDE_OPUS_4_8 = 'anthropic/claude-opus-4-8';
export const MODEL_ANTHROPIC_CLAUDE_OPUS_5 = 'anthropic/claude-opus-5';
export const MODEL_ANTHROPIC_CLAUDE_OPUS_5_5 = 'anthropic/claude-opus-5-5';
export const MODEL_ANTHROPIC_CLAUDE_SONNET_4_6 = 'anthropic/claude-sonnet-4-6';
export const MODEL_ANTHROPIC_CLAUDE_SONNET_5 = 'anthropic/claude-sonnet-5';
export const MODEL_ANTHROPIC_CLAUDE_SONNET_5_5 = 'anthropic/claude-sonnet-5-5';
export const MODEL_BYTEDANCE_SEED_2_0_CODE = 'bytedance/seed-2.0-code';
export const MODEL_BYTEDANCE_SEED_2_0_PRO = 'bytedance/seed-2.0-pro';
/** @deprecated Model `chatgpt-image-latest` is retired. */
export const MODEL_CHATGPT_IMAGE_LATEST = 'chatgpt-image-latest';
/** @deprecated Model `chat-latest` is retired. */
export const MODEL_CHAT_LATEST = 'chat-latest';
/** @deprecated Model `claude-3-7-sonnet` is retired. */
export const MODEL_CLAUDE_3_7_SONNET = 'claude-3-7-sonnet';
/** @deprecated Model `claude-fable-5` is retired. */
export const MODEL_CLAUDE_FABLE_5 = 'claude-fable-5';
/** @deprecated Model `claude-fable-5-1` is retired. */
export const MODEL_CLAUDE_FABLE_5_1 = 'claude-fable-5-1';
/** @deprecated Model `claude-haiku-4-5-20251001` is retired. */
export const MODEL_CLAUDE_HAIKU_4_5_20251001 = 'claude-haiku-4-5-20251001';
/** @deprecated Model `claude-opus-4-5-20251101` is retired. */
export const MODEL_CLAUDE_OPUS_4_5_20251101 = 'claude-opus-4-5-20251101';
/** @deprecated Model `claude-opus-4-6` is retired. */
export const MODEL_CLAUDE_OPUS_4_6 = 'claude-opus-4-6';
/** @deprecated Model `claude-opus-4-7` is retired. */
export const MODEL_CLAUDE_OPUS_4_7 = 'claude-opus-4-7';
/** @deprecated Model `claude-opus-4-8` is retired. */
export const MODEL_CLAUDE_OPUS_4_8 = 'claude-opus-4-8';
/** @deprecated Model `claude-opus-5` is retired. */
export const MODEL_CLAUDE_OPUS_5 = 'claude-opus-5';
/** @deprecated Model `claude-opus-5-5` is retired. */
export const MODEL_CLAUDE_OPUS_5_5 = 'claude-opus-5-5';
/** @deprecated Model `claude-sonnet-4-5-20250929` is retired; compatibility alias for `MODEL_CLAUDE_SONNET_4_5_20250929`. */
export const MODEL_CLAUDE_SONNET_4_5 = 'claude-sonnet-4-5-20250929';
/** @deprecated Model `claude-sonnet-4-5-20250929` is retired. */
export const MODEL_CLAUDE_SONNET_4_5_20250929 = 'claude-sonnet-4-5-20250929';
/** @deprecated Model `claude-sonnet-4-6` is retired. */
export const MODEL_CLAUDE_SONNET_4_6 = 'claude-sonnet-4-6';
/** @deprecated Model `claude-sonnet-5` is retired. */
export const MODEL_CLAUDE_SONNET_5 = 'claude-sonnet-5';
/** @deprecated Model `claude-sonnet-5-5` is retired. */
export const MODEL_CLAUDE_SONNET_5_5 = 'claude-sonnet-5-5';
export const MODEL_DEEPSEEK_DEEPSEEK_R1 = 'deepseek/deepseek-r1';
export const MODEL_DEEPSEEK_DEEPSEEK_R1_0528 = 'deepseek/deepseek-r1-0528';
export const MODEL_DEEPSEEK_DEEPSEEK_V3 = 'deepseek/deepseek-v3';
export const MODEL_DEEPSEEK_DEEPSEEK_V3_1 = 'deepseek/deepseek-v3.1';
export const MODEL_DEEPSEEK_DEEPSEEK_V3_2 = 'deepseek/deepseek-v3.2';
export const MODEL_DEEPSEEK_DEEPSEEK_V4_1_FLASH = 'deepseek/deepseek-v4.1-flash';
export const MODEL_DEEPSEEK_DEEPSEEK_V4_1_FLASH_1017 = 'deepseek/deepseek-v4.1-flash-1017';
export const MODEL_DEEPSEEK_DEEPSEEK_V4_FLASH = 'deepseek/deepseek-v4-flash';
export const MODEL_DEEPSEEK_DEEPSEEK_V4_FLASH_0731 = 'deepseek/deepseek-v4-flash-0731';
export const MODEL_DEEPSEEK_DEEPSEEK_V4_FLASH_VISION_EXP = 'deepseek/deepseek-v4-flash-vision-exp';
export const MODEL_DEEPSEEK_DEEPSEEK_V4_PRO = 'deepseek/deepseek-v4-pro';
export const MODEL_DEEPSEEK_DEEPSEEK_V4_PRO_0813 = 'deepseek/deepseek-v4-pro-0813';
/** @deprecated Model `deepseek-r1-0528-maas` is retired. */
export const MODEL_DEEPSEEK_R1_0528_MAAS = 'deepseek-r1-0528-maas';
/** @deprecated Model `deepseek-v3.2-maas` is retired. */
export const MODEL_DEEPSEEK_V3_2_MAAS = 'deepseek-v3.2-maas';
/** @deprecated Model `deepseek-v4.1-flash` is retired. */
export const MODEL_DEEPSEEK_V4_1_FLASH = 'deepseek-v4.1-flash';
/** @deprecated Model `deepseek-v4-flash-0731` is retired. */
export const MODEL_DEEPSEEK_V4_FLASH_0731 = 'deepseek-v4-flash-0731';
/** @deprecated Model `deepseek-v4-pro` is retired. */
export const MODEL_DEEPSEEK_V4_PRO = 'deepseek-v4-pro';
/** @deprecated Model `deepseek-v4-pro-0813` is retired. */
export const MODEL_DEEPSEEK_V4_PRO_0813 = 'deepseek-v4-pro-0813';
/** @deprecated Model `devstral-2-123b` is retired. */
export const MODEL_DEVSTRAL_2_123B = 'devstral-2-123b';
/** @deprecated Model `google/gemini-1.5-flash-002` is retired; compatibility alias for `MODEL_GOOGLE_GEMINI_1_5_FLASH_002`. */
export const MODEL_GEMINI_1_5_FLASH_002 = 'google/gemini-1.5-flash-002';
/** @deprecated Model `google/gemini-1.5-pro-002` is retired; compatibility alias for `MODEL_GOOGLE_GEMINI_1_5_PRO_002`. */
export const MODEL_GEMINI_1_5_PRO_002 = 'google/gemini-1.5-pro-002';
/** @deprecated Model `google/gemini-2.0-flash` is retired; compatibility alias for `MODEL_GOOGLE_GEMINI_2_0_FLASH`. */
export const MODEL_GEMINI_2_0_FLASH = 'google/gemini-2.0-flash';
/** @deprecated Model `google/gemini-2.0-flash-lite` is retired; compatibility alias for `MODEL_GOOGLE_GEMINI_2_0_FLASH_LITE`. */
export const MODEL_GEMINI_2_0_FLASH_LITE = 'google/gemini-2.0-flash-lite';
/** @deprecated Compatibility alias; use `MODEL_GOOGLE_GEMINI_2_5_FLASH` instead. */
export const MODEL_GEMINI_2_5_FLASH = 'google/gemini-2.5-flash';
/** @deprecated Compatibility alias; use `MODEL_GOOGLE_GEMINI_2_5_PRO` instead. */
export const MODEL_GEMINI_2_5_PRO = 'google/gemini-2.5-pro';
/** @deprecated Compatibility alias; use `MODEL_GOOGLE_GEMINI_3_1_FLASH_LITE` instead. */
export const MODEL_GEMINI_3_1_FLASH_LITE = 'google/gemini-3.1-flash-lite';
/** @deprecated Model `google/gemini-3.1-pro` is retired; compatibility alias for `MODEL_GOOGLE_GEMINI_3_1_PRO`. */
export const MODEL_GEMINI_3_1_PRO = 'google/gemini-3.1-pro';
/** @deprecated Model `gemini-3.1-pro-preview` is retired. */
export const MODEL_GEMINI_3_1_PRO_PREVIEW = 'gemini-3.1-pro-preview';
/** @deprecated Model `gemini-3.5-flash` is retired. */
export const MODEL_GEMINI_3_5_FLASH = 'gemini-3.5-flash';
/** @deprecated Model `gemini-3.5-flash-lite` is retired. */
export const MODEL_GEMINI_3_5_FLASH_LITE = 'gemini-3.5-flash-lite';
/** @deprecated Model `gemini-3.5-live-translate-preview` is retired. */
export const MODEL_GEMINI_3_5_LIVE_TRANSLATE_PREVIEW = 'gemini-3.5-live-translate-preview';
/** @deprecated Model `gemini-3.6-flash` is retired. */
export const MODEL_GEMINI_3_6_FLASH = 'gemini-3.6-flash';
/** @deprecated Model `gemini-3.7-flash` is retired. */
export const MODEL_GEMINI_3_7_FLASH = 'gemini-3.7-flash';
/** @deprecated Model `google/gemini-3.8-flash` is retired; compatibility alias for `MODEL_GOOGLE_GEMINI_3_8_FLASH`. */
export const MODEL_GEMINI_3_8_FLASH = 'google/gemini-3.8-flash';
/** @deprecated Model `gemini-3-flash-preview` is retired. */
export const MODEL_GEMINI_3_FLASH_PREVIEW = 'gemini-3-flash-preview';
/** @deprecated Model `gemma-3-12b-it` is retired. */
export const MODEL_GEMMA_3_12B_IT = 'gemma-3-12b-it';
/** @deprecated Model `gemma-3-27b-it` is retired. */
export const MODEL_GEMMA_3_27B_IT = 'gemma-3-27b-it';
/** @deprecated Model `gemma-3-4b-it` is retired. */
export const MODEL_GEMMA_3_4B_IT = 'gemma-3-4b-it';
/** @deprecated Model `glm-4.7` is retired. */
export const MODEL_GLM_4_7 = 'glm-4.7';
/** @deprecated Model `glm-4.7-flash` is retired. */
export const MODEL_GLM_4_7_FLASH = 'glm-4.7-flash';
/** @deprecated Model `glm-4.7-maas` is retired. */
export const MODEL_GLM_4_7_MAAS = 'glm-4.7-maas';
/** @deprecated Model `glm-5` is retired. */
export const MODEL_GLM_5 = 'glm-5';
/** @deprecated Model `glm-5.1` is retired. */
export const MODEL_GLM_5_1 = 'glm-5.1';
/** @deprecated Model `glm-5.2` is retired. */
export const MODEL_GLM_5_2 = 'glm-5.2';
/** @deprecated Model `glm-5.2-fast-preview` is retired. */
export const MODEL_GLM_5_2_FAST_PREVIEW = 'glm-5.2-fast-preview';
/** @deprecated Model `glm-5.2-maas` is retired. */
export const MODEL_GLM_5_2_MAAS = 'glm-5.2-maas';
/** @deprecated Model `glm-5.3` is retired. */
export const MODEL_GLM_5_3 = 'glm-5.3';
/** @deprecated Model `glm-5.3-prime` is retired. */
export const MODEL_GLM_5_3_PRIME = 'glm-5.3-prime';
/** @deprecated Model `glm-5-maas` is retired. */
export const MODEL_GLM_5_MAAS = 'glm-5-maas';
/** @deprecated Model `global.amazon.nova-2-lite-v1:0` is retired. */
export const MODEL_GLOBAL_AMAZON_NOVA_2_LITE_V1_0 = 'global.amazon.nova-2-lite-v1:0';
/** @deprecated Model `google/gemini-1.5-flash-002` is retired. */
export const MODEL_GOOGLE_GEMINI_1_5_FLASH_002 = 'google/gemini-1.5-flash-002';
/** @deprecated Model `google/gemini-1.5-pro-002` is retired. */
export const MODEL_GOOGLE_GEMINI_1_5_PRO_002 = 'google/gemini-1.5-pro-002';
/** @deprecated Model `google/gemini-2.0-flash` is retired. */
export const MODEL_GOOGLE_GEMINI_2_0_FLASH = 'google/gemini-2.0-flash';
/** @deprecated Model `google/gemini-2.0-flash-lite` is retired. */
export const MODEL_GOOGLE_GEMINI_2_0_FLASH_LITE = 'google/gemini-2.0-flash-lite';
export const MODEL_GOOGLE_GEMINI_2_5_FLASH = 'google/gemini-2.5-flash';
export const MODEL_GOOGLE_GEMINI_2_5_PRO = 'google/gemini-2.5-pro';
export const MODEL_GOOGLE_GEMINI_3_1_FLASH_LITE = 'google/gemini-3.1-flash-lite';
/** @deprecated Model `google/gemini-3.1-pro` is retired. */
export const MODEL_GOOGLE_GEMINI_3_1_PRO = 'google/gemini-3.1-pro';
export const MODEL_GOOGLE_GEMINI_3_5_FLASH = 'google/gemini-3.5-flash';
export const MODEL_GOOGLE_GEMINI_3_7_FLASH = 'google/gemini-3.7-flash';
/** @deprecated Model `google/gemini-3.8-flash` is retired. */
export const MODEL_GOOGLE_GEMINI_3_8_FLASH = 'google/gemini-3.8-flash';
export const MODEL_GOOGLE_GEMMA_3_12B_IT = 'google/gemma-3-12b-it';
export const MODEL_GOOGLE_GEMMA_3_27B_IT = 'google/gemma-3-27b-it';
export const MODEL_GOOGLE_GEMMA_3_4B_IT = 'google/gemma-3-4b-it';
export const MODEL_GOOGLE_GEMMA_4_26B_A4B_IT = 'google/gemma-4-26b-a4b-it';
export const MODEL_GOOGLE_GEMMA_4_31B_IT = 'google/gemma-4-31b-it';
export const MODEL_GOOGLE_GEMMA_4_31B_IT_TURBO = 'google/gemma-4-31b-it-turbo';
export const MODEL_GOOGLE_GEMMA_4_31B_IT_ULTRA = 'google/gemma-4-31b-it-ultra';
/** @deprecated Model `gpt-3.5-turbo` is retired. */
export const MODEL_GPT_3_5_TURBO = 'gpt-3.5-turbo';
/** @deprecated Model `gpt-3.5-turbo-0125` is retired. */
export const MODEL_GPT_3_5_TURBO_0125 = 'gpt-3.5-turbo-0125';
/** @deprecated Model `gpt-3.5-turbo-1106` is retired. */
export const MODEL_GPT_3_5_TURBO_1106 = 'gpt-3.5-turbo-1106';
/** @deprecated Model `gpt-3.5-turbo-16k` is retired. */
export const MODEL_GPT_3_5_TURBO_16K = 'gpt-3.5-turbo-16k';
/** @deprecated Model `gpt-3.5-turbo-instruct` is retired. */
export const MODEL_GPT_3_5_TURBO_INSTRUCT = 'gpt-3.5-turbo-instruct';
/** @deprecated Model `gpt-4` is retired. */
export const MODEL_GPT_4 = 'gpt-4';
/** @deprecated Model `gpt-4o` is retired. */
export const MODEL_GPT_4O = 'gpt-4o';
/** @deprecated Model `gpt-4o-2024-05-13` is retired. */
export const MODEL_GPT_4O_2024_05_13 = 'gpt-4o-2024-05-13';
/** @deprecated Model `gpt-4o-2024-08-06` is retired. */
export const MODEL_GPT_4O_2024_08_06 = 'gpt-4o-2024-08-06';
/** @deprecated Model `gpt-4o-2024-11-20` is retired. */
export const MODEL_GPT_4O_2024_11_20 = 'gpt-4o-2024-11-20';
/** @deprecated Model `gpt-4o-mini` is retired. */
export const MODEL_GPT_4O_MINI = 'gpt-4o-mini';
/** @deprecated Model `gpt-4o-mini-2024-07-18` is retired. */
export const MODEL_GPT_4O_MINI_2024_07_18 = 'gpt-4o-mini-2024-07-18';
/** @deprecated Model `gpt-4o-mini-search-preview` is retired. */
export const MODEL_GPT_4O_MINI_SEARCH_PREVIEW = 'gpt-4o-mini-search-preview';
/** @deprecated Model `gpt-4o-mini-search-preview-2025-03-11` is retired. */
export const MODEL_GPT_4O_MINI_SEARCH_PREVIEW_2025_03_11 = 'gpt-4o-mini-search-preview-2025-03-11';
/** @deprecated Model `gpt-4o-mini-transcribe` is retired. */
export const MODEL_GPT_4O_MINI_TRANSCRIBE = 'gpt-4o-mini-transcribe';
/** @deprecated Model `gpt-4o-mini-transcribe-2025-03-20` is retired. */
export const MODEL_GPT_4O_MINI_TRANSCRIBE_2025_03_20 = 'gpt-4o-mini-transcribe-2025-03-20';
/** @deprecated Model `gpt-4o-mini-transcribe-2025-12-15` is retired. */
export const MODEL_GPT_4O_MINI_TRANSCRIBE_2025_12_15 = 'gpt-4o-mini-transcribe-2025-12-15';
/** @deprecated Model `gpt-4o-mini-tts` is retired. */
export const MODEL_GPT_4O_MINI_TTS = 'gpt-4o-mini-tts';
/** @deprecated Model `gpt-4o-mini-tts-2025-03-20` is retired. */
export const MODEL_GPT_4O_MINI_TTS_2025_03_20 = 'gpt-4o-mini-tts-2025-03-20';
/** @deprecated Model `gpt-4o-mini-tts-2025-12-15` is retired. */
export const MODEL_GPT_4O_MINI_TTS_2025_12_15 = 'gpt-4o-mini-tts-2025-12-15';
/** @deprecated Model `gpt-4o-search-preview` is retired. */
export const MODEL_GPT_4O_SEARCH_PREVIEW = 'gpt-4o-search-preview';
/** @deprecated Model `gpt-4o-search-preview-2025-03-11` is retired. */
export const MODEL_GPT_4O_SEARCH_PREVIEW_2025_03_11 = 'gpt-4o-search-preview-2025-03-11';
/** @deprecated Model `gpt-4o-transcribe` is retired. */
export const MODEL_GPT_4O_TRANSCRIBE = 'gpt-4o-transcribe';
/** @deprecated Model `gpt-4o-transcribe-diarize` is retired. */
export const MODEL_GPT_4O_TRANSCRIBE_DIARIZE = 'gpt-4o-transcribe-diarize';
/** @deprecated Model `gpt-4-0613` is retired. */
export const MODEL_GPT_4_0613 = 'gpt-4-0613';
/** @deprecated Model `gpt-4.1` is retired. */
export const MODEL_GPT_4_1 = 'gpt-4.1';
/** @deprecated Model `gpt-4.1-2025-04-14` is retired. */
export const MODEL_GPT_4_1_2025_04_14 = 'gpt-4.1-2025-04-14';
/** @deprecated Model `gpt-4.1-mini` is retired. */
export const MODEL_GPT_4_1_MINI = 'gpt-4.1-mini';
/** @deprecated Model `gpt-4.1-mini-2025-04-14` is retired. */
export const MODEL_GPT_4_1_MINI_2025_04_14 = 'gpt-4.1-mini-2025-04-14';
/** @deprecated Model `gpt-4.1-nano` is retired. */
export const MODEL_GPT_4_1_NANO = 'gpt-4.1-nano';
/** @deprecated Model `gpt-4.1-nano-2025-04-14` is retired. */
export const MODEL_GPT_4_1_NANO_2025_04_14 = 'gpt-4.1-nano-2025-04-14';
/** @deprecated Model `gpt-4-turbo` is retired. */
export const MODEL_GPT_4_TURBO = 'gpt-4-turbo';
/** @deprecated Model `gpt-4-turbo-2024-04-09` is retired. */
export const MODEL_GPT_4_TURBO_2024_04_09 = 'gpt-4-turbo-2024-04-09';
/** @deprecated Model `gpt-5` is retired. */
export const MODEL_GPT_5 = 'gpt-5';
/** @deprecated Model `gpt-5.1` is retired. */
export const MODEL_GPT_5_1 = 'gpt-5.1';
/** @deprecated Model `gpt-5.1-2025-11-13` is retired. */
export const MODEL_GPT_5_1_2025_11_13 = 'gpt-5.1-2025-11-13';
/** @deprecated Model `gpt-5.1-chat-latest` is retired. */
export const MODEL_GPT_5_1_CHAT_LATEST = 'gpt-5.1-chat-latest';
/** @deprecated Model `gpt-5.2` is retired. */
export const MODEL_GPT_5_2 = 'gpt-5.2';
/** @deprecated Model `gpt-5-2025-08-07` is retired. */
export const MODEL_GPT_5_2025_08_07 = 'gpt-5-2025-08-07';
/** @deprecated Model `gpt-5.2-2025-12-11` is retired. */
export const MODEL_GPT_5_2_2025_12_11 = 'gpt-5.2-2025-12-11';
/** @deprecated Model `gpt-5.2-chat-latest` is retired. */
export const MODEL_GPT_5_2_CHAT_LATEST = 'gpt-5.2-chat-latest';
/** @deprecated Model `gpt-5.2-pro` is retired. */
export const MODEL_GPT_5_2_PRO = 'gpt-5.2-pro';
/** @deprecated Model `gpt-5.2-pro-2025-12-11` is retired. */
export const MODEL_GPT_5_2_PRO_2025_12_11 = 'gpt-5.2-pro-2025-12-11';
/** @deprecated Model `gpt-5.3-chat-latest` is retired. */
export const MODEL_GPT_5_3_CHAT_LATEST = 'gpt-5.3-chat-latest';
/** @deprecated Model `gpt-5.3-codex` is retired. */
export const MODEL_GPT_5_3_CODEX = 'gpt-5.3-codex';
/** @deprecated Model `gpt-5.4` is retired. */
export const MODEL_GPT_5_4 = 'gpt-5.4';
/** @deprecated Model `gpt-5.4-2026-03-05` is retired. */
export const MODEL_GPT_5_4_2026_03_05 = 'gpt-5.4-2026-03-05';
/** @deprecated Model `gpt-5.4-mini` is retired. */
export const MODEL_GPT_5_4_MINI = 'gpt-5.4-mini';
/** @deprecated Model `gpt-5.4-mini-2026-03-17` is retired. */
export const MODEL_GPT_5_4_MINI_2026_03_17 = 'gpt-5.4-mini-2026-03-17';
/** @deprecated Model `gpt-5.4-nano` is retired. */
export const MODEL_GPT_5_4_NANO = 'gpt-5.4-nano';
/** @deprecated Model `gpt-5.4-nano-2026-03-17` is retired. */
export const MODEL_GPT_5_4_NANO_2026_03_17 = 'gpt-5.4-nano-2026-03-17';
/** @deprecated Model `gpt-5.4-pro` is retired. */
export const MODEL_GPT_5_4_PRO = 'gpt-5.4-pro';
/** @deprecated Model `gpt-5.4-pro-2026-03-05` is retired. */
export const MODEL_GPT_5_4_PRO_2026_03_05 = 'gpt-5.4-pro-2026-03-05';
/** @deprecated Model `gpt-5.5` is retired. */
export const MODEL_GPT_5_5 = 'gpt-5.5';
/** @deprecated Model `gpt-5.5-2026-04-23` is retired. */
export const MODEL_GPT_5_5_2026_04_23 = 'gpt-5.5-2026-04-23';
/** @deprecated Model `gpt-5.5-pro` is retired. */
export const MODEL_GPT_5_5_PRO = 'gpt-5.5-pro';
/** @deprecated Model `gpt-5.5-pro-2026-04-23` is retired. */
export const MODEL_GPT_5_5_PRO_2026_04_23 = 'gpt-5.5-pro-2026-04-23';
/** @deprecated Model `gpt-5.6-luna` is retired. */
export const MODEL_GPT_5_6_LUNA = 'gpt-5.6-luna';
/** @deprecated Model `gpt-5.6-sol` is retired. */
export const MODEL_GPT_5_6_SOL = 'gpt-5.6-sol';
/** @deprecated Model `gpt-5.6-terra` is retired. */
export const MODEL_GPT_5_6_TERRA = 'gpt-5.6-terra';
/** @deprecated Model `gpt-5-mini` is retired. */
export const MODEL_GPT_5_MINI = 'gpt-5-mini';
/** @deprecated Model `gpt-5-mini-2025-08-07` is retired. */
export const MODEL_GPT_5_MINI_2025_08_07 = 'gpt-5-mini-2025-08-07';
/** @deprecated Model `gpt-5-nano` is retired. */
export const MODEL_GPT_5_NANO = 'gpt-5-nano';
/** @deprecated Model `gpt-5-nano-2025-08-07` is retired. */
export const MODEL_GPT_5_NANO_2025_08_07 = 'gpt-5-nano-2025-08-07';
/** @deprecated Model `gpt-5-pro` is retired. */
export const MODEL_GPT_5_PRO = 'gpt-5-pro';
/** @deprecated Model `gpt-5-pro-2025-10-06` is retired. */
export const MODEL_GPT_5_PRO_2025_10_06 = 'gpt-5-pro-2025-10-06';
/** @deprecated Model `gpt-5-search-api` is retired. */
export const MODEL_GPT_5_SEARCH_API = 'gpt-5-search-api';
/** @deprecated Model `gpt-5-search-api-2025-10-14` is retired. */
export const MODEL_GPT_5_SEARCH_API_2025_10_14 = 'gpt-5-search-api-2025-10-14';
/** @deprecated Model `gpt-6.1-sol` is retired. */
export const MODEL_GPT_6_1_SOL = 'gpt-6.1-sol';
/** @deprecated Model `gpt-6-astra` is retired. */
export const MODEL_GPT_6_ASTRA = 'gpt-6-astra';
/** @deprecated Model `gpt-6-luna` is retired. */
export const MODEL_GPT_6_LUNA = 'gpt-6-luna';
/** @deprecated Model `gpt-6-sol` is retired. */
export const MODEL_GPT_6_SOL = 'gpt-6-sol';
/** @deprecated Model `gpt-audio` is retired. */
export const MODEL_GPT_AUDIO = 'gpt-audio';
/** @deprecated Model `gpt-audio-1.5` is retired. */
export const MODEL_GPT_AUDIO_1_5 = 'gpt-audio-1.5';
/** @deprecated Model `gpt-audio-2025-08-28` is retired. */
export const MODEL_GPT_AUDIO_2025_08_28 = 'gpt-audio-2025-08-28';
/** @deprecated Model `gpt-audio-mini` is retired. */
export const MODEL_GPT_AUDIO_MINI = 'gpt-audio-mini';
/** @deprecated Model `gpt-audio-mini-2025-12-15` is retired. */
export const MODEL_GPT_AUDIO_MINI_2025_12_15 = 'gpt-audio-mini-2025-12-15';
/** @deprecated Model `gpt-image-1` is retired. */
export const MODEL_GPT_IMAGE_1 = 'gpt-image-1';
/** @deprecated Model `gpt-image-1.5` is retired. */
export const MODEL_GPT_IMAGE_1_5 = 'gpt-image-1.5';
/** @deprecated Model `gpt-image-1-mini` is retired. */
export const MODEL_GPT_IMAGE_1_MINI = 'gpt-image-1-mini';
/** @deprecated Model `gpt-image-2` is retired. */
export const MODEL_GPT_IMAGE_2 = 'gpt-image-2';
/** @deprecated Model `gpt-image-2-2026-04-21` is retired. */
export const MODEL_GPT_IMAGE_2_2026_04_21 = 'gpt-image-2-2026-04-21';
/** @deprecated Model `gpt-image-2.5-flare` is retired. */
export const MODEL_GPT_IMAGE_2_5_FLARE = 'gpt-image-2.5-flare';
/** @deprecated Model `gpt-image-2.5-flare-2026-09-08` is retired. */
export const MODEL_GPT_IMAGE_2_5_FLARE_2026_09_08 = 'gpt-image-2.5-flare-2026-09-08';
/** @deprecated Model `gpt-image-2.5-sunburst` is retired. */
export const MODEL_GPT_IMAGE_2_5_SUNBURST = 'gpt-image-2.5-sunburst';
/** @deprecated Model `gpt-image-2.5-sunburst-2026-09-08` is retired. */
export const MODEL_GPT_IMAGE_2_5_SUNBURST_2026_09_08 = 'gpt-image-2.5-sunburst-2026-09-08';
/** @deprecated Model `gpt-live-transcribe` is retired. */
export const MODEL_GPT_LIVE_TRANSCRIBE = 'gpt-live-transcribe';
/** @deprecated Model `gpt-oss-120b-1` is retired. */
export const MODEL_GPT_OSS_120B_1 = 'gpt-oss-120b-1';
/** @deprecated Model `gpt-oss-120b-maas` is retired. */
export const MODEL_GPT_OSS_120B_MAAS = 'gpt-oss-120b-maas';
/** @deprecated Model `gpt-oss-20b-1` is retired. */
export const MODEL_GPT_OSS_20B_1 = 'gpt-oss-20b-1';
/** @deprecated Model `gpt-oss-safeguard-120b` is retired. */
export const MODEL_GPT_OSS_SAFEGUARD_120B = 'gpt-oss-safeguard-120b';
/** @deprecated Model `gpt-oss-safeguard-20b` is retired. */
export const MODEL_GPT_OSS_SAFEGUARD_20B = 'gpt-oss-safeguard-20b';
/** @deprecated Model `gpt-transcribe` is retired. */
export const MODEL_GPT_TRANSCRIBE = 'gpt-transcribe';
/** @deprecated Model `grok-4-1-fast-non-reasoning` is retired. */
export const MODEL_GROK_4_1_FAST_NON_REASONING = 'grok-4-1-fast-non-reasoning';
/** @deprecated Model `grok-4-1-fast-reasoning` is retired. */
export const MODEL_GROK_4_1_FAST_REASONING = 'grok-4-1-fast-reasoning';
export const MODEL_IBM_GRANITE_GRANITE_4_2_8B = 'ibm-granite/granite-4.2-8b';
/** @deprecated Model `kimi-k2.5` is retired. */
export const MODEL_KIMI_K2_5 = 'kimi-k2.5';
/** @deprecated Model `kimi-k2.7-code` is retired. */
export const MODEL_KIMI_K2_7_CODE = 'kimi-k2.7-code';
/** @deprecated Model `kimi-k2-thinking` is retired. */
export const MODEL_KIMI_K2_THINKING = 'kimi-k2-thinking';
/** @deprecated Model `kimi-k2-thinking-maas` is retired. */
export const MODEL_KIMI_K2_THINKING_MAAS = 'kimi-k2-thinking-maas';
/** @deprecated Model `kimi-k3` is retired. */
export const MODEL_KIMI_K3 = 'kimi-k3';
/** @deprecated Model `kimi/kimi-k3` is retired. */
export const MODEL_KIMI_KIMI_K3 = 'kimi/kimi-k3';
/** @deprecated Model `llama3-1-70b-instruct` is retired. */
export const MODEL_LLAMA3_1_70B_INSTRUCT = 'llama3-1-70b-instruct';
/** @deprecated Model `llama3-1-8b-instruct` is retired. */
export const MODEL_LLAMA3_1_8B_INSTRUCT = 'llama3-1-8b-instruct';
/** @deprecated Model `llama3-3-70b-instruct` is retired. */
export const MODEL_LLAMA3_3_70B_INSTRUCT = 'llama3-3-70b-instruct';
/** @deprecated Model `llama4-maverick-17b-instruct` is retired. */
export const MODEL_LLAMA4_MAVERICK_17B_INSTRUCT = 'llama4-maverick-17b-instruct';
/** @deprecated Model `llama4-scout-17b-instruct` is retired. */
export const MODEL_LLAMA4_SCOUT_17B_INSTRUCT = 'llama4-scout-17b-instruct';
/** @deprecated Model `Llama-3.3-70B-Instruct` is retired. */
export const MODEL_LLAMA_3_3_70B_INSTRUCT = 'Llama-3.3-70B-Instruct';
/** @deprecated Model `Llama-4-Maverick-17B-128E-Instruct-FP8` is retired. */
export const MODEL_LLAMA_4_MAVERICK_17B_128E_INSTRUCT_FP8 = 'Llama-4-Maverick-17B-128E-Instruct-FP8';
/** @deprecated Model `Llama-4-Scout-17B-16E-Instruct` is retired. */
export const MODEL_LLAMA_4_SCOUT_17B_16E_INSTRUCT = 'Llama-4-Scout-17B-16E-Instruct';
/** @deprecated Model `magistral-small-2509` is retired. */
export const MODEL_MAGISTRAL_SMALL_2509 = 'magistral-small-2509';
export const MODEL_META_LLAMA4_MAVERICK_17B_INSTRUCT = 'meta/llama4-maverick-17b-instruct';
export const MODEL_META_LLAMA4_SCOUT_17B_INSTRUCT = 'meta/llama4-scout-17b-instruct';
export const MODEL_META_LLAMA_3_1_70B_INSTRUCT = 'meta/llama-3.1-70b-instruct';
export const MODEL_META_LLAMA_3_1_8B_INSTRUCT = 'meta/llama-3.1-8b-instruct';
export const MODEL_META_LLAMA_3_1_8B_INSTRUCT_TURBO = 'meta/llama-3.1-8b-instruct-turbo';
/** @deprecated Model `meta/llama-3.2-11b-vision-instruct` is retired; compatibility alias for `MODEL_META_LLAMA_3_2_11B_VISION_INSTRUCT`. */
export const MODEL_META_LLAMA_3_2_11B_VISION = 'meta/llama-3.2-11b-vision-instruct';
/** @deprecated Model `meta/llama-3.2-11b-vision-instruct` is retired. */
export const MODEL_META_LLAMA_3_2_11B_VISION_INSTRUCT = 'meta/llama-3.2-11b-vision-instruct';
/** @deprecated Model `meta/llama-3.2-1b-instruct` is retired. */
export const MODEL_META_LLAMA_3_2_1B_INSTRUCT = 'meta/llama-3.2-1b-instruct';
/** @deprecated Model `meta/llama-3.2-3b-instruct` is retired. */
export const MODEL_META_LLAMA_3_2_3B_INSTRUCT = 'meta/llama-3.2-3b-instruct';
/** @deprecated Model `meta/llama-3.2-90b-vision-instruct` is retired; compatibility alias for `MODEL_META_LLAMA_3_2_90B_VISION_INSTRUCT`. */
export const MODEL_META_LLAMA_3_2_90B_VISION = 'meta/llama-3.2-90b-vision-instruct';
/** @deprecated Model `meta/llama-3.2-90b-vision-instruct` is retired. */
export const MODEL_META_LLAMA_3_2_90B_VISION_INSTRUCT = 'meta/llama-3.2-90b-vision-instruct';
export const MODEL_META_LLAMA_3_3_70B_INSTRUCT = 'meta/llama-3.3-70b-instruct';
export const MODEL_META_LLAMA_3_3_70B_INSTRUCT_TURBO = 'meta/llama-3.3-70b-instruct-turbo';
export const MODEL_META_LLAMA_4_MAVERICK_17B_128E_INSTRUCT_FP8 = 'meta/llama-4-maverick-17b-128e-instruct-fp8';
export const MODEL_META_LLAMA_4_SCOUT_17B_16E_INSTRUCT = 'meta/llama-4-scout-17b-16e-instruct';
/** @deprecated Model `meta/llama-guard-4-12b` is retired. */
export const MODEL_META_LLAMA_GUARD_4_12B = 'meta/llama-guard-4-12b';
/** @deprecated Model `meta/muse-ember-1.0` is retired. */
export const MODEL_META_MUSE_EMBER_1_0 = 'meta/muse-ember-1.0';
/** @deprecated Model `meta/muse-spark-1.1` is retired. */
export const MODEL_META_MUSE_SPARK_1_1 = 'meta/muse-spark-1.1';
/** @deprecated Model `meta/muse-wonder-1.0` is retired. */
export const MODEL_META_MUSE_WONDER_1_0 = 'meta/muse-wonder-1.0';
export const MODEL_MICROSOFT_PHI_4 = 'microsoft/phi-4';
export const MODEL_MICROSOFT_PHI_4_MINI_REASONING = 'microsoft/phi-4-mini-reasoning';
export const MODEL_MICROSOFT_PHI_4_MULTIMODAL_INSTRUCT = 'microsoft/phi-4-multimodal-instruct';
export const MODEL_MICROSOFT_PHI_4_REASONING = 'microsoft/phi-4-reasoning';
/** @deprecated Model `minimax-m2` is retired. */
export const MODEL_MINIMAX_M2 = 'minimax-m2';
/** @deprecated Model `minimax-m2.1` is retired. */
export const MODEL_MINIMAX_M2_1 = 'minimax-m2.1';
/** @deprecated Model `minimax-m2.5` is retired. */
export const MODEL_MINIMAX_M2_5 = 'minimax-m2.5';
/** @deprecated Model `minimax-m2-maas` is retired. */
export const MODEL_MINIMAX_M2_MAAS = 'minimax-m2-maas';
export const MODEL_MINIMAX_MINIMAX_M2 = 'minimax/minimax-m2';
export const MODEL_MINIMAX_MINIMAX_M2_1 = 'minimax/minimax-m2.1';
export const MODEL_MINIMAX_MINIMAX_M2_5 = 'minimax/minimax-m2.5';
/** @deprecated Model `minimax/minimax-m3` is retired. */
export const MODEL_MINIMAX_MINIMAX_M3 = 'minimax/minimax-m3';
/** @deprecated Model `ministral-3-14b-instruct` is retired. */
export const MODEL_MINISTRAL_3_14B_INSTRUCT = 'ministral-3-14b-instruct';
/** @deprecated Model `ministral-3-3b-instruct` is retired. */
export const MODEL_MINISTRAL_3_3B_INSTRUCT = 'ministral-3-3b-instruct';
/** @deprecated Model `ministral-3-8b-instruct` is retired. */
export const MODEL_MINISTRAL_3_8B_INSTRUCT = 'ministral-3-8b-instruct';
export const MODEL_MISTRAL_DEVSTRAL_2_123B = 'mistral/devstral-2-123b';
/** @deprecated Model `mistral-large-3-675b-instruct` is retired. */
export const MODEL_MISTRAL_LARGE_3_675B_INSTRUCT = 'mistral-large-3-675b-instruct';
export const MODEL_MISTRAL_MAGISTRAL_SMALL_2509 = 'mistral/magistral-small-2509';
/** @deprecated Model `mistral-medium-2505` is retired. */
export const MODEL_MISTRAL_MEDIUM_2505 = 'mistral-medium-2505';
export const MODEL_MISTRAL_MINISTRAL_3_14B_INSTRUCT = 'mistral/ministral-3-14b-instruct';
export const MODEL_MISTRAL_MINISTRAL_3_3B_INSTRUCT = 'mistral/ministral-3-3b-instruct';
export const MODEL_MISTRAL_MINISTRAL_3_8B_INSTRUCT = 'mistral/ministral-3-8b-instruct';
export const MODEL_MISTRAL_MISTRAL_LARGE_3_675B_INSTRUCT = 'mistral/mistral-large-3-675b-instruct';
export const MODEL_MISTRAL_MISTRAL_MEDIUM_2505 = 'mistral/mistral-medium-2505';
export const MODEL_MISTRAL_MISTRAL_NEMO_INSTRUCT_2407 = 'mistral/mistral-nemo-instruct-2407';
export const MODEL_MISTRAL_MISTRAL_SMALL_24B_INSTRUCT_2501 = 'mistral/mistral-small-24b-instruct-2501';
export const MODEL_MISTRAL_MISTRAL_SMALL_2503 = 'mistral/mistral-small-2503';
export const MODEL_MISTRAL_MISTRAL_SMALL_3_2_24B_INSTRUCT_2506 = 'mistral/mistral-small-3.2-24b-instruct-2506';
export const MODEL_MISTRAL_PIXTRAL_LARGE_2502 = 'mistral/pixtral-large-2502';
/** @deprecated Model `mistral-small-2503` is retired. */
export const MODEL_MISTRAL_SMALL_2503 = 'mistral-small-2503';
export const MODEL_MOONSHOT_KIMI_K2_5 = 'moonshot/kimi-k2.5';
export const MODEL_MOONSHOT_KIMI_K2_6 = 'moonshot/kimi-k2.6';
export const MODEL_MOONSHOT_KIMI_K2_7_CODE = 'moonshot/kimi-k2.7-code';
export const MODEL_MOONSHOT_KIMI_K2_THINKING = 'moonshot/kimi-k2-thinking';
export const MODEL_MOONSHOT_KIMI_K3 = 'moonshot/kimi-k3';
export const MODEL_MOONSHOT_KIMI_K3_1_PRO = 'moonshot/kimi-k3.1-pro';
/** @deprecated Model `nemotron-nano-12b-v2` is retired. */
export const MODEL_NEMOTRON_NANO_12B_V2 = 'nemotron-nano-12b-v2';
/** @deprecated Model `nemotron-nano-3-30b` is retired. */
export const MODEL_NEMOTRON_NANO_3_30B = 'nemotron-nano-3-30b';
/** @deprecated Model `nemotron-nano-9b-v2` is retired. */
export const MODEL_NEMOTRON_NANO_9B_V2 = 'nemotron-nano-9b-v2';
/** @deprecated Model `nemotron-super-3-120b` is retired. */
export const MODEL_NEMOTRON_SUPER_3_120B = 'nemotron-super-3-120b';
/** @deprecated Model `nova-2-lite` is retired. */
export const MODEL_NOVA_2_LITE = 'nova-2-lite';
/** @deprecated Model `nova-lite` is retired. */
export const MODEL_NOVA_LITE = 'nova-lite';
export const MODEL_NVIDIA_NEMOTRON_3_5_LIGHTNING = 'nvidia/nemotron-3.5-lightning';
export const MODEL_NVIDIA_NEMOTRON_3_5_SUPER_VL = 'nvidia/nemotron-3.5-super-vl';
export const MODEL_NVIDIA_NEMOTRON_3_SUPER_120B_A12B = 'nvidia/nemotron-3-super-120b-a12b';
export const MODEL_NVIDIA_NEMOTRON_3_ULTRA_550B_A55B = 'nvidia/nemotron-3-ultra-550b-a55b';
/** @deprecated Model `nvidia/nemotron-content-safety-3.5` is retired. */
export const MODEL_NVIDIA_NEMOTRON_CONTENT_SAFETY_3_5 = 'nvidia/nemotron-content-safety-3.5';
export const MODEL_NVIDIA_NEMOTRON_NANO_12B_V2 = 'nvidia/nemotron-nano-12b-v2';
export const MODEL_NVIDIA_NEMOTRON_NANO_3_30B = 'nvidia/nemotron-nano-3-30b';
export const MODEL_NVIDIA_NEMOTRON_NANO_9B_V2 = 'nvidia/nemotron-nano-9b-v2';
export const MODEL_NVIDIA_NEMOTRON_SUPER_3_120B = 'nvidia/nemotron-super-3-120b';
/** @deprecated Model `o1` is retired. */
export const MODEL_O1 = 'o1';
/** @deprecated Model `o1-2024-12-17` is retired. */
export const MODEL_O1_2024_12_17 = 'o1-2024-12-17';
/** @deprecated Model `o1-pro` is retired. */
export const MODEL_O1_PRO = 'o1-pro';
/** @deprecated Model `o1-pro-2025-03-19` is retired. */
export const MODEL_O1_PRO_2025_03_19 = 'o1-pro-2025-03-19';
/** @deprecated Model `o3` is retired. */
export const MODEL_O3 = 'o3';
/** @deprecated Model `o3-2025-04-16` is retired. */
export const MODEL_O3_2025_04_16 = 'o3-2025-04-16';
/** @deprecated Model `o3-mini` is retired. */
export const MODEL_O3_MINI = 'o3-mini';
/** @deprecated Model `o3-mini-2025-01-31` is retired. */
export const MODEL_O3_MINI_2025_01_31 = 'o3-mini-2025-01-31';
/** @deprecated Model `o4-mini` is retired. */
export const MODEL_O4_MINI = 'o4-mini';
/** @deprecated Model `o4-mini-2025-04-16` is retired. */
export const MODEL_O4_MINI_2025_04_16 = 'o4-mini-2025-04-16';
export const MODEL_OPENAI_GPT_4O = 'openai/gpt-4o';
export const MODEL_OPENAI_GPT_4O_MINI = 'openai/gpt-4o-mini';
export const MODEL_OPENAI_GPT_4O_MINI_TRANSCRIBE = 'openai/gpt-4o-mini-transcribe';
export const MODEL_OPENAI_GPT_4O_MINI_TTS = 'openai/gpt-4o-mini-tts';
export const MODEL_OPENAI_GPT_4O_TRANSCRIBE = 'openai/gpt-4o-transcribe';
export const MODEL_OPENAI_GPT_4O_TRANSCRIBE_DIARIZE = 'openai/gpt-4o-transcribe-diarize';
export const MODEL_OPENAI_GPT_4_1 = 'openai/gpt-4.1';
export const MODEL_OPENAI_GPT_4_1_MINI = 'openai/gpt-4.1-mini';
/** @deprecated Model `openai/gpt-5` is retired. */
export const MODEL_OPENAI_GPT_5 = 'openai/gpt-5';
export const MODEL_OPENAI_GPT_5_1 = 'openai/gpt-5.1';
export const MODEL_OPENAI_GPT_5_2 = 'openai/gpt-5.2';
export const MODEL_OPENAI_GPT_5_2_PRO = 'openai/gpt-5.2-pro';
export const MODEL_OPENAI_GPT_5_3_CODEX = 'openai/gpt-5.3-codex';
export const MODEL_OPENAI_GPT_5_4 = 'openai/gpt-5.4';
export const MODEL_OPENAI_GPT_5_4_MINI = 'openai/gpt-5.4-mini';
export const MODEL_OPENAI_GPT_5_4_NANO = 'openai/gpt-5.4-nano';
export const MODEL_OPENAI_GPT_5_4_PRO = 'openai/gpt-5.4-pro';
export const MODEL_OPENAI_GPT_5_5 = 'openai/gpt-5.5';
export const MODEL_OPENAI_GPT_5_5_PRO = 'openai/gpt-5.5-pro';
export const MODEL_OPENAI_GPT_5_6_LUNA = 'openai/gpt-5.6-luna';
export const MODEL_OPENAI_GPT_5_6_SOL = 'openai/gpt-5.6-sol';
export const MODEL_OPENAI_GPT_5_6_TERRA = 'openai/gpt-5.6-terra';
export const MODEL_OPENAI_GPT_5_MINI = 'openai/gpt-5-mini';
/** @deprecated Model `openai/gpt-5-nano` is retired. */
export const MODEL_OPENAI_GPT_5_NANO = 'openai/gpt-5-nano';
export const MODEL_OPENAI_GPT_5_PRO = 'openai/gpt-5-pro';
export const MODEL_OPENAI_GPT_5_SEARCH_API = 'openai/gpt-5-search-api';
export const MODEL_OPENAI_GPT_6_1_SOL = 'openai/gpt-6.1-sol';
export const MODEL_OPENAI_GPT_6_1_TERRA = 'openai/gpt-6.1-terra';
export const MODEL_OPENAI_GPT_6_2_ASTRA = 'openai/gpt-6.2-astra';
export const MODEL_OPENAI_GPT_6_2_SOL = 'openai/gpt-6.2-sol';
export const MODEL_OPENAI_GPT_6_ASTRA = 'openai/gpt-6-astra';
export const MODEL_OPENAI_GPT_6_LUNA = 'openai/gpt-6-luna';
export const MODEL_OPENAI_GPT_6_SOL = 'openai/gpt-6-sol';
export const MODEL_OPENAI_GPT_IMAGE_1_5 = 'openai/gpt-image-1.5';
export const MODEL_OPENAI_GPT_IMAGE_1_MINI = 'openai/gpt-image-1-mini';
export const MODEL_OPENAI_GPT_IMAGE_2 = 'openai/gpt-image-2';
export const MODEL_OPENAI_GPT_IMAGE_2_5_FLARE = 'openai/gpt-image-2.5-flare';
export const MODEL_OPENAI_GPT_IMAGE_2_5_SUNBURST = 'openai/gpt-image-2.5-sunburst';
export const MODEL_OPENAI_GPT_OSS_120B = 'openai/gpt-oss-120b';
export const MODEL_OPENAI_GPT_OSS_120B_ULTRA = 'openai/gpt-oss-120b-ultra';
export const MODEL_OPENAI_GPT_OSS_20B = 'openai/gpt-oss-20b';
export const MODEL_OPENAI_GPT_OSS_SAFEGUARD_120B = 'openai/gpt-oss-safeguard-120b';
export const MODEL_OPENAI_GPT_OSS_SAFEGUARD_20B = 'openai/gpt-oss-safeguard-20b';
/** @deprecated Model `openai/o3` is retired. */
export const MODEL_OPENAI_O3 = 'openai/o3';
export const MODEL_OPENAI_TEXT_EMBEDDING_3_LARGE = 'openai/text-embedding-3-large';
export const MODEL_OPENAI_TEXT_EMBEDDING_3_SMALL = 'openai/text-embedding-3-small';
export const MODEL_OPENAI_TEXT_EMBEDDING_ADA_002 = 'openai/text-embedding-ada-002';
export const MODEL_OPENAI_TTS_1 = 'openai/tts-1';
export const MODEL_OPENAI_TTS_1_HD = 'openai/tts-1-hd';
export const MODEL_OPENAI_WHISPER_1 = 'openai/whisper-1';
/** @deprecated Model `palmyra-vision-7b` is retired. */
export const MODEL_PALMYRA_VISION_7B = 'palmyra-vision-7b';
/** @deprecated Model `Phi-4` is retired. */
export const MODEL_PHI_4 = 'Phi-4';
/** @deprecated Model `Phi-4-mini-instruct` is retired. */
export const MODEL_PHI_4_MINI_INSTRUCT = 'Phi-4-mini-instruct';
/** @deprecated Model `Phi-4-mini-reasoning` is retired. */
export const MODEL_PHI_4_MINI_REASONING = 'Phi-4-mini-reasoning';
/** @deprecated Model `Phi-4-multimodal-instruct` is retired. */
export const MODEL_PHI_4_MULTIMODAL_INSTRUCT = 'Phi-4-multimodal-instruct';
/** @deprecated Model `Phi-4-reasoning` is retired. */
export const MODEL_PHI_4_REASONING = 'Phi-4-reasoning';
/** @deprecated Model `pixtral-large-2502` is retired. */
export const MODEL_PIXTRAL_LARGE_2502 = 'pixtral-large-2502';
/** @deprecated Model `qwen2-7b-instruct` is retired. */
export const MODEL_QWEN2_7B_INSTRUCT = 'qwen2-7b-instruct';
/** @deprecated Model `qwen3-235b-a22b-2507` is retired. */
export const MODEL_QWEN3_235B_A22B_2507 = 'qwen3-235b-a22b-2507';
/** @deprecated Model `qwen3-235b-a22b-instruct-2507-maas` is retired. */
export const MODEL_QWEN3_235B_A22B_INSTRUCT_2507_MAAS = 'qwen3-235b-a22b-instruct-2507-maas';
/** @deprecated Model `qwen3-32b` is retired. */
export const MODEL_QWEN3_32B = 'qwen3-32b';
/** @deprecated Model `qwen3.5-122b-a10b` is retired. */
export const MODEL_QWEN3_5_122B_A10B = 'qwen3.5-122b-a10b';
/** @deprecated Model `qwen3.5-27b` is retired. */
export const MODEL_QWEN3_5_27B = 'qwen3.5-27b';
/** @deprecated Model `qwen3.5-35b-a3b` is retired. */
export const MODEL_QWEN3_5_35B_A3B = 'qwen3.5-35b-a3b';
/** @deprecated Model `qwen3.5-397b-a17b` is retired. */
export const MODEL_QWEN3_5_397B_A17B = 'qwen3.5-397b-a17b';
/** @deprecated Model `qwen3.5-flash` is retired. */
export const MODEL_QWEN3_5_FLASH = 'qwen3.5-flash';
/** @deprecated Model `qwen3.5-flash-2026-02-23` is retired. */
export const MODEL_QWEN3_5_FLASH_2026_02_23 = 'qwen3.5-flash-2026-02-23';
/** @deprecated Model `qwen3.5-livetranslate-flash-realtime` is retired. */
export const MODEL_QWEN3_5_LIVETRANSLATE_FLASH_REALTIME = 'qwen3.5-livetranslate-flash-realtime';
/** @deprecated Model `qwen3.5-livetranslate-flash-realtime-2026-05-19` is retired. */
export const MODEL_QWEN3_5_LIVETRANSLATE_FLASH_REALTIME_2026_05_19 = 'qwen3.5-livetranslate-flash-realtime-2026-05-19';
/** @deprecated Model `qwen3.5-omni-flash` is retired. */
export const MODEL_QWEN3_5_OMNI_FLASH = 'qwen3.5-omni-flash';
/** @deprecated Model `qwen3.5-omni-flash-2026-03-15` is retired. */
export const MODEL_QWEN3_5_OMNI_FLASH_2026_03_15 = 'qwen3.5-omni-flash-2026-03-15';
/** @deprecated Model `qwen3.5-omni-flash-realtime` is retired. */
export const MODEL_QWEN3_5_OMNI_FLASH_REALTIME = 'qwen3.5-omni-flash-realtime';
/** @deprecated Model `qwen3.5-omni-flash-realtime-2026-03-15` is retired. */
export const MODEL_QWEN3_5_OMNI_FLASH_REALTIME_2026_03_15 = 'qwen3.5-omni-flash-realtime-2026-03-15';
/** @deprecated Model `qwen3.5-omni-plus` is retired. */
export const MODEL_QWEN3_5_OMNI_PLUS = 'qwen3.5-omni-plus';
/** @deprecated Model `qwen3.5-omni-plus-2026-03-15` is retired. */
export const MODEL_QWEN3_5_OMNI_PLUS_2026_03_15 = 'qwen3.5-omni-plus-2026-03-15';
/** @deprecated Model `qwen3.5-omni-plus-realtime` is retired. */
export const MODEL_QWEN3_5_OMNI_PLUS_REALTIME = 'qwen3.5-omni-plus-realtime';
/** @deprecated Model `qwen3.5-omni-plus-realtime-2026-03-15` is retired. */
export const MODEL_QWEN3_5_OMNI_PLUS_REALTIME_2026_03_15 = 'qwen3.5-omni-plus-realtime-2026-03-15';
/** @deprecated Model `qwen3.5-plus` is retired. */
export const MODEL_QWEN3_5_PLUS = 'qwen3.5-plus';
/** @deprecated Model `qwen3.5-plus-2026-02-15` is retired. */
export const MODEL_QWEN3_5_PLUS_2026_02_15 = 'qwen3.5-plus-2026-02-15';
/** @deprecated Model `qwen3.5-plus-2026-04-20` is retired. */
export const MODEL_QWEN3_5_PLUS_2026_04_20 = 'qwen3.5-plus-2026-04-20';
/** @deprecated Model `qwen3.6-27b` is retired. */
export const MODEL_QWEN3_6_27B = 'qwen3.6-27b';
/** @deprecated Model `qwen3.6-35b-a3b` is retired. */
export const MODEL_QWEN3_6_35B_A3B = 'qwen3.6-35b-a3b';
/** @deprecated Model `qwen3.6-flash` is retired. */
export const MODEL_QWEN3_6_FLASH = 'qwen3.6-flash';
/** @deprecated Model `qwen3.6-flash-2026-04-16` is retired. */
export const MODEL_QWEN3_6_FLASH_2026_04_16 = 'qwen3.6-flash-2026-04-16';
/** @deprecated Model `qwen3.6-plus` is retired. */
export const MODEL_QWEN3_6_PLUS = 'qwen3.6-plus';
/** @deprecated Model `qwen3.6-plus-2026-04-02` is retired. */
export const MODEL_QWEN3_6_PLUS_2026_04_02 = 'qwen3.6-plus-2026-04-02';
/** @deprecated Model `qwen3.7-flash` is retired. */
export const MODEL_QWEN3_7_FLASH = 'qwen3.7-flash';
/** @deprecated Model `qwen3.7-flash-2026-07-15` is retired. */
export const MODEL_QWEN3_7_FLASH_2026_07_15 = 'qwen3.7-flash-2026-07-15';
/** @deprecated Model `qwen3.7-max` is retired. */
export const MODEL_QWEN3_7_MAX = 'qwen3.7-max';
/** @deprecated Model `qwen3.7-max-2026-05-17` is retired. */
export const MODEL_QWEN3_7_MAX_2026_05_17 = 'qwen3.7-max-2026-05-17';
/** @deprecated Model `qwen3.7-max-2026-05-20` is retired. */
export const MODEL_QWEN3_7_MAX_2026_05_20 = 'qwen3.7-max-2026-05-20';
/** @deprecated Model `qwen3.7-max-2026-06-08` is retired. */
export const MODEL_QWEN3_7_MAX_2026_06_08 = 'qwen3.7-max-2026-06-08';
/** @deprecated Model `qwen3.7-max-preview` is retired. */
export const MODEL_QWEN3_7_MAX_PREVIEW = 'qwen3.7-max-preview';
/** @deprecated Model `qwen3.7-plus` is retired. */
export const MODEL_QWEN3_7_PLUS = 'qwen3.7-plus';
/** @deprecated Model `qwen3.7-plus-2026-05-26` is retired. */
export const MODEL_QWEN3_7_PLUS_2026_05_26 = 'qwen3.7-plus-2026-05-26';
/** @deprecated Model `qwen3.8-27b` is retired. */
export const MODEL_QWEN3_8_27B = 'qwen3.8-27b';
/** @deprecated Model `qwen3.8-2.4t-a95b` is retired. */
export const MODEL_QWEN3_8_2_4T_A95B = 'qwen3.8-2.4t-a95b';
/** @deprecated Model `qwen3.8-flash` is retired. */
export const MODEL_QWEN3_8_FLASH = 'qwen3.8-flash';
/** @deprecated Model `qwen3.8-livetranslate-flash-realtime` is retired. */
export const MODEL_QWEN3_8_LIVETRANSLATE_FLASH_REALTIME = 'qwen3.8-livetranslate-flash-realtime';
/** @deprecated Model `qwen3.8-max` is retired. */
export const MODEL_QWEN3_8_MAX = 'qwen3.8-max';
/** @deprecated Model `qwen3.8-max-0902` is retired. */
export const MODEL_QWEN3_8_MAX_0902 = 'qwen3.8-max-0902';
/** @deprecated Model `qwen3.8-omni-flash` is retired. */
export const MODEL_QWEN3_8_OMNI_FLASH = 'qwen3.8-omni-flash';
/** @deprecated Model `qwen3-coder-30b-a3b` is retired. */
export const MODEL_QWEN3_CODER_30B_A3B = 'qwen3-coder-30b-a3b';
/** @deprecated Model `qwen3-coder-480b-a35b` is retired. */
export const MODEL_QWEN3_CODER_480B_A35B = 'qwen3-coder-480b-a35b';
/** @deprecated Model `qwen3-coder-480b-a35b-instruct-maas` is retired. */
export const MODEL_QWEN3_CODER_480B_A35B_INSTRUCT_MAAS = 'qwen3-coder-480b-a35b-instruct-maas';
/** @deprecated Model `qwen3-coder-flash` is retired. */
export const MODEL_QWEN3_CODER_FLASH = 'qwen3-coder-flash';
/** @deprecated Model `qwen3-livetranslate-flash` is retired. */
export const MODEL_QWEN3_LIVETRANSLATE_FLASH = 'qwen3-livetranslate-flash';
/** @deprecated Model `qwen3-livetranslate-flash-2025-12-01` is retired. */
export const MODEL_QWEN3_LIVETRANSLATE_FLASH_2025_12_01 = 'qwen3-livetranslate-flash-2025-12-01';
/** @deprecated Model `qwen3-next-80b-a3b` is retired. */
export const MODEL_QWEN3_NEXT_80B_A3B = 'qwen3-next-80b-a3b';
/** @deprecated Model `qwen3-next-80b-a3b-instruct-maas` is retired. */
export const MODEL_QWEN3_NEXT_80B_A3B_INSTRUCT_MAAS = 'qwen3-next-80b-a3b-instruct-maas';
/** @deprecated Model `qwen3-next-80b-a3b-thinking-maas` is retired. */
export const MODEL_QWEN3_NEXT_80B_A3B_THINKING_MAAS = 'qwen3-next-80b-a3b-thinking-maas';
/** @deprecated Model `qwen3-omni-flash` is retired. */
export const MODEL_QWEN3_OMNI_FLASH = 'qwen3-omni-flash';
/** @deprecated Model `qwen3-omni-flash-realtime-2025-09-15` is retired. */
export const MODEL_QWEN3_OMNI_FLASH_REALTIME_2025_09_15 = 'qwen3-omni-flash-realtime-2025-09-15';
/** @deprecated Model `qwen3-s2s-flash-realtime` is retired. */
export const MODEL_QWEN3_S2S_FLASH_REALTIME = 'qwen3-s2s-flash-realtime';
/** @deprecated Model `qwen3-vl-235b-a22b` is retired. */
export const MODEL_QWEN3_VL_235B_A22B = 'qwen3-vl-235b-a22b';
/** @deprecated Model `qwen3-vl-plus` is retired. */
export const MODEL_QWEN3_VL_PLUS = 'qwen3-vl-plus';
/** @deprecated Model `qwen-flash` is retired. */
export const MODEL_QWEN_FLASH = 'qwen-flash';
/** @deprecated Model `qwen-flash-character` is retired. */
export const MODEL_QWEN_FLASH_CHARACTER = 'qwen-flash-character';
/** @deprecated Model `qwen-max` is retired. */
export const MODEL_QWEN_MAX = 'qwen-max';
/** @deprecated Model `qwen-mt-flash` is retired. */
export const MODEL_QWEN_MT_FLASH = 'qwen-mt-flash';
/** @deprecated Model `qwen-mt-lite` is retired. */
export const MODEL_QWEN_MT_LITE = 'qwen-mt-lite';
/** @deprecated Model `qwen-mt-plus` is retired. */
export const MODEL_QWEN_MT_PLUS = 'qwen-mt-plus';
/** @deprecated Model `qwen-plus` is retired. */
export const MODEL_QWEN_PLUS = 'qwen-plus';
/** @deprecated Model `qwen-plus-2025-01-25` is retired. */
export const MODEL_QWEN_PLUS_2025_01_25 = 'qwen-plus-2025-01-25';
/** @deprecated Model `qwen-plus-2025-04-28` is retired. */
export const MODEL_QWEN_PLUS_2025_04_28 = 'qwen-plus-2025-04-28';
/** @deprecated Model `qwen-plus-2025-07-14` is retired. */
export const MODEL_QWEN_PLUS_2025_07_14 = 'qwen-plus-2025-07-14';
/** @deprecated Model `qwen-plus-2025-12-01` is retired. */
export const MODEL_QWEN_PLUS_2025_12_01 = 'qwen-plus-2025-12-01';
/** @deprecated Model `qwen-plus-character` is retired. */
export const MODEL_QWEN_PLUS_CHARACTER = 'qwen-plus-character';
/** @deprecated Model `qwen-plus-latest` is retired. */
export const MODEL_QWEN_PLUS_LATEST = 'qwen-plus-latest';
/** @deprecated Model `qwen-turbo` is retired. */
export const MODEL_QWEN_TURBO = 'qwen-turbo';
/** @deprecated Model `qwen-vl-ocr-2025-11-20` is retired. */
export const MODEL_QWEN_VL_OCR_2025_11_20 = 'qwen-vl-ocr-2025-11-20';
/** @deprecated Model `qwq-plus-2025-03-05` is retired. */
export const MODEL_QWQ_PLUS_2025_03_05 = 'qwq-plus-2025-03-05';
/** @deprecated Model `r1` is retired. */
export const MODEL_R1 = 'r1';
/** @deprecated Model `sora-2` is retired. */
export const MODEL_SORA_2 = 'sora-2';
/** @deprecated Model `sora-2-pro` is retired. */
export const MODEL_SORA_2_PRO = 'sora-2-pro';
/** @deprecated Model `text-embedding-3-large` is retired. */
export const MODEL_TEXT_EMBEDDING_3_LARGE = 'text-embedding-3-large';
/** @deprecated Model `text-embedding-3-small` is retired. */
export const MODEL_TEXT_EMBEDDING_3_SMALL = 'text-embedding-3-small';
/** @deprecated Model `text-embedding-ada-002` is retired. */
export const MODEL_TEXT_EMBEDDING_ADA_002 = 'text-embedding-ada-002';
/** @deprecated Model `tts-1` is retired. */
export const MODEL_TTS_1 = 'tts-1';
/** @deprecated Model `tts-1-1106` is retired. */
export const MODEL_TTS_1_1106 = 'tts-1-1106';
/** @deprecated Model `tts-1-hd` is retired. */
export const MODEL_TTS_1_HD = 'tts-1-hd';
/** @deprecated Model `tts-1-hd-1106` is retired. */
export const MODEL_TTS_1_HD_1106 = 'tts-1-hd-1106';
export const MODEL_TYPESAFE_JEV = 'typesafe/jev';
/** @deprecated Compatibility alias; use `MODEL_TYPESAFE_JEV` instead. */
export const MODEL_TYPESAFE_JEV_SYSTEM_ONE = 'typesafe/jev';
/** @deprecated Model `v3` is retired. */
export const MODEL_V3 = 'v3';
/** @deprecated Model `v3.2` is retired. */
export const MODEL_V3_2 = 'v3.2';
/** @deprecated Model `voxtral-mini-3b-2507` is retired. */
export const MODEL_VOXTRAL_MINI_3B_2507 = 'voxtral-mini-3b-2507';
/** @deprecated Model `voxtral-small-24b-2507` is retired. */
export const MODEL_VOXTRAL_SMALL_24B_2507 = 'voxtral-small-24b-2507';
/** @deprecated Model `whisper-1` is retired. */
export const MODEL_WHISPER_1 = 'whisper-1';
export const MODEL_XAI_GROK_4_1_FAST_NON_REASONING = 'xai/grok-4.1-fast-non-reasoning';
export const MODEL_XAI_GROK_4_1_FAST_REASONING = 'xai/grok-4.1-fast-reasoning';
export const MODEL_XIAOMI_MIMO_V2_6_FLASH = 'xiaomi/mimo-v2.6-flash';
export const MODEL_XIAOMI_MIMO_V2_6_PRO = 'xiaomi/mimo-v2.6-pro';
export const MODEL_ZAI_GLM_4_6 = 'zai/glm-4.6';
export const MODEL_ZAI_GLM_4_7 = 'zai/glm-4.7';
export const MODEL_ZAI_GLM_4_7_FLASH = 'zai/glm-4.7-flash';
export const MODEL_ZAI_GLM_5 = 'zai/glm-5';
export const MODEL_ZAI_GLM_5_1 = 'zai/glm-5.1';
export const MODEL_ZAI_GLM_5_2 = 'zai/glm-5.2';
export const MODEL_ZAI_GLM_5_2_FAST_PREVIEW = 'zai/glm-5.2-fast-preview';
export const MODEL_ZAI_GLM_5_3 = 'zai/glm-5.3';
export const MODEL_ZAI_GLM_5_3_FLASH = 'zai/glm-5.3-flash';
export const MODEL_ZAI_GLM_5_3_PRIME = 'zai/glm-5.3-prime';
/** @deprecated Model `ZHIPU/GLM-5.3` is retired. */
export const MODEL_ZHIPU_GLM_5_3 = 'ZHIPU/GLM-5.3';

export const MODELS = {
  ALIBABA_QWEN2_5_72B_INSTRUCT: MODEL_ALIBABA_QWEN2_5_72B_INSTRUCT,
  ALIBABA_QWEN3_14B: MODEL_ALIBABA_QWEN3_14B,
  ALIBABA_QWEN3_235B_A22B_2507: MODEL_ALIBABA_QWEN3_235B_A22B_2507,
  ALIBABA_QWEN3_235B_A22B_INSTRUCT_2507: MODEL_ALIBABA_QWEN3_235B_A22B_INSTRUCT_2507,
  ALIBABA_QWEN3_30B_A3B: MODEL_ALIBABA_QWEN3_30B_A3B,
  ALIBABA_QWEN3_32B: MODEL_ALIBABA_QWEN3_32B,
  ALIBABA_QWEN3_5_122B_A10B: MODEL_ALIBABA_QWEN3_5_122B_A10B,
  ALIBABA_QWEN3_5_27B: MODEL_ALIBABA_QWEN3_5_27B,
  ALIBABA_QWEN3_5_35B_A3B: MODEL_ALIBABA_QWEN3_5_35B_A3B,
  ALIBABA_QWEN3_5_397B_A17B: MODEL_ALIBABA_QWEN3_5_397B_A17B,
  ALIBABA_QWEN3_5_9B: MODEL_ALIBABA_QWEN3_5_9B,
  ALIBABA_QWEN3_5_FLASH: MODEL_ALIBABA_QWEN3_5_FLASH,
  ALIBABA_QWEN3_5_PLUS: MODEL_ALIBABA_QWEN3_5_PLUS,
  ALIBABA_QWEN3_6_27B: MODEL_ALIBABA_QWEN3_6_27B,
  ALIBABA_QWEN3_6_35B_A3B: MODEL_ALIBABA_QWEN3_6_35B_A3B,
  ALIBABA_QWEN3_6_FLASH: MODEL_ALIBABA_QWEN3_6_FLASH,
  ALIBABA_QWEN3_6_PLUS: MODEL_ALIBABA_QWEN3_6_PLUS,
  ALIBABA_QWEN3_7_FLASH: MODEL_ALIBABA_QWEN3_7_FLASH,
  ALIBABA_QWEN3_7_MAX: MODEL_ALIBABA_QWEN3_7_MAX,
  ALIBABA_QWEN3_7_MAX_PREVIEW: MODEL_ALIBABA_QWEN3_7_MAX_PREVIEW,
  ALIBABA_QWEN3_7_PLUS: MODEL_ALIBABA_QWEN3_7_PLUS,
  ALIBABA_QWEN3_8_27B: MODEL_ALIBABA_QWEN3_8_27B,
  ALIBABA_QWEN3_8_2_4T_A95B: MODEL_ALIBABA_QWEN3_8_2_4T_A95B,
  ALIBABA_QWEN3_8_FLASH: MODEL_ALIBABA_QWEN3_8_FLASH,
  ALIBABA_QWEN3_8_MAX: MODEL_ALIBABA_QWEN3_8_MAX,
  ALIBABA_QWEN3_8_MAX_0902: MODEL_ALIBABA_QWEN3_8_MAX_0902,
  ALIBABA_QWEN3_CODER_30B_A3B: MODEL_ALIBABA_QWEN3_CODER_30B_A3B,
  ALIBABA_QWEN3_CODER_480B_A35B: MODEL_ALIBABA_QWEN3_CODER_480B_A35B,
  ALIBABA_QWEN3_CODER_480B_A35B_INSTRUCT_TURBO: MODEL_ALIBABA_QWEN3_CODER_480B_A35B_INSTRUCT_TURBO,
  ALIBABA_QWEN3_CODER_FLASH: MODEL_ALIBABA_QWEN3_CODER_FLASH,
  ALIBABA_QWEN3_NEXT_80B_A3B: MODEL_ALIBABA_QWEN3_NEXT_80B_A3B,
  ALIBABA_QWEN3_NEXT_80B_A3B_INSTRUCT: MODEL_ALIBABA_QWEN3_NEXT_80B_A3B_INSTRUCT,
  ALIBABA_QWEN3_VL_235B_A22B: MODEL_ALIBABA_QWEN3_VL_235B_A22B,
  ALIBABA_QWEN3_VL_235B_A22B_INSTRUCT: MODEL_ALIBABA_QWEN3_VL_235B_A22B_INSTRUCT,
  ALIBABA_QWEN3_VL_30B_A3B_INSTRUCT: MODEL_ALIBABA_QWEN3_VL_30B_A3B_INSTRUCT,
  ALIBABA_QWEN3_VL_PLUS: MODEL_ALIBABA_QWEN3_VL_PLUS,
  ALIBABA_QWEN4_MAX: MODEL_ALIBABA_QWEN4_MAX,
  ALIBABA_QWEN_FLASH: MODEL_ALIBABA_QWEN_FLASH,
  ALIBABA_QWEN_FLASH_CHARACTER: MODEL_ALIBABA_QWEN_FLASH_CHARACTER,
  ALIBABA_QWEN_MAX: MODEL_ALIBABA_QWEN_MAX,
  ALIBABA_QWEN_MT_FLASH: MODEL_ALIBABA_QWEN_MT_FLASH,
  ALIBABA_QWEN_MT_LITE: MODEL_ALIBABA_QWEN_MT_LITE,
  ALIBABA_QWEN_MT_PLUS: MODEL_ALIBABA_QWEN_MT_PLUS,
  ALIBABA_QWEN_PLUS: MODEL_ALIBABA_QWEN_PLUS,
  ALIBABA_QWEN_PLUS_CHARACTER: MODEL_ALIBABA_QWEN_PLUS_CHARACTER,
  ALIBABA_QWEN_PLUS_CHARACTER_JA: MODEL_ALIBABA_QWEN_PLUS_CHARACTER_JA,
  ALIBABA_QWEN_VL_OCR: MODEL_ALIBABA_QWEN_VL_OCR,
  AMAZON_NOVA_2_LITE: MODEL_AMAZON_NOVA_2_LITE,
  AMAZON_NOVA_LITE_V1: MODEL_AMAZON_NOVA_LITE_V1,
  AMAZON_NOVA_MICRO_V1: MODEL_AMAZON_NOVA_MICRO_V1,
  AMAZON_NOVA_PRO_V1: MODEL_AMAZON_NOVA_PRO_V1,
  ANTHROPIC_CLAUDE_FABLE_5: MODEL_ANTHROPIC_CLAUDE_FABLE_5,
  ANTHROPIC_CLAUDE_FABLE_5_1: MODEL_ANTHROPIC_CLAUDE_FABLE_5_1,
  ANTHROPIC_CLAUDE_FABLE_5_2: MODEL_ANTHROPIC_CLAUDE_FABLE_5_2,
  ANTHROPIC_CLAUDE_HAIKU_4_5: MODEL_ANTHROPIC_CLAUDE_HAIKU_4_5,
  ANTHROPIC_CLAUDE_HAIKU_5_5: MODEL_ANTHROPIC_CLAUDE_HAIKU_5_5,
  ANTHROPIC_CLAUDE_OPUS_4_5: MODEL_ANTHROPIC_CLAUDE_OPUS_4_5,
  ANTHROPIC_CLAUDE_OPUS_4_6: MODEL_ANTHROPIC_CLAUDE_OPUS_4_6,
  ANTHROPIC_CLAUDE_OPUS_4_7: MODEL_ANTHROPIC_CLAUDE_OPUS_4_7,
  ANTHROPIC_CLAUDE_OPUS_4_8: MODEL_ANTHROPIC_CLAUDE_OPUS_4_8,
  ANTHROPIC_CLAUDE_OPUS_5: MODEL_ANTHROPIC_CLAUDE_OPUS_5,
  ANTHROPIC_CLAUDE_OPUS_5_5: MODEL_ANTHROPIC_CLAUDE_OPUS_5_5,
  ANTHROPIC_CLAUDE_SONNET_4_6: MODEL_ANTHROPIC_CLAUDE_SONNET_4_6,
  ANTHROPIC_CLAUDE_SONNET_5: MODEL_ANTHROPIC_CLAUDE_SONNET_5,
  ANTHROPIC_CLAUDE_SONNET_5_5: MODEL_ANTHROPIC_CLAUDE_SONNET_5_5,
  BYTEDANCE_SEED_2_0_CODE: MODEL_BYTEDANCE_SEED_2_0_CODE,
  BYTEDANCE_SEED_2_0_PRO: MODEL_BYTEDANCE_SEED_2_0_PRO,
  CHATGPT_IMAGE_LATEST: MODEL_CHATGPT_IMAGE_LATEST,
  CHAT_LATEST: MODEL_CHAT_LATEST,
  CLAUDE_3_7_SONNET: MODEL_CLAUDE_3_7_SONNET,
  CLAUDE_FABLE_5: MODEL_CLAUDE_FABLE_5,
  CLAUDE_FABLE_5_1: MODEL_CLAUDE_FABLE_5_1,
  CLAUDE_HAIKU_4_5_20251001: MODEL_CLAUDE_HAIKU_4_5_20251001,
  CLAUDE_OPUS_4_5_20251101: MODEL_CLAUDE_OPUS_4_5_20251101,
  CLAUDE_OPUS_4_6: MODEL_CLAUDE_OPUS_4_6,
  CLAUDE_OPUS_4_7: MODEL_CLAUDE_OPUS_4_7,
  CLAUDE_OPUS_4_8: MODEL_CLAUDE_OPUS_4_8,
  CLAUDE_OPUS_5: MODEL_CLAUDE_OPUS_5,
  CLAUDE_OPUS_5_5: MODEL_CLAUDE_OPUS_5_5,
  CLAUDE_SONNET_4_5: MODEL_CLAUDE_SONNET_4_5,
  CLAUDE_SONNET_4_5_20250929: MODEL_CLAUDE_SONNET_4_5_20250929,
  CLAUDE_SONNET_4_6: MODEL_CLAUDE_SONNET_4_6,
  CLAUDE_SONNET_5: MODEL_CLAUDE_SONNET_5,
  CLAUDE_SONNET_5_5: MODEL_CLAUDE_SONNET_5_5,
  DEEPSEEK_DEEPSEEK_R1: MODEL_DEEPSEEK_DEEPSEEK_R1,
  DEEPSEEK_DEEPSEEK_R1_0528: MODEL_DEEPSEEK_DEEPSEEK_R1_0528,
  DEEPSEEK_DEEPSEEK_V3: MODEL_DEEPSEEK_DEEPSEEK_V3,
  DEEPSEEK_DEEPSEEK_V3_1: MODEL_DEEPSEEK_DEEPSEEK_V3_1,
  DEEPSEEK_DEEPSEEK_V3_2: MODEL_DEEPSEEK_DEEPSEEK_V3_2,
  DEEPSEEK_DEEPSEEK_V4_1_FLASH: MODEL_DEEPSEEK_DEEPSEEK_V4_1_FLASH,
  DEEPSEEK_DEEPSEEK_V4_1_FLASH_1017: MODEL_DEEPSEEK_DEEPSEEK_V4_1_FLASH_1017,
  DEEPSEEK_DEEPSEEK_V4_FLASH: MODEL_DEEPSEEK_DEEPSEEK_V4_FLASH,
  DEEPSEEK_DEEPSEEK_V4_FLASH_0731: MODEL_DEEPSEEK_DEEPSEEK_V4_FLASH_0731,
  DEEPSEEK_DEEPSEEK_V4_FLASH_VISION_EXP: MODEL_DEEPSEEK_DEEPSEEK_V4_FLASH_VISION_EXP,
  DEEPSEEK_DEEPSEEK_V4_PRO: MODEL_DEEPSEEK_DEEPSEEK_V4_PRO,
  DEEPSEEK_DEEPSEEK_V4_PRO_0813: MODEL_DEEPSEEK_DEEPSEEK_V4_PRO_0813,
  DEEPSEEK_R1_0528_MAAS: MODEL_DEEPSEEK_R1_0528_MAAS,
  DEEPSEEK_V3_2_MAAS: MODEL_DEEPSEEK_V3_2_MAAS,
  DEEPSEEK_V4_1_FLASH: MODEL_DEEPSEEK_V4_1_FLASH,
  DEEPSEEK_V4_FLASH_0731: MODEL_DEEPSEEK_V4_FLASH_0731,
  DEEPSEEK_V4_PRO: MODEL_DEEPSEEK_V4_PRO,
  DEEPSEEK_V4_PRO_0813: MODEL_DEEPSEEK_V4_PRO_0813,
  DEVSTRAL_2_123B: MODEL_DEVSTRAL_2_123B,
  GEMINI_1_5_FLASH_002: MODEL_GEMINI_1_5_FLASH_002,
  GEMINI_1_5_PRO_002: MODEL_GEMINI_1_5_PRO_002,
  GEMINI_2_0_FLASH: MODEL_GEMINI_2_0_FLASH,
  GEMINI_2_0_FLASH_LITE: MODEL_GEMINI_2_0_FLASH_LITE,
  /** @deprecated Compatibility alias; use `GOOGLE_GEMINI_2_5_FLASH` instead. */
  GEMINI_2_5_FLASH: 'gemini-2.5-flash',
  /** @deprecated Compatibility alias; use `GOOGLE_GEMINI_2_5_PRO` instead. */
  GEMINI_2_5_PRO: 'gemini-2.5-pro',
  GEMINI_3_1_FLASH_LITE: MODEL_GEMINI_3_1_FLASH_LITE,
  GEMINI_3_1_PRO: MODEL_GEMINI_3_1_PRO,
  GEMINI_3_1_PRO_PREVIEW: MODEL_GEMINI_3_1_PRO_PREVIEW,
  GEMINI_3_5_FLASH: MODEL_GEMINI_3_5_FLASH,
  GEMINI_3_5_FLASH_LITE: MODEL_GEMINI_3_5_FLASH_LITE,
  GEMINI_3_5_LIVE_TRANSLATE_PREVIEW: MODEL_GEMINI_3_5_LIVE_TRANSLATE_PREVIEW,
  GEMINI_3_6_FLASH: MODEL_GEMINI_3_6_FLASH,
  GEMINI_3_7_FLASH: MODEL_GEMINI_3_7_FLASH,
  GEMINI_3_8_FLASH: MODEL_GEMINI_3_8_FLASH,
  GEMINI_3_FLASH_PREVIEW: MODEL_GEMINI_3_FLASH_PREVIEW,
  GEMMA_3_12B_IT: MODEL_GEMMA_3_12B_IT,
  GEMMA_3_27B_IT: MODEL_GEMMA_3_27B_IT,
  GEMMA_3_4B_IT: MODEL_GEMMA_3_4B_IT,
  GLM_4_7: MODEL_GLM_4_7,
  GLM_4_7_FLASH: MODEL_GLM_4_7_FLASH,
  GLM_4_7_MAAS: MODEL_GLM_4_7_MAAS,
  GLM_5: MODEL_GLM_5,
  GLM_5_1: MODEL_GLM_5_1,
  GLM_5_2: MODEL_GLM_5_2,
  GLM_5_2_FAST_PREVIEW: MODEL_GLM_5_2_FAST_PREVIEW,
  GLM_5_2_MAAS: MODEL_GLM_5_2_MAAS,
  GLM_5_3: MODEL_GLM_5_3,
  GLM_5_3_PRIME: MODEL_GLM_5_3_PRIME,
  GLM_5_MAAS: MODEL_GLM_5_MAAS,
  GLOBAL_AMAZON_NOVA_2_LITE_V1_0: MODEL_GLOBAL_AMAZON_NOVA_2_LITE_V1_0,
  GOOGLE_GEMINI_1_5_FLASH_002: MODEL_GOOGLE_GEMINI_1_5_FLASH_002,
  GOOGLE_GEMINI_1_5_PRO_002: MODEL_GOOGLE_GEMINI_1_5_PRO_002,
  GOOGLE_GEMINI_2_0_FLASH: MODEL_GOOGLE_GEMINI_2_0_FLASH,
  GOOGLE_GEMINI_2_0_FLASH_LITE: MODEL_GOOGLE_GEMINI_2_0_FLASH_LITE,
  GOOGLE_GEMINI_2_5_FLASH: MODEL_GOOGLE_GEMINI_2_5_FLASH,
  GOOGLE_GEMINI_2_5_PRO: MODEL_GOOGLE_GEMINI_2_5_PRO,
  GOOGLE_GEMINI_3_1_FLASH_LITE: MODEL_GOOGLE_GEMINI_3_1_FLASH_LITE,
  GOOGLE_GEMINI_3_1_PRO: MODEL_GOOGLE_GEMINI_3_1_PRO,
  GOOGLE_GEMINI_3_5_FLASH: MODEL_GOOGLE_GEMINI_3_5_FLASH,
  GOOGLE_GEMINI_3_7_FLASH: MODEL_GOOGLE_GEMINI_3_7_FLASH,
  GOOGLE_GEMINI_3_8_FLASH: MODEL_GOOGLE_GEMINI_3_8_FLASH,
  GOOGLE_GEMMA_3_12B_IT: MODEL_GOOGLE_GEMMA_3_12B_IT,
  GOOGLE_GEMMA_3_27B_IT: MODEL_GOOGLE_GEMMA_3_27B_IT,
  GOOGLE_GEMMA_3_4B_IT: MODEL_GOOGLE_GEMMA_3_4B_IT,
  GOOGLE_GEMMA_4_26B_A4B_IT: MODEL_GOOGLE_GEMMA_4_26B_A4B_IT,
  GOOGLE_GEMMA_4_31B_IT: MODEL_GOOGLE_GEMMA_4_31B_IT,
  GOOGLE_GEMMA_4_31B_IT_TURBO: MODEL_GOOGLE_GEMMA_4_31B_IT_TURBO,
  GOOGLE_GEMMA_4_31B_IT_ULTRA: MODEL_GOOGLE_GEMMA_4_31B_IT_ULTRA,
  GPT_3_5_TURBO: MODEL_GPT_3_5_TURBO,
  GPT_3_5_TURBO_0125: MODEL_GPT_3_5_TURBO_0125,
  GPT_3_5_TURBO_1106: MODEL_GPT_3_5_TURBO_1106,
  GPT_3_5_TURBO_16K: MODEL_GPT_3_5_TURBO_16K,
  GPT_3_5_TURBO_INSTRUCT: MODEL_GPT_3_5_TURBO_INSTRUCT,
  GPT_4: MODEL_GPT_4,
  GPT_4O: MODEL_GPT_4O,
  GPT_4O_2024_05_13: MODEL_GPT_4O_2024_05_13,
  GPT_4O_2024_08_06: MODEL_GPT_4O_2024_08_06,
  GPT_4O_2024_11_20: MODEL_GPT_4O_2024_11_20,
  GPT_4O_MINI: MODEL_GPT_4O_MINI,
  GPT_4O_MINI_2024_07_18: MODEL_GPT_4O_MINI_2024_07_18,
  GPT_4O_MINI_SEARCH_PREVIEW: MODEL_GPT_4O_MINI_SEARCH_PREVIEW,
  GPT_4O_MINI_SEARCH_PREVIEW_2025_03_11: MODEL_GPT_4O_MINI_SEARCH_PREVIEW_2025_03_11,
  GPT_4O_MINI_TRANSCRIBE: MODEL_GPT_4O_MINI_TRANSCRIBE,
  GPT_4O_MINI_TRANSCRIBE_2025_03_20: MODEL_GPT_4O_MINI_TRANSCRIBE_2025_03_20,
  GPT_4O_MINI_TRANSCRIBE_2025_12_15: MODEL_GPT_4O_MINI_TRANSCRIBE_2025_12_15,
  GPT_4O_MINI_TTS: MODEL_GPT_4O_MINI_TTS,
  GPT_4O_MINI_TTS_2025_03_20: MODEL_GPT_4O_MINI_TTS_2025_03_20,
  GPT_4O_MINI_TTS_2025_12_15: MODEL_GPT_4O_MINI_TTS_2025_12_15,
  GPT_4O_SEARCH_PREVIEW: MODEL_GPT_4O_SEARCH_PREVIEW,
  GPT_4O_SEARCH_PREVIEW_2025_03_11: MODEL_GPT_4O_SEARCH_PREVIEW_2025_03_11,
  GPT_4O_TRANSCRIBE: MODEL_GPT_4O_TRANSCRIBE,
  GPT_4O_TRANSCRIBE_DIARIZE: MODEL_GPT_4O_TRANSCRIBE_DIARIZE,
  GPT_4_0613: MODEL_GPT_4_0613,
  GPT_4_1: MODEL_GPT_4_1,
  GPT_4_1_2025_04_14: MODEL_GPT_4_1_2025_04_14,
  GPT_4_1_MINI: MODEL_GPT_4_1_MINI,
  GPT_4_1_MINI_2025_04_14: MODEL_GPT_4_1_MINI_2025_04_14,
  GPT_4_1_NANO: MODEL_GPT_4_1_NANO,
  GPT_4_1_NANO_2025_04_14: MODEL_GPT_4_1_NANO_2025_04_14,
  GPT_4_TURBO: MODEL_GPT_4_TURBO,
  GPT_4_TURBO_2024_04_09: MODEL_GPT_4_TURBO_2024_04_09,
  GPT_5: MODEL_GPT_5,
  GPT_5_1: MODEL_GPT_5_1,
  GPT_5_1_2025_11_13: MODEL_GPT_5_1_2025_11_13,
  GPT_5_1_CHAT_LATEST: MODEL_GPT_5_1_CHAT_LATEST,
  GPT_5_2: MODEL_GPT_5_2,
  GPT_5_2025_08_07: MODEL_GPT_5_2025_08_07,
  GPT_5_2_2025_12_11: MODEL_GPT_5_2_2025_12_11,
  GPT_5_2_CHAT_LATEST: MODEL_GPT_5_2_CHAT_LATEST,
  GPT_5_2_PRO: MODEL_GPT_5_2_PRO,
  GPT_5_2_PRO_2025_12_11: MODEL_GPT_5_2_PRO_2025_12_11,
  GPT_5_3_CHAT_LATEST: MODEL_GPT_5_3_CHAT_LATEST,
  GPT_5_3_CODEX: MODEL_GPT_5_3_CODEX,
  GPT_5_4: MODEL_GPT_5_4,
  GPT_5_4_2026_03_05: MODEL_GPT_5_4_2026_03_05,
  GPT_5_4_MINI: MODEL_GPT_5_4_MINI,
  GPT_5_4_MINI_2026_03_17: MODEL_GPT_5_4_MINI_2026_03_17,
  GPT_5_4_NANO: MODEL_GPT_5_4_NANO,
  GPT_5_4_NANO_2026_03_17: MODEL_GPT_5_4_NANO_2026_03_17,
  GPT_5_4_PRO: MODEL_GPT_5_4_PRO,
  GPT_5_4_PRO_2026_03_05: MODEL_GPT_5_4_PRO_2026_03_05,
  GPT_5_5: MODEL_GPT_5_5,
  GPT_5_5_2026_04_23: MODEL_GPT_5_5_2026_04_23,
  GPT_5_5_PRO: MODEL_GPT_5_5_PRO,
  GPT_5_5_PRO_2026_04_23: MODEL_GPT_5_5_PRO_2026_04_23,
  GPT_5_6_LUNA: MODEL_GPT_5_6_LUNA,
  GPT_5_6_SOL: MODEL_GPT_5_6_SOL,
  GPT_5_6_TERRA: MODEL_GPT_5_6_TERRA,
  GPT_5_MINI: MODEL_GPT_5_MINI,
  GPT_5_MINI_2025_08_07: MODEL_GPT_5_MINI_2025_08_07,
  GPT_5_NANO: MODEL_GPT_5_NANO,
  GPT_5_NANO_2025_08_07: MODEL_GPT_5_NANO_2025_08_07,
  GPT_5_PRO: MODEL_GPT_5_PRO,
  GPT_5_PRO_2025_10_06: MODEL_GPT_5_PRO_2025_10_06,
  GPT_5_SEARCH_API: MODEL_GPT_5_SEARCH_API,
  GPT_5_SEARCH_API_2025_10_14: MODEL_GPT_5_SEARCH_API_2025_10_14,
  GPT_6_1_SOL: MODEL_GPT_6_1_SOL,
  GPT_6_ASTRA: MODEL_GPT_6_ASTRA,
  GPT_6_LUNA: MODEL_GPT_6_LUNA,
  GPT_6_SOL: MODEL_GPT_6_SOL,
  GPT_AUDIO: MODEL_GPT_AUDIO,
  GPT_AUDIO_1_5: MODEL_GPT_AUDIO_1_5,
  GPT_AUDIO_2025_08_28: MODEL_GPT_AUDIO_2025_08_28,
  GPT_AUDIO_MINI: MODEL_GPT_AUDIO_MINI,
  GPT_AUDIO_MINI_2025_12_15: MODEL_GPT_AUDIO_MINI_2025_12_15,
  GPT_IMAGE_1: MODEL_GPT_IMAGE_1,
  GPT_IMAGE_1_5: MODEL_GPT_IMAGE_1_5,
  GPT_IMAGE_1_MINI: MODEL_GPT_IMAGE_1_MINI,
  GPT_IMAGE_2: MODEL_GPT_IMAGE_2,
  GPT_IMAGE_2_2026_04_21: MODEL_GPT_IMAGE_2_2026_04_21,
  GPT_IMAGE_2_5_FLARE: MODEL_GPT_IMAGE_2_5_FLARE,
  GPT_IMAGE_2_5_FLARE_2026_09_08: MODEL_GPT_IMAGE_2_5_FLARE_2026_09_08,
  GPT_IMAGE_2_5_SUNBURST: MODEL_GPT_IMAGE_2_5_SUNBURST,
  GPT_IMAGE_2_5_SUNBURST_2026_09_08: MODEL_GPT_IMAGE_2_5_SUNBURST_2026_09_08,
  GPT_LIVE_TRANSCRIBE: MODEL_GPT_LIVE_TRANSCRIBE,
  GPT_OSS_120B_1: MODEL_GPT_OSS_120B_1,
  GPT_OSS_120B_MAAS: MODEL_GPT_OSS_120B_MAAS,
  GPT_OSS_20B_1: MODEL_GPT_OSS_20B_1,
  GPT_OSS_SAFEGUARD_120B: MODEL_GPT_OSS_SAFEGUARD_120B,
  GPT_OSS_SAFEGUARD_20B: MODEL_GPT_OSS_SAFEGUARD_20B,
  GPT_TRANSCRIBE: MODEL_GPT_TRANSCRIBE,
  GROK_4_1_FAST_NON_REASONING: MODEL_GROK_4_1_FAST_NON_REASONING,
  GROK_4_1_FAST_REASONING: MODEL_GROK_4_1_FAST_REASONING,
  IBM_GRANITE_GRANITE_4_2_8B: MODEL_IBM_GRANITE_GRANITE_4_2_8B,
  KIMI_K2_5: MODEL_KIMI_K2_5,
  KIMI_K2_7_CODE: MODEL_KIMI_K2_7_CODE,
  KIMI_K2_THINKING: MODEL_KIMI_K2_THINKING,
  KIMI_K2_THINKING_MAAS: MODEL_KIMI_K2_THINKING_MAAS,
  KIMI_K3: MODEL_KIMI_K3,
  KIMI_KIMI_K3: MODEL_KIMI_KIMI_K3,
  LLAMA3_1_70B_INSTRUCT: MODEL_LLAMA3_1_70B_INSTRUCT,
  LLAMA3_1_8B_INSTRUCT: MODEL_LLAMA3_1_8B_INSTRUCT,
  LLAMA3_3_70B_INSTRUCT: MODEL_LLAMA3_3_70B_INSTRUCT,
  LLAMA4_MAVERICK_17B_INSTRUCT: MODEL_LLAMA4_MAVERICK_17B_INSTRUCT,
  LLAMA4_SCOUT_17B_INSTRUCT: MODEL_LLAMA4_SCOUT_17B_INSTRUCT,
  LLAMA_3_3_70B_INSTRUCT: MODEL_LLAMA_3_3_70B_INSTRUCT,
  LLAMA_4_MAVERICK_17B_128E_INSTRUCT_FP8: MODEL_LLAMA_4_MAVERICK_17B_128E_INSTRUCT_FP8,
  LLAMA_4_SCOUT_17B_16E_INSTRUCT: MODEL_LLAMA_4_SCOUT_17B_16E_INSTRUCT,
  MAGISTRAL_SMALL_2509: MODEL_MAGISTRAL_SMALL_2509,
  META_LLAMA4_MAVERICK_17B_INSTRUCT: MODEL_META_LLAMA4_MAVERICK_17B_INSTRUCT,
  META_LLAMA4_SCOUT_17B_INSTRUCT: MODEL_META_LLAMA4_SCOUT_17B_INSTRUCT,
  META_LLAMA_3_1_70B_INSTRUCT: MODEL_META_LLAMA_3_1_70B_INSTRUCT,
  META_LLAMA_3_1_8B_INSTRUCT: MODEL_META_LLAMA_3_1_8B_INSTRUCT,
  META_LLAMA_3_1_8B_INSTRUCT_TURBO: MODEL_META_LLAMA_3_1_8B_INSTRUCT_TURBO,
  META_LLAMA_3_2_11B_VISION: MODEL_META_LLAMA_3_2_11B_VISION,
  META_LLAMA_3_2_11B_VISION_INSTRUCT: MODEL_META_LLAMA_3_2_11B_VISION_INSTRUCT,
  META_LLAMA_3_2_1B_INSTRUCT: MODEL_META_LLAMA_3_2_1B_INSTRUCT,
  META_LLAMA_3_2_3B_INSTRUCT: MODEL_META_LLAMA_3_2_3B_INSTRUCT,
  META_LLAMA_3_2_90B_VISION: MODEL_META_LLAMA_3_2_90B_VISION,
  META_LLAMA_3_2_90B_VISION_INSTRUCT: MODEL_META_LLAMA_3_2_90B_VISION_INSTRUCT,
  META_LLAMA_3_3_70B_INSTRUCT: MODEL_META_LLAMA_3_3_70B_INSTRUCT,
  META_LLAMA_3_3_70B_INSTRUCT_TURBO: MODEL_META_LLAMA_3_3_70B_INSTRUCT_TURBO,
  META_LLAMA_4_MAVERICK_17B_128E_INSTRUCT_FP8: MODEL_META_LLAMA_4_MAVERICK_17B_128E_INSTRUCT_FP8,
  META_LLAMA_4_SCOUT_17B_16E_INSTRUCT: MODEL_META_LLAMA_4_SCOUT_17B_16E_INSTRUCT,
  META_LLAMA_GUARD_4_12B: MODEL_META_LLAMA_GUARD_4_12B,
  META_MUSE_EMBER_1_0: MODEL_META_MUSE_EMBER_1_0,
  META_MUSE_SPARK_1_1: MODEL_META_MUSE_SPARK_1_1,
  META_MUSE_WONDER_1_0: MODEL_META_MUSE_WONDER_1_0,
  MICROSOFT_PHI_4: MODEL_MICROSOFT_PHI_4,
  MICROSOFT_PHI_4_MINI_REASONING: MODEL_MICROSOFT_PHI_4_MINI_REASONING,
  MICROSOFT_PHI_4_MULTIMODAL_INSTRUCT: MODEL_MICROSOFT_PHI_4_MULTIMODAL_INSTRUCT,
  MICROSOFT_PHI_4_REASONING: MODEL_MICROSOFT_PHI_4_REASONING,
  MINIMAX_M2: MODEL_MINIMAX_M2,
  MINIMAX_M2_1: MODEL_MINIMAX_M2_1,
  MINIMAX_M2_5: MODEL_MINIMAX_M2_5,
  MINIMAX_M2_MAAS: MODEL_MINIMAX_M2_MAAS,
  MINIMAX_MINIMAX_M2: MODEL_MINIMAX_MINIMAX_M2,
  MINIMAX_MINIMAX_M2_1: MODEL_MINIMAX_MINIMAX_M2_1,
  MINIMAX_MINIMAX_M2_5: MODEL_MINIMAX_MINIMAX_M2_5,
  MINIMAX_MINIMAX_M3: MODEL_MINIMAX_MINIMAX_M3,
  MINISTRAL_3_14B_INSTRUCT: MODEL_MINISTRAL_3_14B_INSTRUCT,
  MINISTRAL_3_3B_INSTRUCT: MODEL_MINISTRAL_3_3B_INSTRUCT,
  MINISTRAL_3_8B_INSTRUCT: MODEL_MINISTRAL_3_8B_INSTRUCT,
  MISTRAL_DEVSTRAL_2_123B: MODEL_MISTRAL_DEVSTRAL_2_123B,
  MISTRAL_LARGE_3_675B_INSTRUCT: MODEL_MISTRAL_LARGE_3_675B_INSTRUCT,
  MISTRAL_MAGISTRAL_SMALL_2509: MODEL_MISTRAL_MAGISTRAL_SMALL_2509,
  MISTRAL_MEDIUM_2505: MODEL_MISTRAL_MEDIUM_2505,
  MISTRAL_MINISTRAL_3_14B_INSTRUCT: MODEL_MISTRAL_MINISTRAL_3_14B_INSTRUCT,
  MISTRAL_MINISTRAL_3_3B_INSTRUCT: MODEL_MISTRAL_MINISTRAL_3_3B_INSTRUCT,
  MISTRAL_MINISTRAL_3_8B_INSTRUCT: MODEL_MISTRAL_MINISTRAL_3_8B_INSTRUCT,
  MISTRAL_MISTRAL_LARGE_3_675B_INSTRUCT: MODEL_MISTRAL_MISTRAL_LARGE_3_675B_INSTRUCT,
  MISTRAL_MISTRAL_MEDIUM_2505: MODEL_MISTRAL_MISTRAL_MEDIUM_2505,
  MISTRAL_MISTRAL_NEMO_INSTRUCT_2407: MODEL_MISTRAL_MISTRAL_NEMO_INSTRUCT_2407,
  MISTRAL_MISTRAL_SMALL_24B_INSTRUCT_2501: MODEL_MISTRAL_MISTRAL_SMALL_24B_INSTRUCT_2501,
  MISTRAL_MISTRAL_SMALL_2503: MODEL_MISTRAL_MISTRAL_SMALL_2503,
  MISTRAL_MISTRAL_SMALL_3_2_24B_INSTRUCT_2506: MODEL_MISTRAL_MISTRAL_SMALL_3_2_24B_INSTRUCT_2506,
  MISTRAL_PIXTRAL_LARGE_2502: MODEL_MISTRAL_PIXTRAL_LARGE_2502,
  MISTRAL_SMALL_2503: MODEL_MISTRAL_SMALL_2503,
  MOONSHOT_KIMI_K2_5: MODEL_MOONSHOT_KIMI_K2_5,
  MOONSHOT_KIMI_K2_6: MODEL_MOONSHOT_KIMI_K2_6,
  MOONSHOT_KIMI_K2_7_CODE: MODEL_MOONSHOT_KIMI_K2_7_CODE,
  MOONSHOT_KIMI_K2_THINKING: MODEL_MOONSHOT_KIMI_K2_THINKING,
  MOONSHOT_KIMI_K3: MODEL_MOONSHOT_KIMI_K3,
  MOONSHOT_KIMI_K3_1_PRO: MODEL_MOONSHOT_KIMI_K3_1_PRO,
  NEMOTRON_NANO_12B_V2: MODEL_NEMOTRON_NANO_12B_V2,
  NEMOTRON_NANO_3_30B: MODEL_NEMOTRON_NANO_3_30B,
  NEMOTRON_NANO_9B_V2: MODEL_NEMOTRON_NANO_9B_V2,
  NEMOTRON_SUPER_3_120B: MODEL_NEMOTRON_SUPER_3_120B,
  NOVA_2_LITE: MODEL_NOVA_2_LITE,
  NOVA_LITE: MODEL_NOVA_LITE,
  NVIDIA_NEMOTRON_3_5_LIGHTNING: MODEL_NVIDIA_NEMOTRON_3_5_LIGHTNING,
  NVIDIA_NEMOTRON_3_5_SUPER_VL: MODEL_NVIDIA_NEMOTRON_3_5_SUPER_VL,
  NVIDIA_NEMOTRON_3_SUPER_120B_A12B: MODEL_NVIDIA_NEMOTRON_3_SUPER_120B_A12B,
  NVIDIA_NEMOTRON_3_ULTRA_550B_A55B: MODEL_NVIDIA_NEMOTRON_3_ULTRA_550B_A55B,
  NVIDIA_NEMOTRON_CONTENT_SAFETY_3_5: MODEL_NVIDIA_NEMOTRON_CONTENT_SAFETY_3_5,
  NVIDIA_NEMOTRON_NANO_12B_V2: MODEL_NVIDIA_NEMOTRON_NANO_12B_V2,
  NVIDIA_NEMOTRON_NANO_3_30B: MODEL_NVIDIA_NEMOTRON_NANO_3_30B,
  NVIDIA_NEMOTRON_NANO_9B_V2: MODEL_NVIDIA_NEMOTRON_NANO_9B_V2,
  NVIDIA_NEMOTRON_SUPER_3_120B: MODEL_NVIDIA_NEMOTRON_SUPER_3_120B,
  O1: MODEL_O1,
  O1_2024_12_17: MODEL_O1_2024_12_17,
  O1_PRO: MODEL_O1_PRO,
  O1_PRO_2025_03_19: MODEL_O1_PRO_2025_03_19,
  O3: MODEL_O3,
  O3_2025_04_16: MODEL_O3_2025_04_16,
  O3_MINI: MODEL_O3_MINI,
  O3_MINI_2025_01_31: MODEL_O3_MINI_2025_01_31,
  O4_MINI: MODEL_O4_MINI,
  O4_MINI_2025_04_16: MODEL_O4_MINI_2025_04_16,
  OPENAI_GPT_4O: MODEL_OPENAI_GPT_4O,
  OPENAI_GPT_4O_MINI: MODEL_OPENAI_GPT_4O_MINI,
  OPENAI_GPT_4O_MINI_TRANSCRIBE: MODEL_OPENAI_GPT_4O_MINI_TRANSCRIBE,
  OPENAI_GPT_4O_MINI_TTS: MODEL_OPENAI_GPT_4O_MINI_TTS,
  OPENAI_GPT_4O_TRANSCRIBE: MODEL_OPENAI_GPT_4O_TRANSCRIBE,
  OPENAI_GPT_4O_TRANSCRIBE_DIARIZE: MODEL_OPENAI_GPT_4O_TRANSCRIBE_DIARIZE,
  OPENAI_GPT_4_1: MODEL_OPENAI_GPT_4_1,
  OPENAI_GPT_4_1_MINI: MODEL_OPENAI_GPT_4_1_MINI,
  OPENAI_GPT_5: MODEL_OPENAI_GPT_5,
  OPENAI_GPT_5_1: MODEL_OPENAI_GPT_5_1,
  OPENAI_GPT_5_2: MODEL_OPENAI_GPT_5_2,
  OPENAI_GPT_5_2_PRO: MODEL_OPENAI_GPT_5_2_PRO,
  OPENAI_GPT_5_3_CODEX: MODEL_OPENAI_GPT_5_3_CODEX,
  OPENAI_GPT_5_4: MODEL_OPENAI_GPT_5_4,
  OPENAI_GPT_5_4_MINI: MODEL_OPENAI_GPT_5_4_MINI,
  OPENAI_GPT_5_4_NANO: MODEL_OPENAI_GPT_5_4_NANO,
  OPENAI_GPT_5_4_PRO: MODEL_OPENAI_GPT_5_4_PRO,
  OPENAI_GPT_5_5: MODEL_OPENAI_GPT_5_5,
  OPENAI_GPT_5_5_PRO: MODEL_OPENAI_GPT_5_5_PRO,
  OPENAI_GPT_5_6_LUNA: MODEL_OPENAI_GPT_5_6_LUNA,
  OPENAI_GPT_5_6_SOL: MODEL_OPENAI_GPT_5_6_SOL,
  OPENAI_GPT_5_6_TERRA: MODEL_OPENAI_GPT_5_6_TERRA,
  OPENAI_GPT_5_MINI: MODEL_OPENAI_GPT_5_MINI,
  OPENAI_GPT_5_NANO: MODEL_OPENAI_GPT_5_NANO,
  OPENAI_GPT_5_PRO: MODEL_OPENAI_GPT_5_PRO,
  OPENAI_GPT_5_SEARCH_API: MODEL_OPENAI_GPT_5_SEARCH_API,
  OPENAI_GPT_6_1_SOL: MODEL_OPENAI_GPT_6_1_SOL,
  OPENAI_GPT_6_1_TERRA: MODEL_OPENAI_GPT_6_1_TERRA,
  OPENAI_GPT_6_2_ASTRA: MODEL_OPENAI_GPT_6_2_ASTRA,
  OPENAI_GPT_6_2_SOL: MODEL_OPENAI_GPT_6_2_SOL,
  OPENAI_GPT_6_ASTRA: MODEL_OPENAI_GPT_6_ASTRA,
  OPENAI_GPT_6_LUNA: MODEL_OPENAI_GPT_6_LUNA,
  OPENAI_GPT_6_SOL: MODEL_OPENAI_GPT_6_SOL,
  OPENAI_GPT_IMAGE_1_5: MODEL_OPENAI_GPT_IMAGE_1_5,
  OPENAI_GPT_IMAGE_1_MINI: MODEL_OPENAI_GPT_IMAGE_1_MINI,
  OPENAI_GPT_IMAGE_2: MODEL_OPENAI_GPT_IMAGE_2,
  OPENAI_GPT_IMAGE_2_5_FLARE: MODEL_OPENAI_GPT_IMAGE_2_5_FLARE,
  OPENAI_GPT_IMAGE_2_5_SUNBURST: MODEL_OPENAI_GPT_IMAGE_2_5_SUNBURST,
  OPENAI_GPT_OSS_120B: MODEL_OPENAI_GPT_OSS_120B,
  OPENAI_GPT_OSS_120B_ULTRA: MODEL_OPENAI_GPT_OSS_120B_ULTRA,
  OPENAI_GPT_OSS_20B: MODEL_OPENAI_GPT_OSS_20B,
  OPENAI_GPT_OSS_SAFEGUARD_120B: MODEL_OPENAI_GPT_OSS_SAFEGUARD_120B,
  OPENAI_GPT_OSS_SAFEGUARD_20B: MODEL_OPENAI_GPT_OSS_SAFEGUARD_20B,
  OPENAI_O3: MODEL_OPENAI_O3,
  OPENAI_TEXT_EMBEDDING_3_LARGE: MODEL_OPENAI_TEXT_EMBEDDING_3_LARGE,
  OPENAI_TEXT_EMBEDDING_3_SMALL: MODEL_OPENAI_TEXT_EMBEDDING_3_SMALL,
  OPENAI_TEXT_EMBEDDING_ADA_002: MODEL_OPENAI_TEXT_EMBEDDING_ADA_002,
  OPENAI_TTS_1: MODEL_OPENAI_TTS_1,
  OPENAI_TTS_1_HD: MODEL_OPENAI_TTS_1_HD,
  OPENAI_WHISPER_1: MODEL_OPENAI_WHISPER_1,
  PALMYRA_VISION_7B: MODEL_PALMYRA_VISION_7B,
  PHI_4: MODEL_PHI_4,
  PHI_4_MINI_INSTRUCT: MODEL_PHI_4_MINI_INSTRUCT,
  PHI_4_MINI_REASONING: MODEL_PHI_4_MINI_REASONING,
  PHI_4_MULTIMODAL_INSTRUCT: MODEL_PHI_4_MULTIMODAL_INSTRUCT,
  PHI_4_REASONING: MODEL_PHI_4_REASONING,
  PIXTRAL_LARGE_2502: MODEL_PIXTRAL_LARGE_2502,
  QWEN2_7B_INSTRUCT: MODEL_QWEN2_7B_INSTRUCT,
  QWEN3_235B_A22B_2507: MODEL_QWEN3_235B_A22B_2507,
  QWEN3_235B_A22B_INSTRUCT_2507_MAAS: MODEL_QWEN3_235B_A22B_INSTRUCT_2507_MAAS,
  QWEN3_32B: MODEL_QWEN3_32B,
  QWEN3_5_122B_A10B: MODEL_QWEN3_5_122B_A10B,
  QWEN3_5_27B: MODEL_QWEN3_5_27B,
  QWEN3_5_35B_A3B: MODEL_QWEN3_5_35B_A3B,
  QWEN3_5_397B_A17B: MODEL_QWEN3_5_397B_A17B,
  QWEN3_5_FLASH: MODEL_QWEN3_5_FLASH,
  QWEN3_5_FLASH_2026_02_23: MODEL_QWEN3_5_FLASH_2026_02_23,
  QWEN3_5_LIVETRANSLATE_FLASH_REALTIME: MODEL_QWEN3_5_LIVETRANSLATE_FLASH_REALTIME,
  QWEN3_5_LIVETRANSLATE_FLASH_REALTIME_2026_05_19: MODEL_QWEN3_5_LIVETRANSLATE_FLASH_REALTIME_2026_05_19,
  QWEN3_5_OMNI_FLASH: MODEL_QWEN3_5_OMNI_FLASH,
  QWEN3_5_OMNI_FLASH_2026_03_15: MODEL_QWEN3_5_OMNI_FLASH_2026_03_15,
  QWEN3_5_OMNI_FLASH_REALTIME: MODEL_QWEN3_5_OMNI_FLASH_REALTIME,
  QWEN3_5_OMNI_FLASH_REALTIME_2026_03_15: MODEL_QWEN3_5_OMNI_FLASH_REALTIME_2026_03_15,
  QWEN3_5_OMNI_PLUS: MODEL_QWEN3_5_OMNI_PLUS,
  QWEN3_5_OMNI_PLUS_2026_03_15: MODEL_QWEN3_5_OMNI_PLUS_2026_03_15,
  QWEN3_5_OMNI_PLUS_REALTIME: MODEL_QWEN3_5_OMNI_PLUS_REALTIME,
  QWEN3_5_OMNI_PLUS_REALTIME_2026_03_15: MODEL_QWEN3_5_OMNI_PLUS_REALTIME_2026_03_15,
  QWEN3_5_PLUS: MODEL_QWEN3_5_PLUS,
  QWEN3_5_PLUS_2026_02_15: MODEL_QWEN3_5_PLUS_2026_02_15,
  QWEN3_5_PLUS_2026_04_20: MODEL_QWEN3_5_PLUS_2026_04_20,
  QWEN3_6_27B: MODEL_QWEN3_6_27B,
  QWEN3_6_35B_A3B: MODEL_QWEN3_6_35B_A3B,
  QWEN3_6_FLASH: MODEL_QWEN3_6_FLASH,
  QWEN3_6_FLASH_2026_04_16: MODEL_QWEN3_6_FLASH_2026_04_16,
  QWEN3_6_PLUS: MODEL_QWEN3_6_PLUS,
  QWEN3_6_PLUS_2026_04_02: MODEL_QWEN3_6_PLUS_2026_04_02,
  QWEN3_7_FLASH: MODEL_QWEN3_7_FLASH,
  QWEN3_7_FLASH_2026_07_15: MODEL_QWEN3_7_FLASH_2026_07_15,
  QWEN3_7_MAX: MODEL_QWEN3_7_MAX,
  QWEN3_7_MAX_2026_05_17: MODEL_QWEN3_7_MAX_2026_05_17,
  QWEN3_7_MAX_2026_05_20: MODEL_QWEN3_7_MAX_2026_05_20,
  QWEN3_7_MAX_2026_06_08: MODEL_QWEN3_7_MAX_2026_06_08,
  QWEN3_7_MAX_PREVIEW: MODEL_QWEN3_7_MAX_PREVIEW,
  QWEN3_7_PLUS: MODEL_QWEN3_7_PLUS,
  QWEN3_7_PLUS_2026_05_26: MODEL_QWEN3_7_PLUS_2026_05_26,
  QWEN3_8_27B: MODEL_QWEN3_8_27B,
  QWEN3_8_2_4T_A95B: MODEL_QWEN3_8_2_4T_A95B,
  QWEN3_8_FLASH: MODEL_QWEN3_8_FLASH,
  QWEN3_8_LIVETRANSLATE_FLASH_REALTIME: MODEL_QWEN3_8_LIVETRANSLATE_FLASH_REALTIME,
  QWEN3_8_MAX: MODEL_QWEN3_8_MAX,
  QWEN3_8_MAX_0902: MODEL_QWEN3_8_MAX_0902,
  QWEN3_8_OMNI_FLASH: MODEL_QWEN3_8_OMNI_FLASH,
  QWEN3_CODER_30B_A3B: MODEL_QWEN3_CODER_30B_A3B,
  QWEN3_CODER_480B_A35B: MODEL_QWEN3_CODER_480B_A35B,
  QWEN3_CODER_480B_A35B_INSTRUCT_MAAS: MODEL_QWEN3_CODER_480B_A35B_INSTRUCT_MAAS,
  QWEN3_CODER_FLASH: MODEL_QWEN3_CODER_FLASH,
  QWEN3_LIVETRANSLATE_FLASH: MODEL_QWEN3_LIVETRANSLATE_FLASH,
  QWEN3_LIVETRANSLATE_FLASH_2025_12_01: MODEL_QWEN3_LIVETRANSLATE_FLASH_2025_12_01,
  QWEN3_NEXT_80B_A3B: MODEL_QWEN3_NEXT_80B_A3B,
  QWEN3_NEXT_80B_A3B_INSTRUCT_MAAS: MODEL_QWEN3_NEXT_80B_A3B_INSTRUCT_MAAS,
  QWEN3_NEXT_80B_A3B_THINKING_MAAS: MODEL_QWEN3_NEXT_80B_A3B_THINKING_MAAS,
  QWEN3_OMNI_FLASH: MODEL_QWEN3_OMNI_FLASH,
  QWEN3_OMNI_FLASH_REALTIME_2025_09_15: MODEL_QWEN3_OMNI_FLASH_REALTIME_2025_09_15,
  QWEN3_S2S_FLASH_REALTIME: MODEL_QWEN3_S2S_FLASH_REALTIME,
  QWEN3_VL_235B_A22B: MODEL_QWEN3_VL_235B_A22B,
  QWEN3_VL_PLUS: MODEL_QWEN3_VL_PLUS,
  QWEN_FLASH: MODEL_QWEN_FLASH,
  QWEN_FLASH_CHARACTER: MODEL_QWEN_FLASH_CHARACTER,
  QWEN_MAX: MODEL_QWEN_MAX,
  QWEN_MT_FLASH: MODEL_QWEN_MT_FLASH,
  QWEN_MT_LITE: MODEL_QWEN_MT_LITE,
  QWEN_MT_PLUS: MODEL_QWEN_MT_PLUS,
  QWEN_PLUS: MODEL_QWEN_PLUS,
  QWEN_PLUS_2025_01_25: MODEL_QWEN_PLUS_2025_01_25,
  QWEN_PLUS_2025_04_28: MODEL_QWEN_PLUS_2025_04_28,
  QWEN_PLUS_2025_07_14: MODEL_QWEN_PLUS_2025_07_14,
  QWEN_PLUS_2025_12_01: MODEL_QWEN_PLUS_2025_12_01,
  QWEN_PLUS_CHARACTER: MODEL_QWEN_PLUS_CHARACTER,
  QWEN_PLUS_LATEST: MODEL_QWEN_PLUS_LATEST,
  QWEN_TURBO: MODEL_QWEN_TURBO,
  QWEN_VL_OCR_2025_11_20: MODEL_QWEN_VL_OCR_2025_11_20,
  QWQ_PLUS_2025_03_05: MODEL_QWQ_PLUS_2025_03_05,
  R1: MODEL_R1,
  SORA_2: MODEL_SORA_2,
  SORA_2_PRO: MODEL_SORA_2_PRO,
  TEXT_EMBEDDING_3_LARGE: MODEL_TEXT_EMBEDDING_3_LARGE,
  TEXT_EMBEDDING_3_SMALL: MODEL_TEXT_EMBEDDING_3_SMALL,
  TEXT_EMBEDDING_ADA_002: MODEL_TEXT_EMBEDDING_ADA_002,
  TTS_1: MODEL_TTS_1,
  TTS_1_1106: MODEL_TTS_1_1106,
  TTS_1_HD: MODEL_TTS_1_HD,
  TTS_1_HD_1106: MODEL_TTS_1_HD_1106,
  TYPESAFE_JEV: MODEL_TYPESAFE_JEV,
  TYPESAFE_JEV_SYSTEM_ONE: MODEL_TYPESAFE_JEV_SYSTEM_ONE,
  V3: MODEL_V3,
  V3_2: MODEL_V3_2,
  VOXTRAL_MINI_3B_2507: MODEL_VOXTRAL_MINI_3B_2507,
  VOXTRAL_SMALL_24B_2507: MODEL_VOXTRAL_SMALL_24B_2507,
  WHISPER_1: MODEL_WHISPER_1,
  XAI_GROK_4_1_FAST_NON_REASONING: MODEL_XAI_GROK_4_1_FAST_NON_REASONING,
  XAI_GROK_4_1_FAST_REASONING: MODEL_XAI_GROK_4_1_FAST_REASONING,
  XIAOMI_MIMO_V2_6_FLASH: MODEL_XIAOMI_MIMO_V2_6_FLASH,
  XIAOMI_MIMO_V2_6_PRO: MODEL_XIAOMI_MIMO_V2_6_PRO,
  ZAI_GLM_4_6: MODEL_ZAI_GLM_4_6,
  ZAI_GLM_4_7: MODEL_ZAI_GLM_4_7,
  ZAI_GLM_4_7_FLASH: MODEL_ZAI_GLM_4_7_FLASH,
  ZAI_GLM_5: MODEL_ZAI_GLM_5,
  ZAI_GLM_5_1: MODEL_ZAI_GLM_5_1,
  ZAI_GLM_5_2: MODEL_ZAI_GLM_5_2,
  ZAI_GLM_5_2_FAST_PREVIEW: MODEL_ZAI_GLM_5_2_FAST_PREVIEW,
  ZAI_GLM_5_3: MODEL_ZAI_GLM_5_3,
  ZAI_GLM_5_3_FLASH: MODEL_ZAI_GLM_5_3_FLASH,
  ZAI_GLM_5_3_PRIME: MODEL_ZAI_GLM_5_3_PRIME,
  ZHIPU_GLM_5_3: MODEL_ZHIPU_GLM_5_3,
} as const;

export type WellKnownModel = (typeof MODELS)[keyof typeof MODELS];
// END GENERATED: model-catalog-snapshot

/**
 * The slice of the inherited OpenAI client this helper needs: its own request
 * pipeline. Going through it is what keeps the caller's `fetch` override,
 * `timeout`, `maxRetries`, `fetchOptions`, `defaultHeaders` and `defaultQuery`
 * applied to model discovery, and is why no global `fetch` is required.
 *
 * It is a structural type rather than an import of the vendor client so this
 * module stays testable with a hand-written double, and so a vendor-side type
 * change is a compile error at one seam instead of a rewrite here.
 */
export interface RawRequester {
  get(
    path: string,
    opts?: unknown
  ): { asResponse(): Promise<{ json(): Promise<unknown>; headers?: Headers }> };
}

/** Whether a value is a plain, non-null object we can read fields off. */
function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

/**
 * Percent-encode each component of a model id while preserving `/`.
 *
 * The gateway intentionally exposes this as a wildcard route because provider
 * model ids commonly carry `/` (`meta/llama-3.1-70b`). Its WAF rejects an
 * encoded slash, so encoding the whole id makes valid models unreachable.
 * Encoding each component protects spaces, query markers and fragments without
 * changing the gateway's model-id semantics.
 */
function hasForbiddenModelChars(value: string, rejectSlash: boolean): boolean {
  for (let i = 0; i < value.length; i++) {
    const code = value.charCodeAt(i);
    if (code <= 0x1f || code === 0x7f) return true;
    const ch = value[i];
    if (ch === '\\' || ch === '?' || ch === '#') return true;
    if (rejectSlash && ch === '/') return true;
  }
  return false;
}

function decodePercentOnce(value: string): string {
  return value.replace(/%([0-9A-Fa-f]{2})/g, (_, hex: string) =>
    String.fromCharCode(parseInt(hex, 16))
  );
}

function encodeModelId(modelId: string): string {
  if (typeof modelId !== 'string' || modelId.trim() === '') {
    throw new TypeError('modelId must be a non-empty string.');
  }
  if (hasForbiddenModelChars(modelId, false)) {
    throw new TypeError(
      'modelId contains forbidden characters (\\, ?, #, or ASCII control characters).'
    );
  }
  const segments = modelId.split('/');
  const encoded: string[] = [];
  for (const segment of segments) {
    if (segment.trim() === '' || segment === '.' || segment === '..') {
      throw new TypeError('modelId contains invalid or dot-path segments.');
    }
    const decoded = decodePercentOnce(segment);
    if (
      decoded.trim() === '' ||
      decoded === '.' ||
      decoded === '..' ||
      hasForbiddenModelChars(decoded, true)
    ) {
      throw new TypeError('modelId contains invalid or traversal percent-encoded segments.');
    }
    encoded.push(encodeURIComponent(segment));
  }
  return encoded.join('/');
}

async function fetchCapabilities(client: RawRequester): Promise<NRouterCapabilities> {
  const req = (path: string) => client.get(path).asResponse();
  let response;
  try {
    response = await req('/../capabilities');
  } catch {
    response = await req('/capabilities');
  }
  const body: unknown = await response.json();
  if (!isRecord(body)) {
    return { gateway: 'nrouter', providers: [], models: [], endpoints: [] };
  }
  return {
    gateway: typeof body.gateway === 'string' ? body.gateway : 'nrouter',
    providers: Array.isArray(body.providers) ? (body.providers as string[]) : [],
    models: Array.isArray(body.models) ? (body.models as string[]) : [],
    endpoints: Array.isArray(body.endpoints) ? (body.endpoints as string[]) : [],
    ...(Array.isArray(body.mcp_servers) ? { mcp_servers: body.mcp_servers as string[] } : {}),
    ...body,
  };
}

/**
 * Model discovery against `/models` and `/models/{id}`.
 *
 * Constructed with the nRouter client itself; see `RawRequester` for why the
 * client's pipeline — not a bare `fetch` — is the transport.
 */
export class NRouterModels {
  constructor(private readonly client: RawRequester) {}

  /**
   * List every model this key can reach, from nRouter's raw JSON response.
   *
   * The OpenAI JS SDK receives the right raw body from nRouter, but its page
   * parser exposes an EMPTY `data` array. Reading the raw response is the fix,
   * and it keeps model discovery reliable without leaving the client's
   * configured transport. A future "simplify this to `client.models.list()`"
   * is therefore the regression, not the cleanup: it compiles, it returns a
   * well-formed empty list, and every caller concludes the account has no
   * models.
   *
   * Errors are NOT handled here on purpose: a non-2xx raises the vendor
   * client's own typed error (`APIError` and its subclasses) inside `get()`,
   * before this method ever sees a body. The defensiveness below is about a
   * SUCCESSFUL response whose shape is unexpected — a proxy returning HTML, a
   * gateway version that renames the envelope — where returning an empty list
   * lets a caller degrade rather than crash on a discovery call that is
   * usually decorative.
   */
  async list(): Promise<NRouterModelList> {
    const response = await this.client.get('/models').asResponse();
    const body: unknown = await response.json();

    if (!isRecord(body) || !Array.isArray(body.data)) {
      return { data: [] };
    }

    // Spread first so `object` and any future envelope fields survive, then
    // pin `data` to the array we just proved is one.
    return { ...body, data: body.data as NRouterModel[] };
  }

  /**
   * Just the model ids, in the order the gateway returned them.
   *
   * Entries without a usable string `id` are dropped rather than surfaced as
   * `undefined`, because every consumer of this list feeds it straight into a
   * `model:` field where an `undefined` becomes the string "undefined" and a
   * baffling upstream error.
   */
  async ids(): Promise<string[]> {
    const { data } = await this.list();
    return data
      .map((model) => model.id)
      .filter((id): id is string => typeof id === 'string' && id.length > 0);
  }

  /**
   * Fetch one model's descriptor from `/models/{id}`.
   *
   * The gateway serves this route (confirmed: without a key it answers 401,
   * not 404). As with `list()`, a non-2xx — including the 404 for an unknown
   * model — raises the vendor client's typed error before we see a body, so a
   * caller who wants a boolean should use `has()` rather than try/catch here,
   * which would swallow auth and network failures as "not found".
   */
  async get(modelId: string): Promise<NRouterModel> {
    if (typeof modelId !== 'string' || modelId.trim() === '') {
      // Guarded rather than passed through: an empty id builds `/models/`,
      // which is the LIST endpoint, so the caller would get a 200 carrying an
      // envelope instead of an error telling them the id was missing.
      throw new TypeError('modelId must be a non-empty string.');
    }

    const response = await this.client
      .get(`/models/${encodeModelId(modelId)}`)
      .asResponse();
    const body: unknown = await response.json();

    if (!isRecord(body) || typeof body.id !== 'string') {
      throw new Error(
        `Unexpected /models response for '${modelId}': no string 'id' field.`
      );
    }

    return body as NRouterModel;
  }

  /**
   * Whether `modelId` appears in this key's model list.
   *
   * The comparison is EXACT and case-sensitive, deliberately. Model aliases
   * are case-sensitive on the wire, so a case-insensitive match would answer
   * `true` for `Claude-Sonnet-4-5` and then fail at call time — turning a
   * cheap, correct pre-flight check into a false reassurance.
   *
   * Implemented over `ids()` rather than over `get()` so a 401, a timeout or a
   * transport failure propagates as itself instead of being reported as "the
   * model does not exist".
   */
  async has(modelId: string): Promise<boolean> {
    const ids = await this.ids();
    return ids.includes(modelId);
  }

  /**
   * Fetch the gateway's self-described capabilities from `/capabilities`.
   *
   * The gateway mounts `/capabilities` at root, which resolves via `/../capabilities`
   * when baseURL has a `/v1` suffix (e.g. https://api.nrouter.ai/v1), or directly via
   * `/capabilities`.
   */
  capabilities(): Promise<NRouterCapabilities> {
    return fetchCapabilities(this.client);
  }

  /**
   * Return the list of distinct provider names the gateway currently serves.
   */
  async providers(): Promise<string[]> {
    const caps = await this.capabilities();
    return caps.providers ?? [];
  }
}
