package zw.co.hotrecharge.app;

import android.Manifest;
import android.content.ContentResolver;
import android.database.Cursor;
import android.os.Build;
import android.provider.ContactsContract;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;

import androidx.annotation.NonNull;
import androidx.biometric.BiometricManager;
import androidx.biometric.BiometricPrompt;
import androidx.core.content.ContextCompat;
import androidx.fragment.app.FragmentActivity;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.PermissionState;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;

import java.nio.charset.StandardCharsets;
import java.security.KeyPair;
import java.security.KeyPairGenerator;
import java.security.KeyStore;
import java.security.PrivateKey;
import java.security.Signature;
import java.security.spec.ECGenParameterSpec;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.concurrent.Executor;

@CapacitorPlugin(
    name = "HotVault",
    permissions = {
        @Permission(
            alias = "contacts",
            strings = { Manifest.permission.READ_CONTACTS }
        )
    }
)
public class HotVaultPlugin extends Plugin {
    private static final String KEYSTORE_PROVIDER = "AndroidKeyStore";
    private static final String ALIAS_PREFIX = "hot_vault_";

    @PluginMethod
    public void isBiometricAvailable(PluginCall call) {
        BiometricManager bm = BiometricManager.from(getContext());
        int weakOrStrong = bm.canAuthenticate(
            BiometricManager.Authenticators.BIOMETRIC_STRONG | BiometricManager.Authenticators.BIOMETRIC_WEAK
        );
        int strongOnly = bm.canAuthenticate(BiometricManager.Authenticators.BIOMETRIC_STRONG);

        JSObject ret = new JSObject();
        ret.put("available", weakOrStrong == BiometricManager.BIOMETRIC_SUCCESS);
        ret.put("strongAvailable", strongOnly == BiometricManager.BIOMETRIC_SUCCESS);
        ret.put("statusCode", weakOrStrong);
        call.resolve(ret);
    }

