import type { ChatRunner } from './chat';
import { configurationError } from './errors';
import { jsonRequest } from './json';
import { buildFeatureBody } from './options';
import type { NRouterFeatureOptions, NRouterHost, NRouterResponse } from './types';

export type DecisionPart =
  | string
  | { readonly type: 'text'; readonly text: string }
  | { readonly type: 'image_url'; readonly image_url: { readonly url: string } }
  | {
      readonly type: 'inline_data';
      readonly inline_data: { readonly mime_type: string; readonly data: string };
    };

export type DecisionInput =
  | string
  | Record<string, unknown>
  | ReadonlyArray<DecisionPart>;

export interface NoulQuestion {
  readonly type: 'noul';
  readonly instructions: string;
  readonly criteria?: Readonly<Record<string, string>> | null;
}

export interface ChoiceQuestion {
  readonly type: 'choice';
  readonly instructions: string;
  readonly criteria: Readonly<Record<string, string | null>>;
}

export interface RubricQuestion {
  readonly type: 'rubric' | 'score';
  readonly instructions: string;
  readonly criteria: ReadonlyArray<string>;
}

export type DecisionQuestion = NoulQuestion | ChoiceQuestion | RubricQuestion;

export type DecisionCallOptions = Pick<NRouterFeatureOptions, 'host' | 'guardrails'>;

interface DecisionParamsBase {
  readonly model: string;
  readonly questions: Readonly<Record<string, DecisionQuestion>>;
  readonly user?: string;
  readonly metadata?: Readonly<Record<string, unknown>>;
  readonly nrouter_host?: NRouterHost;
  readonly nrouter_guardrails?: ReadonlyArray<string>;
  readonly extra?: Readonly<Record<string, unknown>>;
}

export type DecisionParams =
  | (DecisionParamsBase & {
      readonly input: DecisionInput;
      readonly state?: never;
    })
  | (DecisionParamsBase & {
      readonly state: DecisionInput;
      readonly input?: never;
    });

export interface NoulAnswer {
  readonly type: 'noul';
  readonly probability: number;
  readonly confidence: number;
}

export interface ChoiceAnswer {
  readonly type: 'choice';
  readonly choice: string;
  readonly probabilities: Readonly<Record<string, number>>;
  readonly confidence: number;
}

export interface RubricAnswer {
  readonly type: 'rubric';
  readonly score: number;
  readonly probabilities: Readonly<Record<string, number>>;
  readonly confidence: number;
}

export type DecisionAnswer = NoulAnswer | ChoiceAnswer | RubricAnswer;

export interface DecisionUsage {
  readonly input_tokens: number;
  readonly output_tokens: number;
  readonly total_tokens: number;
  readonly cached_input_tokens?: number;
}

export interface DecisionResponse {
  readonly id: string;
  readonly object: 'decision';
  readonly model: string;
  readonly answers: Readonly<Record<string, DecisionAnswer>>;
  readonly usage: DecisionUsage;
}

const MAX_QUESTIONS = 1000;
const MAX_QUESTION_KEY_LEN = 128;
const MIN_CRITERIA_ITEMS = 2;
const MAX_CRITERIA_ITEMS = 255;

function isPlainRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function validateDecisionInputValue(value: unknown, fieldName: 'input' | 'state'): void {
  if (typeof value === 'string') {
    if (value.trim().length === 0) {
      throw configurationError(`decisions.create() \`${fieldName}\` string must not be empty`);
    }
    return;
  }
  if (Array.isArray(value)) {
    if (value.length === 0) {
      throw configurationError(`decisions.create() \`${fieldName}\` array must not be empty`);
    }
    return;
  }
  if (isPlainRecord(value)) {
    if (Object.keys(value).length === 0) {
      throw configurationError(`decisions.create() \`${fieldName}\` object must not be empty`);
    }
    return;
  }
  throw configurationError(
    `decisions.create() \`${fieldName}\` must be a non-empty string, object, or array of parts`,
  );
}

