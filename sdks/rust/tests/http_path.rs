//! Request-path tests against a one-shot server built from `std::net`.
//!
//! No mock-server crate on purpose: a dev-dependency here would be a build cost
//! on every consumer's `cargo test` for behaviour a 40-line listener covers.

use std::io::{Read, Write};
use std::net::TcpListener;
use std::sync::mpsc;
use std::thread;

use nrouter::{http::Client, NRouterError};
use serde_json::json;

/// Serve exactly one request, return what the client sent.
///
/// The captured request is returned through a channel rather than a shared
/// mutex so a test cannot read it before the server has finished writing.
fn serve_once(status: u16, content_type: &str, body: &str) -> (String, mpsc::Receiver<String>) {
    serve_once_with_headers(status, content_type, body, "")
}

fn serve_once_with_headers(
    status: u16,
    content_type: &str,
    body: &str,
    extra_headers: &str,
) -> (String, mpsc::Receiver<String>) {
    let listener = TcpListener::bind("127.0.0.1:0").expect("bind");
    let addr = listener.local_addr().expect("addr");
    let (tx, rx) = mpsc::channel();
    let response = format!(
        "HTTP/1.1 {status} OK\r\nContent-Type: {content_type}\r\nContent-Length: {}\r\n\
         x-nr-request-id: req_42\r\nx-nr-request-cost: 0.00042\r\nx-nr-cost-status: exact\r\n\
         {extra_headers}Connection: close\r\n\r\n{body}",
        body.len()
    );

    thread::spawn(move || {
        if let Ok((mut stream, _)) = listener.accept() {
            // Read until the whole request is in hand. A single read() takes
            // only the first TCP segment, so a multipart body split across
            // segments would be captured half-formed — the assertions would
            // flake, and replying early can reset the connection while the
            // client is still writing.
            let mut raw: Vec<u8> = Vec::new();
            let mut chunk = [0u8; 8192];
            loop {
                let n = match stream.read(&mut chunk) {
                    Ok(0) | Err(_) => break,
                    Ok(n) => n,
                };
                raw.extend_from_slice(&chunk[..n]);

                // Headers complete?
                let Some(head_end) = find(&raw, b"\r\n\r\n") else {
                    continue;
                };
                let head = String::from_utf8_lossy(&raw[..head_end]).to_lowercase();
                let want: usize = head
                    .lines()
                    .find_map(|l| l.strip_prefix("content-length:"))
                    .and_then(|v| v.trim().parse().ok())
                    .unwrap_or(0);
                if raw.len() >= head_end + 4 + want {
                    break;
                }
            }

            let _ = tx.send(String::from_utf8_lossy(&raw).to_string());
            let _ = stream.write_all(response.as_bytes());
            let _ = stream.flush();
        }
    });

    (format!("http://{addr}/v1"), rx)
}

/// First index of `needle` in `haystack`.
fn find(haystack: &[u8], needle: &[u8]) -> Option<usize> {
    haystack
        .windows(needle.len())
        .position(|window| window == needle)
}

fn client(base: &str) -> Client {
    Client::new("sk-nrouter-test")
        .expect("client")
        .with_base_url(base)
}

