# 用手机热点共享阅读器

手机开热点，Windows 电脑和同学的设备连到同一个热点。由电脑提供阅读服务。安装 Docker Desktop（Linux 容器模式）后，在仓库根目录的 PowerShell 输入一条命令。

~~~powershell
.\run.ps1
~~~

启动器会在后台打开 Docker、等待服务就绪，并在默认浏览器打开阅读器。电脑已信任项目证书时会复用热点 HTTPS 地址；首次使用可从自动打开的本机入口登录。两个地址分别保存登录会话，使用同一账号即可访问同一书架。

关闭终端后可以继续阅读。电脑标签页、手机页面和登录前的书架都会定时报到。最后一次报到约 3 分钟后，启动器停止本项目容器并保留数据库和原文件。手机锁屏或断网较久可能暂停报到。再次执行同一命令即可恢复服务。需要全天给同学共享或持续采集时，改用下面的常开启动方式。

~~~powershell
.\deploy\reader.ps1 start
~~~

首次启动会构建镜像、建表、导入随附公共外刊并启动定时采集。打开项目下的 `.reader-local/join.html` 展示当前热点的二维码。换热点后重新运行启动命令。多张物理网卡同时在线时，优先使用仍有效的上次地址，再选择 Wi-Fi，也可用 `-LanIp` 指定地址。只在本机使用可加 `-LocalOnly`。默认端口是 8780 和 8443，可通过 `-HttpPort`、`-HttpsPort` 更改。手机热点开启者本身能否访问客户端由手机系统的热点隔离设置决定。

AI 密钥可以单独放在本机的 `.reader-local/deepseek-api-key.txt`，第一行仅填密钥本身，保存后重新启动。该文件已从 Git、镜像构建和公共资料包中排除。选用其他模型时在 `.reader-local/app.env` 设置 `DEEPSEEK_MODEL`。

| 入口 | 手机端使用方式 |
| --- | --- |
| HTTP 在线阅读 | 同热点设备直接扫码浏览公共书架。涉及个人账号和密码时使用 HTTPS。 |
| HTTPS 登录、续读与离线阅读 | 由部署者把本机的 `.reader-local/reader-ca.crt` 通过可信途径交给设备所有者，安装并信任这台电脑专用的根证书，再扫 HTTPS 码。Android 可在系统安全设置中安装 CA；iOS 安装描述文件后，在“设置 → 通用 → 关于本机 → 证书信任设置”启用完全信任。按设备系统及组织策略操作。登录后在阅读页先保存材料，再断网打开。 |

根证书的私钥只在网关 Docker 卷内。团队只分发公开的 `reader-ca.crt`。停止使用该环境后，可在手机移除该根证书。本地服务未映射 PostgreSQL 或书库内部端口。

## 手机和电脑怎么验收

手机和电脑先连到同一 Wi-Fi 或热点。Windows 电脑开着 Docker Desktop，运行 `.\deploy\reader.ps1 start` 后打开 `.reader-local/join.html`。地址以当次生成的二维码为准。

| 操作 | 应看到的结果 |
| --- | --- |
| 手机扫在线阅读码，在公共书架选「气候与环境」，点一篇的「阅读」 | 可以看到标题、来源和正文。切换字号后，正文随之变化。 |
| 游客在电脑搜索 `War and Peace`，打开书，换章并翻到下一页。关闭阅读器，刷新网页，再从书架打开同一本 | 同一浏览器会回到刚才的章节和段落。 |
| 两端信任本机根证书，打开同一个 HTTPS 地址并登录同一账号。在电脑翻书后关闭阅读器，等同步完成，再在手机打开同一本 | 两台设备从同一版书的同一段开始；因屏幕宽度不同，每行字数可以不同。 |
| 手机打开一篇韩文外刊并点「保存离线」。看到保存成功后，断网并刷新，从「离线阅读」打开；往后读几段、关闭，再打开 | 缓存的正文可读，第二次打开能回到刚读到的段落。 |

## 连接诊断

~~~powershell
.\deploy\reader.ps1 links
.\deploy\reader.ps1 status
python deploy/doctor.py
~~~

`status` 显示容器、长书数量、各刊源任务和本机 HTTP 状态。`doctor.py` 检查无线网卡地址上的 HTTP、HTTPS 证书、公共书架和书库接口。本机正常而手机超时，先核对两端 Wi-Fi 和二维码 IP，再检查热点的客户端隔离及 Windows 入站防火墙。如果需要添加入站规则，在管理员 PowerShell 运行 `.\deploy\reader.ps1 start -OpenFirewall`。规则只对所选网卡、本机地址、本地子网和两个网页端口生效。重新指定 IP 或端口后重新运行此命令。停止服务用 `.\deploy\reader.ps1 stop`，数据保存在命名卷里。

## 迁移长书和公共外刊

仓库包含可离线使用的初始公共外刊。完整长书库从单独交接的公共备份恢复。传输工具使用 Python 3.11 或更新版本，仅依赖标准库。

