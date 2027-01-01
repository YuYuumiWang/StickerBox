import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Panel {
    id: box
    required property var host
    property var doc: ({})
    property bool editing: false
    property bool ready: false
    width: Math.min(host.width - 72, 890)
    height: Math.min(host.height - 54, 566)
    objectName: "viewer"

    function show(key, edit) {
        if (ready) commit()
        ready = false
        doc = api.details(key)
        if (!doc.key) return
        animated.paused = false
        memo.text = doc.note
        tags.text = doc.tags
        ready = true
        editing = edit
        if (!visible) open()
        if (edit) memo.forceActiveFocus()
        else frame.forceActiveFocus()
    }
    function commit() {
        if (ready && (memo.text !== doc.note || tags.text !== doc.tags)) {
            api.save(doc.key,memo.text,tags.text)
            doc.note = memo.text
            doc.tags = tags.text
        }
    }
    function advance(step) {
        const next = host.neighbor(doc.key,step)
        if (next) show(next,memo.activeFocus || tags.activeFocus)
        else host.say(step < 0 ? "已经是第一张" : "已经是最后一张")
    }
    function refreshPreview() {
        if (!visible || !ready || !doc.preview) return
        const latest = api.details(doc.key)
        if (latest.key && !latest.preview && !latest.removed) {
            // Keep any unsaved text and the current keyboard focus.
            doc = latest
            animated.paused = false
        }
    }
    onAboutToHide: { commit(); ready = false }
    onClosed: doc = ({})
    Shortcut { sequence: "Ctrl+Return"; enabled: box.visible; onActivated: box.close() }
    Shortcut { sequence: "Left"; enabled: box.visible && !memo.activeFocus && !tags.activeFocus; onActivated: box.advance(-1) }
    Shortcut { sequence: "Right"; enabled: box.visible && !memo.activeFocus && !tags.activeFocus; onActivated: box.advance(1) }

    Item {
        id: frame
        anchors.fill: parent
        anchors.margins: 24
        Row {
            id: heading
            height: 34
            spacing: 10
            Text { anchors.verticalCenter: parent.verticalCenter; text: "表情详情"; font.pixelSize: 19; font.bold: true; color: "#20243a" }
            Rectangle {
                visible: !!box.doc.removed; color: "#fff1e6"; radius: 7
                anchors.verticalCenter: parent.verticalCenter; height: 25; width: remaining.implicitWidth + 20
                Text { id: remaining; objectName: "detailCountdown"; anchors.centerIn: parent
                    text: box.doc.removed ? "回收站  ·  " + box.host.timeLeft(box.doc.expiresAt) : ""
                    font.pixelSize: 13; color: "#994a2a"; font.bold: true }
            }
            Rectangle { anchors.verticalCenter: parent.verticalCenter; visible: !!box.doc.preview; width: 68; height: 22; color: "#fff1dc"; radius: 6
                Text { anchors.centerIn: parent; text: "仅预览图"; color: "#925612"; font.pixelSize: 12 }
            }
            Btn { objectName: "restoreAnimation"; height: 32; fsize: 13; glyphName: "sync"; kind: "soft"
                visible: !!box.doc.preview && !box.doc.removed; enabled: !box.host.phase
                text: box.host.phase === "recover" ? "正在查找" : "补全动图"
                tip: "在本机各 QQ 个人表情目录中查找这张图的动图原件"
                onClicked: api.recoverAnimations(box.doc.key, false) }
            Btn { objectName: "chooseAnimation"; height: 32; fsize: 13; kind: "line"; text: "选择原件"
                visible: !!box.doc.preview && !box.doc.removed; enabled: !box.host.phase
                tip: "选择从 QQ 保存的原文件，只替换编号和内容匹配的动图"
                onClicked: api.recoverAnimations(box.doc.key, true) }
        }
        Row {
            anchors.right: parent.right
            spacing: 5
            Btn { glyphName: "left"; tip: "上一张"; onClicked: box.advance(-1) }
            Btn { glyphName: "right"; tip: "下一张"; onClicked: box.advance(1) }
            Rectangle { height: 18; width: 1; color: "#e4e6ef"; anchors.verticalCenter: parent.verticalCenter }
            Btn { glyphName: "close"; tip: "关闭并保存"; onClicked: box.close() }
        }
        Item {
            id: left
            anchors.top: heading.bottom
            anchors.topMargin: 16
            anchors.left: parent.left
            anchors.bottom: parent.bottom
            anchors.right: editor.left
            anchors.rightMargin: 24
            Rectangle {
                id: surface
                width: parent.width
                height: parent.height - 78
                radius: 14
                color: "#f5f6fa"
                Image {
                    id: stillPhoto
                    anchors.fill: parent
                    anchors.margins: 10
                    asynchronous: true
                    property bool fallback: false
                    source: box.doc.image && !box.doc.animated ? (fallback ? box.doc.thumb : box.doc.image) : ""
                    fillMode: Image.PreserveAspectFit
                    autoTransform: true
                    visible: !box.doc.animated
                    cache: false
                    smooth: true
                    onStatusChanged: if (status === Image.Error) fallback = true
                    Connections { target: box; function onDocChanged() { stillPhoto.fallback = false } }
                }
                AnimatedImage {
                    id: animated
                    objectName: "detailAnimation"
                    anchors.fill: parent
                    anchors.margins: 10
                    source: box.doc.animated ? box.doc.image : ""
                    fillMode: Image.PreserveAspectFit
                    cache: false
                    asynchronous: true
                    playing: box.visible && !!box.doc.animated
                    visible: !!box.doc.animated
                }
                Btn { anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: 10
                    visible: !!box.doc.animated
                    height: 30; fsize: 12; fill: "#eeffffff"; glyphName: "play"; text: animated.paused ? "播放" : "暂停"
                    onClicked: animated.paused = !animated.paused }
            }
            Text { anchors.horizontalCenter: parent.horizontalCenter; y: surface.height + 7; text: box.doc.info || ""; color: "#838b9f"; font.pixelSize: 12 }
            Row {
                anchors.bottom: parent.bottom
                spacing: 4
                Btn { glyphName: box.doc.star ? "starred" : "star"; tip: "星标收藏"; tint: box.doc.star ? "#eaa52b" : "#535c73"
                    onClicked: { api.star(box.doc.key); box.doc = api.details(box.doc.key) } }
                Btn { glyphName: "save"; tip: "另存为"; onClicked: { box.commit(); api.export(box.doc.key) } }
                TrashButton { objectName: "trashDetail"
                    stickerKey: box.doc.key || 0; removed: !!box.doc.removed
                    onCompleted: box.close() }
            }
            Btn { anchors.bottom: parent.bottom; anchors.right: parent.right; kind: "soft"; text: "找相似"; glyphName: "scan"
                onClicked: { const k=box.doc.key; box.close(); api.similar(k) } }
        }
        Item {
            id: editor
            anchors.top: left.top
            anchors.bottom: parent.bottom
            anchors.right: parent.right
            width: Math.min(355, parent.width * 0.44)
            Text { id: ml; text: "备注"; font.pixelSize: 15; font.bold: true; color: "#252c43" }
            Text { anchors.right: parent.right; text: "切换或关闭时自动保存"; font.pixelSize: 12; color: "#8a91a4" }
            ScrollView {
                id: memoScroll
                y: 30
                width: parent.width
                height: Math.min(114, editor.height * .24)
                clip: true
                background: Rectangle { radius: 10; color: "#fcfcff"; border.color: memo.activeFocus ? "#7b71ea" : "#dee2eb" }
                TextArea {
                    id: memo
                    objectName: "memo"
                    padding: 12
                    selectByMouse: true
                    color: "#252b43"
                    selectedTextColor: "white"
                    selectionColor: "#675ae5"
                    background: null
                    placeholderText: "写下含义、台词或使用场景…"
                    placeholderTextColor: "#999fb0"
                    font.pixelSize: 15
                    wrapMode: TextEdit.Wrap
                    KeyNavigation.tab: tags
                    onTextChanged: if (text.length > 1000) remove(1000,text.length)
                }
            }
            Text { id: tl; y: memoScroll.y + memoScroll.height + 18; text: "标签"; font.pixelSize: 15; font.bold: true; color: "#252c43" }
            TextField {
                id: tags
                objectName: "tagField"
                y: tl.y + 29
                width: parent.width
                height: 42
                padding: 11
                selectByMouse: true
                placeholderText: "例如  猫猫  斗图  开心（空格分隔）"
                maximumLength: 300
                placeholderTextColor: "#999fb0"
                color: "#252b43"
                font.pixelSize: 14
                background: Rectangle { radius: 10; color: "#fcfcff"; border.color: tags.activeFocus ? "#7b71ea" : "#dee2eb" }
                onAccepted: box.close()
            }
            Text { id: ocrLabel; y: tags.y + tags.height + 18; text: "图中文字"; font.pixelSize: 15; font.bold: true; color: "#252c43" }
            Btn { y: ocrLabel.y - 4; anchors.right: parent.right; fsize: 12; height: 27; kind: "soft"
                visible: !!box.doc.caption && memo.text.indexOf(box.doc.caption) < 0
                text: memo.text ? "追加到备注" : "用作备注"
                onClicked: { memo.text += (memo.text ? " " : "") + box.doc.caption; memo.forceActiveFocus() } }
            ScrollView {
                y: ocrLabel.y + 26
                width: parent.width
                height: Math.max(25, actions.y - y - 10)
                clip: true
                TextArea {
                    readOnly: true
                    selectByMouse: true
                    padding: 0
                    rightPadding: 10
                    font.pixelSize: 14
                    wrapMode: TextEdit.Wrap
                    color: box.doc.caption ? "#596277" : "#939aaf"
                    text: box.doc.caption || "未识别到文字"
                    textFormat: Text.PlainText
                    background: null
                }
            }
            Row {
                id: actions
                width: parent.width
                anchors.bottom: parent.bottom
                spacing: 10
                Btn { id: finish; text: "保存并关闭"; kind: "line"; height: 41; onClicked: box.close() }
                Btn { glyphName: "copy"; kind: "primary"; height: 41; objectName: "copyDetail"; width: actions.width - finish.width - 10
                    text: box.doc.animated ? "复制动图" : "复制图片"; onClicked: { box.commit(); api.copy(box.doc.key,false) } }
            }
        }
    }
}
