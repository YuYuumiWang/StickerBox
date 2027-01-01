import QtQuick
import QtQuick.Controls.Basic

Panel {
    id: sheet
    objectName: "recommendations"
    required property var host
    property var batch: []
    width: Math.min(744, host.width - 60)
    height: Math.min(590, host.height - 52)

    function draw() {
        batch = api.recommendations(true)
        if (!visible) open()
    }
    function sync() {
        if (!visible) return
        const next = api.recommendations(false)
        // Avoid recreating a hovered tile after unrelated background indexing.
        if (JSON.stringify(next) !== JSON.stringify(batch)) batch = next
    }
    function neighbor(key, step) {
        const index = batch.findIndex(card => card.key === key)
        return index >= 0 && batch[index + step] ? batch[index + step].key : 0
    }
    onClosed: batch = []
    Shortcut { sequence: "Ctrl+R"; enabled: sheet.visible && !sheet.host.otherMenus; onActivated: sheet.draw() }
    Row {
        id: heading
        x: 25; y: 21; spacing: 11; height: 38
        Rectangle {
            width: 38; height: 38; radius: 12; color: "#eeecff"
            Glyph { anchors.centerIn: parent; glyphName: "shuffle"; ink: "#6154e7"; side: 23 }
        }
        Text { text: "随机推荐"; color: "#22253b"; font.pixelSize: 20; font.bold: true; anchors.verticalCenter: parent.verticalCenter }
        Text { text: sheet.batch.length + " 张"; color: "#7c849e"; font.pixelSize: 14; anchors.verticalCenter: parent.verticalCenter }
    }
    Row {
        anchors.right: parent.right; anchors.rightMargin: 18; y: heading.y; spacing: 10
        Btn { objectName: "reshuffle"; glyphName: "shuffle"; text: "换一批"; height: 38; kind: "primary"
              onClicked: sheet.draw(); tip: "重新随机抽取，Ctrl + R" }
        Btn { objectName: "closeRecommendations"; glyphName: "close"; height: 38; Accessible.name: "关闭随机推荐"
              onClicked: sheet.close() }
    }
    Grid {
        x: 25; y: 79; width: parent.width - 50; height: parent.height - 95
        columns: 3; columnSpacing: 14; rowSpacing: 10
        Repeater {
            model: sheet.batch
            delegate: Tile {
                required property var modelData
                objectName: "pick" + modelData.key
                width: Math.floor((parent.width - 28)/3)
                height: Math.floor((parent.height - 10)/2)
                card: modelData; host: sheet.host
            }
        }
    }
    Text {
        anchors.centerIn: parent
        visible: sheet.batch.length === 0; color: "#69738a"; font.pixelSize: 16
        text: sheet.host.stats.total ? "这批已经看完了，点「换一批」再抽几张" : "图库还没有表情，先导入几张吧"
    }
}
