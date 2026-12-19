const { test } = require('node:test');
const assert = require('node:assert/strict');

const {
  nRouter,
  nRouterConfigurationError,
  nRouterGuardrailBlockedError,
} = require('../dist/index');

const TEST_KEY = 'sk-nrouter-test';

function jsonResponse(body: unknown, status = 200, headers: Record<string, string> = {}) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json', ...headers },
  });
}

test('client.nr.decisions.create() posts /v1/decisions with noul, choice, and rubric questions and returns typed answers + meta', async () => {
  let seenUrl = '';
  let seenMethod = '';
  let seenBody: Record<string, unknown> = {};

  const client = new nRouter({
    apiKey: TEST_KEY,
    fetch: async (url: unknown, init: any) => {
      seenUrl = String(url);
      seenMethod = init?.method ?? 'GET';
      seenBody = JSON.parse(Buffer.from(init.body).toString('utf8'));
      return jsonResponse(
        {
          id: 'dec_019b3f',
          object: 'decision',
          model: 'google/gemini-decision-1',
          answers: {
            is_damaged: { type: 'noul', probability: 0.98, confidence: 0.99 },
            queue: {
              type: 'choice',
              choice: 'replacements',
              probabilities: { billing: 0.01, replacements: 0.98, general: 0.01 },
              confidence: 0.97,
            },
            severity: {
              type: 'rubric',
              score: 1.94,
              probabilities: { '0': 0.01, '1': 0.04, '2': 0.95 },
              confidence: 0.95,
            },
          },
          usage: {
            input_tokens: 312,
            output_tokens: 0,
            total_tokens: 312,
            cached_input_tokens: 0,
          },
        },
        200,
        {
          'x-nr-request-id': 'req_dec_1',
          'x-nr-request-cost': '0.000031',
          'x-nr-cost-status': 'exact',
          'x-nr-model': 'google/gemini-decision-1',
          'x-nr-host': 'google',
          'x-nr-guardrails': 'pass',
        },
      );
    },
  });

  const res = await client.nr.decisions.create(
    {
      model: 'google/gemini-decision-1',
      input: [
        'Order #8841 arrived with a cracked ceramic handle.',
        { type: 'image_url', image_url: { url: 'data:image/jpeg;base64,AAAA' } },
      ],
      questions: {
        is_damaged: {
          type: 'noul',
          instructions: 'Did the item arrive physically damaged?',
        },
        queue: {
          type: 'choice',
          instructions: 'Route this ticket to the owning support queue.',
          criteria: {
            billing: 'Payment, invoice, or refund inquiries.',
            replacements: 'Damaged, defective, or missing physical items.',
            general: 'General product questions.',
          },
        },
        severity: {
          type: 'rubric',
          instructions: 'Rate defect severity on the ordered scale.',
          criteria: [
            '0: No defect visible.',
            '1: Cosmetic scuff; item usable.',
            '2: Structural crack or unusable item.',
          ],
        },
      },
      user: 'usr_42',
    },
    { host: 'google', guardrails: ['pii-redact'] },
  );

  assert.equal(seenMethod, 'POST');
  assert.ok(seenUrl.endsWith('/v1/decisions'), seenUrl);
  assert.equal(seenBody.model, 'google/gemini-decision-1');
  assert.equal(seenBody.nrouter_host, 'google');
  assert.deepEqual(seenBody.nrouter_guardrails, ['pii-redact']);
  assert.equal(res.body.id, 'dec_019b3f');
  assert.equal(res.body.object, 'decision');
  assert.equal(res.body.answers.is_damaged.type, 'noul');
  assert.equal(res.body.answers.queue.type, 'choice');
  assert.equal(res.body.answers.severity.type, 'rubric');
  assert.equal(res.body.usage.output_tokens, 0);
  assert.equal(res.meta.requestId, 'req_dec_1');
  assert.equal(res.meta.host, 'google');
  assert.equal(res.meta.guardrails, 'pass');
});

