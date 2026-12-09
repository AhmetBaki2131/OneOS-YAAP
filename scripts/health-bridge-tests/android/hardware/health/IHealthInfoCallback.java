package android.hardware.health;
public interface IHealthInfoCallback {
    int getInterfaceVersion() throws android.os.RemoteException;
    String getInterfaceHash() throws android.os.RemoteException;
    void healthInfoChanged(HealthInfo info) throws android.os.RemoteException;
    abstract class Stub implements IHealthInfoCallback {}
}
