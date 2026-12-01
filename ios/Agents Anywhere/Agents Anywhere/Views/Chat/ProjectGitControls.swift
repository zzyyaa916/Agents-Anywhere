import SwiftUI

struct ProjectGitControls: View {
    @Bindable var repository: V2DashboardRepository
    let projectID: String
    @State private var status: V2ProjectGitStatus?
    @State private var preview: V2ProjectGitPreview?
    @State private var error: String?
    @State private var showsTools = false
    @State private var busy = false

    var body: some View {
        Button(status?.label ?? "Git 状态不可用") { showsTools = true }
            .font(.caption).foregroundStyle(.secondary)
            .task(id: projectID) { await refresh() }
            .sheet(isPresented: $showsTools) {
                NavigationStack {
                    Form {
                        Section("项目 Git") {
                            Text("已有仓库只读。普通目录默认 Git 化；每轮回复不会自动提交。")
                            if let status {
                                Text(status.root).font(.caption.monospaced())
                                Button(status.enabled ? "关闭默认 Git 化与存档" : "开启默认 Git 化与存档") {
                                    run { self.status = try await repository.gitSettings(projectID, enabled: !status.enabled) }
                                }
                                if status.kind == .folder {
                                    Button("初始化为 Git 仓库") { run { preview = try await repository.previewGit(projectID, purpose: "baseline") } }
                                        .disabled(!status.enabled || !status.eligible)
                                }
                                if status.enabled && (status.managed || status.kind == .folder && status.eligible) {
                                    Button("预览会话基线") { run { preview = try await repository.previewGit(projectID, purpose: "baseline") } }
                                    if status.managed {
                                        Button("用户验收并存档") { run { preview = try await repository.previewGit(projectID, purpose: "accepted") } }
                                    }
                                }
                            }
                        }
                        if let preview {
                            Section("将被存档的完整清单，请检查敏感文件") {
                                ForEach(Array(preview.files.enumerated()), id: \.offset) { _, file in
                                    Text("\(file.status) \(file.path) · \(file.bytes) B").font(.caption.monospaced())
                                }
                                if preview.files.isEmpty { Text("没有文件变化") }
                                if !preview.excluded.isEmpty { Text("排除：" + preview.excluded.joined(separator: "\n")) }
                                Button("确认清单并存档") {
                                    run { try await repository.archiveGit(projectID, preview: preview); self.preview = nil }
                                }
                            }
                        }
                        if let error { Text(error).foregroundStyle(.red) }
                    }
                    .disabled(busy || !repository.canWrite)
                    .navigationTitle("项目 Git")
                    .toolbar { ToolbarItem(placement: .confirmationAction) { Button("关闭") { preview = nil; showsTools = false }.disabled(busy) } }
                }.interactiveDismissDisabled(busy)
            }
    }
    private func refresh() async {
        do { status = try await repository.gitStatus(projectID); error = nil }
        catch { self.error = error.localizedDescription }
    }
    private func run(_ action: @escaping () async throws -> Void) {
        guard !busy else { return }
        busy = true; error = nil
        Task {
            defer { busy = false }
            do { try await action(); await refresh() }
            catch { self.error = error.localizedDescription }
        }
    }
}

struct ProjectGitBaselineSheet: View {
    let preview: V2ProjectGitPreview
    let decide: (Bool) -> Void
    var body: some View {
        NavigationStack {
            List {
                Text("确认后才初始化并存档以下完整清单；跳过后继续普通会话。")
                ForEach(Array(preview.files.enumerated()), id: \.offset) { _, file in
                    Text("\(file.status) \(file.path) · \(file.bytes) B").font(.caption.monospaced())
                }
                if !preview.excluded.isEmpty { Text("排除（含敏感文件）：" + preview.excluded.joined(separator: "\n")) }
                Button("确认清单并存档") { decide(true) }
                Button("跳过并继续会话") { decide(false) }
            }.navigationTitle("会话基线存档")
        }
    }
}
