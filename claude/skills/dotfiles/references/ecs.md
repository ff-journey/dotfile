# ECS Server

Aliyun/Tencent ECS used for frp server and other remote services.

## Connection

| Field | Value |
|-------|-------|
| Host | `1.14.109.188` |
| User | `root` |
| Key  | `C:\Users\Admin\.ssh\id_ed25519_github` |

## SSH one-liner

```bash
ssh -i ~/.ssh/id_ed25519_github root@1.14.109.188
```

PowerShell / cmd:

```powershell
ssh -i C:\Users\Admin\.ssh\id_ed25519_github root@1.14.109.188
```

## Run remote command

```bash
ssh -i ~/.ssh/id_ed25519_github root@1.14.109.188 '<command>'
```

Example — start frps remotely:

```bash
ssh -i ~/.ssh/id_ed25519_github root@1.14.109.188 'bash /opt/frp/frps.sh start'
```

## Notes

- frps config lives at `/opt/frp/frps.toml` on the server (managed manually, not via dotfiles).
- See [frp.md](frp.md) for frps start/stop commands.
- Server is Tencent Cloud (hostname `VM-0-15-opencloudos`, OS: OpenCloudOS 9.4 / Linux 6.6, 4 GB RAM, 60 GB disk, **2 Mbps public bandwidth**).
- Nginx vhost config lives at `/www/server/panel/vhost/nginx/pindou.conf` (BT-Panel managed; reload via `nginx -t && nginx -s reload`).

## Hosted Services & Cloud Assets (2026-12-19)

