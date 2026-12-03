import Foundation
import Testing
@testable import ClientCore

@Suite @MainActor struct CheckpointTests {
    @Test func checkpointZeroPositionAndReadOnlyList() async throws {
        let http = TestHTTPTransport()
        http.respond = { _ in Data(#"{"checkpoints":[{"id":"point-1","sessionId":"session","name":"baseline","createdAt":"2026-12-01","bytes":12,"position":{"itemId":"first","orderSeq":0,"updatedSeq":1}}]}"#.utf8) }
        let result = try await V2CheckpointAPI(transport: http).list("session")
        #expect(result.checkpoints.first?.position?.orderSeq == 0)
        #expect(http.calls.first?.method == .get)
        #expect(http.calls.first?.path == "/sessions/session/checkpoints")
    }
    @Test func restoreRetryKeepsOperationAndDoesNotSendClientPaths() async throws {
        let http = TestHTTPTransport()
        http.respond = { _ in Data(#"{"status":"partial","message":"文件已回退，提示未确认送达"}"#.utf8) }
        let api = V2CheckpointAPI(transport: http)
        for _ in 0..<2 {
            _ = try await api.mutate("session", checkpoint: "point-1", action: .restore, body: ["operationId": .string("restore-op-001")])
        }
        #expect(http.calls.count == 2)
        for call in http.calls {
            #expect(call.path == "/sessions/session/checkpoints/point-1/restore")
            #expect(call.body?["operationId"]?.stringValue == "restore-op-001")
            #expect(call.body?.objectValue?.count == 1)
        }
    }
}
