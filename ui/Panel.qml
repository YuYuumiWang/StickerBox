import QtQuick
import QtQuick.Controls.Basic
Popup {
    padding: 0
    modal: true
    focus: true
    anchors.centerIn: Overlay.overlay
    parent: Overlay.overlay
    background: Rectangle { color: "white"; radius: 20; border.color: "#e4e4ed" }
    Overlay.modal: Rectangle { color: "#590d132b" }
}
