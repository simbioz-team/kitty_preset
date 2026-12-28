import { writeSync } from "node:fs"
import { Plugin } from "@opencode/plugin/tui"

export default Plugin.define({
  id: "kitty.workstation-status",
  setup({ data, location, ui }) {
    if (!process.env.KITTY_WINDOW_ID || !process.stdout.isTTY) return

    let previous
    function publish(states) {
      if (states === previous) return
      // OSC 1337 stores the session states on the pane that owns this TUI.
      const value = states && "=" + Buffer.from(`${process.pid}:${states}`).toString("base64")
      writeSync(1, `\x1b]1337;SetUserVar=opencode_status${value}\x1b\\`)
      previous = states
    }

    function refresh() {
      const session = data.session
      const tabs = new Map(ui.tabs.list().map((tab) => [tab.sessionID, tab]))
      const route = ui.router.current()
      if (route.type === "session" && !tabs.has(route.sessionID)) {
        const id = session.root(route.sessionID) ?? route.sessionID
        if (!tabs.has(id)) tabs.set(id, {})
      }

      const states = []
      for (const [id, tab] of tabs) {
        const ids = [id, ...session.family(id)]
        const attention = tab.attention || ids.some((member) =>
          session.permission.list(member)?.length ||
          session.form.list(member, session.get(member)?.location ?? location)?.length)
        const running = tab.busy || ids.some((member) => session.status(member) === "running")
        states.push(attention ? "attention" : running ? "running" : "idle")
      }
      publish(states.length ? states.join(",") : "idle")
    }

    refresh()
    const timer = setInterval(refresh, 400)
    const clear = () => publish("")
    process.once("exit", clear)
    return () => {
      clearInterval(timer)
      process.removeListener("exit", clear)
      clear()
    }
  },
})
