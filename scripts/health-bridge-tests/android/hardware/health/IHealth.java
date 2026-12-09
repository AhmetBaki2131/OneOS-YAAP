package android.hardware.health;
import android.os.IBinder;
public interface IHealth { HealthInfo getHealthInfo(); public static class Stub { public static IHealth asInterface(IBinder b) { return (IHealth)b; } } }
