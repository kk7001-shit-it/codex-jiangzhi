---
name: jiangzhi
description: 检测 Codex 是否降智。用户说“检测降智”“测指纹”“糖果题”“章鱼测试”时使用。
---

1. 用户没说测哪项，只回复下面这句，等用户选：
   选哪项？1 模型指纹　2 糖果题　3 章鱼骑车
2. 运行一次，每次只测一项；Python 等环境由脚本自己处理，不要另外检查或安装：
   - Windows：`powershell -NoProfile -ExecutionPolicy Bypass -File "<本 skill 目录>\scripts\run.ps1" 编号`
   - Mac / Linux：`sh "<本 skill 目录>/scripts/run.sh" 编号`
   - 只有用户说了模型名才加 `-m 模型名`；没说就不加，脚本会自己读，不要猜。
   - 需要联网并启动本机 Codex，直接申请在沙箱外运行。1 和 2 约几分钟，3 可能要 15 分钟以上；等待时间设到最长，少轮询，不要中途停掉。
3. 把脚本输出原样发给用户，不加解释。脚本给出结果或“未测成”后就停，不要自己答题、重跑或猜结果。
