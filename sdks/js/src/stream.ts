// Server-Sent Events streaming for the nRouter gateway, with the response
// metadata attached.
//
// This module deliberately does NOT own a transport. It takes a `StreamRunner`
// — anything that can turn (path, body) into a status, a header bag and a byte
// stream — so the whole SSE state machine is exercisable in a unit test with
// no socket, no `openai` client and no network. Every bug this file is written
// to prevent (a split UTF-8 character, an event straddling a chunk boundary, a
// silently truncated answer) is a bug that only reproduces under a *specific*
// byte-splitting, which is exactly what a fake runner can produce on demand
// and a live call cannot.

import type { NRouterCallOptions, ResponseMeta } from './types';
import { metaFromHeaders , type HeaderSource } from './meta';
import {
  createError,
  nRouterError,
  isSpecErrorCode,
  transportError,
  parseRetryAfter,
  isAbortLike,
  sanitizeCause,
  redactKeys,
  ABORT_NAMES,
} from './errors';
import { buildChatBody } from './options';
import { buildSamplingParams } from './sampling';
import {
  MESSAGES_PATH,
  refuseUnservableOnMessagesWire,
  toAnthropicMessagesRequest,
  usesMessagesWire,
} from './chat';

/**
 * The gateway's OpenAI-shaped streaming endpoint, relative to the base URL.
 *
 * The base URL already carries `/v1` (spec `base_url` =
 * `https://api.nrouter.ai/v1`), so joining is the runner's job and `/v1` must
 * NOT be repeated here — `/api/v1/*` and `/v1/v1/*` both 404 at the gateway.
 */
const CHAT_COMPLETIONS_PATH = '/chat/completions';

/**
 * The streamed-usage opt-in, sent on the OpenAI wire and only there.
 *
 * WHY IT IS SENT AT ALL. A streamed response carries no token counts unless the
 * provider is asked for a final usage chunk. The gateway injects this itself
 * for credit settlement, and the hosted playground still sends it anyway
 * (`nrouter-app/src/hooks/api/use-chat-completions.ts:188-191`) with the reason
 * written down: a client that DEPENDS on that injection shows `-` for every
 * token count the day a rebuilt payload drops the usage chunk — a
 * reconciliation gap on a money surface, from the caller's side of it. This SDK
 * sent it nowhere, so every streaming caller silently got no counts. It is
 * idempotent and OpenAI-canonical, so asking costs nothing.
 *
 * WHY IT MUST NOT REACH ANTHROPIC. That wire streams usage unconditionally on
 * `message_start` / `message_delta` and REJECTS the key outright:
 * "stream_options: Extra inputs are not permitted" is a live 400 the app
 * recorded. The translator drops it with the rest of OPENAI_ONLY_FIELDS; it is
 * never added on that branch in the first place.
 */
const STREAM_USAGE_OPT_IN = { include_usage: true } as const;

/**
 * How much of an error body is carried into a thrown message.
 *
 * Bounded because an upstream failure can answer with an HTML error page or a
 * multi-megabyte provider dump, and an exception message ends up in logs,
 * alerting and issue trackers.
 */
const MAX_ERROR_MESSAGE_CHARS = 500;

/**
 * SSE event separator: one blank line, in any of the three line endings the
 * spec permits. Matched as a whole so a `\r` sitting at the end of a network
 * chunk is left in the buffer rather than being mistaken for a terminator —
 * treating a trailing `\r` as a line end merges two events into one when the
 * next chunk opens with `\n`.
 */
const EVENT_SEPARATOR = /\r\n\r\n|\n\n|\r\r/;

/** Any of the three SSE line endings, for splitting a single event block. */
const LINE_SEPARATOR = /\r\n|\n|\r/;

/**
 * The transport seam.
 *
 * `open` performs the request and returns BEFORE the body is consumed — the
 * metadata headers must be readable while the stream is still in flight, which
 * is the whole reason this is not a `Promise<string>`.
 */
export interface StreamRunner {
  open(
    path: string,
    body: unknown,
    signal?: AbortSignal,
  ): Promise<{
    status: number;
    headers: HeaderSource;
    body: AsyncIterable<Uint8Array> | null;
    /** Read the whole body as text. Used only on a non-2xx, to classify it. */
    text?: () => Promise<string>;
  }>;
}

/** One parsed SSE frame. */
export interface StreamChunk {
  /**
   * The incremental text this frame carried, or `''`.
   *
   * Content-less frames (the opening role frame, the terminal `finish_reason`
   * frame, the usage frame) are yielded too, with an empty `delta`, because
   * `raw` is where the token counts and the finish reason live and dropping
   * those frames would hide a truncated answer. Filter on `chunk.delta` if all
   * you want is text.
   */
  delta: string;
  /**
   * The frame's decoded JSON, untouched — INCLUDING its native wire shape.
   *
   * On a Claude or Bedrock model these are Anthropic frames
   * (`content_block_delta`, `message_delta`), not OpenAI chunks, because this
   * SDK translates the REQUEST and reads the text out of either shape but does
   * not rewrite the frames. `delta` is therefore the portable field; read
   * `raw.choices[0]` only when you know you are on the OpenAI wire.
   */
  raw: Record<string, unknown>;
}

/**
 * Token counts as the gateway reported them, normalized across both wires.
 *
 * A field is `null` when the wire did not report it — NEVER `0`. Zero is a
 * measurement; absence is not, and rendering absence as zero claims a free
 * request, which no enabled model is (Rule #28).
 */
export interface StreamUsage {
  promptTokens: number | null;
  completionTokens: number | null;
  totalTokens: number | null;
}

/** One tool call, reassembled from the fragments either wire streams. */
export interface StreamToolCall {
  id: string | null;
  name: string | null;
  /** The raw JSON arguments string, concatenated in arrival order. */
  arguments: string;
}

