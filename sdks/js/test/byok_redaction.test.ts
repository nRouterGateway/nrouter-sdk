const { test } = require('node:test');
const assert = require('node:assert/strict');

const { redactKeys, nRouterError, formatNRouterError } = require('../dist/errors');

test('redactKeys masks Meta LLM|* keys standalone and in Bearer headers idempotently', () => {
  const metaKey = 'LLM|1234567890123456|AbCdEfGhIjKlMnOpQrStUvWxYz';
  const raw = `meta=${metaKey} auth=Bearer ${metaKey} key=sk-nrouter-SECRET123456`;
  const redacted = redactKeys(raw);

  assert.equal(redacted.includes('1234567890123456'), false, `leaked app id: ${redacted}`);
  assert.equal(redacted.includes('AbCdEfGhIjKlMnOpQrStUvWxYz'), false, `leaked secret: ${redacted}`);
  assert.equal(redacted.includes('SECRET123456'), false, `leaked nrouter key: ${redacted}`);
  assert.ok(redacted.includes('meta=LLM|***'), `expected LLM|*** in ${redacted}`);
  assert.ok(redacted.includes('key=sk-nrouter-***'), `expected sk-nrouter-*** in ${redacted}`);
  assert.equal(redactKeys(redacted), redacted, 'redactKeys must be idempotent');

  const err = new nRouterError(`upstream rejected ${metaKey}`, { status: 401 });
  assert.equal(err.message.includes('AbCdEfGhIjKlMnOpQrStUvWxYz'), false);
  assert.ok(err.message.includes('LLM|***'));
  assert.equal(formatNRouterError(err).includes('1234567890123456'), false);
});
