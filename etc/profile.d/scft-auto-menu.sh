# SC NEXUS: buka menu otomatis saat login SSH root (interaktif)
if [ -n "$PS1" ] && [ "$(id -u)" -eq 0 ] && [ -t 1 ] && [ -z "$SCFT_MENU_OFF" ]; then
    case "$SSH_CONNECTION" in
        "") ;;
        *) if [ -x /usr/local/sbin/menu ]; then
               /usr/local/sbin/menu
               echo "Ketik 'menu' untuk membuka dasbor lagi."
           fi ;;
    esac
fi
