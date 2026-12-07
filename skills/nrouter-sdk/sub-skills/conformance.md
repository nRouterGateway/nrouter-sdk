# nrouter-sdk sub-skill: conformance

The two contract instruments: the offline cross-SDK conformance gate and the live curl proof harness.

Parent skill: nrouter-sdk

## Source of truth

- `conformance/check_conformance.py` (+ its sub-gate modules `doc_wires`, `source_defaults`, `doc_header_count`, `client_timeouts`).
- `scripts/curl_health_checks/` — its `README.md` is authoritative.

## Conformance gate — the only cross-SDK check

```bash
python3 conformance/check_conformance.py --self-test   # prove it bites, FIRST
python3 conformance/check_conformance.py
```

Python 3 only — it greps SDK source text, so a missing toolchain never reads as a skipped pass. Enforces base URL, env name, key prefix, every header and error code, the route-ownership matrix (native helper or declared delegation seam per route × SDK), the coordinated version across manifests and JS/Rust lockfiles, the option-builder pin (sub-skill `request-options`), and sub-gates `doc_wires`, `source_defaults`, `doc_header_count`, `client_timeouts`.

**Green is necessary, never sufficient:** it cannot bind a code to its status, prove a header lands in the right field, see statuses outside the spec (502/504 — sub-skill `hardening`), or see the gateway. Behaviour needs a test in the SDK's own suite (sub-skill `testing`).

## Curl proof harness — what the wire actually answers

`scripts/curl_health_checks/` is the only contract proof in this repo. Commands from the repository root:

```bash
python3 scripts/curl_health_checks/run_all.py --self-test            # offline, proves checks bite
export NROUTER_API_KEY="sk-nrouter-..."
python3 scripts/curl_health_checks/run_all.py --route /messages --model <a model this key may use>
python3 scripts/curl_health_checks/run_all.py --quick                # sampled
python3 scripts/curl_health_checks/run_all.py --json > report.json   # stdout is one document
```

- Modules (`ls scripts/curl_health_checks/*_curl.py`) run standalone; `fallbacks_curl`, `guardrails_request_curl`, `cache_curl` pin the body options; `contract_curl` diffs the live wire against the spec.
- **Only `PASS` passes**; `NOT-CONFIGURED` / `NOT-EVALUATED` make the run PARTIAL, never release evidence.
- Key only from `NROUTER_API_KEY` (or `--api-key`, which leaks to history); no credentials-file fallback.
- Pass a `--route` (and `--fallback-model`) the key may use, or you test key policy, not the gateway.
