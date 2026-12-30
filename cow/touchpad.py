"""Apply GNOME's touchpad click and scroll settings through River. CoW leaves hardware defaults.

Speaks just enough of the Wayland wire format for river_libinput_config_v1, whose
numbers below come from River 0.5.1's protocol files. Stays running for hotplug.
"""
import os
import socket
import struct
import subprocess
import sys

CLICK = {"areas": 1, "fingers": 2, "none": 0}
# Requests and events of river_libinput_device_v1.
SET_TAP, SET_NATURAL, SET_CLICK = 2, 11, 13
REMOVED, TAP_SUPPORT, TAP_CURRENT, CLICK_SUPPORT, CLICK_CURRENT = 0, 5, 7, 31, 33
NATURAL_SUPPORT, NATURAL_CURRENT = 25, 27
CURRENT = {TAP_CURRENT: "tap", NATURAL_CURRENT: "natural", CLICK_CURRENT: "click"}


def wanted():
    def get(key):
        return subprocess.run(["gsettings", "get", "org.gnome.desktop.peripherals.touchpad", key],
                              capture_output=True, text=True, timeout=5).stdout.strip().strip("'")
    return {"tap": int(get("tap-to-click") != "false"), "click": CLICK.get(get("click-method")),
            "natural": int(get("natural-scroll") != "false")}


def message(obj, opcode, body=b""):
    return struct.pack("=II", obj, (8 + len(body)) << 16 | opcode) + body


def string(text):
    data = text.encode() + b"\0"
    return struct.pack("=I", len(data)) + data + b"\0" * (-len(data) % 4)


class Client:
    REGISTRY, MANAGER, CONFIG = 2, 3, 4

    def __init__(self, send, want, log=print):
        self.send, self.want, self.log = send, want, log
        self.next, self.devices, self.results, self.found = 5, set(), {}, set()
        self.pads = set()   # only touchpads support tapping, which River reports first
        send(message(1, 1, struct.pack("=I", self.REGISTRY)))

    def bind(self, name, interface, new):
        self.send(message(self.REGISTRY, 0, struct.pack("=I", name) + string(interface) +
                          struct.pack("=II", 1, new)))

    def set(self, device, opcode, value, label):
        self.results[self.next] = f"{label}={value}"
        self.send(message(device, opcode, struct.pack("=II", self.next, value)))
        self.next += 1

    def event(self, obj, opcode, body):
        value = struct.unpack_from("=I", body)[0] if len(body) >= 4 else 0
        if obj == 1 and opcode == 0:
            raise RuntimeError("Wayland error: " + body[12:].rstrip(b"\0").decode(errors="replace"))
        if obj == self.REGISTRY and opcode == 0:
            size = struct.unpack_from("=I", body, 4)[0]
            name = body[8:8 + size - 1].decode()
            # Device events refer to input manager objects, so that is bound first.
            if name in ("river_input_manager_v1", "river_libinput_config_v1"):
                self.found.add(name)
                self.globals = getattr(self, "globals", {}) | {name: value}
                if len(self.found) == 2:
                    self.bind(self.globals["river_input_manager_v1"], "river_input_manager_v1", self.MANAGER)
                    self.bind(self.globals["river_libinput_config_v1"], "river_libinput_config_v1", self.CONFIG)
        elif obj == self.CONFIG and opcode == 1:
            self.devices.add(value)
        elif obj in self.devices:
            if opcode == REMOVED:
                self.devices.discard(obj)
                self.pads.discard(obj)
                self.send(message(obj, 0))
            elif opcode == TAP_SUPPORT and value:
                self.pads.add(obj)
                self.set(obj, SET_TAP, self.want["tap"], "tap")
            elif opcode == NATURAL_SUPPORT and value and obj in self.pads:
                self.set(obj, SET_NATURAL, self.want["natural"], "natural")
            elif opcode == CLICK_SUPPORT and self.want["click"] and value & self.want["click"]:
                self.set(obj, SET_CLICK, self.want["click"], "click")
            elif opcode in CURRENT:
                self.log("current", CURRENT[opcode], value)
        elif obj in self.results:
            self.log(self.results.pop(obj), ("applied", "unsupported", "invalid")[opcode])


def main():
    path = os.path.join(os.environ["XDG_RUNTIME_DIR"], os.environ["WAYLAND_DISPLAY"])
    with socket.socket(socket.AF_UNIX) as sock:
        sock.connect(path)
        client = Client(sock.sendall, wanted(), lambda *a: print("touchpad:", *a, flush=True))
        data = b""
        while chunk := sock.recv(65536):
            data += chunk
            while len(data) >= 8:
                obj, word = struct.unpack_from("=II", data)
                if len(data) < word >> 16:
                    break
                client.event(obj, word & 0xffff, data[8:word >> 16])
                data = data[word >> 16:]


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, KeyError) as error:
        sys.exit(f"touchpad: {error}")
