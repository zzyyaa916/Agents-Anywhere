import { apiClient } from "@/lib/api"
export type ReviewLoop = { id:string; enabled:boolean; state:string; stage:string; pauseReason?:string; interruption?:{role:string;kind:string}|null; round:number; segmentRounds:number; exchanges:number; outcome?:string; question?:string; error?:string; reviewer:{runtime:string;runtimeId:string;selections:Record<string,string|null>}; history:{round:number;checkpointId:string;summary?:string;report:{verdict:string;issues:{id:string;file:string;line:number;summary:string;evidence:string;reproduce:string}[]};consensus:unknown[];disputes:unknown[]}[] }
export type ReviewState = {loop:ReviewLoop|null;states:Record<string,string>;reviewers:{runtime:string;runtimeId:string;label:string}[]}
const path=(id:string)=>`/sessions/${encodeURIComponent(id)}`
export const reviewApi={
 get:(token:string,id:string)=>apiClient.get<ReviewState>(path(id)+"/review-loop",{token}),
 enable:(token:string,id:string,body:Record<string,unknown>)=>apiClient.post<ReviewLoop>(path(id)+"/review-loop",body,{token}),
 control:(token:string,id:string,body:Record<string,unknown>)=>apiClient.post<ReviewLoop>(path(id)+"/review-loop/control",body,{token}),
 restore:(token:string,id:string,checkpoint:string,operationId:string)=>apiClient.post<{message:string;status?:string}>(path(id)+`/checkpoints/${encodeURIComponent(checkpoint)}/restore`,{operationId},{token}),
}
