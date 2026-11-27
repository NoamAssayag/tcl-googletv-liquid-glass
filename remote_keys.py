#!/usr/bin/env python3
"""Touches Netflix / YouTube / Prime Video de la télécommande TCL.

Sans l'ancien lanceur Google TV, ces touches ne font plus rien. La télé TCL a son propre tableau de raccourcis
(réglages globaux CustomKey_<code>) : on y associe chaque touche à son app. Aucun service d'accessibilité.

Usage: remote_keys.py apply|restore <IP:port> <dossier de sauvegarde>
"""
import json
import os
import shlex
import subprocess
import sys
import time

KEYS = {
    4062: ("KEYCODE_TCL_NETFLIX", "com.netflix.ninja"),
    4065: ("KEYCODE_TCL_YOUTUBE", "com.google.android.youtube.tv"),
    190: ("KEYCODE_BUTTON_3", "com.google.android.youtube.tv"),  # touche YouTube de certaines télécommandes
    4099: ("KEYCODE_TCL_PRIMEVIDEO", "com.amazon.amazonvideo.livingroom"),
}


def adb(tv, command):
    for attempt in range(3):  # la connexion Wi-Fi peut tomber un instant
        run = subprocess.run(["adb", "-s", tv, "shell", command], capture_output=True, text=True)
        if run.returncode == 0:
            return run.stdout.strip()
        subprocess.run(["adb", "disconnect", tv], capture_output=True)
        time.sleep(3)
        subprocess.run(["adb", "connect", tv], capture_output=True)
        time.sleep(2)
    sys.exit(f"La télé ne répond pas ({run.stderr.strip()}). Relance la commande.")


def get(tv, name):
    value = adb(tv, f"settings get global {name}")
    return None if value == "null" else value


def put(tv, name, value):
    if value is None:
        adb(tv, f"settings delete global {name}")
    else:
        adb(tv, f"settings put global {name} {shlex.quote(value)}")


def apply(tv, backup):
    current = get(tv, "CustomKeyList")
    if current is None:
        print("Cette télé n'a pas de tableau de raccourcis TCL (CustomKeyList): touches non modifiées.")
        return
    saved = os.path.join(backup, "remote_keys_before.json")
    if not os.path.exists(saved):  # ne jamais écraser l'état d'origine
        state = {"CustomKeyList": current, "keys": {str(c): get(tv, f"CustomKey_{c}") for c in KEYS}}
        with open(saved, "w") as f:
            json.dump(state, f)
    added = []
    for code, (name, package) in KEYS.items():
        component = adb(tv, "cmd package resolve-activity --brief -a android.intent.action.MAIN "
                            f"-c android.intent.category.LEANBACK_LAUNCHER {package} | tail -1")
        if not component.startswith(package + "/"):
            print(f"  {package} absent: touche {code} ignorée")
            continue
        intent = ("#Intent;action=android.intent.action.MAIN;category=android.intent.category.LEANBACK_LAUNCHER;"
                  f"launchFlags=0x10000000;component={component};end")
        entry = {"behavior": [{"appnotinstall": {"intent": f"market://details?id={package}#Intent;"
                                                           "package=com.android.vending;end", "type": 1},
                               "intent": intent, "isGoogle": False, "keyaction": 1, "type": 1, "windowmutex": ""}],
                 "keycode": code, "keycodename": name}
        put(tv, f"CustomKey_{code}", json.dumps(entry, separators=(",", ":")))
        added.append(code)
        print(f"  touche {code} -> {package}")
    codes = json.loads(current)
    codes += [c for c in added if c not in codes]
    put(tv, "CustomKeyList", json.dumps(codes, separators=(",", ":")))


def restore(tv, backup):
    saved = os.path.join(backup, "remote_keys_before.json")
    if not os.path.exists(saved):
        return
    with open(saved) as f:
        state = json.load(f)
    for code, value in state["keys"].items():
        put(tv, f"CustomKey_{code}", value)
    put(tv, "CustomKeyList", state["CustomKeyList"])
    print("touches de la télécommande remises comme avant")


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] not in ("apply", "restore"):
        sys.exit(__doc__)
    {"apply": apply, "restore": restore}[sys.argv[1]](sys.argv[2], sys.argv[3])
