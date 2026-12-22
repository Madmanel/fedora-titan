# Titan Store

**Una tienda de aplicaciones estilo GNOME Software para Fedora LXQt.**

Titan Store reúne en una sola interfaz las aplicaciones de **Flathub**, **Fedora Flatpak** y los
repositorios **RPM de Fedora** (a través de `dnf5daemon`): explorar por categorías, buscar,
ver capturas y detalles, instalar, desinstalar y mantener el sistema actualizado.

Está escrita en Python con **PySide6 (Qt 6)** —la misma tecnología que usa LXQt— y **sigue el
tema del sistema**:

- **Paleta de LXQt**: fondo, superficie, texto, color de acento (botones, banner, selección…)
  se leen de la paleta activa, así que funciona con temas claros y oscuros (las capturas de
  abajo usan el tema *Cupertino* con iconos *Papirus*).
- **Tema de iconos del sistema**: los iconos de navegación, categorías, acciones y estados
  salen de Papirus / Adwaita / Breeze (el que tengas en LXQt). Si el tema no tiene algún
  icono, se usa un icono vectorial propio de reserva. Se puede forzar el juego propio con
  `LXSTORE_NO_THEME_ICONS=1`.
- **Cambios en caliente**: si cambias el tema o los iconos en *Preferencias de LXQt* con la
  tienda abierta, la interfaz se reconstruye sola conservando la página y el historial.

La interfaz es **compacta** (pensada para portátiles de 1366×768 o similares) y ligera: la
ventana inicial mide 1000×660, la fuente es un punto menor que la del escritorio y las cachés
de iconos y capturas están acotadas para consumir poca memoria.

![Página de inicio](docs/capturas/inicio.png)

| Detalle de aplicación | Resultados de búsqueda |
| --- | --- |
| ![Detalle](docs/capturas/detalle.png) | ![Búsqueda](docs/capturas/busqueda.png) |
| **Categorías** | **Actualizaciones** |
| ![Categorías](docs/capturas/categoria.png) | ![Actualizaciones](docs/capturas/actualizaciones.png) |

---

## Características

- **Inicio** con banner destacado (varias aplicaciones, con cambio automático), baldosas de
  categorías, *Populares*, *Novedades* y *Aplicaciones de Fedora*.
- **Búsqueda instantánea** (insensible a mayúsculas y tildes) sobre nombres, descripciones,
  palabras clave e identificadores, con filtros: *Todo*, *Instaladas*, *Flatpak* y *Fedora (RPM)*.
- **12 categorías** al estilo de GNOME Software: Internet, Sonido y vídeo, Gráficos, Oficina,
  Juegos, Desarrollo, Educación, Ciencia, Sistema, Utilidades, Configuración y Accesibilidad.
- **Ficha de aplicación** con capturas ampliables, descripción, tamaño, versión, licencia,
  sitio web e identificador. Si una aplicación está disponible en varios orígenes
  (por ejemplo Firefox en Flathub, Fedora Flatpak y Fedora RPM) se puede cambiar el origen
  desde un selector.
- **Instalar / desinstalar / abrir / actualizar** con progreso en tiempo real, cola de tareas,
  cancelación y avisos.
- **Instaladas**: lista de aplicaciones instaladas con su origen y botones para abrir o
  desinstalar. Incluye también aplicaciones locales con archivo `.desktop` (utilidades de
  LXQt, programas instalados a mano…).
- **Actualizaciones**: aplicaciones y runtimes Flatpak + paquetes RPM de Fedora, con
  actualización individual o «Actualizar todo».
- **Catálogo cacheado**: el primer arranque tarda unos segundos; los siguientes cargan en
  menos de medio segundo.
- **Tema del sistema**: paleta, fuentes e iconos tomados de LXQt (con iconos vectoriales
  propios como respaldo, dibujados con `QPainter`) y actualización en vivo al cambiar de tema.
  El degradado del banner y los botones usan el color de acento del sistema.
- **Pensada para equipos modestos**: interfaz compacta, máximo 60 resultados por búsqueda,
  listas de actualizaciones que se cargan por tramos, caché LRU de iconos y capturas en
  memoria, y todo el trabajo pesado (catálogo, comprobación de actualizaciones, descargas)
  fuera del hilo de la interfaz.

---

## Requisitos

Fedora 45 LXQt (o similar) con:

```bash
sudo dnf install python3-pyside6 python3-dbus python3-gobject flatpak appstream-data
sudo dnf install dnf5daemon-server lxqt-policykit gtk3   # recomendados
```

