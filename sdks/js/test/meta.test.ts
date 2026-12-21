// Case 1 + Case 2 from the review brief: unpriced is not free, and every one
// of the `x-nr-*` headers has a real parse site.
//
// Ported from sdks/go/client_test.go (TestAllThirteenHeadersAreRead,
// TestUnpricedIsNilNotZero, TestUnparseableNumericHeaderIsNilNotZero), with
// the JavaScript-specific traps the Go version gets for free from `strconv`
// added: Number('') === 0, Number('Infinity') === Infinity, parseInt('12abc')
// === 12. Each of those turns an absent or corrupt header into a confident
// number, and for `x-nr-request-cost` that number is a free request — which no
// enabled model is (Rule #28).

const { test } = require('node:test');
const assert = require('node:assert/strict');

const fs = require('node:fs');
const path = require('node:path');

const meta = require('../dist/meta');
const {
  HEADER_NAMES,
  GUARDRAIL_STATUS,
  GUARDRAIL_STATUS_VALUES,
  COMPRESSION_STATUS,
  COMPRESSION_STATUS_VALUES,
  parseCompressionStatus,
} = require('../dist/types');

// DERIVED, never a literal. The count used to sit here as `15` and was a third
// snapshot of a set that already has two: the spec and HEADER_NAMES. It rotted
// the day the gateway shipped `x-nr-latency-ms` and `x-nr-trace-id`. Reading
// the spec makes this test fail for the RIGHT reason — the SDK disagrees with
// the published contract — instead of for a stale number.
const SPEC = JSON.parse(
  fs.readFileSync(
    path.join(__dirname, '..', '..', '..', 'spec', 'nrouter-sdk-spec.json'),
    'utf8'
  )
);
const SPEC_HEADER_NAMES: string[] = Object.keys(SPEC.response_headers);

const {
  metaFromHeaders,
  metaFromLookup,
  isPriced,
  EMPTY_META,
  parseBudgetWarning,
  isCacheHit,
  isCacheMiss,
  isCacheBypass,
} = meta;

/**
 * One plausible value for every header the SDK claims to read.
 *
 * This object is half of a two-way agreement check with HEADER_NAMES. Adding a
 * name to HEADER_NAMES without adding it here fails; adding it here without
 * declaring it there fails too. That is what stops a header from being listed
 * as supported while nothing ever parses it.
 */
const FIXTURE: Record<string, string> = {
  'x-nr-request-id': 'nrouter-abc123',
  // Whole milliseconds, edge arrival to headers ready.
  'x-nr-latency-ms': '318',
  // A 32-hex-digit W3C trace id, which is what the gateway emits.
  'x-nr-trace-id': '4bf92f3577b34da6a3ce929d0e0e4736',
  'x-nr-request-cost': '0.00347',
  'x-nr-cost-status': 'exact',
  'x-nr-model': 'claude-sonnet-4-5',
  // The host that served the call; its list price is the one charged.
  'x-nr-host': 'bedrock',
  'x-nr-input-tokens': '42',
  'x-nr-output-tokens': '18',
  'x-nr-total-tokens': '60',
  'x-nr-cache-read-tokens': '7',
  'x-nr-cache-write-tokens': '3',
  'x-nr-limit-source': 'key',
  'x-nr-auth-reason': 'key_blocked',
  'x-nr-response-cache': 'hit',
  'x-nr-response-cache-age': '12',
  'x-nr-compression': 'applied',
  'x-nr-routing': 'direct',
  'x-nr-attempts': '2',
  'x-nr-intent': 'chitchat',
  'x-nr-budget-warning': 'org soft_budget 80.00/100.00',
  // Posture only — one of the five tokens, matched case-sensitively.
  'x-nr-guardrails': 'pass',
  'x-nr-funding-source': 'allowance',
  'x-nr-byok-fallback': 'rate_limited',
  // Sent only when a promo/hack request was charged to prepaid credits under
  // the organization's paid fallback.
  'x-nr-pot-fallback': 'pot_empty',
  'x-nr-allowance-reset': '86400',
  // Sent only for a deprecated model, and then always as the literal `true`.
  'x-nr-model-deprecated': 'true',
  'x-nr-deprecation-notice': 'This model is deprecated; move to its successor.',
};