| Service / Asset | Location / Endpoint | Port / Mount | Management |
|-----------------|---------------------|--------------|------------|
| **PinDou static site** | `/www/wwwroot/pindou` | `:80 /` | Nginx `pindou.conf` |
| **Football Radar** | `/opt/football-radar/` | `127.0.0.1:18791` → `/football/` | `systemctl status football-radar.service` |
| **Client Video Delivery Portal** | `/opt/video-delivery/` (source: `G:\opc\yjp\video_delivery`) | `127.0.0.1:18792` → `http://1.14.109.188/deliver/` | `systemctl restart video-delivery.service`; deploy via `G:\opc\yjp\video_delivery\deploy\deploy_ecs.ps1` |
| **Talent Casting Studio Relay** | `/opt/talent-casting/nginx-casting-relay.locations` → `127.0.0.1:18793` | `1.14.109.188:80/_casting_relay/` (IP allowlist `139.155.152.91` + `X-Casting-Relay` header) | Public entry: `https://nasbridge.online/casting/c/<key>` (via `139.155.152.91` `/etc/nginx/snippets/talent-casting.conf`) |
| **frp server (`frps`)** | `/opt/frp/` | `:7000`, `:2222`, `:9801`, `:9901`, `:18793` | `bash /opt/frp/frps.sh start\|stop` |
| **Volcengine TOS (Object Storage)** | Private bucket `ff-video-factory99` (`cn-beijing`, `tos-cn-beijing.volces.com`, prefix `clients/<client_slug>/<run_id>/`) | 15-min V4 Presigned GET URLs (0 bytes video via 2 Mbps ECS) | ECS read-only credentials in `/opt/video-delivery/.env` (`chmod 600`, never committed); local CLI `ve` (`v2.0.8`) at `F:\tools\ve\ve.exe` + `ve tosutil` (`v4.1.7`) |
| **Local Video Studio Workbench** | `G:\opc\yjp\video_workbench` | `127.0.0.1:8787` (loopback only, never expose publicly) | Launch `G:\opc\yjp\start_workbench.ps1`; direct TOS publish via env `TOS_BUCKET`/`TOS_REGION`/`TOS_ACCESS_KEY`/`TOS_SECRET_KEY` |
| **Local Talent Casting Studio** | `G:\opc\yjp-talent-casting\talent_casting` (branch `feat/talent-casting-studio`) | Operator `127.0.0.1:8791/operator` (loopback only); Share `127.0.0.1:8792` → frp `18793` | Launch `G:\opc\yjp-talent-casting\start_casting_studio.ps1` (data in `F:\pitchcast-data\digital_human\`) |

### Talent Casting Studio Public HTTPS Relay (`nasbridge.online`)

- **Friend HTTPS Edge Host**: `ubuntu@139.155.152.91` (Tencent Cloud Ubuntu, key `C:\Users\Admin\.ssh\friend_139.pem`, domain `https://nasbridge.online`, Let's Encrypt cert).
- **Traffic Path (WeChat-friendly HTTPS)**:
  `WeChat -> https://nasbridge.online/casting/{c/,api/casting/share/,casting-share/assets/}`
  `-> /etc/nginx/snippets/talent-casting.conf` (included in `/etc/nginx/sites-enabled/nasbridge.online` `:443` block; `access_log off`, all other `/casting/*` return `403`)
  `-> http://1.14.109.188/_casting_relay/` (`/opt/talent-casting/nginx-casting-relay.locations` in `pindou.conf`; `allow 139.155.152.91; deny all;` + `X-Casting-Relay` shared header secret stored **only** on the two servers, never in git)
  `-> 127.0.0.1:18793 (frps)` → local `frpc` (`talent-casting-share` in `frp/frpc.toml`) → local `127.0.0.1:8792` (Share App).
- **Hard Security Invariant**: NEVER map or proxy port `8791` (Operator UI / Dreamina CLI / Herdr AGY Director).
- **Restarting `frpc` after editing `frp/frpc.toml`**: Because `frpc-dotfiles` runs elevated via Windows Task Scheduler and `gsudo` terminates child processes on exit, restart with:
  ```powershell
  gsudo -- pwsh -NoProfile -Command "Stop-Process -Name frpc -Force -ErrorAction SilentlyContinue; Start-Sleep -Milliseconds 500; Start-ScheduledTask -TaskName frpc-dotfiles"
  ```
- **Nginx Reloads**:
  - `1.14.109.188`: `ssh -i C:\Users\Admin\.ssh\id_ed25519_github root@1.14.109.188 "nginx -t && nginx -s reload"`
  - `139.155.152.91`: `ssh -i C:\Users\Admin\.ssh\friend_139.pem ubuntu@139.155.152.91 "sudo -n nginx -t && sudo -n nginx -s reload"`

### Video Delivery Portal Operations

- Configure ECS read-only TOS credentials: edit `/opt/video-delivery/.env` (use a Volcengine IAM sub-account with **only** `tos:GetObject` and `tos:ListBucket` on `<bucket>/clients/*`), then run `systemctl restart video-delivery.service`.
- Add/reset portal accounts from CLI (or via the web admin panel at `/deliver/`):
  ```bash
  PYTHONPATH=/opt/video-delivery/src /opt/video-delivery/.venv/bin/python -B -m video_delivery.cli --env-file /opt/video-delivery/.env add-user --username <user> --password <pass> --role client --client-slug <space> --upsert
  ```
- SQLite DB & session signing key live in `/opt/video-delivery/data/` (`chmod 700`).

## Gotcha: key file has CRLF line endings

`C:\Users\Admin\.ssh\id_ed25519_github` is stored with CRLF endings, so OpenSSH
(Git Bash / MSYS) fails to parse it with `Load key ...: invalid format` →
`Permission denied (publickey)`.

Workaround from Git Bash — use a LF-normalized temp copy:

```bash
tr -d '\r' < ~/.ssh/id_ed25519_github > /tmp/ecs_key && chmod 600 /tmp/ecs_key
ssh -i /tmp/ecs_key root@1.14.109.188 '<command>'
rm -f /tmp/ecs_key
```

Windows-native `ssh.exe` (PowerShell / cmd) handles CRLF fine, so the plain
`ssh -i C:\Users\Admin\.ssh\id_ed25519_github root@1.14.109.188` form works there.
