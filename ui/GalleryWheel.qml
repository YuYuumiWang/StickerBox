import QtQuick

// Keep wheel input local to the grid. Touch gestures, dragging and the
// scrollbar still belong to the view.
MouseArea {
    id: wheel
    required property GridView view
    anchors.fill: view
    scrollGestureEnabled: false
    acceptedButtons: scrolling ? Qt.AllButtons : Qt.NoButton
    readonly property bool scrolling: glide.running
    property real destination: 0
    property double previousTime: 0
    property int direction: 0

    function stop() {
        glide.stop()
        direction = 0
    }

    function bounded(y) {
        const start = view.originY
        const end = start + Math.max(0, view.contentHeight - view.height)
        return Math.max(start, Math.min(y, end))
    }

    // Freeze the current tile before the press reaches its actual control.
    onPressed: mouse => {
        stop()
        mouse.accepted = false
    }
    onWheel: event => {
        const pixels = event.pixelDelta.y
        const ticks = -event.angleDelta.y / 120
        if (!ticks && !pixels) {
            event.accepted = false
            return
        }
        event.accepted = true
        view.cancelFlick()
        if (pixels) {
            stop()
            view.contentY = bounded(view.contentY - pixels)
            return
        }

        const now = Date.now()
        const sign = Math.sign(ticks)
        const count = Math.abs(ticks)
        const same = direction === sign
        const gap = now - previousTime
        const lines = Qt.styleHints.wheelScrollLines
        // Three system lines correspond to half a row. Keep fractional
        // detents linear. A fast series can double the step, up to a page.
        const step = lines < 0 ? view.height : Math.min(view.height, lines * view.cellHeight / 6)
        const boost = same && gap >= 0 && count >= 1
            ? Math.max(0, Math.min(1, (150 - gap) / 110)) : 0
        const extra = Math.max(0, count - 1) + boost
        const distance = count * step + extra * Math.min(step, view.height - step)

        // Accumulate the unfinished distance, even for a burst in one frame.
        // Changing direction immediately discards the old destination.
        const start = scrolling && same ? destination : view.contentY
        destination = bounded(start + sign * distance)
        previousTime = now
        direction = sign
        if (Math.abs(destination - view.contentY) < 1) {
            glide.stop()
            view.contentY = destination
        } else {
            glide.remaining = 0.115
            if (!scrolling) glide.start()
        }
    }

    FrameAnimation {
        id: glide
        property real remaining
        onTriggered: {
            // Ease out over the remaining time without restarting the frame
            // clock for each new event. Fast wheels can report at > 100 Hz.
            const left = wheel.destination - wheel.view.contentY
            if (frameTime >= remaining || Math.abs(left) < 0.5) {
                wheel.view.contentY = wheel.destination
                stop()
            } else {
                wheel.view.contentY += left * (1 - Math.pow(1 - frameTime / remaining, 3))
                remaining -= frameTime
            }
        }
    }

    onEnabledChanged: if (!enabled) stop()
    onWidthChanged: stop()
    onHeightChanged: stop()
    Connections {
        target: wheel.view
        function onMovementStarted() { wheel.stop() }
        function onContentHeightChanged() { wheel.stop() }
    }
    Connections {
        target: wheel.view.model
        function onModelAboutToBeReset() { wheel.stop() }
    }
}
