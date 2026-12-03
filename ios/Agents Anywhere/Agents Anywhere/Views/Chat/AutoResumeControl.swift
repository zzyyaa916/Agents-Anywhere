import SwiftUI
struct AutoResumeControl: View {
 let model: V2SessionModel
 @State private var data:V2AutoResumeState?
 @State private var busy=false
 @State private var error=""
 var body:some View {
  VStack(alignment:.leading){
   Toggle("限额恢复后自动续跑",isOn:Binding(get:{data?.available == true && data?.enabled == true},set:{enabled in
    busy=true
    Task {defer{busy=false};do{let next=try await model.autoResume(enabled:enabled);if model.isValid {data=next;error=""}}catch{self.error=error.localizedDescription}}
   })).disabled(busy || data?.available != true)
   Text(data?.available == true ? (data?.enabled == true ? "已开启，恢复时须服务端确认" : "已关闭") : data?.reason ?? "正在检查可用性")
   if let pending=data?.pending {Text("\(pending.state) · 连续续跑 \(pending.attempt)/3")}
   if !error.isEmpty {Text(error)}
  }.font(.caption).task(id:model.id){while !Task.isCancelled {
   do{let next=try await model.autoResume();if !Task.isCancelled {data=next;error=""}}catch{if !Task.isCancelled {self.error=error.localizedDescription}}
   try? await Task.sleep(for:.seconds(15))
  }}
 }
}
