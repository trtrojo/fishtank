# Isolated QEMU Bridge Setup

A virtual L2 segment for VMs, isolated from the host and from the rest of the
world. The host has no IP on the bridge and no physical NIC is enslaved to it,
so isolation is topological — there is nowhere for VM traffic to go except
other ports on the bridge. Firewall rules, sysctls, and `br_netfilter` are
included as defense-in-depth against future misconfiguration (someone giving
the bridge an IP, attaching an uplink, etc.).

## Architecture

```
        ┌─────────────────────────────────────┐
        │  br-untrusted  (no IP, no uplink)   │
        │   ┌──────┐   ┌──────┐   ┌──────┐    │
        │   │tap-A │   │tap-B │   │tap-C │    │
        │   └──┬───┘   └──┬───┘   └──┬───┘    │
        └──────│──────────│──────────│────────┘
               │          │          │
            qemu(A)    qemu(B)    qemu(C)
```

VMs on the bridge can talk to each other at L2 as if connected to the same
switch. They cannot reach the host, the LAN, or the internet.

## Host setup files

### Kernel module

`/etc/modules-load.d/br_netfilter.conf`

```
br_netfilter
```

### Sysctls

`/etc/sysctl.d/99-br-untrusted.conf`

```
net.ipv6.conf.br-untrusted.disable_ipv6 = 1
net.bridge.bridge-nf-call-iptables  = 1
net.bridge.bridge-nf-call-ip6tables = 1
net.bridge.bridge-nf-call-arptables = 1
```

The `net.bridge.*` keys only exist once `br_netfilter` is loaded.

### Bridge device

`/etc/systemd/network/10-br-untrusted.netdev`

```
[NetDev]
Name=br-untrusted
Kind=bridge

[Bridge]
STP=false
```

`/etc/systemd/network/10-br-untrusted.network`

```
[Match]
Name=br-untrusted

[Network]
DHCP=no
LinkLocalAddressing=no
IPv6AcceptRA=no
LLDP=no
EmitLLDP=no
LLMNR=no
MulticastDNS=no

[Link]
RequiredForOnline=no
```

### Per-VM tap

One pair per VM. Change `Name=` and `User=` to fit. `User=` is the account
that will run qemu against this tap.

`/etc/systemd/network/20-tap-vm1.netdev`

```
[NetDev]
Name=tap-vm1
Kind=tap

[Tap]
User=qemu-runner
```

`/etc/systemd/network/20-tap-vm1.network`

```
[Match]
Name=tap-vm1

[Network]
Bridge=br-untrusted
```

### Firewall rules

```
sudo iptables  -I INPUT   -i br-untrusted -j DROP
sudo iptables  -I FORWARD -i br-untrusted ! -o br-untrusted -j DROP
sudo iptables  -I FORWARD ! -i br-untrusted -o br-untrusted -j DROP
sudo ip6tables -I INPUT   -i br-untrusted -j DROP
sudo ip6tables -I FORWARD -i br-untrusted ! -o br-untrusted -j DROP
sudo ip6tables -I FORWARD ! -i br-untrusted -o br-untrusted -j DROP
```

Persist (Debian/Ubuntu):

```
sudo apt install iptables-persistent netfilter-persistent
sudo netfilter-persistent save
sudo systemctl enable netfilter-persistent
```

This writes `/etc/iptables/rules.v4` and `rules.v6` and restores them at boot.

### NetworkManager carve-out

Only if NetworkManager is installed and running.

`/etc/NetworkManager/conf.d/unmanage-br-untrusted.conf`

```
[keyfile]
unmanaged-devices=interface-name:br-untrusted;interface-name:tap-*
```

## Apply

```
sudo systemctl enable --now systemd-networkd
sudo systemctl reload NetworkManager 2>/dev/null || true
sudo modprobe br_netfilter
sudo sysctl --system
sudo networkctl reload
sudo netfilter-persistent reload
```

## Verify

```
networkctl status br-untrusted               # up, no addresses
networkctl status tap-vm1                    # up, master=br-untrusted
ip -d link show br-untrusted                 # bridge_id, stp_state 0
sysctl net.bridge.bridge-nf-call-iptables    # = 1
sudo iptables -vnL                           # the three rules present
```

After VMs start moving traffic, the rule counters should remain at zero in
normal operation — they only fire when something would have leaked.

## Running a VM

```
qemu-system-x86_64 \
  -enable-kvm -cpu host -m 2048 -smp 2 \
  -drive file=/path/to/vm.qcow2,if=virtio \
  -netdev tap,id=n0,ifname=tap-vm1,script=no,downscript=no \
  -device virtio-net-pci,netdev=n0,mac=52:54:00:11:22:33 \
  -nographic
```

- Run qemu as the user named in the tap's `[Tap] User=`.
- `script=no,downscript=no` tells qemu the tap is already configured — don't
  try to run `/etc/qemu-ifup`.
- Each VM uses a different `ifname=tap-vmN` and a unique MAC.

## Operations

### Add a VM

1. Copy the `20-tap-vm1.netdev` / `.network` pair, rename to `tap-vm2` (or
   whatever), and update `Name=` in both files.
2. `sudo networkctl reload`
3. Launch qemu with `ifname=tap-vm2` and a fresh MAC.

### Remove a VM

1. Stop the qemu process.
2. Delete the two `tap-vmN.*` files.
3. `sudo networkctl reload`

### Inspect bridge traffic

The bridge and taps are real interfaces — `tcpdump` works on any of them:

```
sudo tcpdump -ni br-untrusted
sudo tcpdump -ni tap-vm1
```

## Notes

- The bridge has no IP and no enslaved physical NIC. Do not add either unless
  you intend to break isolation; the firewall rules will catch most of it but
  the design assumption is that this segment terminates at its bridge ports.
- `br_netfilter` is system-wide. Enabling `bridge-nf-call-iptables` affects
  every bridge on the host (docker0, virbr0, etc.). If that's a problem,
  switch to an `nftables` ruleset in the `bridge` family scoped explicitly to
  `br-untrusted` and leave the global sysctl off.
- For VM-to-VM isolation *within* the bridge (i.e., turning it from a switch
  into a hub-of-isolated-ports), add `bridge link set dev tap-vmN isolated on`
  to each tap after it comes up. This conversation's design does the opposite
  — VMs *can* talk to each other.