# Codex 降智检测

把下面这句话发给 Codex：

> 请帮我安装这个 Codex skill：https://github.com/kk7001-shit-it/codex-jiangzhi

装好后重启 Codex，新开对话说：

> 检测降智

然后选：1 模型指纹、2 糖果题、3 章鱼骑车、4 全部。

也可以直接说“检测降智，测 1 和 2，模型 gpt-6.3-astra”。

## 需要什么

- 已登录的 Codex
- Python 3.10 以上

## 给 AI 的安装步骤

1. 下载本仓库，把里面的 `jiangzhi` 文件夹完整复制到 `$CODEX_HOME/skills/jiangzhi`（没设置 `CODEX_HOME` 就用用户目录下的 `.codex/skills/jiangzhi`）。没有 git 时下载 https://github.com/kk7001-shit-it/codex-jiangzhi/archive/refs/heads/main.zip
2. 已有同名文件夹时，先问用户是否覆盖。
3. 检查 Python 版本，低于 3.10 或没有时告诉用户，征得同意后再安装。
4. 不要修改 Codex 的配置和登录信息，不要运行检测。
5. 完成后只回复：安装好了，请重启 Codex，新开对话说“检测降智”。

## 说明

- 检测会向你的 Codex 发真实请求，消耗你自己的额度，结果里会列出每项用了多少 token。
- 结果仅供参考，不能证明官方更换了模型。
- 章鱼图保存在用户目录的 `codex-jiangzhi` 文件夹。

## 来源

- 指纹代码：[haowang02/codex-cli-fingerprint](https://github.com/haowang02/codex-cli-fingerprint)（MIT）
- 指纹算法与数据：[Ikaleio/dubias](https://github.com/Ikaleio/dubias)、[xqy2006/ModelTrace](https://github.com/xqy2006/ModelTrace)（MIT，见 `jiangzhi/scripts/LICENSE.lm-detector`）
- 糖果题：[haowang02/codex-candy-eval](https://github.com/haowang02/codex-candy-eval)
- 章鱼题：来自社区
