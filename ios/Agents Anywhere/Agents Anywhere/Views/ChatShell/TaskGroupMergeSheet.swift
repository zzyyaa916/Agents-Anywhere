import SwiftUI

struct TaskGroupMergeSheet: View {
    let repository: V2DashboardRepository
    let projectID: String
    let onOpen: (String) -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var groups: [V2TaskGroup] = []
    @State private var operations: [String: String] = [:]
    @State private var pending: V2TaskGroup?
    @State private var busy = false
    @State private var error: String?
    var body: some View {
        NavigationStack {
            List {
                if let error { Text(error).foregroundStyle(.red) }
                if groups.isEmpty { Text("暂无任务组，可在支持创建任务组的客户端开始任务。") }
                ForEach(groups) { group in
                    Section(group.request.content) {
                        if group.base == "conversation" { Text("普通会话没有 Git 分支，无法合并。") }
                        ForEach(Array(group.candidates.enumerated()), id: \.offset) { slot, candidate in
                            if candidate.phase != "discarded" {
                                if let id = candidate.sessionId { Button("打开方案 \(slot + 1) 会话") { dismiss(); onOpen(id) } }
                                if group.phase == "ready" && group.merge?.status != "merged" && candidate.phase == "sent" && ["idle", "error", "limited"].contains(candidate.status ?? "") {
                                    Button(group.selected == slot ? "已选为胜出者" : "选择方案 \(slot + 1) 为胜出者") {
                                        run { update(try await repository.selectTaskGroup(group.id, slot: slot)); operations[group.id] = nil }
                                    }.disabled(busy || !repository.canWrite)
                                }
                            }
                        }
                        if let result = group.merge {
                            Text(result.message)
                            if let commit = result.commit { Text(commit).font(.caption.monospaced()) }
                            if let time = result.mergedAt { Text(time).font(.caption) }
                            ForEach(result.conflicts, id: \.self) { Text($0).font(.caption.monospaced()) }
                            if result.status == "conflict", let slot = group.selected, group.candidates.indices.contains(slot), let id = group.candidates[slot].sessionId {
                                Button("重开胜出会话") { dismiss(); onOpen(id) }
                            }
                        }
                        if group.selected != nil && group.base != "conversation" {
                            if let branch = group.baseBranch {
                                Text("目标分支：" + branch)
                                let done = group.merge?.status == "merged" && group.merge?.cleanupPending == false
                                Button(done ? "已合并" : group.merge?.cleanupPending == true ? "重试落选清理" : "合并胜出方案") { pending = group }
                                    .disabled(done || busy || !repository.canWrite)
                            } else { Text("未记录基线分支，请重新创建 Git 任务组。") }
                        }
                    }
                }
            }
            .navigationTitle("任务组")
            .toolbar { SheetCloseToolbar { dismiss() } }
            .task { await reload() }
            .refreshable { await reload() }
            .alert("合并胜出方案？", isPresented: Binding(get: { pending != nil }, set: { if !$0 { pending = nil } })) {
                Button("取消", role: .cancel) { pending = nil }
                Button("确认合并并清理落选", role: .destructive) {
                    guard let group = pending else { return }; pending = nil
                    run {
                        let operation = group.phase == "merging" ? group.mergeOperationId ?? operations[group.id] ?? UUID().uuidString : operations[group.id] ?? UUID().uuidString
                        operations[group.id] = operation
                        let result = try await repository.mergeTaskGroup(group.id, operation: operation)
                        update(result)
                        if result.merge?.status != "merged" { operations[group.id] = nil }
                    }
                }
            } message: { Text("成功后删除全部落选工作区及分支（含未提交改动），保留胜出工作区；正本不干净或冲突即停止。") }
        }
    }
    private func update(_ group: V2TaskGroup) { groups = groups.map { $0.id == group.id ? group : $0 } }
    private func run(_ action: @escaping () async throws -> Void) {
        guard !busy else { return }; busy = true; error = nil
        Task { defer { busy = false }; do { try await action() } catch { self.error = error.localizedDescription } }
    }
    private func reload() async {
        do { groups = try await repository.taskGroups(projectID); error = nil }
        catch { self.error = error.localizedDescription }
    }
}
