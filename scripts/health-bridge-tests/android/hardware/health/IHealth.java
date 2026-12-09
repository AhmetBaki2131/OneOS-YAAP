package android.hardware.health;
import android.os.IBinder;
public interface IHealth { HealthInfo getHealthInfo(); void registerCallback(IHealthInfoCallback c) throws android.os.RemoteException; void unregisterCallback(IHealthInfoCallback c) throws android.os.RemoteException; public static class Stub { public static IHealth asInterface(IBinder b) { return (IHealth)b; } } }
