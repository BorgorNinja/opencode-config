import fs from "node:fs"
import os from "node:os"
import path from "node:path"
// Portable: prefer Termux python if present, else python3 on PATH (PC/Linux/macOS/Windows).
const PYTHON = fs.existsSync("/data/data/com.termux/files/usr/bin/python3")
  ? "/data/data/com.termux/files/usr/bin/python3"
  : "python3"
const MEMORY_PY = path.join(os.homedir(), ".config/opencode/memory/memory.py")
const seen = new Set()

function extractQuery(parts) {
  try {
    if (!Array.isArray(parts)) return ""
    return parts
      .filter((p) => p && p.type === "text" && !p.synthetic && typeof p.text === "string")
      .map((p) => p.text)
      .join("")
      .trim()
  } catch {
    return ""
  }
}

function outputToString(res) {
  try {
    if (res == null) return ""
    if (typeof res === "string") return res
    if (typeof res.text === "string") return res.text
    if (res.stdout != null) {
      if (typeof res.stdout === "string") return res.stdout
      try {
        return new TextDecoder().decode(res.stdout)
      } catch {}
      try {
        return String(res.stdout)
      } catch {}
    }
    if (typeof res.toString === "function") return res.toString()
    return String(res)
  } catch {
    return ""
  }
}

async function runHint($, sessionID, query) {
  try {
    if (typeof $ !== "function") return ""
    let p = $`${PYTHON} ${MEMORY_PY} hint --exclude-session ${sessionID} --limit 3 -- ${query}`
    try {
      if (p && typeof p.nothrow === "function") {
        const r = p.nothrow()
        if (r != null) p = r
      }
    } catch {}
    try {
      if (p && typeof p.quiet === "function") {
        const r = p.quiet()
        if (r != null) p = r
      }
    } catch {}
    if (p && typeof p.text === "function") {
      return outputToString(await p.text())
    }
    return outputToString(await p)
  } catch {
    return ""
  }
}

export default async function ({ $ }) {
  return {
    "chat.message": async (input, output) => {
      try {
        if (typeof $ !== "function") return
        const sessionID = input && input.sessionID
        if (!sessionID) return
        if (seen.has(sessionID)) return
        const query = extractQuery(output && output.parts)
        if (!query) return
        seen.add(sessionID)
        const truncated = query.slice(0, 2000)
        let timer
        const timeoutPromise = new Promise((resolve) => {
          timer = setTimeout(() => resolve(""), 4000)
          try {
            if (timer && typeof timer.unref === "function") timer.unref()
          } catch {}
        })
        let memRaw = ""
        try {
          memRaw = await Promise.race([
            runHint($, sessionID, truncated).catch(() => ""),
            timeoutPromise,
          ])
        } catch {
          memRaw = ""
        } finally {
          try {
            clearTimeout(timer)
          } catch {}
        }
        const mem = outputToString(memRaw).trim()
        if (!mem) return
        const messageID = (input && input.messageID) ?? (output && output.message && output.message.id)
        const id = "prt_" + Date.now().toString(36) + Math.random().toString(36).slice(2, 10)
        if (!output || !Array.isArray(output.parts)) return
        output.parts.push({
          id,
          sessionID,
          messageID,
          type: "text",
          synthetic: true,
          time: { start: Date.now() },
          text:
            "\n\n[Previous related OpenCode sessions — background memory]\n" +
            mem +
            "\n[End of past-session memory; use only if relevant to the current request]",
        })
      } catch {
        return
      }
    },
  }
}
