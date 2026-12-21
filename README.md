# Drama Delivery · Orca Delivery

A local multi-repository worktree manager with an Orca panel and a standalone Git CLI. [MIT](LICENSE) · macOS · Python 3.9+ · Git

为跨仓库开发建立隔离工作区。一个任务可以同时包含多个仓库，每个仓库单独指定基线。面板显示任务状态、最近一次检查和剩余空间。开发与代码审查由你或你选择的 Agent 完成。

## 安装

目录结构示例为 ~/Workspace/example/backend/api 和 ~/Workspace/example/clients/web。支持 backend、frontend、clients 下的一级独立 Git 仓库。至少准备一个仓库。若已有同名 CLI 或任务登记，请先核对安装路径。单次安装管理一个项目，任务未回收前请勿切换根目录。

```sh
git clone https://github.com/ProMonkeyZ/orca-delivery.git
cd orca-delivery
mkdir -p ~/.local/bin ~/.config/drama-delivery ~/.local/state/drama-delivery
# 将示例路径改为实际项目根目录的绝对路径
printf '%s\n' "$HOME/Workspace/example" > ~/.config/drama-delivery/root
chmod +x bin/drama
ln -s "$PWD/bin/drama" ~/.local/bin/drama
export PATH="$HOME/.local/bin:$PATH"
drama doctor
drama repos
```

## Orca 插件

将项目根目录作为文件夹项目加入 Orca，并将需要的 Git 仓库加入同一项目。先确认 /usr/bin/python3 -I ~/.local/bin/drama dashboard 正常，再按[面板安装说明](plugin/README.md)加载本地插件。仅加载你信任的代码，Node.js Worker 以当前用户权限运行。面板通过 workspace:read 和 workspace:write 列出和打开工作区。创建原生任务需要本机运行中的 Orca 1.4.316，适配器会读取本机运行时配置并通过 Unix socket 调用内部接口。其他版本请使用 Git 模式。

在 Drama Delivery 面板选择仓库和分支，核对提交与未提交改动提示，确认创建后点击进入。新工作区从提交建立，源目录未提交的改动不会带入。少于 30 GiB 空闲空间时暂停创建。任务登记保存在 ~/.local/state/drama-delivery，请勿公开该目录。

## CLI 用法

先通过 git branch 和项目约定确认真实基线。下面假定两个仓都使用 main。

```sh
drama doctor
drama repos
drama plan demo-123 backend/api=refs/heads/main clients/web=refs/heads/main
drama start demo-123 backend/api=refs/heads/main clients/web=refs/heads/main
drama list
drama status demo-123
drama mark demo-123 checking
drama check demo-123 backend/api head git rev-parse HEAD
drama verify demo-123
```

check 在任务成员目录执行用户传入的命令，将退出码和耗时记入任务日志。参数 {scratch} 指向退出后清除的临时目录。不要运行不可信脚本。verify 只做 Git 差异检查，实际测试按仓库要求执行。

初验后暂存已审查的改动并写入 status 返回的 report 文件，再运行 drama mark demo-123 review。验收后按授权提交，工作树干净且提交树等于初验快照才能 mark accepted。确认合入基线，停止相关进程，从任务目录外运行 drama clean demo-123 预览，然后按需加 --apply。取消用 mark cancelled，仅无独有提交和额外文件时才能回收。保留分支和报告。没有自动推送、自动合并或后台清理。

## 运行与维护

原生模式通过 engine/orca_native.py 使用本地 Orca 1.4.316 内部创建接口，采用精确成员与基线提交。升级后先验证适配器，遇到超时先核对任务与实际工作区，再用 drama recover 任务名 完整工作区ID 恢复。不要对同一任务重复创建。仅 Git 模式完全脱离 Orca。原生目录中的共享软链接只读对待。

测试命令为 PYTHONPATH=engine python3 -B -m unittest discover -s tests -v。插件见 [插件说明](plugin/README.md)。
