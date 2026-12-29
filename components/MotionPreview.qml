import QtQuick
import "../Model.js" as Model

// Miniature preview of the two Hyprland animations the panel controls.
// It samples the same cubic bezier, native spring and durations that are
// written to Lua, including y values above 1 so spring overshoot shows up
// here too.
Item {
  id: root

  property bool dark: true
  property string mode: "workspace"        // "workspace" | "scratchpad"
  property string style: "slide"           // workspace: slide|fade|slidefade; scratchpad: bottom|top|fade
  property int speedMs: 500
  property int outMs: 400
  property var inCurve: [0.25, 1.0, 0.5, 1.0]
  property var outCurve: [0.25, 1.0, 0.5, 1.0]
  property bool nativeSpring: false
  property real springBounce: 15
  property color accent: "#0A84FF"
  property real progress: 0

  readonly property bool workspaceMode: mode === "workspace"
  readonly property real wsShift: {
    if (!workspaceMode) return 0
    if (style === "slide") return width * progress
    if (style === "slidefade") return width * 0.35 * progress
    return 0
  }
  readonly property real clampedProgress: Math.max(0, Math.min(1, progress))

  // Custom bezier playback state. Animating through timers instead of a
  // NumberAnimation lets the preview use Hyprland's y > 1 control points,
  // which QML's own Easing.Bezier clamps flat.
  property real animFrom: 0
  property real animTo: 1
  property int animDuration: 500
  property var animCurve: inCurve
  property double animStartMs: 0
  property bool animRunning: false
  property bool animIsIn: true

  clip: true
  implicitHeight: 104

  Rectangle {
    anchors.fill: parent
    radius: 16
    gradient: Gradient {
      GradientStop { position: 0.0; color: root.dark ? "#243757" : "#DCE9FB" }
      GradientStop { position: 1.0; color: root.dark ? "#0E1117" : "#F2F5FA" }
    }
  }

  Item {
    id: strip
    x: root.workspaceMode ? -root.wsShift : 0
    width: root.width * 2
    height: root.height
    visible: root.workspaceMode

    MiniDesktop {
      x: 0
      width: root.width
      height: root.height
      dark: root.dark
      accent: root.accent
      variant: 0
    }
    MiniDesktop {
      x: root.width
      width: root.width
      height: root.height
      dark: root.dark
      accent: root.accent
      variant: 1
      opacity: root.style === "slide" ? 1 : root.clampedProgress
    }
  }

  Rectangle {
    anchors.fill: parent
    visible: !root.workspaceMode
    radius: 16
    color: "#000000"
    opacity: root.workspaceMode ? 0 : 0.3 * root.clampedProgress
  }

  Rectangle {
    id: sheet
    visible: !root.workspaceMode
    x: root.width * 0.09
    width: root.width * 0.82
    radius: 14
    color: root.dark ? "#2C2C2E" : "#FFFFFF"
    border.width: 1
    border.color: root.dark ? Qt.rgba(1, 1, 1, 0.08) : Qt.rgba(0, 0, 0, 0.05)
    clip: true

    readonly property real maxHeight: root.height * 0.80
    readonly property real shownHeight: root.style === "fade" ? maxHeight : maxHeight * Math.max(0, root.progress)
    height: shownHeight
    y: root.style === "top" ? 0 : (root.style === "fade" ? (root.height - maxHeight) / 2 + 4 : root.height - height)
    opacity: root.style === "fade" ? root.clampedProgress : 1

    Item {
      width: sheet.width
      height: sheet.maxHeight
      y: 0

      Rectangle {
        x: (parent.width - width) / 2
        y: 8
        width: 34
        height: 5
        radius: 2.5
        color: root.dark ? Qt.rgba(1, 1, 1, 0.28) : Qt.rgba(0, 0, 0, 0.18)
      }
      Rectangle {
        x: 14; y: 24; width: 68; height: 8; radius: 4
        color: root.dark ? Qt.rgba(1, 1, 1, 0.72) : Qt.rgba(0, 0, 0, 0.76)
      }
      Rectangle {
        x: parent.width - 14 - 38; y: 24; width: 38; height: 8; radius: 4
        color: root.accent
      }
      Rectangle {
        x: 14; y: 36; width: parent.width - 28; height: 22; radius: 8
        color: root.dark ? Qt.rgba(1, 1, 1, 0.08) : Qt.rgba(0, 0, 0, 0.04)
      }
      Rectangle {
        x: 22; y: 46; width: parent.width * 0.34; height: 5; radius: 2.5
        color: root.dark ? Qt.rgba(1, 1, 1, 0.32) : Qt.rgba(0, 0, 0, 0.16)
      }
      Rectangle {
        x: 14; y: 62; width: parent.width - 28; height: 16; radius: 8
        color: root.dark ? Qt.rgba(1, 1, 1, 0.08) : Qt.rgba(0, 0, 0, 0.04)
      }
      Rectangle {
        x: 22; y: 69; width: parent.width * 0.46; height: 5; radius: 2.5
        color: root.dark ? Qt.rgba(1, 1, 1, 0.22) : Qt.rgba(0, 0, 0, 0.11)
      }
    }
  }

  Timer {
    id: tickTimer
    interval: 16
    repeat: true
    running: root.animRunning
    onTriggered: {
      var elapsed = Date.now() - root.animStartMs
      var eased = 0
      if (root.nativeSpring) {
        var springMs = root.animIsIn ? root.speedMs : root.outMs
        eased = Model.springProgressAt(springMs, root.springBounce, elapsed)
      } else {
        var x = Math.min(1, elapsed / Math.max(1, root.animDuration))
        eased = Model.bezierValue(root.animCurve, x)
      }
      root.progress = root.animFrom + (root.animTo - root.animFrom) * eased
      if (elapsed >= root.animDuration) {
        root.animRunning = false
        root.progress = root.animTo
        if (root.animIsIn) holdTimer.restart()
      }
    }
  }

  Timer {
    id: holdTimer
    interval: 620
    onTriggered: root.beginOut()
  }

  function beginIn() {
    root.animFrom = 0
    root.animTo = 1
    if (root.nativeSpring) root.animDuration = Model.springSettleMs(root.speedMs, root.springBounce)
    else root.animDuration = root.speedMs
    root.animCurve = root.inCurve
    root.animStartMs = Date.now()
    root.animIsIn = true
    root.animRunning = true
  }

  function beginOut() {
    root.animFrom = 1
    root.animTo = 0
    if (root.nativeSpring) root.animDuration = Model.springSettleMs(root.outMs, root.springBounce)
    else root.animDuration = root.outMs
    root.animCurve = root.outCurve
    root.animStartMs = Date.now()
    root.animIsIn = false
    root.animRunning = true
  }

  function play() {
    holdTimer.stop()
    root.animRunning = false
    root.progress = 0
    root.beginIn()
  }

  function stop() {
    holdTimer.stop()
    root.animRunning = false
    root.progress = 0
  }
}
