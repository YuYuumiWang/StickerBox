import QtQuick
Image {
    property string glyphName: ""
    property color ink: "#546077"
    property real side: 18
    width: side
    height: side
    source: glyphName ? "image://symbols/" + glyphName + "/" + ink.toString().slice(1) : ""
    smooth: true
    mipmap: true
}
