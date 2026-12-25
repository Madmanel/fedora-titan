//@ pragma Env QT_NO_XDG_DESKTOP_PORTAL=1
//@ pragma UseQApplication
import QtQuick
import QtQuick.Effects
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

ShellRoot {
    id: root
    // El escritorio aparece entero cuando el fondo está cargado
    property bool listo: false
    property bool widgetSobreClaro: false   // el fondo es claro donde está el widget
    property bool widgetListo: false        // sale cuando ya se sabe, para que no cambie de color a la vista
    Timer { interval: 3000; running: root.listo && !root.widgetListo; onTriggered: root.widgetListo = true }
    Timer { interval: 30000; running: !root.listo; onTriggered: root.listo = true }   // por si acaso
    Variants {   // fondo de escritorio
        model: Quickshell.screens
        PanelWindow {
            required property var modelData
            screen: modelData
            anchors { top: true; bottom: true; left: true; right: true }
            exclusionMode: ExclusionMode.Ignore
            id: ventanaFondo
            color: "#0f0f13"   // el de la animación de arranque: el fondo aparece suavemente sobre él
            WlrLayershell.namespace: "qt-shell-wallpaper"
            WlrLayershell.layer: WlrLayer.Background
            Claridad {   // debajo del fondo: no se ve
                id: claridad
                sourceItem: fondo
                zona: Qt.rect(parent.width - titanConky.margins.right - titanConky.width, titanConky.margins.top,
                              titanConky.width, titanConky.height)
                readonly property bool laDelWidget: ventanaFondo.screen === titanConky.screen
                onClaraChanged: if (laDelWidget) root.widgetSobreClaro = clara
                onMedidaChanged: if (laDelWidget) root.widgetListo = true
            }
            Fondo {
                id: fondo
                anchors.fill: parent
                source: Theme.loaded ? Theme.wallpaperUrl : ""
                onListoChanged: if (listo) { root.listo = true; claridad.medir() }
                onStatusChanged: if (status === Image.Error) root.listo = true   // sin fondo, pero con escritorio
                opacity: root.listo ? 1 : 0
                // Cuando ya se ha pintado del todo, el archivo avisa a titan-wayfire-session, que abre las ventanas de inicio.
                // No basta con que acabe el fundido: con gráficos por software, el primer fotograma puede tardar mucho más
                property int pintados: 0
                onOpacityChanged: if (opacity === 1 && Window.window) Window.window.update()
                Connections {
                    target: fondo.Window.window
                    enabled: root.listo && fondo.opacity === 1 && fondo.pintados < 2
                    function onFrameSwapped() {
                        if (++fondo.pintados === 2) Quickshell.execDetached(["touch", Quickshell.env("XDG_RUNTIME_DIR") + "/titan-escritorio"])
                        else fondo.Window.window.update()
                    }
                }
                Behavior on opacity { NumberAnimation { duration: 350; easing.type: Easing.OutCubic } }
            }
            RectangularShadow {   // mancha difusa bajo el widget, solo si el fondo tiene ahí mucho contraste
                visible: opacity > 0 && titanConky.visible && !titanConky.hasBg && claridad.laDelWidget
                x: claridad.zona.x - 20; y: claridad.zona.y - 20; width: claridad.zona.width + 40; height: claridad.zona.height + 40
                radius: 40; blur: 70
                color: claridad.clara ? "white" : "black"
                opacity: fondo.opacity * claridad.velo
            }
        }
    }
    Variants {
        model: Theme.barVisible ? Quickshell.screens : []
        Bar {
            required property var modelData
            screen: modelData
            onLauncherClicked: {
                launcher.screen = modelData
                launcher.open = !launcher.open
                if (launcher.open) {
                    quick.overLauncher = false; power.overLauncher = false
                    quick.open = false; power.open = false; calendar.open = false; notifMenu.open = false
                }
            }
            onPowerClicked: { power.screen = modelData; power.open = !power.open }
            onQuickClicked: { quick.screen = modelData; quick.open = !quick.open }
        }
    }
    Variants {   // borde superior: línea para desplegar el menú arrastrando
        model: Quickshell.screens
        TopEdge {
            required property var modelData
            screen: modelData
            target: launcher
            listo: root.listo
            onActivated: root.openLauncherFromCorner(modelData)
        }
    }
    // Si la pantalla desaparece un momento (cable, monitor apagado, otra consola), el widget se cierra con ella: al volver se abre de nuevo
    property var pantalla: Quickshell.screens.length ? Quickshell.screens[0] : null
    property bool hayPantalla: true
    onPantallaChanged: { hayPantalla = false; reabrir.restart() }
    Timer { id: reabrir; interval: 300; onTriggered: root.hayPantalla = root.pantalla !== null }
    TitanConky { id: titanConky; listo: root.widgetListo && root.hayPantalla; sobreClaro: root.widgetSobreClaro; onBellClicked: root.only(notifMenu) }
    Launcher {
        id: launcher
        onQuickRequested: {
            var want = !quick.open
            power.open = false; calendar.open = false; notifMenu.open = false
            if (launcher.screen) quick.screen = launcher.screen
            quick.overLauncher = want
            quick.open = want
        }
        onPowerRequested: {
            var want = !power.open
            quick.open = false; calendar.open = false; notifMenu.open = false
            if (launcher.screen) power.screen = launcher.screen
            power.overLauncher = want
            power.open = want
        }
    }
    QuickSettings { id: quick }
    SessionMenu { id: power }
    CalendarMenu { id: calendar }
    NotifsMenu { id: notifMenu }
    Notifications { below: titanConky; covered: calendar.open || quick.open || power.open || notifMenu.open }
    Osd { suppressed: quick.open }
    PolkitDialog {}   // agente PolicyKit (contraseña de administrador)


    function openLauncherFromCorner(screen) {
        if (launcher.open) return
        if (screen) launcher.screen = screen
        launcher.open = true
        quick.overLauncher = false; power.overLauncher = false
        quick.open = false; power.open = false; calendar.open = false; notifMenu.open = false
    }

    function only(menu) {
        [launcher, quick, power, calendar, notifMenu].forEach(m => { if (m !== menu) m.open = false })
        if (menu === quick || menu === launcher || menu === calendar) quick.overLauncher = false
        if (menu === power || menu === launcher || menu === calendar) power.overLauncher = false
        menu.open = !menu.open
    }

    IpcHandler {
        target: "shell"
        function lanzador(): void { root.only(launcher) }
        function activar(appId: string): void { Apps.activate(appId) }
        function ajustes(): void { root.only(quick) }
        function sesion(): void { root.only(power) }
        function calendario(): void { root.only(calendar) }
        function notificaciones(): void { root.only(notifMenu) }
        function brillo(delta: int): void { Backlight.set(Backlight.value + delta / 100) }
    }
}
