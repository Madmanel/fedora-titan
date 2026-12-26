/* Parte común de los motores de pantalla remota (rdp.c y vnc.c).
 *
 * Cada sesión es un proceso: la ventana (oliba_pantalla.py) lo lanza y habla con él por la entrada y la
 * salida estándar, una orden por línea; los textos van en base64. Si se cierra la entrada, el motor acaba:
 * nunca queda nada en marcha. La imagen va en memoria compartida (memfd) que la ventana abre por
 * /proc/PID/fd/N, así que no se copia.
 *
 * Órdenes que recibe                       Avisos que envía
 *   equipo|usuario|clave TEXTO               imagen FD ANCHO ALTO PASO
 *   puerto|sonido|portapapeles|teclado N     zona X Y ANCHO ALTO   (se responde con «listo»)
 *   tamano ANCHO ALTO                        puntero ANCHO ALTO PX PY RGBA | puntero 0 | puntero
 *   conectar                                 texto TEXTO
 *   raton X Y BOTONES (1 izq, 2 central,     certificado HUELLA ASUNTO   (se responde con «acepto 0|1»)
 *         4 der, 8 atrás, 16 adelante)       pide_clave USUARIO?   (se responde con «usuario» y «clave»)
 *   rueda X Y VERTICAL HORIZONTAL            conectado
 *   tecla EVDEV KEYSYM ABAJO                 fallo CODIGO TEXTO   (clave, red, equipo, certificado, otro)
 *   bloqueos MAYUS NUM                       fin
 *   texto TEXTO
 *   listo
 */
#ifndef OLIBA_MOTOR_H
#define OLIBA_MOTOR_H

#define _GNU_SOURCE
#include <errno.h>
#include <pthread.h>
#include <signal.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <unistd.h>

#define MAX_TEXTO (4 * 1024 * 1024)

/* ------------------------------------------------------------------ base64 */

