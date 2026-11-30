"""Git requests always use an account-owned project's Connector and canonical root."""

from typing import Any, Protocol


class ProjectGitRepository(Protocol):
    async def get_project(self, project_id: str, *, user_id: str) -> Any: ...


class ProjectGitRpc(Protocol):
    async def request(
        self, connector_id: str, method: str, params: dict, *, timeout: float
    ) -> Any: ...


async def project_git_request(
    store: ProjectGitRepository,
    rpc: ProjectGitRpc,
    project_id: str,
    user_id: str,
    action: str,
    params: dict | None = None,
):
    project = await store.get_project(project_id, user_id=user_id)
    return await rpc.request(
        project.connectorId,
        "project.git." + action,
        {**(params or {}), "root": project.workspacePath},
        timeout=180,
    )
