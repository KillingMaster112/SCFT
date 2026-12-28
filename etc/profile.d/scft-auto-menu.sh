# SC NEXUS: buka menu otomatis saat login SSH root (interaktif)
if [ -n "$PS1" ] && [ "$(id -u)" -eq 0 ] && [ -t 1 ] && [ -z "$SCFT_MENU_OFF" ]; then
    case "$SSH_CONNECTION" in
        "") ;;
        *) [ -x /usr/local/sbin/menu ] && exec /usr/local/sbin/menu ;;
    esac
fi
