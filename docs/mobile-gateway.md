# 听序手机网关自建指南

每个人可以在自己的电脑或云服务器上运行一套网关，设置自己的登录账号和密码，并使用自己的歌单库。手机通过 Ever Play 或其他兼容 Subsonic 的客户端连接。首次启动时可以直接搜索，使用自己的资料库后也能查看已有歌单。

## 准备工作

1. 在手机和服务端安装 Tailscale，将两台设备加入自己有访问权限的同一个 Tailscale 网络。记下服务端的 `100.x.x.x` IPv4 地址。网关绑定该地址，云防火墙无需向公网开放 `4533`。 [Tailscale 设备连接说明](https://tailscale.com/docs/how-to/connect-to-devices)
2. 在服务端安装 Git 和 Python，下载听序源码。Windows 建议使用与桌面版一致的 Python 3.14。

   ```sh
   git clone https://github.com/Night-Sailing/Tingxu.git
   cd Tingxu
   ```

3. 创建自己的 `gateway.json`。把示例值换成自己的用户名和随机长密码，文件保存在源码目录之外。

   ```json
   {
     "user": "myname",
     "password": "替换为你自己的随机长密码"
   }
   ```

## Windows 电脑或 Windows 云服务器

在 PowerShell 中运行以下命令创建配置目录，然后把 `gateway.json` 保存到打开的文件中。

```powershell
$gatewayConfig = Join-Path $env:LOCALAPPDATA 'TingxuGateway\gateway.json'
New-Item -ItemType Directory -Force -Path (Split-Path $gatewayConfig) | Out-Null
notepad $gatewayConfig
```

保存配置后，在同一个 PowerShell 窗口、听序源码目录里启动网关。输入服务端的 Tailscale IPv4 地址。

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$gatewayAddress = Read-Host '输入本机的 Tailscale IPv4 地址'
.\.venv\Scripts\python.exe mobile_gateway.py --host $gatewayAddress --port 4533 --config $gatewayConfig
```

用运行听序桌面版的同一个 Windows 账号启动网关，即可读取该账号保存在 `%LOCALAPPDATA%\MusicPlayerDesktop\library.json` 的自建歌单和收藏歌单。用个人电脑作服务端时，手机播放期间保持电脑开机并运行网关。

## Linux 云服务器

下面是部署参考。当前版本的 Linux 依赖和播放流程尚未在实机验证，常驻运行前请先测试启动、登录和播放。系统需提供 Python 3 和 `venv` 模块。

在源码目录运行以下命令创建虚拟环境和独立的数据目录。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
install -d -m 700 "$HOME/.config/tingxu" "$HOME/.local/share/tingxu-gateway"
```

把自己的 `gateway.json` 保存到 `~/.config/tingxu/gateway.json`，再启动网关。

```sh
chmod 600 "$HOME/.config/tingxu/gateway.json"
LOCALAPPDATA="$HOME/.local/share/tingxu-gateway" \
  .venv/bin/python mobile_gateway.py \
  --host "$(tailscale ip -4)" --port 4533 \
  --config "$HOME/.config/tingxu/gateway.json"
```

如需带上自己电脑里的歌单，可以把自己的 `library.json` 复制到 `~/.local/share/tingxu-gateway/MusicPlayerDesktop/library.json`。此操作是一次性拷贝，电脑上的后续修改需要再次同步。

## 手机连接

在 Ever Play 或其他兼容 Subsonic 的客户端里添加服务器。地址填写 `http://100.x.x.x:4533`，把 `100.x.x.x` 换成**自己的服务端**的 Tailscale IPv4 地址，用户名和密码填写 `gateway.json` 里的配置。

登录后即可搜索歌曲、浏览网关提供的歌单。手机端可以读取这些歌单，歌单编辑在保存资料库的桌面端完成。
