import QtQuick
import QtQuick.Controls.Basic
Button {
    id: nav
    required property string glyphName
    required property int number
    property bool selected: false
    height: 43
    padding: 0
    hoverEnabled: true
    focusPolicy: Qt.TabFocus
    HoverHandler { cursorShape: Qt.PointingHandCursor }
    background: Rectangle {
        radius: 10
        color: nav.selected ? "#e9e8ff" : nav.hovered ? "#eceef5" : "transparent"
        border.width: nav.visualFocus ? 1 : 0
        border.color: "#6255de"
    }
    contentItem: Item {
        Glyph { x: 13; anchors.verticalCenter: parent.verticalCenter; glyphName: nav.glyphName; ink: nav.selected ? "#5749d7" : "#636b80"; side: 18 }
        Text { x: 43; anchors.verticalCenter: parent.verticalCenter; width: qty.x-46; elide: Text.ElideRight; text: nav.text; color: nav.selected ? "#5145ce" : "#3b4257"; font.pixelSize: 14; font.bold: nav.selected }
        Text { id: qty; anchors.right: parent.right; anchors.rightMargin: 13; anchors.verticalCenter: parent.verticalCenter; text: nav.number; color: nav.selected ? "#685ee4" : "#8992a5"; font.pixelSize: 13; font.family: "Segoe UI" }
    }
}
