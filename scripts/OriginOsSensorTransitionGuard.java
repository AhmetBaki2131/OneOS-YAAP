/*
 * Offline compatibility guard for the exact OriginOS 7 A05 services replay.
 * VivoSensorImpl.getInstance() may return null during early boot on this host.
 * Preserve transition processing and all non-null notifications.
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

public final class OriginOsSensorTransitionGuard {
    static final String INPUT = "33b5b3883c9987fd852d5284103b2d7741afdf0e1b04f5b7d8b7d4978de2058e";
    static final String OWNER = "Lcom/android/server/wm/TransitionController;";
    static final String SENSOR = "Lcom/vivo/sensor/implement/VivoSensorImpl;";
    static final String START = "requestStartTransition(Lcom/android/server/wm/Transition;Lcom/android/server/wm/Task;Landroid/window/RemoteTransition;Ljava/util/List;Landroid/window/TransitionRequestInfo$UserChange;Landroid/window/TransitionRequestInfo$WindowingLayerChange;Landroid/window/TransitionRequestInfo$FullscreenRequestChange;Landroid/os/Bundle;)Lcom/android/server/wm/Transition;";
    static final String FINISH = "finishTransition(Lcom/android/server/wm/ActionChain;)V";
    static final String HELPER = "oneosNotifySensorTransitionIfPresent";
    static final Set<String> TARGETS = Set.of(START, FINISH);
    static void need(boolean b, String msg) { if (!b) throw new IllegalStateException(msg); }

    static boolean isNotify(Instruction ins) {
        return ins instanceof ReferenceInstruction ri && ri.getReference() instanceof MethodReference r
            && r.getDefiningClass().equals(SENSOR) && r.getName().equals("notifyTransition")
            && OriginOsNetworkPolicyBridge.key(r).equals("notifyTransition(I)V");
    }

    static ClassDef patch(ClassDef original) {
        var methods = OriginOsNetworkPolicyBridge.methods(original);
        var helperRef = OriginOsNetworkPolicyBridge.ref(OWNER, HELPER, "V", SENSOR, "I");
        var notifyRef = OriginOsNetworkPolicyBridge.ref(SENSOR, "notifyTransition", "V", "I");
        for (String key : TARGETS) {
            Method old = OriginOsNetworkPolicyBridge.find(original, key);
            var impl = new MutableMethodImplementation(old.getImplementation());
            int hits = 0;
            for (int i = 0; i < impl.getInstructions().size(); i++) {
                var ins = impl.getInstructions().get(i);
                if (!isNotify(ins)) continue;
                need(ins.getOpcode() == Opcode.INVOKE_VIRTUAL && ins instanceof FiveRegisterInstruction,
                    "unexpected sensor invoke encoding " + key);
                var call = (FiveRegisterInstruction) ins;
                need(call.getRegisterCount() == 2, "unexpected argument count");
                impl.replaceInstruction(i, OriginOsNetworkPolicyBridge.call(Opcode.INVOKE_STATIC, helperRef,
                    call.getRegisterC(), call.getRegisterD()));
                hits++;
            }
            need(hits == 1, "expected exactly one sensor invoke in " + key);
            methods.put(key, OriginOsNetworkPolicyBridge.rebuild(old, impl));
        }
        // A static helper keeps the original parameter registers and branch
        // destinations intact. Only skip the notification when the receiver is null.
        var b = new MethodImplementationBuilder(2);
        b.addInstruction(new BuilderInstruction21t(Opcode.IF_EQZ, 0, b.getLabel("done")));
        b.addInstruction(OriginOsNetworkPolicyBridge.call(Opcode.INVOKE_VIRTUAL, notifyRef, 0, 1));
        b.addLabel("done");
        b.addInstruction(new BuilderInstruction10x(Opcode.RETURN_VOID));
        var helper = new ImmutableMethod(OWNER, HELPER,
            List.of(new ImmutableMethodParameter(SENSOR, Set.of(), null), new ImmutableMethodParameter("I", Set.of(), null)),
            "V", 0x100a, Set.of(), Set.of(), b.getMethodImplementation());
        OriginOsNetworkPolicyBridge.addMethod(methods, helper);
        return OriginOsNetworkPolicyBridge.merge(original, OriginOsNetworkPolicyBridge.fields(original), methods);
    }

    static ClassDef withoutPatchedMethods(ClassDef c) {
        var m = OriginOsNetworkPolicyBridge.methods(c);
        for (String key : TARGETS) m.remove(key);
        m.remove(HELPER + "(" + SENSOR + "I)V");
        return OriginOsNetworkPolicyBridge.merge(c, OriginOsNetworkPolicyBridge.fields(c), m);
    }

    public static void main(String[] a) throws Exception {
        need(a.length == 3, "Usage: OriginOsSensorTransitionGuard <pinned services.jar> <new services.jar> <zipalign>");
        File before = new File(a[0]), after = new File(a[1]);
        need(OriginOsNetworkPolicyBridge.sha(before).equals(INPUT), "unexpected input digest");
        var original = OriginOsNetworkPolicyBridge.require(OriginOsNetworkPolicyBridge.classes(before), OWNER);
        var candidate = patch(original);
        var delta = Files.createTempFile("oneos-sensor-guard-", ".dex");
        try {
            Files.write(delta, ReplayOriginOsBridge.dexBytes(List.of(candidate), ReplayOriginOsBridge.OPS));
            ReplayOriginOsBridge.replay(before, delta.toFile(), after, Set.of(OWNER), Set.of(), a[2]);
            OriginOsGuardAudit.verify(before, after, Set.of(OWNER));
            var result = OriginOsNetworkPolicyBridge.require(OriginOsNetworkPolicyBridge.classes(after), OWNER);
            need(Arrays.equals(ReplayOriginOsBridge.dexBytes(List.of(candidate), ReplayOriginOsBridge.OPS),
                ReplayOriginOsBridge.dexBytes(List.of(result), ReplayOriginOsBridge.OPS)), "candidate class differs");
            need(Arrays.equals(ReplayOriginOsBridge.dexBytes(List.of(withoutPatchedMethods(original)), ReplayOriginOsBridge.OPS),
                ReplayOriginOsBridge.dexBytes(List.of(withoutPatchedMethods(result)), ReplayOriginOsBridge.OPS)),
                "unrelated TransitionController contents changed");
            System.out.println("PASS: two nullable sensor notifications guarded; other TransitionController methods, all other classes and non-DEX resources unchanged.");
        } finally { Files.deleteIfExists(delta); }
    }
}
