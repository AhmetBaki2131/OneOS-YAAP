import java.io.File;
import java.util.*;
import com.android.tools.smali.dexlib2.*;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.iface.instruction.*;
import com.android.tools.smali.dexlib2.iface.reference.*;
public final class OriginOsBatteryAudit {
    static final Set<String> KEYS=Set.of("low_battery","last_mode_flag","window_duration");
    static final Set<String> FIELDS=Set.of("mLowBat","mLastmodeflag","mWindowDuration");
    static boolean producer(Instruction i) {
        return i.getOpcode().name.startsWith("iput") && i instanceof ReferenceInstruction r
            && r.getReference() instanceof FieldReference f && FIELDS.contains(f.getName());
    }
    static boolean full(Method m) {
        return m.getDefiningClass().equals("Lcom/android/server/BatteryService;") &&
            Set.of("update","shutdownIfNoPowerLocked","shutdownIfOverTempLocked","shouldShutdownLocked").contains(m.getName());
    }
    static boolean match(Method m) {
        if(m.getImplementation()==null) return false;
        if(full(m)) return true;
        for(var i:m.getImplementation().getInstructions()) {
            if(producer(i)) return true;
            if(i instanceof ReferenceInstruction r && r.getReference() instanceof StringReference s
                && KEYS.contains(s.getString())) return true;
        }
        return false;
    }
    public static void main(String[] args) throws Exception {
        for(String path:args) {
            var dex = DexFileFactory.loadDexContainer(new File(path), Opcodes.forApi(35));
            System.out.println("INPUT: "+new File(path).getName());
            for(String entry:dex.getDexEntryNames()) {
                var file=dex.getEntry(entry).getDexFile();
                for(var cls:file.getClasses()) for(var m:cls.getMethods()) {
                    if(!match(m)) continue;
                    var code=new ArrayList<Instruction>();
                    for(var ins:m.getImplementation().getInstructions()) code.add(ins);
                    System.out.printf("MATCH %s %s->%s%s registers=%d instructions=%d%n",
                        entry,cls.getType(),m.getName(),m.getParameterTypes(),m.getImplementation().getRegisterCount(),code.size());
                    int[] offsets=new int[code.size()]; int pc=0;
                    for(int j=0;j<code.size();j++){offsets[j]=pc;pc+=code.get(j).getCodeUnits();}
                    var wanted=new TreeSet<Integer>();
                    for(int j=0;j<code.size();j++) {
                        if(producer(code.get(j))) {
                            for(int k=Math.max(0,j-45); k<Math.min(code.size(),j+15); k++) wanted.add(k);
                        } else if(code.get(j) instanceof ReferenceInstruction r && r.getReference() instanceof StringReference s && KEYS.contains(s.getString())) {
                            for(int k=Math.max(0,j-12); k<Math.min(code.size(),j+16); k++) wanted.add(k);
                        }
                    }
                    if(full(m)) for(int k=0;k<code.size();k++) wanted.add(k);
                    for(int k:wanted){
                        var i=code.get(k);
                        String regs="";
                        if(i instanceof FiveRegisterInstruction a) regs=" regs="+a.getRegisterCount()+":"+a.getRegisterC()+","+a.getRegisterD()+","+a.getRegisterE()+","+a.getRegisterF()+","+a.getRegisterG();
                        else if(i instanceof ThreeRegisterInstruction a) regs=" v"+a.getRegisterA()+",v"+a.getRegisterB()+",v"+a.getRegisterC();
                        else if(i instanceof TwoRegisterInstruction a) regs=" v"+a.getRegisterA()+",v"+a.getRegisterB();
                        else if(i instanceof OneRegisterInstruction a) regs=" v"+a.getRegisterA();
                        String operand="";
                        if(i instanceof ReferenceInstruction r) operand=" "+r.getReference();
                        if(i instanceof NarrowLiteralInstruction n) operand+=" #"+n.getNarrowLiteral();
                        if(i instanceof OffsetInstruction o) operand+=" =>"+(offsets[k]+o.getCodeOffset());
                        System.out.printf("%04d %s%s%s%n",offsets[k],i.getOpcode().name,regs,operand);
                    }
                    System.out.println("END MATCH");
                }
            }
        }
    }
}
