import Foundation
import Testing
@testable import ClientCore
@Suite @MainActor struct AutoResumeTests {
 @Test func unavailableBalanceIsNeverAdvertisedAsReady() async throws {
  let http=TestHTTPTransport();http.respond={_ in Data(#"{"enabled":true,"available":false,"reason":"DSH 余额恢复未接通","pending":null}"#.utf8)}
  let result=try await V2AutoResumeAPI(transport:http).state(sessionId:"session")
  #expect(!result.available);#expect(result.reason == "DSH 余额恢复未接通")
  #expect(http.calls.first?.method == .get)
 }
 @Test func disablesOnlyTheOriginalSessionPreference() async throws {
  let http=TestHTTPTransport();http.respond={_ in Data(#"{"enabled":false,"available":true,"reason":null,"pending":null}"#.utf8)}
  _ = try await V2AutoResumeAPI(transport:http).configure(sessionId:"session",enabled:false)
  #expect(http.calls.first?.method == .patch)
  #expect(http.calls.first?.path == "/sessions/session/auto-resume")
  #expect(http.calls.first?.body?["enabled"] == .bool(false))
 }
}
