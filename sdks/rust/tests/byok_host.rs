use nrouter::meta::{ResponseMeta, HEADER_NAMES};
use nrouter::options::{build_extra_body, validate_host, FeatureOptions};
use nrouter::redact_keys;
use serde_json::json;

#[test]
fn open_host_regex_accepts_google_and_future_hosts_and_rejects_bad_shapes() {
    for host in ["google", "azure", "deepinfra", "future-host_2"] {
        assert_eq!(validate_host(host).unwrap(), host);
        let extra = build_extra_body(&FeatureOptions {
            host: Some(host.to_string()),
            ..FeatureOptions::default()
        })
        .unwrap();
        assert_eq!(extra["nrouter_host"], json!(host));
        let client = nrouter::http::Client::new("sk-nrouter-test1234")
            .unwrap()
            .with_host(host)
            .unwrap();
        assert_eq!(client.host(), Some(host));
    }

    for bad in [
        "",
        "Google",
        " google",
        "google\r\n",
        "google\n",
        "-google",
        "_google",
        "google/v1",
        "go ogle",
    ] {
        assert!(validate_host(bad).is_err(), "expected {bad:?} to fail");
    }
}

#[test]
fn response_meta_parses_x_nr_host_and_declares_it() {
    assert!(HEADER_NAMES.contains(&"x-nr-host"));
    let meta = ResponseMeta::from_lookup(|name| match name {
        "x-nr-host" => Some("google".to_string()),
        "x-nr-cost-status" => Some("byok".to_string()),
        _ => None,
    });
    assert_eq!(meta.host.as_deref(), Some("google"));
    assert_eq!(meta.cost_status.as_deref(), Some("byok"));

    let empty = ResponseMeta::from_lookup(|_| None);
    assert_eq!(empty.host, None);
}

#[test]
fn redact_keys_masks_meta_llm_keys_standalone_and_in_bearer_idempotently() {
    let meta_key = "LLM|1234567890123456|AbCdEfGhIjKlMnOpQrStUvWxYz";
    let raw = format!("meta={meta_key} auth=Bearer {meta_key} key=sk-nrouter-SECRET123456");
    let redacted = redact_keys(&raw);

    for secret in [
        "1234567890123456",
        "AbCdEfGhIjKlMnOpQrStUvWxYz",
        "SECRET123456",
    ] {
        assert!(
            !redacted.contains(secret),
            "redact_keys leaked {secret}: {redacted}"
        );
    }
    assert!(
        redacted.contains("meta=LLM|***"),
        "missing LLM|***: {redacted}"
    );
    assert!(
        redacted.contains("auth=Bearer [REDACTED]"),
        "missing Bearer redaction: {redacted}"
    );
    assert_eq!(redact_keys(&redacted), redacted);
}
