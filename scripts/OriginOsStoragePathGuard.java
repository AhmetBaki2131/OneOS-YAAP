/*
 * OriginOS PD2609 A05/AOSP installd storage accounting compatibility.
 * Vivo's optional Dalvik-cache attribution appends a vendor-only encoded
 * relative pathname. AOSP installd rejects it with "Path ... is relative".
 * Keep all normal APK paths and the real storage query; omit only the
 * additional vendor-specific cache attribution.
 */
import java.io.File;
import java.nio.file.Files;
import java.util.*;
import com.android.tools.smali.dexlib2.Opcode;
import com.android.tools.smali.dexlib2.builder.*;
import com.android.tools.smali.dexlib2.builder.instruction.*;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.iface.instruction.*;
import com.android.tools.smali.dexlib2.iface.reference.*;

public final class OriginOsStoragePathGuard {
    static final String INPUT = "d5ab66ebf11d79721ae27bba43d078f7177280ade7ece808f18940aa403234a1";
    static final String OWNER = "Lcom/android/server/usage/StorageStatsService;";
    static final String TARGET = "addDalvikCacheIfNeed(Landroid/content/pm/ApplicationInfo;[Ljava/lang/String;)[Ljava/lang/String;";
    static void need(boolean ok, String msg) { if (!ok) throw new IllegalStateException(msg); }
    static ClassDef patch(ClassDef original) {
        var methods = OriginOsNetworkPolicyBridge.methods(original);
        Method old = OriginOsNetworkPolicyBridge.find(original, TARGET);
        need((old.getAccessFlags() & 0x8) == 0, "expected instance helper");
        need(old.getImplementation().getRegisterCount() == 7, "unexpected vendor helper register layout");
        Set<String> calls = new HashSet<>();
        Set<String> strings = new HashSet<>();
        for (Instruction ins : old.getImplementation().getInstructions()) {
            if (ins instanceof ReferenceInstruction ri) {
                if (ri.getReference() instanceof MethodReference mr) calls.add(mr.getName());
                if (ri.getReference() instanceof StringReference sr) strings.add(sr.getString());
            }
        }
        need(calls.containsAll(Set.of("getShareUserSystemPackagePath", "substring", "replaceAll", "appendElement"))
            && strings.containsAll(Set.of("/", "@")), "expected Vivo-only encoded Dalvik-cache path");
        var b = new MethodImplementationBuilder(3);
        // p0=this, p1=ApplicationInfo, p2=original codePaths. AOSP
        // InstalldNativeService keeps real path validation and accounting.
        b.addInstruction(new BuilderInstruction11x(Opcode.RETURN_OBJECT, 2));
        methods.put(TARGET, OriginOsNetworkPolicyBridge.rebuild(old, b.getMethodImplementation()));
        return OriginOsNetworkPolicyBridge.merge(original, OriginOsNetworkPolicyBridge.fields(original), methods);
    }
    static ClassDef withoutHelper(ClassDef c) {
        var methods = OriginOsNetworkPolicyBridge.methods(c);
        methods.remove(TARGET);
        return OriginOsNetworkPolicyBridge.merge(c, OriginOsNetworkPolicyBridge.fields(c), methods);
    }
    public static void main(String[] a) throws Exception {
        need(a.length == 3,"Usage: OriginOsStoragePathGuard <pinned services.jar> <output.jar> <zipalign>");
        File before = new File(a[0]), after = new File(a[1]);
        need(OriginOsNetworkPolicyBridge.sha(before).equals(INPUT), "unexpected services input digest");
        var original = OriginOsNetworkPolicyBridge.require(OriginOsNetworkPolicyBridge.classes(before), OWNER);
        var candidate = patch(original);
        var delta = Files.createTempFile("oneos-storage-path-", ".dex");
        try {
            Files.write(delta, ReplayOriginOsBridge.dexBytes(List.of(candidate), ReplayOriginOsBridge.OPS));
            ReplayOriginOsBridge.replay(before, delta.toFile(), after, Set.of(OWNER), Set.of(), a[2]);
            OriginOsGuardAudit.verify(before, after, Set.of(OWNER));
            var result = OriginOsNetworkPolicyBridge.require(OriginOsNetworkPolicyBridge.classes(after), OWNER);
            need(Arrays.equals(ReplayOriginOsBridge.dexBytes(List.of(candidate), ReplayOriginOsBridge.OPS),
                ReplayOriginOsBridge.dexBytes(List.of(result), ReplayOriginOsBridge.OPS)), "candidate class differs");
            need(Arrays.equals(ReplayOriginOsBridge.dexBytes(List.of(withoutHelper(original)), ReplayOriginOsBridge.OPS),
                ReplayOriginOsBridge.dexBytes(List.of(withoutHelper(result)), ReplayOriginOsBridge.OPS)),
                "unrelated StorageStatsService methods changed");
            System.out.println("PASS: optional Vivo encoded-cache path removed; actual storage query and other class contents unchanged.");
        } finally { Files.deleteIfExists(delta); }
    }
}
