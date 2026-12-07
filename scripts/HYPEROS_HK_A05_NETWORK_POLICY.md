# HyperOS 4 Global / A05 Infinity-X experimental network-policy bridge

A05M HyperOS 4 Global (hyper-hk, OneOS 0.5.90) stopped at
ConnectivityServiceInitializer because the host Android 17 Tethering APEX
resolved `NetworkPolicyManager$AllowedTransportsCallback` against the older
Xiaomi framework. The host-side module also directly references
`notifyDenylistChanged`. The watchdog returned to Android; this captured
failure was not a GPU or kernel panic.

This is a separate, exact-byte candidate for the published
OS4.0.5.0.XFRMIXM hk r2 guarded framework/services pair. It does **not** mount the
OriginOS binaries, swap out the host APEX/BPF/kernel, relax network permissions,
or modify graphics. The replay changes 14 framework classes and one service
class (three new classes). It retains Xiaomi's existing Listener implementation,
the remaining guard classes, and old Binder transactions 1–26 and listener
transactions 1–7. It appends the actual allowed-transport callback in slot 8 and
denylist reporting in slot 29 (system UID only). Backup/restore transactions
27/28 are not used by the host ConnectivityService and remain unsupported.
The normal permission checks and policy storage remain; the unsupported
REJECT_ALL feature is rejected rather than falsely reporting enforcement.

## Offline generation and reproducibility

`HyperOsNetworkPolicyBridge.java` builds the small DEX patches using the exact
previously audited A055F host framework/services/connectivity ABI, the two
published, pinned HyperOS overlay JARs, and dexlib2. No host ROM archive or
complete guest JAR is stored here. `replay_hyperos_hk_a05_bridge.sh`
reconstructs the same pinned output from published files and the small class
deltas, verifies ZIP alignment and all unrelated classes/resources, and checks
class/member retention and internal references.

Observed results: 61,934 unique original class definitions and all original
member signatures preserved; canonical content unchanged for 38,198 unrelated
framework and 23,797 unrelated service class definitions and 155 non-DEX
resources. Both missing direct host-module method references resolve in the
candidate. Five shell preflight cases passed. These are static checks, not
ART runtime/device-network or boot tests.

The isolated CI preparation includes the matching guard and package hashes
and the existing signed APK staging checks. Before changing phone state, the
preflight requires A05-F or A05-M, Android SDK 37, the matching image/set,
and exact host framework/services/service-connectivity and candidate digests.
The A055M host bytes are not yet independently confirmed. If they differ, the
switch refuses safely and prints the observed digest; collect the target ABI
rather than weakening the gate. Only the experimental HyperOS Global package
is changed; the others (including the pinned OriginOS A05F bridge) are untouched.

## HyperOS China (hyper-f8u)

Independent SHA-256 verified inputs were compared against hk r2. All target
framework classes match the Global inputs byte-for-byte after canonical DEX
encoding, but the service class differs; a separate service delta retains
its unrelated methods. The six edited service methods matched the Global
method instruction dumps, including register allocation and initialization
anchors. The rebuilt China candidate resolved all three missing host module
references; 38,050 unrelated framework and 23,724 unrelated services class
definitions plus 155 non-DEX entries remained unchanged. The exact host gate
and original release verification apply independently. Device boot remains
unverified.