test('HEADER_NAMES and this test fixture agree in BOTH directions', () => {
  assert.deepEqual(
    [...HEADER_NAMES].sort(),
    [...SPEC_HEADER_NAMES].sort(),
    'HEADER_NAMES must be exactly the spec\'s response_headers set'
  );
  for (const name of HEADER_NAMES) {
    assert.ok(
      Object.prototype.hasOwnProperty.call(FIXTURE, name),
      `HEADER_NAMES declares ${name} but this test never sends it`
    );
  }
  for (const name of Object.keys(FIXTURE)) {
    assert.ok(
      HEADER_NAMES.includes(name as never),
      `this test sends ${name} but HEADER_NAMES does not declare it`
    );
  }
  assert.equal(HEADER_NAMES.length, Object.keys(FIXTURE).length);
});

test('meta re-exports the same HEADER_NAMES array, not a second copy', () => {
  // Two lists that can drift is the defect this file exists to prevent.
  assert.equal(meta.HEADER_NAMES, HEADER_NAMES);
});

test('every one of the declared headers is actually read', () => {
  const parsed = metaFromHeaders(FIXTURE);

  assert.equal(parsed.requestId, 'nrouter-abc123');
  assert.equal(parsed.latencyMs, 318);
  assert.equal(parsed.traceId, '4bf92f3577b34da6a3ce929d0e0e4736');
  assert.equal(parsed.cost, 0.00347);
  assert.equal(parsed.costStatus, 'exact');
  assert.equal(parsed.model, 'claude-sonnet-4-5');
  assert.equal(parsed.host, 'bedrock');
  assert.equal(parsed.inputTokens, 42);
  assert.equal(parsed.outputTokens, 18);
  assert.equal(parsed.totalTokens, 60);
  assert.equal(parsed.cacheReadTokens, 7);
  assert.equal(parsed.cacheWriteTokens, 3);
  assert.equal(parsed.limitSource, 'key');
  assert.equal(parsed.authReason, 'key_blocked');
  assert.equal(parsed.responseCache, 'hit');
  assert.equal(parsed.responseCacheAge, 12);
  assert.equal(parsed.compression, 'applied');
  assert.equal(parsed.routing, 'direct');
  assert.equal(parsed.attempts, 2);
  assert.equal(parsed.intent, 'chitchat');
  assert.equal(parsed.budgetWarning, 'org soft_budget 80.00/100.00');
  assert.equal(parsed.guardrails, 'pass');
  assert.equal(parsed.fundingSource, 'allowance');
  assert.equal(parsed.byokFallback, 'rate_limited');
  assert.equal(parsed.potFallback, 'pot_empty');
  assert.equal(isPriced(parsed), true);

  // Nothing was invented: the parsed object has exactly the declared fields.
  assert.deepEqual(
    Object.keys(parsed).sort(),
    Object.keys(EMPTY_META).sort()
  );
});

test('each header on its own moves at least one field off EMPTY_META', () => {
  // The strong form of "all of them are read". A name added to HEADER_NAMES
  // with no parse site produces a meta identical to EMPTY_META, and this loop
  // is what turns that silent no-op into a failing test.
  for (const name of HEADER_NAMES) {
    const parsed = metaFromHeaders({ [name]: FIXTURE[name] }) as Record<string, unknown>;

    // `undefined` is excluded deliberately. A DELETED parse site leaves its
    // field missing, and `undefined !== null` would read as "this header moved
    // something" — the false green this loop exists to prevent.
    const moved = Object.keys(EMPTY_META).filter(
      (field) =>
        parsed[field] !== undefined &&
        parsed[field] !== (EMPTY_META as Record<string, unknown>)[field]
    );
    assert.ok(
      moved.length >= 1,
      `${name} is declared in HEADER_NAMES but has no parse site: it changed nothing`
    );
    assert.deepEqual(
      Object.keys(parsed).sort(),
      Object.keys(EMPTY_META).sort(),
      `parsing ${name} produced a meta missing a declared field`
    );
  }
});

// ---------------------------------------------------------------------------
// Case 1 — UNPRICED IS NOT FREE.
// ---------------------------------------------------------------------------