export interface StreamResult {
  /**
   * Metadata from the response headers, read ONCE before the body was touched.
   *
   * On a stream the cost headers are legitimately absent, or present saying
   * `unpriced`. That is correct and permanent for this response, not a race to
   * re-read later: the gateway cannot know the settled cost when it writes the
   * status line, and it never revises a header it already sent. The spend row
   * carries the real figure and joins on `meta.requestId`. Reporting `0` here
   * would claim a free request, which no enabled model is (Rule #28).
   */
  meta: ResponseMeta;
  /**
   * The frames, in order.
   *
   * A response body can be read once, so this yields from ONE underlying
   * iterator: a second `for await` resumes where the first stopped rather than
   * replaying from the beginning.
   */
  chunks: AsyncIterable<StreamChunk>;
  /**
   * The full text, draining whatever is left of `chunks`.
   *
   * Chosen behaviour, because "already iterated" must neither hang nor
   * double-consume:
   *  - called first, it drains the whole stream and returns everything;
   *  - called after `chunks` ran to completion, it returns the accumulated
   *    text immediately (the exhausted iterator answers `done` at once);
   *  - called after you `break` out of `chunks` early, it returns only what
   *    was consumed — an early exit cancels the body, and this does not
   *    pretend otherwise;
   *  - if the stream failed, it re-throws that failure rather than handing
   *    back a partial answer that reads as complete.
   */
  text(): Promise<string>;
  /**
   * Token counts, normalized across the OpenAI and Anthropic frame shapes.
   *
   * `null` when the stream reported none. Drains whatever is left of `chunks`
   * first, exactly as `text()` does, because usage arrives in the LAST frames
   * — an accessor that answered before the stream finished would answer
   * `null` on every stream that was about to report a figure.
   */
  usage(): Promise<StreamUsage | null>;
  /**
   * The finish reason, read from whichever field the wire used: OpenAI's
   * `choices[0].finish_reason` and Anthropic's `stop_reason` are the same fact
   * under two names, so a caller need not know which wire answered.
   *
   * The VALUE is the wire's own string and is NOT translated — OpenAI says
   * `'stop'` / `'length'` / `'tool_calls'` where Anthropic says `'end_turn'` /
   * `'max_tokens'` / `'tool_use'`. Switch on the pair, not on one of them.
   * Mapping them onto a single vocabulary here would have to invent a value
   * for every reason only one wire has, and would silently re-label the day a
   * provider adds one — so the raw string is passed through and named as such.
   *
   * `null` when the stream never said — which, on a stream that ended cleanly,
   * is itself worth surfacing rather than guessing `'stop'`.
   */
  finishReason(): Promise<string | null>;
  /**
   * Tool calls, reassembled from the fragments either wire streams (OpenAI's
   * indexed `delta.tool_calls`, Anthropic's `content_block_start` +
   * `input_json_delta`). Empty when the answer called no tool.
   *
   * `arguments` is the raw JSON STRING, not a parsed object: a stream cut
   * short leaves it incomplete, and parsing it here would either throw on a
   * truncation the caller can see for themselves or silently hand back a
   * half-built object.
   */
  toolCalls(): Promise<StreamToolCall[]>;
}

/** Mutable state shared by the iterator and `text()`. */
interface StreamState {
  text: string;
  failure: nRouterError | Error | null;
  /**
   * Absent until a frame reports one. Kept separate from `text` because these
   * are what a caller reconciles a spend row against, and a client showing
   * `-` for tokens is a reconciliation gap.
   */
  promptTokens: number | null;
  completionTokens: number | null;
  totalTokens: number | null;
  finishReason: string | null;
  /** Keyed by the wire's own index, so out-of-order fragments still join. */
  toolCalls: Map<number, StreamToolCall>;
}

/**
 * Parse a block of SSE text into its events.
 *
 * Exported because it is the piece worth testing directly: every framing bug
 * this module can have is visible here, given the right input.
 *
 * `data:` lines accumulate — an event carrying several of them joins them with
 * a newline, per the SSE spec — and exactly one leading space after the colon
 * is stripped (only one; a second space is part of the payload). Comment lines
 * (`: keep-alive`) and `id:` / `retry:` are dropped: the gateway does not
 * support stream resumption, so an id we cannot act on is noise.
 */
export function parseSSE(raw: string): { event?: string; data: string }[] {
  const { events, rest } = splitEvents(raw);
  // A server may close without the final blank line. The trailing remainder is
  // a real event when it has content — dropping it loses the last token, or
  // the `[DONE]` that says the answer is complete.
  const blocks = rest.trim().length > 0 ? events.concat(rest) : events;

  const parsed: { event?: string; data: string }[] = [];
  for (const block of blocks) {
    const one = parseEventBlock(block);
    if (one !== null) parsed.push(one);
  }
  return parsed;
}

/**
 * Stream a chat completion.
 *
 * Throws before any streaming begins when the gateway refused the request, so
 * a caller never has to distinguish "the stream ended" from "there was never a
 * stream".
 */
