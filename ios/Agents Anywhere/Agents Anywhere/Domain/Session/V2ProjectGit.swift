import Foundation

nonisolated struct V2ProjectGitStatus: Decodable {
    enum Kind: String, Decodable { case repository, folder }
    let kind: Kind
    let managed: Bool
    let enabled: Bool
    let eligible: Bool
    let needsBaseline: Bool
    let root: String
    var label: String { (kind == .repository ? "Git 仓库" : "普通文件夹") + (needsBaseline ? " · 待确认基线" : "") }
}
nonisolated struct V2ProjectGitPreview: Decodable {
    struct File: Decodable { let path: String; let status: String; let bytes: Int64 }
    let purpose: String
    let token: String
    let files: [File]
    let excluded: [String]
}
nonisolated struct V2ProjectGitSettings: Encodable { let enabled: Bool }
nonisolated struct V2ProjectGitPreviewRequest: Encodable { let purpose: String }
nonisolated struct V2ProjectGitArchiveRequest: Encodable { let purpose: String; let token: String }
nonisolated struct V2ProjectGitArchiveResult: Decodable { let commit: String; let changed: Bool }
