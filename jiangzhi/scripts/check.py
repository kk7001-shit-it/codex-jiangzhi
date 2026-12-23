#!/usr/bin/env python3
"""Codex 降智检测：1 模型指纹  2 糖果题  3 章鱼骑车"""
import argparse, glob, json, math, os, re, shutil, subprocess, sys, tempfile, time, webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))  # 免安装版 Python 不会自动加入脚本目录
NAMES = {"1": "模型指纹", "2": "糖果题", "3": "章鱼骑车"}
USAGE = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens")
TIMEOUT = 2700  # 秒；思考强度高时，章鱼题可能要十几分钟以上


class Fatal(RuntimeError):
    """重试也没用的错误。"""


def parent_codex():
    """Mac / Linux：沿父进程找到正在运行的 Codex；Windows 由 run.ps1 找好传进来。"""
    pid = os.getpid()
    for _ in range(15):
        try:
            line = subprocess.run(["ps", "-o", "ppid=,comm=", "-p", str(pid)], stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, timeout=5).stdout.decode("utf-8", "replace").strip()
            parent, command = line.split(None, 1)
        except (OSError, ValueError, subprocess.SubprocessError):
            return None
        if os.path.basename(command) == "codex":
            try:
                return os.readlink(f"/proc/{pid}/exe")
            except OSError:
                return command if os.path.isabs(command) else None
        pid = int(parent)
        if pid <= 1:
            return None
    return None