test('an ABSENT x-nr-request-cost parses to null, never 0', () => {
  const parsed = metaFromHeaders({
    'x-nr-request-id': 'nrouter-abc123',
    'x-nr-cost-status': 'unpriced',
  });
  assert.equal(parsed.cost, null, 'an absent cost header must stay null');
  assert.notEqual(parsed.cost, 0, 'reporting 0 bills the customer for a free request');
  assert.equal(isPriced(parsed), false, 'unpriced must never report as priced');
});

test('an UNPARSEABLE numeric header parses to null, never 0', () => {
  const parsed = metaFromHeaders({
    'x-nr-request-cost': 'also-not',
    'x-nr-input-tokens': 'not-a-number',
    'x-nr-total-tokens': '',
    'x-nr-latency-ms': '4.5',
    'x-nr-response-cache-age': '12abc',
  });
  assert.equal(parsed.cost, null);
  assert.equal(parsed.inputTokens, null);
  assert.equal(
    parsed.latencyMs,
    null,
    'the gateway sends whole milliseconds; a fractional value is a mangled header, not a measurement'
  );
  assert.equal(parsed.totalTokens, null, "Number('') is 0 in JavaScript; that must not reach a caller");
  assert.equal(parsed.responseCacheAge, null, "parseInt('12abc') is 12; a trailing-garbage header is not a measurement");
  assert.equal(isPriced(parsed), false);
});

test('the JavaScript numeric traps all resolve to null', () => {
  for (const hostile of ['NaN', 'Infinity', '-Infinity', '0x10', '1e', '+5', '-5', '.5', '5.', ' ']) {
    const parsed = metaFromHeaders({ 'x-nr-request-cost': hostile });
    assert.equal(parsed.cost, null, `x-nr-request-cost: ${JSON.stringify(hostile)} must be null`);
  }
  for (const hostile of ['NaN', 'Infinity', '4.5', '-1', '1e3', '0x10', ' ']) {
    const parsed = metaFromHeaders({ 'x-nr-input-tokens': hostile });
    assert.equal(parsed.inputTokens, null, `x-nr-input-tokens: ${JSON.stringify(hostile)} must be null`);
  }
});

test('a cost of exactly 0 with an exact status is still reported as priced', () => {
  // The inverse guard. Null is the ONLY unpriced signal; a real zero that the
  // gateway explicitly priced is a number, not an absence, and must survive.
  const parsed = metaFromHeaders({
    'x-nr-request-cost': '0',
    'x-nr-cost-status': 'exact',
  });
  assert.equal(parsed.cost, 0);
  assert.equal(isPriced(parsed), true);
});

test('a cost WITHOUT an exact status is not priced', () => {
  // The two headers disagreeing is a contradiction; billing against it charges
  // a customer for an amount the gateway said it could not compute.
  const parsed = metaFromHeaders({
    'x-nr-request-cost': '0.5',
    'x-nr-cost-status': 'unpriced',
  });
  assert.equal(parsed.cost, 0.5);
  assert.equal(isPriced(parsed), false);
});

test('EMPTY_META is all-null and frozen', () => {
  for (const [field, value] of Object.entries(EMPTY_META)) {
    assert.equal(value, null, `EMPTY_META.${field} must be null, never a zero`);
  }
  assert.equal(Object.isFrozen(EMPTY_META), true, 'a shared singleton must not be mutable');
});

test('header names are matched case-insensitively', () => {
  // An intermediary that title-cases headers must not make a fully metered
  // response look unmetered.
  const parsed = metaFromHeaders({
    'X-NR-Request-Id': 'nrouter-upper',
    'X-Nr-Request-Cost': '1.25',
    'X-NR-COST-STATUS': 'exact',
  });
  assert.equal(parsed.requestId, 'nrouter-upper');
  assert.equal(parsed.cost, 1.25);
  assert.equal(isPriced(parsed), true);
});

test('a WHATWG Headers bag and a plain record parse identically', () => {
  const bag = new Headers(FIXTURE);
  assert.deepEqual(metaFromHeaders(bag), metaFromHeaders(FIXTURE));
});

test('a repeated header takes the first value, never a joined string', () => {
  // Node hands repeated headers back as an array. Joining "1" and "2" into
  // "1, 2" parses to null and loses a real measurement.
  const parsed = metaFromHeaders({ 'x-nr-input-tokens': ['42', '99'] });
  assert.equal(parsed.inputTokens, 42);
});

