# GPT-Image-2 图片生成工具

一个前后端分离的简易图片生成工作台，后端代理 DragonCode GPT-Image-2 接口，前端提供文生图和图生图界面。

开发中...
## 功能

- 文生图：提交提示词、比例、分辨率生成图片。
- 图生图：支持最多 16 张参考图，URL 和本地图片 base64 data URI 可混用。
- 系统提示词：本地后端会把可选系统提示词合并到最终 `prompt` 后提交给 DragonCode。
- 任务查询：提交后自动轮询 `/tasks/{task_id}`，展示进度、失败信息和最终图片链接。
- 保存图片：生成完成后可把远端图片保存到项目根目录的 `images/`。
- 参数校验：后端和前端都会限制 `4k` 可用比例。
- API Key 不暴露给前端，由后端读取 `.env`。

## 启动

安装依赖：

```bash
uv sync
```

启动后端：

```bash
uv run uvicorn backend.app:app --reload --host 127.0.0.1 --port 8000
```

另开一个终端启动前端静态服务：

```bash
uv run python -m http.server 5500 --directory frontend
```

浏览器打开：

```text
http://127.0.0.1:5500
```

## 配置

`.env` 中配置 DragonCode 接口：

```env
DRAGONCODE_BASE_URL=https://dragoncode.codes/gpt-image/v1
DRAGONCODE_API_KEY=YOUR_API_KEY
```

## 本地 API

- `GET /api/health`：检查后端和 API Key 配置。
- `POST /api/generations`：提交图片生成任务。
- `GET /api/tasks/{task_id}`：查询任务进度和结果。
- `POST /api/generations/wait`：提交任务并在后端等待完成，适合脚本调用。
- `POST /api/images/save`：下载远端结果图并保存到项目 `images/` 目录。

`POST /api/generations` 请求示例：

```json
{
  "system_prompt": "保持画面干净，避免生成文字",
  "prompt": "一只可爱的猫咪在阳光下打盹",
  "size": "1:1",
  "resolution": "2k",
  "image_urls": []
}
```