#[tokio::test]
async fn a_call_carries_the_key_and_returns_the_gateway_metadata() {
    let (base, rx) = serve_once(200, "application/json", r#"{"choices":[]}"#);
    let out = client(&base)
        .chat_completions(&json!({"model": "claude-sonnet-4-5"}))
        .await
        .expect("ok");

    let sent = rx.recv().expect("request");
    assert!(sent.contains("POST /v1/chat/completions"), "{sent}");
    assert!(
        sent.contains("authorization: Bearer sk-nrouter-test"),
        "{sent}"
    );
    assert_eq!(out.meta.request_id.as_deref(), Some("req_42"));
    assert_eq!(out.meta.cost, Some(0.00042));
    assert!(out.meta.is_priced());
}

#[tokio::test]
async fn repeated_failure_cooldown_preserves_the_429_and_retry_after() {
    let message =
        "Repeated failed requests are paused for 60 seconds. Fix the request before retrying.";
    let body = json!({
        "error": {
            "type": "rate_limit_exceeded",
            "code": "repeated_failed_request",
            "message": message,
        }
    })
    .to_string();
    let headers = "Retry-After: 60\r\nx-nr-limit-source: repeated_failure\r\n";

    for streaming in [false, true] {
        let (base, received) = serve_once_with_headers(429, "application/json", &body, headers);
        let client = client(&base);
        let request = json!({"model": "test-model", "messages": []});
        let refused = if streaming {
            client.chat_completions_stream(&request).await.err()
        } else {
            client.chat_completions(&request).await.err()
        };
        let Some(NRouterError::RateLimit(error)) = &refused else {
            panic!("expected a rate-limit error with streaming={streaming}, got {refused:?}");
        };
        assert_eq!(error.status, Some(429));
        assert_eq!(error.code.as_deref(), Some("repeated_failed_request"));
        assert_eq!(error.message, message);
        assert_eq!(error.limit_source.as_deref(), Some("repeated_failure"));
        assert_eq!(error.retry_after, Some(60));
        assert!(!refused.unwrap().is_retryable());
        assert!(received
            .recv()
            .unwrap()
            .starts_with("POST /v1/chat/completions "));
    }
}

#[tokio::test]
async fn messages_stream_yields_anthropic_delta_and_forces_stream_true() {
    let body = concat!(
        "event: content_block_delta\n",
        "data: {\"type\":\"content_block_delta\",\"delta\":{\"type\":\"text_delta\",\"text\":\"Claude\"}}\n\n",
        "event: message_stop\n",
        "data: {\"type\":\"message_stop\"}\n\n"
    );
    let (base, rx) = serve_once(200, "text/event-stream", body);
    let original = json!({"model": "claude"});
    let mut stream = client(&base)
        .messages_stream(&original)
        .await
        .expect("open stream");
    assert_eq!(stream.meta.request_id.as_deref(), Some("req_42"));
    let mut text = String::new();
    while let Some(chunk) = stream.next().await.expect("stream frame") {
        text.push_str(&chunk.delta);
    }
    assert_eq!(text, "Claude");
    assert!(original.get("stream").is_none(), "caller body was mutated");
    let sent = rx.recv().expect("request");
    assert!(sent.contains("POST /v1/messages"), "{sent}");
    assert!(sent.contains("\"stream\":true"), "{sent}");
}

// covers: SDK-10, SDK-12
#[tokio::test]
async fn stream_guardrail_event_is_a_typed_failure() {
    let body = concat!(
        "event: error\n",
        "data: {\"error\":{\"type\":\"guardrail_blocked\",\"message\":\"the response was withheld by an output guardrail\"}}\n\n"
    );
    let (base, _rx) = serve_once(200, "text/event-stream", body);
    let mut stream = client(&base)
        .messages_stream(&json!({}))
        .await
        .expect("open stream");
    let err = stream.next().await.expect_err("must refuse");
    assert!(matches!(err, NRouterError::GuardrailBlocked(_)), "{err:?}");
    assert_eq!(
        err.body().and_then(|b| b.request_id.as_deref()),
        Some("req_42")
    );
}

// covers: SDK-10, SDK-12
#[tokio::test]
async fn chat_stream_cut_after_a_delta_raises_the_typed_guardrail_error() {
    // spec errors.guardrail_blocked.detection.streaming, in the exact terminal
    // frame shape: a delta was already relayed, then a blank-line-led
    // `event: error` whose data carries a top-level `"type":"error"` beside the
    // OpenAI-shaped `error` object (with `code`). No `[DONE]` follows.
    let body = concat!(
        "data: {\"choices\":[{\"index\":0,\"delta\":{\"content\":\"hi\"}}]}\n\n",
        "\n\nevent: error\n",
        "data: {\"type\":\"error\",\"error\":{\"type\":\"guardrail_blocked\",",
        "\"message\":\"the response was withheld by an output guardrail\",",
        "\"code\":\"guardrail_blocked\"}}\n\n"
    );
    let (base, _rx) = serve_once(200, "text/event-stream", body);
    let mut stream = client(&base)
        .chat_completions_stream(&json!({"model": "m", "messages": []}))
        .await
        .expect("open stream");
    let first = stream
        .next()
        .await
        .expect("the relayed delta")
        .expect("a chunk before the cut");
    assert_eq!(first.delta, "hi");
    let err = stream
        .next()
        .await
        .expect_err("the cut must not read as a clean end");
    assert!(matches!(err, NRouterError::GuardrailBlocked(_)), "{err:?}");
    assert!(!err.is_retryable());
}

// covers: spec errors.guardrail_misconfigured — a type-only stream error frame
// keeps the code and types as a non-retryable request error.
#[tokio::test]
async fn stream_type_only_guardrail_misconfigured_frame_is_a_request_error() {
    let body = concat!(
        "event: error\n",
        "data: {\"error\":{\"type\":\"guardrail_misconfigured\",",
        "\"message\":\"guardrail rule 7f9c2a1e-0000-4000-8000-000000000001 is misconfigured; fix it in the dashboard\"}}\n\n"
    );
    let (base, _rx) = serve_once(200, "text/event-stream", body);
    let mut stream = client(&base)
        .chat_completions_stream(&json!({"model": "nrouter/auto", "messages": []}))
        .await
        .expect("open stream");
    let err = stream.next().await.expect_err("must refuse");
    assert!(matches!(err, NRouterError::Request(_)), "{err:?}");
    assert_eq!(
        err.body().and_then(|b| b.code.as_deref()),
        Some("guardrail_misconfigured")
    );
    assert_eq!(
        err.body().and_then(|b| b.request_id.as_deref()),
        Some("req_42")
    );
    assert!(!err.is_retryable());
}

// covers: spec errors.model_not_on_key_host / errors.host_not_allowed_for_key —
// a key whose default host is in `only` mode is refused 403 before any provider
// call ($0); the code and status survive, like the model_denied_by_* refusals.
#[tokio::test]
async fn key_only_host_refusals_keep_code_and_403_status() {
    for code in ["model_not_on_key_host", "host_not_allowed_for_key"] {
        let body = format!(
            r#"{{"error":{{"type":"permission_error","message":"refused by key host","code":"{code}"}}}}"#
        );
        let (base, _rx) = serve_once(403, "application/json", &body);
        let err = client(&base)
            .chat_completions(&json!({"model": "m", "messages": []}))
            .await
            .expect_err("must refuse");
        assert!(matches!(err, NRouterError::Other(_)), "{code}: {err:?}");
        assert_eq!(err.body().and_then(|b| b.code.as_deref()), Some(code));
        assert_eq!(err.body().and_then(|b| b.status), Some(403));
        assert!(!err.is_retryable(), "{code} must not be retryable");
    }
}

// A type-only stream error frame naming a key-host refusal keeps the code.
#[tokio::test]
async fn stream_type_only_key_host_frames_keep_the_code() {
    for code in ["model_not_on_key_host", "host_not_allowed_for_key"] {
        let body = format!(
            "event: error\ndata: {{\"error\":{{\"type\":\"{code}\",\"message\":\"refused by key host\"}}}}\n\n"
        );
        let (base, _rx) = serve_once(200, "text/event-stream", &body);
        let mut stream = client(&base)
            .chat_completions_stream(&json!({"model": "m", "messages": []}))
            .await
            .expect("open stream");
        let err = stream.next().await.expect_err("must refuse");
        assert!(matches!(err, NRouterError::Other(_)), "{code}: {err:?}");
        assert_eq!(err.body().and_then(|b| b.code.as_deref()), Some(code));
        assert!(!err.is_retryable(), "{code} must not be retryable");
    }
}

// covers: spec errors.model_unavailable_in_region and its three siblings — a
// type-only stream error frame keeps the code and types as RegionUnavailable,
// never retryable. `is_known_error_code` must list all four, or the frame
// loses its code and falls to Other.
#[tokio::test]
async fn stream_type_only_region_frames_keep_their_variant() {
    for code in [
        "model_unavailable_in_region",
        "model_unavailable_for_organization",
        "organization_details_required",
        "nrouter_unavailable_in_region",
    ] {
        let body = format!(
            "event: error\ndata: {{\"error\":{{\"type\":\"{code}\",\"message\":\"not available here\"}}}}\n\n"
        );
        let (base, _rx) = serve_once(200, "text/event-stream", &body);
        let mut stream = client(&base)
            .chat_completions_stream(&json!({"model": "m", "messages": []}))
            .await
            .expect("open stream");
        let err = stream.next().await.expect_err("must refuse");
        assert!(
            matches!(err, NRouterError::RegionUnavailable(_)),
            "{code}: {err:?}"
        );
        assert_eq!(err.body().and_then(|b| b.code.as_deref()), Some(code));
        assert!(!err.is_retryable(), "{code} must not be retryable");
    }
}

// The four recorded 403 refusals every SDK shares, over the real HTTP path.
#[tokio::test]
async fn region_refusals_from_the_shared_fixture_keep_code_and_403() {
    let raw = std::fs::read_to_string(concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/../../conformance/fixtures/region-refusals.json"
    ))
    .expect("shared fixture");
    let fixture: serde_json::Value = serde_json::from_str(&raw).expect("fixture json");
    let refusals = fixture["refusals"].as_array().expect("refusals");
    assert_eq!(refusals.len(), 4);
    for refusal in refusals {
        let code = refusal["body"]["error"]["code"].as_str().expect("code");
        let (base, _rx) = serve_once(403, "application/json", &refusal["body"].to_string());
        let err = client(&base)
            .chat_completions(&json!({"model": "m", "messages": []}))
            .await
            .expect_err("must refuse");
        assert!(
            matches!(err, NRouterError::RegionUnavailable(_)),
            "{code}: {err:?}"
        );
        assert_eq!(err.body().and_then(|b| b.code.as_deref()), Some(code));
        assert_eq!(err.body().and_then(|b| b.status), Some(403));
        assert!(!err.is_retryable(), "{code} must not be retryable");
        assert!(
            nrouter::format_error(&err).contains("[region_unavailable]"),
            "{code}"
        );
    }
}

#[tokio::test]
async fn stream_handles_keepalive_cr_boundaries_and_trailing_event() {
    let body = concat!(
        ": keep-alive\r\r",
        "data: ping\r\r",
        "data: {\"choices\":[{\"delta\":{\"content\":\"  def foo():\"}}]}\n\n",
        "data: [DONE]"
    );
    let (base, _rx) = serve_once(200, "text/event-stream", body);
    let mut stream = client(&base)
        .chat_completions_stream(&json!({}))
        .await
        .expect("open stream");
    let chunk = stream.next().await.expect("ok").expect("chunk");
    assert_eq!(chunk.delta, "  def foo():");
    let term = stream.next().await.expect("ok");
    assert!(term.is_none());
}

