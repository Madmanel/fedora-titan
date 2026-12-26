pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

// Lista de aplicaciones, categorías y búsqueda
Singleton {
    id: root
    // Configuración del menú editada desde «Apariencia y escritorio»
    property var menuHidden: []
    property var menuCats: []
    // Quickshell puede acumular entradas repetidas al recargar; nos quedamos con una por id
    function uniqueById(list) {
        var seen = {}, out = []
        for (var i = 0; i < list.length; ++i) {
            var a = list[i]
            if (!a || !a.id || seen[a.id]) continue
            seen[a.id] = true
            out.push(a)
        }
        return out
    }
    readonly property var all: uniqueById(DesktopEntries.applications.values.filter(a => !a.noDisplay && hidden.indexOf(a.id) < 0 && menuHidden.indexOf(a.id) < 0))
        .sort((a, b) => a.name.localeCompare(b.name))

    FileView {
        id: menuFile
        path: Quickshell.env("HOME") + "/.config/qt-shell/menu.json"
        watchChanges: true
        atomicWrites: true
        printErrors: false
        onLoaded: {
            try {
                var d = JSON.parse(text())
                var list = Array.isArray(d) ? d : (d && Array.isArray(d.hidden) ? d.hidden : [])
                root.menuHidden = list.filter(id => typeof id === "string")
                var cats = []
                if (d && Array.isArray(d.categories)) {
                    for (var i = 0; i < d.categories.length; ++i) {
                        var c = d.categories[i]
                        if (c && typeof c.name === "string" && Array.isArray(c.apps))
                            cats.push({ name: c.name, apps: c.apps.filter(id => typeof id === "string") })
                    }
                }
                root.menuCats = cats
            } catch (e) { console.warn("menu.json no válido:", e) }
        }
        onFileChanged: reload()
    }

    // Accesos directos fijados en la barra de tareas
    property var pinned: []
    readonly property string pinnedPath: Quickshell.env("HOME") + "/.config/qt-shell/pinned.json"
    readonly property var pinnedApps: pinned.map(id => all.find(a => a.id === id)).filter(a => !!a)

    FileView {
        id: pinnedFile
        path: root.pinnedPath
        watchChanges: true
        atomicWrites: true
        printErrors: false
        onLoaded: {
            try {
                var d = JSON.parse(text())
                var list = Array.isArray(d) ? d : (d && Array.isArray(d.pinned) ? d.pinned : [])
                root.pinned = list.filter((id, i) => typeof id === "string" && list.indexOf(id) === i)
            } catch (e) { console.warn("pinned.json no válido:", e) }
        }
        onFileChanged: reload()
    }

    function isPinned(id) { return pinned.indexOf(id) >= 0 }
    function togglePin(id) {
        if (!id) return false
        var next = pinned.slice()
        var i = next.indexOf(id)
        if (i >= 0) next.splice(i, 1)
        else next.push(id)
        pinned = next
        pinnedFile.setText(JSON.stringify({ pinned: next }, null, 2) + "\n")
        return i < 0
    }
    // Dependen de lxqt-session o de X11; aquí los sustituyen los ajustes rápidos y rc.xml
    readonly property var hidden: ["lxqt-logout", "lxqt-leave", "lxqt-lockscreen", "lxqt-config-globalkeyshortcuts", "lxqt-config-session", "lxqt-panel", "qt-shell-test", "lxqt-config-appearance", "firewall-config", "nm-connection-editor", "org.mageia.dnfdragora", "org.mageia.dnfdragora-localinstall", "org.mageia.dnfdragora-updater", "xfce4-mail-reader",
        "org.gnome.Nautilus"]   // sale como oliba-files, que es quien lo abre
    readonly property var groups: [
        ["Internet", ["Network"]], ["Oficina", ["Office"]], ["Gráficos", ["Graphics"]],  // traducir al mostrar
        ["Sonido y vídeo", ["AudioVideo", "Audio", "Video"]], ["Juegos", ["Game"]],  // traducir al mostrar
        ["Programación", ["Development"]], ["Educación", ["Education", "Science"]],  // traducir al mostrar
        ["Accesorios", ["Utility"]], ["Sistema", ["System", "Settings"]]]  // traducir al mostrar
    // Categorías de menu.json. Las apps que aún no están en ninguna (recién instaladas) van a su
    // grupo por defecto, igual que en Ajustes → Menú de aplicaciones; lo ya ordenado no se mueve.
    readonly property var configured: {
        var cats = root.menuCats.map(c => ({ name: c.name, apps: c.apps.slice() }))
        var placed = {}
        cats.forEach(c => c.apps.forEach(id => placed[id] = true))
        all.forEach(a => {
            if (placed[a.id]) return
            var g = groups.find(x => inGroup(a, x))
            var name = g ? g[0] : "Otras"  // traducir al mostrar
            var c = cats.find(x => x.name === name)
            if (!c) {
                c = { name: name, apps: [] }
                var i = cats.findIndex(x => x.name === "Otras")  // traducir al mostrar
                cats.splice(name === "Otras" || i < 0 ? cats.length : i, 0, c)  // traducir al mostrar
            }
            c.apps.push(a.id)
        })
        return cats
    }
    readonly property var categories: {
        if (root.menuCats.length > 0) {
            var names = []
            for (var i = 0; i < configured.length; ++i) {
                var c = configured[i]
                if (names.indexOf(c.name) < 0 && all.some(a => c.apps.indexOf(a.id) >= 0))
                    names.push(c.name)
            }
            return names
        }
        return groups.filter(g => all.some(a => inGroup(a, g))).map(g => g[0]).concat(
            all.some(a => ungrouped(a)) ? ["Otras"] : [])  // traducir al mostrar
    }

    function inGroup(app, g) { return (app.categories || []).some(c => g[1].indexOf(c) >= 0) }
    function ungrouped(app) { return !groups.some(g => inGroup(app, g)) }
    function fold(s) { return String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase() }

    function find(category, text) {
        var q = fold(text).trim()
        if (q) {   // primero lo que empieza así, luego nombre, luego descripción
            var score = a => {
                var n = fold(a.name)
                if (n.startsWith(q)) return 0
                if (n.indexOf(q) >= 0) return 1
                return fold([a.genericName, a.comment, (a.keywords || []).join(" ")].join(" ")).indexOf(q) >= 0 ? 2 : 9
            }
            return all.map(a => ({ a: a, s: score(a) })).filter(x => x.s < 9)
                .sort((x, y) => x.s - y.s || x.a.name.localeCompare(y.a.name)).map(x => x.a)
        }
        if (root.menuCats.length > 0) {
            var c = configured.find(x => x.name === category)
            return c ? all.filter(a => c.apps.indexOf(a.id) >= 0) : []
        }
        if (category === "Otras") return all.filter(a => ungrouped(a))  // traducir al mostrar
        var g = groups.find(x => x[0] === category)
        return g ? all.filter(a => inGroup(a, g)) : all
    }
    // Ventanas para la lista de abiertas: las secundarias (diálogos y avisos) van con su principal
    readonly property var windows: ToplevelManager.toplevels.values.filter(t => !t.parent)
    // La ventana y sus secundarias, de abajo arriba
    function family(win) {
        var out = [win], tops = ToplevelManager.toplevels.values
        for (var i = 0; i < out.length; i++)
            out = out.concat(tops.filter(t => t.parent === out[i] && out.indexOf(t) < 0))
        return out
    }
    // Se activa la última secundaria: si espera respuesta, la principal no atiende
    function show(win) {
        var f = family(win)
        f.forEach(t => { if (t.minimized) t.minimized = false })
        f[f.length - 1].activate()
    }
    // Identifica a la aplicación de una ventana, para agrupar las que son de la misma
    function appKey(win) {
        var e = DesktopEntries.heuristicLookup(win.appId)
        return e ? e.id : String(win.appId || "")
    }
    function iconOf(win) {
        var e = DesktopEntries.heuristicLookup(win.appId)
        return Quickshell.iconPath(e ? e.icon : win.appId, "application-x-executable")
    }
    function nameOf(win) {
        var e = DesktopEntries.heuristicLookup(win.appId)
        return e ? e.name : win.appId
    }
    function titleOf(win) { return win.title || nameOf(win) }
    function isActive(win) { return family(win).some(t => t.activated) }
    // Clic en una ventana de la lista: la muestra o, si ya es la activa, la minimiza
    function toggle(win) { if (isActive(win)) minimize(win); else show(win) }
    function closeWindow(win) { var f = family(win); f[f.length - 1].close() }
    function minimize(win) { family(win).reverse().forEach(t => t.minimized = true) }

    // En Oliba cada aplicación se abre una sola vez: si ya tiene ventana, se activa esa.
    function windowOf(appId) {
        if (!appId) return null
        var id = String(appId).toLowerCase().replace(/\.desktop$/, "")
        if (id === "oliba-files") id = "org.gnome.nautilus"
        var tops = root.windows
        for (var i = 0; i < tops.length; i++) {
            var t = tops[i]
            var tid = String(t.appId || "").toLowerCase()
            if (!tid) continue
            if (tid === id || tid.replace(/\.desktop$/, "") === id) return t
            var e = DesktopEntries.heuristicLookup(t.appId)
            if (e && String(e.id).toLowerCase().replace(/\.desktop$/, "") === id) return t
        }
        return null
    }
    function activate(appId) {
        var t = windowOf(appId)
        if (t) { show(t); return true }
        return false
    }
    function launch(app) {
        if (!app.runInTerminal && activate(app.id)) return
        if (app.runInTerminal) {
            // app.command ya viene separado en argumentos
            Quickshell.execDetached([Quickshell.env("HOME") + "/.local/share/qt-desktop/bin/oliba-terminal", "-e"].concat(app.command))
        } else {
            app.execute()
        }
    }
}
