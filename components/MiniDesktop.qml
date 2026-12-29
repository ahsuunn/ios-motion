import QtQuick

// Abstract mini desktop used inside MotionPreview. No text: just enough
// window shapes to read a workspace switch at a glance.
Item {
  id: root

  property bool dark: true
  property color accent: "#0A84FF"
  property int variant: 0

  readonly property color windowFill: dark ? "#2C2C2E" : "#FFFFFF"
  readonly property color windowStroke: dark ? Qt.rgba(1, 1, 1, 0.07) : Qt.rgba(0, 0, 0, 0.06)
  readonly property color lineStrong: dark ? Qt.rgba(1, 1, 1, 0.60) : Qt.rgba(0, 0, 0, 0.62)
  readonly property color lineSoft: dark ? Qt.rgba(1, 1, 1, 0.20) : Qt.rgba(0, 0, 0, 0.14)
  readonly property color tileFill: variant === 0 ? accent : (dark ? "#5E5CE6" : "#5856D6")

  // Main window shadow
  Rectangle {
    x: root.width * (root.variant === 0 ? 0.07 : 0.12) + 1
    y: root.height * (root.variant === 0 ? 0.14 : 0.10) + 3
    width: root.width * (root.variant === 0 ? 0.50 : 0.60)
    height: root.height * (root.variant === 0 ? 0.62 : 0.54)
    radius: 9
    color: Qt.rgba(0, 0, 0, 0.22)
  }

  // Main window
  Rectangle {
    x: root.width * (root.variant === 0 ? 0.07 : 0.12)
    y: root.height * (root.variant === 0 ? 0.14 : 0.10)
    width: root.width * (root.variant === 0 ? 0.50 : 0.60)
    height: root.height * (root.variant === 0 ? 0.62 : 0.54)
    radius: 8
    color: root.windowFill
    border.width: 1
    border.color: root.windowStroke

    Rectangle {
      x: 8; y: 8; width: 24; height: 4; radius: 2
      color: root.accent
    }
    Rectangle {
      x: 8; y: 18; width: parent.width * 0.46; height: 4; radius: 2
      color: root.lineStrong
    }
    Rectangle {
      x: 8; y: 28; width: parent.width * 0.64; height: 4; radius: 2
      color: root.lineSoft
    }
    Rectangle {
      x: 8; y: 36; width: parent.width * 0.38; height: 4; radius: 2
      color: root.lineSoft
    }
    Rectangle {
      x: 8
      y: parent.height - 28
      width: parent.width - 16
      height: 20
      radius: 6
      color: root.tileFill
      opacity: 0.9
    }
  }

  // Small floating window shadow
  Rectangle {
    x: root.width * (root.variant === 0 ? 0.56 : 0.58) + 1
    y: root.height * (root.variant === 0 ? 0.26 : 0.16) + 3
    width: root.width * 0.34
    height: root.height * 0.44
    radius: 9
    color: Qt.rgba(0, 0, 0, 0.20)
  }

  // Small floating window
  Rectangle {
    x: root.width * (root.variant === 0 ? 0.56 : 0.58)
    y: root.height * (root.variant === 0 ? 0.26 : 0.16)
    width: root.width * 0.34
    height: root.height * 0.44
    radius: 8
    color: root.dark ? "#3A3A3C" : "#FFFFFF"
    border.width: 1
    border.color: root.windowStroke

    Rectangle {
      x: 8; y: 8; width: parent.width * 0.44; height: 4; radius: 2
      color: root.lineStrong
    }
    Rectangle {
      x: 8; y: 18; width: parent.width * 0.62; height: 4; radius: 2
      color: root.lineSoft
    }
    Rectangle {
      x: 8; y: 26; width: parent.width * 0.30; height: 4; radius: 2
      color: root.lineSoft
    }
    Rectangle {
      x: 8
      y: parent.height - 24
      width: parent.width - 16
      height: 16
      radius: 5
      color: root.tileFill
      opacity: 0.55
    }
  }

  // Dock with coloured app tiles
  Rectangle {
    anchors.horizontalCenter: parent.horizontalCenter
    anchors.bottom: parent.bottom
    anchors.bottomMargin: 6
    width: 68
    height: 14
    radius: 7
    color: root.dark ? Qt.rgba(1, 1, 1, 0.14) : Qt.rgba(1, 1, 1, 0.66)
    border.width: 1
    border.color: root.dark ? Qt.rgba(1, 1, 1, 0.08) : Qt.rgba(0, 0, 0, 0.06)

    Row {
      anchors.centerIn: parent
      spacing: 4

      Repeater {
        model: ["#0A84FF", "#30D158", "#FF9F0A", "#FF375F"]
        Rectangle {
          required property string modelData
          width: 7
          height: 7
          radius: 2.5
          color: modelData
        }
      }
    }
  }
}