function validateQuestion(key: string, q: unknown): void {
  if (key.length === 0 || key.length > MAX_QUESTION_KEY_LEN) {
    throw configurationError(
      `decision question key '${key}' must be 1..=${MAX_QUESTION_KEY_LEN} characters`,
    );
  }
  if (!isPlainRecord(q)) {
    throw configurationError(`decision question '${key}' must be an object`);
  }
  if (typeof q.instructions !== 'string' || q.instructions.trim().length === 0) {
    throw configurationError(
      `decision question '${key}' requires a non-empty \`instructions\` string`,
    );
  }
  const qType = q.type;
  if (qType === 'noul') {
    if (q.criteria !== undefined && q.criteria !== null) {
      if (!isPlainRecord(q.criteria) || Object.keys(q.criteria).length > 2) {
        throw configurationError(
          `decision question '${key}' (noul) criteria must be omitted, null, or a 2-key object`,
        );
      }
    }
    return;
  }
  if (qType === 'choice') {
    if (!isPlainRecord(q.criteria)) {
      throw configurationError(
        `decision question '${key}' (choice) requires a \`criteria\` object`,
      );
    }
    const count = Object.keys(q.criteria).length;
    if (count < MIN_CRITERIA_ITEMS || count > MAX_CRITERIA_ITEMS) {
      throw configurationError(
        `decision question '${key}' (choice) must define ${MIN_CRITERIA_ITEMS}..=${MAX_CRITERIA_ITEMS} criteria options (got ${count})`,
      );
    }
    return;
  }
  if (qType === 'rubric' || qType === 'score') {
    if (!Array.isArray(q.criteria)) {
      throw configurationError(
        `decision question '${key}' (${qType}) requires a \`criteria\` array of ordered levels`,
      );
    }
    if (q.criteria.length < MIN_CRITERIA_ITEMS || q.criteria.length > MAX_CRITERIA_ITEMS) {
      throw configurationError(
        `decision question '${key}' (${qType}) must define ${MIN_CRITERIA_ITEMS}..=${MAX_CRITERIA_ITEMS} criteria levels (got ${q.criteria.length})`,
      );
    }
    for (const level of q.criteria) {
      if (typeof level !== 'string' || level.trim().length === 0) {
        throw configurationError(
          `decision question '${key}' (${qType}) criteria entries must be non-empty strings`,
        );
      }
    }
    return;
  }
  throw configurationError(
    `decision question '${key}' has unsupported type '${String(qType)}'; expected 'noul', 'choice', or 'rubric'`,
  );
}

/** Validate a `/v1/decisions` request payload before any network call. */
export function validateDecisionParams(params: DecisionParams): void {
  if (!isPlainRecord(params)) {
    throw configurationError('decisions.create() requires a request object');
  }
  if ('stream' in params && (params as Record<string, unknown>).stream !== undefined) {
    throw configurationError(
      'POST /v1/decisions is strictly buffered and does not support `stream`',
    );
  }
  if (typeof params.model !== 'string' || params.model.trim().length === 0) {
    throw configurationError('decisions.create() requires a non-empty `model`');
  }
  const hasInput = params.input !== undefined;
  const hasState = params.state !== undefined;
  if (hasInput === hasState) {
    throw configurationError(
      'decisions.create() requires exactly one of `input` or `state` (mutually exclusive)',
    );
  }
  if (hasInput) {
    validateDecisionInputValue(params.input, 'input');
  } else {
    validateDecisionInputValue(params.state, 'state');
  }
  if (!isPlainRecord(params.questions)) {
    throw configurationError('decisions.create() requires a `questions` object');
  }
  const entries = Object.entries(params.questions);
  if (entries.length < 1 || entries.length > MAX_QUESTIONS) {
    throw configurationError(
      `decisions.create() \`questions\` must contain 1..=${MAX_QUESTIONS} entries (got ${entries.length})`,
    );
  }
  for (const [key, q] of entries) {
    validateQuestion(key, q);
  }
}

export function buildDecisionBody(
  params: DecisionParams,
  opts?: DecisionCallOptions,
): Record<string, unknown> {
  validateDecisionParams(params);
  const body: Record<string, unknown> = {
    ...(params.extra ?? {}),
    model: params.model,
    questions: params.questions,
  };
  if (params.input !== undefined) {
    body.input = params.input;
  } else if (params.state !== undefined) {
    body.state = params.state;
  }
  if (params.user !== undefined) body.user = params.user;
  if (params.metadata !== undefined) body.metadata = params.metadata;
  if (params.nrouter_host !== undefined) body.nrouter_host = params.nrouter_host;
  if (params.nrouter_guardrails !== undefined) {
    body.nrouter_guardrails = params.nrouter_guardrails;
  }
  return buildFeatureBody(body, opts);
}

/**
 * Typed client for `POST /v1/decisions` (System 1 closed-set decision models).
 */
export class NRouterDecisions {
  constructor(private readonly runner: ChatRunner) {}

  /** Evaluate closed-set `noul`, `choice`, and `rubric` questions against buffered input/state. */
  async create(
    params: DecisionParams,
    opts?: DecisionCallOptions,
  ): Promise<NRouterResponse<DecisionResponse>> {
    const res = await jsonRequest(this.runner, '/decisions', buildDecisionBody(params, opts));
    return res as unknown as NRouterResponse<DecisionResponse>;
  }
}
