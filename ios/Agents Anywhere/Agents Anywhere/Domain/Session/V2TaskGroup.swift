import Foundation

nonisolated struct V2TaskGroup: Decodable, Identifiable {
    struct Request: Decodable { let content: String }
    struct Candidate: Decodable { let phase: String; let sessionId: String?; let status: String? }
    struct Merge: Decodable {
        let status: String
        let message: String
        let targetBranch: String
        let commit: String?
        let mergedAt: String?
        let conflicts: [String]
        let cleanupPending: Bool
    }
    let id: String
    let phase: String
    let selected: Int?
    let base: String?
    let baseBranch: String?
    let mergeOperationId: String?
    let request: Request
    let candidates: [Candidate]
    let merge: Merge?
}
nonisolated struct V2TaskGroupList: Decodable { let groups: [V2TaskGroup] }
nonisolated struct V2TaskGroupSelection: Encodable { let slot: Int }
nonisolated struct V2TaskGroupMergeRequest: Encodable { let operationId: String }
