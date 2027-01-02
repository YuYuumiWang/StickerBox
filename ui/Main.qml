import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import QtQuick.Window

ApplicationWindow {
    id: win
    objectName: "window"
    width: Math.min(1230, Screen.desktopAvailableWidth - 48)
    height: Math.min(840, Screen.desktopAvailableHeight - 65)
    minimumWidth: 940
    minimumHeight: 620
    title: "表情匣  ·  QQ 表情管理"
    color: "#ffffff"
    font.family: "Microsoft YaHei UI"
    font.pixelSize: 14
    visible: true
    property string section: "all"
    property string tag: ""
    property string mode: "all"
    property string order: "latest"
    property string refImage: ""
    property string phase: ""
    property int done: 0
    property int total: 0
    property bool dragging: false
    property bool compact: false
    property bool pinned: false
    property bool loaded: false
    property double nowMs: Date.now()
    property var stats: ({})
    property var contextDoc: ({})
    property var sources: []
    property int sourceIndex: 0
    property bool searching: !!refImage || !!searchField.text.trim()
    property bool menus: picks.visible || otherMenus
    readonly property bool otherMenus: viewer.visible || qqPanel.visible || imagePanel.visible || helpPanel.visible || clearPanel.visible || imports.visible || sorts.visible || context.visible
    onMenusChanged: if (menus && toast.visible) toast.close()
    property var tabs: [
        {name:"全部表情", value:"all", glyphName:"grid", count:stats.total || 0},
        {name:"星标收藏", value:"stars", glyphName:"star", count:stats.stars || 0},
        {name:"最近使用", value:"recent", glyphName:"time", count:stats.recent || 0},
        {name:"全部动图", value:"animated", glyphName:"play", count:stats.animations || 0},
        {name:"待写备注", value:"blank", glyphName:"note", count:stats.blank || 0}
    ]
    readonly property string page: tag ? "# " + tag : section === "deleted" ? "回收站" : tabs.filter(t=>t.value===section)[0].name
    readonly property string sortLabel: ({"latest":"最新表情","old":"最早表情","uses":"常用优先","added":"最近导入"})[order]
    function timeLeft(deadline) {
        if (!deadline) return "旧版 · 可恢复"
        const secs = Math.max(0,Math.ceil((deadline - nowMs) / 1000))
        if (secs === 0) return "已到期"
        return "剩余 " + Math.floor(secs / 60).toString().padStart(2,"0")
               + ":" + (secs % 60).toString().padStart(2,"0")
    }
    Timer {
        running: win.section === "deleted" && win.stats.deleted > 0
        interval: 1000; repeat: true; triggeredOnStart: true
        onTriggered: win.nowMs = Date.now()
    }
    onActiveChanged: {
        if (active && loaded) { nowMs = Date.now(); api.checkTrash() }
        if (!active && clearPanel.visible) clearPanel.close()
    }
    function refresh() {
        debounce.stop()
        api.filter(searchField.text,refImage ? "image" : mode,section,tag,order)
    }
    function resetSearch() {
        refImage=""
        searchField.text=""
        refresh()
    }
    function navigate(name,t) {
        if (name === "deleted") { nowMs = Date.now(); api.checkTrash() }
        section=name; tag=t || ""
        resetSearch()
        grid.positionViewAtBeginning()
    }
    function restoreBatch(token) {
        const count = api.restoreBatch(token)
        if (count) {
            navigate("all", "")
            say("已恢复本次删除的 " + count + " 张表情")
        }
    }
    function say(s, undoKey=0, batch="") {
        toast.undoKey = undoKey
        toast.batch = batch
        toastText.text = s
        toast.open()
        fade.restart()
    }
    function inspect(key,edit) { viewer.show(key,edit) }
    function neighbor(key,step) { return picks.visible ? picks.neighbor(key,step) : api.neighbor(key,step) }
    function menuFor(doc,pt) {
        contextDoc=doc
        context.x=Math.max(6,Math.min(pt.x,width-context.width-10))
        context.y=Math.max(6,Math.min(pt.y,height-context.height-10))
        context.open()
    }
    function dragOut(key) { dragging=true; api.drag(key); dragging=false }
    function showQQ() {
        if (phase) {say("正在处理上一批图片，请稍后再试");return}
        api.discover()
    }
    function pasteSearch() {
        if (!api.paste(true)) say("剪贴板中没有图片，请先复制一张图片")
    }
    function doSearch() { searchField.forceActiveFocus(); searchField.selectAll() }
    function setTop() {
        pinned=!pinned
        flags=pinned ? (flags | Qt.WindowStaysOnTopHint) : (flags & ~Qt.WindowStaysOnTopHint)
        show(); raise(); requestActivate()
    }

    Component.onCompleted: api.start()
    onClosing: if (viewer.visible) viewer.commit()
    Connections {
        target: api
        function onLoaded(data) { win.stats=data; win.loaded=true; picks.sync(); viewer.refreshPreview() }
        function onProgress(name,i,n) {win.phase=name; win.done=i; win.total=n}
        function onNotice(s) { win.say(s) }
        function onTrashed(key) { win.say("已移入回收站，1 小时内可恢复",key) }
        function onTrashExpired(keys) {
            win.nowMs = Date.now()
            if (viewer.visible && keys.indexOf(viewer.doc.key) !== -1) {
                viewer.ready = false
                viewer.close()
                win.say("这张表情的 1 小时恢复期已结束")
            }
            if (keys.indexOf(win.contextDoc.key) !== -1) {
                context.close()
                win.contextDoc = {}
            }
            if (keys.indexOf(toast.undoKey) !== -1) toast.close()
        }
        function onReferenceReady(uri) {
            picks.close()
            imagePanel.close()
            win.refImage=uri
            searchField.text=""
            win.refresh()
            grid.positionViewAtBeginning()
        }
        function onQqSources(items) {
            win.sources=items
            win.sourceIndex=0
            includePreviews.checked=true
            qqPanel.open()
        }
    }
    Timer { id: debounce; interval: 210; onTriggered: win.refresh() }
    Shortcut {sequence: "Ctrl+F"; enabled: !win.menus; onActivated: win.doSearch()}
    Shortcut {sequence: "Ctrl+R"; enabled: !win.menus && win.loaded && win.section !== "deleted"; onActivated: picks.draw()}
    Shortcut {sequence: "Ctrl+I"; enabled: !win.menus; onActivated: api.choose("files")}
    Shortcut {sequence: "Ctrl+V"; enabled: !win.menus && !searchField.activeFocus; onActivated: win.pasteSearch()}
    Shortcut {sequence: "Escape"; enabled: !win.menus; onActivated: win.resetSearch()}
    Shortcut {sequence: "Ctrl+Shift+V"; enabled: !win.menus; onActivated: api.paste(false)}

    Rectangle {
        id: sidebar
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        width: win.width < 1080 ? 190 : 213
        color: "#f6f7fb"
        Rectangle { width: 1; height: parent.height; color: "#e9ebf2"; anchors.right: parent.right }
        Row {
            id: brand
            x: 23; y: 26; spacing: 11
            Image { width: 39; height: 39; source: "logo.svg"; sourceSize: Qt.size(96,96); smooth: true; anchors.verticalCenter: parent.verticalCenter }
            Text { anchors.verticalCenter: parent.verticalCenter; text: "表情匣"; font.pixelSize: 22; font.bold: true; font.letterSpacing: 1; color: "#22253b" }
        }
        Column {
            id: navList
            x: 13; y: 94; width: parent.width - 26; spacing: 4
            Repeater {
                model: win.tabs
                delegate: Nav {
                    required property var modelData
                    width: navList.width
                    text: modelData.name; glyphName: modelData.glyphName; number: modelData.count
                    selected: win.section === modelData.value && !win.tag
                    onClicked: win.navigate(modelData.value,"")
                }
            }
        }
        Rectangle { id: rule; x: 23; width: parent.width-46; height: 1; color: "#e4e6ef"; y: navList.y+navList.height+19 }
        Text { id: tagsHeader; x: 25; y: rule.y+19; text: "我的标签"; color: "#818ba1"; font.pixelSize: 13; font.bold: true }
        ListView {
            id: tagList
            x: 13; width: parent.width-26
            anchors.top: tagsHeader.bottom; anchors.topMargin: 11
            anchors.bottom: base.top; anchors.bottomMargin: 8
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            model: win.stats.tags || []
            ScrollBar.vertical: ScrollBar{ policy: ScrollBar.AsNeeded }
            delegate: Nav {
                required property var modelData
                width: tagList.width; height: 38; text: modelData.title; glyphName: "tag"; number: modelData.count
                selected: win.tag === modelData.title
                onClicked: win.navigate("all",modelData.title)
            }
            Text {
                visible: tagList.count === 0
                x: 12; y: 4; width: parent.width - 25
                text: "在表情详情里添加标签\n就可以在这里快速筛选"
                font.pixelSize: 12; color: "#9099ac"; lineHeight: 1.5
            }
        }
        Column {
            id: base
            x: 13; width: parent.width - 26; spacing: 4
            anchors.bottom: parent.bottom; anchors.bottomMargin: 18
            Nav { objectName: "trashNav"; glyphName: "trash"; text: "回收站"; number: win.stats.deleted || 0; width: parent.width; selected: win.section === "deleted"; onClicked: win.navigate("deleted","") }
            Btn { objectName: "helpButton"; width: parent.width; alignLeft: true; text: "使用帮助"; height: 40; glyphName: "help"; onClicked: helpPanel.open() }
            Item {width: 1; height: 4}
            Rectangle {
                width: parent.width-6; x:3; height: 66; radius: 11; color: "#ffffff"; border.color: "#e7e9f2"
                Rectangle {
                    x: 13; y: 17; height: 8; width: 8; radius: 4
                    color: win.phase ? "#7364e7" : (win.stats.indexed < win.stats.total ? "#dfa332" : "#2eb588")
                }
                Text {
                    x: 29; y: 11; font.pixelSize: 13; font.bold: true; color: "#424b63"
                    text: win.phase==="recover" ? "正在查找动图" : win.phase==="index" ? "正在识别图片" : win.phase==="import" ? "正在导入" :
                          win.stats.visualReady === false ? "基础检索" :
                          win.stats.indexed < win.stats.total ? "索引未完成" : "本地索引就绪"
                }
                Text {
                    x: 13; y: 36; font.pixelSize: 12; color: "#818aa0"
                    text: win.phase ? win.done + " / " + win.total : win.stats.visualReady === false ? "画面模型未安装" : "已索引 " + (win.stats.indexed||0) + " 张"
                }
                Rectangle { visible: !!win.phase && win.total>0; anchors.bottom: parent.bottom; height: 3; radius: 1; color: "#7363e2"; width: parent.width * win.done / Math.max(1,win.total) }
                HoverHandler { cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: helpPanel.open() }
            }
        }
    }
    Item {
        id: main
        anchors.left: sidebar.right; anchors.leftMargin: 33
        anchors.right: parent.right; anchors.rightMargin: 32
        anchors.top: parent.top; anchors.bottom: parent.bottom
        Row {
            y: 27; spacing: 12; height: 38
            Text { text: win.page; elide: Text.ElideRight; width: Math.min(implicitWidth,Math.max(0,headerActions.x - shownCount.implicitWidth - (trashTip.visible ? trashTip.implicitWidth + 12 : 0) - 26)); font.bold: true; color: "#1f2439"; font.pixelSize: 25; anchors.verticalCenter: parent.verticalCenter }
            Text { id: shownCount; text: win.stats.shown || 0; color: "#9299ae"; font.family: "Segoe UI"; font.pixelSize: 18; anchors.verticalCenter: parent.verticalCenter }
            Text { id: trashTip; visible: win.section === "deleted" && main.width > 580; anchors.verticalCenter: parent.verticalCenter
                text: main.width < 720 ? "保留 1 小时" : "保留 1 小时，到期自动删除"; color: "#a05336"; font.pixelSize: 13 }
        }
        Row {
            id: headerActions
            y: 27; anchors.right: parent.right; spacing: 10
            Btn { glyphName: "pin"; tip: win.pinned ? "取消窗口置顶" : "窗口置顶，方便拖入 QQ"; height: 38; kind: win.pinned ? "soft" : "ghost"; onClicked: win.setTop() }
            Btn { objectName: "randomButton"; glyphName: "shuffle"; text: main.width < 615 ? "随机" : "随机推荐"; tip: "从全部表情随机抽 6 张，Ctrl + R"
                  visible: win.section !== "deleted"; enabled: win.loaded; height: 38; kind: "soft"; onClicked: picks.draw() }
            Btn { objectName: "qqImport"; glyphName: "sync"; text: main.width < 615 ? "" : "从 QQ 导入"; tip: "从 QQ 导入"; Accessible.name: tip; height: 38; kind: "line"; onClicked: win.showQQ() }
            Btn { id: importBtn; glyphName: "add"; text: "导入表情"; height: 38; kind: "primary"; onClicked: imports.open() }
        }
        Rectangle {
            id: searchBar
            y: 88; width: parent.width; height: 56; radius: 14; color: searchField.activeFocus ? "white" : "#f8f9fc"
            border.color: searchField.activeFocus || !!win.refImage ? "#8576ee" : "#e1e4ef"
            border.width: searchField.activeFocus ? 2 : 1
            Glyph { x: 18; anchors.verticalCenter: parent.verticalCenter; glyphName: "search"; side: 22; ink: searchField.activeFocus ? "#6657de" : "#727d94" }
            TextField {
                id: searchField
                objectName: "search"
                anchors.left: parent.left; anchors.leftMargin: 53; anchors.right: searchActions.left; anchors.rightMargin: 7
                height: parent.height-6; anchors.verticalCenter: parent.verticalCenter
                background: null; padding: 0; font.pixelSize: 16
                selectByMouse: true; color: "#272c40"; selectionColor: "#6759e1"
                placeholderText: win.mode==="text" || win.stats.visualReady === false ? "搜索备注、标签、图中文字或文件名" :
                                 win.mode==="visual" ? "描述画面，比如「一只戴着墨镜的猫」" :
                                 "搜索备注、台词，或描述画面，如「捂脸大哭的猫」"
                placeholderTextColor: "#9299ab"
                maximumLength: 300
                visible: !win.refImage
                onTextChanged: debounce.restart()
                onAccepted: win.refresh()
                Keys.onPressed: function(ev) {
                    if (ev.matches(StandardKey.Paste) && api.paste(true)) ev.accepted=true
                }
            }
            Row {
                visible: !!win.refImage; x:52; spacing: 12; anchors.verticalCenter: parent.verticalCenter
                Image { width: 39; height: 39; fillMode: Image.PreserveAspectFit; source: win.refImage }
                Text { text:"相似表情"; anchors.verticalCenter: parent.verticalCenter; color:"#5546cb"; font.pixelSize:15 }
            }
            Row {
                id: searchActions
                anchors.right: parent.right; anchors.rightMargin: 10
                anchors.verticalCenter: parent.verticalCenter; spacing: 9
                Btn { height: 33; anchors.verticalCenter: parent.verticalCenter; visible: win.searching; glyphName: "close"; tip: "清除搜索 (Esc)"; onClicked: {win.resetSearch(); win.doSearch()} }
                Text { visible: !win.searching && !searchField.activeFocus && main.width>810; anchors.verticalCenter: parent.verticalCenter; text: "Ctrl + F"; color: "#8e96a9"; font.pixelSize: 12 }
                Rectangle { width: 1; height: 22; color: "#dee2ee"; anchors.verticalCenter: parent.verticalCenter }
                Btn { glyphName: "camera"; side: 19; text: win.refImage ? "更换图片" : "以图搜图"; tint: "#5d51cf"; bold: true; onClicked: imagePanel.open() }
            }
        }
        Row {
            id: filters
            y: searchBar.y + searchBar.height + 17
            spacing: 5
            Repeater {
                model: [{t:"综合搜索",m:"all"},{t:"画面描述",m:"visual"},{t:"仅搜文字",m:"text"}]
                delegate: Btn {
                    required property var modelData
                    text: modelData.t; fsize:13; height:34; rounding:9
                    enabled: modelData.m !== "visual" || win.stats.visualReady !== false
                    tip: !enabled ? "安装画面模型后可用，详见使用帮助" : ""
                    kind: modelData.m===win.mode && !win.refImage ? "soft" : "ghost"
                    bold: kind === "soft"
                    onClicked: { win.refImage=""; win.mode=modelData.m; win.refresh(); searchField.forceActiveFocus() }
                }
            }
        }
        Row {
            anchors.right: parent.right
            y: filters.y
            spacing: 5
            Text { visible: win.searching; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 12; color: "#858da3"
                text: win.refImage ? "按相似程度排序 · 最多 60 张" : win.mode === "text" ? "按文字匹配排序" : win.mode==="visual" ? "按画面相关性排序 · 最多 60 张" : (win.stats.literal||0)+" 张文字匹配 · "+Math.max(0,(win.stats.shown||0)-(win.stats.literal||0))+" 张画面推荐" }
            Btn {
                objectName: "restoreBatch"
                readonly property var batch: win.stats.batch || ({})
                visible: win.section === "deleted" && !win.searching && !!batch.token && batch.expiresAt > win.nowMs
                kind: "soft"; glyphName: "restore"; height: 34; fsize: 13
                text: "恢复上次批量删除的 " + (batch.count || 0) + " 张"
                tip: "只恢复这批表情，单独删除的表情留在回收站"
                onClicked: win.restoreBatch(batch.token)
            }
            Btn { visible: !win.searching && win.section!=="recent" && win.section!=="deleted"; id: sortBtn; glyphName: "sort"; text: win.sortLabel; fsize: 13; height:34; onClicked: sorts.open() }
            Btn { height: 34; glyphName: win.compact ? "grid" : "compact"; tip: win.compact ? "大图模式" : "紧凑模式"; onClicked: win.compact=!win.compact }
        }
        GridView {
            id: grid
            objectName: "grid"
            anchors.left: parent.left; anchors.right: parent.right
            anchors.rightMargin: -15
            anchors.top: filters.bottom; anchors.topMargin: 18; anchors.bottom: parent.bottom
            clip: true
            reuseItems: true
            boundsBehavior: Flickable.StopAtBounds
            readonly property int cols: Math.max(3,Math.floor(width / (win.compact ? 142 : 183)))
            cellWidth: Math.floor(width / cols)
            cellHeight: Math.round((cellWidth - 15) * .88) + 47
            cacheBuffer: 380
            model: cards
            ScrollBar.vertical: ScrollBar {
                id: galleryBar
                objectName: "galleryScrollBar"
                width: 9; policy: ScrollBar.AsNeeded
            }
            delegate: Item {
                required property var card
                width: grid.cellWidth; height: grid.cellHeight
                Tile {
                    width: parent.width - 15; height: parent.height - 14
                    card: parent.card; host: win
                    scrolling: galleryWheel.scrolling || grid.moving
                }
            }
        }
        GalleryWheel {
            id: galleryWheel
            objectName: "galleryWheel"
            view: grid
            enabled: !win.menus && !win.dragging && !galleryBar.pressed && !grid.dragging
        }
        Column {
            visible: grid.count === 0 && win.loaded
            anchors.centerIn: grid
            spacing: 16
            Rectangle { width: 74; height: 74; radius: 24; color: "#f0efff"; anchors.horizontalCenter: parent.horizontalCenter
                Glyph { anchors.centerIn: parent; side: 36; glyphName: win.searching ? "search" : "face"; ink: "#6456da" }
            }
            Text { anchors.horizontalCenter: parent.horizontalCenter; text: win.searching ? "没有找到匹配的表情" : win.section==="deleted" ? "回收站是空的" : win.section==="stars" ? "还没有星标表情" : win.section==="recent" ? "复制或拖出的表情会出现在这里" : win.section==="blank" ? "没有待写备注的表情" : "这里还没有表情"; font.pixelSize: 18; color: "#414961"; font.bold: true }
            Btn { anchors.horizontalCenter: parent.horizontalCenter; text: win.searching ? "清除搜索" : (win.stats.total || 0)>0 ? "查看全部表情" : "从 QQ 导入"; kind:"soft"
                  onClicked: if (win.searching) win.resetSearch(); else if (win.stats.total) win.navigate("all",""); else win.showQQ() }
        }
    }
    Recommendations { id: picks; host: win }
    Viewer { id: viewer; host: win }
    DropArea {
        id: dropLayer
        anchors.fill: parent
        enabled: !win.dragging && (!win.menus || imagePanel.opened)
        property bool match: imagePanel.visible || (drag.y < 156 && drag.x > sidebar.width)
        onEntered: function(e) { if (!e.hasUrls) e.accepted=false }
        onDropped: function(e) {
            if (!e.hasUrls) return
            let paths=[]
            for (let u of e.urls) paths.push(u.toString())
            api.drop(paths,match); e.acceptProposedAction()
        }
        Rectangle {
            visible: dropLayer.containsDrag
            anchors.fill: parent; anchors.margins: 10
            radius: 18; border.color: "#7869e3"; border.width: 2; color: "#e6f3f2ff"
            Text { anchors.centerIn: parent; text: dropLayer.match ? "松开鼠标，以图搜图" : "松开鼠标，导入表情\n拖到上方搜索框可查找相似图片"; horizontalAlignment: Text.AlignHCenter; lineHeight: 1.7; color: "#5646ce"; font.pixelSize: 20 }
        }
    }

    Popup {
        id: imports
        parent: Overlay.overlay; x: win.width-width-32; y: 73
        width: 203; height: choices.height+16; padding: 8; focus: true
        background: Rectangle { color:"white"; radius: 13; border.color: "#dcdfea" }
        Column {
            id: choices; width: parent.width
            Btn { width:parent.width; alignLeft:true; glyphName:"photo"; text:"选择图片"; onClicked: {imports.close(); api.choose("files")} }
            Btn { width:parent.width; alignLeft:true; glyphName:"folder"; text:"导入整个文件夹"; onClicked: {imports.close(); api.choose("folder")} }
            Btn { width:parent.width; alignLeft:true; glyphName:"paste"; text:"从剪贴板导入"; onClicked: {imports.close(); api.paste(false)} }
        }
    }
    Popup {
        id: sorts
        parent: Overlay.overlay; x: win.width-width-70; y: 198
        width: 154; height: sortList.height+16; padding: 8; focus:true
        background: Rectangle { color:"white"; radius: 13; border.color: "#dcdfea" }
        Column {
            id: sortList; width: parent.width
            Repeater {
                model: [{v:"latest",t:"最新表情"},{v:"old",t:"最早表情"},{v:"added",t:"最近导入"},{v:"uses",t:"常用优先"}]
                delegate: Btn { required property var modelData; width: sortList.width; text: modelData.t; kind: win.order === modelData.v ? "soft" : "ghost"
                    onClicked: {sorts.close(); win.order=modelData.v; win.refresh()} }
            }
        }
    }
    Popup {
        id: context
        parent: Overlay.overlay; width: 180; height: contextList.height+16; padding: 8; focus:true
        modal: true; dim: false
        background: Rectangle { color:"white"; radius: 13; border.color:"#dcdfea" }
        Column {
            id: contextList; width: parent.width
            Btn {width:parent.width; alignLeft:true; glyphName:"copy"; text:win.contextDoc.animated ? "复制动图" : "复制图片"; onClicked: {context.close();api.copy(win.contextDoc.key,false)} }
            Btn {width:parent.width; alignLeft:true; glyphName:"note"; text:"编辑备注和标签"; onClicked: {context.close();win.inspect(win.contextDoc.key,true)} }
            Btn {width:parent.width; alignLeft:true; glyphName:"scan"; text:"查找相似表情"; onClicked: {context.close();api.similar(win.contextDoc.key)} }
            Btn {width:parent.width; alignLeft:true; glyphName:"save"; text:"另存为"; onClicked: {context.close();api.export(win.contextDoc.key)} }
            Btn {width:parent.width; alignLeft:true; glyphName:"folder"; text:"复制原文件"; visible: !win.contextDoc.animated; onClicked: {context.close();api.copy(win.contextDoc.key,true)} }
            TrashButton {
                objectName: "trashMenu"; width: parent.width; alignLeft: true
                stickerKey: win.contextDoc.key || 0; removed: !!win.contextDoc.removed
                onCompleted: context.close()
            }
        }
    }
    Panel {
        id: qqPanel
        width: 476; height: 302 + accounts.height + (recoveryHint.visible ? 46 : 0)
        Column {
            x: 28; y: 26; width: parent.width - 56; spacing: 14
            Text { text: "从 QQ 导入"; font.pixelSize: 21; color: "#242a44"; font.bold: true }
            Text { text: win.sources.length ? "选择账号的本地个人表情目录。重复导入会自动去重。" : "没有找到本地个人表情目录，可手动选择文件夹。"; color: "#69738a"; font.pixelSize: 14 }
            ListView {
                id: accounts
                width: parent.width; height: Math.min(228,contentHeight)
                model: win.sources; spacing: 4; clip: true
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                delegate: Rectangle {
                    required property var modelData
                    required property int index
                    width: accounts.width - 10; height: 44; radius: 10
                    color: index===win.sourceIndex ? "#efeeff" : entryHover.hovered ? "#f6f7fb" : "transparent"
                    Text { x:12; anchors.verticalCenter:parent.verticalCenter; text:modelData.label; font.pixelSize:14; color:"#313851" }
                    Text { anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter:parent.verticalCenter; text:modelData.count+" 张原图"; color:"#6054c6"; font.pixelSize:13 }
                    HoverHandler {id: entryHover; cursorShape: Qt.PointingHandCursor }
                    TapHandler {onTapped: win.sourceIndex=index}
                }
            }
            CheckBox { id: includePreviews; checked:true; text:"缺少原图时，保留本地 PNG 预览"; font.pixelSize:14; height:32 }
            Text { id: recoveryHint; visible: win.stats.previews > 0; width: parent.width
                wrapMode: Text.Wrap; font.pixelSize: 13; color: "#594fbd"; lineHeight: 1.25
                text: "「补全动图」仅核对图库中已有的 " + (win.stats.previews || 0) + " 张预览，从本机各 QQ 个人表情目录查找原件，不导入其他表情。" }
            Text { width: parent.width; wrapMode: Text.Wrap; font.pixelSize:13; color:"#828ba1"; lineHeight:1.45; text: "只读取本机表情缓存，不读取聊天记录或改动 QQ 文件。会跳过回收站中的表情。已彻底删除的表情若仍在 QQ，可能重新导入。" }
        }
        Btn { objectName: "restoreAnimationBatch"; visible: recoveryHint.visible
            anchors.left: parent.left; anchors.bottom:parent.bottom; anchors.margins:24
            text: "补全动图"; glyphName: "sync"; kind: "soft"; enabled: !win.phase
            onClicked: {qqPanel.close(); api.recoverAnimations(0, false)} }
        Row {
            anchors.right: parent.right; anchors.bottom:parent.bottom; anchors.margins:24; spacing:10
            Btn { text:"取消"; onClicked:qqPanel.close() }
            Btn { text:win.sources.length ? "开始导入" : "选择文件夹"; kind:"primary"
                onClicked: {qqPanel.close(); if(win.sources.length) api.syncQQ(win.sourceIndex,includePreviews.checked); else api.choose("folder")} }
        }
        Btn { glyphName:"close"; anchors.right:parent.right; anchors.top:parent.top; anchors.margins:18; onClicked:qqPanel.close() }
    }
    Panel {
        id: imagePanel
        width: 480; height: 318
        Column {
            x: 28; y: 25; width: parent.width - 56; spacing: 17
            Text { text:"以图搜图"; font.pixelSize:21; font.bold:true; color:"#242a44" }
            Rectangle {
                width: parent.width; height: 153; radius:15; color: dropLayer.containsDrag ? "#e6e3ff" : "#f4f4ff"; border.color:"#dfdef8"
                Column { anchors.centerIn: parent; spacing: 10
                    Glyph { anchors.horizontalCenter:parent.horizontalCenter; glyphName:"photo"; side:32; ink:"#7566db" }
                    Text { anchors.horizontalCenter:parent.horizontalCenter; text:"把参考图片拖到这里"; font.pixelSize:16; font.bold:true; color:"#4b4385" }
                    Text { anchors.horizontalCenter:parent.horizontalCenter; text:"只用于查找相似表情，不会加入图库"; font.pixelSize:13; color:"#8585a2" }
                }
                HoverHandler { cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: api.choose("image") }
            }
            Row {
                spacing: 10; anchors.horizontalCenter: parent.horizontalCenter
                Btn { text:"粘贴图片"; kind:"line"; glyphName:"paste"; onClicked:win.pasteSearch() }
                Btn { text:"选择参考图片"; kind:"primary"; glyphName:"folder"; onClicked:api.choose("image") }
            }
        }
        Shortcut {sequence:"Ctrl+V"; enabled:imagePanel.opened; onActivated:win.pasteSearch()}
        Btn {glyphName:"close"; anchors.right:parent.right; anchors.top:parent.top; anchors.margins:18; onClicked:imagePanel.close()}
    }
    Panel {
        id: helpPanel
        width: 560; height: 552
        Column {
            x: 28; y: 25; width: parent.width - 56; spacing: 13
            Text { text:"使用帮助"; font.pixelSize:21; color:"#22273d"; font.bold:true }
            Repeater {
                model: [
                    ["搜索表情","按 Ctrl + F 搜索。综合搜索先列出文字命中，再推荐相关画面。仅搜文字会查找备注、标签、图中文字和文件名，多个词用空格分开。"],
                    ["描述画面或以图搜图",win.stats.visualReady === false ? "按 Ctrl + V 粘贴参考图可按颜色与轮廓检索。描述画面需安装模型，请按 models/README.md 中的步骤准备模型并重启。" : "输入「抱着枕头睡觉的猫」这类描述，或按 Ctrl + V 粘贴参考图。结果按相似度排序，最多推荐 60 张，动图按首帧检索。"],
                    ["整理和使用","按 Ctrl + R 随机推荐 6 张。点图片编辑备注和标签。可复制后粘贴或拖入 QQ。Ctrl + Shift + V 导入剪贴板图片。"],
                    ["删除和恢复","点删除后，5 秒内再点「确认删除」。1 小时内可在回收站恢复。关闭窗口后继续计时，到期清除本地副本和备注，不影响 QQ 收藏。"],
                    ["本地图库","共 " + (win.stats.total||0) + " 张，含 " + (win.stats.previews||0) + " 张预览、" + (win.stats.captions||0) + " 张已识别出文字。先恢复需要保留的表情，回收站清空后关闭窗口，备份整个图库文件夹。"]
                ]
                delegate: Column {
                    required property var modelData
                    spacing: 5; width: parent.width
                    Text { font.pixelSize:15; font.bold:true; color:"#464375"; text:parent.modelData[0] }
                    Text { font.pixelSize:14; color:"#606b82"; width:parent.width; wrapMode:Text.Wrap; lineHeight:1.35; text:parent.modelData[1] }
                }
            }
        }
        Row {
            anchors.left: parent.left; anchors.bottom:parent.bottom; anchors.margins:24; spacing:10
            Btn { text:"打开图库文件夹"; glyphName:"folder"; kind:"soft"; onClicked:api.folder() }
            Btn { text:"补全索引"; visible:!!win.stats.visualReady && win.stats.indexed < win.stats.total; enabled: !win.phase; onClicked:api.retry() }
        }
        Btn {
            objectName: "clearLibrary"; anchors.right: parent.right; anchors.bottom: parent.bottom
            anchors.margins: 24; text: "全部删除"; tint: "#69738a"; fsize: 13
            tip: win.phase ? "正在处理图片，请稍后再试" : "将本机图库的全部表情移入回收站"
            enabled: win.loaded && win.stats.total > 0 && !win.phase
            onClicked: {
                const plan = api.prepareClear()
                if (!plan.ticket) return
                helpPanel.close()
                clearPanel.show(plan)
            }
        }
        Btn {glyphName:"close"; anchors.right:parent.right; anchors.top:parent.top; anchors.margins:18; onClicked:helpPanel.close()}
    }
    ClearLibrary { id: clearPanel; host: win }
    Popup {
        id: toast
        property int undoKey: 0
        property string batch: ""
        readonly property bool canUndo: undoKey !== 0 || !!batch
        parent: Overlay.overlay
        z: 1000
        x: Math.round((win.width-width)/2)
        y: win.menus ? Math.max(8, (win.height-viewer.height)/2 + 64) : win.height-height-35
        horizontalPadding: 16; verticalPadding: canUndo ? 9 : 15
        closePolicy: Popup.NoAutoClose
        background: Rectangle { radius: 12; color: "#ee22263c" }
        contentItem: Row {
            spacing: 12
            Text { id: toastText; anchors.verticalCenter: parent.verticalCenter; color: "white"; font.pixelSize: 14 }
            Btn {
                objectName: "undoTrash"; visible: toast.canUndo
                height: 31; side: 15; text: "撤销"; glyphName: "restore"
                kind: "soft"; bold: true; rounding: 8; fsize: 13
                onClicked: toast.batch ? win.restoreBatch(toast.batch) : api.remove(toast.undoKey,false)
            }
        }
    }
    Timer {id:fade; interval:toast.canUndo ? 5000 : 2450; onTriggered:toast.close()}
}