export async function streamChat(
  runner: StreamRunner,
  opts: NRouterCallOptions,
  signal?: AbortSignal,
): Promise<StreamResult> {
  throwIfAborted(signal);

  const sampling = buildSamplingParams({
    advanced: opts.advancedSampling === true,
    model: opts.model,
    provider: opts.modelProvider,
    canonicalModel: opts.canonicalModel,
    temperature: opts.temperature,
    topP: opts.topP,
  });

  // `stream` is set here, not by the caller: this function's entire contract is
  // that the response is an event stream, and a body that says otherwise would
  // hand the SSE parser a single JSON document to mis-parse.
  const openaiBody: Record<string, unknown> = {
    ...buildChatBody(opts, sampling),
    stream: true,
  };

  // THE WIRE. Anthropic and Bedrock declare `chat_completions: None` in the
  // gateway, so a Claude id sent to the path below is a 404 UnknownModel, not
  // an answer — see ./chat for the measurement and the translator. Choosing the
  // path without translating the body is the failure that produced the app's
  // empty box, so the two happen together or not at all.
  const messagesWire = usesMessagesWire(opts.model, opts.modelProvider);
  let path: string;
  let requestBody: Record<string, unknown>;

  if (messagesWire) {
    // Refused BEFORE the socket opens — the one place it costs nothing.
    refuseUnservableOnMessagesWire(openaiBody);
    path = MESSAGES_PATH;
    requestBody = toAnthropicMessagesRequest(openaiBody).body;
  } else {
    path = CHAT_COMPLETIONS_PATH;
    requestBody = openaiBody;
    // Only when the caller did not set one. `extra` is this SDK's escape hatch
    // to a field it does not model, and stamping a default over a caller's
    // explicit value would make the hatch a lie.
    if (requestBody['stream_options'] === undefined) {
      requestBody['stream_options'] = { ...STREAM_USAGE_OPT_IN };
    }
  }

  const response = await runner.open(path, requestBody, signal);

  // Read the headers ONCE, here, before anything consumes the body. A runner
  // may back its header bag with a live response object, and metadata that is
  // only extracted on the success path leaves a failed request with no
  // request id — the one value a customer needs to open a support ticket.
  const meta = metaFromHeaders(response.headers);

  if (response.status < 200 || response.status >= 300) {
    const rawBody = response.text ? await response.text().catch(() => '') : '';
    // Retry-After too. The buffered and media paths both honour it; leaving it
    // out here made every streaming nRouterRateLimitError.retryAfter null, so a
    // caller could not respect the backoff the gateway actually asked for.
    const retryAfter = parseRetryAfter(headerValue(response.headers, 'retry-after'));
    throw errorFromBody(rawBody, response.status, meta, retryAfter);
  }

  const body = response.body;
  if (body === null) {
    // A 2xx with no body is not an empty answer — the request was accepted, so
    // it may well have been billed. Failing loudly beats returning "".
    throw createError('the gateway accepted the request but returned no response body', {
      status: response.status,
      meta,
    });
  }

  const state: StreamState = {
    text: '',
    failure: null,
    promptTokens: null,
    completionTokens: null,
    totalTokens: null,
    finishReason: null,
    toolCalls: new Map(),
  };
  const iterator = readFrames(body, state, response.status, meta, signal);

  /** Run the iterator to completion. Idempotent — an exhausted one says done. */
  const drain = async (): Promise<void> => {
    for (;;) {
      const next = await iterator.next();
      if (next.done === true) break;
    }
  };

  return {
    meta,
    // One iterator, handed out every time: the body is single-use.
    chunks: { [Symbol.asyncIterator]: () => iterator },
    async usage(): Promise<StreamUsage | null> {
      await drain();
      if (state.failure !== null) throw state.failure;
      if (
        state.promptTokens === null &&
        state.completionTokens === null &&
        state.totalTokens === null
      ) {
        // NOTHING was reported. `null`, never a zero-filled object — a zero
        // here reads as a free request (Rule #28).
        return null;
      }
      return {
        promptTokens: state.promptTokens,
        completionTokens: state.completionTokens,
        // Derived only when both halves are real figures; two nulls do not
        // add up to a zero.
        totalTokens:
          state.totalTokens ??
          (state.promptTokens !== null && state.completionTokens !== null
            ? state.promptTokens + state.completionTokens
            : null),
      };
    },
    async finishReason(): Promise<string | null> {
      await drain();
      if (state.failure !== null) throw state.failure;
      return state.finishReason;
    },
    async toolCalls(): Promise<StreamToolCall[]> {
      await drain();
      if (state.failure !== null) throw state.failure;
      // In index order, which is the order the model emitted them.
      return [...state.toolCalls.entries()]
        .sort((a, b) => a[0] - b[0])
        .map(([, call]) => ({ ...call }));
    },
    async text(): Promise<string> {
      await drain();
      // A failure recorded during iteration is re-thrown on every later read.
      // A truncated answer that looks complete is worse than an error.
      if (state.failure !== null) throw state.failure;
      return state.text;
    },
  };
}

/**
 * True for a cancellation, whichever runtime produced it.
 *
 * An abort is the caller getting what they asked for, not a transport failure:
 * retrying it re-sends a request the caller already abandoned, and on a billed
 * endpoint that is a second charge. Platforms disagree on the class
 * (`DOMException` in browsers and Node's `fetch`, a plain `Error` elsewhere)
 * but agree on `name`.
 */
export function isAbortError(err: unknown): boolean {
  // The SHARED name set, not a local `=== 'AbortError'`.
  //
  // `AbortSignal.timeout()` names its reason `TimeoutError` and the openai
  // client raises `APIUserAbortError`; errors.ts already treats both as
  // aborts, and this exported helper did not. So the same package answered
  // two different things about the same cancellation, and a caller using this
  // one to decide whether to retry a cancelled stream took the wrong branch.
  // One implementation per cross-cutting concern.
  return isAbortLike(err);
}

function isDefaultAbort(reason: unknown): boolean {
  if (reason === undefined || reason === null) return true;
  if (typeof reason === 'object' && reason !== null) {
    const name = (reason as { name?: unknown }).name;
    if (name !== 'AbortError' && name !== 'Error' && name !== undefined) return false;
  }
  const msg =
    typeof (reason as { message?: unknown }).message === 'string'
      ? (reason as { message: string }).message.trim()
      : typeof reason === 'string'
        ? reason.trim()
        : null;
  if (msg === null) return false;
  if (!msg) return true;
  return (
    /^(this\s+|the\s+)?operation was aborted\.?$/i.test(msg) ||
    /^(this\s+|the\s+)?user aborted a request\.?$/i.test(msg) ||
    /^(this\s+|the\s+)?signal (is|has been) aborted(\s+without reason)?\.?$/i.test(msg) ||
    /^fetch is aborted\.?$/i.test(msg)
  );
}

function defineHidden(target: unknown, key: string, value: unknown): void {
  if (typeof target !== 'object' || target === null) return;
  try {
    Object.defineProperty(target, key, {
      value,
      writable: true,
      enumerable: false,
      configurable: true,
    });
  } catch {
    // ignore if frozen
  }
}

function cloneNRouterError(err: nRouterError, cause: unknown): nRouterError {
  const cloned = Object.create(Object.getPrototypeOf(err));
  const descs = Object.getOwnPropertyDescriptors(err) as Record<string, PropertyDescriptor | undefined>;
  delete descs.cause;
  delete descs.message;
  delete descs.name;
  delete descs.stack;
  Object.defineProperties(cloned, descs as PropertyDescriptorMap);
  defineHidden(cloned, 'message', err.message);
  defineHidden(cloned, 'name', err.name);
  if (err.stack !== undefined) {
    defineHidden(cloned, 'stack', err.stack);
  }
  defineHidden(cloned, 'cause', cause);
  return cloned;
}

function isErrorLike(val: unknown): val is Error {
  if (val instanceof Error) return true;
  if (typeof val !== 'object' || val === null) return false;
  const tag = Object.prototype.toString.call(val);
  return tag === '[object Error]' || tag === '[object DOMException]';
}

const SENSITIVE_KEY_RE =
  /(auth|authorization|token|secret|password|passwd|cookie|credential|session|bearer|jwt|[-_]keys?\b|\bkeys?\b|[a-z0-9]Keys?\b)/i;
const MAX_STRUCTURED_DEPTH = 8;

