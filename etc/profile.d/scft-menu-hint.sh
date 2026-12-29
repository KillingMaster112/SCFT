# SC NEXUS: login SSH tidak membuka menu otomatis — cukup satu baris petunjuk.
# Menu dibuka manual dengan mengetik: menu
if [ -n "$PS1" ] && [ "$(id -u)" -eq 0 ] && [ -t 1 ] && [ -n "$SSH_CONNECTION" ]; then
    if [ -x /usr/local/sbin/menu ]; then
        printf "Ketik 'menu' untuk membuka dasbor SC NEXUS.\n"
    fi
fi
