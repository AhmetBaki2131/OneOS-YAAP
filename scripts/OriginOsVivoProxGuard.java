/*
 * Exact OriginOS PD2609 A05 system_server boot crash repair.
 * Keep the original proximity calibration handler and its other callbacks.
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
import com.android.tools.smali.dexlib2.immutable.*;

public final class OriginOsVivoProxGuard {
    static final String INPUT = "da6f0085daff3a9a146d31bee7c0b09db5004c3a0c31861b189b11b93d6cce0e";
    static final String OWNER = "Lcom/vivo/services/proxcali/VivoProxCaliService$VivoSensorTestHandler;";
    static final String CALLBACK = "Lcom/vivo/services/proxcali/SceneRecognizeRegisterCallback;";
    static final String TARGET = "handleMessage(Landroid/os/Message;)V";
    static final String HELPER = "oneosSceneBootCompleteIfPresent";
    static void need(boolean ok, String msg) { if (!ok) throw new IllegalStateException(msg); }

    static boolean isSceneBoot(Instruction ins) {
        return ins instanceof ReferenceInstruction ri && ri.getReference() instanceof MethodReference r
            && r.getDefiningClass().equals(CALLBACK)
            && OriginOsNetworkPolicyBridge.key(r).equals("handleBootComplete()V");
    }
    static ClassDef patch(ClassDef original) {
        var methods = OriginOsNetworkPolicyBridge.methods(original);
        Method old = OriginOsNetworkPolicyBridge.find(original, TARGET);
        var impl = new MutableMethodImplementation(old.getImplementation());
        var helperRef = OriginOsNetworkPolicyBridge.ref(OWNER, HELPER, "V", CALLBACK);
        var callbackRef = OriginOsNetworkPolicyBridge.ref(CALLBACK, "handleBootComplete", "V");
        int hits = 0;
        for (int i = 0; i < impl.getInstructions().size(); i++) {
            Instruction ins = impl.getInstructions().get(i);
            if (!isSceneBoot(ins)) continue;
            need(ins.getOpcode() == Opcode.INVOKE_VIRTUAL && ins instanceof FiveRegisterInstruction,
                "unexpected SceneRecognizeRegisterCallback invoke");
            var call = (FiveRegisterInstruction) ins;
            need(call.getRegisterCount() == 1, "expected callback receiver only");
            impl.replaceInstruction(i, OriginOsNetworkPolicyBridge.call(Opcode.INVOKE_STATIC, helperRef,
                call.getRegisterC()));
            hits++;
        }
        need(hits == 1, "expected exactly one original nullable callback");
        methods.put(TARGET, OriginOsNetworkPolicyBridge.rebuild(old, impl));
        var b = new MethodImplementationBuilder(1);
        b.addInstruction(new BuilderInstruction21t(Opcode.IF_EQZ, 0, b.getLabel("done")));
        b.addInstruction(OriginOsNetworkPolicyBridge.call(Opcode.INVOKE_VIRTUAL, callbackRef, 0));
        b.addLabel("done");
        b.addInstruction(new BuilderInstruction10x(Opcode.RETURN_VOID));
        var helper = new ImmutableMethod(OWNER, HELPER,
            List.of(new ImmutableMethodParameter(CALLBACK, Set.of(), null)), "V", 0x100a,
            Set.of(), Set.of(), b.getMethodImplementation());
        OriginOsNetworkPolicyBridge.addMethod(methods, helper);
        return OriginOsNetworkPolicyBridge.merge(original, OriginOsNetworkPolicyBridge.fields(original), methods);
    }
    static ClassDef withoutPatchedMethods(ClassDef c) {
        var m = OriginOsNetworkPolicyBridge.methods(c);
        m.remove(TARGET);
        m.remove(HELPER + "(" + CALLBACK + ")V");
        return OriginOsNetworkPolicyBridge.merge(c, OriginOsNetworkPolicyBridge.fields(c), m);
    }
    public static void main(String[] a) throws Exception {
        need(a.length == 3, "Usage: OriginOsVivoProxGuard <pinned Vivo services.jar> <output.jar> <zipalign>");
        File before = new File(a[0]), after = new File(a[1]);
        need(OriginOsNetworkPolicyBridge.sha(before).equals(INPUT), "unexpected Vivo service input digest");
        var original = OriginOsNetworkPolicyBridge.require(OriginOsNetworkPolicyBridge.classes(before), OWNER);
        var candidate = patch(original);
        var delta = Files.createTempFile("oneos-prox-guard-", ".dex");
        try {
            Files.write(delta, ReplayOriginOsBridge.dexBytes(List.of(candidate), ReplayOriginOsBridge.OPS));
            ReplayOriginOsBridge.replay(before, delta.toFile(), after, Set.of(OWNER), Set.of(), a[2]);
            OriginOsGuardAudit.verify(before, after, Set.of(OWNER));
            var result = OriginOsNetworkPolicyBridge.require(OriginOsNetworkPolicyBridge.classes(after), OWNER);
            need(Arrays.equals(ReplayOriginOsBridge.dexBytes(List.of(candidate), ReplayOriginOsBridge.OPS),
                ReplayOriginOsBridge.dexBytes(List.of(result), ReplayOriginOsBridge.OPS)), "candidate class differs");
            need(Arrays.equals(ReplayOriginOsBridge.dexBytes(List.of(withoutPatchedMethods(original)), ReplayOriginOsBridge.OPS),
                ReplayOriginOsBridge.dexBytes(List.of(withoutPatchedMethods(result)), ReplayOriginOsBridge.OPS)),
                "unrelated Vivo sensor methods changed");
            System.out.println("PASS: only null SceneRecognizeRegisterCallback boot notification skipped; other methods/classes/resources unchanged.");
        } finally { Files.deleteIfExists(delta); }
    }
}
