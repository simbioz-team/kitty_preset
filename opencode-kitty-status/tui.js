import { writeSync } from "node:fs"
import { Plugin } from "@opencode/plugin/tui"

export default Plugin.define({
  id: "kitty.workstation-status",
  setup({ data, location, ui }) {
    if (!process.env.KITTY_WINDOW_ID || !process.stdout.isTTY) return

    let previous
    function publish(state) {
      if (state === previous) return
      // OSC 1337 stores this state on the pane that owns this TUI.
      const value = state && "=" + Buffer.from(`${process.pid}:${state}`).toString("base64")
      writeSync(1, `\x1b]1337;SetUserVar=opencode_status${value}\x1b\\`)
      previous = state
    }

    function refresh() {
      const tabs = ui.tabs.list()
      const route = ui.router.current()
      const session = data.session
      const ids = route.type === "session"
        ? [route.sessionID, ...session.family(route.sessionID)]
        : []
      const attention = tabs.some((tab) => tab.attention) || ids.some((id) =>
        session.permission.list(id)?.length || session.form.list(id, location)?.length)
      const running = tabs.some((tab) => tab.busy) || ids.some((id) => session.status(id) === "running")
      publish(attention ? "attention" : running ? "running" : "idle")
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
