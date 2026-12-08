import java.io.*;
import java.nio.file.*;
import java.util.*;
public final class OneUi95Build {
 public static void main(String[] a)throws Exception {
    Path work=Path.of(a[1]), out=Path.of(a[2]);
    for (String type:List.of("framework","services")) {
        File source=new File(a[0],type+".jar"), output=out.resolve(type+".jar").toFile();
        var wanted=type.equals("framework")?OneOSA05PolicyReplay.FRAMEWORK:OneUi95PolicyReplay.SERVICE;
        OneOSA05PolicyReplay.replay(source,work.resolve(type+".base.dex").toFile(),
            work.resolve(type+".patch.dex").toFile(),wanted,output,work);
        OriginOsGuardAudit.verify(source,output,wanted);
    }
 }
}
