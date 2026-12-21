<div align="center">

# ✨ AIGC Experience

**一张照片，百种风格与动态大片 · One photo, every style & motion**

上传或拍摄照片 → 选择照片风格或视频模板 → 本机或在线生成 → 凭编号取件。

[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10+-green.svg)](https://www.python.org/)
![FastAPI](https://img.shields.io/badge/backend-FastAPI-009688.svg)
![Frontend](https://img.shields.io/badge/frontend-HTML%20+%20Tailwind-6366f1.svg)
![Ark](https://img.shields.io/badge/AI-Volcengine%20Ark%20Seedream-orange.svg)

</div>

---

## 这是什么

面向活动 / 体验场景的「照片变身」小应用：

- 上传照片，或**调用系统摄像头拍照**（自带前端正脸姿态检测）
- 拍完照可选 **🎨 图生图（`styles.yaml`）** 或 **🎬 图生视频（13 种动态模板，`video_templates.yaml`）**
- 图片和视频可分别选择生成引擎
  - **本机生成** 使用 Qwen-Image-2.1-Turbo 和 Wan2.2-TI2V-5B
  - **火山方舟 API**：图生图 `doubao-seedream` + 图生视频 `doubao-seedance`
  - **即梦官方 CLI（`dreamina`）**：直接消耗个人即梦账号积分，支持图生图与图生视频
- 提交后先显示取件码，生成完成后可查看图片或播放视频（模板索引 `101`–`113`）
- 编号写入 **SQLite**，取件页 `/pickup` 可按编号查询预览并下载 `.jpg` / `.mp4`
- 未配置密钥时自动进入**演示模式**（Pillow 滤镜图 + FFmpeg 平滑推镜演示视频）

## 快速开始

克隆前请安装 Git LFS。已有工作副本可运行 `git lfs pull` 获取视频和写真模板原图。

仓库不包含模型权重。使用拍照或上传人像校验前，请下载 [MediaPipe Face Landmarker float16 v1](https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task)，保存为 `frontend/assets/vendor/face_landmarker.task`。本地生成所用的 Qwen 和 Wan 需另外部署。

Windows 的 `一键启动.bat` 同时启动体验端和取件端，需要在项目同级目录部署 `aigc-pickup`，并分别创建两个项目的 `.venv`。单独启动体验端可按以下步骤操作。

```bash
cd aigc-experience
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # 按需填写 ARK_API_KEY
python run.py
```

打开 <http://localhost:8000>

- 生成页：`/`
- 取图页：`/pickup`

### 景区扫码传照片

在设备上运行 `一键启动.bat` 或 `python run.py`，使用 `http://localhost:8000/portrait`。进入拍摄页后显示一次性二维码，游客可在手机上扫码、从相册选图、预览并确认发送。微信聊天中的图片可先保存到相册。也可以点「现场拍照」直接使用设备摄像头。大屏不提供电脑相册、拖放和粘贴入口。

- 默认扫码链接使用本机局域网 IPv4 和 TCP 8003。游客手机需要能访问这台设备，现场 Wi-Fi 不能隔离手机与设备。局域网模式使用 HTTP，适合受控网络联调。正式部署建议通过独立的 HTTPS 域名接入。可在 `.env` 中填写 `PHONE_WIFI_NAME` 作为游客提示，多网卡时可指定 `PHONE_LAN_IP`。
- 使用蜂窝网络时，需要先在自有 HTTPS 域名配置反向代理，仅将 `GET /phone`、`POST /phone/status`、`POST /phone/send` 转发至本机 8003，保留 `X-Upload` 和请求体长度，上限 15 MiB。代理应在本机或受控内网。设置 `PHONE_UPLOAD_URL=https://photos.example.org` 为实际域名，不含路径。请勿对公网开放 `/screen/*`、生成端、取件端或 8003 整个端口。配置变更后重启手机传图进程。
- 手机服务为独立单进程，使用内存管理一次性照片，禁止多 worker。使用自定义启动器时另执行 `python run.py --start-phone`。大屏从回环地址读取照片，手机只有写入和查询状态的权限。二维码有效期 180 秒，扫码页过期后请重新扫码。离开拍摄页、换码、切换摄像头都会取消待收照片。大屏接收后清除中转图，成品仍按原有取件规则保存。
- 上线前使用现场手机实测扫码、选图和确认，核对大屏预览，移除照片后验证旧码不可复用。无法连接时检查手机能否访问二维码中的地址、网络隔离及设备防火墙，现场相机仍可使用。

### 配置真实生成

#### Windows 本机通义万相

在已部署模型的电脑上双击 `一键启动.bat`，打开 [竖屏体验页](http://localhost:8000/portrait)。在 `.env` 中单独指定视频引擎，图片仍使用原有配置。

```dotenv
VIDEO_PROVIDER=wan_local
WAN_LOCAL_DIR=D:/AIGC-Local/Wan2.2-TI2V-5B
```

- `model/` 保存 [Wan2.2-TI2V-5B-Diffusers 官方权重](https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B-Diffusers/tree/b8fff7315c768468a5333511427288870b2e9635)。`runtime/Scripts/python.exe` 是独立的 CUDA 运行环境，版本清单在部署目录的 `requirements.lock`。系统需能运行支持 libx264 的 FFmpeg。
- 在本机选择视频模板后，程序通过标准输入把照片交给 `backend/wan_worker.py`，无需保存临时原图。首次运行从官方权重生成约 10 GB 的 `wan22-bf16/` 缓存，后续按层加载。更换模型时请使用独立部署目录，避免复用旧缓存。
- 点击「动态视频」后，程序按照片比例裁切并作为首帧，结合所选模板的文字生成 5 秒无声 MP4（24 fps）。例如 3∶4 照片输出 384×512。预览片仅供选模板时参考，不参与动作迁移。
- 图片和视频共用单个 GPU 队列。开始视频前释放闲置的本机 Qwen 权重。视频任务结束后独立进程退出，下次生图自动重新加载 Qwen。无需另开视频端口。单机请运行一个体验端进程。
- 视频生成仅接受本机同源请求。生成失败时保留编号，不会改用云端。可检查部署目录的 `wan.log`。若要恢复原在线模式，将 `VIDEO_PROVIDER` 改为 `dreamina`，待任务完成后重启体验端。通过 [服务状态](http://localhost:8000/api/health) 查看实际的 `video_mode` 和 `video_model`。

#### 方式 A：火山方舟 API（企业/开发者按量计费）
1. 在 [方舟 API Key 管理](https://console.volcengine.com/ark/region:ark+cn-beijing/apiKey) 创建 Key  
2. 开通生图模型（默认 `doubao-seedream-5-0-flash-260915`）与生视频模型（默认 `doubao-seedance-1-5-pro-251215`）  
3. 编辑 `.env`：

```bash
PROVIDER=ark
ARK_API_KEY=你的方舟APIKey
ARK_BASE_URL=https://ark.cn-beijing.volces.com/api/v3
ARK_MODEL=doubao-seedream-5-0-flash-260915
ARK_VIDEO_MODEL=doubao-seedance-1-5-pro-251215
PORT=8000
```

#### 方式 B：即梦官方 CLI（消耗即梦个人账号积分）
1. 在 PowerShell 安装即梦官方 CLI 并登录：
```powershell
irm https://jimeng.jianying.com/canvas-cli/install.ps1 | iex
dreamina-canvas auth login
dreamina-canvas auth account
```
2. 编辑 `.env` 切换引擎（也可仅设置 `VIDEO_PROVIDER=dreamina`，让生图走方舟、生视频走即梦积分）：
```bash
PROVIDER=dreamina
```

重启服务后，右上角徽章会自动显示当前生效的引擎（`火山方舟生成` / `即梦积分生成` / `演示模式`）。

> 若提示用量上限 / 安全体验模式，请到方舟控制台调整模型开通与限额。

## 取件码规则

图片用 A、视频用 B，后接两位风格或模板号和至少四位流水号。例如风格 004 的第一张图为 `A040001`，模板 101 的第一段视频为 `B010001`。每款独立编号，跨日期接续。查询支持小写字母和已发放的旧编号。

数据位置：

- 数据库：`data/aigc_experience.db`
- 图片文件：按 **年 / 月 / 风格** 分层存放，例如：

```text
output/
└── 2026/
    └── 12/
        └── lego/
            └── A080001.jpg
```

数据库 `photos.file_name` 存相对路径（如 `2026/12/lego/A080001.jpg`）。

可用 [DB Browser for SQLite](https://sqlitebrowser.org) 打开数据库可视化查看。

## 风格与提示词

### 本机精品写真

在已经部署本地 Qwen 的 Windows 电脑上，将 `IMAGE_PROVIDER` 设为 `qwen_local`，并把 `QWEN_LOCAL_DIR` 指向包含 `engine.py`、`model` 和 `runtime/Scripts/python.exe` 的目录。写真进程需要运行环境安装 Pillow 和 PyYAML。拍照或上传照片后，进入「风格照片」，在「精品写真」分类中即可查看六套造型。生成页的「全部」与取件页也会优先展示这六套。

- 展示和推理共用由即梦 8K 原图导出的 900 × 1200 样片，放在 `frontend/assets/previews/styles/<id>.jpg`。不需要在线调用即梦，也不需要向体验端部署 8K 原件。
- `styles.yaml` 中 `qwen_reference: true` 表示双图生成。`qwen_face_box` 为模板人脸区域的左、上、右、下边界，按图片宽高归一化至 0–1。替换样片时需重新校准该区域。默认在推理时模糊此处，显示的样片保持完整。
- 对容易出现头身角度不一致的造型，可用归一化的 `qwen_detail_box` 只截取服装、道具或背景，让模型重新安排头颈、肩宽和光线。例如东方剑客取画面右侧的剑柄与竹林，未来机甲取肩甲与霓虹，冰雪仙境取下半幅的绣燕披风。此区域不可与 `qwen_face_box` 重叠。替换样片时同时校准两个区域，确认提示词描述的参考内容仍在截取范围内。
- `frontend/assets/qwen-prompts.json` 保存本机提示词。图 1 提供布景和服装，图 2 为用户照片。请勿颠倒。模板由服务端按风格 ID 选择。
- 精品写真独占本地生成队列，在独立的 Qwen 进程中推理。常规输出 768 × 1024，显存不足时尝试 576 × 768 一次。若 `QWEN_IMAGE_SIZE=576x768`，则直接使用小尺寸。异常可检查模型目录内的 `portraits.log`。普通风格仍走 8012 单图服务。

### 风格编号

`styles.yaml` 先按原有置顶设置分配编号，再将精品写真排到列表开头。不要调整旧风格的文件顺序或置顶设置，以免影响取件编号。体验端和取件端在启动时读取目录，新增样片后需要重启两个服务。

| 编号 | 分类 | 风格 |
|---|---|---|
| 025–030 | 精品写真 | 泉州簪花 / 敦煌飞天 / 苗疆银饰 / 冰雪仙境 / 东方剑客 / 未来机甲 |
| 001 | 古风 | 浅银国风换装 |
| 002–006 | 动漫 | 日漫·新海诚 / 吉卜力 / Q版 / 日系漫画 / 像素 |
| 007–011 | 影视/3D | 皮克斯 / 黏土 / 乐高 / 潮玩手办 / 3D渲染 |
| 012–015 | 艺术 | 油画 / 水彩 / 素描 / 浮世绘 |
| 016–018 | 科幻 | 赛博朋克 / 机器人 / 机甲 |
| 019–021 | 古风 | 国风写真 / 汉服 / 水墨 |
| 022–024 | 趣味 | 猫咪 / 布偶娃娃 / 黄金雕像 |

新增风格：在 `styles.yaml` 末尾追加即可（编号按顺序自动递增）：

```yaml
- id: mystyle
  emoji: 🎨
  category: art
  name_zh: 我的风格
  name_en: My Style
  desc_zh: 一句话描述
  desc_en: one-line description
  prompt: "A {subject} in my style, [关键词]"
  params: { scale: 0.7 }
```

`{subject}` 生成时会替换为 `this person`。

## 项目结构

```
aigc-experience/
├── backend/
│   ├── main.py          # FastAPI 路由、风格编号、取图 API
│   ├── providers.py     # Ark Seedream + MockProvider
│   ├── db.py            # SQLite 编号分配与查询
│   └── config.py        # 环境变量
├── frontend/
│   ├── index.html       # 生成页（上传/摄像头/风格/结果）
│   └── pickup.html      # 取图页（编号查询/重制/风格编号一览）
├── styles.yaml          # 风格与写真配置
├── data/aigc_experience.db  # 本地数据库（运行后生成）
├── output/              # 生成图片：年/月/风格/编号.jpg
├── .env.example
├── requirements.txt
└── run.py
```

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 状态（`ark` / `demo`） |
| GET | `/api/styles?lang=zh\|en` | 风格列表（含三位 `code`） |
| POST | `/api/transform` | 上传图 + 风格 → 生成并登记编号 |
| GET | `/api/photos/{code}` | 按编号查询照片 |
| GET | `/` | 生成页 |
| GET | `/pickup` | 取图页 |

`POST /api/transform` 成功响应主要字段：

```json
{
  "code": "A080001",
  "style_id": "lego",
  "style_code": "008",
  "style_name": "乐高小人",
  "seq": 1,
  "file_name": "2026/12/lego/A080001.jpg",
  "image_url": "/output/2026/12/lego/A080001.jpg",
  "mode": "ark"
}
```

## 部署

```bash
docker build -t aigc-experience .
docker run -p 8000:8000 --env-file .env aigc-experience
```

注意：摄像头仅在浏览器安全环境（`localhost` 或 HTTPS）下可用。

## 合规提醒

本工具生成内容为 **AI 生成内容**。在社交平台发布时请按要求标注。请勿用于生成他人肖像、名人或受版权保护的形象。

## 许可

[Apache License 2.0](LICENSE)

生成能力由[火山方舟](https://console.volcengine.com/ark) Seedream 图像模型提供（需自行申请 API Key 与计费）。
