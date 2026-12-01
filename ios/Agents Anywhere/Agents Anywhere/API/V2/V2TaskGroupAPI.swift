import Foundation

extension V2ProjectAPI {
    func taskGroups(_ project: String) async throws -> V2TaskGroupList {
        try await transport.send(HTTPRequest<EmptyRequestBody, V2TaskGroupList>(method: .get, path: "/task-groups",
            queryItems: [URLQueryItem(name: "projectId", value: project)]))
    }
    func selectTaskGroup(_ id: String, slot: Int) async throws -> V2TaskGroup {
        try await transport.send(HTTPRequest<V2TaskGroupSelection, V2TaskGroup>(method: .post,
            path: "/task-groups/" + id.v2URLPathComponentEncoded + "/select", body: .init(slot: slot)))
    }
    func mergeTaskGroup(_ id: String, operation: String) async throws -> V2TaskGroup {
        try await transport.send(HTTPRequest<V2TaskGroupMergeRequest, V2TaskGroup>(method: .post,
            path: "/task-groups/" + id.v2URLPathComponentEncoded + "/merge", body: .init(operationId: operation)))
    }
}
