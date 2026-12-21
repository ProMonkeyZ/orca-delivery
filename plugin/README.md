# Drama Delivery · Orca 面板

本地开发插件 local.drama-delivery，面向 macOS 和 Orca 1.4.316。先安装独立 CLI，确认 /usr/bin/python3 -I ~/.local/bin/drama dashboard 可用。面板通过固定入口调用本机程序，按任务目录匹配 Orca workspace.list 返回的本机工作区，再调用 workspace.open。仅允许面板发起概览、仓库列表、预览、创建与打开。回收只从 CLI 执行。

此插件的 trusted-worker 拥有本机用户权限，开发目录修改会生效。只在信任本目录和 CLI 时加载。任务变动由本地文件监听刷新，Worker 休眠、宿主状态变化或更新延迟时可点刷新。初验标记仅显示最近一次命令的结果。历史最多展示最近二十项。

在 plugin 目录内运行 orca plugin types .，然后 tsc --noEmit、orca plugin test . --json、orca plugin check . --json。加载用 orca plugin dev load . --json，按 Orca 提示核对权限。打开用 orca plugin open local.drama-delivery --json。卸载开发目录用 orca plugin dev unload local.drama-delivery --json，CLI 和任务数据仍保留。
