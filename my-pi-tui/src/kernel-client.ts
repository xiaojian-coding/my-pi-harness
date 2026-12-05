// kernel-client.ts —— Python 内核客户端（TypeScript 版）
//
// 职责：
//   1. spawn 拉起 `python -m my_pi --rpc`（无头模式）
//   2. 通过 stdin/stdout 上的 JSONL 协议通信（发请求 / 收响应 / 收事件）
//   3. stderr 转发到本进程 stderr（内核调试信息不进协议通道）

import { spawn, type ChildProcess } from "node:child_process";
import readline from "node:readline";
import type { KernelEvent, KernelResponse, KernelClientOptions } from "./protocol.js";

interface Waiter {
  resolve: (r: KernelResponse) => void;
  reject: (e: Error) => void;
}

export class KernelClient {
  private child!: ChildProcess;
  private pending: Map<number, Waiter> = new Map();
  private nextId: number = 1;
  private onEvent: (ev: KernelEvent) => void;
  private onExit: (code: number | null) => void;
  private readyPromise: Promise<boolean>;

  constructor(opts: KernelClientOptions) {
    this.onEvent = opts.onEvent ?? (() => {});
    this.onExit = opts.onExit ?? (() => {});

    // ① 先拉起子进程（_waitReady 要监听它的 stderr，所以必须先有 this.child）
    this.child = spawn(opts.pythonCmd ?? "python", ["-m", "my_pi", "--rpc"], {
      cwd: opts.cwd,
      env: { ...process.env, PYTHONIOENCODING: "utf-8" },
    });

    // ② stdout：一行一个 JSON
    const rl = readline.createInterface({ input: this.child.stdout! });
    rl.on("line", (line: string) => this._handleLine(line));

    // ③ stderr：内核调试信息，原样转发
    this.child.stderr!.on("data", (d: Buffer) => process.stderr.write(d));

    // ④ 退出：reject 所有 pending（否则 promise 永挂，busy 永远 true）
    this.child.on("exit", (code: number | null) => {
      for (const [, w] of this.pending) {
        w.reject(new Error(`内核已退出 code=${code}`));
      }
      this.pending.clear();
      this.onExit(code);
    });
    // ④b spawn 错误（命令不存在等）
    this.child.on("error", (err: Error) => {
      for (const [, w] of this.pending) w.reject(err);
      this.pending.clear();
      this.onExit(null);
    });

    // ⑤ 等就绪信号（最后才调）
    this.readyPromise = this._waitReady();
  }

  private _waitReady(): Promise<boolean> {
    return new Promise((resolve) => {
      const timer = setTimeout(() => resolve(false), 5000);
      const onStderr = (chunk: Buffer) => {
        if (chunk.toString().includes("RPC server ready")) {
          clearTimeout(timer);
          this.child.stderr!.off("data", onStderr);
          resolve(true);
        }
      };
      this.child.stderr!.on("data", onStderr);
    });
  }

  async start(): Promise<void> {
    const ok = await this.readyPromise;
    if (!ok) throw new Error("内核未在 5 秒内就绪（RPC server ready 未收到），请检查 Python 环境");
  }

  private _handleLine(line: string): void {
    if (!line.trim()) return;
    let msg: KernelResponse | KernelEvent;
    try {
      msg = JSON.parse(line);
    } catch {
      return;
    }
    const anyMsg = msg as any;
    if (anyMsg.type === "response" && anyMsg.id != null && this.pending.has(anyMsg.id)) {
      const waiter = this.pending.get(anyMsg.id)!;
      this.pending.delete(anyMsg.id);
      waiter.resolve(anyMsg as KernelResponse);
    } else if (anyMsg.type === "event") {
      this.onEvent(anyMsg as KernelEvent);
    }
  }

  /** 发一个请求，返回 Promise（收到响应时 resolve；超时/内核退出时 reject） */
  request(method: string, params: Record<string, unknown> = {}, timeoutMs = 120000): Promise<KernelResponse> {
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error(`请求超时：${method}（${timeoutMs}ms）`));
      }, timeoutMs);
      if (typeof (timer as any).unref === "function") (timer as any).unref();
      this.pending.set(id, {
        resolve: (r) => { clearTimeout(timer); resolve(r); },
        reject: (e) => { clearTimeout(timer); reject(e); },
      });
      try {
        this.child.stdin!.write(JSON.stringify({ id, method, params }) + "\n");
      } catch (e) {
        clearTimeout(timer);
        this.pending.delete(id);
        reject(e as Error);
      }
    });
  }

  /** 关闭内核 */
  async shutdown(): Promise<void> {
    try {
      this.child.stdin!.write(JSON.stringify({ id: this.nextId++, method: "shutdown" }) + "\n");
    } catch {
      // 已死，忽略
    }
    await new Promise((r) => setTimeout(r, 300));
    try {
      this.child.kill();
    } catch {
      // 忽略
    }
  }
}
