import SwiftUI
struct ReviewLoopControls: View {
 let model: V2SessionModel
 @State private var data: JSONValue = .null
 @State private var command = ""
 @State private var selected = ""
 @State private var rounds = 3
 @State private var exchanges = 10
 @State private var timeout = 120
 @State private var decision = ""
 @State private var message = ""
 @State private var busy = false
 @State private var operations: [String:String] = [:]
 @State private var restore: String?
 private var loop: JSONValue? { if case .object? = data["loop"] { return data["loop"] }; return nil }
 private func array(_ value: JSONValue?) -> [JSONValue] { if case let .array(items)? = value { return items }; return [] }
 private func responses(_ value: JSONValue?) -> String {
  array(value).map { item in "\(item["id"]?.stringValue ?? "") · \(item["decision"]?.stringValue ?? "") · \(item["evidence"]?.stringValue ?? "")" }.joined(separator:"\n")
 }
 private func target(_ item: JSONValue, model: String? = nil) -> JSONValue {
  .object(["runtime":item["runtime"] ?? .null,"runtimeId":item["runtimeId"] ?? .null,"selections":.object(model.map{["model":.string($0)]} ?? [:])])
 }
 var body: some View {
  DisclosureGroup("自动审核 · \(loop?["outcome"]?.stringValue == "pass" ? "PASS（未合并）" : data["states"]?[loop?["state"]?.stringValue ?? ""]?.stringValue ?? "未开启")") {
   VStack(alignment:.leading) {
    Text("跨 AI 审核会实际测试并产生用量；PASS 永不自动合并。")
    Picker("审核方",selection:$selected){Text("请选择审核 AI").tag("");ForEach(array(data["reviewers"]),id:\.self){item in Text(item["label"]?.stringValue ?? "").tag(item["runtimeId"]?.stringValue ?? "")}}
    if loop == nil || loop?["outcome"]?.stringValue == "pass" || loop?["pauseReason"]?.stringValue == "interruption_cancelled" {
     TextField("受影响测试命令（输出用临时目录）",text:$command)
     Stepper("测试超时 \(timeout) 秒",value:$timeout,in:1...600)
     Stepper("审核轮数 \(rounds)",value:$rounds,in:1...10)
     Stepper("连续自动往返上限 \(exchanges)",value:$exchanges,in:1...10)
     Button("开启自动审核"){run("enable") { op in
      var body: [String:JSONValue] = ["operationId":.string(op),"authorization":.string("button"),"maxRounds":.number(Double(rounds)),"maxExchanges":.number(Double(exchanges)),"tests":.array([.object(["command":.string(command),"timeoutSeconds":.number(Double(timeout))])])]
      if let item=array(data["reviewers"]).first(where:{$0["runtimeId"]?.stringValue == selected}) { body["reviewer"]=target(item) }
      return try await model.review(action:"enable",body:body)
     }}.disabled(busy || command.isEmpty || selected.isEmpty)
    } else if let loop {
     Text("连续完整轮数 \(loop["segmentRounds"]?.displayString ?? "0") · 连续往返 \(loop["exchanges"]?.displayString ?? "") · 本周期轮次序号 \(loop["round"]?.displayString ?? "")")
     Text(loop["error"]?.stringValue ?? "")
     if loop["interruption"]?["role"]?.stringValue != nil {
      Text(loop["question"]?.stringValue ?? "")
      Button("从当前轮换人继续"){control("replace")}.disabled(busy || selected.isEmpty)
      Button("暂停本轮"){control("stop")}.disabled(busy)
     } else if loop["stage"]?.stringValue == "awaiting_tests" {
      TextField("本轮测试命令",text:$command)
      Button("确认测试并开始"){control("confirm_tests")}.disabled(busy || command.isEmpty)
     } else if loop["enabled"] == .bool(true) {Button("停止自动审核"){control("stop")}.disabled(busy)}
     else if loop["outcome"]?.stringValue != "pass" {
      Text(loop["question"]?.stringValue ?? "")
      TextField("争议裁决",text:$decision)
      Button("提交裁决并继续"){control("decide")}.disabled(busy || decision.isEmpty)
      if loop["reviewer"]?["runtime"]?.stringValue == "dsh" {
       Button("换更强一家继续"){control("upgrade")}.disabled(busy)
      }
      Button("明确继续审核"){control("resume")}.disabled(busy)
     }
     ForEach(array(loop["history"]),id:\.self){round in
      Text("第 \(round["round"]?.displayString ?? "") 轮 · \(round["summary"]?.stringValue ?? "")")
      Text("共识：\(responses(round["consensus"]))\n争议（不阻塞）：\(responses(round["disputes"]))")
      Button("回退本轮文件"){restore=round["checkpointId"]?.stringValue}.disabled(busy)
     }
    }
    if !message.isEmpty {Text(message)}
   }.font(.caption)
  }.task(id:model.id){while !Task.isCancelled {await refresh();try? await Task.sleep(for:.seconds(5))}}
  .alert("回退审核轮次文件",isPresented:Binding(get:{restore != nil},set:{if !$0 {restore=nil}})) {
   Button("取消",role:.cancel){restore=nil}
   Button("确认回退",role:.destructive){if let point=restore {run("restore:"+point){op in try await model.review(body:["operationId":.string(op)],checkpoint:point)}};restore=nil}
  } message:{Text("恢复文件并删除之后新增的非忽略文件；全部对话保留，给 AI 发送系统提示。")}
 }
 private func refresh() async {do{data=try await model.review()}catch{message=error.localizedDescription}}
 private func run(_ key:String, action:@escaping(String) async throws -> JSONValue){guard !busy else{return};busy=true;let op=operations[key] ?? UUID().uuidString;operations[key]=op;Task{defer{busy=false};do{let result=try await action(op);if result["status"]?.stringValue != "partial" {operations[key]=nil};message=result["message"]?.stringValue ?? "";await refresh()}catch{message=error.localizedDescription}}}
 private func control(_ action:String){run(action){op in
  var body:[String:JSONValue] = ["operationId":.string(op),"action":.string(action)]
  if action == "decide" {body["decision"] = .string(decision)}
  if action == "replace", let item=array(data["reviewers"]).first(where:{$0["runtimeId"]?.stringValue == selected}) {body["reviewer"]=target(item)}
  if action == "confirm_tests" {body["tests"] = .array([.object(["command":.string(command),"timeoutSeconds":.number(Double(timeout))])])}
  if action == "upgrade" {let choices=array(data["reviewers"]).filter{$0["runtime"]?.stringValue != "dsh"};if let item=choices.first(where:{$0["runtimeId"]?.stringValue == selected}) ?? choices.first {body["reviewer"]=target(item)}}
  return try await model.review(action:"control",body:body)
 }}
}