test('metaFromLookup is the primitive metaFromHeaders is written in terms of', () => {
  const viaLookup = metaFromLookup((name: string) => FIXTURE[name] ?? null);
  assert.deepEqual(viaLookup, metaFromHeaders(FIXTURE));
});

test('a response with no x-nr-* headers at all equals EMPTY_META', () => {
  assert.deepEqual(metaFromHeaders({ 'content-type': 'application/json' }), EMPTY_META);
});

// UNDERFLOW IS NOT ZERO. `1e-999` is a syntactically valid positive decimal
// that Number() collapses to 0; paired with `exact` that reports a FREE
// request, which is the one thing this module exists to prevent (Rule #28).
test('a cost that underflows to zero is unknown, not free', () => {
  for (const raw of ['1e-999', '0.' + '0'.repeat(400) + '1']) {
    const meta = metaFromLookup((n) =>
      n === 'x-nr-request-cost' ? raw : n === 'x-nr-cost-status' ? 'exact' : null,
    );
    assert.equal(meta.cost, null, `underflowed value reported as a cost: ${raw}`);
    assert.equal(isPriced(meta), false, `underflowed value reported as priced: ${raw}`);
  }
  // ...and a genuine zero still parses. The guard rejects values we cannot
  // represent, not small ones.
  for (const raw of ['0', '0.0', '0e0', '0.00000001']) {
    const meta = metaFromLookup((n) =>
      n === 'x-nr-request-cost' ? raw : n === 'x-nr-cost-status' ? 'exact' : null,
    );
    assert.equal(typeof meta.cost, 'number', `a real value was rejected: ${raw}`);
  }
});

test('parseBudgetWarning, isCacheHit, isCacheMiss, isCacheBypass helpers', () => {
  const bw = parseBudgetWarning('org soft_budget 80.50/100.00');
  assert.deepEqual(bw, { scope: 'org', spend: 80.5, ceiling: 100 });
  assert.equal(parseBudgetWarning('garbage'), null);
  assert.equal(parseBudgetWarning(null), null);

  const hitMeta = { ...EMPTY_META, responseCache: 'hit' };
  assert.equal(isCacheHit(hitMeta), true);
  assert.equal(isCacheMiss(hitMeta), false);
  assert.equal(isCacheBypass(hitMeta), false);

  const missMeta = { ...EMPTY_META, responseCache: 'miss' };
  assert.equal(isCacheHit(missMeta), false);
  assert.equal(isCacheMiss(missMeta), true);
  assert.equal(isCacheBypass(missMeta), false);

  const bypassMeta = metaFromHeaders({ 'x-nr-response-cache': 'bypass' });
  assert.equal(bypassMeta.responseCache, 'bypass');
  assert.equal(bypassMeta.responseCacheAge, null);
  assert.equal(isCacheHit(bypassMeta), false);
  assert.equal(isCacheMiss(bypassMeta), false);
  assert.equal(isCacheBypass(bypassMeta), true);
});


test('fundingSource and allowanceReset are parsed', () => {
  const m = metaFromHeaders({
    'x-nr-funding-source': 'allowance',
    'x-nr-allowance-reset': '86400',
  });
  assert.equal(m.fundingSource, 'allowance');
  assert.equal(m.allowanceReset, 86400);
});

test('x-nr-funding-source accepts every documented funding mode', () => {
  for (const source of ['allowance', 'credits', 'promo', 'hack', 'byok'] as const) {
    const m = metaFromHeaders({
      'x-nr-model': 'deepseek/deepseek-chat',
      'x-nr-funding-source': source,
    });
    assert.equal(m.model, 'deepseek/deepseek-chat');
    assert.equal(m.fundingSource, source);
  }
});

