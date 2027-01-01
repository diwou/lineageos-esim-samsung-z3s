# ADB slot test helper for 1798726561 only

Compile the Java source with a local JDK and Android SDK Build Tools.
Set D8 to the absolute path of d8. Run in this directory.

```sh
set -e
tmp=$(mktemp -d)
javac --release 8 -d "$tmp" Z3sRoute.java
"$D8" --min-api 30 --output "$tmp" "$tmp/Z3sRoute.class"
cp __main__.py "$tmp"
python3 -m zipapp "$tmp" -o "$HOME/z3s-slot.zip"
python3 "$HOME/z3s-slot.zip"
```

Without arguments the program only reads slot status. On the original
userdebug test build, with root ADB and exactly one SM-G988B connected,
`--tray` requests SIM 2, `--internal` requests the built-in eUICC. This
changes the routing of the second modem and can interrupt both lines.
Do not use during a call. The tool does not delete subscriptions.
The new Settings prototype uses the Android framework API directly.
