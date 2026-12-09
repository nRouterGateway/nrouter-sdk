// Typed in-band stream errors on the INHERITED OpenAI resources.
//
// `nr.stream()` already turns a terminal `event: error` frame into a typed
// nRouter error. The same gateway stream is reachable through the inherited
// `client.chat.completions.create({ stream: true })` and
// `client.responses.create({ stream: true })`, where the vendor stream raised a
// bare `OpenAI.APIError` with no status and no request id, so
// `catch (e) { if (e instanceof nRouterGuardrailBlockedError) … }` never fired
// on a guardrail cut (covers: SDK-12, SDK-30).

const { test } = require('node:test');
const assert = require('node:assert/strict');

const { nRouter } = require('../dist/index');
const {
  nRouterError,
  nRouterGuardrailBlockedError,
  nRouterRequestError,
  isRetryable,
} = require('../dist/errors');

const TEST_KEY = 'sk-nrouter-' + 'test0000000000000abcd';

const BLOCKED =
  'data: {"id":"c1","object":"chat.completion.chunk","choices":[{"index":0,"delta":{"content":"Hel"}}]}\n\n' +
  'event: error\ndata: {"error":{"code":"guardrail_blocked","message":"output withheld by a guardrail","type":"guardrail_blocked"}}\n\n';

const MISCONFIGURED =
  'event: error\ndata: {"error":{"type":"guardrail_misconfigured","message":"guardrail rule 7f9c2a1e-0000-4000-8000-000000000001 is misconfigured; fix it in the dashboard"}}\n\n';

function client(payload: string, requestId: string) {
  return new nRouter({
    apiKey: TEST_KEY,
    baseURL: 'http://localhost:4000/v1',
    fetch: async () =>
      new Response(payload, {
        status: 200,
        headers: {
          'content-type': 'text/event-stream',
          'x-nr-request-id': requestId,
          'x-nr-guardrails': 'blocked',
        },
      }),
  });
}

async function drain(stream: AsyncIterable<unknown>): Promise<unknown> {
  try {
    for await (const _ of stream) {
      // consume
    }
  } catch (err) {
    return err;
  }
  assert.fail('expected the stream to fail');
}

const ROUTES: [string, (c: any) => any][] = [
  [
    'chat.completions.create',
    (c) =>
      c.chat.completions.create({
        model: 'nrouter/auto',
        messages: [{ role: 'user', content: 'hi' }],
        stream: true,
      }),
  ],
  ['responses.create', (c) => c.responses.create({ model: 'nrouter/auto', input: 'hi', stream: true })],
];

for (const [name, call] of ROUTES) {
  test(`${name}({ stream: true }): a guardrail cut frame raises nRouterGuardrailBlockedError`, async () => {
    const err: any = await drain(await call(client(BLOCKED, 'req_inherited_cut')));
    assert.ok(err instanceof nRouterGuardrailBlockedError, `expected a typed guardrail error, got ${err}`);
    assert.equal(err.code, 'guardrail_blocked');
    assert.equal(err.requestId, 'req_inherited_cut');
    assert.equal(err.status, 200);
    assert.equal(isRetryable(err), false);
  });

  test(`${name}({ stream: true }).withResponse(): the cut is typed too`, async () => {
    const { data } = await call(client(BLOCKED, 'req_inherited_with_response')).withResponse();
    const err: any = await drain(data);
    assert.ok(err instanceof nRouterGuardrailBlockedError, `expected a typed guardrail error, got ${err}`);
    assert.equal(err.requestId, 'req_inherited_with_response');
  });
}

test('chat.completions.create({ stream: true }): a type-only guardrail_misconfigured frame is a request error', async () => {
  const err: any = await drain(
    await ROUTES[0][1](client(MISCONFIGURED, 'req_inherited_misconfigured')),
  );
  assert.ok(err instanceof nRouterError, `expected an nRouterError, got ${err}`);
  assert.ok(err instanceof nRouterRequestError);
  assert.ok(!(err instanceof nRouterGuardrailBlockedError));
  assert.equal(err.code, 'guardrail_misconfigured');
  assert.equal(err.requestId, 'req_inherited_misconfigured');
  assert.equal(isRetryable(err), false);
});

test('chat.completions.create({ stream: true }): a clean stream is untouched', async () => {
  const payload =
    'data: {"id":"c1","object":"chat.completion.chunk","choices":[{"index":0,"delta":{"content":"Hi"}}]}\n\n' +
    'data: [DONE]\n\n';
  const stream = await ROUTES[0][1](client(payload, 'req_clean'));
  const chunks: any[] = [];
  for await (const chunk of stream) chunks.push(chunk);
  assert.equal(chunks.length, 1);
  assert.equal(chunks[0].choices[0].delta.content, 'Hi');
});