static const char B64[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

static char *a_base64(const void *datos, size_t n)
{
    const uint8_t *d = datos;
    char *s = malloc((n + 2) / 3 * 4 + 1), *p = s;
    if (!s)
        return NULL;
    for (size_t i = 0; i < n; i += 3) {
        uint32_t v = (uint32_t)d[i] << 16 | (i + 1 < n ? d[i + 1] << 8 : 0) | (i + 2 < n ? d[i + 2] : 0);
        *p++ = B64[v >> 18];
        *p++ = B64[v >> 12 & 63];
        *p++ = i + 1 < n ? B64[v >> 6 & 63] : '=';
        *p++ = i + 2 < n ? B64[v & 63] : '=';
    }
    *p = 0;
    return s;
}

/* Siempre devuelve una cadena acabada en cero (vacía si no hay nada). */
static char *de_base64(const char *s)
{
    size_t n = s ? strlen(s) : 0, k = 0;
    char *r = malloc(n / 4 * 3 + 4);
    uint32_t v = 0;
    int bits = 0;
    if (!r)
        abort();
    for (size_t i = 0; i < n; i++) {
        const char *p = strchr(B64, s[i]);
        if (!p || !*p)
            break;
        v = v << 6 | (uint32_t)(p - B64);
        if ((bits += 6) >= 8)
            r[k++] = (char)(v >> (bits -= 8) & 255);
    }
    r[k] = 0;
    return r;
}

/* ------------------------------------------------------------------ avisos a la ventana */

static pthread_mutex_t cerrojo_salida = PTHREAD_MUTEX_INITIALIZER;
static FILE *salida;            /* la salida original: las bibliotecas escriben en stdout */

__attribute__((format(printf, 1, 2))) static void avisar(const char *fmt, ...)
{
    va_list a;
    pthread_mutex_lock(&cerrojo_salida);
    va_start(a, fmt);
    vfprintf(salida, fmt, a);
    va_end(a);
    fputc('\n', salida);
    fflush(salida);
    pthread_mutex_unlock(&cerrojo_salida);
}

static void avisar_texto(const char *aviso, const char *texto, size_t n)
{
    char *b = a_base64(texto, n);
    if (b)
        avisar("%s %s", aviso, b);
    free(b);
}

static void fallo(const char *codigo, const char *texto)
{
    char *b = a_base64(texto ? texto : "", texto ? strlen(texto) : 0);
    avisar("fallo %s %s", codigo, b ? b : "");
    free(b);
}

static void preparar_motor(void)
{
    signal(SIGPIPE, SIG_IGN);
    prctl(PR_SET_PDEATHSIG, SIGTERM);
    salida = fdopen(dup(STDOUT_FILENO), "w");
    if (!salida || dup2(STDERR_FILENO, STDOUT_FILENO) < 0)
        exit(1);
}

/* ------------------------------------------------------------------ órdenes de la ventana */

static char *b_ent;             /* lo leído y aún sin atender */
static size_t n_ent, cap_ent;

/* Una orden completa ya leída, o NULL. Vale hasta la siguiente llamada. */
static char *orden_lista(void)
{
    static char *linea;
    char *fin = n_ent ? memchr(b_ent, '\n', n_ent) : NULL;
    if (!fin)
        return NULL;
    size_t n = (size_t)(fin - b_ent);
    free(linea);
    linea = strndup(b_ent, n);
    n_ent -= n + 1;
    memmove(b_ent, fin + 1, n_ent);
    return linea;
}

/* Lee lo que haya (espera si no hay nada). false: la ventana se ha cerrado. */
static bool leer_ordenes(void)
{
    if (cap_ent - n_ent < 65536) {
        char *nuevo = cap_ent > 2 * MAX_TEXTO ? NULL : realloc(b_ent, cap_ent * 2 + 131072);
        if (!nuevo)
            return false;
        b_ent = nuevo;
        cap_ent = cap_ent * 2 + 131072;
    }
    ssize_t n;
    do
        n = read(STDIN_FILENO, b_ent + n_ent, cap_ent - n_ent);
    while (n < 0 && errno == EINTR);
    if (n <= 0)
        return false;
    n_ent += (size_t)n;
    return true;
}

static char *esperar_orden(void)
{
    char *o;
    while (!(o = orden_lista()))
        if (!leer_ordenes())
            return NULL;
    return o;
}

/* Devuelve lo que sigue a «nombre » si la orden es esa. */
static const char *es(const char *orden, const char *nombre)
{
    size_t n = strlen(nombre);
    if (strncmp(orden, nombre, n) || (orden[n] && orden[n] != ' '))
        return NULL;
    return orden[n] ? orden + n + 1 : orden + n;
}

/* ------------------------------------------------------------------ datos de la conexión */

static struct {
    char *equipo, *usuario, *clave;
    int puerto, ancho, alto, sonido, portapapeles;
    unsigned teclado;
} con = { .ancho = 1280, .alto = 720, .portapapeles = 1 };

static void cambiar(char **donde, const char *b64)
{
    if (*donde)
        explicit_bzero(*donde, strlen(*donde));
    free(*donde);
    *donde = de_base64(b64);
}

static bool orden_de_datos(const char *o)
{
    const char *a;
    if ((a = es(o, "equipo")))
        cambiar(&con.equipo, a);
    else if ((a = es(o, "usuario")))
        cambiar(&con.usuario, a);
    else if ((a = es(o, "clave")))
        cambiar(&con.clave, a);
    else if ((a = es(o, "puerto")))
        con.puerto = atoi(a);
    else if ((a = es(o, "sonido")))
        con.sonido = atoi(a);
    else if ((a = es(o, "portapapeles")))
        con.portapapeles = atoi(a);
    else if ((a = es(o, "teclado")))
        con.teclado = (unsigned)strtoul(a, NULL, 0);
    else
        return false;
    return true;
}

/* Datos iniciales, hasta «conectar». */
static bool leer_datos(void)
{
    char *o;
    while ((o = esperar_orden())) {
        const char *a;
        if (es(o, "conectar"))
            return con.equipo && *con.equipo;
        if ((a = es(o, "tamano")))
            sscanf(a, "%d %d", &con.ancho, &con.alto);
        else
            orden_de_datos(o);
    }
    return false;
}

/* ------------------------------------------------------------------ imagen compartida */

static int fd_imagen = -1;
static uint8_t *imagen;
static size_t n_imagen;

/* Prepara una imagen nueva de 32 bits por punto. La anterior la suelta quien la usaba. */
static uint8_t *crear_imagen(int ancho, int alto)
{
    if (ancho < 1 || alto < 1 || ancho > 16384 || alto > 16384)
        return NULL;
    size_t n = (size_t)ancho * 4 * (size_t)alto;
    int fd = memfd_create("oliba-pantalla", MFD_CLOEXEC);
    if (fd < 0)
        return NULL;
    uint8_t *m = ftruncate(fd, (off_t)n) ? MAP_FAILED : mmap(NULL, n, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (m == MAP_FAILED) {
        close(fd);
        return NULL;
    }
    if (fd_imagen >= 0)
        close(fd_imagen);
    fd_imagen = fd;
    imagen = m;
    n_imagen = n;
    return m;
}

/* ------------------------------------------------------------------ zonas cambiadas */

/* Mientras la ventana no responde «listo» se van juntando: así una red rápida no la satura. */
static pthread_mutex_t cerrojo_zona = PTHREAD_MUTEX_INITIALIZER;
static int zx1, zy1, zx2, zy2;
static bool hay_zona, pintando;

static void enviar_zona(void)
{
    if (hay_zona && !pintando) {
        avisar("zona %d %d %d %d", zx1, zy1, zx2 - zx1, zy2 - zy1);
        hay_zona = false;
        pintando = true;
    }
}

static void juntar_zona(int x, int y, int an, int al)
{
    pthread_mutex_lock(&cerrojo_zona);
    if (!hay_zona) {
        zx1 = x, zy1 = y, zx2 = x + an, zy2 = y + al;
        hay_zona = true;
    } else {
        zx1 = x < zx1 ? x : zx1;
        zy1 = y < zy1 ? y : zy1;
        zx2 = x + an > zx2 ? x + an : zx2;
        zy2 = y + al > zy2 ? y + al : zy2;
    }
    pthread_mutex_unlock(&cerrojo_zona);
}

static void soltar_zona(bool listo)
{
    pthread_mutex_lock(&cerrojo_zona);
    if (listo)
        pintando = false;
    enviar_zona();
    pthread_mutex_unlock(&cerrojo_zona);
}

static void avisar_imagen(int ancho, int alto)
{
    pthread_mutex_lock(&cerrojo_zona);
    hay_zona = false;
    pintando = false;
    avisar("imagen %d %d %d %d", fd_imagen, ancho, alto, ancho * 4);
    pthread_mutex_unlock(&cerrojo_zona);
}

#endif
