import Foundation

struct V2ProjectAPI {
    let transport: any HTTPTransport

    func list() async throws -> V2ProjectListResponse {
        try await transport.send(HTTPRequest<EmptyRequestBody, V2ProjectListResponse>(method: .get, path: "/projects"))
    }
    func create(_ body: V2ProjectCreateRequest) async throws -> V2ProjectResponse {
        try await transport.send(HTTPRequest<V2ProjectCreateRequest, V2ProjectResponse>(method: .post, path: "/projects", body: body))
    }
    func update(_ id: String, _ body: V2ProjectPatchRequest) async throws -> V2ProjectResponse {
        try await transport.send(HTTPRequest<V2ProjectPatchRequest, V2ProjectResponse>(method: .patch, path: path(id), body: body))
    }
    func abandonCleanup(_ id: String) async throws {
        let _: EmptyResponse = try await transport.send(HTTPRequest<EmptyRequestBody, EmptyResponse>(method: .post, path: path(id) + "/contents/abandon"))
    }
    func delete(_ id: String) async throws {
        let preview: V2ProjectDeletionPreview = try await transport.send(HTTPRequest<EmptyRequestBody, V2ProjectDeletionPreview>(method: .get, path: path(id) + "/deletion-preview"))
        let _: V2ProjectDeleteResponse = try await transport.send(HTTPRequest<EmptyRequestBody, V2ProjectDeleteResponse>(method: .delete, path: path(id) + "/contents", queryItems: [URLQueryItem(name: "expectedSessionCount", value: String(preview.sessionCount))]))
    }
    func sessions(_ id: String, archived: Bool, cursor: String?) async throws -> V2SessionListResponse {
        var query = [URLQueryItem(name: "archived", value: String(archived)), URLQueryItem(name: "limit", value: "100")]
        if let cursor { query.append(URLQueryItem(name: "cursor", value: cursor)) }
        return try await transport.send(HTTPRequest<EmptyRequestBody, V2SessionListResponse>(method: .get,
            path: path(id) + "/sessions", queryItems: query))
    }
    func archiveSessions(_ id: String, archived: Bool) async throws -> V2ConnectorSessionArchiveResponse {
        try await transport.send(HTTPRequest<V2ConnectorSessionArchiveRequest, V2ConnectorSessionArchiveResponse>(method: .post,
            path: path(id) + "/sessions/archive-all", body: .init(archived: archived, scope: archived ? .active : .archived)))
    }
    func gitStatus(_ id: String) async throws -> V2ProjectGitStatus {
        try await transport.send(HTTPRequest<EmptyRequestBody, V2ProjectGitStatus>(method: .get, path: path(id) + "/git"))
    }
    func initializeGit(_ id: String) async throws -> V2ProjectGitStatus {
        try await transport.send(HTTPRequest<EmptyRequestBody, V2ProjectGitStatus>(method: .post, path: path(id) + "/git/initialize"))
    }
    func gitSettings(_ id: String, enabled: Bool) async throws -> V2ProjectGitStatus {
        try await transport.send(HTTPRequest<V2ProjectGitSettings, V2ProjectGitStatus>(method: .post, path: path(id) + "/git/settings", body: .init(enabled: enabled)))
    }
    func previewGit(_ id: String, purpose: String) async throws -> V2ProjectGitPreview {
        try await transport.send(HTTPRequest<V2ProjectGitPreviewRequest, V2ProjectGitPreview>(method: .post, path: path(id) + "/git/preview", body: .init(purpose: purpose)))
    }
    func archiveGit(_ id: String, preview: V2ProjectGitPreview) async throws -> V2ProjectGitArchiveResult {
        try await transport.send(HTTPRequest<V2ProjectGitArchiveRequest, V2ProjectGitArchiveResult>(method: .post, path: path(id) + "/git/archive", body: .init(purpose: preview.purpose, token: preview.token)))
    }
    private func path(_ id: String) -> String { "/projects/" + id.v2URLPathComponentEncoded }
}