| Componente | Para qué se usa |
| --- | --- |
| `python3-pyside6` | Interfaz gráfica (Qt 6). |
| `flatpak` + remotos `flathub` y `fedora` | Catálogo e instalación de aplicaciones Flatpak. |
| `python3-dbus`, `python3-gobject` | Ayudante que habla con `dnf5daemon` (instalar/quitar/actualizar RPM). |
| `dnf5daemon-server` | Backend de DNF usado para los paquetes RPM de Fedora. |
| `appstream-data` | Metadatos AppStream de Fedora (catálogo RPM). |
| `lxqt-policykit` (o otro agente polkit) | Diálogo de contraseña al instalar/actualizar RPM. |
| `gtk3` (`gtk-launch`) | Lanzar aplicaciones instaladas (hay alternativas con `gio`). |

> Los remotos de Flatpak se pueden comprobar con `flatpak remotes`. Si falta Flathub:
> `flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo`
>
> **Nota sobre permisos:** en Fedora, los usuarios del grupo `wheel` pueden instalar y
> desinstalar aplicaciones Flatpak del sistema sin contraseña (regla polkit de Flatpak).
> Para los paquetes RPM, `dnf5daemon` pide la contraseña a través del agente polkit de LXQt.

---

## Ejecutar e instalar

Desde el directorio del proyecto, sin instalar nada:

```bash
python3 -m lxstore
```

Instalación local para el usuario actual (no necesita root):

```bash
./install.sh          # copia la app a ~/.local, crea el lanzador y la entrada de menú
./uninstall.sh        # lo elimina todo (incluida la caché)
```

Tras `./install.sh` aparece **Titan Store** en el menú de aplicaciones (categoría *Sistema*) y
el comando `lxstore` en `~/.local/bin`.

También hay un `Makefile`:

```bash
make run        # ejecutar desde el código
make install    # ./install.sh
make test       # pruebas unitarias (sin red)
make snapshots  # genera capturas de todas las páginas en /tmp/lxstore-shots
```

### Empaquetado RPM (opcional)

El spec está en `packaging/lxstore.spec`:

```bash
sudo dnf install rpm-build rpmdevtools
rpmdev-setuptree
tar czf ~/rpmbuild/SOURCES/lxstore-1.0.0.tar.gz --transform 's,^,lxstore-1.0.0/,' \
    --exclude='__pycache__' --exclude='.git' lxstore data README.md LICENSE
rpmbuild -ba packaging/lxstore.spec
sudo dnf install ~/rpmbuild/RPMS/noarch/lxstore-1.0.0-1.*.noarch.rpm
```

---

## Uso

| Acción | Cómo |
| --- | --- |
| Buscar | Escribe en el cuadro de búsqueda, o pulsa `Ctrl+F` / `Ctrl+K`. `Intro` abre el primer resultado. |
| Volver / avanzar | Botones de la barra superior o `Alt+Izquierda` / `Alt+Derecha`. `Esc` limpia la búsqueda o vuelve atrás. |
| Inicio | Botón «Titan Store» o `Alt+Inicio`. |
| Instalar / abrir | Botón principal de la fila o de la ficha de la aplicación. |
| Desinstalar | Botón de papelera en *Instaladas*, o «Desinstalar» en la ficha (las apps Flatpak permiten además borrar sus datos). |
| Actualizaciones | Botón «Actualizaciones» de la barra superior o `F5` para comprobarlas de nuevo. |
| Menú | ☰ → Aplicaciones instaladas, Actualizaciones, **Actualizar catálogo** (`Ctrl+Shift+R`), Acerca de, Salir (`Ctrl+Q`). |
| Cancelar una tarea | Botón «Cancelar» de la barra inferior o de la ficha. |

---

## Cómo funciona

```
lxstore/
├── __main__.py        python3 -m lxstore
├── app.py             arranque: QApplication, tema, Store, MainWindow, ThemeWatcher (cambio de tema en vivo)
├── main_window.py     barra superior, navegación (historial atrás/adelante), menú, «Acerca de»
├── context.py         AppContext (tema + store + cargador de imágenes)
├── models.py          AppEntry, UpdateItem, categorías, selección editorial, formato
├── catalog.py         catálogo unificado AppStream + búsqueda + caché JSON
├── backends.py        consultas Flatpak/RPM, lanzar apps, traducción de errores
├── store.py           estado central: instaladas, actualizaciones, cola de tareas (QProcess)
├── dnf_helper.py      subproceso D-Bus contra dnf5daemon (instalar/quitar/actualizar/info)
├── pty_run.py         ejecuta flatpak dentro de un pseudo-terminal para captar su progreso
├── images.py          iconos de apps e imágenes de capturas (QNetworkAccessManager + caché)
├── icons.py           iconos del tema del sistema + iconos vectoriales propios de respaldo
├── theme.py           colores derivados de la paleta de LXQt + hoja de estilos QSS
├── widgets.py         tarjetas, filas, carruseles, banner, spinner, toast, barra de tareas…
└── pages/             home, search, category, detail, installed, updates
```

