import Foundation
import Testing
@testable import ClientCore
@Suite @MainActor struct ReviewLoopTests {
 @Test func statesAreReadFromServerWithoutStartingReview() async throws {
  let http=TestHTTPTransport();http.respond={_ in Data(#"{"loop":null,"states":{"reviewing":"审中"},"reviewers":[]}"#.utf8)}
  let result=try await V2ReviewAPI(transport:http).get("session")
  #expect(result["states"]?["reviewing"]?.stringValue == "审中")
  #expect(http.calls.first?.method == .get)
 }
 @Test func controlPreservesOperationAndDoesNotMerge() async throws {
  let http=TestHTTPTransport();http.respond={_ in Data("{}".utf8)}
  for _ in 0..<2 {_ = try await V2ReviewAPI(transport:http).execute("session",action:"control",body:["operationId":.string("decision-op-001"),"action":.string("decide"),"decision":.string("accept")])}
  #expect(http.calls.count == 2)
  for call in http.calls {#expect(call.path == "/sessions/session/review-loop/control");#expect(call.body?["operationId"]?.stringValue == "decision-op-001")}
 }
}
