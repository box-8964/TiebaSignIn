<div align="center"> 
<h1 align="center">贴吧签到助手</h1>
<img src="https://img.shields.io/github/issues/LuoSue/TiebaSignIn-1?color=green">
<img src="https://img.shields.io/github/stars/LuoSue/TiebaSignIn-1?color=yellow">
<img src="https://img.shields.io/github/forks/LuoSue/TiebaSignIn-1?color=orange">
<img src="https://img.shields.io/github/license/LuoSue/TiebaSignIn-1?color=ff69b4">
<img src="https://img.shields.io/github/languages/code-size/LuoSue/TiebaSignIn-1?color=blueviolet">
</div>

# 简介

用的是手机端的接口，签到经验更多，用户只需要填写`BDUSS`即可，使用Github Actions自动签到。

# 功能

+ 贴吧自动签到
+ 签到结果通过企业微信群机器人推送到企业微信群

# 使用方法

## 1.fork本项目
### 必须检查的仓库设置

1. 确保 `Settings -> Actions -> General` 中 Actions 处于启用状态。`tieba.yml` 中的 `workflow-keepalive` job 已配置 `actions: write` 权限，无需授予仓库 `Read and write permissions`。

2. 确保仓库没有被 Archived（Settings -> General -> Danger Zone: Archive repository）。

## 2.获取BDUSS

在网页中登录上贴吧，然后按下`F12`打开调试模式，在`cookie`中找到`BDUSS`，并复制其`Value`值。

![](./assets/获取BDUSS.gif)

## 3.将BDUSS添加到仓库的Secrets中

Name | Value
-|-
BDUSS | xxxxxxxxxxx

将上一步骤获取到的`BDUSS`粘贴到`Secrets`中

![](./assets/添加BDUSS.gif)

## 4.将WECHAT_WEBHOOK_KEY添加到仓库的Secrets中

Name | Value
-|-
WECHAT_WEBHOOK_KEY | 企业微信群机器人 Webhook 地址里 key= 后面那一段

在你 fork 的仓库 Settings → Secrets and variables → Actions → New repository secret 加一条

## 5.开启actions

默认`actions`是处于禁止的状态，需要手动开启。

![](./assets/开启actions.gif)

## 6. 首次运行及检查

进入 `Actions → Daily Tieba Sign-In → Run workflow`，选择默认分支后运行。
如需验证新提交，请创建一次新的运行。旧任务的 `Re-run` 仍使用原提交。
修改 `run.txt` 不会触发签到。

![](./assets/运行结果.gif)

## 每日签到

计划时间为每天北京时间 **01:00**，对应前一天 UTC 17:00。
在 Actions 页面用 `event:schedule` 筛选自动运行。GitHub 在高负载时可能延迟或跳过定时任务。
定时运行及默认分支上的手动运行都会执行 `workflow-keepalive`。如果工作流已停用，需要先在 Actions 页面重新启用。

获取关注列表时，每页最多请求 3 次，两次重试分别等待 60 秒及 180 秒。
列表为空、响应异常或分页中断且重试无效时，本次任务会在签到前以退出码 1 结束。
若已配置 `WECHAT_WEBHOOK_KEY`，将推送一次失败通知。
正常运行后请查看签到汇总，个别贴吧被屏蔽或限制签到仍会单独统计。

## 2026-9-11

+ 增加了推送签到结果到企业微信群机器人功能

## 2026-5-30

+ 代码重构

+ 修改 API 以及签到策略

## 2020-11-01

+ 代码重构

+ 修改签到策略

大大提高一次运行，贴吧签到的成功率，基本很少的贴吧会签到失败。

+ 去除多用户的支持

+ 增加支持server酱推送，可以推送至微信

## 2020-10-19

~~增加支持多账户签到，每个账号的`BDUSS`使用`&&`分割，具体格式如下。~~
