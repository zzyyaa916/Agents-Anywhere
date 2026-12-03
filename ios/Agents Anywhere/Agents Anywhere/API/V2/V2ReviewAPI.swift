import Foundation
struct V2ReviewAPI {
 let transport: any HTTPTransport
 func get(_ session: String) async throws -> JSONValue {
  try await transport.send(HTTPRequest<EmptyRequestBody,JSONValue>(method:.get,path:"/sessions/"+session.v2URLPathComponentEncoded+"/review-loop"))
 }
 func execute(_ session: String, action: String, body: [String:JSONValue]) async throws -> JSONValue {
  guard ["enable","control"].contains(action) else { throw HTTPError.invalidResponse }
  return try await transport.send(HTTPRequest<[String:JSONValue],JSONValue>(method:.post,path:"/sessions/"+session.v2URLPathComponentEncoded+"/review-loop"+(action == "control" ? "/control" : ""),body:body))
 }
 func restore(_ session: String, checkpoint: String, operation: String) async throws -> JSONValue {
  try await transport.send(HTTPRequest<[String:JSONValue],JSONValue>(method:.post,path:"/sessions/"+session.v2URLPathComponentEncoded+"/checkpoints/"+checkpoint.v2URLPathComponentEncoded+"/restore",body:["operationId":.string(operation)]))
 }
}
