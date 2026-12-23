import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

// Widget nativo de Titan: reloj, fecha y monitor del sistema.
// Configurable desde «Centro de control → Widget de escritorio».
PanelWindow {
    id: win
    anchors { top: true; right: true }
    margins { top: Theme.topInset + 12; right: 26 }
    // Fondo translúcido para que el texto se lea sobre cualquier fondo de pantalla
    // (widget.json: "background": false lo quita, "background_opacity": 0-100)
    readonly property bool hasBg: val("background", true) !== false
    readonly property int pad: hasBg ? 18 : 0
    // ¿Texto claro? (según el color de la hora) → fondo oscuro; si no, fondo claro
    readonly property color ink: col("clock", "#ffffff")
    readonly property bool lightInk: (0.2126 * ink.r + 0.7152 * ink.g + 0.0722 * ink.b) > 0.5
    implicitWidth: intVal("width", 252) + 2 * pad
    implicitHeight: body.implicitHeight + 2 * pad
    visible: val("enabled", true) !== false
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.namespace: "titan-conky"
    WlrLayershell.layer: WlrLayer.Bottom

    property var st: ({})
    property var clock: null
    property var cfg: ({})
    signal bellClicked()
    readonly property var defaultMetrics: ["cpu", "ram", "disk", "net", "battery", "temp", "top"]

    function val(key, fallback) {
        var v = cfg[key]
        return (v === undefined || v === null) ? fallback : v
    }
    function intVal(key, fallback) {
        var v = parseInt(val(key, fallback))
        return isNaN(v) ? fallback : v
    }
    function col(key, fallback) {
        var cs = cfg.colors || ({})
        return cs[key] || fallback
    }
    readonly property var metricsList: {
        var m = val("metrics", defaultMetrics)
        if (!Array.isArray(m)) return defaultMetrics
        var out = []
        for (var i = 0; i < m.length; ++i) {
            if (defaultMetrics.indexOf(m[i]) >= 0 && out.indexOf(m[i]) < 0)
                out.push(m[i])
        }
        return out
    }
    function metricAvailable(k) {
        if (k === "battery") return !!st.has_bat
        if (k === "temp") return !!st.has_temp
        return true
    }
    function metricTitle(k) {
        switch (k) {
        case "cpu": return "CPU"
        case "ram": return "RAM"
        case "disk": return "Disco"
        case "net": return "Red"
        case "battery": return "Batería"
        case "temp": return "Temperatura"
        case "top": return "Top"
        }
        return k
    }
    function metricHasBar(k) {
        return k === "cpu" || k === "ram" || k === "disk" || k === "battery"
    }
    function metricValue(k) {
        switch (k) {
        case "cpu": return st.cpu || 0
        case "ram": return st.mem_pct || 0
        case "disk": return st.disk_pct || 0
        case "battery": return st.bat_pct || 0
        }
        return 0
    }
    function metricText(k) {
        switch (k) {
        case "cpu": return (st.cpu !== undefined ? Math.round(st.cpu) : "--") + " %"
        case "ram": return (st.mem_text || "--") + " · " + (st.mem_pct !== undefined ? st.mem_pct : "--") + "%"
        case "disk": return (st.disk_text || "--") + " · " + (st.disk_pct !== undefined ? st.disk_pct : "--") + "%"
        case "net": return "↓ " + (st.down || "0") + " · ↑ " + (st.up || "0") + " KiB/s"
        case "battery": return (st.bat_pct !== undefined ? st.bat_pct : "--") + "%"
        case "temp": return (st.temp !== undefined ? st.temp : "--") + " °C"
        case "top": return (st.top_name || "--") + " · " + (st.top_cpu !== undefined ? st.top_cpu : "--") + "%"
        }
        return "--"
    }

    FileView {
        path: Quickshell.env("HOME") + "/.config/qt-shell/widget.json"
        watchChanges: true
        atomicWrites: true
        printErrors: false
        onFileChanged: reload()
        onLoaded: {
            try {
                var d = JSON.parse(text())
                if (d && typeof d === "object") win.cfg = d
            } catch (e) { console.warn("widget.json no válido:", e) }
        }
    }

    Process {
        id: statsProc
        command: ["/usr/bin/python3", Quickshell.env("HOME") + "/.local/share/qt-desktop/bin/titan-stats"]
        running: true
        stdout: SplitParser {
            onRead: line => {
                try {
                    var d = JSON.parse(line)
                    if (d && typeof d === "object") win.st = d
                } catch (e) { }
            }
        }
        onExited: retry.restart()
    }
    Timer {
        id: retry
        interval: 1500
        onTriggered: statsProc.running = true
    }
    SystemClock {
        id: sysclock
        precision: SystemClock.Minutes
    }
    Timer {
        interval: 15000
        running: true
        repeat: true
        triggeredOnStart: true
        onTriggered: win.clock = sysclock.date
    }
    Connections {
        target: sysclock
        function onDateChanged() { win.clock = sysclock.date }
    }

    component Metric: Column {
        id: metric
        property string title
        property color dotColor
        property string valueText
        property real value: 0
        property color barColor
        property bool showBar: true
        property int titleSize: 11
        property int valueSize: 12
        property int barHeight: 10
        spacing: 5
        Item {
            width: parent.width
            height: Math.max(metric.titleSize, metric.valueSize) + 10
            Rectangle {
                width: Math.max(8, metric.barHeight)
                height: Math.max(8, metric.barHeight)
                radius: width / 2
                color: metric.dotColor
                anchors.verticalCenter: parent.verticalCenter
            }
            Txt {
                anchors { left: parent.left; leftMargin: Math.max(14, metric.barHeight + 7); verticalCenter: parent.verticalCenter }
                text: metric.title
                font.pixelSize: metric.titleSize
                font.weight: Font.Normal
                color: win.col("title", "#8fa3bf")
            }
            Txt {
                anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                text: metric.valueText
                font.pixelSize: metric.valueSize
                font.weight: Font.Normal
                color: win.col("value", "#eef4ff")
            }
        }
        Rectangle {
            visible: metric.showBar
            width: parent.width
            height: metric.barHeight
            radius: height / 2
            color: win.lightInk ? Qt.rgba(1, 1, 1, 0.13) : Qt.rgba(0, 0, 0, 0.10)
            Rectangle {
                width: parent.width * Math.max(0, Math.min(1, (metric.value || 0) / 100.0))
                height: parent.height
                radius: height / 2
                color: metric.barColor
            }
        }
    }

    Rectangle {
        anchors.fill: parent
        visible: win.hasBg
        radius: 20
        readonly property real alpha: Math.max(0, Math.min(100, win.intVal("background_opacity", 55))) / 100
        color: win.lightInk ? Qt.rgba(0.07, 0.08, 0.10, alpha) : Qt.rgba(0.98, 0.98, 0.99, alpha)
        border.color: win.lightInk ? Qt.rgba(1, 1, 1, 0.10) : Qt.rgba(0, 0, 0, 0.08)
        border.width: 1
    }

    Column {
        id: body
        x: win.pad
        y: win.pad
        width: parent.width - 2 * win.pad
        spacing: win.intVal("spacing", 15)

        Item {
            width: parent.width
            height: Math.max(20, Math.round(win.intVal("time_size", 32) * 1.32))
            visible: win.val("show_time", true) !== false || win.val("show_title", true) !== false
            Txt {
                anchors.left: parent.left
                anchors.verticalCenter: parent.verticalCenter
                visible: win.val("show_time", true) !== false
                text: win.clock ? Qt.locale().toString(win.clock, win.val("time_format", "HH:mm")) : ""
                font.pixelSize: win.intVal("time_size", 32)
                color: win.col("clock", "#ffffff")
                font.weight: Font.Normal
            }
            Txt {
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                visible: win.val("show_title", true) !== false
                text: "TITAN"
                font.pixelSize: 19
                color: win.col("clock", "#ffffff")
                font.weight: Font.Normal
            }
        }
        Txt {
            visible: win.val("show_date", true) !== false
            text: win.clock ? Qt.locale().toString(win.clock, win.val("date_format", "dddd, d MMMM")) : ""
            font.pixelSize: win.intVal("date_size", 17)
            color: win.col("date", "#b9c8e0")
            font.weight: Font.Normal
        }

        Item {
            id: notifItem
            width: body.width
            height: Math.max(30, notifCol.implicitHeight + 12)
            visible: win.val("show_notifications", true) !== false

            Rectangle {
                anchors.fill: parent
                radius: 12
                color: notifMouse.containsMouse ? Qt.rgba(1, 1, 1, 0.13) : Qt.rgba(1, 1, 1, 0.0)
                border.color: notifMouse.containsMouse ? Qt.rgba(1, 1, 1, 0.14) : "transparent"
                Behavior on color { ColorAnimation { duration: 120 } }
            }
            Row {
                id: notifCol
                anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 6; rightMargin: 6 }
                spacing: 8
                Item {
                    width: 28; height: 28
                    anchors.verticalCenter: parent.verticalCenter
                    Glyph {
                        id: bellGlyph
                        name: Notifs.quiet ? "notifications-disabled-symbolic"
                              : (Notifs.unread > 0 ? "notification-new-symbolic" : "notifications-symbolic")
                        tint: (Notifs.unread > 0 && !Notifs.quiet) ? Theme.accent
                              : win.col("notif", win.col("value", "#ffffff"))
                        implicitSize: 20
                        anchors.centerIn: parent
                    }
                    Rectangle {
                        id: badge
                        visible: Notifs.unread > 0
                        width: Math.max(16, badgeTxt.implicitWidth + 8)
                        height: 16
                        radius: 8
                        color: Theme.accent
                        anchors.horizontalCenter: parent.horizontalCenter
                        anchors.verticalCenter: parent.verticalCenter
                        anchors.horizontalCenterOffset: 10
                        anchors.verticalCenterOffset: -8
                        z: 2
                        Txt {
                            id: badgeTxt
                            anchors.centerIn: parent
                            text: Notifs.unread > 9 ? "9+" : String(Notifs.unread)
                            color: "#ffffff"
                            font.pixelSize: 9
                            font.weight: Font.Normal
                        }
                    }
                }
                Column {
                    spacing: 1
                    width: parent.width - 44
                    anchors.verticalCenter: parent.verticalCenter
                    Txt {
                        width: parent.width
                        text: Notifs.unread > 0
                              ? (Notifs.unread === 1 ? "1 notificación nueva" : Notifs.unread + " notificaciones nuevas")
                              : "Notificaciones"
                        font.pixelSize: win.intVal("value_size", 12)
                        font.weight: Font.Normal
                        color: (Notifs.unread > 0 && !Notifs.quiet) ? Theme.accent
                               : win.col("notif", win.col("title", "#ffffff"))
                        elide: Text.ElideRight
                    }
                    Txt {
                        visible: Notifs.unread > 0 && Notifs.latestTitle.length > 0
                        width: parent.width
                        text: Notifs.latestTitle
                        font.pixelSize: win.intVal("metric_size", 11)
                        font.weight: Font.Normal
                        color: win.col("notif_dim", win.col("date", "#ffffff"))
                        elide: Text.ElideRight
                    }
                }
            }
            MouseArea {
                id: notifMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: win.bellClicked()
            }
            SequentialAnimation {
                id: bellShake
                NumberAnimation { target: bellGlyph; property: "rotation"; from: 0; to: -12; duration: 70 }
                NumberAnimation { target: bellGlyph; property: "rotation"; from: -12; to: 12; duration: 90 }
                NumberAnimation { target: bellGlyph; property: "rotation"; from: 12; to: -8; duration: 80 }
                NumberAnimation { target: bellGlyph; property: "rotation"; from: -8; to: 8; duration: 80 }
                NumberAnimation { target: bellGlyph; property: "rotation"; from: 8; to: 0; duration: 90 }
            }
            Connections {
                target: Notifs
                function onUnreadChanged() { if (Notifs.unread > 0) bellShake.restart() }
            }
        }

        Repeater {
            model: win.metricsList
            delegate: Metric {
                required property string modelData
                visible: win.metricAvailable(modelData)
                width: body.width
                title: win.metricTitle(modelData)
                dotColor: win.col(modelData, "#8fa3bf")
                barColor: win.col(modelData, "#8fa3bf")
                value: win.metricValue(modelData)
                valueText: win.metricText(modelData)
                showBar: win.metricHasBar(modelData)
                titleSize: win.intVal("metric_size", 11)
                valueSize: win.intVal("value_size", 12)
                barHeight: win.intVal("bar_height", 10)
            }
        }
    }
}
