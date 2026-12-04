from agent_server.core.skills import NAME, source_candidate


class SkillsService:
    def __init__(self, store, rpc):
        self.store, self.rpc = store, rpc

    async def own(self, user_id, connector_id, runtime_id):
        connector = await self.store.get_connector(connector_id)
        if connector.userId != user_id:
            raise KeyError(connector_id)
        row = await self.store.get_device_runtime(
            connector_id, runtime_id, user_id=user_id
        )
        return row["runtimeType"]

    async def listing(self, user_id, connector_id, runtime_id):
        runtime = await self.own(user_id, connector_id, runtime_id)
        result = await self.rpc.request(
            connector_id,
            "skills.list",
            {"runtimeId": runtime_id, "runtime": runtime},
            timeout=30,
        )
        preferences = await self.store.skill_preferences(
            user_id, connector_id, runtime_id
        )
        return {
            **result,
            "skills": [
                {
                    **row,
                    **preferences.get(row["name"], {"isDefault": False, "useCount": 0}),
                }
                for row in result["skills"]
            ],
        }

    async def install(self, user_id, payload):
        runtime = await self.own(user_id, payload.connectorId, payload.runtimeId)
        candidate = source_candidate(payload.source, payload.skill)
        if candidate is None:
            raise ValueError("unrecognized_skill_source")
        result = await self.rpc.request(
            payload.connectorId,
            "skills.install",
            {
                "runtimeId": payload.runtimeId,
                "runtime": runtime,
                "source": candidate["source"],
                "ref": payload.ref or candidate["ref"],
                "directory": payload.directory or candidate["directory"],
                "skill": payload.skill or candidate["skill"],
            },
            timeout=120,
        )
        return result

    async def default(self, user_id, name, payload):
        rows = await self.listing(user_id, payload.connectorId, payload.runtimeId)
        if not any(r["name"] == name for r in rows["skills"]):
            raise KeyError(name)
        await self.store.set_skill_default(
            user_id, payload.connectorId, payload.runtimeId, name, payload.isDefault
        )
        return {"ok": True}

    async def delete(self, user_id, connector_id, runtime_id, name):
        runtime = await self.own(user_id, connector_id, runtime_id)
        if not NAME.fullmatch(name):
            raise ValueError("invalid_skill_name")
        result = await self.rpc.request(
            connector_id,
            "skills.delete",
            {"runtimeId": runtime_id, "runtime": runtime, "name": name},
            timeout=30,
        )
        if result.get("ok"):
            await self.store.delete_skill_preferences(
                user_id,
                connector_id,
                runtime_id,
                name,
                shared=result.get("scope") == "device",
            )
        return result

    async def recommendations(self, user_id, connector_id, runtime_id, project_id=None):
        runtime = await self.own(user_id, connector_id, runtime_id)
        project = None
        if project_id:
            project = await self.store.get_project(project_id, user_id=user_id)
            if project.connectorId != connector_id:
                raise KeyError(project_id)
        recent = await self.store.list_sessions(
            user_id=user_id, project_id=project_id, limit=20
        )
        preferences = await self.store.skill_preferences(
            user_id, connector_id, runtime_id
        )
        mcp = await self.store.runtime_mcp_entries(connector_id, runtime_id)
        # Only locally inspected candidates, never remote popularity or invented names.
        return await self.rpc.request(
            connector_id,
            "skills.recommendations",
            {
                "runtimeId": runtime_id,
                "runtime": runtime,
                "root": project.workspacePath if project else None,
                "recentTasks": " ".join(s.title or "" for s in recent),
                "habits": " ".join(
                    [n for n, p in preferences.items() if p["useCount"]]
                    + [str(m.get("id", "")) for m in mcp]
                ),
            },
            timeout=30,
        )
