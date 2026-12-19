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
