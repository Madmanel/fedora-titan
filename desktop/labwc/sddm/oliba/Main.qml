import QtQuick
import QtQuick.Effects

// Pantalla de inicio de Oliba (SDDM). Mismo diseño que la pantalla de bloqueo.
// SDDM aporta: sddm, userModel, sessionModel, keyboard, config
Item {
    id: root
    width: 1366; height: 768
    focus: true

    readonly property bool dark: String(config.modo || "claro") === "oscuro"
    readonly property string mode: dark ? "oscuro" : "claro"
    readonly property color accent: String(config.acento || "#007aff").replace(/"/g, "")
    readonly property color textColor: dark ? "#f5f5f7" : "#1d1d1f"
    readonly property color dim: dark ? "#a1a1a6" : "#6e6e73"
    readonly property color card: dark ? "#26262a" : "#ffffff"
    readonly property color line: dark ? Qt.rgba(1, 1, 1, 0.14) : Qt.rgba(0, 0, 0, 0.10)
    readonly property color hover: dark ? Qt.rgba(1, 1, 1, 0.14) : Qt.rgba(0, 0, 0, 0.07)

    property int user: 0
    property int session: 0
    property string error: ""
    property bool busy: false
    property bool caps: false
    property bool reveal: false
    property date now: new Date()
    // El idioma del sistema, si es uno de los del escritorio
    readonly property var idioma: ["ca", "en"].indexOf(Qt.locale().name.substring(0, 2)) < 0 ? Qt.locale("es_ES") : Qt.locale()

    function login() {
        if (busy || !users.count) return
        busy = true; error = ""
        sddm.login(users.itemAt(user).login, input.text, session)
    }

    Repeater { id: users; model: userModel
        Item { property string login: model.name; property string shown: model.name } }
    Repeater { id: sessions; model: sessionModel
        Item { property string shown: model.name } }
    Component.onCompleted: {
        for (var i = 0; i < users.count; ++i) if (users.itemAt(i).login === userModel.lastUser) user = i
        session = Math.max(0, Math.min(sessionModel.lastIndex, sessions.count - 1))
        input.forceActiveFocus()
    }
    Connections {
        target: sddm
        function onLoginFailed() { root.busy = false; input.text = ""; root.error = "Contraseña incorrecta"; shake.restart(); input.forceActiveFocus() }
        function onLoginSucceeded() { root.error = ""; fade.start(); velo.visto = false }
    }
    Timer { interval: 1000; running: true; repeat: true
        onTriggered: { var d = new Date(); if (d.getMinutes() !== root.now.getMinutes()) root.now = d } }

    component Label: Text {
        color: root.textColor
        font.family: "Adwaita Sans"; font.pixelSize: 14; font.weight: Font.Normal
        elide: Text.ElideRight; textFormat: Text.PlainText
    }
    component Icon: Image {
        property string name
        width: 20; height: 20; sourceSize: Qt.size(40, 40)
        source: "iconos/" + name + "-" + root.mode + ".svg"
    }
    // Mancha difusa detrás de cada grupo de textos: se leen sobre cualquier parte del fondo
    component Mancha: RectangularShadow {
        anchors { fill: parent; margins: -26 }
        radius: 60; blur: 110
        color: root.dark ? Qt.rgba(0, 0, 0, 0.45) : Qt.rgba(1, 1, 1, 0.58)
    }
    component PowerButton: Rectangle {
        id: button
        property string icon
        property string label
        signal clicked()
        width: 44; height: 44; radius: 22
        color: area.containsMouse ? root.hover : "transparent"
        Behavior on color { ColorAnimation { duration: 120 } }
        Icon { anchors.centerIn: parent; name: button.icon }
        Label { anchors { bottom: parent.top; bottomMargin: 6; horizontalCenter: parent.horizontalCenter }
                text: button.label; font.pixelSize: 12; font.weight: Font.Normal
                opacity: area.containsMouse ? 1 : 0; Behavior on opacity { NumberAnimation { duration: 120 } } }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; onClicked: button.clicked() }
    }

    Rectangle { anchors.fill: parent; color: root.dark ? "#16161a" : "#e9ecf5" }
    Image { id: fondo; anchors.fill: parent; fillMode: Image.PreserveAspectCrop; source: "fondo-" + root.mode + ".png" }
    Rectangle { anchors.fill: parent; color: root.dark ? "#66000000" : "#33ffffff" }

    Item {
        id: content
        anchors.fill: parent
        NumberAnimation { id: fade; target: content; property: "opacity"; to: 0; duration: 180 }

        Mancha { anchors.fill: reloj; opacity: 0.7 }
        Column {
            id: reloj
            anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: parent.height * 0.16 }
            spacing: 2
            Label { anchors.horizontalCenter: parent.horizontalCenter; text: Qt.formatTime(root.now, "HH:mm")
                    font.pixelSize: 92; font.weight: Font.Normal; color: root.textColor }
            Label { anchors.horizontalCenter: parent.horizontalCenter; text: root.idioma.toString(root.now, "dddd, d 'de' MMMM")
                    font.pixelSize: 19; font.weight: Font.Normal; color: root.textColor }
        }

        Mancha { anchors.fill: acceso }
        Column {
            id: acceso
            anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: parent.height * 0.50 }
            spacing: 12
            Rectangle {
                anchors.horizontalCenter: parent.horizontalCenter
                width: 72; height: 72; radius: 36; color: root.accent
                Label { anchors.centerIn: parent; color: "#ffffff"; font.pixelSize: 32; font.weight: Font.Normal
                        text: name.text.charAt(0).toUpperCase() }
            }
            Label {
                id: name
                anchors.horizontalCenter: parent.horizontalCenter
                text: users.count > root.user ? users.itemAt(root.user).shown : ""
                font.pixelSize: 17; font.weight: Font.Normal; color: root.textColor
                MouseArea { anchors.fill: parent; enabled: users.count > 1   // con varios usuarios, un clic pasa al siguiente
                    onClicked: { root.user = (root.user + 1) % users.count; input.text = ""; root.error = ""; input.forceActiveFocus() } }
            }
            Rectangle {
                width: 320; height: 46; radius: 23
                color: root.card
                border.width: root.error ? 2 : 1
                border.color: root.error ? "#e5484d" : root.line
                transform: Translate { id: move }
                SequentialAnimation {
                    id: shake
                    NumberAnimation { target: move; property: "x"; to: 10; duration: 50 }
                    NumberAnimation { target: move; property: "x"; to: -10; duration: 80 }
                    NumberAnimation { target: move; property: "x"; to: 0; duration: 50 }
                }
                TextInput {
                    id: input
                    objectName: "password"
                    anchors { left: parent.left; leftMargin: 20; right: eye.left; rightMargin: 6; verticalCenter: parent.verticalCenter }
                    focus: true
                    readOnly: root.busy
                    color: root.textColor; selectionColor: root.accent
                    font.family: "Adwaita Sans"; font.pixelSize: 16
                    clip: true
                    echoMode: root.reveal ? TextInput.Normal : TextInput.Password
                    inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoPredictiveText
                    onTextEdited: root.error = ""
                    onAccepted: root.login()
                    Keys.onPressed: e => {
                        // El teclado numérico escribe números aunque Bloq Num esté apagado
                        if ((e.modifiers & Qt.KeypadModifier) && !root.busy) {
                            var i = [Qt.Key_Insert, Qt.Key_End, Qt.Key_Down, Qt.Key_PageDown, Qt.Key_Left,
                                     Qt.Key_Clear, Qt.Key_Right, Qt.Key_Home, Qt.Key_Up, Qt.Key_PageUp].indexOf(e.key)
                            if (i >= 0) { input.insert(input.cursorPosition, String(i)); root.error = ""; e.accepted = true; return }
                        }
                        var t = e.text
                        if (t.length === 1 && t.toLowerCase() !== t.toUpperCase())
                            root.caps = (t === t.toUpperCase()) !== !!(e.modifiers & Qt.ShiftModifier)
                        if (e.key === Qt.Key_Escape) { input.text = ""; root.error = ""; e.accepted = true }
                    }
                }
                Label { anchors { left: input.left; verticalCenter: parent.verticalCenter }
                        visible: !input.text.length; color: root.dim; font.pixelSize: 15; text: "Contraseña" }
                MouseArea {
                    id: eye
                    anchors { right: go.left; rightMargin: 4; verticalCenter: parent.verticalCenter }
                    width: 32; height: 32
                    onClicked: { root.reveal = !root.reveal; input.forceActiveFocus() }
                    Icon { anchors.centerIn: parent; width: 18; height: 18; opacity: 0.6; name: root.reveal ? "ocultar" : "ver" }
                }
                Rectangle {
                    id: go
                    anchors { right: parent.right; rightMargin: 6; verticalCenter: parent.verticalCenter }
                    width: 34; height: 34; radius: 17
                    color: root.accent; opacity: input.text.length && !root.busy ? 1 : 0.35
                    Behavior on opacity { NumberAnimation { duration: 120 } }
                    Icon { anchors.centerIn: parent; width: 18; height: 18; name: "entrar" }
                    MouseArea { anchors.fill: parent; onClicked: root.login() }
                }
            }
            Label {
                anchors.horizontalCenter: parent.horizontalCenter; height: 18; font.pixelSize: 14; font.weight: Font.Normal
                color: root.error ? (root.dark ? "#ff8a8e" : "#b3261e") : root.textColor
                text: root.busy ? "Comprobando…" : root.error ? root.error + (root.caps ? " · Mayúsculas activadas" : "") : root.caps ? "Mayúsculas activadas" : ""
            }
        }

        Rectangle {   // sesión: un clic pasa a la siguiente
            anchors { left: parent.left; bottom: parent.bottom; margins: 22 }
            width: sessionLabel.implicitWidth + 28; height: 36; radius: 18
            visible: sessions.count > 1
            color: sessionArea.containsMouse ? root.hover : "transparent"
            Mancha { anchors.margins: -6; blur: 50 }
            Label { id: sessionLabel; anchors.centerIn: parent; font.pixelSize: 13; font.weight: Font.Normal
                    text: sessions.count > root.session ? "Sesión: " + sessions.itemAt(root.session).shown : "" }
            MouseArea { id: sessionArea; anchors.fill: parent; hoverEnabled: true
                        onClicked: { root.session = (root.session + 1) % sessions.count; input.forceActiveFocus() } }
        }
        Mancha { anchors.fill: botones; anchors.margins: -6; blur: 50 }
        Row {
            id: botones
            anchors { right: parent.right; bottom: parent.bottom; margins: 18 }
            spacing: 6
            PowerButton { icon: "suspender"; label: "Suspender"; visible: sddm.canSuspend; onClicked: sddm.suspend() }
            PowerButton { icon: "reiniciar"; label: "Reiniciar"; visible: sddm.canReboot; onClicked: sddm.reboot() }
            PowerButton { icon: "apagar"; label: "Apagar"; visible: sddm.canPowerOff; onClicked: sddm.powerOff() }
        }
    }

    // Mismo color que la animación de arranque: la pantalla aparece sobre ella y, al entrar, vuelve a él
    Rectangle {
        id: velo
        property bool visto: false
        anchors.fill: parent; color: "#0f0f13"; opacity: visto ? 0 : 1; visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 250; easing.type: Easing.OutCubic } }
        Timer { interval: 50; running: fondo.status !== Image.Loading; onTriggered: velo.visto = true }
    }
}
