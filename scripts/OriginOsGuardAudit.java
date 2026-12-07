/*
 * Compare canonical DEX encodings of all unmodified class definitions and every
 * non-DEX ZIP member. The only accepted differences are the explicit bridge
 * classes; a change to any other guard class fails the audit.
 */
import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.zip.*;
import com.android.tools.smali.dexlib2.*;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.immutable.*;

public final class OriginOsGuardAudit {
    private static final Opcodes OPS = Opcodes.forApi(35);
    private static final String N = "Landroid/net/NetworkPolicyManager";
    private static final String I = "Landroid/net/INetworkPolicyManager";
    private static final String L = "Landroid/net/INetworkPolicyListener";
    private static final Set<String> FRAMEWORK = Set.of(
        N+";", N+"$AllowedTransportsCallback;", N+"$AllowedTransportsCallbackProxy;",
        N+"$$ExternalSyntheticLambda0;", N+"$$ExternalSyntheticLambda1;", N+"$Listener;",
        L+";", L+"$Default;", L+"$Stub;", L+"$Stub$Proxy;",
        I+";", I+"$Default;", I+"$Stub;", I+"$Stub$Proxy;");
    private static final Set<String> SERVICES = Set.of("Lcom/android/server/net/NetworkPolicyManagerService;");
    private static void require(boolean ok, String msg) {
        if (!ok) throw new IllegalStateException(msg);
    }
    private static String canonical(Collection<? extends ClassDef> cs) throws Exception {
        Path tmp = Files.createTempFile("oneos-guard-audit-", ".dex");
        try {
            var sorted = new ArrayList<ClassDef>(cs);
            sorted.sort(Comparator.comparing(ClassDef::getType));
            DexFileFactory.writeDexFile(tmp.toString(), new ImmutableDexFile(OPS, sorted));
            return OriginOsNetworkPolicyBridge.sha(tmp.toFile());
        } finally { Files.deleteIfExists(tmp); }
    }
    private static Map<String,byte[]> resources(File jar) throws Exception {
        var result = new TreeMap<String,byte[]>();
        try (var zip = new ZipFile(jar)) {
            for (var entry : Collections.list(zip.entries())) {
                if (entry.getName().matches("classes([0-9]+)?\\.dex")) continue;
                try (var in = zip.getInputStream(entry)) {
                    require(result.put(entry.getName(), in.readAllBytes()) == null,
                        "duplicate ZIP entry " + entry.getName());
                }
            }
        }
        return result;
    }
    private static void verify(File before, File after, Set<String> changed) throws Exception {
        var baseline = OriginOsNetworkPolicyBridge.classes(before);
        var candidate = OriginOsNetworkPolicyBridge.classes(after);
        var expected = new HashSet<>(baseline.keySet()); expected.addAll(changed);
        require(candidate.keySet().equals(expected), "unexpected class addition or removal");
        var a = DexFileFactory.loadDexContainer(before, OPS);
        int n = 0;
        for (String dex : a.getDexEntryNames()) {
            var original = new ArrayList<ClassDef>(); var patched = new ArrayList<ClassDef>();
            for (var cls : a.getEntry(dex).getDexFile().getClasses()) {
                if (changed.contains(cls.getType())) continue;
                original.add(cls); patched.add(candidate.get(cls.getType()));
            }
            if (!original.isEmpty()) {
                require(canonical(original).equals(canonical(patched)),
                    "unrelated class contents changed in " + before + ":" + dex);
            }
            n += original.size();
        }
        var origResources = resources(before); var outResources = resources(after);
        require(origResources.keySet().equals(outResources.keySet()), "resource list changed");
        for (var e : origResources.entrySet())
            require(Arrays.equals(e.getValue(),outResources.get(e.getKey())),
                "resource changed: " + e.getKey());
        System.out.println(before.getName()+": "+n+" unrelated classes have identical canonical DEX contents; "+
            origResources.size()+" unchanged non-DEX entries");
    }
    public static void main(String[] args) throws Exception {
        require(args.length == 3, "Usage: OriginOsGuardAudit <stock framework> <original guarded services> <candidate directory>");
        File candidate = new File(args[2]);
        verify(new File(args[0]), new File(candidate,"framework.jar"), FRAMEWORK);
        verify(new File(args[1]), new File(candidate,"services.jar"), SERVICES);
        System.out.println("PASS: unrelated code and resources unchanged. ART runtime not tested.");
    }
}