test('client.nr.decisions.create() accepts state alias and refuses invalid request shapes pre-egress', async () => {
  let called = 0;
  let seenBody: Record<string, unknown> = {};
  const client = new nRouter({
    apiKey: TEST_KEY,
    fetch: async (_url: unknown, init: any) => {
      called += 1;
      seenBody = JSON.parse(Buffer.from(init.body).toString('utf8'));
      return jsonResponse({
        id: 'dec_state',
        object: 'decision',
        model: 'typesafe/jev',
        answers: { ok: { type: 'noul', probability: 0.9, confidence: 0.9 } },
        usage: { input_tokens: 10, output_tokens: 0, total_tokens: 10 },
      });
    },
  });

  const okRes = await client.nrouterDecisions.create({
    model: 'typesafe/jev',
    state: { ticket_id: 'TCK-1', urgent: true },
    questions: { ok: { type: 'noul', instructions: 'Is it urgent?' } },
  });
  assert.equal(called, 1);
  assert.deepEqual(seenBody.state, { ticket_id: 'TCK-1', urgent: true });
  assert.equal(okRes.body.id, 'dec_state');

  // Sending both input and state must fail before sending
  await assert.rejects(
    () =>
      client.nr.decisions.create({
        model: 'typesafe/jev',
        input: 'hello',
        state: 'hello',
        questions: { q: { type: 'noul', instructions: 'ok?' } },
      } as any),
    nRouterConfigurationError,
  );
  assert.equal(called, 1);

  // Sending neither input nor state must fail before sending
  await assert.rejects(
    () =>
      client.nr.decisions.create({
        model: 'typesafe/jev',
        questions: { q: { type: 'noul', instructions: 'ok?' } },
      } as any),
    nRouterConfigurationError,
  );
  assert.equal(called, 1);

  // Sending choice with < 2 options must fail before sending
  await assert.rejects(
    () =>
      client.nr.decisions.create({
        model: 'typesafe/jev',
        input: 'hello',
        questions: {
          q: { type: 'choice', instructions: 'pick one', criteria: { only_one: 'desc' } },
        },
      }),
    nRouterConfigurationError,
  );
  assert.equal(called, 1);

  // Sending rubric with < 2 levels must fail before sending
  await assert.rejects(
    () =>
      client.nr.decisions.create({
        model: 'typesafe/jev',
        input: 'hello',
        questions: {
          q: { type: 'rubric', instructions: 'rate', criteria: ['only one'] },
        },
      }),
    nRouterConfigurationError,
  );
  assert.equal(called, 1);

  // Streaming on /v1/decisions must fail before sending
  await assert.rejects(
    () =>
      client.nr.decisions.create({
        model: 'typesafe/jev',
        input: 'hello',
        questions: { q: { type: 'noul', instructions: 'ok?' } },
        stream: true,
      } as any),
    nRouterConfigurationError,
  );
  assert.equal(called, 1);
});

test('client.nr.decisions.create() surfaces typed gateway guardrail refusal', async () => {
  const client = new nRouter({
    apiKey: TEST_KEY,
    fetch: async () =>
      jsonResponse(
        {
          error: {
            type: 'guardrail_blocked',
            code: 'guardrail_blocked',
            message: 'blocked by guardrail',
          },
        },
        400,
        { 'x-nr-request-id': 'req_dec_block', 'x-nr-guardrails': 'blocked' },
      ),
  });

  await assert.rejects(
    () =>
      client.nr.decisions.create({
        model: 'google/gemini-decision-1',
        input: 'sensitive payload',
        questions: { ok: { type: 'noul', instructions: 'allow?' } },
      }),
    (err: unknown) =>
      err instanceof nRouterGuardrailBlockedError && err.requestId === 'req_dec_block',
  );
});

// covers: INV-MODEL-SERVING-SURFACE — every local refusal in
// validateDecisionParams, one row per branch. The regex pins WHICH rule fired:
// a class-only assertion passes when an earlier branch refuses for another reason.
const VALID_NOUL = { q: { type: 'noul', instructions: 'ok?' } };
const manyOptions = (n: number) =>
  Object.fromEntries(Array.from({ length: n }, (_, i) => [`opt_${i}`, null]));
const manyLevels = (n: number) => Array.from({ length: n }, (_, i) => `level ${i}`);
const manyQuestions = (n: number) =>
  Object.fromEntries(Array.from({ length: n }, (_, i) => [`q_${i}`, VALID_NOUL.q]));
const asking = (q: unknown, key = 'q') => ({ model: 'm', input: 'hi', questions: { [key]: q } });

