import QtQuick

// iOS switch: 51x31 track, white knob, springy throw.
Item {
  id: root

  property bool checked: false
  property color onColor: "#34C759"
  property color offColor: Qt.rgba(120 / 255, 120 / 255, 128 / 255, 0.32)
  property color knobColor: "#FFFFFF"
  signal toggled()

  implicitWidth: 51
  implicitHeight: 31

  Rectangle {
    id: track
    anchors.fill: parent
    radius: height / 2
    clip: true
    color: root.checked ? root.onColor : root.offColor
    Behavior on color { ColorAnimation { duration: 180 } }
  }

  Rectangle {
    id: knob
    width: 27
    height: 27
    radius: width / 2
    y: 2
    x: root.checked ? track.width - width - 2 : 2
    color: root.knobColor

    Behavior on x {
      NumberAnimation {
        duration: 250
        easing.type: Easing.OutBack
        easing.overshoot: 1.15
      }
    }
  }

  MouseArea {
    anchors.fill: parent
    cursorShape: Qt.PointingHandCursor
    onClicked: root.toggled()
  }
}
