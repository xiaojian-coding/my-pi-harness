"""
my_pi.rpc —— RPC 无头服务层

把 Agent 包装成"stdio 上的 JSON 服务"：
  stdin  收 JSON 命令行（prompt / steer / follow_up / reset / ...）
  stdout 吐 JSON 事件行（text_delta / tool_result / turn_end / run_end / ...）
"""
