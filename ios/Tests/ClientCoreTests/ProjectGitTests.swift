import Foundation
import Testing
@testable import ClientCore

@Suite @MainActor struct ProjectGitTests {
    @Test func statusIsReadOnlyAndArchivesRequireExactPreviewToken() async throws {
        let http = TestHTTPTransport()
        let token = String(repeating: "a", count: 64)
        http.respond = { call in
            if call.path.hasSuffix("/preview") {
                return Data("{\"purpose\":\"baseline\",\"token\":\"\(token)\",\"files\":[{\"path\":\"src/a.swift\",\"status\":\"A\",\"bytes\":12}],\"excluded\":[\"large.data\"]}".utf8)
            }
            if call.path.hasSuffix("/archive") { return Data("{\"commit\":\"abc\",\"changed\":true}".utf8) }
            return Data("{\"kind\":\"folder\",\"managed\":false,\"enabled\":true,\"eligible\":true,\"needsBaseline\":false,\"root\":\"/source\"}".utf8)
        }
        let api = V2ProjectAPI(transport: http)
        let status = try await api.gitStatus("project")
        #expect(status.kind == .folder && status.label == "普通文件夹")
        #expect(http.calls.count == 1 && http.calls[0].method == .get)
        let preview = try await api.previewGit("project", purpose: "baseline")
        #expect(preview.files.map(\.path) == ["src/a.swift"])
        #expect(preview.excluded == ["large.data"])
        let result = try await api.archiveGit("project", preview: preview)
        #expect(result.changed)
        #expect(http.calls.last?.path == "/projects/project/git/archive")
        let encoded = try JSONEncoder().encode(V2ProjectGitArchiveRequest(purpose: preview.purpose, token: preview.token))
        let body = try JSONSerialization.jsonObject(with: encoded) as! [String: String]
        #expect(body == ["purpose": "baseline", "token": token])
    }
}