#[tokio::test]
async fn a_non_json_2xx_refuses_rather_than_reporting_an_empty_success() {
    // /v1/audio/speech returns audio. Parsed as JSON it becomes Null — the
    // caller is BILLED and receives nothing, while the call reports 200.
    let (base, _rx) = serve_once(200, "audio/mpeg", "ID3binary-audio");
    let err = client(&base)
        .post("/audio/speech", &json!({}))
        .await
        .expect_err("must refuse");
    match err {
        NRouterError::Transport(m) => assert!(m.contains("bytes()"), "{m}"),
        other => panic!("expected Transport, got {other:?}"),
    }
}

#[tokio::test]
async fn a_malformed_json_2xx_is_a_failure_not_an_empty_success() {
    let (base, _rx) = serve_once(200, "application/json", r#"{"choices":[{"#);
    let err = client(&base)
        .chat_completions(&json!({}))
        .await
        .expect_err("must refuse");
    match err {
        NRouterError::Transport(m) => assert!(m.contains("billed"), "{m}"),
        other => panic!("expected Transport, got {other:?}"),
    }
}

#[tokio::test]
async fn bytes_returns_the_raw_body_a_non_json_endpoint_sent() {
    let (base, _rx) = serve_once(200, "audio/mpeg", "binary-audio");
    let out = client(&base)
        .bytes("POST", "/audio/speech", Some(&json!({})))
        .await
        .expect("ok");
    assert_eq!(String::from_utf8_lossy(&out.body), "binary-audio");
    assert_eq!(out.meta.request_id.as_deref(), Some("req_42"));
}

#[tokio::test]
async fn audio_transcriptions_sends_multipart_with_a_named_file_part() {
    // The gateway requires multipart/form-data with a binary `file` here; sent
    // as JSON the endpoint is unreachable.
    let (base, rx) = serve_once(200, "application/json", r#"{"text":"hello"}"#);
    let out = client(&base)
        .audio_transcriptions(
            b"fake-audio".to_vec(),
            "speech.mp3",
            &[("model", "whisper-1")],
        )
        .await
        .expect("ok");

    let sent = rx.recv().expect("request");
    assert!(sent.contains("multipart/form-data"), "{sent}");
    assert!(sent.contains(r#"name="file""#), "no file part: {sent}");
    // The extension is load-bearing: providers pick their decoder from it.
    assert!(sent.contains("speech.mp3"), "file name not sent: {sent}");
    assert!(sent.contains(r#"name="model""#), "no model field: {sent}");
    assert_eq!(out.body["text"], "hello");
}

#[tokio::test]
async fn named_helpers_cover_every_remaining_gateway_operation() {
    macro_rules! assert_body_call {
        ($method:ident, $expected:literal) => {{
            let (base, rx) = serve_once(200, "application/json", r#"{}"#);
            client(&base).$method(&json!({})).await.expect("ok");
            let sent = rx.recv().expect("request");
            assert!(sent.contains($expected), "{sent}");
        }};
    }

    macro_rules! assert_id_call {
        ($method:ident, $id:literal, $expected:literal) => {{
            let (base, rx) = serve_once(200, "application/json", r#"{}"#);
            client(&base).$method($id).await.expect("ok");
            let sent = rx.recv().expect("request");
            assert!(sent.contains($expected), "{sent}");
        }};
    }

    assert_body_call!(completions, "POST /v1/completions");
    assert_body_call!(decisions, "POST /v1/decisions");
    assert_body_call!(images_generations, "POST /v1/images/generations");
    assert_body_call!(count_tokens, "POST /v1/messages/count_tokens");
    assert_id_call!(
        model,
        "provider/model one",
        "GET /v1/models/provider/model%20one"
    );
    assert_body_call!(create_video, "POST /v1/videos");
    assert_id_call!(retrieve_video, "video/one", "GET /v1/videos/video%2Fone");

    let (base, rx) = serve_once(200, "audio/mpeg", "audio");
    client(&base)
        .audio_speech(&json!({}))
        .await
        .expect("audio speech");
    assert!(rx
        .recv()
        .expect("request")
        .contains("POST /v1/audio/speech"));

    let (base, rx) = serve_once(200, "video/mp4", "video");
    client(&base)
        .download_video_content("video/one")
        .await
        .expect("video content");
    assert!(rx
        .recv()
        .expect("request")
        .contains("GET /v1/videos/video%2Fone/content"));
}

#[tokio::test]
async fn model_id_rejects_traversal_and_injection_before_network_io() {
    let dead_listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let dead_addr = dead_listener.local_addr().unwrap();
    drop(dead_listener);
    let c = client(&format!("http://{dead_addr}/v1"));

    for bad in [
        "",
        "  ",
        ".",
        "..",
        "/openai/gpt-5.4-nano",
        "openai/gpt-5.4-nano/",
        "openai//gpt-5.4-nano",
        "openai/ /gpt-5.4-nano",
        "openai/../secret",
        "openai/%2e%2e/admin",
        "openai/%2E%2E/admin",
        "%2e",
        "%2e%2e",
        "openai/%2f/admin",
        "openai%2f..%2fadmin",
        "openai\\secret",
        "openai/%5c../admin",
        "openai/gpt?x=1",
        "openai/gpt%3Fx=1",
        "openai/gpt#frag",
        "openai/gpt%23frag",
        "openai/gpt\n",
        "openai/gpt\x00",
        "openai/gpt%00",
        "openai/gpt\x7f",
    ] {
        let err = c.model(bad).await.unwrap_err();
        assert!(
            matches!(err, NRouterError::Configuration(_)),
            "expected Configuration error for {bad:?}, got {err:?}"
        );
    }

    let (base1, rx1) = serve_once(200, "application/json", r#"{"id":"gpt-5.4-nano"}"#);
    client(&base1).model("gpt-5.4-nano").await.expect("single");
    assert!(rx1.recv().unwrap().contains("GET /v1/models/gpt-5.4-nano"));

    let (base2, rx2) = serve_once(200, "application/json", r#"{"id":"openai/gpt-5.4-nano"}"#);
    client(&base2)
        .model("openai/gpt-5.4-nano")
        .await
        .expect("qualified");
    assert!(rx2
        .recv()
        .unwrap()
        .contains("GET /v1/models/openai/gpt-5.4-nano"));
}

// covers: SDK-10
#[tokio::test]
async fn a_codeless_guardrail_400_raises_the_guardrail_variant() {
    // Byte-for-byte the gateway's real envelope: type + message, NO code.
    let (base, _rx) = serve_once(
        400,
        "application/json",
        r#"{"error":{"type":"gateway_error","message":"blocked by guardrail 'pii'"}}"#,
    );
    let err = client(&base)
        .chat_completions(&json!({}))
        .await
        .expect_err("must refuse");
    assert!(
        matches!(err, NRouterError::GuardrailBlocked(_)),
        "got {err:?}"
    );
    assert!(!err.is_retryable());
}

// --- transport deadlines ----------------------------------------------------
//
// `reqwest::Client::new()` sets no timeout of any kind, so a gateway that
// accepts the connection and then goes silent hangs the caller forever. These
// pin the replacement: the between-bytes deadline fires, a long body is NOT cut
// by it (which is what a whole-request `.timeout()` would do to SSE and to
// `GET /videos/{id}/content`), and `with_http_client` still wins outright.

/// Read one whole HTTP request off the socket — headers, then `Content-Length`
/// bytes. A single `read()` takes only the first segment, and replying early
/// can reset the connection while the client is still writing.
fn read_full_request(stream: &mut std::net::TcpStream) -> Vec<u8> {
    let mut raw: Vec<u8> = Vec::new();
    let mut chunk = [0u8; 8192];
    loop {
        let n = match stream.read(&mut chunk) {
            Ok(0) | Err(_) => break,
            Ok(n) => n,
        };
        raw.extend_from_slice(&chunk[..n]);
        let Some(head_end) = find(&raw, b"\r\n\r\n") else {
            continue;
        };
        let head = String::from_utf8_lossy(&raw[..head_end]).to_lowercase();
        let want: usize = head
            .lines()
            .find_map(|l| l.strip_prefix("content-length:"))
            .and_then(|v| v.trim().parse().ok())
            .unwrap_or(0);
        if raw.len() >= head_end + 4 + want {
            break;
        }
    }
    raw
}

/// A gateway that accepted the connection and then said nothing.
fn serve_after_silence(silence: std::time::Duration) -> String {
    let listener = TcpListener::bind("127.0.0.1:0").expect("bind");
    let addr = listener.local_addr().expect("addr");
    thread::spawn(move || {
        if let Ok((mut stream, _)) = listener.accept() {
            let _ = read_full_request(&mut stream);
            thread::sleep(silence);
            let _ = stream.write_all(
                b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 2\r\n\
                  Connection: close\r\n\r\n{}",
            );
            let _ = stream.flush();
        }
    });
    format!("http://{addr}/v1")
}

/// Headers immediately, then a body that trickles: each gap is short, the TOTAL
/// is long. Exactly the shape of a stream and of a large download.
fn serve_dribbled_body(chunks: usize, gap: std::time::Duration) -> String {
    let listener = TcpListener::bind("127.0.0.1:0").expect("bind");
    let addr = listener.local_addr().expect("addr");
    thread::spawn(move || {
        if let Ok((mut stream, _)) = listener.accept() {
            let _ = read_full_request(&mut stream);
            let head = format!(
                "HTTP/1.1 200 OK\r\nContent-Type: video/mp4\r\nContent-Length: {chunks}\r\n\
                 x-nr-request-id: req_42\r\nConnection: close\r\n\r\n"
            );
            let _ = stream.write_all(head.as_bytes());
            let _ = stream.flush();
            for _ in 0..chunks {
                thread::sleep(gap);
                let _ = stream.write_all(b"x");
                let _ = stream.flush();
            }
        }
    });
    format!("http://{addr}/v1")
}

#[tokio::test]
async fn a_gateway_that_says_nothing_is_cut_at_the_read_timeout() {
    let base = serve_after_silence(std::time::Duration::from_secs(5));
    // The shipped constructor, one deadline shortened — so this proves the real
    // mechanism rather than a test-only lookalike.
    let http = Client::http_client_with(
        Client::DEFAULT_CONNECT_TIMEOUT,
        std::time::Duration::from_millis(150),
    )
    .expect("client");
    let client = Client::new("sk-nrouter-test")
        .expect("client")
        .with_base_url(&base)
        .with_http_client(http);

    let started = std::time::Instant::now();
    let err = client
        .chat_completions(&json!({"model": "claude"}))
        .await
        .expect_err("a silent gateway must not hang the caller");
    let elapsed = started.elapsed();

    assert!(
        matches!(err, NRouterError::Transport(_)),
        "want a transport failure, got {err:?}"
    );
    assert!(
        elapsed < std::time::Duration::from_secs(3),
        "waited {elapsed:?}; the read deadline never fired"
    );
}

#[tokio::test]
async fn a_body_slower_in_total_than_the_read_timeout_is_not_cut() {
    // Eight 80 ms gaps = ~640 ms of body against a 300 ms BETWEEN-BYTES
    // deadline. It completes only because no whole-request `.timeout()` is set:
    // one of 300 ms would sever it, already billed.
    const CHUNKS: usize = 8;
    let base = serve_dribbled_body(CHUNKS, std::time::Duration::from_millis(80));
    let http = Client::http_client_with(
        Client::DEFAULT_CONNECT_TIMEOUT,
        std::time::Duration::from_millis(300),
    )
    .expect("client");
    let client = Client::new("sk-nrouter-test")
        .expect("client")
        .with_base_url(&base)
        .with_http_client(http);

    let out = client
        .bytes("GET", "/videos/v_1/content", None)
        .await
        .expect("a trickling download must not be cut");
    assert_eq!(
        String::from_utf8_lossy(&out.body),
        "x".repeat(CHUNKS),
        "the download was truncated"
    );
}

#[tokio::test]
async fn the_default_client_names_its_deadlines_and_sets_no_whole_request_timeout() {
    assert!(
        !Client::DEFAULT_CONNECT_TIMEOUT.is_zero(),
        "an unnamed connect deadline is infinity"
    );
    assert!(
        !Client::DEFAULT_READ_TIMEOUT.is_zero(),
        "an unnamed read deadline is infinity"
    );
    // Above the gateway's ~410 s worst honest time-to-first-byte: three provider
    // attempts x (10 s connect + 120 s silence) plus 20 s of cumulative backoff.
    // Below that, the SDK aborts a request the gateway is about to answer — and
    // the customer is billed for it anyway.
    assert!(
        Client::DEFAULT_READ_TIMEOUT >= std::time::Duration::from_secs(410),
        "read deadline {:?} is under the gateway's worst honest case",
        Client::DEFAULT_READ_TIMEOUT
    );

    // `reqwest`'s Debug prints a deadline only when it is SET, which makes both
    // halves of the design assertable on the real default client: the
    // between-bytes deadline is present, and the whole-request one — which would
    // sever streaming — is absent. (It does not render `connect_timeout`; that
    // one is covered by the constant above plus the single shared constructor,
    // which is also what `a_gateway_that_says_nothing_is_cut_at_the_read_timeout`
    // exercises.)
    let rendered = format!("{:?}", Client::default_http_client().expect("client"));
    assert!(
        rendered.contains("read_timeout"),
        "no read deadline on the default client — it would wait forever: {rendered}"
    );
    assert!(
        !rendered.contains(" timeout:"),
        "the default client carries a whole-request timeout, which cuts streaming: {rendered}"
    );
}

#[tokio::test]
async fn with_http_client_fully_overrides_the_default_deadlines() {
    let base = serve_after_silence(std::time::Duration::from_secs(5));
    // A whole-request timeout the SDK deliberately does not set. If the override
    // is total, this cuts the call; if the default leaked through, the call
    // would sit on the 600 s read deadline instead.
    let custom = reqwest::Client::builder()
        .timeout(std::time::Duration::from_millis(150))
        .build()
        .expect("custom client");
    let client = Client::new("sk-nrouter-test")
        .expect("client")
        .with_base_url(&base)
        .with_http_client(custom);

    let started = std::time::Instant::now();
    let err = client
        .chat_completions(&json!({}))
        .await
        .expect_err("the caller's timeout must apply");
    assert!(
        matches!(err, NRouterError::Transport(_)),
        "want a transport failure, got {err:?}"
    );
    assert!(
        started.elapsed() < std::time::Duration::from_secs(3),
        "the caller's client was not in force"
    );
}

#[test]
fn compute_jittered_backoff_bounds() {
    let base = std::time::Duration::from_millis(1000);
    let max = std::time::Duration::from_millis(10000);

    // Exponential bounds
    let d0 = nrouter::compute_jittered_backoff(0, base, max, None);
    assert!(
        d0 >= std::time::Duration::from_millis(500) && d0 <= std::time::Duration::from_millis(1000)
    );

    let d2 = nrouter::compute_jittered_backoff(2, base, max, None);
    assert!(
        d2 >= std::time::Duration::from_millis(2000)
            && d2 <= std::time::Duration::from_millis(4000)
    );

    // Attempt capping prevents overflow
    let dhuge =
        nrouter::compute_jittered_backoff(100, base, std::time::Duration::from_millis(8000), None);
    assert!(
        dhuge >= std::time::Duration::from_millis(4000)
            && dhuge <= std::time::Duration::from_millis(8000)
    );

    // Retry-After is a server-mandated floor (upward jitter [1.0, 1.5))
    let d_retry = nrouter::compute_jittered_backoff(0, base, max, Some(5));
    assert!(
        d_retry >= std::time::Duration::from_secs(5)
            && d_retry <= std::time::Duration::from_millis(7500)
    );

    // Retry-After: 3600 is NEVER clamped down to max_delay (30s)
    let d_retry_floor = nrouter::compute_jittered_backoff(
        0,
        std::time::Duration::from_millis(500),
        std::time::Duration::from_secs(30),
        Some(3600),
    );
    assert!(
        d_retry_floor >= std::time::Duration::from_secs(3600)
            && d_retry_floor <= std::time::Duration::from_secs(5400),
        "Retry-After: 3600 was clamped or shortened: {d_retry_floor:?}"
    );
}

#[tokio::test]
async fn budget_exceeded_402_envelope_maps_to_budget_exceeded_variant() {
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let addr = listener.local_addr().unwrap();
    tokio::spawn(async move {
        let (mut socket, _) = listener.accept().await.unwrap();
        use tokio::io::{AsyncReadExt, AsyncWriteExt};
        let mut buf = [0u8; 2048];
        let _ = socket.read(&mut buf).await;
        let body = r#"{"error":{"message":"Key budget exceeded","type":"budget_exceeded","code":"budget_exceeded"}}"#;
        let resp = format!(
            "HTTP/1.1 402 Payment Required\r\ncontent-type: application/json\r\nx-nr-request-id: req-budget-402\r\nx-nr-limit-source: budget\r\ncontent-length: {}\r\nconnection: close\r\n\r\n{}",
            body.len(),
            body
        );
        socket.write_all(resp.as_bytes()).await.unwrap();
    });

    let client = nrouter::http::Client::new("sk-nrouter-test")
        .unwrap()
        .with_base_url(format!("http://{addr}/v1"));
    let err = client.models().await.unwrap_err();
    match &err {
        nrouter::NRouterError::BudgetExceeded(b) => {
            assert_eq!(b.code.as_deref(), Some("budget_exceeded"));
            assert_eq!(b.status, Some(402));
            assert_eq!(b.limit_source.as_deref(), Some("budget"));
            assert_eq!(b.request_id.as_deref(), Some("req-budget-402"));
        }
        other => panic!("expected BudgetExceeded, got {other:?}"),
    }
    assert!(!err.is_retryable());
}

#[tokio::test]
async fn nrouter_auto_forwards_options_parses_headers_and_maps_cost_band_unsatisfiable() {
    use nrouter::options::{build_extra_body, FeatureOptions};

    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let addr = listener.local_addr().unwrap();
    let (tx, rx) = std::sync::mpsc::channel();
    tokio::spawn(async move {
        use tokio::io::{AsyncReadExt, AsyncWriteExt};
        for idx in 0..2 {
            let (mut socket, _) = listener.accept().await.unwrap();
            let mut buf = [0u8; 4096];
            let n = socket.read(&mut buf).await.unwrap();
            tx.send(String::from_utf8_lossy(&buf[..n]).into_owned())
                .unwrap();
            if idx == 0 {
                let body = r#"{"id":"chatcmpl-auto-rs","choices":[{"message":{"content":"ok"}}]}"#;
                let resp = format!(
                    "HTTP/1.1 200 OK\r\ncontent-type: application/json\r\nx-nr-request-id: req-auto-rs\r\nx-nr-routing: auto\r\nx-nr-model: deepseek/deepseek-chat\r\nx-nr-funding-source: credits\r\ncontent-length: {}\r\nconnection: close\r\n\r\n{}",
                    body.len(),
                    body
                );
                socket.write_all(resp.as_bytes()).await.unwrap();
            } else {
                let body = r#"{"error":{"message":"no model fits low band","type":"invalid_request_error","code":"cost_band_unsatisfiable"}}"#;
                let resp = format!(
                    "HTTP/1.1 400 Bad Request\r\ncontent-type: application/json\r\nx-nr-request-id: req-band-rs\r\ncontent-length: {}\r\nconnection: close\r\n\r\n{}",
                    body.len(),
                    body
                );
                socket.write_all(resp.as_bytes()).await.unwrap();
            }
        }
    });

    let client = nrouter::http::Client::new("sk-nrouter-test")
        .unwrap()
        .with_base_url(format!("http://{addr}/v1"));
    let extra = build_extra_body(&FeatureOptions {
        optimize: Some("cost".into()),
        cost_band: Some("low".into()),
        fallbacks: vec!["gpt-4o-mini".into(), "claude-haiku-4-5".into()],
        ..FeatureOptions::default()
    })
    .unwrap();
    let mut payload = json!({
        "model": "nrouter/auto",
        "messages": [{"role": "user", "content": "route me"}],
    });
    for (k, v) in extra {
        payload[k] = v;
    }

    let ok = client.chat_completions(&payload).await.unwrap();
    assert_eq!(ok.meta.routing.as_deref(), Some("auto"));
    assert_eq!(ok.meta.model.as_deref(), Some("deepseek/deepseek-chat"));
    assert_eq!(ok.meta.funding_source.as_deref(), Some("credits"));
    let sent = rx.recv().unwrap();
    assert!(sent.contains("POST /v1/chat/completions"), "{sent}");
    assert!(sent.contains(r#""model":"nrouter/auto""#), "{sent}");
    assert!(sent.contains(r#""nrouter_optimize":"cost""#), "{sent}");
    assert!(sent.contains(r#""nrouter_cost_band":"low""#), "{sent}");

    let err = client.chat_completions(&payload).await.unwrap_err();
    match &err {
        nrouter::NRouterError::Request(b) => {
            assert_eq!(b.code.as_deref(), Some("cost_band_unsatisfiable"));
            assert_eq!(b.status, Some(400));
            assert_eq!(b.request_id.as_deref(), Some("req-band-rs"));
        }
        other => panic!("expected Request, got {other:?}"),
    }
    assert!(!err.is_retryable());
}

// AUTO-55, COST-16, COST-50, AUTO-14, AUTO-70
#[tokio::test]
async fn nrouter_auto_wire_errors_and_streaming_sse_headers() {
    use nrouter::options::{build_extra_body, FeatureOptions};

    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let addr = listener.local_addr().unwrap();
    let (tx, rx) = std::sync::mpsc::channel();
    tokio::spawn(async move {
        use tokio::io::{AsyncReadExt, AsyncWriteExt};
        for idx in 0..4 {
            let (mut socket, _) = listener.accept().await.unwrap();
            let mut buf = [0u8; 4096];
            let n = socket.read(&mut buf).await.unwrap();
            tx.send(String::from_utf8_lossy(&buf[..n]).into_owned())
                .unwrap();
            let resp = match idx {
                0 => {
                    let body = r#"{"error":{"message":"image input not supported for auto","type":"invalid_request_error","code":"image_input_unsupported"}}"#;
                    format!(
                        "HTTP/1.1 400 Bad Request\r\ncontent-type: application/json\r\nx-nr-request-id: req-img-rs\r\ncontent-length: {}\r\nconnection: close\r\n\r\n{}",
                        body.len(),
                        body
                    )
                }
                1 => {
                    let body = r#"{"error":{"message":"fallback model not allowed","type":"invalid_request_error","code":"fallback_not_allowed"}}"#;
                    format!(
                        "HTTP/1.1 400 Bad Request\r\ncontent-type: application/json\r\nx-nr-request-id: req-fb-rs\r\ncontent-length: {}\r\nconnection: close\r\n\r\n{}",
                        body.len(),
                        body
                    )
                }
                2 => {
                    let body = r#"{"error":{"message":"byok credential unavailable","type":"conflict_error","code":"byok_credential_unavailable"}}"#;
                    format!(
                        "HTTP/1.1 409 Conflict\r\ncontent-type: application/json\r\nx-nr-request-id: req-byok-rs\r\ncontent-length: {}\r\nconnection: close\r\n\r\n{}",
                        body.len(),
                        body
                    )
                }
                _ => {
                    let body = concat!(
                        "data: {\"choices\":[{\"delta\":{\"content\":\"auto \"}}]}\n\n",
                        "data: {\"choices\":[{\"delta\":{\"content\":\"ok\"}}]}\n\n",
                        "data: [DONE]\n\n"
                    );
                    format!(
                        "HTTP/1.1 200 OK\r\ncontent-type: text/event-stream\r\nx-nr-request-id: req-auto-stream-rs\r\nx-nr-model: deepseek/deepseek-chat\r\nx-nr-routing: auto\r\nx-nr-funding-source: byok\r\ncontent-length: {}\r\nconnection: close\r\n\r\n{}",
                        body.len(),
                        body
                    )
                }
            };
            socket.write_all(resp.as_bytes()).await.unwrap();
        }
    });

    let client = nrouter::http::Client::new("sk-nrouter-test")
        .unwrap()
        .with_base_url(format!("http://{addr}/v1"));
    let extra = build_extra_body(&FeatureOptions {
        optimize: Some("cost".into()),
        cost_band: Some("low".into()),
        ..FeatureOptions::default()
    })
    .unwrap();
    let mut payload = json!({
        "model": "nrouter/auto",
        "messages": [{"role": "user", "content": "route me"}],
    });
    for (k, v) in extra {
        payload[k] = v;
    }

    let err_img = client.chat_completions(&payload).await.unwrap_err();
    match &err_img {
        nrouter::NRouterError::Request(b) => {
            assert_eq!(b.code.as_deref(), Some("image_input_unsupported"));
            assert_eq!(b.status, Some(400));
            assert_eq!(b.request_id.as_deref(), Some("req-img-rs"));
        }
        other => panic!("expected Request for image_input_unsupported, got {other:?}"),
    }
    assert!(!err_img.is_retryable());

    let err_fb = client.chat_completions(&payload).await.unwrap_err();
    match &err_fb {
        nrouter::NRouterError::Request(b) => {
            assert_eq!(b.code.as_deref(), Some("fallback_not_allowed"));
            assert_eq!(b.status, Some(400));
            assert_eq!(b.request_id.as_deref(), Some("req-fb-rs"));
        }
        other => panic!("expected Request for fallback_not_allowed, got {other:?}"),
    }
    assert!(!err_fb.is_retryable());

    let err_byok = client.chat_completions(&payload).await.unwrap_err();
    match &err_byok {
        nrouter::NRouterError::Other(b) => {
            assert_eq!(b.code.as_deref(), Some("byok_credential_unavailable"));
            assert_eq!(b.status, Some(409));
            assert_eq!(b.request_id.as_deref(), Some("req-byok-rs"));
        }
        other => panic!("expected Other for byok_credential_unavailable, got {other:?}"),
    }
    assert!(!err_byok.is_retryable());

    let mut stream = client.chat_completions_stream(&payload).await.unwrap();
    assert_eq!(
        stream.meta.request_id.as_deref(),
        Some("req-auto-stream-rs")
    );
    assert_eq!(stream.meta.model.as_deref(), Some("deepseek/deepseek-chat"));
    assert_eq!(stream.meta.routing.as_deref(), Some("auto"));
    assert_eq!(stream.meta.funding_source.as_deref(), Some("byok"));

    let mut streamed = String::new();
    while let Some(chunk) = stream.next().await.unwrap() {
        streamed.push_str(&chunk.delta);
    }
    assert_eq!(streamed, "auto ok");

    for _ in 0..3 {
        let sent = rx.recv().unwrap();
        assert!(sent.contains("POST /v1/chat/completions"), "{sent}");
        assert!(sent.contains(r#""model":"nrouter/auto""#), "{sent}");
    }
    let stream_sent = rx.recv().unwrap();
    assert!(
        stream_sent.contains("POST /v1/chat/completions"),
        "{stream_sent}"
    );
    assert!(
        stream_sent.contains(r#""model":"nrouter/auto""#),
        "{stream_sent}"
    );
    assert!(stream_sent.contains(r#""stream":true"#), "{stream_sent}");
    assert!(
        stream_sent.contains(r#""nrouter_optimize":"cost""#),
        "{stream_sent}"
    );
    assert!(
        stream_sent.contains(r#""nrouter_cost_band":"low""#),
        "{stream_sent}"
    );
}

#[tokio::test]
async fn transport_errors_redact_secrets_at_construction_time() {
    let secret_jwt = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c";
    let secret_ct = "text/plain; Bearer streamSecret_99 key=sk-nrouter-RUSTSECRET99";

    let (base, _rx) = serve_once(200, secret_ct, "not json or sse");
    let client = Client::new("sk-nrouter-test-only")
        .unwrap()
        .with_base_url(&base);

    // 1. Non-JSON 200 on send() constructs Transport(redact_keys(...))
    let err_json = client.get("/v1/models").await.unwrap_err();
    match err_json {
        NRouterError::Transport(ref inner) => {
            assert!(!inner.contains("streamsecret_99"), "{inner}");
            assert!(!inner.contains("rustsecret99"), "{inner}");
            assert!(inner.contains("Bearer [REDACTED]"), "{inner}");
            assert!(inner.contains("sk-nrouter-***"), "{inner}");
        }
        other => panic!("expected Transport, got {other:?}"),
    }

    // 2. Non-SSE 200 on stream() constructs Transport(redact_keys(...))
    let (base2, _rx2) = serve_once(200, secret_ct, "data: [DONE]\n\n");
    let client2 = Client::new("sk-nrouter-test-only")
        .unwrap()
        .with_base_url(&base2);
    let err_stream = match client2
        .stream("/v1/chat/completions", &json!({"model": "gpt-5.4-mini"}))
        .await
    {
        Err(e) => e,
        Ok(_) => panic!("expected Transport error on non-SSE response"),
    };
    match err_stream {
        NRouterError::Transport(ref inner) => {
            assert!(!inner.contains("streamsecret_99"), "{inner}");
            assert!(!inner.contains("rustsecret99"), "{inner}");
            assert!(inner.contains("Bearer [REDACTED]"), "{inner}");
            assert!(inner.contains("sk-nrouter-***"), "{inner}");
        }
        other => panic!("expected Transport, got {other:?}"),
    }

    // 3. Reqwest connection error with URL-embedded JWT/key redacts inner Transport string
    let dead_listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let dead_addr = dead_listener.local_addr().unwrap();
    drop(dead_listener);
    let dead_base = format!("http://{dead_addr}");
    let client3 = Client::new("sk-nrouter-test-only")
        .unwrap()
        .with_base_url(&dead_base);
    let err_conn = client3
        .get(&format!(
            "/v1/models?jwt={secret_jwt}&key=sk-nrouter-CONNSECRET99"
        ))
        .await
        .unwrap_err();
    match err_conn {
        NRouterError::Transport(ref inner) => {
            assert!(!inner.contains("eyJhbGciOi"), "{inner}");
            assert!(!inner.contains("CONNSECRET99"), "{inner}");
            assert!(inner.contains("[REDACTED_JWT]"), "{inner}");
            assert!(inner.contains("sk-nrouter-***"), "{inner}");
        }
        other => panic!("expected Transport, got {other:?}"),
    }
}

#[tokio::test]
async fn create_decision_validates_pre_egress_and_decodes_typed_answers() {
    use nrouter::decisions::{DecisionAnswer, DecisionQuestion, DecisionRequest};
    use std::collections::BTreeMap;

    let (base, rx) = serve_once(
        200,
        "application/json",
        r#"{"id":"dec_1","object":"decision","model":"google/gemini-decision-1","answers":{"escalate":{"type":"noul","probability":0.82,"confidence":0.64},"intent":{"type":"choice","choice":"refund","probabilities":{"refund":0.91,"support":0.09},"confidence":0.82},"severity":{"type":"rubric","score":0.875,"probabilities":{"low":0.05,"medium":0.20,"high":0.75},"confidence":0.75}},"usage":{"input_tokens":18,"output_tokens":0,"total_tokens":18}}"#,
    );

    let c = client(&base);

    // Pre-egress guard rejects invalid input/state XOR without issuing any HTTP call.
    let mut bad_q = BTreeMap::new();
    bad_q.insert(
        "escalate".to_string(),
        DecisionQuestion::Noul {
            instructions: "Should we escalate?".to_string(),
            criteria: None,
        },
    );
    let invalid_req = DecisionRequest {
        model: "google/gemini-decision-1".to_string(),
        input: Some(json!("hello")),
        state: Some(json!({"turn": 1})),
        questions: bad_q,
        ..Default::default()
    };
    let err = c.create_decision(&invalid_req).await.unwrap_err();
    assert!(matches!(err, NRouterError::Configuration(_)));
    assert!(
        rx.try_recv().is_err(),
        "pre-egress error must not send HTTP"
    );

    let mut questions = BTreeMap::new();
    questions.insert(
        "escalate".to_string(),
        DecisionQuestion::Noul {
            instructions: "Should we escalate?".to_string(),
            criteria: None,
        },
    );
    let mut choice_criteria = BTreeMap::new();
    choice_criteria.insert("refund".to_string(), Some("Refund request".to_string()));
    choice_criteria.insert("support".to_string(), Some("Technical issue".to_string()));
    questions.insert(
        "intent".to_string(),
        DecisionQuestion::Choice {
            instructions: "Primary intent".to_string(),
            criteria: choice_criteria,
        },
    );
    questions.insert(
        "severity".to_string(),
        DecisionQuestion::Rubric {
            instructions: "Severity".to_string(),
            criteria: vec!["low".into(), "medium".into(), "high".into()],
        },
    );

    let req = DecisionRequest {
        model: "google/gemini-decision-1".to_string(),
        input: Some(json!("User asks for refund after double charge")),
        questions,
        ..Default::default()
    };
    let resp = c.create_decision(&req).await.unwrap();
    assert_eq!(resp.body.object, "decision");
    assert_eq!(resp.meta.request_id.as_deref(), Some("req_42"));
    match resp.body.answers.get("escalate") {
        Some(DecisionAnswer::Noul { probability, .. }) => assert!(*probability > 0.8),
        other => panic!("expected Noul answer, got {other:?}"),
    }
    match resp.body.answers.get("intent") {
        Some(DecisionAnswer::Choice { choice, .. }) => assert_eq!(choice, "refund"),
        other => panic!("expected Choice answer, got {other:?}"),
    }
    match resp.body.answers.get("severity") {
        Some(DecisionAnswer::Rubric { score, .. }) => assert!(*score > 0.8),
        other => panic!("expected Rubric answer, got {other:?}"),
    }
    let raw_req = rx.recv().unwrap();
    assert!(
        raw_req.starts_with("POST /v1/decisions HTTP/1.1"),
        "{raw_req}"
    );
}

mod decisions_contract {
    use super::*;
    use nrouter::decisions::{DecisionAnswer, DecisionQuestion, DecisionRequest, DecisionResponse};
    use std::collections::BTreeMap;

    fn noul(criteria: Option<usize>) -> DecisionQuestion {
        DecisionQuestion::Noul {
            instructions: "ok?".into(),
            criteria: criteria.map(|n| (0..n).map(|i| (format!("c{i}"), "d".into())).collect()),
        }
    }

    fn choice(n: usize) -> DecisionQuestion {
        DecisionQuestion::Choice {
            instructions: "pick".into(),
            criteria: (0..n).map(|i| (format!("o{i}"), None)).collect(),
        }
    }

    fn rubric(n: usize) -> DecisionQuestion {
        DecisionQuestion::Rubric {
            instructions: "rate".into(),
            criteria: (0..n).map(|i| format!("level {i}")).collect(),
        }
    }

    fn asking(key: &str, q: DecisionQuestion) -> DecisionRequest {
        DecisionRequest {
            model: "m".into(),
            input: Some(json!("hi")),
            questions: BTreeMap::from([(key.to_string(), q)]),
            ..Default::default()
        }
    }

    // covers: INV-MODEL-SERVING-SURFACE — one row per refusal in
    // DecisionRequest::validate; the fragment pins which rule fired.
    #[tokio::test]
    async fn every_invalid_request_is_refused_before_network_io() {
        let blank = |q: DecisionQuestion| match q {
            DecisionQuestion::Noul { criteria, .. } => DecisionQuestion::Noul {
                instructions: " ".into(),
                criteria,
            },
            DecisionQuestion::Choice { criteria, .. } => DecisionQuestion::Choice {
                instructions: " ".into(),
                criteria,
            },
            DecisionQuestion::Rubric { criteria, .. } => DecisionQuestion::Rubric {
                instructions: " ".into(),
                criteria,
            },
        };
        let mut no_model = asking("q", noul(None));
        no_model.model = "  ".into();
        let mut no_input = asking("q", noul(None));
        no_input.input = None;
        let mut no_questions = asking("q", noul(None));
        no_questions.questions.clear();
        let mut too_many = asking("q", noul(None));
        too_many.questions = (0..1001).map(|i| (format!("q{i}"), noul(None))).collect();
        let blank_level = DecisionQuestion::Rubric {
            instructions: "rate".into(),
            criteria: vec!["low".into(), " ".into()],
        };

        let cases = [
            (no_model, "non-empty model"),
            (no_input, "exactly one of input or state"),
            (no_questions, "1..=1000 entries"),
            (too_many, "1..=1000 entries"),
            (asking("", noul(None)), "1..=128 characters"),
            (asking(&"k".repeat(129), noul(None)), "1..=128 characters"),
            (asking("q", blank(noul(None))), "non-empty instructions"),
            (asking("q", blank(choice(2))), "non-empty instructions"),
            (asking("q", blank(rubric(2))), "non-empty instructions"),
            (asking("q", noul(Some(3))), "at most 2 keys"),
            (asking("q", choice(1)), "(choice) must define 2..=255"),
            (asking("q", choice(256)), "(choice) must define 2..=255"),
            (asking("q", rubric(1)), "(rubric) must define 2..=255"),
            (asking("q", rubric(256)), "(rubric) must define 2..=255"),
            (asking("q", blank_level), "entries must be non-empty"),
        ];
        let (base, rx) = serve_once(200, "application/json", "{}");
        let c = client(&base);
        for (req, fragment) in cases {
            let err = c.create_decision(&req).await.expect_err(fragment);
            assert!(
                matches!(&err, NRouterError::Configuration(m) if m.contains(fragment)),
                "expected Configuration({fragment:?}), got {err:?}"
            );
        }
        assert!(rx.try_recv().is_err(), "a refused request must not be sent");
    }

    #[test]
    fn optional_fields_and_published_maxima_serialize_exactly() {
        let mut req = asking(&"k".repeat(128), noul(Some(2)));
        req.input = None;
        req.state = Some(json!({"turn": 1}));
        req.user = Some("usr_1".into());
        req.metadata = Some(BTreeMap::from([("ticket".to_string(), json!("T-1"))]));
        req.nrouter_host = Some("google".into());
        req.nrouter_guardrails = Some(vec!["pii".into()]);
        assert_eq!(
            req.to_value().unwrap(),
            json!({
                "model": "m",
                "state": {"turn": 1},
                "questions": {"k".repeat(128): {
                    "type": "noul", "instructions": "ok?", "criteria": {"c0": "d", "c1": "d"}
                }},
                "user": "usr_1",
                "metadata": {"ticket": "T-1"},
                "nrouter_host": "google",
                "nrouter_guardrails": ["pii"]
            })
        );

        let wide = asking("q", choice(255)).to_value().unwrap();
        let options = wide["questions"]["q"]["criteria"].as_object().unwrap();
        assert_eq!(options.len(), 255);
        assert!(
            options["o0"].is_null(),
            "an undescribed option is JSON null"
        );
        let deep = asking("q", rubric(255)).to_value().unwrap();
        assert_eq!(
            deep["questions"]["q"]["criteria"].as_array().unwrap().len(),
            255
        );
        let mut full = asking("q", noul(None));
        full.questions = (0..1000).map(|i| (format!("q{i}"), noul(None))).collect();
        assert!(full.validate().is_ok());
    }

    #[test]
    fn malformed_answers_are_transport_errors_naming_the_field() {
        for (body, fragment) in [
            (json!([]), "must be a JSON object"),
            (json!({"id": "d"}), "missing object field 'answers'"),
            (
                json!({"answers": {"q": 1}}),
                "answer 'q' must be a JSON object",
            ),
            (json!({"answers": {"q": {}}}), "missing string 'type'"),
            (
                json!({"answers": {"q": {"type": "noul", "probability": 0.5}}}),
                "missing number 'confidence'",
            ),
            (
                json!({"answers": {"q": {"type": "noul", "confidence": 0.5}}}),
                "missing number 'probability'",
            ),
            (
                json!({"answers": {"q": {"type": "choice", "confidence": 0.5}}}),
                "missing string 'choice'",
            ),
            (
                json!({"answers": {"q": {"type": "choice", "choice": "a", "confidence": 0.5}}}),
                "missing object field 'probabilities'",
            ),
            (
                json!({"answers": {"q": {"type": "choice", "choice": "a", "confidence": 0.5,
                    "probabilities": {"a": "high"}}}}),
                "probability 'a' is not a number",
            ),
            (
                json!({"answers": {"q": {"type": "rubric", "confidence": 0.5}}}),
                "missing number 'score'",
            ),
            (
                json!({"answers": {"q": {"type": "essay", "confidence": 0.5}}}),
                "unknown type 'essay'",
            ),
        ] {
            let err = DecisionResponse::from_value(body).expect_err(fragment);
            assert!(
                matches!(&err, NRouterError::Transport(m) if m.contains(fragment)),
                "expected Transport({fragment:?}), got {err:?}"
            );
        }
    }

    #[test]
    fn a_full_response_decodes_every_field() {
        let parsed = DecisionResponse::from_value(json!({
            "id": "dec_1", "object": "decision", "model": "served",
            "answers": {"q": {"type": "choice", "choice": "a", "confidence": 0.8,
                "probabilities": {"a": 0.9, "b": 0.1}}},
            "usage": {"input_tokens": 11, "output_tokens": 2, "total_tokens": 13,
                "cached_input_tokens": 5}
        }))
        .unwrap();
        assert_eq!(
            (parsed.id.as_str(), parsed.model.as_str()),
            ("dec_1", "served")
        );
        assert_eq!(
            parsed.answers["q"],
            DecisionAnswer::Choice {
                choice: "a".into(),
                probabilities: BTreeMap::from([("a".into(), 0.9), ("b".into(), 0.1)]),
                confidence: 0.8,
            }
        );
        let u = &parsed.usage;
        assert_eq!(
            (
                u.input_tokens,
                u.output_tokens,
                u.total_tokens,
                u.cached_input_tokens
            ),
            (11, 2, 13, 5)
        );
    }
}

#[tokio::test]
async fn trace_and_trace_stages_headers_are_serialized_and_validated() {
    assert_eq!(nrouter::TRACE_HEADER, "x-nr-trace");
    assert_eq!(nrouter::TRACE_STAGES_HEADER, "x-nr-trace-stages");
    assert_eq!(nrouter::TRACE_LEVEL_VALUES, ["off", "stages", "verbose"]);

    let (base, rx) = serve_once(200, "application/json", r#"{"data":[]}"#);
    let c = client(&base)
        .with_trace(nrouter::TraceLevel::Stages)
        .expect("trace")
        .with_trace_stages(nrouter::TraceLevel::Off)
        .expect("trace_stages");
    assert_eq!(c.trace(), Some("stages"));
    assert_eq!(c.trace_stages(), Some("off"));
    c.models().await.expect("models");

    let raw = rx.recv().expect("request").to_ascii_lowercase();
    assert!(
        raw.contains("x-nr-trace: stages\r\n"),
        "missing x-nr-trace header in {raw}"
    );
    assert!(
        raw.contains("x-nr-trace-stages: off\r\n"),
        "missing x-nr-trace-stages header in {raw}"
    );

    let err_crlf = client(&base)
        .with_trace("stages\r\nX-Inject: 1")
        .unwrap_err();
    assert!(matches!(err_crlf, NRouterError::Configuration(_)));

    let err_invalid = client(&base).with_trace_stages("invalid").unwrap_err();
    assert!(matches!(err_invalid, NRouterError::Configuration(_)));
}
