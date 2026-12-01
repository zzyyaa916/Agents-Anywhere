import Foundation

struct V2CheckpointAPI {
    let transport: any HTTPTransport
    private func path(_ session: String) -> String { "/sessions/" + session.v2URLPathComponentEncoded + "/checkpoints" }
    func list(_ session: String) async throws -> V2CheckpointList {
        try await transport.send(HTTPRequest<EmptyRequestBody, V2CheckpointList>(method: .get, path: path(session)))
    }
    func mutate(_ session: String, checkpoint: String?, action: V2CheckpointAction, body: [String: JSONValue]) async throws -> JSONValue {
        var destination = path(session)
        if action != .create {
            guard let checkpoint else { throw HTTPError.invalidResponse }
            destination += "/" + checkpoint.v2URLPathComponentEncoded
        }
        let method: HTTPMethod
        switch action {
        case .create: method = .post
        case .rename: method = .patch
        case .delete: method = .delete
        case .restore, .fork: method = .post; destination += "/" + action.rawValue
        }
        return try await transport.send(HTTPRequest<[String: JSONValue], JSONValue>(method: method, path: destination, body: action == .delete ? nil : body))
    }
}
