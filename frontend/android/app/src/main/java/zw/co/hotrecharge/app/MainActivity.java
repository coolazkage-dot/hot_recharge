package zw.co.hotrecharge.app;

import android.os.Bundle;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(HotVaultPlugin.class);
        super.onCreate(savedInstanceState);
    }
}
