# 应用商店上架

状态：已选定 Google Play，暂缓执行，由维护者决定何时开始。酷安在评估前置条件，尚未决定。Apple 暂不上架。
规则核对于 2026-12-22，动手前重新核对。

## Google Play

维护者本人先做：

1. 在 [Play Console](https://play.google.com/console/signup) 注册个人账号，一次性费用 25 美元，完成身份和 Android 设备验证。
2. 填写交易商（trader）声明。免费、无广告、不收款时预计可选非交易商，以[官方标准](https://support.google.com/googleplay/android-developer/answer/17594752)为准。
3. 找 15 到 20 位测试者。新个人账号需要至少 12 人[连续参加封闭测试 14 天](https://support.google.com/googleplay/android-developer/answer/14151465)，才能申请正式发布。

项目现状和缺口：

- 目标 API 36，符合[当前要求](https://support.google.com/googleplay/android-developer/answer/11926878)。
- 2026-12-21 的本地 arm64 包里，29 个原生库的 LOAD 段都按 16 KB 对齐，尚未在 16 KB 设备上运行。
- 缺 AAB：`android/fcitx5/build.sh` 目前只运行 `assembleRelease`。
- 缺独立的中英文隐私政策网页，内容须覆盖麦克风、剪贴板和语音模型下载。
- 缺中英文商店说明、截图、图标、横幅和数据安全表。

首次上传前确定（建议，待维护者确认）：

- 沿用包名 `io.github.yongzhaooo.rimeflow`，上架后不能改。
- 在 Play App Signing 导入现有正式密钥，让 GitHub 版和 Play 版可以互相覆盖升级。

恢复时先做 AAB 构建和隐私政策，再准备商店材料。

## 酷安

- 工信部规定分发平台[不得为未备案的 App 提供分发](https://www.gov.cn/zhengce/zhengceku/202308/content_6897341.htm)。通知把备案义务限定于境内互联网信息服务，没有写明离线工具是否豁免。
- 酷安现行的实名、备案和软件著作权要求尚未核实：[开发者文档](https://developer.coolapk.com/)未能读取。登录后先看“开发者认证”，再向酷安确认：离线输入法只联网下载语音模型，是否需要备案号和软件著作权。
- 得到答复前不购买服务器、域名或代办服务。
