// protocol.ts —— TS 侧的类型契约   定义"和 Python 内核通信时，数据结构长什么样"。

/** 内核事件名（与 Python 侧 event_to_dict 产出对应） */
export type KernelEventName =
  | "reasoning_delta"
  | "retry"
  | "text_delta"
  | "tool_start"
  | "tool_result"
  | "steering"
  | "followup"
  | "error"
  | "usage"
  | "turn_end"
  | "run_end";

/** 内核吐出的事件（type=event） */
export interface KernelEvent {
  type: "event";
  event?: KernelEventName;
  text?: string;
  content?: string;
  error?: string;
  duration_ms?: number;
}

/** 内核的响应（type=response） */
export interface KernelResponse {
  type: "response";
  id: number | null;
  ok: boolean;
  result?: any;
  error?: string;
}

/** 客户端选项 */
export interface KernelClientOptions {
  pythonCmd?: string;
  cwd: string;
  onEvent?: (ev: KernelEvent) => void;
  onExit?: (code: number | null) => void;
}

/** tree RPC 的条目 */
export interface TreeEntry {
  id: string;
  parent_id: string | null;
  role: string;
  preview: string;
}

/** tree RPC 的结果 */
export interface TreeResult {
  entries: TreeEntry[];
  leaf_id: string | null;
  path_ids: string[];
}
