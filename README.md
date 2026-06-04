# 实时音频回环 (Real-time Audio Loopback)

将**麦克风输入**实时从**扬声器**播放，实现“听自己说话”的效果。  
基于 Python [sounddevice](https://python-sounddevice.readthedocs.io/) + Flask Web 控制面板。

---

## 功能说明

- 实时全双工音频回环（低延迟，非录音再播放）
- **本地滑动窗口录音**：默认保留 30 秒环形缓冲，每 5 秒写入一个 WAV 片段（最多保留 6 个文件）；文件名含年月日与起止时刻，如 `2026年06月04日_14时30分20秒~14时30分25秒.wav`
- Web 页面选择输入/输出设备、采样率、块大小、声道、增益
- 一键开始 / 停止，支持刷新设备列表

---

## 环境要求

| 项目 | 说明 |
|------|------|
| 操作系统 | Windows / macOS / Linux |
| Python | 3.11（推荐通过 Conda 安装） |
| 包管理 | [Conda](https://docs.conda.io/)（推荐）或 pip |
| 硬件 | 可用麦克风 + 扬声器或耳机 |

> **Windows 提示**：sounddevice 依赖 PortAudio。若 `pip install sounddevice` 失败，可改用：  
> `conda install -c conda-forge python-sounddevice`

---

## 安装

### 方式一：Conda（推荐）

在项目根目录执行：

```bash
# 进入项目目录（请按你的实际路径修改）
cd D:\github\real_time_audio_loopback

# 创建并安装依赖（仅需执行一次）
conda env create -f environment.yml

# 激活环境（每次使用前都要执行）
conda activate audio-loopback
```

环境名称为 **`audio-loopback`**。

若已创建过环境，需要重建时可执行：

```bash
conda env remove -n audio-loopback
conda env create -f environment.yml
```

### 方式二：pip

```bash
cd D:\github\real_time_audio_loopback
pip install -r requirements.txt
```

---

## 启动服务

确保已激活 conda 环境（或已安装依赖），然后运行：

```bash
python app.py
```

终端会提示访问地址，默认：

**http://127.0.0.1:5000**

在浏览器中打开上述地址即可进入控制页面。

### 可选：修改监听地址与端口

```bash
# 仅本机（默认）
python app.py --host 127.0.0.1 --port 5000

# 允许局域网内其他设备访问
python app.py --host 0.0.0.0 --port 8080
```

### 可选：开发调试模式

```bash
python app.py --debug
```

---

## 使用步骤（Web 页面）

1. **启动** `python app.py`，浏览器打开 `http://127.0.0.1:5000`
2. **选择设备**
   - **输入（麦克风）**：拾音设备，选「系统默认」则使用系统默认麦克风
   - **输出（扬声器）**：播放设备，选「系统默认」则使用系统默认扬声器
   - 设备列表中标注 `[默认]` 的为系统默认设备
3. **调整参数**（可选）
   - **采样率**：留空则使用输入设备的默认采样率（常见 44100 / 48000）
   - **块大小**：每次处理的音频帧数，**越小延迟越低**，CPU 占用略高（建议 256～1024）
   - **声道数**：单声道或立体声
   - **增益**：输出音量倍数，默认 1.0
4. **本地录音**（默认开启）：点击 **「选择文件夹」** 指定保存位置，每 5 秒写入一个片段，磁盘上最多保留约 30 秒（6 个文件）
5. 点击 **「开始回环」**，对着麦克风说话，应从扬声器听到自己的声音
6. 点击 **「停止」** 结束回环
7. 插拔设备后，可点 **「刷新设备」** 更新列表

### 使用建议

- **强烈建议佩戴耳机**，并将增益控制在 1.0 以下，避免扬声器声音被麦克风拾取产生**啸叫（反馈）**
- 若延迟偏高，将块大小改为 `256` 或 `512`
- 若出现爆音或断续，可适当增大块大小（如 `2048`）

---

## 参数参考

| 参数 | 说明 | 推荐值 |
|------|------|--------|
| 采样率 | 留空 = 设备默认 | 留空或 48000 |
| 块大小 | 影响延迟与稳定性 | 512～1024 |
| 声道数 | 1 = 单声道，2 = 立体声 | 1 |
| 增益 | 0～2，输出音量倍数 | 0.8～1.0 |
| 缓冲时长 | 内存环形缓冲秒数 | 30 |
| 滑动窗口 | 每个 WAV 片段时长（秒） | 5 |

**延迟估算**（仅作参考）：  
延迟 ≈ 块大小 ÷ 采样率。例如块大小 1024、采样率 48000 时，约 21 ms。

---

## 项目结构

```
real_time_audio_loopback/
├── app.py              # Flask Web 服务与 REST API
├── loopback.py         # sounddevice 回环核心逻辑
├── recorder.py         # 环形缓冲 + 滑动窗口本地 WAV 写入
├── folder_picker.py    # 系统文件夹选择对话框
├── environment.yml     # Conda 环境定义
├── requirements.txt    # pip 依赖列表
├── README.md
└── static/             # Web 前端
    ├── index.html
    ├── style.css
    └── app.js
```

---

## HTTP API（可选）

供二次开发或脚本调用：

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/devices` | 列出所有输入/输出音频设备 |
| GET | `/api/status` | 查询当前回环状态与配置 |
| POST | `/api/pick-folder` | 打开系统文件夹选择对话框 |
| POST | `/api/start` | 启动回环 |
| POST | `/api/stop` | 停止回环 |

**启动示例**（`POST /api/start`，JSON  body）：

```json
{
  "input_device": null,
  "output_device": null,
  "samplerate": null,
  "blocksize": 1024,
  "channels": 1,
  "gain": 1.0,
  "record": {
    "enabled": true,
    "output_dir": "D:/path/to/your/folder",
    "buffer_seconds": 30,
    "window_seconds": 5
  }
}
```

`input_device` / `output_device` 为设备 ID（整数），`null` 表示系统默认。  
`record` 可选：回环运行时同步将麦克风输入按滑动窗口写入本地 WAV。

---

## 常见问题

### 1. 听不到声音

- 确认系统麦克风、扬声器未被静音，且 Windows 隐私设置允许应用访问麦克风
- 在 Web 页选择正确的输入/输出设备
- 检查增益是否过低

### 2. 尖锐啸叫

- 使用耳机代替外放扬声器
- 降低增益
- 麦克风远离扬声器

### 3. `ModuleNotFoundError: No module named 'sounddevice'`

- 确认已执行 `conda activate audio-loopback`
- 或重新：`conda env create -f environment.yml`

### 4. 启动报错 `Error opening stream`

- 采样率与设备不兼容时可留空采样率，或改为 44100 / 48000
- 立体声设备可尝试将声道数改为 2
- 点击「刷新设备」后重选设备

### 5. 端口被占用

```bash
python app.py --port 8080
```

---

## 技术说明

- 音频处理在本地通过 **PortAudio（sounddevice）** 完成，不经过浏览器 Web Audio，延迟更低
- Web 页面仅负责配置与启停，不参与音频流传输

---

## 许可证

MIT
