import QtQuick

// iOS slider: 8px track, white knob, drag-friendly hit area.
// Emits `moved` while dragging and `released` when the drag ends.
Item {
  id: root

  property real value: 500
  property real minimum: 120
  property real maximum: 1200
  property real step: 10
  property color accent: "#0A84FF"
  property color trackColor: Qt.rgba(120 / 255, 120 / 255, 128 / 255, 0.24)
  property color knobColor: "#FFFFFF"
  property bool dragging: false
  property real dragValue: value

  signal moved(real value)
  signal released(real value)

  readonly property real knobSize: 26
  readonly property real trackHeight: 6
  readonly property real shownValue: dragging ? dragValue : value
  readonly property real fraction: Math.max(0, Math.min(1, (shownValue - minimum) / Math.max(1, maximum - minimum)))
  readonly property real trackX: knobSize / 2
  readonly property real trackWidth: Math.max(1, width - knobSize)

  implicitWidth: 300
  implicitHeight: 32

  onValueChanged: if (!dragging) dragValue = value

  function setFromX(px) {
    var f = Math.max(0, Math.min(1, (px - trackX) / trackWidth))
    var raw = minimum + f * (maximum - minimum)
    var snapped = Math.round(raw / step) * step
    snapped = Math.max(minimum, Math.min(maximum, snapped))
    if (snapped !== dragValue) {
      dragValue = snapped
      root.moved(snapped)
    }
  }

  Rectangle {
    id: track
    x: root.trackX
    y: (parent.height - height) / 2
    width: root.trackWidth
    height: root.trackHeight
    radius: height / 2
    color: root.trackColor
  }

  Rectangle {
    id: fill
    x: root.trackX
    y: track.y
    width: Math.max(0, root.trackWidth * root.fraction)
    height: root.trackHeight
    radius: height / 2
    color: root.accent
  }

  Rectangle {
    id: knobShadow
    x: root.trackX + root.trackWidth * root.fraction - width / 2
    y: (parent.height - height) / 2 + 1
    width: root.knobSize
    height: root.knobSize
    radius: width / 2
    color: Qt.rgba(0, 0, 0, 0.18)
  }

  Rectangle {
    id: knob
    x: root.trackX + root.trackWidth * root.fraction - width / 2
    y: (parent.height - height) / 2
    width: root.knobSize
    height: root.knobSize
    radius: width / 2
    color: root.knobColor
    scale: root.dragging ? 1.12 : (mouse.containsMouse ? 1.04 : 1.0)

    Behavior on scale {
      NumberAnimation { duration: 160; easing.type: Easing.OutCubic }
    }
    Behavior on x {
      enabled: !root.dragging
      NumberAnimation { duration: 140; easing.type: Easing.OutCubic }
    }
  }

  MouseArea {
    id: mouse
    anchors.fill: parent
    hoverEnabled: true
    cursorShape: Qt.PointingHandCursor
    preventStealing: true

    onPressed: function(mouse) {
      root.dragging = true
      root.dragValue = root.value
      root.setFromX(mouse.x)
    }
    onPositionChanged: function(mouse) {
      if (root.dragging) root.setFromX(mouse.x)
    }
    onReleased: function(mouse) {
      if (!root.dragging) return
      root.setFromX(mouse.x)
      root.dragging = false
      root.released(root.dragValue)
    }
    onCanceled: root.dragging = false
    onWheel: function(wheel) {
      var direction = wheel.angleDelta.y > 0 ? 1 : -1
      var next = Math.max(root.minimum, Math.min(root.maximum, root.value + direction * root.step * 5))
      root.released(next)
    }
  }
}