~~~powershell
python deploy/transfer.py restore "C:\ReaderBackups\reader-library-20261114"
python deploy/transfer.py export "C:\ReaderBackups\class-public-01"
~~~

迁移到另一台电脑：克隆同一版本、运行启动命令，在空的长书库上执行 `restore` 并传入导出的目录。备份包括 PostgreSQL 逻辑备份、原件 ZIP、公共文章各版本和文件 SHA-256。恢复前校验文件；所有长书在一个事务中写入。重复恢复同一份包会复用导入记录，遇到不同的现有长书库会停止。旧 Team1 导出兼容原有的文件大小记录。恢复后执行 `status` 核对数量，打开《战争与和平》及一篇外刊核对分段和版本。容器里的长书 CLI 仍可交互：

~~~powershell
docker compose --env-file .reader-local/db.env --env-file .reader-local/network.env exec library python -m reader shell
~~~

公共文章的出处、翻译关系和所在版本保存在资料包中，目标机可以按同一版本重现原段。

个人账号和学习记录单独处理。`private-backup` 包含口令哈希和私人学习资料，应只交给相应环境的管理员。会话和验证码在备份中清除。

~~~powershell
python deploy/transfer.py private-backup "C:\ReaderBackups\private.sqlite"
~~~

恢复个人资料时，在**新环境、首次启动服务之前**操作。先运行 `.\deploy\reader.ps1 prepare`，再运行 `docker compose --env-file .reader-local/db.env build web` 和 `python deploy/transfer.py private-restore "C:\ReaderBackups\private.sqlite"`，最后运行 `.\deploy\reader.ps1 start`。已有学习库的环境会拒绝覆盖。可选的账号验证邮箱和 AI 配置放在本机 `.reader-local/app.env`，与 GitHub 的团队通知凭据分别保存。

## 阅读活动监控

在部署主机运行 `python deploy/configure_monitor.py` 设置独立的监控用户名和密码，然后按原方式运行 `.\run.ps1` 或 `.\deploy\reader.ps1 start`。电脑默认入口是 `http://127.0.0.1:8780/monitor/admin/activity`，同热点设备可用已信任的 HTTPS 站点地址加同一路径。更换凭据后重新启动会使旧监控会话失效。

时间线显示访问者的阅读账号或「游客」、服务器收到的 IP 和设备类型。书名、版本、章节、段落、翻页与词卡释义来自阅读器实际显示的内容。可见阅读页切走、关闭或连续 90 秒无交互会结束一个阅读时段。时长按活动窗口估算。设备突然掉电时最后一个时段可能无法上报。共用热点或网络代理的访问者可能显示同一 IP。

问答显示用户原问题、返回给用户的回答、请求耗时、模型调用耗时和供应商返回的输入/输出/总 token；缺少用量时显示「未返回」。本地推荐会显示零次模型调用。监控只向已登录的独立监控账号开放，读者界面提示这些记录会被保存。日志位于学习数据卷的 `reader-monitor.sqlite3`，默认保留 30 天，公共书库导出不含该文件。监控页默认打开最近 80 条，点击「查看更早记录」可以向前翻阅。

## 团队更新邮件

每次推送 `main` 都运行测试。发布大版本时，在这次推送的最后一条提交说明中单独写上 `[major-release]`，才会向 `WHALE_MAIL_TO` 发送该次推送的团队摘要。日常功能和修复的发信任务自动跳过。邮件包含测试结果、提交链接和鲸鱼插画。

| 设置 | 值 |
| --- | --- |
| Variable `WHALE_MAIL_TO` | 同意接收摘要的一个邮箱 |
| Secrets `WHALE_SMTP_USER`、`WHALE_SMTP_PASSWORD` | 发件邮箱及其 SMTP 授权码 |
| 可选 Variables `WHALE_SMTP_HOST`、`WHALE_SMTP_PORT` | 默认 QQ SMTP 的 TLS 端口 465 |

GitHub 原生 PR 通知由每个用户的订阅设置控制。提交标题使用普通功能描述。邮件系统接受投递后，最终收件和垃圾邮件分类以收件箱为准。

已有机器的旧学习数据可通过一次性认领码归属到指定账号。管理员在本机容器中运行下方命令，把短期认领码交给数据所有者，在注册页使用。

~~~powershell
docker compose --env-file .reader-local/db.env --env-file .reader-local/app.env --env-file .reader-local/network.env exec web python -m scripts.claim_local_account
~~~

## 在主机查看账号

在仓库根目录运行 `.\admin.ps1`。主机会打开本机账号管理页，一次性入口两分钟有效，管理会话持续三十分钟。点用户名旁的「查看」可查最近 90 天的登录时间、来源 IP、设备与浏览器。旧账号从升级后的首次登录开始记录。若网络经过地址转换，界面显示服务端实际收到的来源地址。

账号列表显示密码设置状态。要帮助读者恢复账号，在该读者详情中生成一次性恢复码，交给本人在登录页选择「忘记密码 → 使用管理员恢复码」。恢复码十分钟有效，重置成功后，之前登录的设备需要重新登录。
