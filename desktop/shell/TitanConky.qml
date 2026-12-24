import QtQuick
import QtQuick.Effects
import QtQuick.Shapes
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

// Widget nativo de Titan: reloj, fecha y monitor del sistema.
// Configurable desde «Centro de control → Widget de escritorio».
PanelWindow {
    id: win
    anchors { top: true; right: true }
    margins { top: Theme.topInset + 12; right: 26 }
    // Por defecto sin recuadro (como el widget original): el texto lleva una sombra suave
    // para leerse sobre cualquier fondo. widget.json: "background": true pone un recuadro
    // translúcido ("background_opacity": 0-100).
    readonly property bool hasBg: val("background", false) === true
    readonly property int pad: hasBg ? 20 : 8
    // ¿Texto claro? (según el color de la hora) → sombra/recuadro oscuros; si no, claros
    readonly property color ink: col("clock", "#ffffff")
    readonly property bool lightInk: (0.2126 * ink.r + 0.7152 * ink.g + 0.0722 * ink.b) > 0.5
    readonly property color faint: lightInk ? Qt.rgba(1, 1, 1, 0.16) : Qt.rgba(0, 0, 0, 0.12)
    implicitWidth: intVal("width", 252) + 2 * pad
    implicitHeight: body.implicitHeight + 2 * pad
    property bool listo: true      // falso mientras carga el escritorio
    visible: listo && val("enabled", true) !== false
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
    readonly property var ringMetrics: metricsList.filter(k => metricHasBar(k) && metricAvailable(k))
    readonly property var rowMetrics: metricsList.filter(k => !metricHasBar(k) && metricAvailable(k))
    function ringSub(k) {
        switch (k) {
        case "cpu": return st.temp !== undefined && metricsList.indexOf("temp") < 0 ? st.temp + " °C" : ""
        case "ram": return st.mem_text ? String(st.mem_text).split("/")[0].trim() : ""
        case "disk": return st.disk_text ? String(st.disk_text).split("/")[0].trim() : ""
        case "battery": return st.bat_plugged ? "Cargando" : ""
        }
        return ""
    }
    function rowText(k) {
        switch (k) {
        case "net": return "↓ " + (st.down || "0") + "   ↑ " + (st.up || "0") + " KiB/s"
        case "temp": return (st.temp !== undefined ? st.temp : "--") + " °C"
        case "top": return (st.top_name || "--") + "  " + (st.top_cpu !== undefined ? st.top_cpu : "--") + " %"
        }
        return metricText(k)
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
        // Diseño fijo de Titan: se lee del propio shell, no de la configuración del usuario
        path: Quickshell.shellPath("widget.json")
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
        command: ["/usr/libexec/titan-stats"]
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

    // Anillo de progreso con el porcentaje dentro
    component Ring: Column {
        id: ring
        property string title
        property string sub
        property real value: 0
        property color ringColor
        property int size: 64
        spacing: 4
        Behavior on value { NumberAnimation { duration: 700; easing.type: Easing.OutCubic } }
        Item {
            id: dial
            width: ring.size
            height: ring.size
            anchors.horizontalCenter: parent.horizontalCenter
            // Grosor del anillo según «Grosor de las barras» del Centro de control
            readonly property real thick: Math.max(3, Math.min(ring.size * 0.2, win.intVal("bar_height", 10) * 0.65))
            Shape {
                anchors.fill: parent
                preferredRendererType: Shape.CurveRenderer
                ShapePath {
                    strokeColor: win.faint
                    strokeWidth: dial.thick
                    fillColor: "transparent"
                    capStyle: ShapePath.RoundCap
                    PathAngleArc {
                        centerX: ring.size / 2; centerY: ring.size / 2
                        radiusX: (ring.size - dial.thick) / 2; radiusY: radiusX
                        startAngle: 0; sweepAngle: 360
                    }
                }
                ShapePath {
                    strokeColor: ring.ringColor
                    strokeWidth: dial.thick
                    fillColor: "transparent"
                    capStyle: ShapePath.RoundCap
                    PathAngleArc {
                        centerX: ring.size / 2; centerY: ring.size / 2
                        radiusX: (ring.size - dial.thick) / 2; radiusY: radiusX
                        startAngle: -90
                        sweepAngle: 360 * Math.max(0.005, Math.min(1, ring.value / 100))
                    }
                }
            }
            Txt {
                anchors.centerIn: parent
                text: Math.round(ring.value) + "%"
                font.pixelSize: Math.round(ring.size * 0.24)
                font.weight: Font.DemiBold
                color: win.col("value", "#ffffff")
            }
        }
        Txt {
            anchors.horizontalCenter: parent.horizontalCenter
            text: ring.title
            font.pixelSize: win.intVal("metric_size", 11)
            color: win.col("title", "#ffffff")
            opacity: 0.85
        }
        Txt {
            anchors.horizontalCenter: parent.horizontalCenter
            visible: ring.sub.length > 0
            text: ring.sub
            font.pixelSize: Math.max(9, win.intVal("metric_size", 11) - 1)
            color: win.col("date", "#ffffff")
            opacity: 0.6
        }
    }

    // Fila compacta: punto de color, nombre y valor
    component Row2: Item {
        id: row2
        property string title
        property string valueText
        property color dotColor
        height: Math.max(win.intVal("metric_size", 11), win.intVal("value_size", 12)) + 8
        Rectangle {
            width: 7; height: 7; radius: 3.5
            color: row2.dotColor
            anchors.verticalCenter: parent.verticalCenter
        }
        Txt {
            anchors { left: parent.left; leftMargin: 15; verticalCenter: parent.verticalCenter }
            text: row2.title
            font.pixelSize: win.intVal("metric_size", 11)
            color: win.col("title", "#ffffff")
            opacity: 0.85
        }
        Txt {
            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
            width: Math.min(implicitWidth, parent.width * 0.68)
            horizontalAlignment: Text.AlignRight
            elide: Text.ElideRight
            text: row2.valueText
            font.pixelSize: win.intVal("value_size", 12)
            color: win.col("value", "#ffffff")
        }
    }

    Rectangle {
        anchors.fill: parent
        visible: win.hasBg
        radius: 22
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
        // Sombra suave para leer el texto sin recuadro sobre fondos claros u oscuros
        layer.enabled: !win.hasBg
        layer.effect: MultiEffect {
            shadowEnabled: true
            shadowBlur: 0.45
            shadowVerticalOffset: 1
            shadowHorizontalOffset: 0
            shadowColor: win.lightInk ? Qt.rgba(0, 0, 0, 0.75) : Qt.rgba(1, 1, 1, 0.8)
        }

        // Reloj grande y fino, fecha debajo y la marca discreta arriba a la derecha
        Item {
            width: parent.width
            visible: win.val("show_time", true) !== false || win.val("show_date", true) !== false
            height: clockCol.implicitHeight
            Column {
                id: clockCol
                spacing: -2
                Txt {
                    visible: win.val("show_time", true) !== false
                    text: win.clock ? Qt.locale().toString(win.clock, win.val("time_format", "HH:mm")) : ""
                    font.pixelSize: win.intVal("time_size", 52)
                    font.weight: Font.Light
                    color: win.col("clock", "#ffffff")
                }
                Txt {
                    visible: win.val("show_date", true) !== false
                    text: {
                        if (!win.clock) return ""
                        var t = Qt.locale().toString(win.clock, win.val("date_format", "dddd, d MMMM"))
                        return t.charAt(0).toUpperCase() + t.slice(1)
                    }
                    font.pixelSize: win.intVal("date_size", 16)
                    color: win.col("date", "#ffffff")
                    opacity: 0.85
                }
            }
            Txt {
                anchors { right: parent.right; top: parent.top; topMargin: 10 }
                visible: win.val("show_title", true) !== false
                text: "TITAN"
                font.pixelSize: 11
                font.weight: Font.DemiBold
                font.letterSpacing: 3.5
                color: win.col("clock", "#ffffff")
                opacity: 0.55
            }
        }

        // CPU, RAM, disco y batería como anillos
        Row {
            id: rings
            visible: win.ringMetrics.length > 0
            width: parent.width
            readonly property int n: Math.max(1, win.ringMetrics.length)
            readonly property int ringSize: Math.min(70, Math.floor((width - (n - 1) * 10) / n) - 4)
            spacing: n > 1 ? Math.floor((width - n * ringSize) / (n - 1)) : 0
            Repeater {
                model: win.ringMetrics
                delegate: Ring {
                    required property string modelData
                    size: rings.ringSize
                    title: win.metricTitle(modelData)
                    sub: win.ringSub(modelData)
                    value: win.metricValue(modelData)
                    ringColor: win.col(modelData, "#8fa3bf")
                }
            }
        }

        Rectangle {
            visible: win.rowMetrics.length > 0 && win.ringMetrics.length > 0
            width: parent.width
            height: 1
            color: win.faint
        }

        // Red, temperatura, proceso con más CPU y móvil conectado en filas compactas
        Column {
            visible: win.rowMetrics.length > 0 || Movil.conectado
            width: parent.width
            spacing: 2
            Repeater {
                model: win.rowMetrics
                delegate: Row2 {
                    required property string modelData
                    width: parent.width
                    title: win.metricTitle(modelData)
                    valueText: win.rowText(modelData)
                    dotColor: win.col(modelData, "#8fa3bf")
                }
            }
            Row2 {
                visible: Movil.conectado
                width: parent.width
                title: "Móvil"
                valueText: Movil.resumen + (Movil.cargando ? " · cargando" : "")
                dotColor: "#8fa3bf"
            }
        }

        Rectangle {
            visible: notifItem.visible
            width: parent.width
            height: 1
            color: win.faint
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
                        tint: win.col("notif", win.col("value", "#ffffff"))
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
                        color: win.col("notif", win.col("value", "#ffffff"))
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

    }
}
