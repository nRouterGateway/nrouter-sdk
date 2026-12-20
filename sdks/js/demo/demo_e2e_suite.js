#!/usr/bin/env node
/**
 * nRouter TypeScript/Node.js SDK Demo E2E Certification Script
 */

const http = require('node:http');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const { nRouter, createMemory, promptTemplate, buildSamplingParams } = require('../dist/index');

async function main() {
  console.log('======================================================================');
  console.log('nRouter JS/TS SDK End-to-End Demo Certification');
  console.log('======================================================================');

  // 1. Local mock gateway server
  const server = http.createServer((req, res) => {
    let body = '';
    req.on('data', chunk => body += chunk);
    req.on('end', () => {
      const auth = req.headers['authorization'] || '';
      if (!auth.startsWith('Bearer sk-nrouter-')) {
        res.writeHead(401, {
          'content-type': 'application/json',
          'x-nr-request-id': 'req-demo-ts-auth-err',
        });
        res.end(JSON.stringify({ error: { message: 'unauthorized' } }));
        return;
      }

      const url = (req.url || '').split('?')[0];

      if (url === '/v1/decisions') {
        res.writeHead(200, {
          'content-type': 'application/json',
          'x-nr-request-id': 'req-demo-ts-dec-001',
          'x-nr-request-cost': '0.000018',
          'x-nr-cost-status': 'exact',
          'x-nr-model': 'typesafe/jev',
          'x-nr-host': 'typesafe',
          'x-nr-input-tokens': '24',
          'x-nr-output-tokens': '0',
          'x-nr-total-tokens': '24',
        });
        res.end(JSON.stringify({
          id: 'dec-demo-ts-001',
          object: 'decision',
          model: 'typesafe/jev',
          answers: {
            approve: { type: 'noul', probability: 0.92, confidence: 0.96 },
          },
          usage: { input_tokens: 24, output_tokens: 0, total_tokens: 24, cached_input_tokens: 0 },
        }));
        return;
      }

      if (url === '/v1/embeddings') {
        res.writeHead(200, {
          'content-type': 'application/json',
          'x-nr-request-id': 'req-demo-ts-emb-001',
          'x-nr-request-cost': '0.000002',
          'x-nr-cost-status': 'exact',
          'x-nr-model': 'openai/text-embedding-3-small',
          'x-nr-host': 'openai',
          'x-nr-input-tokens': '8',
          'x-nr-output-tokens': '0',
          'x-nr-total-tokens': '8',
        });
        res.end(JSON.stringify({
          object: 'list',
          model: 'openai/text-embedding-3-small',
          data: [{ object: 'embedding', index: 0, embedding: [0.012, -0.034, 0.056] }],
          usage: { prompt_tokens: 8, total_tokens: 8 },
        }));
        return;
      }

      res.writeHead(200, {
        'content-type': 'application/json',
        'x-nr-request-id': 'req-demo-ts-001',
        'x-nr-request-cost': '0.003120',
        'x-nr-cost-status': 'exact',
        'x-nr-model': 'claude-sonnet-4-6',
        'x-nr-input-tokens': '55',
        'x-nr-output-tokens': '25',
        'x-nr-total-tokens': '80',
        'x-nr-response-cache': 'miss',
      });

      res.end(JSON.stringify({
        id: 'chatcmpl-demo-ts-001',
        choices: [
          {
            message: {
              role: 'assistant',
              content: 'Hello from TypeScript SDK demo!',
            },
          },
        ],
        usage: { prompt_tokens: 55, completion_tokens: 25, total_tokens: 80 },
      }));
    });
  });

  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const port = server.address().port;
  const baseUrl = `http://127.0.0.1:${port}/v1`;
  const demoKey = 'sk-nrouter-demo0000000000000000000000000000000000';

  console.log('\n[1/3] Initializing TypeScript client...');
  console.log(`      Endpoint : ${baseUrl}`);

  const client = new nRouter({
    apiKey: demoKey,
    baseURL: baseUrl,
  });

  console.log('\n[2/3] Calling client.nr.chat() with prompt template and sampling...');
  const promptSel = promptTemplate('support-bot', { email: 'demo@example.com' });
  const sampling = buildSamplingParams({
    model: 'claude-sonnet-4-6',
    temperature: 0.7,
    top_p: 0.8,
    advanced: true,
  });

  const response = await client.nr.chat({
    model: 'claude-sonnet-4-6',
    messages: [{ role: 'user', content: 'Demo test query' }],
    promptTemplateId: promptSel.templateId,
    promptVariables: promptSel.variables,
    ...sampling,
  });

  const content = response.body?.choices?.[0]?.message?.content || '';
  console.log(`      Response : "${content}"`);
  console.log('\n[3/5] Validating chat response metadata...');
  console.log(`      Request ID : ${response.meta.requestId}`);
  console.log(`      Cost USD   : $${response.meta.cost} (${response.meta.costStatus})`);
  console.log(`      Tokens     : ${response.meta.inputTokens} in / ${response.meta.outputTokens} out (Total: ${response.meta.totalTokens})`);

  assert.equal(response.meta.requestId, 'req-demo-ts-001');
  assert.equal(response.meta.cost, 0.00312);
  assert.equal(response.meta.totalTokens, 80);

  console.log('\n[4/5] Calling client.nr.decisions.create() (POST /v1/decisions)...');
  const decision = await client.nr.decisions.create({
    model: 'typesafe/jev',
    input: 'Order total $42 from established verified account.',
    questions: {
      approve: { type: 'noul', instructions: 'Approve this order automatically?' },
    },
  });
  assert.equal(decision.meta.requestId, 'req-demo-ts-dec-001');
  assert.equal(decision.meta.costStatus, 'exact');
  assert.equal(decision.meta.cost, 0.000018);
  assert.equal(decision.body.answers.approve.type, 'noul');

  console.log('\n[5/5] Calling client.nr.media.embeddings() (POST /v1/embeddings)...');
  const embedding = await client.nr.media.embeddings({
    model: 'openai/text-embedding-3-small',
    input: 'nRouter cross-modality embedding check',
  });
  assert.equal(embedding.meta.requestId, 'req-demo-ts-emb-001');
  assert.equal(embedding.meta.costStatus, 'exact');
  assert.equal(embedding.meta.cost, 0.000002);
  assert.equal(embedding.body.data[0].embedding.length, 3);

  const mem = createMemory();
  await mem.add({ role: 'user', content: 'Demo prompt' });
  const msgs = await mem.messages();
  assert.equal(msgs.length, 1);

  server.close();

  console.log('\n======================================================================');
  console.log('Result: PASS (TypeScript demo execution verified)');
  console.log('======================================================================');
}

main().catch(err => {
  console.error(err);
  process.exit(1);
});
