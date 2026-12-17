import XCTest
@testable import NRouter

final class RedactionTests: XCTestCase {

    private let sampleJWT = [
        "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9",
        "eyJzdWIiOiIxMjM0NTY3ODkwIn0",
        "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c",
    ].joined(separator: ".")

    func testRedactKeysMasksBearerJwtAndKeysIdempotently() {
        let raw = "Authorization: Bearer abcDEF_123.456~+/== "
            + "alt=bearer lowercase_token_99 "
            + "jwt=\(sampleJWT) "
            + "key=sk-nrouter-SECRET123456 "
            + "upstream=sk-UPSTREAM987654"

        let redacted = redactKeys(raw)
        XCTAssertFalse(redacted.contains("abcDEF_123"), redacted)
        XCTAssertFalse(redacted.contains("lowercase_token_99"), redacted)
        XCTAssertFalse(redacted.contains("eyJhbGciOi"), redacted)
        XCTAssertFalse(redacted.contains("SECRET123456"), redacted)
        XCTAssertFalse(redacted.contains("UPSTREAM987654"), redacted)

        XCTAssertTrue(redacted.contains("Authorization: Bearer [REDACTED]"), redacted)
        XCTAssertTrue(redacted.contains("alt=Bearer [REDACTED]"), redacted)
        XCTAssertTrue(redacted.contains("jwt=[REDACTED_JWT]"), redacted)
        XCTAssertTrue(redacted.contains("key=sk-nrouter-***"), redacted)
        XCTAssertTrue(redacted.contains("upstream=sk-***"), redacted)

        XCTAssertEqual(redactKeys(redacted), redacted)
    }

    func testConstructionTimeRedactionInBodyAndLocalizedDescription() {
        let raw = "Authorization: Bearer secretToken_99 jwt=\(sampleJWT) key=sk-nrouter-SECRET123456"
        let body = NRouterErrorBody(message: raw, code: "invalid_api_key", status: 401)
        XCTAssertFalse(body.message.contains("secretToken_99"))
        XCTAssertFalse(body.message.contains("eyJhbGciOi"))
        XCTAssertFalse(body.message.contains("SECRET123456"))

        let errors: [NRouterError] = [
            NRouterError.fromCode(body),
            .transport(raw),
            .configuration(raw),
        ]
        for err in errors {
            let desc = err.localizedDescription
            XCTAssertFalse(desc.contains("secretToken_99"), desc)
            XCTAssertFalse(desc.contains("eyJhbGciOi"), desc)
            XCTAssertFalse(desc.contains("SECRET123456"), desc)
            XCTAssertTrue(desc.contains("Bearer [REDACTED]"), desc)
            XCTAssertTrue(desc.contains("[REDACTED_JWT]"), desc)
            XCTAssertTrue(desc.contains("sk-nrouter-***"), desc)

            let formatted = formatError(err)
            XCTAssertFalse(formatted.contains("secretToken_99"), formatted)
            XCTAssertFalse(formatted.contains("eyJhbGciOi"), formatted)
            XCTAssertFalse(formatted.contains("SECRET123456"), formatted)
        }
    }
}
