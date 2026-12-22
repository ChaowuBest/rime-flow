package net.rimeflow.check;

import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import java.io.File;
import java.nio.file.Files;
import java.security.KeyStore;
import java.security.SecureRandom;
import java.security.UnrecoverableKeyException;
import java.util.Arrays;
import javax.crypto.BadPaddingException;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.Mac;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;

import static java.nio.charset.StandardCharsets.ISO_8859_1;
import static java.nio.charset.StandardCharsets.US_ASCII;
import static java.nio.charset.StandardCharsets.UTF_8;

/** Synthetic clbdb experiment only. Never opens the IME's database or the system clipboard. */
final class ClipboardPrivacy {
    private static final String STORE = "AndroidKeyStore";
    private static final String AES = "net.rimeflow.check.lab.aes";
    private static final String MARK = "FLOW-LAB-7ac4-晚上见-";
    private static final int N = 32;
    private static final String SCHEMA = "CREATE TABLE clips(id INTEGER PRIMARY KEY, "
            + "tag TEXT UNIQUE NOT NULL, sensitive INTEGER NOT NULL, iv BLOB NOT NULL, body BLOB NOT NULL)";

    private final SecretKey dataKey;
    private final SecretKey indexKey;

    private ClipboardPrivacy(byte[] material) {
        dataKey = new SecretKeySpec(material, 0, 32, "AES");
        indexKey = new SecretKeySpec(material, 32, 32, "HmacSHA256");
        Arrays.fill(material, (byte) 0);
    }

    private static void check(boolean ok, String reason) {
        if (!ok) throw new AssertionError(reason);
    }

    private static void generate() throws Exception {
        KeyGenerator generator = KeyGenerator.getInstance("AES", STORE);
        generator.init(new KeyGenParameterSpec.Builder(AES,
                KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setKeySize(256).setBlockModes("GCM").setEncryptionPaddings("NoPadding").build());
        check(generator.generateKey().getEncoded() == null, "exportable wrapping key");
    }

    // Only the wrapping key lives in AndroidKeyStore. Do not retain unlocked keys across runs.
    private static ClipboardPrivacy unlock(SQLiteDatabase db, KeyStore store, boolean create) throws Exception {
        SecretKey wrappingKey = (SecretKey) store.getKey(AES, null);
        if (wrappingKey == null) throw new UnrecoverableKeyException(AES);
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        if (create) {
            cipher.init(Cipher.ENCRYPT_MODE, wrappingKey);
            byte[] material = new byte[64];
            new SecureRandom().nextBytes(material);
            try {
                db.execSQL("CREATE TABLE envelope(iv BLOB NOT NULL, keys BLOB NOT NULL)");
                db.execSQL("INSERT INTO envelope VALUES(?,?)", new Object[]{cipher.getIV(), cipher.doFinal(material)});
                return new ClipboardPrivacy(material);
            } finally {
                Arrays.fill(material, (byte) 0);
            }
        }
        try (Cursor row = db.rawQuery("SELECT iv, keys FROM envelope", null)) {
            check(row.moveToFirst(), "missing envelope");
            cipher.init(Cipher.DECRYPT_MODE, wrappingKey, new GCMParameterSpec(128, row.getBlob(0)));
            return new ClipboardPrivacy(cipher.doFinal(row.getBlob(1)));
        }
    }

    private String tag(int sensitive, byte[] text) throws Exception {
        Mac mac = Mac.getInstance("HmacSHA256");
        mac.init(indexKey);
        mac.update((byte) sensitive);
        return Base64.encodeToString(mac.doFinal(text), Base64.NO_WRAP);
    }

    private void save(SQLiteDatabase db, int number, int sensitive, int editId)
            throws Exception {
        byte[] text = (MARK + number).getBytes(UTF_8);
        String tag = tag(sensitive, text);
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, dataKey);
        cipher.updateAAD(aad(sensitive, tag));
        byte[] iv = cipher.getIV(), body = cipher.doFinal(text);
        if (editId == 0) {
            db.execSQL("INSERT INTO clips(tag,sensitive,iv,body) VALUES(?,?,?,?) "
                    + "ON CONFLICT(tag) DO NOTHING", new Object[]{tag, sensitive, iv, body});
        } else {
            db.execSQL("UPDATE clips SET tag=?,sensitive=?,iv=?,body=? WHERE id=?",
                    new Object[]{tag, sensitive, iv, body, editId});
        }
    }

    private static byte[] aad(int sensitive, String tag) {
        return (sensitive + tag).getBytes(US_ASCII);
    }

