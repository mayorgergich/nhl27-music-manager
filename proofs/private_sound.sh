#!/bin/bash
# private_sound.sh FOLDER COMMAND... : runs COMMAND with its own sound system and message bus (PipeWire, WirePlumber, D-Bus).
# No hardware is opened, so nothing can be heard. The only output is a virtual one named "speakers".
D=$(realpath -m "$1"); shift; mkdir -p "$D"/{run,cfg/wireplumber/wireplumber.conf.d,state}; chmod 700 "$D/run"
cat > "$D/cfg/wireplumber/wireplumber.conf.d/10-no-hardware.conf" <<'C'
wireplumber.profiles = { main = { hardware.audio = disabled, hardware.bluetooth = disabled, hardware.video-capture = disabled, monitor.alsa = disabled, monitor.alsa-midi = disabled, monitor.bluez = disabled, monitor.bluez-midi = disabled, monitor.v4l2 = disabled, monitor.libcamera = disabled } }
C
cat > "$D/bus.conf" <<'C'
<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN" "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig><type>session</type><listen>unix:tmpdir=/tmp</listen><policy context="default"><allow send_destination="*" eavesdrop="true"/><allow eavesdrop="true"/><allow own="*"/></policy></busconfig>
C
cat > "$D/inner.sh" <<'C'
#!/bin/bash
pipewire > "$PRIV/pw.log" 2>&1 & a=$!; sleep .5; wireplumber > "$PRIV/wp.log" 2>&1 & b=$!; pipewire-pulse > "$PRIV/pp.log" 2>&1 & c=$!
for _ in $(seq 40); do pactl info >/dev/null 2>&1 && break; sleep .1; done
pactl load-module module-null-sink sink_name=speakers >/dev/null; sleep .5; pactl set-default-sink speakers
if [ "$(pactl list short sinks | cut -f2)" != speakers ]; then echo "another output is visible: stop"; r=9; else "$@"; r=$?; fi
kill $c $b $a; wait 2>/dev/null; exit $r
C
chmod +x "$D/inner.sh"
unset PULSE_SERVER PIPEWIRE_REMOTE PIPEWIRE_RUNTIME_DIR PULSE_RUNTIME_PATH DISPLAY WAYLAND_DISPLAY DBUS_SESSION_BUS_ADDRESS
export PRIV=$D HOME=$D XDG_RUNTIME_DIR=$D/run XDG_CONFIG_HOME=$D/cfg XDG_STATE_HOME=$D/state
exec dbus-run-session --config-file="$D/bus.conf" -- "$D/inner.sh" "$@"