test('modelDeprecated and deprecationNotice are parsed, and an unknown flag stays null', () => {
  const m = metaFromHeaders({
    'x-nr-model-deprecated': 'true',
    'x-nr-deprecation-notice': 'This model is deprecated; move to its successor.',
  });
  assert.equal(m.modelDeprecated, true);
  assert.equal(m.deprecationNotice, 'This model is deprecated; move to its successor.');

  assert.equal(metaFromHeaders({ 'x-nr-model-deprecated': 'false' }).modelDeprecated, false);
  // Boolean('false') and Boolean('0') are both true in JavaScript; a value that
  // is not one of the two tokens must not be coerced into a claim.
  for (const hostile of ['1', '0', 'yes', 'TRUE', '', ' ']) {
    assert.equal(
      metaFromHeaders({ 'x-nr-model-deprecated': hostile }).modelDeprecated,
      null,
      `x-nr-model-deprecated: ${JSON.stringify(hostile)} must be null`
    );
  }
  const absent = metaFromHeaders({ 'x-nr-request-id': 'nrouter-abc123' });
  assert.equal(absent.modelDeprecated, null);
  assert.equal(absent.deprecationNotice, null);
});

test('compression, routing, and attempts parse to null when headers are missing', () => {
  const parsed = metaFromHeaders({
    'x-nr-request-id': 'nrouter-abc123',
  });
  assert.equal(parsed.compression, null);
  assert.equal(parsed.routing, null);
  assert.equal(parsed.attempts, null);
});

test('compression, routing, and attempts are parsed into typed fields when present', () => {
  const parsed = metaFromHeaders({
    'x-nr-compression': 'applied',
    'x-nr-routing': 'fallback:1',
    'x-nr-attempts': '3',
  });
  assert.equal(parsed.compression, 'applied');
  assert.equal(parsed.routing, 'fallback:1');
  assert.equal(parsed.attempts, 3);
});

// covers: SDK-8
test('every x-nr-guardrails posture token in the spec reaches meta.guardrails verbatim; absent stays null', () => {
  const header = (SPEC.response_headers as Record<string, { values?: string[] }>)['x-nr-guardrails'];
  assert.deepEqual(
    [...(header.values ?? [])].sort(),
    ['blocked', 'monitor', 'none', 'partial', 'pass', 'redacted', 'unavailable'],
    'the spec publishes exactly seven posture tokens',
  );
  for (const token of header.values ?? []) {
    assert.equal(metaFromHeaders({ 'x-nr-guardrails': token }).guardrails, token, token);
  }
  assert.deepEqual([...GUARDRAIL_STATUS_VALUES], header.values);
  assert.deepEqual(Object.values(GUARDRAIL_STATUS).sort(), [...(header.values ?? [])].sort());
  // Absence is "no claim", never the explicit token `none`.
  assert.equal(metaFromHeaders({ 'x-nr-request-id': 'r' }).guardrails, null);
  // Case-sensitive by contract: the SDK must not fold an unknown token onto a known one.
  assert.equal(metaFromHeaders({ 'x-nr-guardrails': 'Blocked' }).guardrails, 'Blocked');
});

test('every x-nr-compression status token in the spec reaches meta.compression verbatim; parseCompressionStatus is case-sensitive', () => {
  const header = (SPEC.response_headers as Record<string, { values?: string[] }>)['x-nr-compression'];
  assert.deepEqual(
    [...(header.values ?? [])].sort(),
    ['applied', 'not_requested', 'off', 'skipped'],
    'the spec publishes exactly four compression status tokens',
  );
  for (const token of header.values ?? []) {
    assert.equal(metaFromHeaders({ 'x-nr-compression': token }).compression, token, token);
    assert.equal(parseCompressionStatus(token), token, token);
  }
  assert.deepEqual([...COMPRESSION_STATUS_VALUES], header.values);
  assert.deepEqual(Object.values(COMPRESSION_STATUS).sort(), [...(header.values ?? [])].sort());
  assert.equal(metaFromHeaders({ 'x-nr-request-id': 'r' }).compression, null);
  assert.equal(parseCompressionStatus('Applied'), null);
  assert.equal(parseCompressionStatus('unknown'), null);
  assert.equal(parseCompressionStatus(null), null);
});


test('x-nr-host names the serving host next to the cost it priced; absent stays null', () => {
  const parsed = metaFromHeaders({
    'x-nr-host': 'deepinfra',
    'x-nr-request-cost': '0.000042',
    'x-nr-cost-status': 'exact',
  });
  assert.equal(parsed.host, 'deepinfra');
  assert.equal(parsed.cost, 0.000042);
  // A refusal before any provider call carries no host: never a guessed one.
  assert.equal(metaFromHeaders({ 'x-nr-request-id': 'r' }).host, null);
});