    private byte[] open(Cursor row) throws Exception {
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, dataKey, new GCMParameterSpec(128, row.getBlob(3)));
        cipher.updateAAD(aad(row.getInt(2), row.getString(1)));
        return cipher.doFinal(row.getBlob(4));
    }

    private void pages(SQLiteDatabase db) throws Exception {
        int seen = 0;
        for (int offset = 0; offset <= N; offset += 8) {
            try (Cursor rows = db.rawQuery("SELECT * FROM clips ORDER BY id LIMIT 8 OFFSET " + offset, null)) {
                while (rows.moveToNext()) {
                    int number = seen == N ? 0 : seen == 1 ? N : seen;
                    int sensitive = seen == N ? 1 : 0;
                    byte[] text = open(rows);
                    check(rows.getInt(0) == seen + 1 && rows.getInt(2) == sensitive
                            && (MARK + number).equals(new String(text, UTF_8))
                            && tag(sensitive, text).equals(rows.getString(1)), "page mismatch");
                    seen++;
                }
            }
        }
        check(seen == N + 1, "duplicate or missing clip");
    }

    private static void snapshot(File file) throws Exception {
        for (String suffix : new String[]{"", "-wal", "-journal", "-shm"}) {
            File part = new File(file + suffix);
            if (!suffix.isEmpty() && !part.exists()) continue;
            byte[] copy = Files.readAllBytes(part.toPath());
            if (suffix.isEmpty()) check(copy.length > 0, "empty database");
            String bytes = new String(copy, ISO_8859_1);
            for (String encoding : new String[]{"UTF-8", "UTF-16LE", "UTF-16BE"}) {
                check(!bytes.contains(new String(MARK.getBytes(encoding), ISO_8859_1)), "plaintext in db/log");
            }
        }
    }

    private static void missing(SQLiteDatabase db, KeyStore store) throws Exception {
        store.deleteEntry(AES);
        try {
            unlock(db, store, false).save(db, N + 1, 0, 0);
            throw new AssertionError("saved without key");
        } catch (UnrecoverableKeyException expected) {
            try (Cursor rows = db.rawQuery("SELECT count(*) FROM clips", null)) {
                check(rows.moveToFirst() && rows.getInt(0) == N + 1, "changed rows without key");
            }
        }
    }

    private static String percentiles(long[] times) {
        Arrays.sort(times);
        return times[15] / 1000 + "/" + times[30] / 1000;
    }

    // Plain control exists only in RAM. Neither path measures disk sync or keyboard latency.
    private String sample(boolean sealed) throws Exception {
        long[] writes = new long[N], reads = new long[N];
        try (SQLiteDatabase db = SQLiteDatabase.create(null)) {
            db.execSQL(SCHEMA);
            for (int i = 0; i < N; i++) {
                long start = System.nanoTime();
                if (sealed) save(db, i, 0, 0);
                else db.execSQL("INSERT INTO clips(tag,sensitive,iv,body) VALUES(?,?,?,?) "
                        + "ON CONFLICT(tag) DO NOTHING", new Object[]{MARK + i, 0, new byte[0], (MARK + i).getBytes(UTF_8)});
                writes[i] = System.nanoTime() - start;
            }
            for (int i = 0; i < N; i++) {
                String[] args = {Integer.toString(i + 1)};
                long start = System.nanoTime();
                byte[] text;
                try (Cursor row = db.rawQuery("SELECT * FROM clips WHERE id=?", args)) {
                    check(row.moveToFirst(), "missing sample");
                    text = sealed ? open(row) : row.getBlob(4);
                }
                reads[i] = System.nanoTime() - start;
                check((MARK + i).equals(new String(text, UTF_8)), "sample mismatch");
            }
        }
        return " write=" + percentiles(writes) + " read=" + percentiles(reads);
    }

    static String run(Context context, String phase) throws Exception {
        check("net.rimeflow.check".equals(context.getPackageName()), "test editor only");
        boolean write = "write".equals(phase);
        check(write || "read".equals(phase), "unknown phase");
        File file = new File(context.getNoBackupFilesDir(), "lab-clbdb");
        KeyStore store = KeyStore.getInstance(STORE);
        store.load(null);
        boolean retain = false;
        try {
            if (write) {
                SQLiteDatabase.deleteDatabase(file);
                generate();
            }
            int flags = SQLiteDatabase.ENABLE_WRITE_AHEAD_LOGGING | (write ? SQLiteDatabase.CREATE_IF_NECESSARY : 0);
            try (SQLiteDatabase db = SQLiteDatabase.openDatabase(file.getPath(), null, flags)) {
                int pid = android.os.Process.myPid();
                long before = System.nanoTime();
                ClipboardPrivacy session = unlock(db, store, write);
                long unlockUs = (System.nanoTime() - before) / 1000;
                if (write) {
                    db.setVersion(pid);
                    db.execSQL(SCHEMA);
                    for (int i = 0; i < N; i++) session.save(db, i, 0, 0);
                    session.save(db, 0, 1, 0);
                    session.save(db, 0, 0, 0);
                    session.save(db, N, 0, 2);
                    session.save(db, N, 0, 0);
                    session.pages(db);
                    snapshot(file);
                } else {
                    check(db.getVersion() != pid, "restart editor before read");
                    session.pages(db);
                    snapshot(file);
                    String result = "33 clips; unlock us=" + unlockUs + "; RAM SQLite n=32 p50/p95 us plain"
                            + session.sample(false) + " sealed" + session.sample(true);
                    db.execSQL("UPDATE clips SET sensitive=1 WHERE id=1");
                    try (Cursor row = db.rawQuery("SELECT * FROM clips WHERE id=1", null)) {
                        check(row.moveToFirst(), "missing edited clip");
                        try {
                            session.open(row);
                            throw new AssertionError("accepted modified sensitivity");
                        } catch (BadPaddingException expected) { /* authenticated metadata */ }
                    }
                    missing(db, store);
                    generate();
                    try {
                        unlock(db, store, false);
                        throw new AssertionError("wrong key accepted");
                    } catch (BadPaddingException expected) { /* GCM authentication failed. */ }
                    snapshot(file);
                    return result;
                }
            }
            snapshot(file);
            retain = true;
            return "33 encrypted clips; restart editor for read";
        } finally {
            if (!retain) {
                SQLiteDatabase.deleteDatabase(file);
                store.deleteEntry(AES);
            }
        }
    }
}
