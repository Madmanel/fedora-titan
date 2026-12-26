//@ pragma Env QT_NO_XDG_DESKTOP_PORTAL=1
import QtQuick
import QtQuick.Effects
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import Quickshell.Services.Pam

// Pantalla de bloqueo. Mismo diseño que la pantalla de inicio (SDDM).
// Va en un proceso aparte (qt-shell-labwc bloquear): si se cae, el compositor
// mantiene la sesión bloqueada y el script vuelve a abrirla.
ShellRoot {
    id: root
    property string password: ""
    property string error: ""
    property bool busy: false
    property bool caps: false
    property bool reveal: false
    readonly property color textColor: Theme.cardText
    readonly property color dim: Theme.dim
    readonly property color card: Theme.card
    readonly property color line: Theme.line
    readonly property color hover: Theme.hover
    readonly property string userName: Quickshell.env("USER") || "?"

    Component.onCompleted: Quickshell.watchFiles = false

    function submit() {
        if (busy) return
        if (!password.length) { if (!vacia.active) vacia.start(); return }
        vacia.abort()
        busy = true; error = ""
        if (!pam.start()) { busy = false; error = "No se pudo comprobar la contraseña" }
    }

    // Mancha difusa detrás de cada grupo de textos: se leen sobre cualquier parte del fondo
    component Mancha: RectangularShadow {
        anchors { fill: parent; margins: -26 }
        radius: 60; blur: 110
        color: Theme.dark ? Qt.rgba(0, 0, 0, 0.45) : Qt.rgba(1, 1, 1, 0.58)
    }
    component PowerButton: Rectangle {
        id: button
        property string icon
        property string label
        signal clicked()
        width: 44; height: 44; radius: 22
        color: area.containsMouse ? root.hover : "transparent"
        Behavior on color { ColorAnimation { duration: 120 } }
        Glyph { anchors.centerIn: parent; implicitSize: 20; tint: root.textColor; name: button.icon }
        Txt { anchors { bottom: parent.top; bottomMargin: 6; horizontalCenter: parent.horizontalCenter }
              text: button.label; font.pixelSize: 12; font.weight: Font.Normal; color: root.textColor
              opacity: area.containsMouse ? 1 : 0; Behavior on opacity { NumberAnimation { duration: 120 } } }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; onClicked: button.clicked() }
    }

    PamContext {
        id: pam
        config: "swaylock"
        onResponseRequiredChanged: if (responseRequired) respond(root.password)
        onCompleted: result => {
            root.busy = false
            root.password = ""
            if (result === PamResult.Success) { lock.locked = false; bye.start() }
            else { root.error = "Contraseña incorrecta"; input.forceActiveFocus() }
        }
        onError: e => { root.busy = false; root.error = "Error al comprobar la contraseña"; input.forceActiveFocus() }
    }
    // Intro con el campo vacío: solo abre si la cuenta no tiene contraseña (la sesión de la ISO).
    // Si el sistema la pide, se deja sin contestar: no hay error ni cuenta como intento fallido.
    PamContext {
        id: vacia
        config: "swaylock"
        onResponseRequiredChanged: if (responseRequired) Qt.callLater(vacia.abort)
        onCompleted: result => { if (result === PamResult.Success) { lock.locked = false; bye.start() } }
    }
    Timer { id: bye; interval: 150; onTriggered: Qt.quit() }
    SystemClock { id: time; precision: SystemClock.Minutes }

    WlSessionLock {
        id: lock
        locked: true
        // El script espera a este archivo para saber que ya está bloqueado (antes de suspender)
        onSecureChanged: if (secure) Quickshell.execDetached(["touch", Quickshell.env("XDG_RUNTIME_DIR") + "/oliba-bloqueada"])

        WlSessionLockSurface {
            id: surface
            color: "#20242e"
            Fondo { anchors.fill: parent; asynchronous: false; source: Theme.wallpaperUrl }
            Rectangle { anchors.fill: parent; color: Theme.dark ? "#66000000" : "#33ffffff" }

            Mancha { anchors.fill: reloj; opacity: 0.7 }
            Column {
                id: reloj
                anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: parent.height * 0.16 }
                spacing: 2
                Txt { anchors.horizontalCenter: parent.horizontalCenter; text: Qt.formatTime(time.date, "HH:mm")
                      font.pixelSize: 92; font.weight: Font.Normal; color: root.textColor }
                Txt { anchors.horizontalCenter: parent.horizontalCenter; font.pixelSize: 19; color: root.textColor
                      text: Qt.locale().toString(time.date, "dddd, d 'de' MMMM") }
            }

            Mancha { anchors.fill: acceso }
            Column {
                id: acceso
                anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: parent.height * 0.50 }
                spacing: 12
                Rectangle {
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: 72; height: 72; radius: 36; color: Theme.accent
                    Txt { anchors.centerIn: parent; color: "#ffffff"; font.pixelSize: 32; font.weight: Font.Normal
                          text: root.userName.charAt(0).toUpperCase() }
                }
                Txt { anchors.horizontalCenter: parent.horizontalCenter; text: root.userName
                      font.pixelSize: 17; font.weight: Font.Normal; color: root.textColor }
                Rectangle {
                    id: box
                    width: 320; height: 46; radius: 23
                    color: root.card
                    border.width: root.error ? 2 : 1
                    border.color: root.error ? "#e5484d" : root.line
                    SequentialAnimation {
                        id: shake
                        NumberAnimation { target: move; property: "x"; to: 10; duration: 50 }
                        NumberAnimation { target: move; property: "x"; to: -10; duration: 80 }
                        NumberAnimation { target: move; property: "x"; to: 0; duration: 50 }
                    }
                    transform: Translate { id: move }
                    Connections { target: root; function onErrorChanged() { if (root.error) shake.restart() } }
                    TextInput {
                        id: input
                        anchors { left: parent.left; leftMargin: 20; right: eye.left; rightMargin: 6; verticalCenter: parent.verticalCenter }
                        focus: true
                        enabled: !root.busy
                        onEnabledChanged: if (enabled) forceActiveFocus()
                        Component.onCompleted: forceActiveFocus()
                        color: root.textColor
                        selectionColor: Theme.accent
                        font.family: Theme.font
                        font.pixelSize: 16
                        clip: true
                        echoMode: root.reveal ? TextInput.Normal : TextInput.Password
                        inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoPredictiveText
                        text: root.password
                        onTextEdited: { root.password = text; root.error = "" }
                        onAccepted: root.submit()
                        Connections { target: root; function onPasswordChanged() { if (input.text !== root.password) input.text = root.password } }
                        Keys.onPressed: e => {
                            // El teclado numérico escribe números aunque Bloq Num esté apagado
                            if (e.modifiers & Qt.KeypadModifier) {
                                var i = [Qt.Key_Insert, Qt.Key_End, Qt.Key_Down, Qt.Key_PageDown, Qt.Key_Left,
                                         Qt.Key_Clear, Qt.Key_Right, Qt.Key_Home, Qt.Key_Up, Qt.Key_PageUp].indexOf(e.key)
                                if (i >= 0 && !root.busy) { input.insert(input.cursorPosition, String(i)); root.password = input.text; root.error = ""; e.accepted = true; return }
                            }
                            var t = e.text
                            if (t.length === 1 && t.toLowerCase() !== t.toUpperCase())
                                root.caps = (t === t.toUpperCase()) !== !!(e.modifiers & Qt.ShiftModifier)
                            if (e.key === Qt.Key_Escape) { root.password = ""; root.error = ""; e.accepted = true }
                        }
                    }
                    Txt { anchors { left: input.left; verticalCenter: parent.verticalCenter }
                          visible: !input.text.length; color: root.dim; font.pixelSize: 15
                          text: "Contraseña" }
                    MouseArea {
                        id: eye
                        anchors { right: go.left; rightMargin: 4; verticalCenter: parent.verticalCenter }
                        width: 32; height: 32
                        onClicked: { root.reveal = !root.reveal; input.forceActiveFocus() }
                        Glyph { anchors.centerIn: parent; tint: root.dim; implicitSize: 18
                                name: root.reveal ? "view-conceal-symbolic" : "view-reveal-symbolic" }
                    }
                    Rectangle {
                        id: go
                        anchors { right: parent.right; rightMargin: 6; verticalCenter: parent.verticalCenter }
                        width: 34; height: 34; radius: 17
                        color: Theme.accent; opacity: input.text.length && !root.busy ? 1 : 0.35
                        Behavior on opacity { NumberAnimation { duration: 120 } }
                        Glyph { anchors.centerIn: parent; implicitSize: 18; tint: "#ffffff"; name: "go-next-symbolic" }
                        MouseArea { anchors.fill: parent; onClicked: root.submit() }
                    }
                }
                Txt {
                    anchors.horizontalCenter: parent.horizontalCenter; height: 18
                    color: root.error ? (Theme.dark ? "#ff8a8e" : "#b3261e") : root.textColor; font.weight: Font.Normal; font.pixelSize: 14
                    text: root.busy ? "Comprobando…" : root.error ? root.error + (root.caps ? " · Mayúsculas activadas" : "") : root.caps ? "Mayúsculas activadas" : ""
                }
            }

            Mancha { anchors.fill: botones; anchors.margins: -6; blur: 50 }
            Row {
                id: botones
                anchors { right: parent.right; bottom: parent.bottom; margins: 18 }
                spacing: 6
                PowerButton { icon: "system-suspend-symbolic"; label: "Suspender"; onClicked: Quickshell.execDetached(["systemctl", "suspend"]) }
                PowerButton { icon: "system-reboot-symbolic"; label: "Reiniciar"; onClicked: Quickshell.execDetached(["systemctl", "reboot"]) }
                PowerButton { icon: "system-shutdown-symbolic"; label: "Apagar"; onClicked: Quickshell.execDetached(["systemctl", "poweroff"]) }
            }
        }
    }
}
