/* Extensión de Nautilus: lo que le falta para ser el explorador de archivos del escritorio.
 *   - «Abrir en el terminal», con nuestra app Terminal, sobre una carpeta o en el fondo de la ventana.
 *   - Sin botones propios: la barra de título la pone el escritorio (forced_views en wayfire.ini).
 *   - Los colores de ~/.config/gtk-4.0/gtk.css (los escribe titan-gtk-theme) se vuelven a leer al cambiar.
 * Usa solo la API pública de extensiones: Nautilus es el de la distribución, sin modificar. */
#include <gtk/gtk.h>
#include <locale.h>
#include <nautilus-extension.h>
#include <string.h>

typedef struct { GObject padre; } TitanNautilus;
typedef struct { GObjectClass padre; } TitanNautilusClass;

static GType tipo;
static GtkCssProvider *colores;
static GFileMonitor *vigia;
static guint espera;

static const char *texto(void)
{
    const char *l = setlocale(LC_MESSAGES, NULL);
    if (l && g_str_has_prefix(l, "ca")) return "Obre al terminal";
    if (l && g_str_has_prefix(l, "en")) return "Open in Terminal";
    return "Abrir en el terminal";
}

static void abrir(NautilusMenuItem *boton, gpointer datos)
{
    const char *carpeta = g_object_get_data(G_OBJECT(boton), "carpeta");
    char *orden[] = {"titan-terminal", (char *) carpeta, NULL};
    g_autoptr(GError) fallo = NULL;
    (void) datos;
    if (!g_spawn_async(carpeta, orden, NULL, G_SPAWN_SEARCH_PATH | G_SPAWN_STDOUT_TO_DEV_NULL |
                       G_SPAWN_STDERR_TO_DEV_NULL, NULL, NULL, NULL, &fallo))
        g_warning("No se pudo abrir el terminal: %s", fallo->message);
}

/* Solo carpetas que el sistema ve como tales: la papelera o una carpeta de red sin montar no tienen ruta */
static GList *opcion(NautilusFileInfo *f, const char *nombre)
{
    g_autoptr(GFile) sitio = NULL;
    char *ruta;
    NautilusMenuItem *boton;

    if (!f || !nautilus_file_info_is_directory(f)) return NULL;
    sitio = nautilus_file_info_get_location(f);
    if (!sitio || !(ruta = g_file_get_path(sitio))) return NULL;
    boton = nautilus_menu_item_new(nombre, texto(), NULL, NULL);
    g_object_set_data_full(G_OBJECT(boton), "carpeta", ruta, g_free);
    g_signal_connect(boton, "activate", G_CALLBACK(abrir), NULL);
    return g_list_append(NULL, boton);
}

static GList *en_seleccion(NautilusMenuProvider *p, GList *archivos)
{
    (void) p;
    return archivos && !archivos->next ? opcion(archivos->data, "Titan::terminal") : NULL;
}

static GList *en_fondo(NautilusMenuProvider *p, NautilusFileInfo *carpeta)
{
    (void) p;
    return opcion(carpeta, "Titan::terminal-aqui");
}

static void menu_init(gpointer interfaz, gpointer datos)
{
    NautilusMenuProviderInterface *i = interfaz;
    (void) datos;
    i->get_file_items = en_seleccion;
    i->get_background_items = en_fondo;
}

static gboolean leer_colores(gpointer datos)
{
    g_autofree char *ruta = g_build_filename(g_get_user_config_dir(), "gtk-4.0", "gtk.css", NULL);
    (void) datos;
    espera = 0;
    if (g_file_test(ruta, G_FILE_TEST_EXISTS)) gtk_css_provider_load_from_path(colores, ruta);
    return G_SOURCE_REMOVE;
}

static void ha_cambiado(GFileMonitor *m, GFile *a, GFile *b, GFileMonitorEvent e, gpointer datos)
{
    (void) m; (void) a; (void) b; (void) e; (void) datos;
    if (!espera) espera = g_timeout_add(60, leer_colores, NULL);
}

/* Sin decorado de GTK, la ventana no reserva margen para su sombra y encaja con la barra del escritorio */
static void ventanas(GListModel *lista, guint desde, guint quitadas, guint nuevas, gpointer datos)
{
    (void) quitadas; (void) datos;
    for (guint i = desde; i < desde + nuevas; i++) {
        g_autoptr(GObject) v = g_list_model_get_item(lista, i);
        if (GTK_IS_WINDOW(v)) gtk_window_set_decorated(GTK_WINDOW(v), FALSE);
    }
}

static gboolean aspecto(gpointer datos)
{
    GdkDisplay *pantalla = gdk_display_get_default();
    g_autofree char *ruta = g_build_filename(g_get_user_config_dir(), "gtk-4.0", "gtk.css", NULL);
    g_autoptr(GFile) archivo = g_file_new_for_path(ruta);
    (void) datos;
    const char *escritorio = g_getenv("XDG_CURRENT_DESKTOP");
    /* En una sesión de GNOME del mismo equipo nadie más pone la barra: ahí Nautilus se queda como es */
    if (!pantalla || (escritorio && strstr(escritorio, "GNOME"))) return G_SOURCE_REMOVE;
    /* Sin cabecera de GTK, los diálogos (la contraseña de una carpeta de red) llevan sus botones abajo */
    g_object_set(gtk_settings_get_for_display(pantalla), "gtk-decoration-layout", ":",
                 "gtk-dialogs-use-header", FALSE, NULL);
    g_signal_connect(gtk_window_get_toplevels(), "items-changed", G_CALLBACK(ventanas), NULL);
    ventanas(gtk_window_get_toplevels(), 0, 0, g_list_model_get_n_items(gtk_window_get_toplevels()), NULL);
    /* Por encima del gtk.css que GTK lee una sola vez, al abrir */
    colores = gtk_css_provider_new();
    gtk_style_context_add_provider_for_display(pantalla, GTK_STYLE_PROVIDER(colores),
                                               GTK_STYLE_PROVIDER_PRIORITY_USER + 1);
    vigia = g_file_monitor_file(archivo, G_FILE_MONITOR_WATCH_MOVES, NULL, NULL);
    if (vigia) g_signal_connect(vigia, "changed", G_CALLBACK(ha_cambiado), NULL);
    return G_SOURCE_REMOVE;
}

void nautilus_module_initialize(GTypeModule *modulo)
{
    static const GTypeInfo info = {.class_size = sizeof(TitanNautilusClass), .instance_size = sizeof(TitanNautilus)};
    static const GInterfaceInfo menu = {menu_init, NULL, NULL};
    tipo = g_type_module_register_type(modulo, G_TYPE_OBJECT, "TitanNautilus", &info, 0);
    g_type_module_add_interface(modulo, tipo, NAUTILUS_TYPE_MENU_PROVIDER, &menu);
    g_idle_add_full(G_PRIORITY_HIGH, aspecto, NULL, NULL);
}

void nautilus_module_shutdown(void) {}

void nautilus_module_list_types(const GType **tipos, int *cuantos)
{
    *tipos = &tipo;
    *cuantos = 1;
}
