// selector.ts —— 选择器框架（7 个选择器复用的基础设施）
//
// 基于 pi-tui 的 SelectList + overlay：
//   - SelectList 负责"列表 + 上下键 + 过滤 + 回车选择 + Esc 取消"
//   - tui.showOverlay 把它盖在主界面中央
//
// 用法：
//   const sel = new Selector(tui, theme, items, (value) => { ...选中... }, () => { ...取消... });
//   sel.open();

import {
  SelectList,
  type SelectItem,
  type SelectListTheme,
  type TUI,
} from "@earendil-works/pi-tui";
import type { Theme } from "./theme.js";

// SelectList 需要一个"选择列表主题"（5 个颜色函数）
function selectListTheme(theme: Theme): SelectListTheme {
  return {
    selectedPrefix: theme.accent,  // 选中项前缀
    selectedText: theme.bold,      // 选中项文字
    description: theme.dim,        // 描述
    scrollInfo: theme.dim,         // 滚动信息（"3/12"）
    noMatch: () => theme.dim("无匹配项"),
  };
}

export class Selector {
  private list: SelectList;
  private tui: TUI;
  private handle: any = null;      // overlay handle

  constructor(
    tui: TUI,
    theme: Theme,
    items: SelectItem[],
    onSelect: (value: string) => void,
    onCancel: () => void,
    maxVisible = 12,
    /** 可选：主列宽限制（pi-tui 默认 clamp 到 32 列，长 label 会被截断）。
     *  如 /model 的 "◀当前 [deepseek] DeepSeek-V4.1-Flash" ≈36 列，需放宽。 */
    layout?: { minPrimaryColumnWidth?: number; maxPrimaryColumnWidth?: number },
  ) {
    this.tui = tui;
    this.list = new SelectList(items, maxVisible, selectListTheme(theme), layout);
    this.list.onSelect = (item: SelectItem) => {
      this.close();
      onSelect(item.value);
    };
    this.list.onCancel = () => {
      this.close();
      onCancel();
    };
  }

  /** 打开选择器（盖在主界面中央） */
  open(): void {
    this.list.setFilter("");         // 每次打开清空过滤
    // showOverlay 返回 OverlayHandle（有 hide/focus/unfocus 等方法）
    this.handle = (this.tui as any).showOverlay(this.list, {
      width: "75%",
      maxHeight: "70%",
      anchor: "center",
      margin: 1,
    });
    this.tui.requestRender();
  }

  /** 关闭选择器，归还焦点 */
  close(): void {
    if (this.handle) {
      try {
        // OverlayHandle 的正确关闭方法：hide()（永久移除）；也有 tui.hideOverlay()
        this.handle.hide?.();
      } catch {
        // 兜底：整体收起 overlay
        try { (this.tui as any).hideOverlay?.(); } catch { /* ignore */ }
      }
      this.handle = null;
    }
    this.tui.requestRender();
  }
}
