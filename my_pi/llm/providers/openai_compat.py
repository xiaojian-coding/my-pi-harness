"""
my_pi.llm.providers.openai_compat —— OpenAI 兼容格式的通用 provider

大多数服务商（DeepSeek / OpenAI / 各种兼容网关）都用同一套 /chat/completions 协议。
抽到这里，各家只差 base_url + 是否支持 thinking 参数。

子类可覆盖：
  - supports_thinking()：是否发送 thinking/reasoning_effort。默认 False。
    用方法而非类属性，是因为"支持与否"是模型级的
"""

import json
import sys
import time
import http.client
import urllib.request
import urllib.error

from my_pi.llm.providers.base import Provider
from my_pi.llm.stream import StreamAccumulator
from my_pi.llm.events import text_delta_event, reasoning_delta_event, retry_event, done_event, error_event
from my_pi.llm.retry import RetryPolicy, is_retryable, compute_delay_seconds


class OpenAICompatProvider(Provider):
    """OpenAI 兼容 /chat/completions 的通用流式实现。"""

    # 是否支持 stream_options.include_usage（OpenAI 有，大多数兼容服务也有）
    SUPPORTS_USAGE = True

    def supports_thinking(self):
        """当前 provider/model 是否支持 thinking/reasoning_effort 参数。子类覆盖。"""
        return False

    def __init__(self, config):
        super().__init__(config)
        self.retry_policy = RetryPolicy()

    def _build_body(self, clean_messages, tools):
        body = {
            "model": self.config.model,
            "messages": clean_messages,
            "stream": True,
        }
        if self.SUPPORTS_USAGE:
            body["stream_options"] = {"include_usage": True}
        if tools:
            body["tools"] = tools
        # 思考模式（仅支持的服务商/模型）
        if self.supports_thinking() and getattr(self.config, "thinking", False):
            body["thinking"] = {"type": "enabled"}
            body["reasoning_effort"] = getattr(self.config, "reasoning_effort", "high")
        return body

    def _headers(self):
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.config.api_key}",
        }

    def stream(self, messages, tools=None, cancellation=None):
        """流式调（带重试；重试可被取消令牌打断）。"""
        clean_messages = []
        for m in messages:
            clean_messages.append(m if isinstance(m, dict) else m.to_dict())

        url = f"{self.config.base_url}/chat/completions"
        body = self._build_body(clean_messages, tools)
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        # 代码级铁证：每次请求实际发往哪家（走 stderr，不污染协议通道）
        print(f"[LLM] POST {url}（model={self.config.model}, attempt 1..）",
              file=sys.stderr, flush=True)

        last_error = None
        for attempt in range(1, self.retry_policy.max_retries + 1):
            req = urllib.request.Request(url, data=data, headers=self._headers(), method="POST")
            try:
                with urllib.request.urlopen(req, timeout=120) as resp:
                    acc = StreamAccumulator()
                    saw_done = False
                    try:
                        for raw_line in resp:
                            line = raw_line.decode("utf-8", errors="replace").strip()
                            if not line or not line.startswith("data:"):
                                continue
                            data_str = line[len("data:"):].strip()
                            if data_str == "[DONE]":
                                saw_done = True
                                break
                            try:
                                chunk = json.loads(data_str)
                            except json.JSONDecodeError:
                                continue
                            # usage-only 收尾块：choices 键存在但为 []（GLM/DeepSeek 流末尾都有），
                            # get 的默认值不生效——必须显式判空，否则 [0] 越界
                            choices = chunk.get("choices") or []
                            if not choices:
                                if chunk.get("usage"):
                                    acc.feed_usage(chunk["usage"])
                                continue
                            choice = choices[0]
                            delta = choice.get("delta", {})
                            if choice.get("finish_reason"):
                                acc.set_finish_reason(choice["finish_reason"])
                            if chunk.get("usage"):
                                acc.feed_usage(chunk["usage"])
                            # 思维链（DeepSeek 思考模式）
                            if delta.get("reasoning_content"):
                                acc.feed_reasoning(delta["reasoning_content"])
                                yield reasoning_delta_event(delta["reasoning_content"])
                            if delta.get("content"):
                                acc.feed_text(delta["content"])
                                yield text_delta_event(delta["content"])
                            for tc in delta.get("tool_calls", []) or []:
                                fn = tc.get("function", {})
                                acc.feed_tool_call(tc.get("index", 0), tc.get("id", ""),
                                                   fn.get("name", ""), fn.get("arguments", ""))
                    except (http.client.IncompleteRead, ConnectionError, OSError) as io_err:
                        # 流中途断流：按可重试错误处理（不把半截内容当成功）
                        last_error = f"流中断：{io_err}"
                        if is_retryable(last_error) and attempt < self.retry_policy.max_retries:
                            delay = compute_delay_seconds(attempt, self.retry_policy)
                            yield retry_event(attempt, self.retry_policy.max_retries, delay, last_error)
                            if self._wait_cancelable(cancellation, delay):
                                yield error_event("已取消（重试等待中）")
                                return
                            continue
                        yield error_event(last_error)
                        return

                    # 流结束但没收到 [DONE] → 截断，不能当正常结束
                    if not saw_done:
                        last_error = "流未正常结束（未收到 [DONE]，可能被截断）"
                        if is_retryable(last_error) and attempt < self.retry_policy.max_retries:
                            delay = compute_delay_seconds(attempt, self.retry_policy)
                            yield retry_event(attempt, self.retry_policy.max_retries, delay, last_error)
                            if self._wait_cancelable(cancellation, delay):
                                yield error_event("已取消（重试等待中）")
                                return
                            continue
                        yield error_event(last_error)
                        return

                    response = acc.finish("toolUse" if acc.tool_calls else "stop")
                    yield done_event(response)
                    return

            except urllib.error.HTTPError as e:
                err_body = e.read().decode("utf-8", errors="replace")
                last_error = f"HTTP {e.code}: {err_body}"
                if is_retryable(last_error) and attempt < self.retry_policy.max_retries:
                    delay = compute_delay_seconds(attempt, self.retry_policy)
                    yield retry_event(attempt, self.retry_policy.max_retries, delay, last_error)
                    if self._wait_cancelable(cancellation, delay):
                        yield error_event("已取消（重试等待中）")
                        return
                    continue
                yield error_event(last_error)
                return

            except urllib.error.URLError as e:
                last_error = f"网络错误：{e.reason}"
                if is_retryable(last_error) and attempt < self.retry_policy.max_retries:
                    delay = compute_delay_seconds(attempt, self.retry_policy)
                    yield retry_event(attempt, self.retry_policy.max_retries, delay, last_error)
                    if self._wait_cancelable(cancellation, delay):
                        yield error_event("已取消（重试等待中）")
                        return
                    continue
                yield error_event(last_error)
                return

        yield error_event(last_error or "未知错误")

    @staticmethod
    def _wait_cancelable(cancellation, delay):
        if cancellation is not None:
            return cancellation.wait(delay)
        time.sleep(delay)
        return False
