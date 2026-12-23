//@ pragma UseQApplication
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

ShellRoot {
    id: root
    Variants {   // fondo de escritorio
        model: Quickshell.screens
        PanelWindow {
            required property var modelData
            screen: modelData
            anchors { top: true; bottom: true; left: true; right: true }
            exclusionMode: ExclusionMode.Ignore
            color: "#dfe6f2"
            WlrLayershell.namespace: "qt-shell-wallpaper"
            WlrLayershell.layer: WlrLayer.Background
            Fondo { anchors.fill: parent; source: Theme.wallpaperUrl }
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
            onCornerHovered: root.openLauncherFromCorner(modelData)
            onPowerClicked: { power.screen = modelData; power.open = !power.open }
            onQuickClicked: { quick.screen = modelData; quick.open = !quick.open }
        }
    }
    HotCorner {
        id: hotCorner
        visible: !Theme.barVisible
        onHovered: root.openLauncherFromCorner(hotCorner.screen)
    }
    Variants {   // línea superior: arrastrar hacia abajo despliega el menú de aplicaciones
        model: Quickshell.screens
        PullHandle {
            required property var modelData
            screen: modelData
            target: launcher
            onPullOpen: root.openLauncherFromCorner(modelData)
        }
    }
    TitanConky { id: titanConky; onBellClicked: root.only(notifMenu) }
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
    Notifications { covered: calendar.open || quick.open || power.open || notifMenu.open }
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
        function ajustes(): void { root.only(quick) }
        function sesion(): void { root.only(power) }
        function calendario(): void { root.only(calendar) }
        function notificaciones(): void { root.only(notifMenu) }
        function brillo(delta: int): void { Backlight.set(Backlight.value + delta / 100) }
    }
}