function sanitizeReasonValue(val: unknown, depth = 0, seen = new Set<unknown>()): unknown {
  if (depth >= MAX_STRUCTURED_DEPTH) return undefined;
  if (typeof val === 'string') return redactKeys(val);
  if (typeof val === 'number' || typeof val === 'boolean' || val === null) return val;
  if (val instanceof Date) return val.toISOString();
  if (isErrorLike(val)) return sanitizeCause(val, depth + 1, seen);
  if (Array.isArray(val)) {
    if (seen.has(val)) return [];
    const nextSeen = new Set(seen);
    nextSeen.add(val);
    return val
      .map((item) => sanitizeReasonValue(item, depth + 1, nextSeen))
      .filter((item) => item !== undefined);
  }
  if (typeof val === 'object' && val !== null) {
    return sanitizeStructuredReason(val as Record<string, unknown>, depth, seen);
  }
  return undefined;
}

function sanitizeStructuredReason(
  obj: Record<string, unknown>,
  depth = 0,
  seen = new Set<unknown>(),
): Record<string, unknown> {
  if (depth >= MAX_STRUCTURED_DEPTH) return {};
  if (typeof obj !== 'object' || obj === null) return {};
  if (seen.has(obj)) return {};
  const nextSeen = new Set(seen);
  nextSeen.add(obj);

  const out: Record<string, unknown> = {};
  let entries: [string, unknown][] = [];
  try {
    entries = Object.entries(obj);
  } catch {
    return {};
  }

  for (const [k, v] of entries) {
    if (k === '__proto__' || k === 'constructor' || k === 'prototype') continue;
    if (k === 'request' || k === 'headers') continue;
    if (k !== 'requestId' && k !== 'request_id' && SENSITIVE_KEY_RE.test(k)) continue;

    const safeVal = sanitizeReasonValue(v, depth + 1, nextSeen);
    if (safeVal !== undefined) {
      out[k] = safeVal;
    }
  }
  return out;
}

function attachMeta(target: unknown, status?: number, meta?: ResponseMeta): void {
  if (typeof target !== 'object' || target === null) return;
  if (meta?.requestId && !(target as { requestId?: unknown }).requestId) {
    defineHidden(target, 'requestId', meta.requestId);
  }
  if (meta && !(target as { meta?: unknown }).meta) {
    defineHidden(target, 'meta', meta);
  }
  if (status !== undefined && ((target as { status?: unknown }).status === undefined || (target as { status?: unknown }).status === null)) {
    defineHidden(target, 'status', status);
  }
}

// ---------------------------------------------------------------------------
// The frame reader
// ---------------------------------------------------------------------------

