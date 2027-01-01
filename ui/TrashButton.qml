import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Window

Btn {
    id: action
    required property int stickerKey
    required property bool removed
    property bool compact: false
    property int ticket: 0
    readonly property bool armed: ticket !== 0
    signal completed()

    glyphName: removed ? "restore" : armed && compact ? "" : "trash"
    text: removed ? "恢复" : armed ? "确认删除" : compact ? "" : "删除"
    tip: removed ? "恢复到图库" : armed ? "再点一次删除，1 小时内可恢复" : "移入回收站，1 小时内可恢复"
    Accessible.name: text || "删除"
    kind: armed ? "danger" : "ghost"
    fill: armed ? "#c1394c" : compact ? "#f5ffffff" : removed ? "#eeecff" : "transparent"
    tint: armed ? "white" : removed ? "#574bdb" : "#b4394b"
    bold: armed
    fsize: compact ? 12 : 14
    side: compact ? 15 : 17
    implicitWidth: compact ? (armed ? 78 : height) : (armed ? 112 : 86)
    enabled: stickerKey > 0

    function cancel() { ticket = 0 }
    onStickerKeyChanged: cancel()
    onRemovedChanged: cancel()
    onVisibleChanged: if (!visible) cancel()
    onHoveredChanged: if (!hovered) cancel()
    onActiveFocusChanged: if (!activeFocus) cancel()
    onEnabledChanged: if (!enabled) cancel()
    Keys.onShortcutOverride: function(e) {
        if (armed && e.key === Qt.Key_Escape) e.accepted = true
    }
    Keys.onEscapePressed: function(e) {
        e.accepted = armed
        cancel()
    }
    Connections {
        target: action.Window.window
        function onActiveChanged() { if (!action.Window.window.active) action.cancel() }
    }
    Timer { interval: 5000; running: action.armed; onTriggered: action.cancel() }
    onClicked: {
        if (!removed && !armed) {
            forceActiveFocus()
            ticket = api.prepareRemoval(stickerKey)
            return
        }
        const confirmation = ticket
        cancel()
        if (api.remove(stickerKey, !removed, confirmation)) completed()
    }
}
