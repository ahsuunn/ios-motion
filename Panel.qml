import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Model.js" as Model
import "components" as Components

// iOS-style settings sheet for Hyprland's workspace switch and scratchpad
// animations. Presets mirror the macOS Undercover curves; Tahoe is the
// default. Changes apply immediately through `hyprctl eval` and persist in
// Omarchy's Hyprland toggle directory.
Panel {
  id: root
  moduleName: "ahsuunn.ios-motion"
  ipcTarget: "ahsuunn.ios-motion"
  manageIpc: false

  property var anchorItem: null
  property var hostWidget: null
  readonly property var barIdentity: hostWidget || root

  // ---- palette -------------------------------------------------------------
  readonly property bool dark: {
    var c = Commons.Color.background
    return (0.2126 * c.r + 0.7152 * c.g + 0.0722 * c.b) < 0.5
  }
  readonly property color sheetBg: dark ? "#000000" : "#F2F2F7"
  readonly property color cardBg: dark ? "#1C1C1E" : "#FFFFFF"
  readonly property color textColor: dark ? "#FFFFFF" : "#000000"
  readonly property color subColor: dark ? "#98989F" : "#6C6C70"
  readonly property color sepColor: dark ? "#38383A" : "#E5E5EA"
  readonly property color accent: dark ? "#0A84FF" : "#007AFF"
  readonly property color green: dark ? "#30D158" : "#34C759"
  readonly property color fillColor: dark
    ? Qt.rgba(120 / 255, 120 / 255, 128 / 255, 0.32)
    : Qt.rgba(120 / 255, 120 / 255, 128 / 255, 0.12)
  readonly property color trackColor: dark
    ? Qt.rgba(120 / 255, 120 / 255, 128 / 255, 0.24)
    : Qt.rgba(120 / 255, 120 / 255, 128 / 255, 0.10)
  readonly property color segmentThumb: dark ? "#636366" : "#FFFFFF"
  readonly property string fontFamily: "Inter"
  readonly property string scriptPath: decodeURIComponent(
    String(Qt.resolvedUrl("scripts/motion.py")).replace(/^file:\/\//, "")
  )

  // ---- state ---------------------------------------------------------------
  property string presetId: "tahoe"
  property string basePreset: "tahoe"
  property bool wraparound: false
  property var ws: Model.stateForPreset("tahoe").workspace
  property var sp: Model.stateForPreset("tahoe").scratchpad
  property string previewMode: "workspace"
  property bool booted: false
  property bool statusOk: true
  property string statusKey: "statusApplied"
  property bool saveQueued: false

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  readonly property var presetOptionsList: [
    { label: strings.t("presetTahoe"), value: "tahoe" },
    { label: strings.t("presetIos"), value: "ios" },
    { label: strings.t("presetSnappy"), value: "snappy" }
  ]
  readonly property var workspaceStyleList: [
    { label: strings.t("styleSlide"), value: "slide" },
    { label: strings.t("styleFade"), value: "fade" },
    { label: strings.t("styleSlideFade"), value: "slidefade" }
  ]
  readonly property var scratchpadStyleList: [
    { label: strings.t("styleBottom"), value: "bottom" },
    { label: strings.t("styleTop"), value: "top" },
    { label: strings.t("styleFade"), value: "fade" }
  ]
  readonly property string presetHintText: {
    if (root.presetId === "custom") {
      return strings.t("presetCustomHint").arg(strings.t(Model.PRESETS[root.basePreset].label))
    }
    return strings.t(Model.PRESETS[Model.validPreset(root.presetId)].hint)
  }
  readonly property string previewStyle: root.previewMode === "workspace" ? root.ws.style : root.sp.style
  readonly property int previewSpeed: root.previewMode === "workspace" ? root.ws.speedMs : root.sp.speedMs
  readonly property int previewOutSpeed: root.previewMode === "workspace"
    ? root.previewSpeed
    : Model.outSpeedMs(root.previewSpeed)
  readonly property var previewInCurve: root.previewMode === "workspace" ? root.ws.inCurve : root.sp.inCurve
  readonly property var previewOutCurve: root.previewMode === "workspace" ? root.ws.inCurve : root.sp.outCurve
  readonly property bool previewNativeSpring: root.previewMode === "workspace" && root.ws.spring === true
  readonly property real previewSpringBounce: root.ws.springBounce

  // ---- helpers -------------------------------------------------------------
  function copy(obj) {
    var out = {}
    for (var key in obj) out[key] = obj[key]
    return out
  }

  function formatDuration(ms) {
    return Commons.I18n.formatNumber(ms / 1000, 2) + " s"
  }

  function markCustom() {
    if (root.presetId !== "custom") root.presetId = "custom"
  }

  function setPreset(id, fullReset) {
    var state = Model.stateForPreset(id)
    root.presetId = id
    root.basePreset = id
    if (fullReset === true) root.wraparound = false
    root.ws = state.workspace
    root.sp = state.scratchpad
    root.requestApply(0)
    root.previewMode = "workspace"
    root.replayPreview()
  }

  function setPreviewMode(mode) {
    if (root.previewMode === mode) {
      root.replayPreview()
      return
    }
    root.previewMode = mode
    root.replayPreview()
  }

  function setSpeed(kind, value, live) {
    if (kind === "workspace") {
      if (root.ws.speedMs === value) return
      var nextWs = root.copy(root.ws)
      nextWs.speedMs = value
      root.ws = nextWs
    } else {
      if (root.sp.speedMs === value) return
      var nextSp = root.copy(root.sp)
      nextSp.speedMs = value
      root.sp = nextSp
    }
    root.markCustom()
    if (live) {
      previewDebounce.restart()
      root.requestApply(110)
    } else {
      root.requestApply(0)
      root.replayPreview()
    }
  }

  function setStyle(kind, value) {
    if (kind === "workspace") {
      if (root.ws.style === value) return
      var nextWs = root.copy(root.ws)
      nextWs.style = value
      root.ws = nextWs
      root.previewMode = "workspace"
    } else {
      if (root.sp.style === value) return
      var nextSp = root.copy(root.sp)
      nextSp.style = value
      root.sp = nextSp
      root.previewMode = "scratchpad"
    }
    root.markCustom()
    root.requestApply(0)
    root.replayPreview()
  }

  function setSpring(value) {
    if (root.sp.spring === value) return
    var nextSp = root.copy(root.sp)
    nextSp.spring = value
    var curves = Model.curvesFor(root.basePreset, "scratchpad", value)
    nextSp.inCurve = curves.inCurve
    nextSp.outCurve = curves.outCurve
    root.sp = nextSp
    root.previewMode = "scratchpad"
    root.markCustom()
    root.requestApply(0)
    root.replayPreview()
  }

  function setWorkspaceSpring(value) {
    if (root.ws.spring === value) return
    var nextWs = root.copy(root.ws)
    nextWs.spring = value
    root.ws = nextWs
    root.previewMode = "workspace"
    root.markCustom()
    root.requestApply(0)
    root.replayPreview()
  }

  function setBounce(value, live) {
    var next = Math.max(0, Math.min(40, Math.round(value)))
    if (root.ws.springBounce === next) return
    var nextWs = root.copy(root.ws)
    nextWs.springBounce = next
    root.ws = nextWs
    root.markCustom()
    if (live) {
      previewDebounce.restart()
      root.requestApply(110)
    } else {
      root.requestApply(0)
      root.replayPreview()
    }
  }

  function setWraparound(value) {
    if (root.wraparound === value) return
    root.wraparound = value
    root.requestApply(0)
  }

  function nudgeSpeed(delta) {
    var kind = root.previewMode
    var current = kind === "workspace" ? root.ws.speedMs : root.sp.speedMs
    var next = Math.max(120, Math.min(1200, current + delta))
    if (next !== current) root.setSpeed(kind, next, false)
  }

  function cycleStyle() {
    if (root.previewMode === "workspace") {
      var wsIndex = Model.WORKSPACE_STYLES.indexOf(root.ws.style)
      root.setStyle("workspace", Model.WORKSPACE_STYLES[(wsIndex + 1) % Model.WORKSPACE_STYLES.length])
    } else {
      var spIndex = Model.SCRATCHPAD_STYLES.indexOf(root.sp.style)
      root.setStyle("scratchpad", Model.SCRATCHPAD_STYLES[(spIndex + 1) % Model.SCRATCHPAD_STYLES.length])
    }
  }

  function snapshot() {
    return {
      version: 1,
      preset: root.presetId,
      basePreset: root.basePreset,
      wraparound: root.wraparound,
      workspace: {
        speedMs: root.ws.speedMs,
        style: root.ws.style,
        spring: root.ws.spring,
        springBounce: root.ws.springBounce,
        inCurve: root.ws.inCurve,
        outCurve: root.ws.outCurve
      },
      scratchpad: {
        speedMs: root.sp.speedMs,
        style: root.sp.style,
        spring: root.sp.spring,
        inCurve: root.sp.inCurve,
        outCurve: root.sp.outCurve
      }
    }
  }

  function applyLoadedState(raw) {
    var state = Model.normalizeState(raw)
    root.presetId = state.preset
    root.basePreset = state.basePreset
    root.wraparound = state.wraparound === true
    root.ws = state.workspace
    root.sp = state.scratchpad
  }

  function handleResult(text) {
    var result = null
    try {
      result = JSON.parse(String(text || "").trim())
    } catch (error) {
      result = null
    }
    if (!result) {
      root.statusOk = false
      root.statusKey = "statusFailed"
      return
    }
    if (result.ok === true) {
      root.statusOk = true
      root.statusKey = result.applied ? "statusApplied" : "statusSaved"
    } else {
      root.statusOk = false
      root.statusKey = "statusFailed"
    }
  }

  function finishBoot(text) {
    var result = null
    try {
      result = JSON.parse(String(text || "").trim())
    } catch (error) {
      result = null
    }
    if (result && result.state && typeof result.state === "object") {
      root.applyLoadedState(result.state)
      root.booted = true
    }
    root.handleResult(text)
  }

  function boot() {
    if (bootProc.running) return
    bootProc.payload = JSON.stringify(root.snapshot())
    bootProc.stdinEnabled = true
    bootProc.running = true
  }

  function requestApply(delay) {
    applyTimer.stop()
    applyTimer.interval = delay === undefined ? 90 : delay
    applyTimer.restart()
  }

  function applyNow() {
    if (saveProc.running) {
      root.saveQueued = true
      return
    }
    saveProc.payload = JSON.stringify(root.snapshot())
    saveProc.stdinEnabled = true
    saveProc.running = true
  }

  function replayPreview() {
    previewItem.play()
  }

  Component.onCompleted: root.boot()

  onOpenedChanged: {
    if (opened) {
      if (scroll) scroll.contentY = 0
      openPreviewTimer.restart()
    } else {
      openPreviewTimer.stop()
      previewItem.stop()
    }
  }

  Timer {
    id: applyTimer
    interval: 90
    onTriggered: root.applyNow()
  }

  // The helper is a small local script, but a blocked or corrupted settings
  // path must not leave the panel stuck with a running Process forever.
  Timer {
    id: bootDeadline
    interval: 5000
    repeat: false
    onTriggered: {
      if (!bootProc.running) return
      bootProc.running = false
      root.statusOk = false
      root.statusKey = "statusFailed"
    }
  }

  Timer {
    id: saveDeadline
    interval: 5000
    repeat: false
    onTriggered: {
      if (!saveProc.running) return
      var queued = root.saveQueued
      root.saveQueued = false
      saveProc.running = false
      root.statusOk = false
      root.statusKey = "statusFailed"
      if (queued) Qt.callLater(root.applyNow)
    }
  }

  Timer {
    id: previewDebounce
    interval: 170
    onTriggered: root.replayPreview()
  }

  Timer {
    id: openPreviewTimer
    interval: 340
    onTriggered: if (root.opened) root.replayPreview()
  }

  Process {
    id: bootProc
    property string payload: ""
    command: ["python3", "-S", root.scriptPath, "boot"]
    stdinEnabled: false
    stdout: StdioCollector {
      onStreamFinished: root.finishBoot(text)
    }
    stderr: StdioCollector { id: bootErr }
    onStarted: {
      write(payload)
      payload = ""
      stdinEnabled = false
      bootDeadline.restart()
    }
    onExited: function(exitCode) {
      bootDeadline.stop()
      if (exitCode !== 0) {
        root.statusOk = false
        root.statusKey = "statusFailed"
      }
    }
  }

  Process {
    id: saveProc
    property string payload: ""
    command: ["python3", "-S", root.scriptPath, "save"]
    stdinEnabled: false
    stdout: StdioCollector {
      onStreamFinished: root.handleResult(text)
    }
    stderr: StdioCollector { id: saveErr }
    onStarted: {
      write(payload)
      payload = ""
      stdinEnabled = false
      saveDeadline.restart()
    }
    onExited: function(exitCode) {
      saveDeadline.stop()
      if (exitCode !== 0) {
        root.statusOk = false
        root.statusKey = "statusFailed"
      }
      if (root.saveQueued) {
        root.saveQueued = false
        Qt.callLater(root.applyNow)
      }
    }
  }

  // ---- panel ---------------------------------------------------------------
  KeyboardPanel {
    id: panel
    anchorItem: root.anchorItem
    owner: root.barIdentity
    bar: root.bar
    open: root.opened
    centerOnBar: false
    padding: 0
    borderSpec: Border.none()
    focusTarget: keyCatcher
    contentWidth: panel.fittedContentWidth(440)
    contentHeight: panel.fittedContentHeight(keyCatcher.implicitHeight)
    onOpenChanged: if (open) keyCatcher.forceActiveFocus()

    PanelKeyCatcher {
      id: keyCatcher
      anchors.fill: parent
      readonly property real viewportHeight: Math.min(column.implicitHeight, 780)
      implicitHeight: viewportHeight + 40
      onCloseRequested: root.close()
      onTextKey: function(text, modifiers) {
        if (text === "r" || text === "R") root.setPreset("tahoe", true)
        else if (text === "1") root.setPreset("tahoe")
        else if (text === "2") root.setPreset("ios")
        else if (text === "3") root.setPreset("snappy")
        else if (text === "w" || text === "W") root.setPreviewMode("workspace")
        else if (text === "s" || text === "S") root.setPreviewMode("scratchpad")
        else if (text === "p" || text === "P") root.replayPreview()
        else if (text === "t" || text === "T") root.cycleStyle()
        else if (text === "b" || text === "B") {
          if (root.previewMode === "workspace") root.setWorkspaceSpring(!root.ws.spring)
          else root.setSpring(!root.sp.spring)
        }
        else if (text === "[" || text === "-") root.nudgeSpeed(-50)
        else if (text === "]" || text === "=") root.nudgeSpeed(50)
      }

      // iOS sheet surface. The KeyboardPanel border is disabled so this
      // rectangle owns the whole card.
      Rectangle {
        anchors.fill: parent
        radius: 24
        color: root.sheetBg
      }

      Rectangle {
        anchors.fill: parent
        radius: 24
        color: "transparent"
        border.width: 1
        border.color: root.dark ? Qt.rgba(1, 1, 1, 0.07) : Qt.rgba(0, 0, 0, 0.06)
      }

      Flickable {
        id: scroll
        x: 18
        y: 16
        width: parent.width - 36
        height: keyCatcher.viewportHeight
        contentWidth: width
        contentHeight: column.implicitHeight
        clip: true
        interactive: contentHeight > height
        flickableDirection: Flickable.VerticalFlick
        boundsBehavior: Flickable.StopAtBounds

      Column {
        id: column
        width: scroll.width
        spacing: 8

        // ---- header --------------------------------------------------------
        Item {
          width: parent.width
          height: 46

          Column {
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
            spacing: 1

            Text {
              textFormat: Text.PlainText
              text: strings.t("title")
              color: root.textColor
              font.family: root.fontFamily
              font.pixelSize: 28
              font.weight: Font.Bold
              font.letterSpacing: -0.5
            }
            Text {
              textFormat: Text.PlainText
              text: strings.t("subtitle")
              color: root.subColor
              font.family: root.fontFamily
              font.pixelSize: 12
            }
          }

          Rectangle {
            id: resetButton
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            width: resetLabel.implicitWidth + 28
            height: 32
            radius: 16
            color: resetArea.pressed ? root.fillColor : root.cardBg
            border.width: 1
            border.color: root.sepColor

            Text {
              id: resetLabel
              anchors.centerIn: parent
              textFormat: Text.PlainText
              text: strings.t("reset")
              color: root.accent
              font.family: root.fontFamily
              font.pixelSize: 13
              font.weight: Font.DemiBold
            }

            MouseArea {
              id: resetArea
              anchors.fill: parent
              cursorShape: Qt.PointingHandCursor
              onClicked: root.setPreset("tahoe", true)
            }
          }
        }

        // ---- live preview --------------------------------------------------
        Rectangle {
          width: parent.width
          height: 168
          radius: 20
          color: root.cardBg

          Item {
            x: 14
            y: 10
            width: parent.width - 28
            height: 30

            Text {
              anchors.left: parent.left
              anchors.verticalCenter: parent.verticalCenter
              textFormat: Text.PlainText
              text: strings.t("preview")
              color: root.subColor
              font.family: root.fontFamily
              font.pixelSize: 13
              font.weight: Font.DemiBold
            }

            Row {
              anchors.right: parent.right
              anchors.verticalCenter: parent.verticalCenter
              spacing: 8

              Components.IosSegmented {
                width: 176
                height: 28
                options: [
                  { label: strings.t("previewWorkspace"), value: "workspace" },
                  { label: strings.t("previewScratchpad"), value: "scratchpad" }
                ]
                value: root.previewMode
                trackColor: root.trackColor
                thumbColor: root.segmentThumb
                textColor: root.textColor
                mutedTextColor: root.subColor
                fontSize: 12
                onSelected: function(value) { root.setPreviewMode(value) }
              }

              Rectangle {
                width: 30
                height: 30
                radius: 15
                color: root.fillColor
                scale: playArea.pressed ? 0.92 : 1.0

                Behavior on scale {
                  NumberAnimation { duration: 110; easing.type: Easing.OutCubic }
                }

                Text {
                  anchors.centerIn: parent
                  text: "󰐊"
                  textFormat: Text.PlainText
                  color: root.textColor
                  font.family: "JetBrainsMono Nerd Font"
                  font.pixelSize: 15
                }

                MouseArea {
                  id: playArea
                  anchors.fill: parent
                  cursorShape: Qt.PointingHandCursor
                  onClicked: root.replayPreview()
                }
              }
            }
          }

          Components.MotionPreview {
            id: previewItem
            x: 14
            y: 42
            width: parent.width - 28
            height: 104
            dark: root.dark
            mode: root.previewMode
            style: root.previewStyle
            speedMs: root.previewSpeed
            outMs: root.previewOutSpeed
            inCurve: root.previewInCurve
            outCurve: root.previewOutCurve
            nativeSpring: root.previewNativeSpring
            springBounce: root.previewSpringBounce
            accent: root.accent
          }
        }

        // ---- presets -------------------------------------------------------
        Column {
          width: parent.width
          spacing: 6

          Item {
            width: parent.width
            height: 12

            Text {
              anchors.left: parent.left
              anchors.leftMargin: 14
              anchors.bottom: parent.bottom
              textFormat: Text.PlainText
              text: strings.t("preset")
              color: root.subColor
              font.family: root.fontFamily
              font.pixelSize: 11
              font.weight: Font.DemiBold
              font.letterSpacing: 0.5
            }

            Text {
              anchors.right: parent.right
              anchors.rightMargin: 14
              anchors.bottom: parent.bottom
              visible: root.presetId === "custom"
              textFormat: Text.PlainText
              text: strings.t("presetCustom")
              color: root.accent
              font.family: root.fontFamily
              font.pixelSize: 11
              font.weight: Font.DemiBold
            }
          }

          Rectangle {
            width: parent.width
            height: 78
            radius: 18
            color: root.cardBg

            Components.IosSegmented {
              x: 12
              y: 7
              width: parent.width - 24
              height: 32
              options: root.presetOptionsList
              value: root.presetId === "custom" ? "" : root.presetId
              trackColor: root.trackColor
              thumbColor: root.segmentThumb
              textColor: root.textColor
              mutedTextColor: root.subColor
              onSelected: function(value) { root.setPreset(value) }
            }

            Text {
              x: 16
              y: 43
              width: parent.width - 32
              elide: Text.ElideRight
              textFormat: Text.PlainText
              text: root.presetHintText
              color: root.subColor
              font.family: root.fontFamily
              font.pixelSize: 12
            }
          }
        }

        // ---- workspace switch ----------------------------------------------
        Column {
          width: parent.width
          spacing: 6

          Item {
            width: parent.width
            height: 12
            Text {
              anchors.left: parent.left
              anchors.leftMargin: 14
              anchors.bottom: parent.bottom
              textFormat: Text.PlainText
              text: strings.t("workspaceHeader")
              color: root.subColor
              font.family: root.fontFamily
              font.pixelSize: 11
              font.weight: Font.DemiBold
              font.letterSpacing: 0.5
            }
          }

          Rectangle {
            width: parent.width
            height: workspaceColumn.implicitHeight
            radius: 18
            color: root.cardBg

            Column {
              id: workspaceColumn
              width: parent.width

              Item {
                width: parent.width
                height: 36
                Text {
                  anchors.left: parent.left
                  anchors.leftMargin: 16
                  anchors.verticalCenter: parent.verticalCenter
                  textFormat: Text.PlainText
                  text: strings.t("speed")
                  color: root.textColor
                  font.family: root.fontFamily
                  font.pixelSize: 15
                }
                Text {
                  anchors.right: parent.right
                  anchors.rightMargin: 16
                  anchors.verticalCenter: parent.verticalCenter
                  textFormat: Text.PlainText
                  text: root.formatDuration(root.ws.speedMs)
                  color: root.subColor
                  font.family: root.fontFamily
                  font.pixelSize: 15
                }
              }

              Components.IosSlider {
                x: 10
                width: parent.width - 20
                height: 28
                minimum: 120
                maximum: 1200
                step: 10
                value: root.ws.speedMs
                accent: root.accent
                trackColor: root.trackColor
                knobColor: "#FFFFFF"
                onMoved: function(value) { root.setSpeed("workspace", value, true) }
                onReleased: function(value) { root.setSpeed("workspace", value, false) }
              }

              Item { width: parent.width; height: 2 }

              Rectangle {
                x: 16
                width: parent.width - 32
                height: 1
                color: root.sepColor
              }

              Item {
                width: parent.width
                height: 44
                Text {
                  anchors.left: parent.left
                  anchors.leftMargin: 16
                  anchors.verticalCenter: parent.verticalCenter
                  textFormat: Text.PlainText
                  text: strings.t("style")
                  color: root.textColor
                  font.family: root.fontFamily
                  font.pixelSize: 15
                }
                Components.IosSegmented {
                  anchors.right: parent.right
                  anchors.rightMargin: 12
                  anchors.verticalCenter: parent.verticalCenter
                  width: 264
                  height: 32
                  options: root.workspaceStyleList
                  value: root.ws.style
                  trackColor: root.trackColor
                  thumbColor: root.segmentThumb
                  textColor: root.textColor
                  mutedTextColor: root.subColor
                  fontSize: 12
                  onSelected: function(value) { root.setStyle("workspace", value) }
                }
              }

              Rectangle {
                x: 16
                width: parent.width - 32
                height: 1
                color: root.sepColor
              }

              Item {
                width: parent.width
                height: 46

                Column {
                  anchors.left: parent.left
                  anchors.leftMargin: 16
                  anchors.verticalCenter: parent.verticalCenter
                  spacing: 2

                  Text {
                    textFormat: Text.PlainText
                    text: strings.t("workspaceSpring")
                    color: root.textColor
                    font.family: root.fontFamily
                    font.pixelSize: 15
                  }
                  Text {
                    textFormat: Text.PlainText
                    text: strings.t("workspaceSpringHint")
                    color: root.subColor
                    font.family: root.fontFamily
                    font.pixelSize: 11
                  }
                }

                Components.IosSwitch {
                  anchors.right: parent.right
                  anchors.rightMargin: 16
                  anchors.verticalCenter: parent.verticalCenter
                  checked: root.ws.spring
                  onColor: root.green
                  offColor: root.fillColor
                  onToggled: root.setWorkspaceSpring(!root.ws.spring)
                }
              }

              Item {
                visible: root.ws.spring
                width: parent.width
                height: visible ? 52 : 0

                Item {
                  width: parent.width
                  height: 24

                  Text {
                    anchors.left: parent.left
                    anchors.leftMargin: 16
                    anchors.verticalCenter: parent.verticalCenter
                    textFormat: Text.PlainText
                    text: strings.t("bounce")
                    color: root.textColor
                    font.family: root.fontFamily
                    font.pixelSize: 14
                  }
                  Text {
                    anchors.right: parent.right
                    anchors.rightMargin: 16
                    anchors.verticalCenter: parent.verticalCenter
                    textFormat: Text.PlainText
                    text: root.ws.springBounce + "%"
                    color: root.subColor
                    font.family: root.fontFamily
                    font.pixelSize: 14
                  }
                }

                Components.IosSlider {
                  x: 10
                  y: 24
                  width: parent.width - 20
                  height: 28
                  minimum: 0
                  maximum: 40
                  step: 1
                  value: root.ws.springBounce
                  accent: root.accent
                  trackColor: root.trackColor
                  knobColor: "#FFFFFF"
                  onMoved: function(value) { root.setBounce(value, true) }
                  onReleased: function(value) { root.setBounce(value, false) }
                }
              }

              Rectangle {
                x: 16
                width: parent.width - 32
                height: 1
                color: root.sepColor
              }

              Item {
                width: parent.width
                height: 46

                Column {
                  anchors.left: parent.left
                  anchors.leftMargin: 16
                  anchors.verticalCenter: parent.verticalCenter
                  spacing: 2

                  Text {
                    textFormat: Text.PlainText
                    text: strings.t("wraparound")
                    color: root.textColor
                    font.family: root.fontFamily
                    font.pixelSize: 15
                  }
                  Text {
                    textFormat: Text.PlainText
                    text: strings.t("wraparoundHint")
                    color: root.subColor
                    font.family: root.fontFamily
                    font.pixelSize: 11
                  }
                }

                Components.IosSwitch {
                  anchors.right: parent.right
                  anchors.rightMargin: 16
                  anchors.verticalCenter: parent.verticalCenter
                  checked: root.wraparound
                  onColor: root.green
                  offColor: root.fillColor
                  onToggled: root.setWraparound(!root.wraparound)
                }
              }
            }
          }
        }

        // ---- scratchpad ----------------------------------------------------
        Column {
          width: parent.width
          spacing: 6

          Item {
            width: parent.width
            height: 12
            Text {
              anchors.left: parent.left
              anchors.leftMargin: 14
              anchors.bottom: parent.bottom
              textFormat: Text.PlainText
              text: strings.t("scratchpadHeader")
              color: root.subColor
              font.family: root.fontFamily
              font.pixelSize: 11
              font.weight: Font.DemiBold
              font.letterSpacing: 0.5
            }
          }

          Rectangle {
            width: parent.width
            height: scratchpadColumn.implicitHeight
            radius: 18
            color: root.cardBg

            Column {
              id: scratchpadColumn
              width: parent.width

              Item {
                width: parent.width
                height: 36
                Text {
                  anchors.left: parent.left
                  anchors.leftMargin: 16
                  anchors.verticalCenter: parent.verticalCenter
                  textFormat: Text.PlainText
                  text: strings.t("speed")
                  color: root.textColor
                  font.family: root.fontFamily
                  font.pixelSize: 15
                }
                Text {
                  anchors.right: parent.right
                  anchors.rightMargin: 16
                  anchors.verticalCenter: parent.verticalCenter
                  textFormat: Text.PlainText
                  text: root.formatDuration(root.sp.speedMs)
                  color: root.subColor
                  font.family: root.fontFamily
                  font.pixelSize: 15
                }
              }

              Components.IosSlider {
                x: 10
                width: parent.width - 20
                height: 28
                minimum: 120
                maximum: 1200
                step: 10
                value: root.sp.speedMs
                accent: root.accent
                trackColor: root.trackColor
                knobColor: "#FFFFFF"
                onMoved: function(value) { root.setSpeed("scratchpad", value, true) }
                onReleased: function(value) { root.setSpeed("scratchpad", value, false) }
              }

              Item { width: parent.width; height: 2 }

              Rectangle {
                x: 16
                width: parent.width - 32
                height: 1
                color: root.sepColor
              }

              Item {
                width: parent.width
                height: 44
                Text {
                  anchors.left: parent.left
                  anchors.leftMargin: 16
                  anchors.verticalCenter: parent.verticalCenter
                  textFormat: Text.PlainText
                  text: strings.t("style")
                  color: root.textColor
                  font.family: root.fontFamily
                  font.pixelSize: 15
                }
                Components.IosSegmented {
                  anchors.right: parent.right
                  anchors.rightMargin: 12
                  anchors.verticalCenter: parent.verticalCenter
                  width: 264
                  height: 32
                  options: root.scratchpadStyleList
                  value: root.sp.style
                  trackColor: root.trackColor
                  thumbColor: root.segmentThumb
                  textColor: root.textColor
                  mutedTextColor: root.subColor
                  fontSize: 12
                  onSelected: function(value) { root.setStyle("scratchpad", value) }
                }
              }

              Rectangle {
                x: 16
                width: parent.width - 32
                height: 1
                color: root.sepColor
              }

              Item {
                width: parent.width
                height: 46

                Column {
                  anchors.left: parent.left
                  anchors.leftMargin: 16
                  anchors.verticalCenter: parent.verticalCenter
                  spacing: 2

                  Text {
                    textFormat: Text.PlainText
                    text: strings.t("spring")
                    color: root.textColor
                    font.family: root.fontFamily
                    font.pixelSize: 15
                  }
                  Text {
                    textFormat: Text.PlainText
                    text: strings.t("springHint")
                    color: root.subColor
                    font.family: root.fontFamily
                    font.pixelSize: 11
                  }
                }

                Components.IosSwitch {
                  anchors.right: parent.right
                  anchors.rightMargin: 16
                  anchors.verticalCenter: parent.verticalCenter
                  checked: root.sp.spring
                  onColor: root.green
                  offColor: root.fillColor
                  onToggled: root.setSpring(!root.sp.spring)
                }
              }
            }
          }
        }

        // ---- status --------------------------------------------------------
        Item {
          width: parent.width
          height: 16

          Row {
            anchors.left: parent.left
            anchors.leftMargin: 14
            anchors.verticalCenter: parent.verticalCenter
            spacing: 6

            Rectangle {
              anchors.verticalCenter: parent.verticalCenter
              width: 7
              height: 7
              radius: 3.5
              color: root.statusOk ? root.green : "#FF9F0A"
            }

            Text {
              textFormat: Text.PlainText
              text: strings.t(root.statusKey)
              color: root.subColor
              font.family: root.fontFamily
              font.pixelSize: 11
            }
          }
        }
      }
      }

      Rectangle {
        visible: scroll.contentHeight > scroll.height
        width: 3
        radius: 1.5
        color: root.subColor
        opacity: 0.35
        x: parent.width - 7
        height: Math.max(28, scroll.height * scroll.height / Math.max(1, scroll.contentHeight))
        y: scroll.y + (scroll.height - height) * (scroll.contentY / Math.max(1, scroll.contentHeight - scroll.height))
      }
    }
  }
}
