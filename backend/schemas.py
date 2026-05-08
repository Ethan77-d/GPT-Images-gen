from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator


Resolution = Literal["1k", "2k", "4k"]
Size = Literal[
    "auto",
    "1:1",
    "3:2",
    "2:3",
    "4:3",
    "3:4",
    "5:4",
    "4:5",
    "16:9",
    "9:16",
    "2:1",
    "1:2",
    "21:9",
    "9:21",
]

FOUR_K_SIZES = {"16:9", "9:16", "2:1", "1:2", "21:9", "9:21"}


class GenerationRequest(BaseModel):
    system_prompt: str | None = Field(default=None, max_length=4000)
    prompt: str = Field(min_length=1, max_length=8000)
    size: Size = "1:1"
    resolution: Resolution = "2k"
    image_urls: list[str] = Field(default_factory=list, max_length=16)

    @field_validator("system_prompt")
    @classmethod
    def strip_system_prompt(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("prompt")
    @classmethod
    def strip_prompt(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("提示词不能为空")
        return value

    @field_validator("image_urls")
    @classmethod
    def clean_image_urls(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value if item and item.strip()]
        if len(cleaned) > 16:
            raise ValueError("参考图片最多支持 16 张")
        for image_url in cleaned:
            if not (
                image_url.startswith("http://")
                or image_url.startswith("https://")
                or image_url.startswith("data:image/")
            ):
                raise ValueError("参考图片必须是 http(s) URL 或 data:image/* base64")
        return cleaned

    @model_validator(mode="after")
    def validate_resolution_size_pair(self) -> "GenerationRequest":
        if self.resolution == "4k" and self.size not in FOUR_K_SIZES:
            supported = ", ".join(sorted(FOUR_K_SIZES))
            raise ValueError(f"4k 仅支持这些比例: {supported}")
        return self

    def to_dragoncode_payload(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": "gpt-image-2",
            "prompt": self._combined_prompt(),
            "n": 1,
            "size": self.size,
            "resolution": self.resolution,
        }
        if self.image_urls:
            payload["image_urls"] = self.image_urls
        return payload

    def _combined_prompt(self) -> str:
        if not self.system_prompt:
            return self.prompt
        return f"系统提示：{self.system_prompt}\n\n用户提示：{self.prompt}"


class WaitGenerationRequest(GenerationRequest):
    timeout_seconds: float | None = Field(default=None, gt=0, le=1800)
    poll_interval_seconds: float | None = Field(default=None, gt=0, le=60)


class SubmitResponse(BaseModel):
    task_id: str
    upstream: dict[str, Any]


class TaskResponse(BaseModel):
    id: str
    status: str
    progress: int | float | None = None
    image_urls: list[str] = Field(default_factory=list)
    error_message: str | None = None
    upstream: dict[str, Any]

    @property
    def completed(self) -> bool:
        return self.status == "completed"


class SaveImageRequest(BaseModel):
    url: str = Field(min_length=1)
    task_id: str | None = Field(default=None, max_length=160)
    index: int | None = Field(default=None, ge=0)

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        value = value.strip()
        if not (value.startswith("http://") or value.startswith("https://")):
            raise ValueError("只能保存 http(s) 图片 URL")
        return value

    @field_validator("task_id")
    @classmethod
    def clean_task_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class SaveImageResponse(BaseModel):
    filename: str
    path: str
    size_bytes: int

    @classmethod
    def from_file(cls, path: Path) -> "SaveImageResponse":
        return cls(
            filename=path.name,
            path=str(path),
            size_bytes=path.stat().st_size,
        )