async function* readFrames(
  body: AsyncIterable<Uint8Array>,
  state: StreamState,
  status: number,
  meta: ResponseMeta,
  signal?: AbortSignal,
): AsyncGenerator<StreamChunk, void, undefined> {
  // ONE decoder for the whole stream, always called with `{ stream: true }`.
  // A multi-byte character can be split across network chunks, and a decoder
  // constructed per chunk (or called without `stream`) emits U+FFFD for the
  // half it sees — the classic source of mojibake that only appears under
  // load, when chunks get small and arrive at arbitrary offsets.
  const decoder = new TextDecoder();
  let buffer = '';

  try {
    for await (const bytes of body) {
      // The signal aborts the transport, but a runner backed by a queue or a
      // buffered iterable can keep yielding after the abort landed. Checking
      // per chunk bounds how much of an abandoned response we keep decoding.
      throwIfAborted(signal);

      buffer +=
        typeof bytes === 'string'
          ? // Some runners (Node streams not in binary mode) hand back strings
            // already. Decoding one would throw; appending it is correct, at
            // the cost of trusting that runner's own decoding.
            (bytes as string)
          : decoder.decode(bytes, { stream: true });

      const split = splitEvents(buffer);
      buffer = split.rest;

      for (const block of split.events) {
        const frame = parseEventBlock(block);
        if (frame === null) continue;

        const outcome = interpret(frame, status, meta);
        if (outcome.kind === 'done') return;
        if (outcome.kind === 'error') throw outcome.error;
        if (outcome.kind === 'skip') continue;

        state.text += outcome.chunk.delta;
        absorbMetadata(state, outcome.chunk.raw);
        yield outcome.chunk;
      }
    }

    // Flush the decoder. A stream that ends mid-character is malformed, and
    // this is where that surfaces as a replacement char rather than as bytes
    // silently discarded.
    buffer += decoder.decode();

    // A server that closed without the final blank line still delivered its
    // last event.
    for (const frame of parseSSE(buffer)) {
      const outcome = interpret(frame, status, meta);
      if (outcome.kind === 'done') return;
      if (outcome.kind === 'error') throw outcome.error;
      if (outcome.kind === 'skip') continue;

      state.text += outcome.chunk.delta;
      yield outcome.chunk;
    }

    // If the stream ended without [DONE], check if the caller aborted.
    // Cancellation takes precedence over the truncation error so retry layers
    // do not mistake a caller abort for an unexpected stream drop.
    throwIfAborted(signal);

    // FELL OFF THE END WITHOUT `data: [DONE]`.
    //
    // Every `return` above is a sentinel we actually saw. Reaching here means
    // the connection closed mid-stream. The frames already yielded are real and
    // the request was BILLED, so the tokens are not the problem; reporting the
    // result as COMPLETE is. `text()` would hand back a truncated answer that
    // is indistinguishable from a short one.
    //
    // PGSDK-112: The stream was cut off after tokens were billed.
    // Classifying it as a retryable transport error causes generic retry
    // loops to pay for the same completion again. It is non-auto-retryable.
    throw new nRouterError(
      'the stream ended without its [DONE] sentinel; the answer is truncated and ' +
        'the request was billed. Retrying issues a NEW billed request.',
      { status, meta, code: 'stream_truncated' },
    );
  } catch (err) {
    // An nRouterError is re-thrown UNWRAPPED because it is already classified
    // and carries kind, status, requestId, and response meta for auditing and reconciliation.
    // If the signal was aborted, guarantee wasAborted(err.cause) is true so isRetryable() is false.
    if (err instanceof nRouterError) {
      if (signal?.aborted) {
        const abortMarker = new Error('the request was aborted');
        abortMarker.name = 'AbortError';

        const rawExistingCause = err.cause;
        const safeExistingCause =
          rawExistingCause !== undefined ? sanitizeCause(rawExistingCause) : undefined;
        const safeAbortCause =
          signal.reason !== undefined ? sanitizeReasonValue(signal.reason) : undefined;

        if (safeAbortCause !== undefined) {
          defineHidden(abortMarker, 'reason', safeAbortCause);
        }
        if (safeExistingCause !== undefined) {
          defineHidden(abortMarker, 'cause', safeExistingCause);
        } else if (isErrorLike(safeAbortCause)) {
          defineHidden(abortMarker, 'cause', safeAbortCause);
        }

        // Clone err to ensure caller's error object or shared instance is NEVER mutated in place
        const clonedErr = cloneNRouterError(err, abortMarker);
        attachMeta(clonedErr, status, meta);
        state.failure = clonedErr;
        throw clonedErr;
      }
      state.failure = err;
      throw err;
    }

    // If the request was cancelled by the caller via AbortSignal:
    // A cancelled request must never be resent — it was billed (gate 8).
    // An abort takes precedence over any transport failure so retry layers never
    // mistake a cancellation for a transient retryable error.
    if (signal?.aborted) {
      const reason = signal.reason;
      const hasCustomReason =
        reason !== undefined && !isDefaultAbort(reason);

      let errorName = 'AbortError';
      if (
        typeof (reason as { name?: unknown })?.name === 'string' &&
        ABORT_NAMES.has((reason as { name: string }).name)
      ) {
        errorName = (reason as { name: string }).name;
      } else if (
        typeof (err as { name?: unknown })?.name === 'string' &&
        ABORT_NAMES.has((err as { name: string }).name)
      ) {
        errorName = (err as { name: string }).name;
      } else {
        const ctorName =
          typeof (reason as { constructor?: { name?: unknown } })?.constructor?.name === 'string' &&
          (reason as { constructor: { name: string } }).constructor.name !== 'Object'
            ? (reason as { constructor: { name: string } }).constructor.name
            : typeof (err as { constructor?: { name?: unknown } })?.constructor?.name === 'string' &&
              (err as { constructor: { name: string } }).constructor.name !== 'Object'
              ? (err as { constructor: { name: string } }).constructor.name
              : undefined;
        if (typeof ctorName === 'string' && ABORT_NAMES.has(ctorName)) {
          errorName = ctorName;
        }
      }

      let rawMsg = 'the request was aborted';
      if (hasCustomReason) {
        if (typeof reason === 'string') {
          rawMsg = reason;
        } else if (reason instanceof Error && reason.message) {
          rawMsg = reason.message;
        } else if (
          typeof reason === 'object' &&
          reason !== null &&
          'message' in reason &&
          typeof (reason as { message: unknown }).message === 'string' &&
          (reason as { message: string }).message
        ) {
          rawMsg = (reason as { message: string }).message;
        }
      }

      const trimmedMsg = typeof rawMsg === 'string' ? rawMsg.trim() : '';
      const msg = trimmedMsg.length > 0 ? redactKeys(rawMsg) : 'the request was aborted';

      const abortErr = new Error(msg);
      abortErr.name = errorName;

      // Always sanitize cause unconditionally to enforce Rule #5 (no leaked headers or credentials in logs).
      // If caller aborted with custom reason AND there was a distinct underlying transport error (err !== signal.reason),
      // preserve both: custom reason as causeVal, with transport err chained underneath.
      let causeVal: unknown;
      if (hasCustomReason) {
        causeVal = sanitizeReasonValue(reason);
        if (err !== undefined && err !== signal.reason) {
          const safeErr = sanitizeCause(err);
          if (typeof causeVal === 'object' && causeVal !== null) {
            if (!(causeVal as { cause?: unknown }).cause) {
              defineHidden(causeVal, 'cause', safeErr);
            }
          }
        }
      } else {
        const rawCause = err ?? reason;
        causeVal = sanitizeReasonValue(rawCause);
      }

      if (causeVal !== undefined) {
        defineHidden(abortErr, 'cause', causeVal);
      }

      attachMeta(abortErr, status, meta);
      state.failure = abortErr;
      throw abortErr;
    }

    // If the transport/fetch threw an AbortError directly:
    if (isAbortError(err)) {
      const ctorName =
        typeof (err as { constructor?: { name?: unknown } })?.constructor?.name === 'string' &&
        (err as { constructor: { name: string } }).constructor.name !== 'Object'
          ? (err as { constructor: { name: string } }).constructor.name
          : undefined;

      let errorName = 'AbortError';
      if (
        typeof (err as { name?: unknown })?.name === 'string' &&
        ABORT_NAMES.has((err as { name: string }).name)
      ) {
        errorName = (err as { name: string }).name;
      } else if (typeof ctorName === 'string' && ABORT_NAMES.has(ctorName)) {
        errorName = ctorName;
      }

      let rawMsg = 'the request was aborted';
      if (typeof err === 'string' && err && !isDefaultAbort(err)) {
        rawMsg = err;
      } else if (err instanceof Error && err.message && !isDefaultAbort(err)) {
        rawMsg = err.message;
      } else if (
        typeof err === 'object' &&
        err !== null &&
        'message' in err &&
        typeof (err as { message: unknown }).message === 'string' &&
        (err as { message: string }).message &&
        !isDefaultAbort(err)
      ) {
        rawMsg = (err as { message: string }).message;
      }

      const trimmedMsg = typeof rawMsg === 'string' ? rawMsg.trim() : '';
      const msg = trimmedMsg.length > 0 ? redactKeys(rawMsg) : 'the request was aborted';

      const abortErr = new Error(msg);
      abortErr.name = errorName;

      const causeVal = sanitizeReasonValue(err);
      if (causeVal !== undefined) {
        defineHidden(abortErr, 'cause', causeVal);
      }

      attachMeta(abortErr, status, meta);
      state.failure = abortErr;
      throw abortErr;
    }

    // Anything else is a raw socket or runtime failure escaping out of the
    // body iterator.
    const wrapped = transportError(
      `the stream failed while being read (${err instanceof Error ? err.message : String(err)})`,
      { status, meta, cause: err },
    );
    state.failure = wrapped;
    throw wrapped;
  }
}

type FrameOutcome =
  | { kind: 'chunk'; chunk: StreamChunk }
  | { kind: 'skip' }
  | { kind: 'done' }
  | { kind: 'error'; error: nRouterError };

/**
 * Whether a frame's top-level `error` member is reporting an actual failure.
 *
 * FOUR values are the "no error on this chunk" sentinel, and upstreams differ
 * on which they stamp: `null`, `false`, `0` (errno 0 means success) and `""`.
 * Treating any of them as a verdict cuts a billed stream on a frame that
 * reported success — which is the single failure this whole branch exists to
 * avoid, so the sentinel set is deliberately wide.
 *
 * It costs nothing to be wide: a real error is an object or a non-empty
 * string, and one carried as `0` or `""` has no message to report anyway.
 */
