#!/bin/sh
# Removes the Nimbotics engine that install.sh put on this computer.
#   curl --proto '=https' --tlsv1.2 -fsSL <release address>/uninstall.sh | sh
# It removes the engine, its launcher and its downloaded robot models, and forgets this computer's Library token.
# Your runs, files, log and settings stay unless you add --delete-data (with a pipe: `| sh -s -- --delete-data`).
# Only things the installer or the engine made are removed: other files in the folder are always left alone, and
# --delete-data deletes data only from a folder an engine has used (it holds the engine's database or log).
# Like install.sh, everything is in functions and the last line must arrive whole, so a cut-short download does nothing.

nb_pins() {
    nb_port=17860
    nb_site=https://nimbotics.net
}

nb_die() { printf 'Nimbotics uninstall stopped: %s\n' "$*" >&2; exit 1; }
nb_say() { printf '%s\n' "$*"; }

nb_options() {
    nb_delete_data=no
    nb_whole=no
    for nb_arg in "$@"; do
        case "$nb_arg" in
            --delete-data) nb_delete_data=yes ;;
            --end-of-script) nb_whole=yes ;;
            *) nb_die "unknown option $nb_arg. The only option is --delete-data." ;;
        esac
    done
    [ "$nb_whole" = yes ] || nb_die "the script was cut short while downloading, so nothing was removed. Run the command again."
}

nb_quote() { # print $1 as one single-quoted shell word
    printf "'%s'" "$(printf '%s' "$1" | sed "s/'/'\\\\''/g")"
}

nb_canonical() { # folder: its real path with links, "." and "//" resolved; fails when it does not exist
    (cd "$1" 2>/dev/null && pwd -P)
}

nb_owner() { # path [n]: who owns it, by name (or by number with n)
    # shellcheck disable=SC2012 # ls -ld is the one owner query that works the same on macOS and Linux
    ls -ld"${2:-}" "$1" 2>/dev/null | awk 'NR == 1 { print $3 }'
}

