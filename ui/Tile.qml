import QtQuick
import QtQuick.Controls.Basic

Item {
    id: tile
    required property var card
    required property var host
    property bool scrolling: false
    property bool hot: track.hovered
    HoverHandler { id: track }
    Rectangle {
        id: surface
        width: parent.width
        height: parent.height - 33
        color: "#f4f5f9"
        radius: 12
        clip: true
        Image {
            id: art
            anchors.fill: parent
            anchors.margins: 7
            fillMode: Image.PreserveAspectFit
            asynchronous: true
            smooth: true
            sourceSize: Qt.size(360,360)
            source: tile.card.thumb
            visible: !(hoverMovie.item && hoverMovie.item.status === Image.Ready)
        }
        // Decode just the hovered original. Unload it on exit or when the
        // detail viewer opens so a large collection never plays all at once.
        Loader {
            id: hoverMovie
            anchors.fill: art
            active: tile.hot && !tile.scrolling && !!tile.card.motion && !tile.host.otherMenus && !tile.host.dragging
            sourceComponent: AnimatedImage {
                objectName: "hoverAnimation"
                source: tile.card.motion || ""
                fillMode: Image.PreserveAspectFit
                asynchronous: true
                cache: false
                playing: true
            }
        }
        Rectangle {
            anchors.fill: parent
            color: "transparent"
            radius: 12
            border.color: tile.hot ? "#9890ed" : "#090c1440"
            border.width: tile.hot ? 2 : 1
        }
        Row {
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.margins: 8
            spacing: 3
            visible: !tile.card.removed && (!tile.hot || (!removeButton.armed && width + 82 < surface.width))
            Repeater {
                model: [tile.card.animated ? "动图" : tile.card.preview ? "预览" : "", tile.card.reason]
                delegate: Rectangle {
                    required property string modelData
                    visible: !!modelData
                    color: modelData === "画面" || modelData === "相似" || modelData === "文字" ? "#df574ace" : "#bf293248"
                    width: 35; height: 20; radius: 6
                    Text { anchors.centerIn: parent; text: parent.modelData; color: "white"; font.pixelSize: 11 }
                }
            }
        }
        Rectangle {
            anchors.top: parent.top; anchors.left: parent.left; anchors.margins: 7
            visible: !!tile.card.removed
            color: "#e0312e43"; radius: 8; height: 25; width: remaining.implicitWidth + 14
            Text {
                id: remaining; objectName: "trashCountdown"; anchors.centerIn: parent
                text: tile.card.removed ? tile.host.timeLeft(tile.card.expiresAt) : ""
                color: "#ffffff"; font.pixelSize: 12; font.bold: true
            }
        }
        MouseArea {
            id: hit
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            acceptedButtons: Qt.LeftButton | Qt.RightButton
            property real sx
            property real sy
            property bool moved: false
            onPressed: function(m) { sx=m.x; sy=m.y; moved=false }
            onPositionChanged: function(m) {
                if (!pressed || moved || !(m.buttons & Qt.LeftButton)) return
                if (Math.abs(m.x-sx) + Math.abs(m.y-sy) > 12) {
                    moved=true
                    tile.host.dragOut(tile.card.key)
                }
            }
            onClicked: function(m) {
                if (moved) return
                if (m.button === Qt.RightButton) tile.host.menuFor(tile.card,hit.mapToItem(tile.host.contentItem,m.x,m.y))
                else tile.host.inspect(tile.card.key,false)
            }
        }
        Btn {
            id: star
            anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 7
            height: 28
            visible: tile.hot || tile.card.star
            fill: "#f5ffffff"; rounding: 8
            tint: tile.card.star ? "#f3a923" : "#56607a"
            glyphName: tile.card.star ? "starred" : "star"
            tip: tile.card.star ? "取消星标" : "星标收藏"
            onClicked: api.star(tile.card.key)
        }
        TrashButton {
            id: removeButton; objectName: "trashTile"; compact: true; height: 28; rounding: 8
            anchors.right: star.left; anchors.rightMargin: 5; anchors.top: star.top
            visible: tile.hot && !tile.card.removed
            stickerKey: tile.card.key || 0; removed: false
        }
        Row {
            visible: tile.hot
            spacing: 5
            anchors.bottom: parent.bottom; anchors.bottomMargin: 8
            anchors.horizontalCenter: parent.horizontalCenter
            Btn { height: 31; fill: "#f5ffffff"; glyphName: "scan"; side: 16; tip: "找相似"; onClicked: api.similar(tile.card.key) }
            Btn { objectName: "tilePrimary"; height: 31; glyphName: tile.card.removed ? "restore" : "copy"; side: 15; text: tile.card.removed ? "恢复" : "复制"; fsize: 13; kind: "primary"
                  onClicked: if (tile.card.removed) api.remove(tile.card.key,false); else api.copy(tile.card.key,false) }
        }
    }
    Item {
        y: surface.height
        width: parent.width
        height: 33
        HoverHandler {id: hoverCaption; cursorShape: Qt.PointingHandCursor}
        Text {
            anchors.left: parent.left; anchors.leftMargin: 3
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width - (tile.hot ? 25 : 6)
            elide: Text.ElideRight
            textFormat: Text.PlainText
            font.pixelSize: 13
            color: hoverCaption.hovered ? "#6355df" : tile.card.note ? "#252a42" : tile.card.caption ? "#6b7387" : "#9199ab"
            text: (tile.card.note || tile.card.caption || "添加备注").replace(/[\n\r]+/g," ")
        }
        Glyph { visible: tile.hot; anchors.right: parent.right; anchors.rightMargin: 3; anchors.verticalCenter: parent.verticalCenter; glyphName: "note"; side: 14; ink: "#776ce4" }
        TapHandler { onTapped: tile.host.inspect(tile.card.key,true) }
    }
}
