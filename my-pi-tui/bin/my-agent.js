#!/usr/bin/env node

/**
 * TUI 的入口脚本
 * node bin/my-agent.js 启动 TUI（跑编译后的 dist/app.js）。
 */
import { run } from "../dist/app.js";

run();
