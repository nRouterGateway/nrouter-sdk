import XCTest
@testable import NRouter

final class ByokHostAndRedactionTests: XCTestCase {

    func testResponseMetaParsesXNrHost() {
        XCTAssertTrue(NRouterResponseMeta.headerNames.contains("x-nr-host"))
        let headers = [
            "x-nr-request-id": "req_host_swift",
            "x-nr-host": "google",
            "x-nr-cost-status": "byok",
        ]
        let meta = NRouterResponseMeta { headers[$0] }
        XCTAssertEqual(meta.host, "google")
        XCTAssertEqual(meta.costStatus, "byok")
        XCTAssertNil(NRouterResponseMeta { _ in nil }.host)
    }

    func testFormatHostHostExtraBodyAndWithHost() throws {
        for valid in ["google", "azure", "deepinfra", "future-host_2"] {
            XCTAssertEqual(try NRouter.formatHost(valid), valid)
            let extra = try NRouter.hostExtraBody(valid)
            XCTAssertEqual(extra["nrouter_host"] as? String, valid)
            let client = try NRouter(apiKey: "sk-nrouter-test1234", host: valid)
            XCTAssertEqual(client.host, valid)
            let copied = try NRouter(apiKey: "sk-nrouter-test1234").withHost(valid)
            XCTAssertEqual(copied.host, valid)
        }
        for bad in ["", "Google", " google", "google\r\n", "google\n", "-google", "_google", "google/v1"] {
            XCTAssertThrowsError(try NRouter.formatHost(bad), "expected \(bad) to fail")
            XCTAssertThrowsError(try NRouter(apiKey: "sk-nrouter-test1234", host: bad), "expected \(bad) to fail")
        }
    }

    func testRedactKeysMasksMetaLLMKeysIdempotently() {
        let metaKey = "LLM|1234567890123456|AbCdEfGhIjKlMnOpQrStUvWxYz"
        let raw = "meta=\(metaKey) auth=Bearer \(metaKey) key=sk-nrouter-SECRET123456"
        let redacted = redactKeys(raw)

        XCTAssertFalse(redacted.contains("1234567890123456"), redacted)
        XCTAssertFalse(redacted.contains("AbCdEfGhIjKlMnOpQrStUvWxYz"), redacted)
        XCTAssertFalse(redacted.contains("SECRET123456"), redacted)
        XCTAssertTrue(redacted.contains("meta=LLM|***"), redacted)
        XCTAssertEqual(redacted, redactKeys(redacted))
    }
}