function carriesError(value: unknown): boolean {
  if (value == null || value === false) return false;
  if (value === 0 || value === '') return false;
  return true;
}

/** Decide what one parsed SSE frame means. */
function interpret(
  frame: { event?: string; data: string },
  status: number,
  meta: ResponseMeta,
): FrameOutcome {
  const data = frame.data.trim();

  // The OpenAI terminator. It is not JSON and it is not a chunk; parsing it
  // would count as a malformed frame and hide real ones.
  if (data === '' || data === '[DONE]') {
    return data === '[DONE]' ? { kind: 'done' } : { kind: 'skip' };
  }

  let parsed: unknown;
  try {
    parsed = JSON.parse(data);
  } catch {
    // A `data:` payload that is not JSON must NOT kill the stream. It is
    // almost always a proxy's keep-alive or a partially-flushed frame from a
    // buffering intermediary, and tokens already delivered are already billed
    // — throwing here would discard a paid-for answer over a cosmetic frame.
    // An in-band error is JSON (see `errorFromValue`), so nothing that matters
    // is dropped by skipping.
    if (frame.event === 'error') {
      // ...unless the server explicitly labelled it an error. Then the payload
      // is unreadable but the verdict is not, and going quiet would truncate.
      return {
        kind: 'error',
        error: createError(truncate(data), { status, meta }),
      };
    }
    return { kind: 'skip' };
  }

  if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) {
    return { kind: 'skip' };
  }
  const raw = parsed as Record<string, unknown>;

  // In-band error. VERIFIED shape, from the gateway's own cut-stream frame
  // (`nrouter-rust-gateway/src/http/postcall.rs`, `blocked_sse_frame`):
  //
  //     event: error
  //     data: {"error":{"type":"guardrail_blocked","message":"..."}}
  //
  // The status line is long gone by then — that is what streaming takes away
  // from an output guardrail — so this frame is the ONLY signal that the
  // answer was withheld. A reader that ends the stream quietly hands back a
  // truncated response that looks complete, which is the failure this branch
  // exists to prevent. Both tests are applied: the `event: error` label and a
  // top-level `error` member, because they agree on the gateway's own frame
  // and each catches a shape the other misses.
  //
  // `carriesError` and NOT `!== undefined`: an upstream that stamps an
  // `error` member on EVERY chunk has four ways of saying "not this one" —
  // `null`, `false`, `0` (errno 0 is success) and `""`. Every one of them is
  // `!= null`-true or `!== false`-true, so a narrower guard takes this branch
  // on a frame that reported success and discards a billed answer mid-flight,
  // with a message built from a frame that carried no verdict at all.
  //
  // Nothing real is lost by skipping the four: a genuine error is an object or
  // a non-empty string, and an `error` of `0` or `""` has no message to hand
  // the caller even if we did report it. A server that means it also labels
  // the frame `event: error`, which the first test catches regardless.
  if (frame.event === 'error' || carriesError(raw.error)) {
    return {
      kind: 'error',
      error: errorFromValue(raw, data, status, meta),
    };
  }

  // THE ANTHROPIC TERMINATOR. `/v1/messages` has no `[DONE]` sentinel — its
  // stream ends on `message_stop`. Checked AFTER the error branch above, so a
  // guardrail cut arriving ahead of it is never skipped past.
  //
  // Without this the truncation refusal below fires on every COMPLETE Claude
  // stream: the reader falls off the end of a whole answer and reports it
  // truncated, refusing a request that already succeeded (gateway §4f gate 8).
  if (raw.type === 'message_stop' || raw.type === 'response.completed') {
    return { kind: 'done' };
  }

  return { kind: 'chunk', chunk: { delta: extractDelta(raw), raw } };
}

/**
 * The incremental text a frame carried.
 *
 * Covers OpenAI chat (`choices[0].delta.content`), OpenAI completions
 * (`choices[0].text`), direct deltas (`delta`), and Anthropic messages
 * (`content_block_delta` carrying `delta.text`).
 */
/** A finite number, or null. Never coerces, never invents a 0. */
function numberOrNull(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null;
}

function asObject(value: unknown): Record<string, unknown> | null {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
}

/** The slot for one tool call, created on first sight of its index. */
function toolSlot(state: StreamState, index: number): StreamToolCall {
  let slot = state.toolCalls.get(index);
  if (slot === undefined) {
    slot = { id: null, name: null, arguments: '' };
    state.toolCalls.set(index, slot);
  }
  return slot;
}

/**
 * The slot an OPENAI-shaped tool-call fragment belongs to when the wire omits
 * `index`.
 *
 * `state.toolCalls.size` was the fallback and it SHARDED: the first fragment
 * opened slot 0, which made the size 1, so the very next fragment of the SAME
 * call opened slot 1. One call's arguments landed in two slots as two
 * un-parseable halves, the second with a null id and a null name — a tool the
 * caller cannot invoke and JSON they cannot parse.
 *
 * Fragments of an unindexed call therefore join the slot most recently opened.
 * A fragment announcing a DIFFERENT `id` opens the next one, because the id is
 * the only call boundary an unindexed wire gives us; joining across it would
 * concatenate two calls' arguments into one broken string.
 *
 * An open slot whose id is still `null` is DIFFERENT from every announced id,
 * not the same as all of them. Treating null as a match was the mirror of the
 * sharding bug above: a wire that never named its first call had the second
 * call's fragments folded onto it, renaming the first call and gluing both
 * argument strings together — one call reported where two were made.
 */
function lastOpenedToolSlot(state: StreamState): number | null {
  let last: number | null = null;
  for (const key of state.toolCalls.keys()) {
    if (last === null || key > last) last = key;
  }
  return last;
}

function unindexedToolSlot(state: StreamState, id: unknown): number {
  const last = lastOpenedToolSlot(state);
  if (last === null) return 0;

  const open = state.toolCalls.get(last);
  const startsANewCall = typeof id === 'string' && open !== undefined && open.id !== id;
  return startsANewCall ? last + 1 : last;
}

/**
 * Pull usage, finish reason and tool calls out of a frame of EITHER wire.
 *
 * The counterpart to `extractDelta`: that normalizes the text, this normalizes
 * everything else a caller needs and would otherwise write two parsers for.
 * Every field is LAST-WINS, because both wires report the final figure in a
 * late frame and neither revises it afterwards.
 */
