"""
my_pi.core.hooks —— 钩子（Hook）

钩子系统——在 agent 关键环节"插回调"，用来拦截/改写/观测，而不改主流程代码。

5 大生命周期钩子：
  - before_tool_call   工具执行前	 拦截危险操作（返回原因=拦下） 用于PermissionGate
  - after_tool_call    工具执行后    改写结果 / 观测    用于脱敏、日志
  - before_turn        每轮调模型前  可跳过本轮
  - after_turn         每轮结束     观测（忽略返回值）
  - on_error           出错时       观测
"""

class HookRegistry:
    """钩子注册表：注册 + 触发多种生命周期钩子。"""

    def __init__(self):
        self._before_tool_call = []
        self._after_tool_call = []
        self._before_turn = []
        self._after_turn = []
        self._on_error = []

    # ---------- 注册 ----------
    def on_before_tool_call(self, hook):
        self._before_tool_call.append(hook)

    def on_after_tool_call(self, hook):
        self._after_tool_call.append(hook)

    def on_before_turn(self, hook):
        self._before_turn.append(hook)

    def on_after_turn(self, hook):
        self._after_turn.append(hook)

    def on_error(self, hook):
        self._on_error.append(hook)

    # ---------- 触发 ----------
    def run_before_tool_call(self, tool_name, args):
        """返回 None=放行；否则返回拦截原因字符串。"""
        for hook in self._before_tool_call:
            result = hook(tool_name, args)
            if result is not None:
                return result  # 有钩子返回了原因 → 立即拦截（后面的钩子不跑了）
        return None  # 全部放行

    def run_after_tool_call(self, tool_name, result):
        """工具执行后。钩子可返回新结果（改写），返回 None 表示不改。"""
        current = result
        for hook in self._after_tool_call:
            try:
                new = hook(tool_name, current)
                if new is not None:
                    current = new  # 链式改写：上一个钩子的输出是下一个的输入
            except Exception:
                pass       # 观测类钩子出错不影响主流程
        return current

    def run_before_turn(self, turn, messages):
        """每轮调模型前。返回 None=继续；返回字符串=跳过本轮（附带原因）。"""
        for hook in self._before_turn:
            r = hook(turn, messages)
            if r is not None:
                return r
        return None

    def run_after_turn(self, turn, response):
        """每轮结束后。观测用，返回值忽略。"""
        for hook in self._after_turn:
            try:
                hook(turn, response)
            except Exception:
                pass

    def run_on_error(self, error):
        """出错时。观测用。"""
        for hook in self._on_error:
            try:
                hook(error)
            except Exception:
                pass
