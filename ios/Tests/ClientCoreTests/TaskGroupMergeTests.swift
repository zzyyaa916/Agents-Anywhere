import Foundation
import Testing
@testable import ClientCore

@Suite @MainActor struct TaskGroupMergeTests {
    private var group: String {
        #"{"id":"group","phase":"ready","selected":0,"base":"abcdef","baseBranch":"main","request":{"content":"task"},"candidates":[{"phase":"sent","sessionId":"session","status":"idle"}],"merge":{"status":"conflict","message":"已回滚","targetBranch":"main","conflicts":["src/conflict.swift"],"cleanupPending":false}}"#
    }
    @Test func wirePreservesZeroSelectionAndConflictEvidence() throws {
        let value = try JSONDecoder().decode(V2TaskGroup.self, from: Data(group.utf8))
        #expect(value.selected == 0 && value.baseBranch == "main")
        #expect(value.merge?.conflicts == ["src/conflict.swift"])
        let ordinary = group.replacingOccurrences(of: #""base":"abcdef","baseBranch":"main""#, with: #""base":"conversation","baseBranch":null"#)
        let decoded = try JSONDecoder().decode(V2TaskGroup.self, from: Data(ordinary.utf8))
        #expect(decoded.base == "conversation" && decoded.baseBranch == nil)
    }
    @Test func selectionAndRetrySendOnlyServerOwnedTargetContract() async throws {
        let http = TestHTTPTransport()
        let response = Data(group.utf8)
        http.respond = { _ in response }
        let api = V2ProjectAPI(transport: http)
        _ = try await api.selectTaskGroup("group", slot: 0)
        #expect(http.calls[0].path == "/task-groups/group/select")
        for _ in 0..<2 { _ = try await api.mergeTaskGroup("group", operation: "stable-merge-001") }
        #expect(http.calls.count == 3)
        for call in http.calls.dropFirst() {
            #expect(call.path == "/task-groups/group/merge")
            #expect(call.body?["operationId"]?.stringValue == "stable-merge-001")
            #expect(call.body?.objectValue?.count == 1)
        }
    }
}