const REFUSED: ReadonlyArray<readonly [string, unknown, RegExp]> = [
  ['a non-object request', null, /requires a request object/],
  ['a blank model', { model: '  ', input: 'hi', questions: VALID_NOUL }, /non-empty `model`/],
  ['a blank input string', { model: 'm', input: ' ', questions: VALID_NOUL }, /`input` string must not be empty/],
  ['an empty input array', { model: 'm', input: [], questions: VALID_NOUL }, /`input` array must not be empty/],
  ['an empty state object', { model: 'm', state: {}, questions: VALID_NOUL }, /`state` object must not be empty/],
  ['a numeric input', { model: 'm', input: 7, questions: VALID_NOUL }, /`input` must be a non-empty string, object, or array/],
  ['array questions', { model: 'm', input: 'hi', questions: [] }, /requires a `questions` object/],
  ['zero questions', { model: 'm', input: 'hi', questions: {} }, /1\.\.=1000 entries \(got 0\)/],
  ['1001 questions', { model: 'm', input: 'hi', questions: manyQuestions(1001) }, /1\.\.=1000 entries \(got 1001\)/],
  ['an empty question key', asking(VALID_NOUL.q, ''), /must be 1\.\.=128 characters/],
  ['a 129-character question key', asking(VALID_NOUL.q, 'k'.repeat(129)), /must be 1\.\.=128 characters/],
  ['a non-object question', asking('ok?'), /'q' must be an object/],
  ['blank instructions', asking({ type: 'noul', instructions: ' ' }), /non-empty `instructions`/],
  ['an unknown question type', asking({ type: 'boolean', instructions: 'ok?' }), /unsupported type 'boolean'/],
  ['three noul criteria', asking({ type: 'noul', instructions: 'ok?', criteria: { a: '1', b: '2', c: '3' } }), /\(noul\) criteria/],
  ['array noul criteria', asking({ type: 'noul', instructions: 'ok?', criteria: ['a', 'b'] }), /\(noul\) criteria/],
  ['array choice criteria', asking({ type: 'choice', instructions: 'pick', criteria: ['a', 'b'] }), /\(choice\) requires a `criteria` object/],
  ['256 choice options', asking({ type: 'choice', instructions: 'pick', criteria: manyOptions(256) }), /2\.\.=255 criteria options \(got 256\)/],
  ['object rubric criteria', asking({ type: 'rubric', instructions: 'rate', criteria: { a: 'b' } }), /\(rubric\) requires a `criteria` array/],
  ['256 rubric levels', asking({ type: 'rubric', instructions: 'rate', criteria: manyLevels(256) }), /2\.\.=255 criteria levels \(got 256\)/],
  ['a blank rubric level', asking({ type: 'rubric', instructions: 'rate', criteria: ['low', ' '] }), /entries must be non-empty strings/],
  ['a one-level score alias', asking({ type: 'score', instructions: 'rate', criteria: ['low'] }), /\(score\) must define 2\.\.=255/],
];

for (const [label, params, message] of REFUSED) {
  test(`decisions.create() refuses ${label} before any network call`, async () => {
    let called = 0;
    const client = new nRouter({
      apiKey: TEST_KEY,
      fetch: async () => {
        called += 1;
        return jsonResponse({});
      },
    });
    await assert.rejects(
      () => client.nr.decisions.create(params as any),
      (err: unknown) =>
        err instanceof nRouterConfigurationError && message.test((err as Error).message),
    );
    assert.equal(called, 0);
  });
}

test('decisions.create() sends every optional field, the published maxima and the score alias unchanged', async () => {
  const bodies: Record<string, any>[] = [];
  const client = new nRouter({
    apiKey: TEST_KEY,
    fetch: async (_url: unknown, init: any) => {
      bodies.push(JSON.parse(Buffer.from(init.body).toString('utf8')));
      return jsonResponse({ id: 'dec_max', object: 'decision', model: 'm', answers: {}, usage: {} });
    },
  });
  const questions = {
    ['k'.repeat(128)]: {
      type: 'noul',
      instructions: 'ok?',
      criteria: { true: 'it is', false: 'it is not' },
    },
    nullable: { type: 'noul', instructions: 'ok?', criteria: null },
    pick: { type: 'choice', instructions: 'pick', criteria: manyOptions(255) },
    rate: { type: 'score', instructions: 'rate', criteria: manyLevels(255) },
  };
  await client.nr.decisions.create({
    // Typed fields win over `extra`; an extra field is still forwarded.
    extra: { model: 'spoofed', future_field: 1 },
    model: 'm',
    input: 'hi',
    questions,
    user: 'usr_1',
    metadata: { ticket: 'T-1' },
    nrouter_host: 'google',
    nrouter_guardrails: ['pii'],
  } as any);
  assert.deepEqual(bodies[0], {
    future_field: 1,
    model: 'm',
    input: 'hi',
    questions,
    user: 'usr_1',
    metadata: { ticket: 'T-1' },
    nrouter_host: 'google',
    nrouter_guardrails: ['pii'],
  });

  await client.nr.decisions.create({ model: 'm', input: 'hi', questions: manyQuestions(1000) } as any);
  assert.equal(Object.keys(bodies[1].questions).length, 1000);
});

// covers: 596aa06 — openai 7.x owns `client.decisions`; the nRouter wire lives on
// `nr.decisions` and `nrouterDecisions`, which must be the SAME instance.
test('nrouterDecisions aliases nr.decisions and never shadows the vendor resource', () => {
  const client = new nRouter({ apiKey: TEST_KEY, fetch: async () => jsonResponse({}) });
  assert.equal(client.nrouterDecisions, client.nr.decisions);
  assert.notEqual((client as any).decisions, client.nr.decisions);
});

// covers: INV-RETRY-TIMEOUT-FAILOVER — a billed decision POST is sent exactly once.
test('decisions.create() is never retried on a 503', async () => {
  let called = 0;
  const client = new nRouter({
    apiKey: TEST_KEY,
    fetch: async () => {
      called += 1;
      return jsonResponse({ error: { type: 'server_error', message: 'busy' } }, 503);
    },
  });
  await assert.rejects(() =>
    client.nr.decisions.create({ model: 'm', input: 'hi', questions: VALID_NOUL } as any),
  );
  assert.equal(called, 1);
});
