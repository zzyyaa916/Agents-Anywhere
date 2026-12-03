import Foundation

nonisolated struct V2Checkpoint: Decodable, Identifiable {
    struct Position: Decodable { let itemId: String; let orderSeq: Int; let updatedSeq: Int }
    let id: String
    let sessionId: String
    let name: String
    let createdAt: String
    let bytes: Int64
    let position: Position?
    let reviewRound: Int?
}
nonisolated struct V2CheckpointList: Decodable { let checkpoints: [V2Checkpoint] }
nonisolated enum V2CheckpointAction: String { case create, rename, delete, restore, fork }
