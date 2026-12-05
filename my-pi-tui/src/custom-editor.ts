// custom-editor.ts —— 定制输入框（输入框的特殊界面行为）
//
// 继承 pi-tui 的 Editor，重写 renderTopBorder：
//   在顶部边框中间嵌入状态指示（如 "── ⠸ Working ──"），并随状态变色。
//   运行中：显示旋转的 Braille 帧 + "Working"
//   空闲：显示纯边框
//
// 用法：
//   const editor = new CustomEditor(tui, theme);
//   editor.setStatus("working");   // 运行中
//   editor.setStatus("idle");      // 空闲

import { Editor, type TUI, type EditorTheme } from "@earendil-works/pi-tui";
import type { Theme } from "./theme.js";

// Braille 旋转帧（8 帧循环，80ms 一帧）
const SPINNER_FRAMES = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧"];

export type EditorStatus = "idle" | "working" | "retry";

export class CustomEditor extends Editor {
  private status: EditorStatus = "idle";
  private spinnerIdx: number = 0;
  private spinnerTimer: NodeJS.Timeout | null = null;
  private statusText: string = "";
  private startedAt: number = 0;      // 本次"运行中"从何时开始（边框显示实时秒数，消除"卡住"错觉）
  private tuiRef: TUI;                // pi-tui 的重绘只由 requestRender() 调度——invalidate 只标脏
  private _theme: Theme;

  constructor(tui: TUI, theme: Theme, editorTheme: EditorTheme) {
    super(tui, editorTheme);
    this.tuiRef = tui;
    this._theme = theme;
  }

  /** 设置状态：idle（纯边框）/ working（转圈+计时）/ retry（转圈+文字） */
  setStatus(status: EditorStatus, text = ""): void {
    // 从空闲进入运行 → 重置计时；运行中的状态更新（如工具切换）不重置
    if (status !== "idle" && this.status === "idle") {
      this.startedAt = Date.now();
    }
    this.status = status;
    this.statusText = text;
    if (status === "idle") {
      this._stopSpinner();
      this.startedAt = 0;
    } else {
      this._startSpinner();
    }
    this.invalidate();
  }

  /** 切换主题（重新着色） */
  setTheme(theme: Theme): void {
    this._theme = theme;
    this.invalidate();
  }

  private _startSpinner(): void {
    if (this.spinnerTimer) return;
    this.spinnerTimer = setInterval(() => {
      this.spinnerIdx = (this.spinnerIdx + 1) % SPINNER_FRAMES.length;
      this.invalidate();
      // ⭐ 关键：invalidate() 只把组件标脏，pi-tui 不会因此重绘——
      // 必须显式 requestRender()（80ms 一帧，带节流不会刷爆）。
      // 之前漏了这行，转圈字符和秒数从第一帧起就没动过。
      this.tuiRef.requestRender();
    }, 80);
    // 关键：unref 让定时器不阻止进程退出
    if (typeof this.spinnerTimer.unref === "function") this.spinnerTimer.unref();
  }

  private _stopSpinner(): void {
    if (this.spinnerTimer) {
      clearInterval(this.spinnerTimer);
      this.spinnerTimer = null;
    }
  }

  /**
   * 重写顶部边框：在中间嵌入状态。
   * 默认是 borderColor("─".repeat(width))，我们改成 "── <状态> ──..."
   */
  protected renderTopBorder(width: number, hiddenLineCount: number): string {
    if (this.status === "idle" || width < 20) {
      // 空闲：纯边框（有隐藏行时带 ↑ 滚动标记），用主题 dim 色
      if (hiddenLineCount > 0) {
        const mark = `↑${hiddenLineCount}`;
        const rest = Math.max(0, width - [...mark].length - 2);
        return this._theme.dim(mark + " " + "─".repeat(rest));
      }
      return this._theme.dim("─".repeat(width));
    }

    const frame = SPINNER_FRAMES[this.spinnerIdx];
    // 实时秒数：80ms 动画帧带着秒数一起跳，界面"活着"
    const elapsed = this.startedAt
      ? Math.max(1, Math.round((Date.now() - this.startedAt) / 1000))
      : 0;
    // working 时若带活动文字（如工具名）则一并显示；retry 显示重试信息
    const activity = this.status === "retry"
      ? `${this.statusText || "重试中"} `
      : (this.statusText ? `· ${this.statusText} ` : "");
    const label = ` ${frame} ${this.status === "retry" ? "" : "Working "}${activity}· ${elapsed}s `;
    const labelWidth = [...label].length;      // 中文/符号按字符计
    const remaining = width - labelWidth;
    if (remaining < 4) return super.renderTopBorder(width, hiddenLineCount);

    const left = Math.floor(remaining / 2);
    const right = remaining - left;
    // 用主题色着色（working=accent，retry=yellow）
    const color = this.status === "retry" ? this._theme.yellow : this._theme.accent;
    return color("─".repeat(left) + label + "─".repeat(right));
  }

  /** 销毁时清理定时器 */
  dispose(): void {
    this._stopSpinner();
  }
}
