import QtQuick

// iOS segmented control: a rounded track with a sliding thumb.
// options: [{ label, value }], value selects exactly one or none.
Item {
  id: root

  property var options: []
  property string value: ""
  property color trackColor: Qt.rgba(120 / 255, 120 / 255, 128 / 255, 0.24)
  property color thumbColor: "#636366"
  property color textColor: "#FFFFFF"
  property color mutedTextColor: Qt.rgba(235 / 255, 235 / 255, 245 / 255, 0.6)
  property int fontSize: 13
  property int segmentHeight: 32

  signal selected(string value)

  readonly property int segmentCount: options.length
  readonly property int currentIndex: {
    for (var i = 0; i < options.length; i++) {
      if (options[i].value === value) return i
    }
    return -1
  }
  readonly property real segmentWidth: width / Math.max(1, segmentCount)

  implicitWidth: 220
  implicitHeight: segmentHeight

  Rectangle {
    anchors.fill: parent
    radius: Math.min(10, height / 2)
    color: root.trackColor
  }

  Rectangle {
    id: thumb
    visible: root.currentIndex >= 0
    x: root.currentIndex >= 0 ? root.currentIndex * root.segmentWidth + 2 : 2
    y: 2
    width: Math.max(0, root.segmentWidth - 4)
    height: Math.max(0, root.height - 4)
    radius: Math.min(8, height / 2)
    color: root.thumbColor

    Behavior on x {
      NumberAnimation {
        duration: 280
        easing.type: Easing.Bezier
        easing.bezierCurve: [0.22, 1.0, 0.36, 1.0]
      }
    }
    Behavior on width {
      NumberAnimation { duration: 200; easing.type: Easing.OutCubic }
    }
  }

  Row {
    anchors.fill: parent

    Repeater {
      model: root.options

      Item {
        id: segment
        required property var modelData
        required property int index

        width: root.segmentWidth
        height: root.height

        Rectangle {
          anchors.fill: parent
          anchors.margins: 2
          radius: Math.min(8, height / 2)
          color: Qt.rgba(1, 1, 1, 0.07)
          opacity: area.pressed ? 1 : 0
          Behavior on opacity { NumberAnimation { duration: 90 } }
        }

        Text {
          id: label
          anchors.centerIn: parent
          width: Math.min(implicitWidth, parent.width - 8)
          elide: Text.ElideRight
          horizontalAlignment: Text.AlignHCenter
          textFormat: Text.PlainText
          text: modelData.label
          color: index === root.currentIndex ? root.textColor : root.mutedTextColor
          font.family: "Inter"
          font.pixelSize: root.fontSize
          font.weight: index === root.currentIndex ? Font.DemiBold : Font.Medium
          scale: area.pressed ? 0.96 : 1.0

          Behavior on color { ColorAnimation { duration: 140 } }
          Behavior on scale { NumberAnimation { duration: 110; easing.type: Easing.OutCubic } }
        }

        MouseArea {
          id: area
          anchors.fill: parent
          hoverEnabled: true
          cursorShape: Qt.PointingHandCursor
          onClicked: root.selected(segment.modelData.value)
        }
      }
    }
  }
}