### Fuentes de datos

| Origen | Metadatos | Iconos |
| --- | --- | --- |
| Flathub / Fedora Flatpak | `/var/lib/flatpak/appstream/<remoto>/<arch>/active/appstream.xml.gz` + `flatpak remote-ls --json` (tamaños) | `…/active/icons/128x128/` |
| Fedora RPM | `/usr/share/swcatalog/xml/*.xml(.gz)` | `/usr/share/swcatalog/icons/<origen>/128x128/` |
| Apps locales | `/usr/share/applications/*.desktop` (y `~/.local/share/applications`) | tema de iconos del sistema |

- **Instaladas (Flatpak):** `flatpak list --app --json`.
- **Instaladas (RPM):** `rpm -qa`.
- **Actualizaciones Flatpak:** `flatpak remote-ls --updates` (la comprobación automática usa
  `--cached`; la manual refresca los metadatos).
- **Actualizaciones RPM:** `dnf5daemon` (`scope=upgrades`).
- **Caché:** `~/.cache/lxstore/catalog.json` (se invalida sola si cambian los metadatos) y
  `~/.cache/lxstore/screenshots/` para las capturas descargadas.

### Instalación y transacciones

- **Flatpak** se ejecuta como `python3 -m lxstore.pty_run flatpak install -y --system <remoto> <ref>`
  para que Flatpak muestre su barra de progreso con porcentajes aunque no haya terminal.
- **RPM** se gestiona con `python3 -m lxstore.dnf_helper <orden>`: abre una sesión en
  `dnf5daemon` (`org.rpm.dnf.v0`), suscribe las señales de descarga y transacción, y emite
  eventos JSON (progreso, fin) que la interfaz muestra en la barra de tareas.
- Cada aplicación tiene como mucho una tarea activa; las demás se encolan y se ejecutan en orden.

---

## Pruebas

```bash
make test
```

`tests/test_core.py` contiene 34 pruebas unitarias sin red: formato de tamaños y fechas,
búsqueda y agrupación del catálogo, prioridad de origen instalado, actualizaciones,
cola de tareas, iconos (propios y del tema), tema claro/oscuro y reconstrucción en vivo al
cambiar la paleta, recorte de texto, traducción de errores de Flatpak/DNF, etc.

Herramientas de desarrollo (no forman parte de la app):

- `tests/snapshots.py` genera capturas de todas las páginas con `QT_QPA_PLATFORM=offscreen`
  usando la paleta del tema Lumina.
- `tests/flow_flatpak.py [app_id]` instala y desinstala una aplicación Flatpak pequeña
  (`io.github.fragglet.sdl_sopwith` por defecto) usando el mismo código que la interfaz.

---

## Notas y limitaciones

- Los textos (resúmenes, descripciones) se muestran en español cuando AppStream incluye
  traducción; si no, en el idioma original del paquete.
- No hay valoraciones ni reseñas: no existe una fuente local de esos datos.
- Las capturas de pantalla se descargan de internet; sin conexión se muestra un marcador.
- «Actualizar todo» en Fedora actualiza **todos** los paquetes RPM con actualización pendiente
  (igual que `dnf upgrade`), además de las aplicaciones y runtimes Flatpak.
- Las aplicaciones locales detectadas solo por su archivo `.desktop` (utilidades de LXQt,
  programas instalados a mano…) se muestran en *Instaladas* y en la búsqueda, pero no se
  pueden desinstalar desde la tienda (para eso usa `dnf remove` o el gestor de paquetes).
- El primer arranque construye el catálogo (unos 10–20 s); después se usa la caché.
  «Actualizar catálogo» en el menú fuerza la reconstrucción.
- La interfaz se dibuja con la paleta de LXQt; si cambias el tema con la tienda abierta se
  reconstruye automáticamente. Los iconos propios (respaldo) se usan cuando el tema de
  iconos activo no ofrece el icono equivalente o con `LXSTORE_NO_THEME_ICONS=1`.

## Licencia

GPL-3.0-or-later. Consulta `LICENSE`.
