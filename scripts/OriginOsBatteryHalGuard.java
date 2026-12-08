/*
 * Exact OriginOS PD2609 compatibility on the A05 standard Android Health HAL.
 * Vivo packs private metadata into max current/voltage. A standard HAL uses
 * those fields for real microamps/microvolts, not flags. Preserve the fields
 * and decode only an empty *vendor extension*, not an empty battery.
 * Do not change actual capacity, voltage, temperature, health, or shutdown.
 */
import java.io.File;
import java.nio.file.Files;
import java.util.*;
import com.android.tools.smali.dexlib2.Opcode;
import com.android.tools.smali.dexlib2.builder.MutableMethodImplementation;
import com.android.tools.smali.dexlib2.builder.instruction.*;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.iface.instruction.*;
import com.android.tools.smali.dexlib2.iface.reference.*;

public final class OriginOsBatteryHalGuard {
    static final String INPUT = "1f8a5316efd62152cbeae663a71c5c3a67e66b73f74e4a9df93df55bce102ade";
    static final String OWNER = "Lcom/android/server/BatteryService;";
    static final String HEALTH = "Landroid/hardware/health/HealthInfo;";
    static final String TARGET = "update("+HEALTH+")V";
    static void need(boolean ok, String msg) {
        if (!ok) throw new IllegalStateException(msg);
    }
    static boolean field(Instruction i, Opcode op, int a, int b, String owner, String name) {
        if (i.getOpcode()!=op || !(i instanceof TwoRegisterInstruction r)
            || !(i instanceof ReferenceInstruction ref)
            || !(ref.getReference() instanceof FieldReference f)) return false;
        return r.getRegisterA()==a && r.getRegisterB()==b
            && f.getDefiningClass().equals(owner) && f.getName().equals(name) && f.getType().equals("I");
    }
    static boolean regs(Instruction i, Opcode op, int a, int b) {
        return i.getOpcode()==op && i instanceof TwoRegisterInstruction r
            && r.getRegisterA()==a && r.getRegisterB()==b;
    }
    static boolean lit(Instruction i, Opcode op, int r, int value) {
        return i.getOpcode()==op && i instanceof OneRegisterInstruction a
            && i instanceof NarrowLiteralInstruction n && a.getRegisterA()==r && n.getNarrowLiteral()==value;
    }
    static boolean three(Instruction i, Opcode op, int a, int b, int c) {
        return i.getOpcode()==op && i instanceof ThreeRegisterInstruction r
            && r.getRegisterA()==a && r.getRegisterB()==b && r.getRegisterC()==c;
    }
    static ClassDef patch(ClassDef original) {
        var methods = OriginOsNetworkPolicyBridge.methods(original);
        Method old = methods.get(TARGET);
        need(old!=null && old.getImplementation()!=null && old.getImplementation().getRegisterCount()==9,
            "unexpected HealthInfo update method");
        var body = new MutableMethodImplementation(old.getImplementation());
        var ins = body.getInstructions();
        int at=-1;
        for (int i=4; i+4<ins.size(); i++) {
            if (field(ins.get(i-4),Opcode.IGET,3,8,HEALTH,"maxChargingCurrentMicroamps")
                && regs(ins.get(i-3),Opcode.MOVE,0,3)
                && field(ins.get(i-2),Opcode.IGET,3,8,HEALTH,"maxChargingVoltageMicrovolts")
                && regs(ins.get(i-1),Opcode.MOVE,1,3)
                && lit(ins.get(i),Opcode.CONST_HIGH16,3,0xf0000000)
                && three(ins.get(i+1),Opcode.AND_INT,4,0,3)
                && field(ins.get(i+2),Opcode.IPUT,4,8,HEALTH,"maxChargingCurrentMicroamps")
                && regs(ins.get(i+3),Opcode.AND_INT_2ADDR,3,1)
                && field(ins.get(i+4),Opcode.IPUT,3,8,HEALTH,"maxChargingVoltageMicrovolts")) {
                need(at==-1,"ambiguous Vivo packed-field decoder");
                at=i;
            }
        }
        need(at>=0,"reviewed Vivo packed-field decoder missing");
        need(ins.get(at).getLocation().getCodeAddress()==256,"unexpected decoder offset");
        // Preserve original code-unit widths and all labels/try blocks. v0/v1
        // now represent absent Vivo metadata; v3/v4 are overwritten immediately.
        // The real HealthInfo instance is not mutated here.
        body.replaceInstruction(at,new BuilderInstruction21s(Opcode.CONST_16,0,0));
        body.replaceInstruction(at+1,new BuilderInstruction21s(Opcode.CONST_16,1,0));
        body.replaceInstruction(at+2,new BuilderInstruction21s(Opcode.CONST_16,3,0));
        body.replaceInstruction(at+3,new BuilderInstruction10x(Opcode.NOP));
        body.replaceInstruction(at+4,new BuilderInstruction21s(Opcode.CONST_16,4,0));
        methods.put(TARGET,OriginOsNetworkPolicyBridge.rebuild(old,body));
        return OriginOsNetworkPolicyBridge.merge(original,OriginOsNetworkPolicyBridge.fields(original),methods);
    }
    static ClassDef withoutUpdate(ClassDef c) {
        var methods=OriginOsNetworkPolicyBridge.methods(c);
        methods.remove(TARGET);
        return OriginOsNetworkPolicyBridge.merge(c,OriginOsNetworkPolicyBridge.fields(c),methods);
    }
    public static void main(String[] a) throws Exception {
        need(a.length==3,"Usage: OriginOsBatteryHalGuard <pinned services.jar> <output.jar> <zipalign>");
        File before=new File(a[0]),after=new File(a[1]);
        need(OriginOsNetworkPolicyBridge.sha(before).equals(INPUT),"unexpected services input digest");
        var original=OriginOsNetworkPolicyBridge.require(OriginOsNetworkPolicyBridge.classes(before),OWNER);
        var candidate=patch(original);
        var delta=Files.createTempFile("oneos-battery-hal-", ".dex");
        try {
            Files.write(delta,ReplayOriginOsBridge.dexBytes(List.of(candidate),ReplayOriginOsBridge.OPS));
            ReplayOriginOsBridge.replay(before,delta.toFile(),after,Set.of(OWNER),Set.of(),a[2]);
            OriginOsGuardAudit.verify(before,after,Set.of(OWNER));
            var result=OriginOsNetworkPolicyBridge.require(OriginOsNetworkPolicyBridge.classes(after),OWNER);
            need(Arrays.equals(ReplayOriginOsBridge.dexBytes(List.of(candidate),ReplayOriginOsBridge.OPS),
                ReplayOriginOsBridge.dexBytes(List.of(result),ReplayOriginOsBridge.OPS)),"candidate class differs");
            need(Arrays.equals(ReplayOriginOsBridge.dexBytes(List.of(withoutUpdate(original)),ReplayOriginOsBridge.OPS),
                ReplayOriginOsBridge.dexBytes(List.of(withoutUpdate(result)),ReplayOriginOsBridge.OPS)),
                "unrelated BatteryService method changed");
            System.out.println("PASS: real HealthInfo charge current/voltage preserved, absent Vivo extension no longer decoded from real readings.");
            System.out.println("PASS: all other BatteryService methods unchanged, including native low power and thermal shutdown.");
            System.out.println("Battery candidate SHA-256: "+OriginOsNetworkPolicyBridge.sha(after));
        } finally { Files.deleteIfExists(delta); }
    }
}
