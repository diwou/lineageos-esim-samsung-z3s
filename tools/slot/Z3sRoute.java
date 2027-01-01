// SPDX-License-Identifier: Apache-2.0
import java.util.ArrayList;
import java.util.List;

public final class Z3sRoute {
    public static void main(String[] args) throws Exception {
        if (args.length != 1 || !(args[0].equals("1") || args[0].equals("2")))
            throw new IllegalArgumentException("Expected 1 or 2");
        Class<?> sm = Class.forName("android.os.ServiceManager");
        Object binder = sm.getMethod("getService", String.class).invoke(null, "phone");
        Class<?> stub = Class.forName("com.android.internal.telephony.ITelephony$Stub");
        Object phone = stub.getMethod("asInterface", Class.forName("android.os.IBinder")).invoke(null, binder);
        Class<?> mapping = Class.forName("android.telephony.UiccSlotMapping");
        java.lang.reflect.Constructor<?> make = mapping.getConstructor(int.class,int.class,int.class);
        List<Object> slots = new ArrayList<>();
        // Port, physical slot, logical modem.
        slots.add(make.newInstance(0,0,0));
        slots.add(make.newInstance(0,Integer.parseInt(args[0]),1));
        Object ok = Class.forName("com.android.internal.telephony.ITelephony")
            .getMethod("setSimSlotMapping", List.class).invoke(phone, slots);
        System.out.println("setSimSlotMapping=" + ok);
        System.exit(Boolean.TRUE.equals(ok) ? 0 : 2);
    }
}