def find_codex():
    """依次试：指定的、正在运行的、PATH 里的、常见安装位置；真能启动才算数。"""
    windows = os.name == "nt"
    candidates = [os.environ.get("CODEX_CLI"), os.environ.get("JIANGZHI_CODEX"), None if windows else parent_codex()]
    candidates += [shutil.which(name) for name in (("codex.cmd", "codex.exe") if windows else ("codex",))]
    if windows:
        local, roaming = os.environ.get("LOCALAPPDATA", ""), os.environ.get("APPDATA", "")
        patterns = [local + r"\OpenAI\Codex\bin\codex.exe", local + r"\OpenAI\Codex\bin\*\codex.exe",
                    local + r"\Programs\OpenAI\Codex\**\codex.exe", roaming + r"\npm\codex.cmd"]
    else:
        patterns = ["/Applications/Codex.app/Contents/Resources/codex",
                    "/Applications/ChatGPT.app/Contents/Resources/codex",
                    "/opt/homebrew/bin/codex", "/usr/local/bin/codex", str(Path.home() / ".local/bin/codex")]
    for pattern in patterns:
        candidates += sorted(glob.glob(pattern, recursive=True), key=os.path.getmtime, reverse=True)
    tried = set()
    for path in candidates:
        if not path or path in tried:
            continue
        tried.add(path)
        try:
            if subprocess.run([path, "exec", "--help"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=60).returncode == 0:
                return path
        except (OSError, subprocess.SubprocessError):
            pass
    raise RuntimeError("找不到能启动的 Codex 程序")


def config_text():
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    try:
        return (home / "config.toml").read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return ""


def config_value(key):
    top = re.split(r"(?m)^\s*\[", config_text(), maxsplit=1)[0]
    match = re.search(rf"""(?m)^\s*{key}\s*=\s*["']([^"']+)["']""", top)
    return match.group(1) if match else None


def session_events(thread):
    """逐条读取某个对话在本机的记录。"""
    if not thread:
        return
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    for path in (home / "sessions").glob(f"**/rollout-*{thread}.jsonl"):
        with open(path, encoding="utf-8", errors="replace") as lines:
            for line in lines:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if isinstance(event, dict):
                    yield event


def session_settings():
    """从当前对话的记录里读真实的模型名和思考强度，避免让模型自己猜。"""
    model = effort = None
    for event in session_events(os.environ.get("CODEX_THREAD_ID")):
        if event.get("type") == "turn_context":
            turn = event.get("payload") or {}
            inner = (turn.get("collaboration_mode") or {}).get("settings") or {}
            model = turn.get("model") or inner.get("model") or model
            effort = turn.get("effort") or turn.get("reasoning_effort") or inner.get("reasoning_effort")
    return model, effort


def clean(text):
    """报错里去掉网址和请求编号，避免截图时露出用户的线路。"""
    text = re.sub(r",?\s*(?:url|request id|cf-ray):\s*[^\s,]+", "", text, flags=re.I)
    return " ".join(re.sub(r"https?://\S+", "[网址]", text).split())


class Meter:
    """一项测试的 token 用量；失败的请求如果没有返回用量，会标记为不完整。"""

    def __init__(self):
        self.calls, self.missing = 0, 0
        self.total = dict.fromkeys(USAGE, 0)

    def add(self, usage):
        self.calls += 1
        if not usage:
            self.missing += 1
            return
        for key in USAGE:
            self.total[key] += usage.get(key) or 0


def ask(codex, prompt, model, effort, meter, sandbox="read-only", cwd=None, events=None):
    """每次都是全新的独立会话，在空文件夹里运行，不带任何项目内容。"""
    command = [codex, "exec"] + (["--ephemeral"] if events is None else []) + ["--json", "--skip-git-repo-check", "-s", sandbox,
               "--disable", "memories", "-c", "notify=[]", "-m", model]
    if os.name == "nt" and sandbox == "workspace-write" and not re.search(r"(?m)^\s*(\[windows\]|windows\.)", config_text()):
        # 没设过沙箱方式时，Windows 可能不允许写文件；只对这一次运行生效。
        command += ["-c", "windows.sandbox=unelevated"]
    if effort:
        command += ["-c", f"model_reasoning_effort={effort}"]
    # 去掉外层 Codex 会话留下的标记，其余环境（代理、CODEX_HOME 等）保持不变。
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("CODEX_SANDBOX") and k not in ("CODEX_THREAD_ID", "CODEX_CI")}
    folder = cwd or tempfile.mkdtemp()
    try:
        process = subprocess.run(command + ["-"], input=prompt.encode("utf-8"), stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, cwd=folder, env=env, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        meter.add(None)
        raise RuntimeError("超时")
    finally:
        if cwd is None:
            shutil.rmtree(folder, ignore_errors=True)
    answer, usage, error = "", None, ""
    for line in process.stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        if events is not None:
            events.append(event)
        item = event.get("item") or {}
        if event.get("type") == "item.completed" and item.get("type") == "agent_message":
            answer = item.get("text", "")
        elif event.get("type") == "turn.completed":
            usage = event.get("usage")
        elif event.get("type") in ("error", "turn.failed"):
            error = event.get("message") or (event.get("error") or {}).get("message") or error
    meter.add(usage)
    if process.returncode or error and not answer:
        if "not supported" in error:
            raise Fatal(f"你的 Codex 用不了 {model}，请更新 Codex 或换模型")
        detail = error or process.stderr.decode("utf-8", "replace").strip()[-300:] or "codex 运行失败"
        detail = clean(detail)[:200]
        if "no eligible account" in detail:
            raise Fatal(f"你的线路没有能用 {model} 的账号，请确认模型名，或稍后再试")
        raise RuntimeError(detail)
    return answer


def fingerprint(codex, model, effort, meter):
    import codex_fingerprint as fp
    models, detector, templates = fp.load_reference()
    known = {m["id"] for m in models}
    target = fp.MODEL_ALIASES.get(model, model)
    if target not in known:
        raise RuntimeError(f"指纹库没有 {model}，测了也不准")

    def one(challenge):
        need, error = math.ceil(challenge.expected_count * 0.55), None
        for _ in range(2):
            try:
                numbers = fp.parse_numbers(ask(codex, challenge.prompt, model, effort, meter))
                if len(numbers) >= need:
                    return numbers[:challenge.expected_count], None
                error = "回答的数字太少"
            except Fatal as exc:
                return None, str(exc)
            except RuntimeError as exc:
                error = str(exc)
        return None, error

    challenges = fp.generate_challenges(templates)
    replies = []
    for challenge in challenges:  # 一次只问一题
        numbers, error = one(challenge)
        if not numbers:
            raise RuntimeError(error)
        replies.append(numbers)
    if not fp.model_like(replies):
        raise RuntimeError("回答不像随手写的数字，无法比对")
    best = fp.score_replies(replies, models, detector)[0]
    same = best.model_id == target
    return same, f"{'✅ 一致' if same else '❌ 不一致'}，最像 {best.display_name}（{best.probability:.0%}）"


def candy(codex, model, effort, meter):
    prompt = (ROOT / "prompts/candy.txt").read_text(encoding="utf-8")
    answer = ask(codex, prompt, model, effort, meter)
    if not answer.strip():
        raise RuntimeError("没有回答")
    good = bool(re.search(r"(?<!\d)21(?!\d)", answer))
    return good, "✅ 答对（21）" if good else "❌ 答错（正确是 21）"


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for child in value.values():
            yield from strings(child)
    elif isinstance(value, list):
        for child in value:
            yield from strings(child)


def html_in(text):
    """从一段文字、命令或补丁里取出带 svg 的完整网页。"""
    if "<svg" not in text.lower() and "\\u003csvg" not in text.lower():
        return []
    versions = [text]
    try:  # 工具参数常常是一层 JSON
        versions += list(strings(json.loads(text)))
    except ValueError:
        pass
    if "\n" not in text.strip() and "\\n" in text:  # 写在代码字符串里的换行和引号
        versions.append(text.replace("\\r", "").replace("\\n", "\n").replace('\\"', '"').replace("\\'", "'"))
    pages = []
    for version in versions:
        if "*** Begin Patch" in version:
            version = "\n".join(line[1:] for line in version.splitlines() if line.startswith("+"))
        pages += re.findall(r"(?is)<!doctype html.*?</html\s*>|<html.*?</html\s*>", version)
    return [page for page in pages if "<svg" in page.lower()]


def find_page(folder, events, answer, started):
    """先找本次文件夹，再找模型提到的路径，最后从它写过的代码里取，不怕文件没写成。"""
    def newest(paths):
        fresh = [p for p in paths if p.is_file() and p.stat().st_size and p.stat().st_mtime >= started - 2]
        return max(fresh, key=lambda p: p.stat().st_mtime, default=None)

    page = newest([p for ext in ("*.html", "*.htm") for p in folder.rglob(ext)])
    if page:
        return page
    texts = [answer] + [text for event in events for text in strings(event.get("item") or event.get("payload") or {})]
    paths = []
    for text in texts:
        for match in re.findall(r"""(?:[A-Za-z]:[\\/]|~?/)[^"'`<>|*?\r\n()\[\]]*?\.html?\b""", text):
            try:
                path = Path(match.replace("\\\\", "\\")).expanduser()
                if path.is_file():
                    paths.append(path)
            except (OSError, RuntimeError, ValueError):
                pass
    page = newest(paths)
    if page:
        return page
    codes = [code for text in texts for code in html_in(text)]
    if codes:
        page = folder / "octopus.html"
        page.write_text(codes[-1], encoding="utf-8")
        return page
    return None


def octopus(codex, model, effort, meter):
    prompt = (ROOT / "prompts/octopus.txt").read_text(encoding="utf-8")
    folder = Path.home() / "codex-jiangzhi" / time.strftime("%Y%m%d-%H%M%S")
    folder.mkdir(parents=True)
    events, started = [], time.time()
    answer, failure = "", None
    try:
        answer = ask(codex, prompt, model, effort, meter, "workspace-write", str(folder), events)
    except RuntimeError as exc:
        failure = exc
    thread = next((e.get("thread_id") for e in events if e.get("type") == "thread.started"), None)
    page = find_page(folder, events + list(session_events(thread)), answer, started)
    if thread:  # 这次对话只为检测而开，取完代码就删掉，不留在用户的对话列表里
        try:
            subprocess.run([codex, "delete", "--force", thread], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=60)
        except (OSError, subprocess.SubprocessError):
            pass
    if not page:
        if not any(folder.iterdir()):
            folder.rmdir()
        if failure:
            raise failure
        raise RuntimeError(f"没有生成网页。Codex 最后说：{clean(answer)[:160] or '（没说话）'}")
    try:
        webbrowser.open(page.resolve().as_uri())
    except Exception:
        pass
    return None, f"👀 自己看图：{page}"


RUNNERS = {"1": fingerprint, "2": candy, "3": octopus}


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tests", nargs="+", choices=["1", "2", "3"])
    parser.add_argument("-m", "--model")
    parser.add_argument("-r", "--effort", help="思考强度；默认指纹和糖果题用 low，章鱼用当前对话的设置")
    args = parser.parse_args()
    tests = sorted(set(args.tests))
    model, effort = session_settings()
    model = args.model or model or config_value("model")
    effort = effort or config_value("model_reasoning_effort")
    # 指纹库是低思考强度采的，糖果题也固定用 low 才好比较；章鱼题跟随用户自己的设置。
    efforts = {t: args.effort or (effort if t == "3" else "low") for t in tests}
    if not model:
        print("未测成：不知道要测哪个模型，请说明模型名，例如 gpt-6.3-astra")
        sys.exit(1)
    try:
        codex = find_codex()
    except RuntimeError as exc:
        print(f"未测成：{exc}")
        sys.exit(1)

    meters = {t: Meter() for t in tests}

    def run(test):
        try:
            return RUNNERS[test](codex, model, efforts[test], meters[test])
        except Exception as exc:
            return "error", f"⚠️ 未测成：{exc}"

    results = {test: run(test) for test in tests}  # 按顺序，一项测完再测下一项

    print(f"检测模型：{model}\n")
    print("| 测试 | 结果 | 思考强度 | 请求 | 输入 token（其中缓存） | 输出 token（其中思考） |\n|---|---|---|---|---|---|")
    total, calls, missing = dict.fromkeys(USAGE, 0), 0, 0

    def row(name, text, level, count, t, lost):
        mark = "+" if lost else ""
        print(f"| {name} | {text} | {level} | {count} | {t[USAGE[0]]:,}{mark}（{t[USAGE[1]]:,}） "
              f"| {t[USAGE[2]]:,}{mark}（{t[USAGE[3]]:,}） |")

    for test in tests:
        meter = meters[test]
        row(NAMES[test], results[test][1].replace("|", "/"), efforts[test] or "默认", meter.calls, meter.total, meter.missing)
        calls, missing = calls + meter.calls, missing + meter.missing
        for key in USAGE:
            total[key] += meter.total[key]
    if len(tests) > 1:
        row("合计", "", "", calls, total, missing)
    if missing:
        print("\n带 + 的表示有请求没返回用量，实际可能更多。")

    finger, sweet = (results.get(t, (None,))[0] for t in "12")
    if finger is False and sweet is False:
        verdict = "疑似降智：指纹和糖果题都没过。隔一会儿再测一次确认。"
    elif finger is False or sweet is False:
        verdict = "有一项没过，不能确定，建议再测一次。"
    elif True in (finger, sweet):
        verdict = "没发现明显异常。"
    elif "error" in (finger, sweet) or results.get("3", (None,))[0] == "error":
        verdict = "没测成，无法判断。"
    else:
        verdict = "章鱼画得越完整、细节越多越好，请自己看图判断。"
    print(f"\n结论：{verdict}（仅供参考）")
    if all(r[0] == "error" for r in results.values()):
        sys.exit(1)


if __name__ == "__main__":
    main()
