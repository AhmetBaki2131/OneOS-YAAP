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
| x9u-in-1105-sultra | 3 | service initialization and OEM guards need independent review |
| nothing-a | 3 | service methods and Binder implementation differ |
| pixelos | 3 | different register allocation and service initialization |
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
