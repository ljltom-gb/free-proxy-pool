# Free Proxy Pool

开箱即用的纯 Python 免费代理 IP 抓取 / 测速 / 订阅生成工具。

- 多源抓取:proxyscrape / geonode / proxy-list.download / TheSpeedX / monosans / clarketm / free-proxy-list / openproxy.space
- 多线程并发测速,自动过滤超时与不通的代理
- 自动生成订阅:纯文本、Base64 (V2rayN/Shadowrocket)、Clash YAML、Surge、JSON
- 内置本地 HTTP 订阅服务,客户端可直接通过 `http://本机:8765/clash` 订阅
- 后台定时刷新,保持代理可用
- Windows / macOS / Linux 通用,只依赖 5 个常见 PyPI 包

## 快速开始

### 1. 安装依赖

```powershell
cd D:\workspace\free-proxy
pip install -r requirements.txt
```

### 2. 启动一次完整流程(抓取 + 测速 + 导出 + 订阅服务)

```powershell
python main.py run --once
```

第一轮跑完后会在 `output/` 目录生成:

| 文件 | 用途 |
|---|---|
| `proxies.txt` | 纯文本,每行一个 `protocol://host:port` |
| `proxies.json` | 完整结构化数据 |
| `v2rayn.txt` | Base64 订阅,适配 V2rayN / Shadowrocket / 通用客户端 |
| `clash.yaml` | Clash / Clash Meta / Mihomo / ClashX 订阅 |
| `surge.conf` | Surge `[Proxy]` 段 |

### 3. 持续后台运行(默认每 30 分钟自动刷新)

```powershell
python main.py run
```

### 4. 在客户端添加订阅

启动后访问 `http://127.0.0.1:8765/` 查看所有可用订阅链接。

| 客户端 | 订阅地址 |
|---|---|
| Clash / Clash Meta / ClashX | `http://127.0.0.1:8765/clash` |
| V2rayN / Shadowrocket | `http://127.0.0.1:8765/v2rayn` |
| Surge | `http://127.0.0.1:8765/surge` |
| 通用纯文本 | `http://127.0.0.1:8765/plain` |

> 局域网其他设备订阅:把 `127.0.0.1` 换成本机 IP,确保防火墙放行 `8765` 端口。

## 命令行

```
python main.py run              # 持续运行(抓取+测试+导出+订阅,按 scheduler.interval 循环)
python main.py run --once       # 只跑一轮,然后保持订阅服务直到 Ctrl+C
python main.py test             # 重新测速 data/proxies.json 中已存在的代理
python main.py export           # 基于现有数据重新生成订阅文件
python main.py -c my.yaml run   # 使用自定义配置
```

## 配置 `config.yaml`

打开 `config.yaml` 即可看到详细中文注释。关键项:

- `tester.test_urls` — 测速使用的目标 URL,默认 Google/Cloudflare 的 generate_204
- `tester.max_latency_ms` — 延迟超过此值视为不可用,默认 3000ms
- `tester.workers` — 并发线程数,默认 200,机器越好可以调更高
- `scheduler.interval` — 自动刷新间隔(秒),默认 1800
- `server.port` — 订阅服务端口,默认 8765
- `exporter.max_export` — 限制导出代理数量,0 表示不限

## 目录结构

```
free-proxy/
├── config.yaml         配置(用户编辑)
├── main.py             CLI 入口
├── requirements.txt
├── proxy_pool/         核心包
│   ├── models.py       Proxy 数据模型
│   ├── utils.py        日志/路径/配置加载
│   ├── storage.py      JSON 持久化
│   ├── scraper.py      8 个数据源 + 并发抓取
│   ├── tester.py       多线程测速过滤
│   ├── exporter.py     5 种订阅格式导出
│   ├── server.py       本地 HTTP 订阅服务
│   └── scheduler.py    定时调度
├── data/proxies.json   持久化存储(自动生成)
├── output/             订阅文件(自动生成)
└── logs/proxy.log      运行日志(自动生成)
```

## 常见问题

**第一轮跑完代理数为 0?**
免费代理网站时常变动,某些数据源可能临时不可用。日志中可看到每个源的成功/失败计数。可在 `config.yaml` 中只保留可用的 source。

**SOCKS 代理报错?**
确认 `pip install PySocks` 已安装(已包含在 `requirements.txt`)。

**测速很慢?**
默认 8s 超时 × 200 并发,2000 个代理大约 1-3 分钟。可调高 `tester.workers`、降低 `tester.timeout`。

**想跑在 Linux 服务器上?**
直接 `nohup python main.py run > /dev/null 2>&1 &`,客户端通过 `http://服务器IP:8765/clash` 订阅即可。

## 免责声明

本工具仅抓取互联网上公开发布的免费代理列表,不提供任何代理服务本身。代理的稳定性、安全性由原始来源决定,请勿用于任何违反当地法律法规的用途。
