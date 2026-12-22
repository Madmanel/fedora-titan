import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import Quickshell.Services.Pam

// Pantalla de bloqueo. Va en un proceso aparte (qt-shell-labwc bloquear): si se cae,
// labwc mantiene la sesión bloqueada y el script vuelve a abrirla.
ShellRoot {
    id: root
    property string password: ""
    property string error: ""
    property bool busy: false
    property bool caps: false
    property bool reveal: false

    Component.onCompleted: Quickshell.watchFiles = false

    function submit() {
        if (busy || !password.length) return
        busy = true; error = ""
        if (!pam.start()) { busy = false; error = "No se pudo comprobar la contraseña" }
    }
    PamContext {
        id: pam
        config: "swaylock"
        onResponseRequiredChanged: if (responseRequired) respond(root.password)
        onCompleted: result => {
            root.busy = false
            root.password = ""
            if (result === PamResult.Success) { lock.locked = false; bye.start() }
            else root.error = "Contraseña incorrecta"
        }
        onError: e => { root.busy = false; root.error = "Error al comprobar la contraseña" }
    }
    Timer { id: bye; interval: 150; onTriggered: Qt.quit() }
    SystemClock { id: time; precision: SystemClock.Minutes }

    WlSessionLock {
        id: lock
        locked: true
        // El script espera a este archivo para saber que ya está bloqueado (antes de suspender)
        onSecureChanged: if (secure) Quickshell.execDetached(["touch", Quickshell.env("XDG_RUNTIME_DIR") + "/titan-bloqueada"])

        WlSessionLockSurface {
            id: surface
            color: "#20242e"
            Image {
                anchors.fill: parent; fillMode: Image.PreserveAspectCrop
                sourceSize: Qt.size(parent.width, 0)
                source: Theme.wallpaperUrl
            }
            Rectangle { anchors.fill: parent; color: Theme.dark ? "#66000000" : "#33ffffff" }

            Column {
                anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: parent.height * 0.16 }
                spacing: 2
                Txt { anchors.horizontalCenter: parent.horizontalCenter; text: Qt.formatTime(time.date, "HH:mm")
                      font.pixelSize: 92; font.weight: Font.Normal; color: Theme.cardText }
                Txt { anchors.horizontalCenter: parent.horizontalCenter; font.pixelSize: 19; color: Theme.cardText
                      text: Qt.locale().toString(time.date, "dddd, d 'de' MMMM") }
            }
            Column {
                anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: parent.height * 0.58 }
                spacing: 10
                Txt { anchors.horizontalCenter: parent.horizontalCenter; text: Quickshell.env("USER"); font.pixelSize: 16; font.weight: Font.Normal }
                Rectangle {
                    id: box
                    width: 320; height: 46; radius: 23
                    color: Theme.card
                    border.width: root.error ? 2 : 1
                    border.color: root.error ? "#e5484d" : Theme.line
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
                        color: Theme.cardText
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
                                if (i >= 0) { input.insert(input.cursorPosition, String(i)); root.password = input.text; root.error = ""; e.accepted = true; return }
                            }
                            var t = e.text
                            if (t.length === 1 && t.toLowerCase() !== t.toUpperCase())
                                root.caps = (t === t.toUpperCase()) !== !!(e.modifiers & Qt.ShiftModifier)
                            if (e.key === Qt.Key_Escape) { root.password = ""; root.error = ""; e.accepted = true }
                        }
                    }
                    Txt { anchors { left: input.left; verticalCenter: parent.verticalCenter }
                          visible: !input.text.length; color: Theme.dim; font.pixelSize: 15
                          text: root.busy ? "Comprobando…" : "Contraseña" }
                    MouseArea {
                        id: eye
                        anchors { right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter }
                        width: 32; height: 32
                        onClicked: { root.reveal = !root.reveal; input.forceActiveFocus() }
                        Glyph { anchors.centerIn: parent; tint: Theme.dim; implicitSize: 18
                                name: root.reveal ? "view-conceal-symbolic" : "view-reveal-symbolic" }
                    }
                }
                Txt { anchors.horizontalCenter: parent.horizontalCenter; height: 18
                      color: root.error ? "#e5484d" : Theme.cardText; font.weight: Font.Normal
                      text: root.error ? root.error + (root.caps ? " · Mayúsculas activadas" : "") : root.caps ? "Mayúsculas activadas" : "" }
            }
        }
    }
}
