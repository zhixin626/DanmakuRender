> ⚠️ 本仓库已归档，项目已重构并迁移至新仓库：**[zhixin626/EmojiDanmakuRender](https://github.com/zhixin626/EmojiDanmakuRender)**
# DanmakuRender

面向 **B站 / 抖音 / 斗鱼** 的全自动直播录制与弹幕渲染工具：无人值守录制直播流与 `.jsonl` 弹幕，使用 GPU 将 **平台彩色表情包、3D 彩色 Emoji、礼物/SC/上舰面板** 烧录进视频，下播后自动无损合并分段、生成封面、投稿至 **B站 / AcFun** 并按规则清理源文件，内置 **WebUI** 管理界面。

## 核心特性

- **三平台直播与弹幕同步录制**：支持 **B站 / 抖音 / 斗鱼**（流媒体自动选用 `ffmpeg` / `streamgears`，弹幕独立记录为带毫秒时间戳的 `.jsonl`，支持无损对齐分段）。
- **GPU 彩色弹幕渲染（`gpu_render`）**：NVDEC 硬件解码 + CuPy GPU 合成 + NVENC 编码，支持平台官方/房间/隐藏/限时表情包、3D 彩色 Emoji、VIP 边框与左右两侧可累加礼物/SC/舰长药丸面板（GPU 不可用时自动回退 CPU `emoji_dmrender`）。
- **自动化后处理流水线**：下播自动按分辨率无损合并分段、支持 AI 人脸睁眼检测抽帧（MediaPipe）或 Pillow 模板封面、B站周期追加分 P 与自动进合集、AcFun 投稿以及延迟移入回收站。
- **开箱即用 WebUI**：支持任务启停与配置差异对比/热应用、多平台 Cookie 扫码与一键续期、实时日志流，以及三平台 **表情图鉴与增量更新**（`/emojis`）。

---

## 渲染效果对比

以下截图截取自同一段真实抖音直播录像与 `.jsonl` 弹幕的同帧对比：左侧为传统 ASS 字幕渲染（`dmrender`），右侧为当前 GPU 彩色渲染（`gpu_render`）。

![传统 ASS 渲染与当前 GPU 彩色渲染真实对比](assets/render-compare.jpg)

- **左侧（传统 ASS `dmrender`）**：`[捂脸]` 等平台表情退化为纯方括号文本，Unicode Emoji（`🐢` `😆` `😭`）退化为单色线框符号，且纯文本宽度估算易与后续弹幕发生碰撞。
- **右侧（当前 GPU 彩色渲染 `gpu_render`）**：精准绘制抖音官方彩色 `[捂脸]` 表情与 3D 彩色 Emoji，支持 VIP 胶囊边框以及右下角渐变圆角礼物面板（支持同人连续送礼累加统计）。

---

## 环境要求与安装

### 基础环境
- **系统**：Windows x64
- **Python**：3.12（建议 3.10+）
- **FFmpeg**：将 `ffmpeg` 与 `ffprobe` 加入系统 `PATH`（或在 `configs/global.yml` 的 `executable_tools_path` 中指定路径）
- **显卡（推荐）**：NVIDIA 显卡与较新驱动（用于 `gpu_render` 硬解硬编与 GPU 合成；无 N 卡可改用 `emoji_dmrender` + `libx264`）

### 安装步骤

```powershell
# 1. 创建并激活虚拟环境，安装依赖
py -3.12 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. 安装浏览器内核（用于 WebUI 扫码登录抖音 / 斗鱼 / AcFun 及斗鱼表情同步）
.\venv\Scripts\playwright install chromium
```

> **可选**：若封面配置使用 `extract_frame` / `render_on_frame` 自动抽帧（含人脸与睁眼检测），请将 MediaPipe 的 `face_landmarker.task` 模型放到 `models/face_landmarker.task`；若使用 B站投稿或续期，需确保 `tools/biliup.exe` 可用（程序会在首次需要时自动检查提示）。

---

## 快速开始

### 1. 创建任务配置文件

配置按 **`DMR/Config/default.yml` → `configs/global.yml` → `configs/DMR-<任务名>.yml`** 三层顺序覆盖。新建一个任务只需在 `configs/` 下放一个 `DMR-<主播名>.yml`，写上直播间地址与输出目录即可：

```yaml
enable: true

download_args:
  url: https://live.bilibili.com/123456
  output_dir: Tasks文件/示例主播

upload_args:
  dm_video:
    target: bilibili
    account: b站_主账号
    tid: 65
    title: '[{STREAMER.NAME}] {STIME.MONTH}月{STIME.DAY}日直播回放'
    tag: 直播回放
```

### 2. 启动程序

```powershell
.\venv\Scripts\python.exe main.py
```

常用启动参数：
- `--config <路径>`：指定全局配置（默认 `configs/global.yml`）
- `--debug`：输出调试级日志
- `--version`：查看版本号与仓库地址

### 3. 打开 WebUI 管理后台

启动后会自动打开 `http://127.0.0.1:5000`（端口可在 `webservice_kernel_args.port` 修改）：
- **任务与 Cookie（`/config`）**：查看任务启停、配置改动 Diff 与热应用；一键新增或更新各平台账号（B站通过 `biliup` 令牌自动续期，斗鱼支持 `LTP0` 无浏览器续期，抖音/AcFun 通过浏览器资料扫码）。
- **表情图鉴（`/emojis`）**：按 **B站 / 抖音 / 斗鱼** 分类浏览表情包与自动缓存纯表情，支持搜索与只增不删的增量检查更新。

---

## 常用配置速查

完整参数与默认值注释见 [default.yml](DMR/Config/default.yml)，可在 [global.yml](configs/global.yml) 全局覆盖或在单个 `DMR-*.yml` 中覆盖：

| 配置路径 | 说明 |
| :--- | :--- |
| `download_args.live.segment` | 录播自动分段时长（秒，如 `3600` / `7200`） |
| `download_args.live.stream_args.advanced_args.stop_wait_time` | 延迟下播判断秒数，防止主播短暂切流断播 |
| `download_args.live.danmaku_args.advanced_args.event_tail_window` | 分段边界尾缓冲秒数（`global.yml` 默认 `5` 秒） |
| `render_args.overlay.engine` | `gpu_render`（默认，GPU 加速）或 `emoji_dmrender`（CPU） |
| `render_args.overlay.r2l.speed` | 滚动弹幕基础速度（像素/秒） |
| `render_args.overlay.slide_right.gift.combo_window_seconds` | 同人连续送礼合并统计时间窗口（秒） |
| `render_args.overlay.slide_right.gift.min_price_cny` | 低于该人民币金额的礼物不展示在面板上 |
| `upload_args.bilibili.auto_append_period` | 按 `daily` / `monthly` 自动向历史稿件追加分 P |
| `upload_args.bilibili.add_to_list` / `season_id` | 投稿后自动加入指定 B站合集 |
| `common_event_args.auto_merge` | 同场直播结束后先按 `merge_args` 无损合并再上传 |
| `bark_args.is_bark` | 开播手机推送开关（iOS Bark，配置方法见下方「开播手机提醒」） |

### 开播手机提醒（Bark，可选）

**Bark** 是一款免费的开源 iOS / iPadOS 推送工具。开启后，主播一开播就会向你的手机发送带主播头像与直播标题的弹窗通知，点击通知可直接跳转打开 **B站 / 抖音 / 斗鱼** App（仅需在录制电脑配置，支持 iPhone / iPad，无需额外客户端常驻）。

1. **获取推送 Key**：在 App Store 搜索安装 **Bark**，打开 App 后从首页示例链接 `https://api.day.app/<你的Key>/这里改成你自己的推送内容` 中复制 `<你的Key>`（那串字母数字）。
2. **写入 `.login_info/.env`**（Windows 资源管理器不能直接新建以 `.` 开头的文件，可在项目根目录运行下面一行 PowerShell 命令）：
   ```powershell
   New-Item -ItemType Directory -Force .login_info | Out-Null; Set-Content -Encoding UTF8 .login_info\.env "BARK_KEY=你的Key"
   ```
   > 如自建了 Bark 服务端，可在 `.login_info/.env` 再追加一行 `BARK_SERVER=https://你的域名`（不填默认使用官方公共服务器 `https://api.day.app`）；`.login_info/` 已在 `.gitignore` 中忽略，不会上传密钥。
3. **开启推送开关**：在 `configs/global.yml` 全局开启，或只在想提醒的 `configs/DMR-<主播名>.yml` 中单独开启，完成后重启程序生效：
   ```yaml
   bark_args:
     is_bark: true
     sound: birdsong  # 可选铃声：birdsong / glass / healthnotification / silence
   ```

---

## 项目结构与独立工具

### 目录概览

```text
DMR/
├── Config/              # 三层配置解析、变更对比与快照回滚
├── Task/                # 直播生命周期调度状态机（录播 → 渲染 → 合并 → 上传 → 清理）
├── Downloader/
│   ├── Stream/          # 视频流录制引擎（ffmpeg / streamgears）
│   └── Danmaku/         # 弹幕事件记录器与分段 .jsonl 落盘
├── Render/              # 弹幕排版编译器（LayoutCompiler）与 GPU / CPU 渲染引擎
├── Merger/              # 同分辨率分段无损拼接与超长自动切分
├── Uploader/            # B站 Web 接口（biliwebapi）与 AcFun 投稿
├── Cleaner/             # 延迟移动、删除与移入回收站
├── Cover/               # 封面抽帧（MediaPipe）与 Pillow 模板渲染
├── LiveAPI/
│   ├── Stream/          # B站 / 抖音 / 斗鱼房间状态与取流适配
│   └── Danmaku/         # 三平台弹幕 WebSocket 与 protobuf 解码
├── Login/               # Cookie 状态管理、浏览器扫码与斗鱼换票续期
├── EmojiPack/           # 三平台表情包增量同步
└── WebService/          # Flask WebUI 后台
```

### 独立命令行脚本

除了运行主程序 `main.py`，所有核心环节都可单独调用：

- `render_only.py`：对已有录像与 `.jsonl`/`.ass` 批量离线渲染（支持 `--minutes 3` 快速预览）。
- `render_jsonl_emoji.py`：按跨段状态单文件或批量渲染指定 `.jsonl` + 视频。
- `merge_only.py`：单独执行分段无损合并。
- `upload_only.py`：单独将本地成片按任务配置并行分 P 投稿。
- `cover_only.py`：交互式单独生成视频或文字封面。
- `tools/run_danmu.py` / `tools/sample_unknown.py`：终端实时监听直播间弹幕或采样未识别协议包。

---

## 致谢

本项目初始基于 [SmallPeaches/DanmakuRender](https://github.com/SmallPeaches/DanmakuRender) 进行深度重构与重写，并参考和使用了以下开源项目：
[THMonster/danmaku](https://github.com/THMonster/danmaku)、[wbt5/real-url](https://github.com/wbt5/real-url)、[ForgQi/biliup](https://github.com/ForgQi/biliup)。

**本程序仅供研究学习使用！**
