import java.io.*;import java.nio.file.*;import java.util.*;
import com.android.tools.smali.dexlib2.*;import com.android.tools.smali.dexlib2.iface.*;import com.android.tools.smali.dexlib2.iface.instruction.*;import com.android.tools.smali.dexlib2.iface.reference.*;
import com.android.tools.smali.dexlib2.builder.*;import com.android.tools.smali.dexlib2.builder.instruction.*;

public final class OneUi95CameraBridge extends OriginOsNetworkPolicyBridge{
 static final List<String> CLIENTS=List.of("Landroid/hardware/ICameraService","Landroid/hardware/camera2/ICameraDeviceUser");
 static Method patch(Method m,Integer number){
  if(number==null){
   int params=1;for(var p:m.getParameterTypes())params+=p.toString().equals("J")||p.toString().equals("D")?2:1;
   var b=new MethodImplementationBuilder(params+2);
   append(b,type(Opcode.NEW_INSTANCE,0,"Landroid/os/RemoteException;"),str(1,"A05 host does not expose "+m.getName()),
       call(Opcode.INVOKE_DIRECT,ref("Landroid/os/RemoteException;","<init>","V","Ljava/lang/String;"),0,1),reg(Opcode.THROW,0));
   return rebuild(m,b.getMethodImplementation());
  }
  var impl=new MutableMethodImplementation(m.getImplementation());
  int hits=0;
  for(int i=0;i<impl.getInstructions().size();i++){
   var ins=impl.getInstructions().get(i);
   if(!(ins instanceof ReferenceInstruction ri)||!(ri.getReference() instanceof MethodReference r)||
       !r.getDefiningClass().equals("Landroid/os/IBinder;")||!r.getName().equals("transact"))continue;
   int target=ins instanceof FiveRegisterInstruction f?f.getRegisterD():((RegisterRangeInstruction)ins).getStartRegister()+1;
   int found=-1;
   for(int j=i-1;j>=0;j--){
    var prior=impl.getInstructions().get(j);
    if(prior instanceof OneRegisterInstruction reg && reg.getRegisterA()==target && prior.getOpcode().setsRegister()){
      need(prior instanceof NarrowLiteralInstruction&&prior.getOpcode().name.startsWith("const"),"not literal transaction "+m);
      found=j;break;
    }
   }
   need(found>=0,"no transaction literal "+m);
   impl.replaceInstruction(found,new BuilderInstruction21s(Opcode.CONST_16,target,number));hits++;
  }
  need(hits==1,"unexpected transactions "+m);
  return rebuild(m,impl);
 }
 public static void main(String[] a)throws Exception{
  var gf=new File(a[0]);var hf=new File(a[1]);
  checked(gf,"6e1fd904e961bc3d93b6b7890d20c7ca287dfbec9858de2217104b1dc586fbab");
  checked(hf,"01309279063858e060192b0fa1a5441a8a0bb0b6b7f5aca19e96ad7c0d367304");
  var guest=classes(gf);var host=classes(hf);
  var patch=new TreeMap<String,ClassDef>();int remap=0,absent=0;
  for(String t:CLIENTS){
   var hostMethods=methods(require(host,t+";"));var hostSlots=A05RomAbiAudit.slots(require(host,t+"$Stub;"));
   var p=require(guest,t+"$Stub$Proxy;");var pm=methods(p);
   for(var e:new ArrayList<>(pm.entrySet())){
    var m=e.getValue();var current=CameraProxyAudit.tx(m);if(current==null)continue;
    Integer wanted=hostMethods.containsKey(e.getKey())?hostSlots.get(m.getName()):null;
    if(wanted==null){pm.put(e.getKey(),patch(m,null));absent++;}
    else if(!wanted.equals(current)){pm.put(e.getKey(),patch(m,wanted));remap++;}
   }
   patch.put(p.getType(),merge(p,fields(p),pm));
  }
  need(remap==20&&absent==15,"unexpected camera counts "+remap+" "+absent);
  var out=Path.of(a[2]);Files.createDirectories(out);
  OneUi95NetworkBridge.emit(guest,patch,out,"camera");
  System.out.println("Camera Java: "+remap+" host transactions corrected; "+absent+" absent Samsung calls fail before transact");
 }
}