function absorbMetadata(state: StreamState, raw: Record<string, unknown>): void {
  // ---- usage -------------------------------------------------------------
  // OpenAI: a terminal chunk with `usage` and (usually) empty `choices`.
  // Anthropic: `message_start` carries the real input_tokens, `message_delta`
  // carries the real output_tokens — two frames, one figure each.
  //
  // `message_start` ALSO carries `output_tokens: 1`, and that 1 is a
  // placeholder, not a measurement — the answer has not been generated yet.
  // Recording it makes a stream cut short before `message_delta` report
  // `completionTokens: 1`, a confident figure where we took no reading at all,
  // which is exactly the invented number `usage()` returns `null` to avoid.
  // So the completion half of a `message_start` frame is DROPPED; the input
  // half, which is a real count, is kept.
  const isMessageStart = raw.type === 'message_start';
  const usage = asObject(raw.usage) ?? asObject(asObject(raw.message)?.usage);
  if (usage !== null) {
    const prompt = numberOrNull(usage.prompt_tokens) ?? numberOrNull(usage.input_tokens);
    const completion = isMessageStart
      ? null
      : numberOrNull(usage.completion_tokens) ?? numberOrNull(usage.output_tokens);
    const total = isMessageStart ? null : numberOrNull(usage.total_tokens);
    if (prompt !== null) state.promptTokens = prompt;
    if (completion !== null) state.completionTokens = completion;
    if (total !== null) state.totalTokens = total;
  }

  // ---- finish reason -----------------------------------------------------
  const choices = raw.choices;
  if (Array.isArray(choices) && choices.length > 0) {
    const first = asObject(choices[0]);
    if (first !== null && typeof first.finish_reason === 'string') {
      state.finishReason = first.finish_reason;
    }
  }
  const stopReason =
    asObject(raw.delta)?.stop_reason ?? asObject(raw.message)?.stop_reason ?? raw.stop_reason;
  if (typeof stopReason === 'string') state.finishReason = stopReason;

  // ---- tool calls, OPENAI: indexed fragments on `delta.tool_calls` --------
  if (Array.isArray(choices) && choices.length > 0) {
    const delta = asObject(asObject(choices[0])?.delta);
    const calls = delta?.tool_calls;
    if (Array.isArray(calls)) {
      for (const entry of calls) {
        const call = asObject(entry);
        if (call === null) continue;
        const slot = toolSlot(state, numberOrNull(call.index) ?? unindexedToolSlot(state, call.id));
        if (typeof call.id === 'string') slot.id = call.id;
        const fn = asObject(call.function);
        if (fn !== null) {
          if (typeof fn.name === 'string') slot.name = fn.name;
          // Concatenated, never replaced: the arguments arrive in fragments.
          if (typeof fn.arguments === 'string') slot.arguments += fn.arguments;
        }
      }
    }
  }

  // ---- tool calls, ANTHROPIC: a tool_use block plus input_json_delta ------
  if (raw.type === 'content_block_start') {
    const block = asObject(raw.content_block);
    if (block !== null && block.type === 'tool_use') {
      const slot = toolSlot(state, numberOrNull(raw.index) ?? state.toolCalls.size);
      if (typeof block.id === 'string') slot.id = block.id;
      if (typeof block.name === 'string') slot.name = block.name;
    }
  }
  if (raw.type === 'content_block_delta') {
    const delta = asObject(raw.delta);
    if (delta !== null && delta.type === 'input_json_delta' && typeof delta.partial_json === 'string') {
      // Only join onto a slot a `content_block_start` actually opened — a
      // fragment for a block we never saw start belongs to no tool call.
      //
      // When the wire omits `index`, fall back to the slot most recently
      // opened, exactly as `content_block_start` above falls back rather than
      // refusing. Requiring an index on both halves would have been consistent;
      // requiring it on only ONE was not — the start opened a slot the delta
      // could never reach, so every argument fragment of an unindexed block was
      // dropped in silence and the call surfaced with a name and no arguments,
      // which reads as a tool invoked with none.
      const index = numberOrNull(raw.index) ?? lastOpenedToolSlot(state);
      if (index !== null && state.toolCalls.has(index)) {
        state.toolCalls.get(index)!.arguments += delta.partial_json;
      }
    }
  }
}

function extractDelta(raw: Record<string, unknown>): string {
  if (typeof raw.delta === 'string') return raw.delta;
  if (typeof raw.delta === 'object' && raw.delta !== null) {
    const text = (raw.delta as Record<string, unknown>).text;
    if (typeof text === 'string') return text;
  }

  const choices = raw.choices;
  if (Array.isArray(choices) && choices.length > 0) {
    const first = choices[0];
    if (typeof first === 'object' && first !== null) {
      const choiceObj = first as Record<string, unknown>;
      if (typeof choiceObj.text === 'string') return choiceObj.text;
      const delta = choiceObj.delta;
      if (typeof delta === 'object' && delta !== null) {
        const content = (delta as Record<string, unknown>).content;
        if (typeof content === 'string') return content;
      }
    }
  }

  if (raw.type === 'content_block_delta') {
    const delta = raw.delta;
    if (typeof delta === 'object' && delta !== null) {
      const text = (delta as Record<string, unknown>).text;
      if (typeof text === 'string') return text;
    }
  }

  return '';
}

// ---------------------------------------------------------------------------
// Error mapping
// ---------------------------------------------------------------------------

/** Classify a non-2xx response body. */
function errorFromBody(
  rawBody: string,
  status: number,
  meta: ResponseMeta,
  retryAfter: number | null = null,
): nRouterError {
  const trimmed = rawBody.trim();
  if (trimmed === '') {
    return createError(`gateway returned HTTP ${status}`, { status, meta, retryAfter });
  }
  let parsed: unknown;
  try {
    parsed = JSON.parse(trimmed);
  } catch {
    // Not JSON — an intermediary's HTML error page, or a truncated body. The
    // status is still authoritative, so classify on that.
    return createError(truncate(trimmed), { status, meta, retryAfter });
  }
  if (typeof parsed !== 'object' || parsed === null) {
    return createError(truncate(trimmed), { status, meta, retryAfter });
  }
  return errorFromValue(parsed as Record<string, unknown>, trimmed, status, meta, retryAfter);
}