nb_paths() {
    [ -n "${HOME:-}" ] || nb_die "HOME is not set."
    nb_home=${NIMBOTICS_HOME:-$HOME/.nimbotics}
    case "$nb_home" in
        /*) ;;
        *) nb_die "NIMBOTICS_HOME must be an absolute path (it is $nb_home)." ;;
    esac
    nb_home=${nb_home%/}
    # Compared as real paths, so $HOME/. or // cannot pass for a folder of its own.
    nb_real=$(nb_canonical "${nb_home:-/}") || nb_real=$nb_home
    nb_real_home=$(nb_canonical "$HOME") || nb_real_home=${HOME%/}
    if [ -z "$nb_home" ] || [ "$nb_real" = / ] || [ "$nb_real" = "$nb_real_home" ]; then
        nb_die "NIMBOTICS_HOME must be a folder of its own, not / or your home folder itself."
    fi
    nb_lock="$nb_home/.install-lock" # held by a running install.sh (nb_take_lock)
}

nb_refuse_others_home() { # a home that is not this user's cannot be read or changed: say whose it is and the fix
    [ -e "$nb_home" ] || return 0
    nb_me=$(id -un)
    if [ "$(nb_owner "$nb_home" n)" != "$(id -u)" ] || [ ! -w "$nb_home" ] || [ ! -r "$nb_home" ]; then
        nb_die "$nb_home belongs to $(nb_owner "$nb_home"), not to you ($nb_me), probably from an install run with sudo. Make it yours again with: sudo chown -R $nb_me $(nb_quote "$nb_home")   then run this again without sudo."
    fi
}

nb_install_running() { # true while a live install.sh holds the lock
    nb_holder=$(cat "$nb_lock/pid" 2>/dev/null) || return 1
    case "$nb_holder" in '' | *[!0-9]*) return 1 ;; esac
    kill -0 "$nb_holder" 2>/dev/null
}

nb_engine_running() {
    nb_health=$(curl --proto '=http' --noproxy '*' --silent --max-time 2 \
        "http://127.0.0.1:$nb_port/api/health" </dev/null 2>/dev/null) || return 1
    case "$nb_health" in
        *'"mode":"engine"'* | *'"mode": "engine"'*) return 0 ;;
    esac
    return 1
}

nb_remove() { # path description: remove one thing and say so
    [ -e "$1" ] || [ -L "$1" ] || return 0
    rm -rf "$1" || nb_die "could not remove $1. Close any program using it and run this again."
    nb_say "Removed $2."
    nb_removed=yes
}

nb_remove_engine() {
    if [ -d "$nb_home/engine" ]; then
        if [ -f "$nb_home/engine/.nimbotics-engine" ]; then
            nb_remove "$nb_home/engine" "the engine, its Python and uv ($nb_home/engine)"
        else
            nb_say "Note: $nb_home/engine was not removed because the installer did not make it."
        fi
    fi
    nb_remove "$nb_home/bin/nimbotics-engine" "the nimbotics-engine command"
    rmdir "$nb_home/bin" 2>/dev/null || true
    # Model folders are named after the pinned Menagerie commit: 40 hexadecimal characters.
    for nb_models in "$nb_home/models"/*; do
        case "${nb_models##*/}" in
            *[!0-9a-f]*) continue ;;
        esac
        [ "${#nb_models}" -eq $((${#nb_home} + 8 + 40)) ] || continue
        nb_remove "$nb_models" "the downloaded robot models ($nb_models)"
    done
    rmdir "$nb_home/models" 2>/dev/null || true
    nb_remove "$nb_lock" "a lock left by an install that was stopped" # no live install holds it (checked first)
}

nb_forget_token() {
    nb_remove "$nb_home/library_token.json" "this computer's Library token"
    nb_remove "$nb_home/library_token.tmp" "a half-written Library token"
}

nb_engine_used() { # the engine's own database or log: proof that the data here is the engine's to delete
    [ -e "$nb_home/nimbotics.db" ] || [ -e "$nb_home/logs/engine.log" ]
}

nb_remove_data() {
    if ! nb_engine_used; then
        nb_say "Note: $nb_home holds no engine data (no nimbotics.db or logs/engine.log), so nothing else there was deleted."
        return 0
    fi
    for nb_name in nimbotics.db nimbotics.db-wal nimbotics.db-shm nimbotics.db-journal artifacts uploads logs \
        engine.lock .env; do
        nb_remove "$nb_home/$nb_name" "$nb_home/$nb_name"
    done
    if rmdir "$nb_home" 2>/dev/null; then nb_say "Removed the empty folder $nb_home."; fi
}

nb_finish() {
    [ "$nb_removed" = yes ] || nb_say "Nothing to remove: no Nimbotics engine was found in $nb_home."
    nb_say "Your shell files and PATH were not changed (the installer never changes them)."
    if [ "$nb_delete_data" = no ] && [ -d "$nb_home" ]; then
        nb_say "Your runs, files, log and settings are kept in $nb_home."
        nb_say "To delete them too, run this again with --delete-data (with a pipe: | sh -s -- --delete-data)."
    fi
    nb_say "If this computer was connected to the Library, also disconnect it there: open $nb_site/engine,"
    nb_say "sign in, and press Disconnect next to this computer. Deleting the token here does not do that."
}

nb_main() {
    set -eu
    nb_pins
    nb_options "$@"
    nb_paths
    if command -v curl >/dev/null 2>&1 && nb_engine_running; then
        nb_die "a Nimbotics engine is running on this computer. Stop it (Ctrl+C in its window), then run this again."
    fi
    nb_refuse_others_home
    if nb_install_running; then
        nb_die "an install is running for $nb_home, perhaps in another window. Wait for it to finish, then run this again."
    fi
    nb_removed=no
    if [ -d "$nb_home" ]; then
        nb_remove_engine
        nb_forget_token
        [ "$nb_delete_data" = no ] || nb_remove_data
    fi
    nb_finish
}

nb_main "$@" --end-of-script
