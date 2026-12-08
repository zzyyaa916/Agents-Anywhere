from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

from agent_server.core.models import MessageCreateRequest, SessionCreateAndStartRequest
from agent_server.core.review_loop import (
    AuthorResponse,
    Enable,
    Feedback,
    Report,
    TestCommand,
    extract,
    review_instruction,
)
from agent_server.core.task_groups import CandidateTarget


class ReviewLoopService:
    def __init__(self, store, rpc, sessions, checkpoints=None, publish=None):
        self.store, self.rpc, self.sessions, self.checkpoints = (
            store,
            rpc,
            sessions,
            checkpoints,
        )
        self.publish = publish

    def checkpoint_service(self):
        if self.checkpoints is None:
            try:
                from agent_server.services.checkpoints import CheckpointService
            except ImportError as error:
                raise ValueError(
                    "dependency_unavailable: install session checkpoints with review internal entries"
                ) from error
            self.checkpoints = CheckpointService(
                self.store, self.rpc, self.sessions, self.publish
            )
        if not all(
            callable(getattr(self.checkpoints, name, None))
            for name in [
                "begin_review",
                "preflight_for_round",
                "create_for_round",
                "list_for_round",
                "get_for_round",
                "restore_for_round",
            ]
        ):
            raise ValueError(
                "dependency_unavailable: complete internal checkpoint round entries required"
            )
        return self.checkpoints

    async def author(self, session_id, user_id, *, writable=True):
        session = await self.store.get_session(session_id, user_id=user_id)
        if (
            not session.projectId
            or not session.cwd
            or (writable and (session.archived or not session.takeover))
        ):
            raise ValueError("review requires a writable author session")
        await self.store.get_project(session.projectId, user_id=user_id)
        return session

    async def reviewer(self, author, target=None):
        available = (
            await self.store.list_device_runtimes(
                author.connectorId, user_id=author.userId
            )
            if getattr(author, "userId", None)
            else await self.store.list_device_runtimes(author.connectorId)
        )
        candidates = [
            row
            for row in available
            if row.get("available")
            and row["runtimeType"] in {"codex", "claude", "dsh"}
            and row["runtimeType"] != author.runtime
        ]
        if target:
            if target.runtime == author.runtime:
                raise ValueError("author and reviewer must be different AI families")
            candidates = [
                row
                for row in candidates
                if row["runtimeId"] == target.runtimeId
                and row["runtimeType"] == target.runtime
            ]
        if not candidates:
            raise ValueError("no available reviewer from another AI family")
        first = candidates[0]
        return target or CandidateTarget(
            runtime=first["runtimeType"], runtimeId=first["runtimeId"]
        )

    async def apply_session_default(self, session_id, *, user_id):
        # Reuse the existing loop, reviewer selection, and test-scope gate.
        if await self.get(session_id, user_id=user_id):
            return
        author = await self.author(session_id, user_id)
        reviewer = await self.reviewer(author)
        preferences = await self.store.ai_preferences(user_id)
        return await self.enable(session_id, Enable(operationId="default-" + hashlib.sha256(session_id.encode()).hexdigest()[:40], reviewer=reviewer, maxExchanges=preferences["committeeMaxRounds"], tests=[]), user_id=user_id, user_intent=("settings", "新会话继承用户开启的审核闭环默认值；请确认测试范围"))

    async def user_message(self, session_id, message, *, user_id):
        intent = review_instruction(message.content)
        if not intent:
            return None
        mode, name = intent
        author = await self.author(session_id, user_id)
        available = await self.store.list_device_runtimes(
            author.connectorId, user_id=user_id
        )
        alias = {"claude code": "claude"}.get(name.casefold(), name.casefold())
        matches = [
            r
            for r in available
            if r.get("available")
            and alias
            in {
                str(r.get(k, "")).casefold()
                for k in ("runtimeType", "runtimeId", "name", "displayName")
            }
        ]
        if len(matches) != 1:
            raise ValueError("审核方不唯一或不可用，请选择具体的 AI 实例")
        target = matches[0]
        previous = await self.get(session_id, user_id=user_id)
        from uuid import uuid4

        operation = hashlib.sha256(
            (message.clientMessageId or str(uuid4())).encode()
        ).hexdigest()[:40]
        payload = Enable(
            operationId=operation,
            reviewer=CandidateTarget(
                runtime=target["runtimeType"], runtimeId=target["runtimeId"]
            ),
            tests=(previous or {}).get("config", {}).get("tests", []),
        )
        return await self.enable(
            session_id, payload, user_id=user_id, user_intent=(mode, message.content)
        )

    async def enable(self, session_id, payload: Enable, *, user_id, user_intent=None):
        if not payload.reviewer or not (
            payload.authorization == "button" or user_intent
        ):
            raise ValueError("请先点击审核并选择审核 AI，或在会话中明确指定审核方")
        if not payload.tests and not user_intent:
            raise ValueError("请指定本次审核的测试范围")
        author = await self.author(session_id, user_id)
        target = await self.reviewer(author, payload.reviewer)
        identifier = hashlib.sha256(
            f"{user_id}:{session_id}:{payload.operationId}".encode()
        ).hexdigest()[:40]
        try:
            previous = await self.store.get_review_loop(identifier, user_id=user_id)
        except KeyError:
            pass
        else:
            if previous["config"] != payload.model_dump(mode="json"):
                raise ValueError("operationId already used")
            return previous
        current = await self.store.session_review_loop(session_id, user_id=user_id)
        if current and (
            current["enabled"]
            or current.get("current", {}).get("path")
            or current.get("current", {}).get("preparing")
        ):
            raise ValueError("session already has an enabled or cleaning review loop")
        self.checkpoint_service()  # Fail before starting or charging any AI.
        cursor = max(
            (item.updatedSeq for item in await self.items(session_id)), default=0
        )
        state = {
            "authorization": {
                "mode": user_intent[0] if user_intent else "button",
                "text": user_intent[1] if user_intent else "",
                "reviewer": target.runtimeId,
            },
            "userCursor": cursor,
            "id": identifier,
            "userId": user_id,
            "authorSessionId": session_id,
            "connectorId": author.connectorId,
            "projectId": author.projectId,
            "root": author.cwd,
            "authorRuntime": author.runtime,
            "reviewer": target.model_dump(),
            "config": payload.model_dump(mode="json"),
            "enabled": True,
            "state": "pending_review",
            "stage": "pending" if payload.tests else "awaiting_tests",
            "round": 1,
            "segmentRounds": 0,
            "exchanges": 0,
            "observedEpoch": 0,
            "userEpoch": 0,
            "current": {},
            "history": [],
            "usageLinks": [],
            "feedbackOperations": {},
            "createdAt": datetime.now(UTC).isoformat(),
        }
        await self.rpc_call(state, "check_source", root=author.cwd)
        await self.checkpoint_service().begin_review(
            session_id, identifier, user_id=user_id
        )
        state = await self.store.create_review_loop(state)
        await self.notice(
            state,
            "authorization",
            "用户授权审核 · "
            + state["authorization"]["mode"]
            + " · "
            + target.runtimeId
            + "\n"
            + state["authorization"]["text"]
            + ("\n请填写本轮测试命令。" if not payload.tests else ""),
        )
        return state

    async def notice(self, state, key, text):
        return await self.feedback(
            state["authorSessionId"],
            Feedback(
                operationId=key + "-" + state["id"],
                source="inline",
                content=text,
                loopId=state["id"],
            ),
            user_id=state["userId"],
            notify_only=True,
        )

    async def get(self, session_id, *, user_id):
        await self.author(session_id, user_id, writable=False)
        return await self.store.session_review_loop(session_id, user_id=user_id)

    async def items(self, session_id):
        result, cursor = [], 0
        while True:
            page, more = await self.store.list_timeline_since(
                session_id=session_id, after_seq=cursor, limit=500
            )
            result.extend(page)
            if not more or not page:
                return sorted(result, key=lambda item: (item.orderSeq, item.id))
            next_cursor = max(item.updatedSeq for item in page)
            if next_cursor <= cursor:
                raise ValueError("timeline cursor did not advance")
            cursor = next_cursor

    async def idle(self, session_id, user_id):
        session = await self.store.get_session(session_id, user_id=user_id)
        return session.status == "idle" and not await self.store.get_active_run(
            session_id
        )

    async def observe_user(self, state):
        latest = await self.store.get_review_loop(state["id"], user_id=state["userId"])
        page = [
            item
            for item in await self.items(state["authorSessionId"])
            if item.updatedSeq > state.get("userCursor", 0)
        ]
        native_user = any(
            item.role == "user"
            and not str(item.content.get("text", "")).startswith(
                "[AA REVIEW " + state["id"]
            )
            for item in page
        )
        if page:
            state["userCursor"] = max(item.updatedSeq for item in page)
        if native_user:
            state["exchanges"] = 0
            state["segmentRounds"] = 0
        if latest.get("userEpoch", 0) != state.get("observedEpoch", 0):
            state["observedEpoch"] = latest["userEpoch"]
            state["exchanges"] = 0
            state["segmentRounds"] = 0
        if (
            state.get("pauseReason") in {"exchanges", "rounds"}
            and state["exchanges"] == 0
            and await self.clean(state)
        ):
            state.update(
                enabled=True,
                state="pending_review",
                stage="pending",
                pauseReason=None,
                current=state["current"] if state["current"].get("report") else {},
            )
            if state["current"].get("report"):
                state["stage"] = "report_ready"

    def fuse(self, state, reason):
        state.update(state="decision_required", enabled=False, pauseReason=reason)
        pending = state.get("current", {}).get("report", {}).get("issues", [])
        disputes = [
            item for round in state["history"] for item in round.get("disputes", [])
        ]
        state["question"] = (
            "请对这些争议作一个裁决，是否按共识继续？"
            + json.dumps(
                {"disputes": disputes, "pendingIssues": pending}, ensure_ascii=False
            )[:6000]
        )
        if reason == "delivery_unknown":
            state["question"] = (
                "上次自动投递结果未知；不会重发。请先核查原会话，再决定是否开始新尝试。"
                + state["question"]
            )

    async def send(self, state, session_id, content, role, key, create=None):
        if (
            not state.get("authorization")
            or not state["enabled"]
            or state.get("interruption")
        ):
            raise ValueError("当前闭环没有可派发的用户授权")
        current = state["current"]
        fence = (
            max((item.updatedSeq for item in await self.items(session_id)), default=0)
            if create is None
            else 0
        )
        message_id = (
            "review-" + hashlib.sha256((state["id"] + key).encode()).hexdigest()[:40]
        )
        prior_delivery = current.get("delivery", "sent")
        current.update(delivery="dispatching", fence=fence, clientMessageId=message_id)
        state["usageLinks"].append(
            {
                "loopId": state["id"],
                "round": state["history"][-1]["round"]
                if state.get("outcome") == "pass"
                else state["round"],
                "role": role,
                "authorSessionId": state["authorSessionId"],
                "reviewerSessionId": current.get("reviewerSessionId")
                or (
                    state["history"][-1]["reviewerSessionId"]
                    if state["history"]
                    else None
                ),
                "sessionId": session_id,
                "clientMessageId": message_id,
                "reviewLoop": True,
            }
        )
        if not await self.store.reserve_review_exchange(state):
            state["usageLinks"].pop()
            current["delivery"] = prior_delivery
            self.fuse(state, "exchanges")
            await self.store.save_review_loop(state)
            return False
        await self.store.save_review_loop(state)
        if create is not None:
            response = await self.sessions.create_and_start_session(
                create.model_copy(
                    update={"content": content, "clientMessageId": message_id}
                ),
                user_id=state["userId"],
                reserved_session_id=session_id,
            )
        else:
            response = await self.sessions.send_message(
                session_id,
                MessageCreateRequest(content=content, clientMessageId=message_id),
                user_id=state["userId"],
                automation=True,
                lifecycle_source="review",
            )
            if not response.ok:
                raise ValueError(
                    "automatic delivery rejected; inspect original session"
                )
        current["delivery"] = "sent"
        await self.store.save_review_loop(state)
        return True

    async def feedback(
        self,
        session_id,
        payload: Feedback,
        *,
        user_id,
        automation=False,
        state=None,
        notify_only=False,
    ):
        await self.author(session_id, user_id)
        content = f"[AA REVIEW {payload.loopId or 'feedback'} / {payload.source}]\n{payload.content}"
        if notify_only:
            from agent_server.core.models import TimelineItemIn

            identifier = (
                "review-feedback-"
                + hashlib.sha256(
                    (session_id + payload.operationId).encode()
                ).hexdigest()[:40]
            )
            body = {
                "kind": "notice",
                "code": "review_feedback",
                "text": content,
                "loopId": payload.loopId,
            }
            marker = TimelineItemIn(
                id=identifier,
                sessionId=session_id,
                type="system",
                status="done",
                role="system",
                content=body,
                source={"runtime": "platform"},
                orderSeq=0,
                contentHash=hashlib.sha256(content.encode()).hexdigest(),
            )
            written = await self.store.upsert_timeline_item(
                session_id=session_id, item=marker, append=True
            )
            if self.publish:
                await self.publish(
                    session_id,
                    {
                        "sessionId": session_id,
                        "nextSeq": written.item.updatedSeq,
                        "item": written.item.model_dump(mode="json"),
                    },
                )
            return True
        if automation:
            return await self.send(
                state, session_id, content, "author", payload.operationId
            )
        identifier = (
            "feedback-"
            + hashlib.sha256((session_id + payload.operationId).encode()).hexdigest()[
                :40
            ]
        )
        fresh, status = await self.store.claim_review_feedback(
            identifier, session_id, hashlib.sha256(content.encode()).hexdigest()
        )
        if not fresh:
            return {
                "status": status,
                "message": "已投递"
                if status == "sent"
                else "投递结果待核查，不会重复发送",
            }
        await self.store.note_review_user(session_id)
        try:
            result = await self.sessions.send_message(
                session_id,
                MessageCreateRequest(content=content, clientMessageId=identifier),
                user_id=user_id,
                automation=True,
                lifecycle_source="review",
            )
            status = "sent" if result.ok else "failed"
        except Exception:  # noqa: BLE001 - preserve possibly paid delivery uncertainty
            status = "unknown"
        await self.store.finish_review_feedback(identifier, status)
        return {
            "status": status,
            "message": "已投递" if status == "sent" else "投递结果待核查，不会重复发送",
        }

    async def rpc_call(self, state, action, **extra):
        return await self.rpc.request(
            state["connectorId"],
            "review." + action,
            {"loopId": state["id"], "round": state["round"], **extra},
            timeout=180,
        )

    async def clean(self, state):
        current = state["current"]
        if current.get("path") or current.get("preparing"):
            sid = current.get("reviewerSessionId")
            if sid:
                try:
                    participant = await self.store.get_session(
                        sid, user_id=state["userId"]
                    )
                    if participant.status not in {
                        "limited",
                        "error",
                    } and not await self.idle(sid, state["userId"]):
                        return False
                except KeyError:
                    sid = None
            if sid:
                session = await self.store.get_session(sid, user_id=state["userId"])
                body = {
                    "operationId": hashlib.sha256(
                        f"{state['id']}:{state['round']}:{sid}:cleanup".encode()
                    ).hexdigest()[:32],
                    "connectorId": state["connectorId"],
                    "protectedPaths": [state["root"]],
                    "sessions": [
                        {
                            "sessionId": sid,
                            "runtime": session.runtime,
                            "runtimeId": session.runtimeId,
                            "externalSessionId": session.externalSessionId,
                            "cwd": session.cwd,
                        }
                    ],
                }
                prepared = await self.rpc.request(
                    state["connectorId"], "history.cleanup.prepare", body, timeout=300
                )
                plan = {"request": body, "receipt": prepared["receipt"]}
                await self.rpc.request(
                    state["connectorId"], "history.cleanup.commit", plan, timeout=120
                )
                await self.rpc.request(
                    state["connectorId"], "history.cleanup.release", plan, timeout=60
                )
            await self.rpc_call(state, "cleanup")
            current.pop("path", None)
            current.pop("preparing", None)
            if sid:
                # Keep only report/test receipts and usage associations, not raw dialogue.
                await self.store.purge_review_timeline(sid)
                await self.store.set_session_archived(sid, True)
        return True

    async def finish(self, state, report, response=None):
        current = state["current"]
        history = {
            "round": state["round"],
            "report": report,
            "tests": current["tests"],
            "authorSessionId": state["authorSessionId"],
            "reviewerSessionId": current["reviewerSessionId"],
            "consensus": [],
            "disputes": [],
        }
        if response:
            for item in response.responses:
                if item.decision in {"accept", "partial"}:
                    history["consensus"].append(item.model_dump())
                if item.decision in {"reject", "partial"}:
                    history["disputes"].append(item.model_dump())
            history["summary"] = response.summary
        else:
            history["consensus"] = [
                item for previous in state["history"] for item in previous["consensus"]
            ]
            history["summary"] = "审核通过；未合并。"
        # Stable operation IDs make checkpoint retries safe after Server restart.
        point = await self.checkpoint_service().create_for_round(
            state["authorSessionId"],
            f"review-{state['id']}-{state['round']}",
            state["round"],
            user_id=state["userId"],
            loop_id=state["id"],
            name=f"审核第 {state['round']} 轮",
        )
        history["checkpointId"] = point["id"]
        from agent_server.core.models import TimelineItemIn

        text = (
            "审核轮次共识清单："
            + json.dumps(history["consensus"], ensure_ascii=False)
            + "\n争议（不阻塞）："
            + json.dumps(history["disputes"], ensure_ascii=False)
        )
        content = {
            "kind": "notice",
            "code": "review_consensus",
            "text": text,
            "loopId": state["id"],
            "round": state["round"],
        }
        marker = TimelineItemIn(
            id=f"review-consensus-{state['id']}-{state['round']}",
            sessionId=state["authorSessionId"],
            type="system",
            status="done",
            role="system",
            content=content,
            source={"runtime": "platform"},
            orderSeq=0,
            contentHash=hashlib.sha256(
                json.dumps(content, sort_keys=True).encode()
            ).hexdigest(),
        )
        written = await self.store.upsert_timeline_item(
            session_id=state["authorSessionId"], item=marker, append=True
        )
        if self.publish:
            await self.publish(
                state["authorSessionId"],
                {
                    "sessionId": state["authorSessionId"],
                    "nextSeq": written.item.updatedSeq,
                    "item": written.item.model_dump(mode="json"),
                },
            )
        if state.pop("hasPausedSnapshot", False):
            await self.rpc_call(state, "release_snapshot", root=state["root"])
        history["authorWorkId"] = (state.get("current") or {}).get("authorWorkId")
        state["history"].append(history)
        state["segmentRounds"] += 1
        state["current"] = {}
        state["round"] += 1
        state.update(state="pending_review", stage="pending")
        if report["verdict"] == "pass":
            state.update(enabled=False, outcome="pass")
        elif state["segmentRounds"] >= state["config"]["maxRounds"]:
            self.fuse(state, "rounds")
        await self.store.save_review_loop(state)

    async def assistant(self, session_id, fence):
        messages = [
            item
            for item in await self.items(session_id)
            if item.updatedSeq > fence
            and item.role == "assistant"
            and item.type == "message"
            and item.status == "done"
        ]
        return messages[-1].content.get("text", "") if messages else None

    async def verify_tests(self, state, report):
        items = {
            item.id: item
            for item in await self.items(state["current"]["reviewerSessionId"])
        }
        commands = {
            TestCommand(**item).invocation() for item in state["config"]["tests"]
        }
        receipts = []
        for reference in report.tests:
            item = (
                items.get(reference.itemId)
                if reference.itemId
                else next(
                    (
                        item
                        for item in reversed(list(items.values()))
                        if item.type == "tool"
                        and item.content.get("command") == reference.command
                    ),
                    None,
                )
            )
            if not item or item.type != "tool" or item.status not in {"done", "failed"}:
                raise ValueError(
                    "test evidence must reference a completed native tool item"
                )
            content = item.content
            if (
                content.get("command") not in commands
                or type(content.get("exitCode")) is not int
            ):
                raise ValueError("test command/timeout/exit code not verified")
            output = str(content.get("output", ""))
            receipts.append(
                {
                    "itemId": item.id,
                    "command": content["command"],
                    "exitCode": content["exitCode"],
                    "output": output[:8000],
                    "outputTruncated": len(output) > 8000,
                    "outputHash": hashlib.sha256(output.encode()).hexdigest(),
                }
            )
        if {item["command"] for item in receipts} != commands:
            raise ValueError("all affected tests must actually run with timeout")
        if report.verdict == "pass" and any(item["exitCode"] != 0 for item in receipts):
            raise ValueError("PASS requires passing tests")
        return receipts

    async def ready_report(self, state, author):
        current = state["current"]
        report = current["report"]
        if not await self.clean(state):
            return
        if report["verdict"] == "pass":
            # A PASS is a timeline notice, never an AI turn that could decide to merge.
            await self.feedback(
                author.id,
                Feedback(
                    operationId=f"pass-{state['id']}-{state['round']}",
                    source="ai",
                    loopId=state["id"],
                    content="审核 PASS；未合并，等待用户决定。"
                    + json.dumps(report, ensure_ascii=False),
                ),
                user_id=state["userId"],
                automation=True,
                state=state,
                notify_only=True,
            )
            await self.finish(state, report)
        else:
            state.update(state="needs_changes", stage="author")
            results = [
                {
                    "exitCode": item["exitCode"],
                    "output": str(item.get("output", ""))[:300],
                }
                for item in current["tests"]
            ]
            await self.feedback(
                author.id,
                Feedback(
                    operationId=f"report-{state['id']}-{state['round']}",
                    source="ai",
                    loopId=state["id"],
                    content=json.dumps(report, ensure_ascii=False)
                    + "\n实际测试结果（长输出取摘要）："
                    + json.dumps(results, ensure_ascii=False)
                    + '\n请逐条处理后输出 ```aa-response\n{"responses":[{"id":"问题ID","decision":"accept或reject或partial","evidence":"驳回/部分接受证据"}],"summary":"共识与变更摘要"}\n```；争议单列，不阻断共识。',
                ),
                user_id=state["userId"],
                automation=True,
                state=state,
            )

    async def record_pause(self, state):
        wait = state["interruption"]
        if not wait.get("notified"):
            await self.notice(
                state,
                f"pause-{state['round']}-{state['exchanges']}",
                state["question"] + "（" + wait["kind"] + "）",
            )
            wait["notified"] = True
            await self.store.save_review_loop(state)
        if not wait.get("snapshot"):
            result = await self.rpc_call(state, "freeze", root=state["root"])
            wait["snapshot"] = result["snapshot"]
            await self.store.save_review_loop(state)

    async def replace_participant(self, state, payload):
        wait = state["interruption"]
        if not payload.reviewer:
            raise ValueError("请选择接管的 AI")
        author = await self.author(state["authorSessionId"], state["userId"])
        target = await self.reviewer(author, payload.reviewer)
        if target.runtime == state["reviewer"]["runtime"] or (
            wait["role"] == "author"
            and target.runtime == state.get("repairTarget", {}).get("runtime")
        ):
            raise ValueError("请选择不同于当前两方的 AI")
        await self.record_pause(state)
        # Capture context before disposing of the old reviewer timeline.
        context = [
            str(item.content.get("text", ""))[:2000]
            for item in await self.items(wait["sessionId"])
            if item.role in {"user", "assistant"}
        ]
        current = state["current"]
        if not await self.clean(state):
            raise ValueError("等待中断的运行时停止，再接管当前轮")
        state["reviewAttempt"] = state.get("reviewAttempt", 0) + 1
        sid = (
            "sess_tg_"
            + hashlib.sha256((state["id"] + payload.operationId).encode()).hexdigest()[
                :32
            ]
        )
        prepared = await self.rpc_call(
            state,
            "prepare",
            root=author.cwd,
            reviewer=target.runtime,
            sessionId=author.id,
            reviewRound=state["round"],
            resumeSnapshot=wait["snapshot"],
        )
        current.update(prepared)
        current["reviewerSessionId"] = sid
        if wait["role"] == "author":
            current["repairSessionId"] = sid
            state["repairTarget"] = target.model_dump()
            instruction = (
                "继续修复当前轮报告。工作区只读，快递员代为应用修改。若有修改，输出一个 "
                "aa-patch 围栏（git unified diff），并按原协议输出 aa-response。报告："
                + json.dumps(current["report"], ensure_ascii=False)
            )
        else:
            state["reviewer"] = target.model_dump()
            instruction = (
                "继续审核当前轮。执行以下带超时测试并输出 aa-review JSON 报告，"
                "包含 verdict、score、tests、issues 及逐项证据。\n"
                + "\n".join(
                    TestCommand(**t).invocation() for t in state["config"]["tests"]
                )
            )
        prompt = (
            "[AA REVIEW "
            + state["id"]
            + "]\n"
            + instruction
            + "\n"
            + prepared["gitCommand"]
            + "\n"
            + prepared["diff"]
            + "\n中断前上下文：\n"
            + "\n".join(context)[-16000:]
        )
        state.update(
            enabled=True,
            stage=wait["role"],
            state="reviewing" if wait["role"] == "reviewer" else "needs_changes",
            pauseReason=None,
            handledInterruption=wait,
            interruption=None,
            hasPausedSnapshot=True,
        )
        state.setdefault("controls", []).append(payload.operationId)
        await self.store.save_review_loop(state)
        create = SessionCreateAndStartRequest(
            connectorId=author.connectorId,
            projectId=author.projectId,
            cwd=prepared["path"],
            title=f"接管第 {state['round']} 轮",
            content=prompt,
            **target.model_dump(),
        )
        try:
            await self.send(
                state, sid, prompt, wait["role"], payload.operationId, create=create
            )
        except Exception as error:
            state["error"] = str(error)[:1500]
            self.fuse(state, "delivery_unknown")
            await self.store.save_review_loop(state)
            raise

    async def step(self, identifier, *, user_id):
        if not await self.store.claim_review_loop(identifier, user_id=user_id):
            return
        try:
            state = await self.store.get_review_loop(identifier, user_id=user_id)
            if state.get("supersededBy") or not state.get("authorization"):
                return
            if state.get("interruption"):
                await self.record_pause(state)
                return
            await self.observe_user(state)
            await self.store.save_review_loop(state)
            if state.get("interruption"):
                await self.record_pause(state)
                return
            if state.get("current", {}).get("delivery") == "dispatching":
                self.fuse(state, "delivery_unknown")
            if not state["enabled"]:
                await self.clean(state)
                await self.store.save_review_loop(state)
                return
            author = await self.author(state["authorSessionId"], user_id)
            stage = state["stage"]
            if stage == "pending":
                if not await self.idle(author.id, user_id):
                    return
                if state["segmentRounds"] >= state["config"]["maxRounds"]:
                    self.fuse(state, "rounds")
                elif state["exchanges"] >= state["config"]["maxExchanges"]:
                    self.fuse(state, "exchanges")
                else:
                    await self.reviewer(author, CandidateTarget(**state["reviewer"]))
                    await self.checkpoint_service().preflight_for_round(
                        author.id,
                        f"review-{state['id']}-{state['round']}",
                        state["round"],
                        loop_id=state["id"],
                        user_id=user_id,
                    )
                    state["reviewAttempt"] = state.get("reviewAttempt", 0) + 1
                    # R1: a pass only satisfies the review obligation of the
                    # work that was current when this round was prepared.
                    read_lifecycle = getattr(self.store, "read_execution_lifecycle", None)
                    lifecycle = (await read_lifecycle(author.id))[0] if read_lifecycle else None
                    state["current"] = {"preparing": True,
                                        "authorWorkId": lifecycle["work"]["workId"] if lifecycle else None}
                    await self.store.save_review_loop(state)
                    prepared = await self.rpc_call(
                        state,
                        "prepare",
                        root=author.cwd,
                        reviewer=state["reviewer"]["runtime"],
                        sessionId=author.id,
                        reviewRound=state["round"],
                    )
                    sid = (
                        "sess_tg_"
                        + hashlib.sha256(
                            f"{identifier}:{state['round']}:{state['reviewAttempt']}:review".encode()
                        ).hexdigest()[:32]
                    )
                    state["current"] = {**prepared, "reviewerSessionId": sid,
                                        "authorWorkId": state["current"].get("authorWorkId")}
                    state.update(state="reviewing", stage="reviewer")
                    await self.store.save_review_loop(state)
                    commands = [
                        TestCommand(**item).invocation()
                        for item in state["config"]["tests"]
                    ]
                    prompt = (
                        "[AA REVIEW "
                        + identifier
                        + "]\n只读审核；不得修改作者文件，不得合并。Git 属主调用方式：\n"
                        + prepared["gitCommand"]
                        + "\n必须实际用工具逐条执行以下带超时测试（缓存与产物用工作区外临时目录）：\n"
                        + json.dumps(commands, ensure_ascii=False)
                        + "\n按四项0–4量表 correctness/safety/tests/maintainability 评分。问题必须 file,line,evidence（该行原文）,reproduce,summary,id。"
                        + '\n最后输出 ```aa-review\n{"verdict":"pass或changes","score":{"correctness":3,"safety":3,"tests":3,"maintainability":4},"tests":[{"command":"上面完整带超时命令"}],"issues":[]}\n```。不可伪造测试。\nDiff:\n'
                        + prepared["diff"]
                    )
                    if state["authorization"]["mode"] == "forward_review":
                        context = [
                            str(item.content.get("text", ""))[:2000]
                            for item in await self.items(author.id)
                            if item.role in {"user", "assistant"}
                        ]
                        prompt += (
                            "\n转发的用户指令及来源上下文：\n"
                            + state["authorization"]["text"]
                            + "\n"
                            + "\n".join(context)[-16000:]
                        )
                    payload = SessionCreateAndStartRequest(
                        connectorId=author.connectorId,
                        projectId=author.projectId,
                        cwd=prepared["path"],
                        title=f"审核 {state['round']}",
                        content=prompt,
                        **state["reviewer"],
                    )
                    await self.send(
                        state,
                        sid,
                        prompt,
                        "reviewer",
                        f"round-{state['round']}-review",
                        create=payload,
                    )
            elif stage == "reviewer":
                current = state["current"]
                sid = current["reviewerSessionId"]
                if not await self.idle(sid, user_id):
                    return
                text = await self.assistant(sid, current.get("fence", 0))
                if text is None:
                    return
                try:
                    report = extract(text, "aa-review", Report)
                    receipts = await self.verify_tests(state, report)
                    await self.rpc_call(
                        state,
                        "verify",
                        issues=[item.model_dump() for item in report.issues],
                    )
                except (ValueError, TypeError, KeyError) as error:
                    state["error"] = "report_rejected: " + str(error)[:1000]
                    await self.send(
                        state,
                        sid,
                        "报告整条退回："
                        + state["error"]
                        + "。重新实跑缺失测试并按协议提交；不要重复无证据的问题。",
                        "reviewer",
                        f"repair-{state['round']}-{state['exchanges']}",
                    )
                else:
                    current.update(report=report.model_dump(), tests=receipts)
                    state["stage"] = "report_ready"
                    state.setdefault("reviewReports", []).append(
                        {
                            "round": state["round"],
                            "report": report.model_dump(),
                            "tests": receipts,
                        }
                    )
                    await self.store.save_review_loop(state)
                    await self.ready_report(state, author)
            elif stage == "report_ready":
                await self.ready_report(state, author)
            elif stage == "author":
                repair_id = state["current"].get("repairSessionId", author.id)
                if not await self.idle(repair_id, user_id):
                    return
                text = await self.assistant(repair_id, state["current"].get("fence", 0))
                if text is None:
                    return
                try:
                    response = extract(text, "aa-response", AuthorResponse)
                    expected = {
                        item["id"] for item in state["current"]["report"]["issues"]
                    }
                    if {item.id for item in response.responses} != expected or len(
                        response.responses
                    ) != len(expected):
                        raise ValueError("respond exactly once to each issue")
                except (ValueError, TypeError) as error:
                    state["error"] = "response_rejected: " + str(error)[:1000]
                    await self.feedback(
                        repair_id,
                        Feedback(
                            operationId=f"response-{identifier}-{state['exchanges']}",
                            source="ai",
                            loopId=identifier,
                            content=state["error"],
                        ),
                        user_id=user_id,
                        automation=True,
                        state=state,
                    )
                else:
                    if repair_id != author.id:
                        import re

                        patches = re.findall(r"```aa-patch\s*\n(.*?)```", text, re.S)
                        if len(patches) > 1:
                            raise ValueError("只允许一个修复补丁")
                        if patches:
                            await self.rpc_call(state, "apply_repair", patch=patches[0])
                        await self.clean(state)
                    await self.finish(state, state["current"]["report"], response)
            await self.store.save_review_loop(state)
        except Exception as error:  # noqa: BLE001 - persist failure and stop automation, never replay paid calls
            if "state" in locals():
                state["error"] = str(error)[:1500]
                self.fuse(state, "error")
                await self.store.save_review_loop(state)
        finally:
            await self.store.release_review_loop(identifier, user_id=user_id)

    async def control(self, session_id, payload, *, user_id):
        state = await self.get(session_id, user_id=user_id)
        if not state:
            raise ValueError("no review loop")
        if not await self.store.claim_review_loop(state["id"], user_id=user_id):
            raise ValueError("review operation in progress")
        try:
            state = await self.store.get_review_loop(state["id"], user_id=user_id)
            if payload.operationId in state.get("controls", []):
                return state
            if state.get("pauseReason") == "interruption_cancelled":
                raise ValueError("该轮待续记录已作废")
            if state.get("interruption"):
                if payload.action == "replace":
                    await self.replace_participant(state, payload)
                    return state
                if payload.action != "stop":
                    raise ValueError("请在当前询问中选择换人或暂停")
                wait = state["interruption"]
                state.update(
                    handledInterruption=wait,
                    interruption=None,
                    pauseReason="interruption_cancelled",
                    enabled=False,
                )
                await self.store.save_review_loop(state)
                await self.clean(state)
                await self.rpc_call(state, "release_snapshot", root=state["root"])
                state.setdefault("controls", []).append(payload.operationId)
                await self.store.save_review_loop(state)
                return state
            if payload.action == "replace":
                raise ValueError("没有等待接管的审核中断")
            if not state.get("authorization") and payload.action != "stop":
                raise ValueError("请重新明确授权审核")
            if state.get("stage") == "awaiting_tests" and payload.action not in {
                "confirm_tests",
                "stop",
            }:
                raise ValueError("请先指定本次审核的测试范围")
            if payload.action == "confirm_tests":
                if (
                    state["stage"] != "awaiting_tests"
                    or not payload.tests
                    or not state["enabled"]
                ):
                    raise ValueError("当前没有待确认的测试范围")
                state["config"]["tests"] = [test.model_dump() for test in payload.tests]
                state["stage"] = "pending"
            elif payload.action == "stop":
                state.update(enabled=False, pauseReason="user_stop")
                sid = state.get("current", {}).get("reviewerSessionId")
                if sid and not await self.idle(sid, user_id):
                    await self.sessions.interrupt_session_internal(sid, user_id=user_id)
                await self.clean(state)
            else:
                if payload.action == "resume" and state.get("pauseReason") in {
                    "rounds",
                    "exchanges",
                }:
                    raise ValueError(
                        "answer the dispute question (DSH may choose a stronger reviewer)"
                    )
                if not await self.clean(state):
                    raise ValueError("reviewer must finish before resuming")
                if payload.action == "upgrade":
                    target = await self.reviewer(
                        await self.author(session_id, user_id), payload.reviewer
                    )
                    if state["reviewer"]["runtime"] != "dsh" or target.runtime not in {
                        "codex",
                        "claude",
                    }:
                        raise ValueError(
                            "only a DSH reviewer can upgrade to a different stronger AI family"
                        )
                    state["reviewer"] = target.model_dump()
                if payload.action == "decide" and not payload.decision.strip():
                    raise ValueError("answer the consolidated dispute question")
                state.update(
                    enabled=True,
                    state="pending_review",
                    stage="pending",
                    pauseReason=None,
                    exchanges=0,
                    segmentRounds=0,
                    current={},
                )
                if payload.decision:
                    await self.feedback(
                        session_id,
                        Feedback(
                            operationId=payload.operationId,
                            source="inline",
                            loopId=state["id"],
                            content=payload.decision,
                        ),
                        user_id=user_id,
                    )
            state.setdefault("controls", []).append(payload.operationId)
            await self.store.save_review_loop(state)
            return state
        finally:
            await self.store.release_review_loop(state["id"], user_id=user_id)
