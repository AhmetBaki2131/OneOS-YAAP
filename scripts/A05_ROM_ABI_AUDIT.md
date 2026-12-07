# A05F/M ROM ABI audit — 2026-12-08

This is a static analysis of the published SHA-256-pinned guarded framework
and services overlays for each of the 11 ROM choices in the A05 profile
against the previously collected A055F Infinity-X Android 17 framework,
services and Tethering JARs. A055M is supported by the candidates only when
those same host bytes match. Stock images and uncollected APEXes/native
libraries are not established compatible by this audit.

The read-only `A05RomAbiAudit.java` enumerates missing class, method and
field references in the five host Tethering JARs and compares selected Binder
transaction tables. Compile it with `OriginOsNetworkPolicyBridge.java`,
`OneOSAudit.java` and the dexlib dependencies used by the replay builders.
Run with host framework directory, host Tethering javalib directory, and one
directory per guest containing the pinned framework.jar and services.jar.

| ROM set | Missing host-network module refs (original) | Status |
| --- | ---: | --- |
| hyper-hk | 3 | exact candidate, 0 after patch; #87 |
| hyper-f8u | 3 | independent exact candidate, 0 after patch |
| originos | 3 (stock guest) | already has exact A05F replay; not general M support |
| x9u-in-1105-sultra | 3 | independent class candidate: 0 missing references; exact stock preimage replay; device untested |
| nothing-a | 3 | independent class candidate: 0 missing references; exact stock preimage replay; device untested |
| pixelos | 3 | independent class candidate: 0 missing references; reviewed v0 init receiver; exact stock preimage replay; device untested |
| oneui95 | 3 | transaction 29 is Samsung setFirewallRuleWifi; must not reuse the common bridge |
| infinityx | 0 | no network-policy patch necessary based on these inputs |
| lineage | 0 | no network-policy patch necessary based on these inputs |
| evox | 0 | no network-policy patch necessary based on these inputs |
| oxygen16 | unmeasured | no framework_patched.jar listed; collect exact stock guest JAR |
 
A missing reference is not proof of the next crash; an offline zero count
does not prove successful boot or working hardware. Camera, installd and
vold transaction numbers also differ across some sets; existing translation
layers may already handle these, so comparison alone is not grounds for
overwriting those classes. One UI 9.5 needs a separately designed policy
bridge because slot 29 is occupied. Do not disable network services or
replace the host Tethering APEX to hide an incompatibility. No personal
device logs are committed.

## Additional exact-input candidates and hardware policy

ColorOS 17, NothingOS and PixelOS now have separate class-level candidate
builders: `ColorOsNetworkPolicyBridge.java` and
`RemainingRomNetworkPolicyBridge.java`. Each uses the audited host hashes
and its own published guest JAR and policy-class hashes, produces 14
framework replacement/addition classes and one service class, and passes
signature retention and no-new-unresolved-reference checks. Replaying
each against its published guarded JARs reduces the missing host Tethering
references from 3 to 0.

Do not mount the resulting guarded framework on an AOSP host without
reviewing the original stock framework. The upstream One UI camera patch
can change Proxy instructions or parcel layout without changing the
TRANSACTION_* constants. A zero transaction-field difference does NOT
prove the actual camera wire format is compatible.

`A05StockFrameworkReplay.java` therefore checks the exact reviewed
canonical preimage on the ROM's own stock framework, replaces only the
network-policy classes, and verifies that all other classes/resources
remain identical. `collect_guest_stock_abi.sh` extracts the two stock
JARs from the selected staged ROM image without booting it or reading
userdata. The ColorOS/NothingOS/PixelOS candidates now have a bounded, experimental
stock replay in the signed common stage: `OneOSA05PolicyReplay.java`.
The build reconstructs the six dex pairs from SHA-256-pinned class deltas,
compiles the Android executable, and replays each set's published guarded
fixtures in a 512 MiB JVM. An independent audit compares every unrelated
class's canonical contents and every non-DEX ZIP member, and checks actual
DEX data offsets. The helper refuses an altered preimage or guarded-service
hash. During launch, only the three reviewed host ABI hashes and selected
A05F/M profile allow the helper to run. It reads the original guest image
in a private read-only mount with no journal replay, before stopping any host
service. Both candidate files and the stock input digest are verified again
before binding. Camera classes are not copied from the published guarded
framework. A mismatch, timeout or incomplete replay refuses the switch
while the host is still running. The actual stock ROMs and device-side
ART runner have not yet been tested; a matching preimage is not a guarantee
of successful boot. Never mount
an unguarded services.jar; the services candidate retains the published
OneOS data isolation/installd guards. One UI 9.5's existing Samsung
policy transactions and service design still need its own bridge;
OxygenOS 16 has no published equivalent stock framework for the audit.

All eleven choices on A05F/M receive the expanded guest-only hardware
policy: no added LTE-incompatible 5G/dual-NR flags, Essential Key
emulation, Infinity-X optical fingerprint ring, fingerprint helper
paths, Pixel/AOSP doze overlay, or extra Dolby bridge. Actual host face
feature advertisement is respected, and Nothing's Glyph simulation is
retained because upstream documented a retry loop when absent. ColorOS's
original exact 5G feature tags are filtered without stripping VoLTE.
The return watchdog now records logcat errors and retries the crash
buffer when empty; guest setup records the original JAR fingerprints.
No host system graphics, sensors, radio or security settings are changed.

The offline results are not ART verification or proof of successful
device boot. No raw ROM or user data is committed.
