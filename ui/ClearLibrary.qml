import QtQuick
import QtQuick.Controls.Basic

Panel {
    id: box
    objectName: "clearLibraryDialog"
    required property var host
    property var plan: ({})
    width: 492
    height: body.implicitHeight + 52
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside

    function show(snapshot) {
        plan = snapshot
        amount.clear()
        open()
    }
    onOpened: amount.forceActiveFocus()
    onAboutToHide: {
        if (plan.ticket) api.cancelClear(plan.ticket)
        amount.clear()
        plan = ({})
    }
    Timer {
        interval: 120000
        running: box.visible
        onTriggered: {
            box.close()
            box.host.say("确认已超时，未删除任何表情")
        }
    }

    Column {
        id: body
        x: 26; y: 26; width: parent.width - 52; spacing: 18
        Item {
            width: parent.width; height: 42
            Rectangle {
                width: 42; height: 42; radius: 13; color: "#fff0f2"
                Glyph { anchors.centerIn: parent; glyphName: "trash"; ink: "#b4394b"; side: 21 }
            }
            Text {
                x: 55; anchors.verticalCenter: parent.verticalCenter
                text: "全部删除"; color: "#22273d"; font.pixelSize: 21; font.bold: true
            }
            Btn {
                objectName: "closeClear"; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                glyphName: "close"; tip: "取消"; Accessible.name: tip; onClicked: box.close()
            }
        }
        Text {
            objectName: "clearScope"; width: parent.width; wrapMode: Text.Wrap
            font.pixelSize: 15; color: "#323950"; lineHeight: 1.35
            text: "将整个图库的 " + (box.plan.total || 0) + " 张表情移入回收站，其中有 "
                  + (box.plan.stars || 0) + " 张星标。当前搜索和筛选不会缩小删除范围。"
        }
        Rectangle {
            width: parent.width; height: detail.implicitHeight + 26
            color: "#f5f6fb"; radius: 12
            Column {
                id: detail
                x: 14; y: 13; width: parent.width - 28; spacing: 6
                Text {
                    width: parent.width; wrapMode: Text.Wrap; lineHeight: 1.3
                    font.pixelSize: 14; font.bold: true; color: "#463e96"
                    text: "1 小时内可整批恢复，到期后自动彻底删除。"
                }
                Text {
                    width: parent.width; wrapMode: Text.Wrap; lineHeight: 1.35
                    font.pixelSize: 13; color: "#555e76"
                    text: "回收站里已有表情的倒计时不变。QQ 收藏、源文件和旧备份不受影响。手机导入后续同步包时可能同步删除。请勿将自用目录发给他人。"
                }
            }
        }
        Column {
            width: parent.width; spacing: 8
            Text {
                id: instruction
                text: "请输入 " + (box.plan.total || 0) + "，确认删除全部表情"
                font.pixelSize: 14; font.bold: true; color: "#343b52"
            }
            TextField {
                id: amount
                objectName: "clearCount"
                width: parent.width; height: 44
                Accessible.name: instruction.text
                placeholderText: "输入上方数字"; placeholderTextColor: "#8991a7"
                leftPadding: 12; color: "#252b42"; font.pixelSize: 16; selectByMouse: true
                inputMethodHints: Qt.ImhDigitsOnly
                maximumLength: 12
                validator: RegularExpressionValidator { regularExpression: /[0-9]*/ }
                background: Rectangle {
                    color: "#fcfcff"; radius: 10
                    border.color: amount.activeFocus ? "#7b71ea" : "#dee2eb"
                }
            }
        }
        Row {
            anchors.right: parent.right; spacing: 10
            Btn {
                objectName: "cancelClear"; kind: "line"; text: "取消"
                width: 86; height: 39; onClicked: box.close()
            }
            Btn {
                objectName: "confirmClear"; kind: "danger"; height: 39
                text: "确认全部删除"; glyphName: "trash"; bold: true
                tint: enabled ? "#ffffff" : "#953546"
                fill: enabled ? "#be384d" : "#f7d5da"
                enabled: !!box.plan.ticket && !box.host.phase && amount.text === String(box.plan.total)
                onClicked: {
                    const count = box.plan.total
                    const token = api.clearLibrary(box.plan.ticket, amount.text)
                    box.close()
                    if (token) {
                        box.host.navigate("all", "")
                        box.host.say("已将 " + count + " 张表情移入回收站，1 小时内可恢复", 0, token)
                    }
                }
            }
        }
    }
}
