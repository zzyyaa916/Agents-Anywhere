import SwiftUI

struct CheckpointControls: View {
    let model: V2SessionModel
    let idle: Bool
    @State private var points: [V2Checkpoint] = []
    @State private var name = ""
    @State private var names: [String: String] = [:]
    @State private var operations: [String: String] = [:]
    @State private var busy = false
    @State private var message: String?
    @State private var pending: Pending?
    private struct Pending { let action: V2CheckpointAction; let point: V2Checkpoint }
    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
        DisclosureGroup("检查点 · \(points.count)") {
            VStack(alignment: .leading, spacing: 8) {
                Text("文件存档；回退不删对话。每点 64 MiB，每会话 256 MiB / 50 点；忽略文件不存档。")
                if !idle { Text("请等待本轮结束后操作检查点。") }
                TextField("检查点名称（可选）", text: $name)
                HStack {
                    Button("打检查点") { run(.create, point: nil) }.disabled(busy || !idle)
                    Button("刷新检查点") { Task { await refresh() } }.disabled(busy)
                }
                ForEach(points) { point in
                    VStack(alignment: .leading) {
                        Text("\(point.createdAt) · \(point.bytes) B · 时间线 \(point.position.map { String($0.orderSeq) } ?? "空")")
                        TextField("检查点名称", text: Binding(get: { names[point.id] ?? point.name }, set: { names[point.id] = String($0.prefix(120)) }))
                        HStack {
                            Button("改名") { run(.rename, point: point) }.disabled(busy || (names[point.id] ?? point.name).trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                            Button("回退文件") { pending = .init(action: .restore, point: point) }.disabled(busy || !idle)
                            Button("从此点分叉") { pending = .init(action: .fork, point: point) }.disabled(busy || !idle)
                            Button("删除") { pending = .init(action: .delete, point: point) }.disabled(busy || !idle)
                        }
                    }.padding(.vertical, 4)
                }
            }
        }
        if let message { Text(message) }
        }
        .font(.caption)
        .task(id: model.id) { await refresh() }
        .alert(pending?.point.name ?? "检查点", isPresented: Binding(get: { pending != nil }, set: { if !$0 { pending = nil } })) {
            Button("取消", role: .cancel) { pending = nil }
            Button("确认", role: .destructive) { if let pending { run(pending.action, point: pending.point) }; pending = nil }
        } message: {
            Text(pending?.action == .restore ? "恢复文件并删除之后新增的非忽略文件；全部对话保留。会给 AI 发系统提示，启动一轮仅知悉、不修改文件的回复。" : pending?.action == .fork ? "使用当前 AI 从该点文件和之前的冻结上下文创建并启动新会话，原会话不变。" : "只删除此检查点，不删除会话或其他检查点。")
        }
    }
    private func refresh() async {
        do { points = try await model.checkpoints() }
        catch { message = error.localizedDescription }
    }
    private func run(_ action: V2CheckpointAction, point: V2Checkpoint?) {
        guard !busy else { return }; busy = true; message = nil
        let key = action.rawValue + ":" + (point?.id ?? "new")
        let operation = operations[key] ?? UUID().uuidString
        operations[key] = operation
        var body: [String: JSONValue] = [:]
        switch action {
        case .create: body["operationId"] = .string(operation); if !name.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty { body["name"] = .string(String(name.prefix(120))) }
        case .rename: body["name"] = .string(names[point!.id] ?? point!.name)
        case .restore: body["operationId"] = .string(operation)
        case .fork:
            guard let meta = model.metadata else { busy = false; return }
            body = ["operationId": .string(operation), "target": .object(["runtime": .string(meta.runtimeType ?? meta.runtime), "runtimeId": .string(meta.runtimeId ?? meta.runtime), "selections": .object([:])])]
        case .delete: break
        }
        Task {
            defer { busy = false }
            do {
                let result = try await model.checkpoint(point?.id, action: action, body: body)
                message = result["message"]?.stringValue ?? (action == .fork ? "分叉已创建，请从项目列表核查新会话。" : "检查点已更新")
                var completed = action != .restore || result["status"]?.stringValue == "complete"
                if action == .fork {
                    completed = false
                    if case let .array(candidates)? = result["candidates"], let candidate = candidates.first {
                        completed = candidate["phase"]?.stringValue == "sent"
                    }
                    if !completed { message = "分叉投递待确认，请从项目列表核查，勿重复启动。" }
                }
                if completed { operations[key] = nil }
                if action == .create { name = "" }
                await refresh()
            } catch { message = error.localizedDescription }
        }
    }
}
