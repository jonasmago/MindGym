"""Connect several Muse headbands at once and stream each to the Mind Gym under
its own name (e.g. MuseS-1234), so the players can be told apart.

Run with the muselsl environment:  .venv-muse-gen2/bin/python muse_multi.py [count] [name]
"""
import signal
import subprocess
import sys
import threading
import time



def fix_lost_packets():
    """muselsl 2.5.3 moves its clock two packets (94 ms) too far each time Bluetooth loses
    data, and jumps when the 16-bit packet counter wraps around during a loss. Correct the
    sample count just before it handles the packet. (Older Muses; Athena has its own code.)"""
    from muselsl.muse import Muse
    original = Muse._handle_eeg

    def handle(self, handle_id, data):
        if handle_id == 35 and not self.first_sample and self.last_tm != 0:  # last channel of a packet
            step = int.from_bytes(data[:2], "big") - self.last_tm
            if step not in (1, -65535):
                lost = (step - 1) % 65536
                if lost > 2560:  # over two minutes "lost" means a repeated or late packet
                    lost = 0
                self.sample_index += 12 * lost - 12 * (step + 1)  # muselsl then adds 12 * (step + 1)
        original(self, handle_id, data)

    Muse._handle_eeg = handle


def run_one(address, name):
    """Stream one headband, reconnecting whenever it drops, until Ctrl+C."""
    stopping = []

    def on_int(*_):
        stopping.append(True)
        raise KeyboardInterrupt

    signal.signal(signal.SIGINT, on_int)

    # muselsl calls every stream "Muse"; use the headband's own name instead. Each stream is
    # made once and reused after a reconnect, so the hub never sees a dead duplicate.
    outlets = {}

    def named_outlet(desc, addr):
        if desc.name in outlets:
            return outlets[desc.name]
        info = ms_outlet.StreamInfo(name, desc.stype, desc.n_channels, desc.rate, "float32", f"Muse{addr}")
        channels = info.desc().append_child("channels")
        for label in desc.channel_names:
            channels.append_child("channel").append_child_value("label", label)
        outlets[desc.name] = ms_outlet.StreamOutlet(info, desc.chunk)
        return outlets[desc.name]

    import muselsl.lsl_outlet as ms_outlet
    stream_module = sys.modules["muselsl.stream"]
    stream_module.build_outlet = named_outlet
    fix_lost_packets()
    while not stopping:
        try:
            stream_module.stream(address, name=name, preset=21, lsl_time=True, retries=3)
            if not stopping:
                print("Lost the headband, reconnecting...", flush=True)
                time.sleep(2)
        except KeyboardInterrupt:
            break
        except Exception as e:
            print(f"Problem: {e}. Trying again...", flush=True)
            time.sleep(2)


def relay(proc, name):
    for line in proc.stdout:
        if "INFO|" not in line:
            print(f"[{name}] {line}", end="", flush=True)


def main():
    want = int(sys.argv[1]) if len(sys.argv) > 1 else 2
    only = sys.argv[2] if len(sys.argv) > 2 else None  # connect just the headband with this name
    list_muses = sys.modules["muselsl.stream"].list_muses
    found = {}
    while len(found) < want:
        for m in list_muses():
            if only in (None, m["name"]):
                found[m["address"]] = m["name"]
        if len(found) < want:
            print(f"\nFound {len(found)} of {want} headbands. Searching again. Check that each one is on,\n"
                  "not connected to a phone, and not already streaming in another window.\n", flush=True)
    players = sorted(found.items(), key=lambda kv: kv[1])[:want]
    print("\nPlayers (the name is printed inside the headband):")
    for i, (_, name) in enumerate(players):
        print(f"  {name}" + (f": {'left' if i % 2 == 0 else 'right'} side in Tug of war" if want > 1 else ""))
    print("\nLeave this window open while you play. Press Ctrl+C to stop.\n", flush=True)
    procs = []
    for address, name in players:
        p = subprocess.Popen([sys.executable, "-u", __file__, "--one", address, name],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        threading.Thread(target=relay, args=(p, name), daemon=True).start()
        procs.append(p)
        time.sleep(4)  # let one finish connecting before the next starts
    for p in procs:
        p.wait()


if __name__ == "__main__":
    import muselsl.stream  # noqa: F401  (the package also exports a function with this name)
    try:
        if len(sys.argv) == 4 and sys.argv[1] == "--one":
            run_one(sys.argv[2], sys.argv[3])
        else:
            main()
    except KeyboardInterrupt:
        time.sleep(1)  # give the headbands a moment to stop cleanly
        print("\nStopped.")
