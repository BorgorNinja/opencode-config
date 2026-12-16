// sleepytoken for OpenCode: exposes a `sleepytoken` tool backed by the
// standalone night runner at ~/.config/opencode/sleepytoken/night.mjs.
// The runner mines ideas from opencode.db and drives headless
// `opencode run` agents overnight (pick -> grill -> build), mirroring
// erkamyaman/sleepytoken (whose glibc prebuilt cannot run on Android).
// If @opencode-ai/plugin cannot be resolved on this install, the plugin
// registers nothing and the /sleepytoken-* slash commands still work.
import { spawn, spawnSync } from "node:child_process"
import fs from "node:fs"
import path from "node:path"
import os from "node:os"

const HOME = os.homedir()
const RUNNER = path.join(HOME, ".config/opencode/sleepytoken/night.mjs")
const NODE = fs.existsSync("/data/data/com.termux/files/usr/bin/node")
  ? "/data/data/com.termux/files/usr/bin/node"
  : "node"
const LOG = path.join(HOME, ".sleepytoken/run.log")
const ENV = {
  ...process.env,
  HOME,
  PATH: fs.existsSync("/data/data/com.termux/files/usr/bin") ? `/data/data/com.termux/files/usr/bin:${process.env.PATH || ""}` : (process.env.PATH || ""),
}

function runSync(args: string[]): string {
  try {
    const r = spawnSync(NODE, [RUNNER, ...args], { encoding: "utf8", timeout: 120000, maxBuffer: 4 * 1024 * 1024, env: ENV })
    const out = `${r.stdout || ""}${r.stderr || ""}`.trim()
    return out ? out.slice(0, 12000) : `(exit ${r.status}) no output`
  } catch (e) {
    return `sleepytoken runner failed: ${e}`
  }
}

function startNight(args: string[]): string {
  try {
    fs.mkdirSync(path.dirname(LOG), { recursive: true })
    const fd = fs.openSync(LOG, "a")
    const p = spawn(NODE, [RUNNER, "run", ...args], { detached: true, stdio: ["ignore", fd, fd], env: ENV })
    p.unref()
    try { fs.closeSync(fd) } catch {}
    return `☾ sleepytoken night started (pid ${p.pid}). Progress: ${LOG} · morning report in ~/sleepytoken/<date>/REPORT.md (check with action "report"). It keeps running after this session; stop it by killing pid ${p.pid}.`
  } catch (e) {
    return `failed to start night: ${e}`
  }
}

export default async () => {
  let tool: any
  try {
    const mod: any = await import("@opencode-ai/plugin")
    tool = mod.tool
  } catch {
    return {}
  }
  if (!tool || !tool.schema) return {}
  const s = tool.schema
  try {
    return {
      tool: {
        sleepytoken: tool({
          description:
            "sleepytoken overnight runner (OpenCode edition). Actions: status (agents/db/queue), ideas (mine ranked ideas from opencode sessions, todos, notes), pin (queue an idea for tonight), run (start tonight's autonomous pick/grill/build night headlessly; detached unless dryRun), report (latest morning report).",
          args: {
            action: s.enum(["status", "ideas", "pin", "run", "report"]).describe("What to do"),
            text: s.string().optional().describe("For pin: the idea text. For run: optional explicit prompt/idea for tonight."),
            until: s.string().optional().describe("For run: wake time HH:MM, e.g. 07:30"),
            forHours: s.string().optional().describe("For run: duration like 6h or 1h30m (ignored if until set)"),
            maxTasks: s.number().optional().describe("For run: max tasks tonight (default 3)"),
            dryRun: s.boolean().optional().describe("For run: plan only, no model calls"),
            model: s.string().optional().describe("For run: opencode model provider/model override"),
          },
          async execute(args: any) {
            switch (args.action) {
              case "status":
                return runSync(["status"])
              case "ideas":
                return runSync(["ideas", "--limit", "30"])
              case "pin":
                return args.text ? runSync(["pin", args.text]) : "pin needs `text`."
              case "report":
                return runSync(["report"])
              case "run": {
                const a: string[] = []
                if (args.until) a.push("--until", args.until)
                else if (args.forHours) a.push("--for", args.forHours)
                if (args.maxTasks) a.push("--max-tasks", String(args.maxTasks))
                if (args.model) a.push("--model", args.model)
                if (args.dryRun) return runSync(["run", "--dry-run", ...(args.text ? [args.text] : []), ...a])
                return startNight([...(args.text ? [args.text] : []), ...a])
              }
              default:
                return `unknown action: ${args.action}`
            }
          },
        }),
      },
    }
  } catch {
    return {}
  }
}
