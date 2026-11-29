# DanmakuRender

录制带弹幕的直播：自动录制直播流和弹幕，把弹幕（含彩色表情、礼物、SC、上舰面板）渲染进视频，再自动合并分段、上传 B 站 / AcFun、清理源文件。支持多个直播间同时录制，自带 WebUI。

## 环境要求

- Windows x64，Python 3.12（最低 3.10）
- FFmpeg / ffprobe 在 PATH 中
- 使用 GPU 渲染（默认）需要 NVIDIA 显卡和较新的驱动

## 安装

```powershell
py -3.12 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 配置

- `configs/global.yml`：所有任务共用的配置；没写的字段继承 `DMR/Config/default.yml`（里面有完整字段和说明）。
- `configs/DMR-<名字>.yml`：每个直播间一个任务文件，只写需要覆盖的项，最少填 `download_args.url` 和 `output_dir`。参考已有的 `configs/DMR-*.yml`。
- 登录信息（cookie）放在 `.login_info/`，在任务配置里引用。

## 运行

```powershell
.\venv\Scripts\python.exe main.py
```

- `--config` 指定全局配置，默认 `configs/global.yml`
- `--debug` 调试日志，`--skip_update` 跳过版本检查，`--version` 查看版本

启动后打开 WebUI：http://localhost:5000 （端口见 `webservice_kernel_args.port`），可以查看录制状态、渲染/上传进度和日志。

## 弹幕渲染

渲染引擎由 `render_args.overlay.engine` 指定：

- `gpu_render`（默认）：NVDEC 解码 + GPU 叠加 + NVENC 编码，速度最快。GPU 初始化或渲染失败时自动回退到 `emoji_dmrender`（CPU）。回退沿用原编码器配置，没有 NVENC 的机器需要自己把 `vencoder` 改成软件编码器（如 `libx264`）。
- `emoji_dmrender`：CPU 渲染，支持彩色表情。

常用配置（在 `render_args.overlay` 下）：

- `r2l.speed`：滚动弹幕速度（像素/秒）
- `slide_right.gift.combo_window_seconds`：同一用户连续送同一礼物、间隔不超过该秒数就合并成一条，数量逐步累加（默认 5）
- `slide_right.gift.min_price_cny`：低于该金额的礼物不显示
- `slide_left` / `slide_right` 的 `price_duration_ranges`：按金额分档决定面板显示秒数

平台表情放在 `emoji_pack/<平台>/`。字体需支持中文，缺字时按 `fallback_fonts` 顺序回退。

## 单独工具

- `render_only.py`：只渲染已有录像。不带参数时交互式选择；也可直接指定：
  ```powershell
  .\venv\Scripts\python.exe render_only.py --task 月亮3 --video 原片.flv --danmaku 原片.jsonl --output 成片.mp4
  ```
- `upload_only.py`、`merge_only.py`、`cover_only.py`：单独执行上传、合并、封面生成。

## 致谢

基于 [SmallPeaches/DanmakuRender](https://github.com/SmallPeaches/DanmakuRender)，感谢 THMonster/danmaku、wbt5/real-url、ForgQi/biliup、ForgQi/stream-gears 的工作。

**本程序仅供研究学习使用！**
