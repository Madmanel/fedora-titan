# Menú de arranque de un Fedora instalado. Lo lee grub2-mkconfig a través de /etc/default/grub, que escribe el Instalador.
# Las entradas de otros sistemas salen en inglés, y no hay opción para evitarlo: se le da una copia corregida de /etc/grub.d.
if [ -n "${grub_mkconfig_dir:-}" ] && [ "$(id -u)" = 0 ] && rm -rf /run/titan-grub.d && cp -a "$grub_mkconfig_dir" /run/titan-grub.d; then
    if [ -f /run/titan-grub.d/30_os-prober ]; then
        case "$(sed -n 's/^LANG="*//p' /etc/locale.conf 2>/dev/null)" in
        ca*) avanzadas="Opcions avançades de %s" ;; en*) avanzadas="Advanced options for %s" ;; *) avanzadas="Opciones avanzadas de %s" ;;
        esac
        sed -i -e "s/gettext_printf \"Advanced options for %s\"/gettext_printf \"$avanzadas\"/" \
            -e "/^ *LONGNAME=.*cut -d ':' -f 2/s/\`\"\$/ | sed 's,^Windows Boot Manager\$,Windows,'\`\"/" \
            -e 's/gettext_printf "(on %s)"/gettext_printf "(%s)"/' /run/titan-grub.d/30_os-prober
    fi
    rm -f /run/titan-grub.d/30_uefi-firmware      # solo los sistemas: a los ajustes del equipo se entra con su tecla al encender
    grub_mkconfig_dir=/run/titan-grub.d
fi

# Con el logo y el fondo de la animación solo cuando el menú se ve, es decir, si hay otro sistema: el Instalador copia
# entonces el tema a /boot. Si no, «console» deja en pantalla el logo del equipo hasta la animación.
if [ -f /boot/grub2/themes/linux-titan/theme.txt ]; then
    GRUB_TERMINAL_OUTPUT=gfxterm
    GRUB_GFXMODE=auto
    GRUB_GFXPAYLOAD_LINUX=keep
    GRUB_THEME=/boot/grub2/themes/linux-titan/theme.txt
fi