    @PluginMethod
    public void enrollBiometricKey(PluginCall call) {
        String aliasSuffix = call.getString("alias", "default");
        String alias = ALIAS_PREFIX + aliasSuffix.replaceAll("[^a-zA-Z0-9_-]", "");

        try {
            KeyPairGenerator kpg = KeyPairGenerator.getInstance(
                KeyProperties.KEY_ALGORITHM_EC,
                KEYSTORE_PROVIDER
            );

            KeyGenParameterSpec.Builder builder = new KeyGenParameterSpec.Builder(
                alias,
                KeyProperties.PURPOSE_SIGN
            )
                .setAlgorithmParameterSpec(new ECGenParameterSpec("secp256r1"))
                .setDigests(KeyProperties.DIGEST_SHA256)
                .setUserAuthenticationRequired(true);

            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                builder.setUserAuthenticationParameters(
                    0,
                    KeyProperties.AUTH_BIOMETRIC_STRONG
                );
            } else {
                builder.setUserAuthenticationValidityDurationSeconds(-1);
            }

            kpg.initialize(builder.build());
            KeyPair kp = kpg.generateKeyPair();
            String spkiB64 = Base64.encodeToString(kp.getPublic().getEncoded(), Base64.NO_WRAP);

            JSObject ret = new JSObject();
            ret.put("alias", alias);
            ret.put("publicKeyPem", spkiB64);
            ret.put("keyType", "ANDROID_KEYSTORE_ECDSA");
            call.resolve(ret);
        } catch (Exception e) {
            call.reject("Unable to generate hardware-backed biometric key: " + e.getMessage());
        }
    }

    @PluginMethod
    public void signChallengeWithBiometric(PluginCall call) {
        String aliasSuffix = call.getString("alias", "default");
        String alias = ALIAS_PREFIX + aliasSuffix.replaceAll("[^a-zA-Z0-9_-]", "");
        String challenge = call.getString("challenge");
        String title = call.getString("title", "HOT Vault Authorization");
        String subtitle = call.getString("subtitle", "Confirm this transaction with your biometrics");

        if (challenge == null || challenge.isEmpty()) {
            call.reject("Challenge payload is required.");
            return;
        }

        FragmentActivity activity = getActivity();
        if (activity == null) {
            call.reject("Activity unavailable.");
            return;
        }

        try {
            KeyStore ks = KeyStore.getInstance(KEYSTORE_PROVIDER);
            ks.load(null);
            PrivateKey privateKey = (PrivateKey) ks.getKey(alias, null);
            if (privateKey == null) {
                JSObject fallback = new JSObject();
                fallback.put("authenticated", false);
                fallback.put("usePin", true);
                fallback.put("reason", "No biometric key enrolled on this device.");
                call.resolve(fallback);
                return;
            }

            Signature signature = Signature.getInstance("SHA256withECDSA");
            signature.initSign(privateKey);
            BiometricPrompt.CryptoObject cryptoObject = new BiometricPrompt.CryptoObject(signature);

            activity.runOnUiThread(() -> {
                Executor executor = ContextCompat.getMainExecutor(getContext());
                BiometricPrompt prompt = new BiometricPrompt(
                    activity,
                    executor,
                    new BiometricPrompt.AuthenticationCallback() {
                        @Override
                        public void onAuthenticationSucceeded(@NonNull BiometricPrompt.AuthenticationResult result) {
                            super.onAuthenticationSucceeded(result);
                            try {
                                BiometricPrompt.CryptoObject co = result.getCryptoObject();
                                if (co == null || co.getSignature() == null) {
                                    call.reject("Missing cryptographic signature object.");
                                    return;
                                }
                                Signature sig = co.getSignature();
                                sig.update(challenge.getBytes(StandardCharsets.UTF_8));
                                byte[] signed = sig.sign();
                                JSObject ret = new JSObject();
                                ret.put("authenticated", true);
                                ret.put("signature", Base64.encodeToString(signed, Base64.NO_WRAP));
                                call.resolve(ret);
                            } catch (Exception ex) {
                                call.reject("Failed to sign HOT Vault challenge: " + ex.getMessage());
                            }
                        }

                        @Override
                        public void onAuthenticationError(int errorCode, @NonNull CharSequence errString) {
                            super.onAuthenticationError(errorCode, errString);
                            JSObject ret = new JSObject();
                            ret.put("authenticated", false);
                            ret.put("usePin", true);
                            ret.put("error", errString.toString());
                            call.resolve(ret);
                        }

                        @Override
                        public void onAuthenticationFailed() {
                            super.onAuthenticationFailed();
                        }
                    }
                );

                BiometricPrompt.PromptInfo promptInfo = new BiometricPrompt.PromptInfo.Builder()
                    .setTitle(title)
                    .setSubtitle(subtitle)
                    .setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_STRONG)
                    .setNegativeButtonText("Use HOT PIN")
                    .build();

                prompt.authenticate(promptInfo, cryptoObject);
            });
        } catch (Exception e) {
            JSObject ret = new JSObject();
            ret.put("authenticated", false);
            ret.put("usePin", true);
            ret.put("error", e.getMessage());
            call.resolve(ret);
        }
    }

    @PluginMethod
    public void authenticateAppLock(PluginCall call) {
        String title = call.getString("title", "Unlock HOT Recharge");
        String subtitle = call.getString("subtitle", "Verify your identity to access your wallet");

        FragmentActivity activity = getActivity();
        if (activity == null) {
            call.reject("Activity unavailable.");
            return;
        }

        activity.runOnUiThread(() -> {
            Executor executor = ContextCompat.getMainExecutor(getContext());
            BiometricPrompt prompt = new BiometricPrompt(
                activity,
                executor,
                new BiometricPrompt.AuthenticationCallback() {
                    @Override
                    public void onAuthenticationSucceeded(@NonNull BiometricPrompt.AuthenticationResult result) {
                        super.onAuthenticationSucceeded(result);
                        JSObject ret = new JSObject();
                        ret.put("authenticated", true);
                        call.resolve(ret);
                    }

                    @Override
                    public void onAuthenticationError(int errorCode, @NonNull CharSequence errString) {
                        super.onAuthenticationError(errorCode, errString);
                        JSObject ret = new JSObject();
                        ret.put("authenticated", false);
                        ret.put("usePin", true);
                        ret.put("error", errString.toString());
                        call.resolve(ret);
                    }
                }
            );

            BiometricPrompt.PromptInfo promptInfo = new BiometricPrompt.PromptInfo.Builder()
                .setTitle(title)
                .setSubtitle(subtitle)
                .setAllowedAuthenticators(
                    BiometricManager.Authenticators.BIOMETRIC_STRONG |
                    BiometricManager.Authenticators.BIOMETRIC_WEAK
                )
                .setNegativeButtonText("Use HOT PIN")
                .build();

            prompt.authenticate(promptInfo);
        });
    }

    @PluginMethod
    public void getContacts(PluginCall call) {
        if (getPermissionState("contacts") != PermissionState.GRANTED) {
            requestPermissionForAlias("contacts", call, "contactsPermsCallback");
            return;
        }
        readAndResolveContacts(call);
    }

    @PermissionCallback
    private void contactsPermsCallback(PluginCall call) {
        if (getPermissionState("contacts") == PermissionState.GRANTED) {
            readAndResolveContacts(call);
        } else {
            JSObject ret = new JSObject();
            ret.put("permission", "denied");
            ret.put("contacts", new JSArray());
            call.resolve(ret);
        }
    }

    private void readAndResolveContacts(PluginCall call) {
        Map<String, JSObject> dedup = new LinkedHashMap<>();
        ContentResolver resolver = getContext().getContentResolver();
        try (Cursor cursor = resolver.query(
            ContactsContract.CommonDataKinds.Phone.CONTENT_URI,
            new String[] {
                ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME,
                ContactsContract.CommonDataKinds.Phone.NUMBER
            },
            null,
            null,
            ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME + " ASC"
        )) {
            if (cursor != null) {
                int nameIdx = cursor.getColumnIndex(ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME);
                int numIdx = cursor.getColumnIndex(ContactsContract.CommonDataKinds.Phone.NUMBER);
                while (cursor.moveToNext() && dedup.size() < 250) {
                    String name = nameIdx >= 0 ? cursor.getString(nameIdx) : "";
                    String phone = numIdx >= 0 ? cursor.getString(numIdx) : "";
                    if (phone == null) continue;
                    String normalized = phone.replaceAll("[\\s\\-()]", "");
                    if (normalized.length() < 7 || dedup.containsKey(normalized)) continue;
                    JSObject item = new JSObject();
                    item.put("name", name != null ? name.trim() : normalized);
                    item.put("phone", normalized);
                    dedup.put(normalized, item);
                }
            }
        } catch (Exception e) {
            call.reject("Unable to read contacts: " + e.getMessage());
            return;
        }

        JSArray arr = new JSArray();
        for (JSObject obj : dedup.values()) {
            arr.put(obj);
        }
        JSObject ret = new JSObject();
        ret.put("permission", "granted");
        ret.put("contacts", arr);
        call.resolve(ret);
    }
}