/**
 * Turn a decoded gateway error envelope into a typed error.
 *
 * The gateway's main error path sends NO `code` — it emits
 * `{"error":{"type":"gateway_error","message":…}}` — so `type` is read as the
 * code when `code` is absent. Classifying on `code` alone is what made
 * `guardrail_blocked` unreachable in five SDKs at once; it arrives as `type`.
 */
function errorFromValue(
  value: Record<string, unknown>,
  fallbackText: string,
  status: number,
  meta: ResponseMeta,
  retryAfter: number | null = null,
): nRouterError {
  const inner = value.error;

  if (typeof inner === 'string') {
    return createError(truncate(inner), { status, meta, retryAfter });
  }

  if (typeof inner === 'object' && inner !== null) {
    const err = inner as Record<string, unknown>;
    // `type` is promoted ONLY when it is a stable spec code. The gateway's
    // ordinary error path sends type: "gateway_error", and promoting that
    // hands classifyErrorClass an UNKNOWN code — which takes precedence over
    // the status fallback, so every 400/401/402/429/503 on the streaming path
    // collapsed into a generic error. The guardrail cut is the one frame that
    // really does carry a spec code in `type`.
    const code = typeof err.code === 'string' && err.code
      ? err.code
      : isSpecErrorCode(err.type)
        ? err.type
        : null;
    const message =
      typeof err.message === 'string' && err.message.trim() !== ''
        ? err.message
        : fallbackText;
    return createError(truncate(message), { code, status, meta, retryAfter });
  }

  // Some upstream shapes answer `{"detail": "..."}` rather than `{"error": …}`.
  if (typeof value.detail === 'string') {
    return createError(truncate(value.detail), { status, meta, retryAfter });
  }
  if (typeof value.message === 'string') {
    return createError(truncate(value.message), { status, meta, retryAfter });
  }

  return createError(truncate(fallbackText), { status, meta, retryAfter });
}

/**
 * The typed error for an in-band error frame's `error` member, decoded by
 * someone else's SSE reader.
 *
 * The inherited vendor stream (`client.chat.completions.create({ stream: true })`,
 * `client.responses.create({ stream: true })`) decodes the frame itself and
 * hands over only its `error` object. Routing that object through
 * `errorFromValue` keeps ONE mapping for both readers, so a cut on the inherited
 * resources and on `nr.stream()` land on the same class.
 *
 * @internal
 */
export function errorFromFrameBody(
  body: unknown,
  status: number,
  meta: ResponseMeta,
): nRouterError {
  const value: Record<string, unknown> = { error: body };
  let fallback = '';
  try {
    fallback = JSON.stringify(value) ?? '';
  } catch {
    fallback = 'nRouter stream failed';
  }
  return errorFromValue(value, fallback, status, meta);
}

function truncate(text: string): string {
  return text.length > MAX_ERROR_MESSAGE_CHARS
    ? `${text.slice(0, MAX_ERROR_MESSAGE_CHARS)}…`
    : text;
}

// ---------------------------------------------------------------------------
// Framing
// ---------------------------------------------------------------------------

/**
 * Take every COMPLETE event out of `buffer`, leaving the partial tail behind.
 *
 * Completeness is the whole point: a network chunk can end anywhere, including
 * inside an event, inside a `data:` line, or between the `\r` and the `\n` of
 * a CRLF. Only a fully-matched separator consumes bytes, so a dangling `\r`
 * stays in `rest` and is reconsidered once the next chunk arrives.
 */
function splitEvents(buffer: string): { events: string[]; rest: string } {
  const events: string[] = [];
  let rest = buffer;

  for (;;) {
    const match = EVENT_SEPARATOR.exec(rest);
    if (match === null) break;
    events.push(rest.slice(0, match.index));
    rest = rest.slice(match.index + match[0].length);
  }

  return { events, rest };
}

/** Parse one event block. Returns null when it carried no `data:` line. */
function parseEventBlock(block: string): { event?: string; data: string } | null {
  let event: string | undefined;
  const dataLines: string[] = [];

  for (const line of block.split(LINE_SEPARATOR)) {
    if (line === '') continue;
    // A line starting with a colon is a comment. Proxies send these as
    // keep-alives; treating one as a field would produce an empty-named field.
    if (line.startsWith(':')) continue;

    const colon = line.indexOf(':');
    const field = colon === -1 ? line : line.slice(0, colon);
    let value = colon === -1 ? '' : line.slice(colon + 1);
    // Exactly ONE leading space is part of the framing; a second belongs to
    // the payload and stripping it would corrupt indented text.
    if (value.startsWith(' ')) value = value.slice(1);

    if (field === 'data') dataLines.push(value);
    else if (field === 'event') event = value;
    // `id:` and `retry:` are ignored — the gateway does not resume streams, so
    // there is nothing this SDK could do with either.
  }

  if (dataLines.length === 0) return null;
  const data = dataLines.join('\n');
  return event === undefined ? { data } : { event, data };
}

// ---------------------------------------------------------------------------
// Cancellation
// ---------------------------------------------------------------------------

function throwIfAborted(signal?: AbortSignal): void {
  if (signal === undefined || !signal.aborted) return;

  // Prefer the platform's own reason, so a caller that aborted with a typed
  // reason gets it back unchanged.
  const reason: unknown = (signal as { reason?: unknown }).reason;
  if (reason instanceof Error) throw reason;

  const err = new Error('the request was aborted');
  // The name is the cross-runtime contract every retry layer checks. Set it
  // explicitly so a cancellation is never counted as a retryable failure.
  err.name = 'AbortError';
  throw err;
}

/** One raw header value out of any of the three shapes a runner may hand back. */
function headerValue(headers: HeaderSource, name: string): string | null {
  if (typeof (headers as { get?: unknown }).get === 'function') {
    return (headers as { get(n: string): string | null | undefined }).get(name) ?? null;
  }
  // CASE-INSENSITIVE over the record's own keys. HTTP header names are
  // case-insensitive on the wire, and a hand-written StreamRunner returning a
  // plain object very reasonably spells it `Retry-After` — which an exact
  // lowercase lookup missed, so a streaming 429 came back with retryAfter null
  // and the caller retried immediately against the limit that just refused
  // them. The buffered and multimodal paths already normalize; this one did
  // not.
  const record = headers as Record<string, string | string[] | undefined>;
  const wanted = name.toLowerCase();
  for (const key of Object.keys(record)) {
    if (key.toLowerCase() !== wanted) continue;
    const raw = record[key];
    const single = Array.isArray(raw) ? raw[0] : raw;
    return single ?? null;
  }
  return null;
}
