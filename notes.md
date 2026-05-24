# client-manager dev notes

Host: Ubuntu 24.04, QEMU 8.2.2.

## Linux host packages

```bash
sudo apt install \
    qemu-system-x86 qemu-utils qemu-system-gui \
    qemu-system-common  `# ships /usr/lib/qemu/qemu-bridge-helper` \
    bridge-utils iproute2 \
    iptables \
    pipewire pipewire-pulse  `# pulls in pulse-compat shim used by -audiodev pa` \
    python3-venv
```

KVM: confirm `/dev/kvm` exists and your user is in the `kvm` group
(`sudo usermod -aG kvm $USER`, log out/in). Without it QEMU falls back to TCG
software emulation and Windows boot takes minutes.

Bridge helper: `/usr/lib/qemu/qemu-bridge-helper` must be setuid root if you
ever want QEMU to attach taps itself (`sudo chmod u+s …`). The manager
currently uses `script=no,downscript=no`, so it does NOT use the helper —
taps must be pre-created and pre-bridged out-of-band (see bridge section).

ACL for `qemu-bridge-helper` (only relevant if you switch to using it):
`/etc/qemu/bridge.conf` must contain `allow br-untrusted`.

## Windows XP guest drivers

The manager's argv exposes: `vmware-svga`, `intel-hda` + `hda-duplex`,
`rtl8139`, PIIX3 IDE. XP needs:

| Device           | XP inbox? | What to install                                          |
|------------------|-----------|----------------------------------------------------------|
| PIIX3 IDE        | yes       | nothing                                                  |
| RTL8139 NIC      | yes       | nothing                                                  |
| VMware SVGA II   | **no**    | `VMware SVGA II` driver from VMware Tools 10.x for XP    |
| Intel HD Audio   | **no**    | Microsoft UAA Bus Driver (KB888111) + Realtek HDA codec  |

Caveats:

- Without the VMware SVGA II driver XP falls back to generic VGA at 640x480 /
  800x600 / 1024x768 in low color depth. Fine for a screenshot, painful for
  anything else.
- KB888111 is the UAA bus driver XP SP3 needs before any HDA codec driver
  installs. Slipstreamed into most "XP SP3 + post-SP3 updates" install media.
- The Realtek HDA codec driver matches the `hda-duplex` codec the manager
  attaches. A "no audio output device" in the tray after install almost
  always means UAA is missing.
- The `intel-hda` controller + `hda-duplex` combo is also what dev VM uses
  below, so once the golden has these drivers the dev image and the
  production fleet share the same audio stack.

Stash these in `goldens/winxp/drivers.iso` (or whatever ad-hoc ISO) and mount
via `cdrom:` on first boot so sysprep can pick them up.

## Suggested dev VM for Windows XP

15 GB disk, 512 MB RAM, 1024x768, audio to host sound card.

```bash
# one-time
qemu-img create -f qcow2 winxp-dev.qcow2 15G

# install run — boot from install ISO
qemu-system-x86_64 \
    -enable-kvm -cpu host \
    -m 512 -smp 1 \
    -drive file=winxp-dev.qcow2,if=ide,format=qcow2 \
    -cdrom /path/to/winxp-sp3.iso \
    -boot order=cd,menu=on \
    -vga vmware \
    -audiodev pa,id=snd0 \
    -device intel-hda \
    -device hda-duplex,audiodev=snd0 \
    -netdev user,id=net0 \
    -device rtl8139,netdev=net0 \
    -display gtk,grab-on-hover=on \
    -rtc base=localtime
```

Notes:

- `-smp 1` for XP install — XP's ACPI HAL doesn't always re-detect MP cleanly
  if you start with 1 and bump later. Pick the final count up-front; 1 is
  safest, 2 works on XP Pro.
- 1024x768 is set inside the guest via Display Properties → Settings after
  the VMware SVGA II driver is installed. Generic VGA tops out lower.
- `-audiodev pa` talks to PulseAudio; `pipewire-pulse` makes that work
  transparently on 24.04. Swap to `-audiodev pipewire,id=snd0` if you want
  native PipeWire (fewer hops).
- `-rtc base=localtime` matches what XP expects (it writes localtime to the
  RTC); without it the clock skips by your TZ offset on every boot.
- `-display gtk` gives a real window with input grab. Replace with `-vnc
  127.0.0.1:0` to match how the manager runs the same image headless.
- For subsequent boots drop `-cdrom` and `-boot`.

## "Dangerous" bridge (`br-untrusted`)

Goal: VMs talk to each other on an L2 segment, host has no L3 presence, no
packets reach the LAN or upstream Internet. The bridge is a **host-level
prereq** — set it up once, before the manager runs. The manager does not
create, tear down, or sanity-check it.

### One-time host setup

```bash
# bridge with no IP — host has no address on this segment
sudo ip link add name br-untrusted type bridge
sudo ip link set br-untrusted up

# no IPv6 leaks
sudo sysctl -w net.ipv6.conf.br-untrusted.disable_ipv6=1

# never forward off the bridge
sudo iptables -I FORWARD -i br-untrusted ! -o br-untrusted -j DROP
sudo iptables -I FORWARD ! -i br-untrusted -o br-untrusted -j DROP

# do not let bridged traffic reach host sockets
sudo iptables -I INPUT -i br-untrusted -j DROP

# kill bridge -> netfilter hairpinning (so the rules above can't be
# bypassed via netfilter on the bridge code path)
sudo modprobe br_netfilter
sudo sysctl -w net.bridge.bridge-nf-call-iptables=1
```

Persist via `/etc/systemd/network/br-untrusted.netdev` + `.network`, or a
`/etc/sysctl.d/99-br-untrusted.conf` for the sysctls.

### Optional: fake services on the bridge

If a sample expects DHCP / DNS / HTTP to phone home, run a sinkhole on a
second interface or VM that lives only on the bridge. **Don't** give
`br-untrusted` itself an IP on the host — that puts the host's network stack
inside the dirty segment.

### Sanity checks before you trust it

```bash
# from a guest on br-untrusted, none of these should answer
ping -c1 192.168.1.1     # your LAN gateway
ping -c1 8.8.8.8         # upstream
curl http://169.254.169.254/   # cloud metadata, just in case

# from the host, this should show no addresses on br-untrusted
ip -br addr show br-untrusted

# and the forwarding rules
sudo iptables -S FORWARD | grep br-untrusted
```

If any of those pings answer, stop and fix the rules before booting the next
sample.
