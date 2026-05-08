import asyncio
from typing import Any

import httpx
from fastapi import HTTPException, status

from .config import Settings
from .schemas import GenerationRequest, TaskResponse


class DragonCodeClient:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._base_url = settings.dragoncode_base_url.rstrip("/")

    def _headers(self, include_json: bool = False) -> dict[str, str]:
        if not self._settings.dragoncode_api_key:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="后端未配置 DRAGONCODE_API_KEY",
            )

        headers = {"Authorization": f"Bearer {self._settings.dragoncode_api_key}"}
        if include_json:
            headers["Content-Type"] = "application/json"
        return headers

    async def submit_generation(self, request: GenerationRequest) -> tuple[str, dict[str, Any]]:
        url = f"{self._base_url}/images/generations"
        payload = request.to_dragoncode_payload()
        upstream = await self._request_json(
            "POST",
            url,
            headers=self._headers(include_json=True),
            json=payload,
        )

        try:
            task_id = upstream["data"][0]["task_id"]
        except (KeyError, IndexError, TypeError) as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail={"message": "DragonCode 响应中缺少 task_id", "upstream": upstream},
            ) from exc

        return task_id, upstream

    async def get_task(self, task_id: str) -> TaskResponse:
        url = f"{self._base_url}/tasks/{task_id}"
        upstream = await self._request_json("GET", url, headers=self._headers())
        data = upstream.get("data")
        if not isinstance(data, dict):
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail={"message": "DragonCode 任务响应格式异常", "upstream": upstream},
            )

        image_urls = self._extract_image_urls(data)
        error_message = self._extract_error_message(data)
        return TaskResponse(
            id=str(data.get("id") or task_id),
            status=str(data.get("status") or "unknown"),
            progress=data.get("progress"),
            image_urls=image_urls,
            error_message=error_message,
            upstream=upstream,
        )

    async def wait_for_task(
        self,
        task_id: str,
        timeout_seconds: float,
        poll_interval_seconds: float,
    ) -> TaskResponse:
        deadline = asyncio.get_running_loop().time() + timeout_seconds
        last_task: TaskResponse | None = None

        while asyncio.get_running_loop().time() <= deadline:
            last_task = await self.get_task(task_id)
            if last_task.status in {"completed", "failed", "cancelled", "canceled"}:
                return last_task
            await asyncio.sleep(poll_interval_seconds)

        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail={
                "message": "等待图片生成超时，请继续用 task_id 查询",
                "task_id": task_id,
                "last_task": last_task.model_dump() if last_task else None,
            },
        )

    async def _request_json(self, method: str, url: str, **kwargs: Any) -> dict[str, Any]:
        timeout = httpx.Timeout(self._settings.request_timeout_seconds)
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.request(method, url, **kwargs)
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"请求 DragonCode 失败: {exc}",
            ) from exc

        try:
            body = response.json()
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail={
                    "message": "DragonCode 返回了非 JSON 响应",
                    "status_code": response.status_code,
                    "text": response.text[:1000],
                },
            ) from exc

        if response.is_error or body.get("code") not in (None, 200):
            raise HTTPException(
                status_code=response.status_code if response.is_error else status.HTTP_502_BAD_GATEWAY,
                detail={"message": "DragonCode 请求失败", "upstream": body},
            )

        return body

    @staticmethod
    def _extract_image_urls(data: dict[str, Any]) -> list[str]:
        images = data.get("result", {}).get("images", [])
        image_urls: list[str] = []
        if not isinstance(images, list):
            return image_urls

        for image in images:
            if not isinstance(image, dict):
                continue
            urls = image.get("url")
            if isinstance(urls, str):
                image_urls.append(urls)
            elif isinstance(urls, list):
                image_urls.extend(str(url) for url in urls if url)
        return image_urls

    @staticmethod
    def _extract_error_message(data: dict[str, Any]) -> str | None:
        error = data.get("error")
        if isinstance(error, dict):
            return str(error.get("message") or error.get("code") or error)
        if isinstance(error, str):
            return error
        return None

