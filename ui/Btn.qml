import QtQuick
import QtQuick.Controls.Basic

Button {
    id: btn
    property string glyphName: ""
    property string kind: "ghost"
    property string tip: ""
    property color tint: kind === "primary" ? "#ffffff" : kind === "soft" ? "#574bdb" : "#475269"
    property color fill: kind === "primary" ? "#6154e7" : kind === "soft" ? "#eeecff" : kind === "line" ? "white" : "transparent"
    property real side: 17
    property int fsize: 14
    property int rounding: 9
    property bool alignLeft: false
    property bool bold: kind === "primary"
    implicitHeight: 36
    implicitWidth: text ? line.implicitWidth + 28 : height
    padding: 0
    hoverEnabled: true
    opacity: enabled ? 1 : 0.5
    focusPolicy: Qt.TabFocus
    HoverHandler {cursorShape: Qt.PointingHandCursor}
    ToolTip.visible: hovered && tip.length > 0
    ToolTip.delay: 480
    ToolTip.text: tip
    background: Rectangle {
        radius: btn.rounding
        color: btn.kind === "danger" ? (btn.down ? "#a0293a" : btn.hovered ? "#b02f42" : btn.fill)
           : btn.down ? (btn.kind === "primary" ? "#493dc7" : "#dedff2")
           : btn.hovered ? (btn.kind === "primary" ? "#5146d9" : btn.kind === "soft" ? "#e0ddff" : "#eeeef6") : btn.fill
        border.width: btn.visualFocus || btn.kind === "line" ? 1 : 0
        border.color: btn.visualFocus ? "#6154e7" : "#dfe2ec"
    }
    contentItem: Item {
        Row {
            id: line
            x: btn.alignLeft ? 12 : Math.round((parent.width-width)/2)
            anchors.verticalCenter: parent.verticalCenter
            spacing: 7
            Glyph { glyphName: btn.glyphName; visible: !!btn.glyphName; ink: btn.tint; side: btn.side; anchors.verticalCenter: parent.verticalCenter }
            Text {
                text: btn.text; visible: !!text
                font.pixelSize: btn.fsize; font.bold: btn.bold; color: btn.tint
                anchors.verticalCenter: parent.verticalCenter
            }
        }
    }
}
