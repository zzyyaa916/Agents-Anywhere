import Foundation
struct V2AutoResumeState: Decodable {
 let enabled: Bool
 let available: Bool
 let reason: String?
 let pending: Pending?
 struct Pending: Decodable {let state:String;let attempt:Int}
}
struct V2AutoResumeAPI {
 let transport: any HTTPTransport
 private struct Enabled: Encodable {let enabled:Bool}
 func state(sessionId:V2SessionID) async throws -> V2AutoResumeState {
  try await transport.send(HTTPRequest<EmptyRequestBody,V2AutoResumeState>(method:.get,path:"/sessions/\(sessionId.v2URLPathComponentEncoded)/auto-resume"))
 }
 func configure(sessionId:V2SessionID,enabled:Bool) async throws -> V2AutoResumeState {
  try await transport.send(HTTPRequest<Enabled,V2AutoResumeState>(method:.patch,path:"/sessions/\(sessionId.v2URLPathComponentEncoded)/auto-resume",body:Enabled(enabled:enabled)))
 }
}
