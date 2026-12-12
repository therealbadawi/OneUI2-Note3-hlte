#!/usr/bin/env python3
"""
Build Note3Buttons.apk: stock Samsung One UI 2.0 styled Buttons panel
injected natively into Settings -> Advanced features (and Settings Search),
with full multi-language localization extracted from LineageParts.apk & SecSettings.apk.
"""

import os
import re
import shutil
import struct
import subprocess
import tempfile
import zipfile
from xml.sax.saxutils import escape as xml_escape

WORK = os.environ.get("WORK_DIR", os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))
SCRATCH = os.environ.get("SCRATCH_DIR", os.path.join(WORK, "scratch"))
PREFIX = os.environ.get("PREFIX", "/usr")
JAVA_BIN = os.environ.get("JAVA_BIN", os.path.join(PREFIX, "lib/jvm/java-17-openjdk/bin"))
JAVAC = shutil.which("javac") or os.path.join(JAVA_BIN, "javac")
JAVA = shutil.which("java") or os.path.join(JAVA_BIN, "java")
D8_JAR = os.environ.get("D8_JAR", os.path.join(PREFIX, "share/java/d8.jar"))
APKSIGNER_JAR = os.environ.get("APKSIGNER_JAR", os.path.join(PREFIX, "share/java/apksigner.jar"))

LINEAGE_PARTS_APK = os.path.join(SCRATCH, "LineageParts.apk")
SEC_SETTINGS_APK = os.path.join(SCRATCH, "SecSettings.apk")
FWRES_APK = os.path.join(SCRATCH, "fwres.apk")
FRAMEWORK_JAR = os.path.join(SCRATCH, "framework.jar")
KEY_PEM = os.path.join(WORK, "debug.x509.pem")
KEY_PK8 = os.path.join(WORK, "debug.pk8")
OUT_APK = os.path.join(WORK, "Note3Buttons.apk")

# Strings to extract from LineageParts.apk: {src_name: dst_name}
LP_STRINGS = {
    "button_pref_title": "button_pref_title",
    "button_backlight_title": "button_backlight_title",
    "button_backlight_enabled": "button_backlight_enabled",
    "backlight_timeout_title": "backlight_timeout_title",
    "backlight_timeout_unlimited": "backlight_timeout_unlimited",
    "backlight_summary_disabled": "backlight_summary_disabled",
    "backlight_summary_enabled": "backlight_summary_enabled",
    "button_backlight_only_when_pressed_title": "button_backlight_only_when_pressed_title",
    "hardware_keys_home_key_title": "hardware_keys_home_key_title",
    "home_answer_call_title": "home_answer_call_title",
    "home_answer_call_summary": "home_answer_call_summary",
    "hardware_keys_power_key_title": "hardware_keys_power_key_title",
    "power_end_call_title": "power_end_call_title",
    "power_end_call_summary": "power_end_call_summary",
    "hardware_keys_volume_keys_title": "hardware_keys_volume_keys_title",
    "touchscreen_gestures_haptic_feedback_title": "touchscreen_gestures_haptic_feedback_title",
}

# Strings to extract from SecSettings.apk: {src_name: dst_name}
SEC_STRINGS = {
    "sec_quick_launch_camera": "sec_quick_launch_camera",
    "sec_function_key_double_press_title": "sec_function_key_double_press_title",
    "gesture_prevent_ringing_screen_title": "gesture_prevent_ringing_screen_title",
    "gesture_prevent_ringing_title": "gesture_prevent_ringing_title",
    "prevent_ringing_option_none": "prevent_ringing_option_none",
    "prevent_ringing_option_none_summary": "prevent_ringing_option_none_summary",
    "prevent_ringing_option_vibrate": "prevent_ringing_option_vibrate",
    "prevent_ringing_option_vibrate_summary": "prevent_ringing_option_vibrate_summary",
    "prevent_ringing_option_mute": "prevent_ringing_option_mute",
    "prevent_ringing_option_mute_summary": "prevent_ringing_option_mute_summary",
    "sec_vibrate_on_touch_title": "sec_vibrate_on_touch_title",
    "sec_vibrate_on_touch_summary": "sec_vibrate_on_touch_summary",
    "touch_and_hold_custom_seconds": "timeout_seconds_fmt",
    "cancel": "dialog_cancel",
}

# Natural translations for S Pen backlight description across top languages
SPEN_SUMMARY_I18N = {
    "": "Illuminate capacitive buttons when tapped with S Pen",
    "ar": "إضاءة أزرار اللمس عند النقر باستخدام قلم S Pen",
    "ro": "Iluminează butoanele capacitive la atingerea cu S Pen",
    "es": "Iluminar los botones táctiles al tocar con S Pen",
    "de": "Sensortasten beim Tippen mit dem S Pen beleuchten",
    "fr": "Éclairer les touches tactiles lorsqu'elles sont touchées avec le S Pen",
    "it": "Illumina i tasti a sfioramento quando toccati con S Pen",
    "pt": "Iluminar os botões táteis ao tocar com a S Pen",
    "pt-rBR": "Iluminar os botões táteis ao tocar com a S Pen",
    "ru": "Подсвечивать сенсорные кнопки при касании S Pen",
    "tr": "S Pen ile dokunulduğunda dokunmatik tuşları aydınlat",
    "pl": "Podświetlaj przyciski dotykowe po dotknięciu rysikiem S Pen",
    "uk": "Підсвічувати сенсорні кнопки при торканні S Pen",
    "nl": "Verlicht aanraaktoetsen bij aanraking met de S Pen",
    "ko": "S펜으로 터치할 때 터치 버튼 조명 켜기",
    "zh-rCN": "使用 S Pen 轻触时点亮电容式按键背光",
    "zh-rTW": "使用 S Pen 輕觸時點亮觸控按鍵背光",
    "ja": "Sペンでタップしたときにタッチキーを点灯",
    "vi": "Bật đèn phím cảm ứng khi chạm bằng S Pen",
    "in": "Nyalakan lampu tombol sentuh saat disentuh dengan S Pen",
    "cs": "Podsvítit dotyková tlačítka při klepnutí perem S Pen",
    "hu": "Érintőgombok megvilágítása S Pen érintésekor",
    "el": "Φωτισμός πλήκτρων αφής κατά το άγγιγμα με το S Pen",
    "fa": "روشن کردن نور دکمه‌های لمسی هنگام لمس با S Pen",
    "iw": "האר את מקשי המגע בעת הקשה עם S Pen",
}


def normalize_locale_qual(raw_qual):
    """Convert aapt2 resource config qualifier into valid Android values-<qual> dir suffix, or None to skip."""
    if raw_qual == "":
        return ""
    # Skip non-locale qualifiers (e.g. night, land, sw600dp, v21, mcc, etc.)
    # Valid locale forms from aapt2: "ar", "es-rUS", "pt-rBR", "zh-rCN", "b+sr+Latn", "en-rGB", "fil", "ast"
    # Sometimes aapt2 attaches version like "ar-v21" or "en-rGB-ldltr" — reject anything containing non-locale parts.
    if re.fullmatch(r"[a-z]{2,3}(-r[A-Z]{2})?", raw_qual):
        return raw_qual
    if re.fullmatch(r"b\+[a-z]{2,3}(\+[A-Za-z0-9]{2,4})+", raw_qual):
        return raw_qual
    return None


def unescape_aapt2_str(s):
    """Unescape aapt2 dump double-quoted string back to raw text."""
    # aapt2 outputs \n, \t, \", \\, \uXXXX
    out = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == "\\" and i + 1 < n:
            nxt = s[i + 1]
            if nxt == "n":
                out.append("\n"); i += 2
            elif nxt == "t":
                out.append("\t"); i += 2
            elif nxt == '"':
                out.append('"'); i += 2
            elif nxt == "'":
                out.append("'"); i += 2
            elif nxt == "\\":
                out.append("\\"); i += 2
            elif nxt == "u" and i + 5 < n:
                try:
                    out.append(chr(int(s[i + 2 : i + 6], 16)))
                    i += 6
                except ValueError:
                    out.append(c); i += 1
            else:
                out.append(nxt); i += 2
        else:
            out.append(c); i += 1
    return "".join(out)


def escape_android_xml_string(text):
    """Escape raw text safely for Android strings.xml (quotes, apostrophes, newlines, XML chars, @/? prefix)."""
    s = xml_escape(text)
    s = s.replace("\\", "\\\\")
    s = s.replace("\n", "\\n")
    s = s.replace("\t", "\\t")
    s = s.replace("'", "\\'")
    s = s.replace('"', '\\"')
    if s.startswith("@") or s.startswith("?"):
        s = "\\" + s
    return s


def extract_strings_from_apk(apk_path, wanted_map):
    """Return dict: {locale_qual: {dst_key: raw_text}}."""
    res = {}
    p = subprocess.Popen(
        ["aapt2", "dump", "resources", apk_path],
        stdout=subprocess.PIPE,
        text=True,
        errors="replace",
    )
    cur_dst = None
    pat_val = re.compile(r'^\(([^)]*)\)\s+"(.*)"$')
    for line in p.stdout:
        s = line.strip()
        if s.startswith("resource 0x"):
            if "string/" in s:
                name = s.split("string/", 1)[1].split()[0]
                cur_dst = wanted_map.get(name)
            else:
                cur_dst = None
        elif cur_dst:
            m = pat_val.match(s)
            if m:
                qual = normalize_locale_qual(m.group(1))
                if qual is not None:
                    val = unescape_aapt2_str(m.group(2))
                    res.setdefault(qual, {})[cur_dst] = val
    p.wait()
    return res


def validate_format_string(val, dst_key):
    """Ensure format strings are valid for aapt2 & String.format."""
    if dst_key == "timeout_seconds_fmt":
        # Must contain %s or %1$s
        if "%s" not in val and "%1$s" not in val:
            return False
    return True


def write_resources(res_dir, translations):
    # Ensure default locale ("") has every required string
    defaults = {
        "button_pref_title": "Buttons",
        "button_backlight_title": "Backlight",
        "button_backlight_enabled": "Illuminate buttons",
        "backlight_timeout_title": "Illumination timeout",
        "backlight_timeout_unlimited": "Don't turn off",
        "backlight_summary_disabled": "Disabled",
        "backlight_summary_enabled": "Enabled",
        "button_backlight_only_when_pressed_title": "Illuminate buttons only when pressed",
        "hardware_keys_home_key_title": "Home button",
        "home_answer_call_title": "Answer call",
        "home_answer_call_summary": "Answer incoming calls by pressing the home button",
        "hardware_keys_power_key_title": "Power button",
        "power_end_call_title": "End call",
        "power_end_call_summary": "End the current call by pressing the power button",
        "hardware_keys_volume_keys_title": "Volume buttons",
        "touchscreen_gestures_haptic_feedback_title": "Haptic feedback",
        "sec_quick_launch_camera": "Quick launch camera",
        "sec_function_key_double_press_title": "Double press",
        "gesture_prevent_ringing_screen_title": "Prevent ringing",
        "gesture_prevent_ringing_title": "Press Power & Volume Up together to",
        "prevent_ringing_option_none": "Do nothing",
        "prevent_ringing_option_none_summary": "Off",
        "prevent_ringing_option_vibrate": "Vibrate",
        "prevent_ringing_option_vibrate_summary": "On (vibrate)",
        "prevent_ringing_option_mute": "Mute",
        "prevent_ringing_option_mute_summary": "On (mute)",
        "sec_vibrate_on_touch_title": "Touch interactions",
        "sec_vibrate_on_touch_summary": "Vibrate when you tap navigation buttons or touch and hold items on the screen.",
        "timeout_seconds_fmt": "%s seconds",
        "dialog_cancel": "Cancel",
    }
    base = translations.setdefault("", {})
    for k, v in defaults.items():
        if k not in base or not base[k].strip():
            base[k] = v

    # Collect all locales that have at least 4 translated keys (avoid noisy partial junk locales)
    locales = [""]
    for loc, kv in sorted(translations.items()):
        if loc and len(kv) >= 4:
            locales.append(loc)

    print(f"Generating strings.xml for {len(locales)} locales...", flush=True)

    for loc in locales:
        kv = translations.get(loc, {})
        def get_s(key):
            if key in kv and kv[key].strip():
                return kv[key].strip()
            # fallback to base language (e.g. pt-rBR -> pt)
            if "-r" in loc:
                parent = loc.split("-r")[0]
                pkv = translations.get(parent, {})
                if key in pkv and pkv[key].strip():
                    return pkv[key].strip()
            return base[key]

        # Build clean strings for this locale
        out_kv = {}
        for key in defaults:
            if loc == "":
                out_kv[key] = get_s(key)
            elif key in kv and kv[key].strip() and validate_format_string(kv[key].strip(), key):
                out_kv[key] = kv[key].strip()

        # Compose localized composite strings when we have components (or always for default)
        if loc == "" or any(k in kv for k in ("button_backlight_title", "hardware_keys_home_key_title", "hardware_keys_power_key_title")):
            sep = "، " if loc.startswith("ar") or loc.startswith("fa") else ", "
            out_kv["button_pref_summary"] = f"{get_s('button_backlight_title')}{sep}{get_s('hardware_keys_home_key_title')}{sep}{get_s('hardware_keys_power_key_title')}"
        if loc == "" or any(k in kv for k in ("hardware_keys_power_key_title", "hardware_keys_volume_keys_title")):
            out_kv["power_and_volume_title"] = f"{get_s('hardware_keys_power_key_title')} & {get_s('hardware_keys_volume_keys_title')}"
        if loc == "" or any(k in kv for k in ("sec_function_key_double_press_title", "hardware_keys_home_key_title")):
            out_kv["quick_launch_home_label"] = f"{get_s('sec_function_key_double_press_title')} · {get_s('hardware_keys_home_key_title')}"
        if loc == "" or any(k in kv for k in ("sec_function_key_double_press_title", "hardware_keys_power_key_title")):
            out_kv["quick_launch_power_label"] = f"{get_s('sec_function_key_double_press_title')} · {get_s('hardware_keys_power_key_title')}"

        # S Pen strings
        if loc == "":
            out_kv["spen_backlight_title"] = "S Pen"
            out_kv["spen_backlight_summary"] = SPEN_SUMMARY_I18N[""]
        else:
            spen_sum = SPEN_SUMMARY_I18N.get(loc) or SPEN_SUMMARY_I18N.get(loc.split("-r")[0])
            if spen_sum:
                out_kv["spen_backlight_summary"] = spen_sum

        vdir = os.path.join(res_dir, "values" if loc == "" else f"values-{loc}")
        os.makedirs(vdir, exist_ok=True)
        lines = ['<?xml version="1.0" encoding="utf-8"?>', "<resources>"]
        for k in sorted(out_kv):
            formatted = ' formatted="false"' if (k != "timeout_seconds_fmt" and "%" in out_kv[k]) else ""
            lines.append(f'    <string name="{k}"{formatted}>{escape_android_xml_string(out_kv[k])}</string>')
        lines.append("</resources>\n")
        with open(os.path.join(vdir, "strings.xml"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

    # Exact Samsung One UI 2.0 SESL light & dark colors (from SecSettings.apk)
    os.makedirs(os.path.join(res_dir, "values"), exist_ok=True)
    os.makedirs(os.path.join(res_dir, "values-night"), exist_ok=True)

    with open(os.path.join(res_dir, "values", "colors.xml"), "w", encoding="utf-8") as f:
        f.write("""<?xml version="1.0" encoding="utf-8"?>
<resources>
    <color name="oneui_bg">#FFF2F2F2</color>
    <color name="oneui_card_bg">#FFFCFCFC</color>
    <color name="oneui_text_primary">#FF252525</color>
    <color name="oneui_text_secondary">#FF909090</color>
    <color name="oneui_subheader_text">#FF909090</color>
    <color name="oneui_accent">#FF0381FE</color>
    <color name="oneui_accent_text">#FF0072DE</color>
    <color name="oneui_divider">#FFE6E6E6</color>
    <color name="oneui_ripple">#1A000000</color>
    <color name="oneui_icon_tint">#FF252525</color>
</resources>
""")

    with open(os.path.join(res_dir, "values-night", "colors.xml"), "w", encoding="utf-8") as f:
        f.write("""<?xml version="1.0" encoding="utf-8"?>
<resources>
    <color name="oneui_bg">#FF080808</color>
    <color name="oneui_card_bg">#FF171717</color>
    <color name="oneui_text_primary">#FFFAFAFA</color>
    <color name="oneui_text_secondary">#FF999999</color>
    <color name="oneui_subheader_text">#FF999999</color>
    <color name="oneui_accent">#FF0381FE</color>
    <color name="oneui_accent_text">#FF3E91FF</color>
    <color name="oneui_divider">#26D4D4D4</color>
    <color name="oneui_ripple">#33FFFFFF</color>
    <color name="oneui_icon_tint">#FFFAFAFA</color>
</resources>
""")

    with open(os.path.join(res_dir, "values", "bools.xml"), "w", encoding="utf-8") as f:
        f.write("""<?xml version="1.0" encoding="utf-8"?>
<resources>
    <bool name="is_light_theme">true</bool>
</resources>
""")

    with open(os.path.join(res_dir, "values-night", "bools.xml"), "w", encoding="utf-8") as f:
        f.write("""<?xml version="1.0" encoding="utf-8"?>
<resources>
    <bool name="is_light_theme">false</bool>
</resources>
""")

    with open(os.path.join(res_dir, "values", "styles.xml"), "w", encoding="utf-8") as f:
        f.write("""<?xml version="1.0" encoding="utf-8"?>
<resources>
    <style name="Theme.Note3Buttons" parent="@android:style/Theme.DeviceDefault.Settings">
        <item name="android:windowNoTitle">true</item>
        <item name="android:windowActionBar">false</item>
        <item name="android:windowBackground">@color/oneui_bg</item>
        <item name="android:statusBarColor">@color/oneui_bg</item>
        <item name="android:navigationBarColor">@color/oneui_bg</item>
        <item name="android:windowLightStatusBar">@bool/is_light_theme</item>
        <item name="android:windowLightNavigationBar">@bool/is_light_theme</item>
        <item name="android:colorPrimary">@color/oneui_accent</item>
        <item name="android:colorPrimaryDark">@color/oneui_bg</item>
        <item name="android:colorAccent">@color/oneui_accent</item>
        <item name="android:colorControlActivated">@color/oneui_accent</item>
    </style>
</resources>
""")

    ddir = os.path.join(res_dir, "drawable")
    os.makedirs(ddir, exist_ok=True)

    # One UI 2.0 26dp rounded card background
    with open(os.path.join(ddir, "oneui_card_bg.xml"), "w", encoding="utf-8") as f:
        f.write("""<?xml version="1.0" encoding="utf-8"?>
<shape xmlns:android="http://schemas.android.com/apk/res/android"
    android:shape="rectangle">
    <solid android:color="@color/oneui_card_bg" />
    <corners android:radius="26dp" />
</shape>
""")

    # One UI 2.0 list row ripple
    with open(os.path.join(ddir, "oneui_row_ripple.xml"), "w", encoding="utf-8") as f:
        f.write("""<?xml version="1.0" encoding="utf-8"?>
<ripple xmlns:android="http://schemas.android.com/apk/res/android"
    android:color="@color/oneui_ripple">
    <item android:id="@android:id/mask">
        <color android:color="#FFFFFFFF" />
    </item>
</ripple>
""")

    # One UI 2.0 back chevron (autoMirrored for RTL languages like Arabic/Hebrew)
    with open(os.path.join(ddir, "ic_oneui_back.xml"), "w", encoding="utf-8") as f:
        f.write("""<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="24dp"
    android:height="24dp"
    android:viewportWidth="24"
    android:viewportHeight="24"
    android:autoMirrored="true">
    <path
        android:fillColor="@color/oneui_icon_tint"
        android:pathData="M15.41,4.41L14,3L6,11L14,19L15.41,17.59L8.83,11Z" />
</vector>
""")

    # Clean One UI icon for app metadata
    with open(os.path.join(ddir, "ic_buttons_settings.xml"), "w", encoding="utf-8") as f:
        f.write("""<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="24dp"
    android:height="24dp"
    android:viewportWidth="24"
    android:viewportHeight="24">
    <path
        android:fillColor="#FFFDBA44"
        android:pathData="M12,2A10,10 0 1,0 22,12A10,10 0 0,0 12,2Z" />
    <path
        android:fillColor="#FFFFFFFF"
        android:pathData="M6,10.5H8.5V13.5H6ZM10.75,10.5H13.25V13.5H10.75ZM15.5,10.5H18V13.5H15.5Z" />
</vector>
""")


def write_manifest(manifest_path):
    with open(manifest_path, "w", encoding="utf-8") as f:
        f.write("""<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="com.note3port.buttons"
    android:versionCode="1"
    android:versionName="1.0">

    <uses-sdk android:minSdkVersion="29" android:targetSdkVersion="29" />

    <uses-permission android:name="android.permission.WRITE_SETTINGS" />
    <uses-permission android:name="android.permission.WRITE_SECURE_SETTINGS" />

    <application
        android:label="@string/button_pref_title"
        android:icon="@drawable/ic_buttons_settings"
        android:theme="@style/Theme.Note3Buttons"
        android:supportsRtl="true"
        android:directBootAware="true"
        android:allowBackup="false">

        <activity
            android:name=".ButtonsActivity"
            android:label="@string/button_pref_title"
            android:theme="@style/Theme.Note3Buttons"
            android:exported="true">

            <intent-filter>
                <action android:name="com.android.settings.action.IA_SETTINGS" />
                <category android:name="android.intent.category.DEFAULT" />
            </intent-filter>

            <intent-filter>
                <action android:name="com.note3port.buttons.ACTION_BUTTONS_SETTINGS" />
                <category android:name="android.intent.category.DEFAULT" />
            </intent-filter>

            <meta-data
                android:name="com.android.settings.category"
                android:value="com.samsung.android.settings.category.ia.usefulfeatures" />
            <meta-data
                android:name="com.android.settings.keyhint"
                android:value="note3_buttons_settings" />
            <meta-data
                android:name="com.android.settings.title"
                android:resource="@string/button_pref_title" />
            <meta-data
                android:name="com.android.settings.summary"
                android:resource="@string/button_pref_summary" />
            <meta-data
                android:name="com.android.settings.order"
                android:value="820" />
        </activity>

        <provider
            android:name=".ButtonsSearchProvider"
            android:authorities="com.note3port.buttons.search"
            android:exported="true"
            android:grantUriPermissions="true"
            android:multiprocess="false"
            android:permission="android.permission.READ_SEARCH_INDEXABLES">
            <intent-filter>
                <action android:name="android.content.action.SEARCH_INDEXABLES_PROVIDER" />
            </intent-filter>
        </provider>

    </application>
</manifest>
""")


def write_android_stubs(stub_dir):
    """Write minimal compile-time stubs matching Android 10 framework.jar signatures."""
    stubs = {
        "android/os/Bundle.java": """package android.os;
public class Bundle {}
""",
        "android/net/Uri.java": """package android.net;
public class Uri {}
""",
        "android/util/DisplayMetrics.java": """package android.util;
public class DisplayMetrics { public float density; }
""",
        "android/util/TypedValue.java": """package android.util;
public class TypedValue {
    public static final int COMPLEX_UNIT_SP = 2;
    public int resourceId;
}
""",
        "android/util/Log.java": """package android.util;
public class Log {
    public static int w(String tag, String msg, Throwable tr) { return 0; }
    public static int w(String tag, String msg) { return 0; }
}
""",
        "android/content/res/Resources.java": """package android.content.res;
import android.util.DisplayMetrics;
import android.util.TypedValue;
public class Resources {
    public DisplayMetrics getDisplayMetrics() { return null; }
    public int getColor(int id, Theme theme) { return 0; }
    public String getString(int id) { return null; }
    public String getString(int id, Object... formatArgs) { return null; }
    public static class Theme {
        public boolean resolveAttribute(int resid, TypedValue outValue, boolean resolveRefs) { return false; }
    }
}
""",
        "android/content/SharedPreferences.java": """package android.content;
public interface SharedPreferences {
    boolean getBoolean(String key, boolean defValue);
    int getInt(String key, int defValue);
    Editor edit();
    interface Editor {
        Editor putBoolean(String key, boolean value);
        Editor putInt(String key, int value);
        void apply();
    }
}
""",
        "android/content/ContentResolver.java": """package android.content;
public class ContentResolver {}
""",
        "android/content/ContentProvider.java": """package android.content;
public abstract class ContentProvider {
    public final Context getContext() { return null; }
    public abstract boolean onCreate();
}
""",
        "android/content/DialogInterface.java": """package android.content;
public interface DialogInterface {
    void dismiss();
    interface OnClickListener {
        void onClick(DialogInterface dialog, int which);
    }
}
""",
        "android/content/Context.java": """package android.content;
import android.content.res.Resources;
public abstract class Context {
    public static final int MODE_PRIVATE = 0;
    public abstract ContentResolver getContentResolver();
    public abstract Resources getResources();
    public abstract Resources.Theme getTheme();
    public abstract Context createDeviceProtectedStorageContext();
    public abstract SharedPreferences getSharedPreferences(String name, int mode);
    public final String getString(int resId) { return null; }
    public final String getString(int resId, Object... formatArgs) { return null; }
    public final int getColor(int id) { return 0; }
}
""",
        "android/database/Cursor.java": """package android.database;
public interface Cursor {}
""",
        "android/database/MatrixCursor.java": """package android.database;
public class MatrixCursor implements Cursor {
    public MatrixCursor(String[] columnNames) {}
    public void addRow(Object[] columnValues) {}
}
""",
        "android/provider/Settings.java": """package android.provider;
import android.content.ContentResolver;
public final class Settings {
    public static final class System {
        public static int getInt(ContentResolver cr, String name, int def) { return def; }
        public static boolean putInt(ContentResolver cr, String name, int value) { return false; }
    }
    public static final class Secure {
        public static int getInt(ContentResolver cr, String name, int def) { return def; }
        public static boolean putInt(ContentResolver cr, String name, int value) { return false; }
    }
}
""",
        "android/provider/SearchIndexablesContract.java": """package android.provider;
public class SearchIndexablesContract {
    public static final String[] INDEXABLES_RAW_COLUMNS = new String[16];
    public static final int COLUMN_INDEX_RAW_RANK = 0;
    public static final int COLUMN_INDEX_RAW_TITLE = 1;
    public static final int COLUMN_INDEX_RAW_SUMMARY_ON = 2;
    public static final int COLUMN_INDEX_RAW_SUMMARY_OFF = 3;
    public static final int COLUMN_INDEX_RAW_ENTRIES = 4;
    public static final int COLUMN_INDEX_RAW_KEYWORDS = 5;
    public static final int COLUMN_INDEX_RAW_SCREEN_TITLE = 6;
    public static final int COLUMN_INDEX_RAW_CLASS_NAME = 7;
    public static final int COLUMN_INDEX_RAW_ICON_RESID = 8;
    public static final int COLUMN_INDEX_RAW_INTENT_ACTION = 9;
    public static final int COLUMN_INDEX_RAW_INTENT_TARGET_PACKAGE = 10;
    public static final int COLUMN_INDEX_RAW_INTENT_TARGET_CLASS = 11;
    public static final int COLUMN_INDEX_RAW_KEY = 12;
    public static final int COLUMN_INDEX_RAW_USER_ID = 13;
    public static final int COLUMN_INDEX_RAW_PAYLOAD_TYPE = 14;
    public static final int COLUMN_INDEX_RAW_PAYLOAD = 15;
}
""",
        "android/provider/SearchIndexablesProvider.java": """package android.provider;
import android.content.ContentProvider;
import android.database.Cursor;
public abstract class SearchIndexablesProvider extends ContentProvider {
    public abstract Cursor queryXmlResources(String[] projection);
    public abstract Cursor queryRawData(String[] projection);
    public abstract Cursor queryNonIndexableKeys(String[] projection);
}
""",
        "android/graphics/Typeface.java": """package android.graphics;
public class Typeface {
    public static final int NORMAL = 0;
    public static Typeface create(String familyName, int style) { return null; }
}
""",
        "android/view/Gravity.java": """package android.view;
public class Gravity {
    public static final int CENTER = 17;
    public static final int CENTER_VERTICAL = 16;
    public static final int START = 8388611;
}
""",
        "android/view/ViewParent.java": """package android.view;
public interface ViewParent {
    ViewParent getParent();
}
""",
        "android/view/View.java": """package android.view;
import android.content.Context;
public class View {
    public static final int OVER_SCROLL_ALWAYS = 0;
    public static final int TEXT_ALIGNMENT_VIEW_START = 5;
    public View(Context context) {}
    public ViewParent getParent() { return null; }
    public boolean isEnabled() { return true; }
    public void setBackgroundColor(int color) {}
    public void setBackgroundResource(int resid) {}
    public void setPaddingRelative(int start, int top, int end, int bottom) {}
    public void setLayoutParams(ViewGroup.LayoutParams params) {}
    public void setClickable(boolean clickable) {}
    public void setFocusable(boolean focusable) {}
    public void setEnabled(boolean enabled) {}
    public void setAlpha(float alpha) {}
    public void setClipToOutline(boolean clipToOutline) {}
    public void setContentDescription(CharSequence contentDescription) {}
    public void setOverScrollMode(int overScrollMode) {}
    public void setTextAlignment(int textAlignment) {}
    public void setOnClickListener(OnClickListener l) {}
    public void setOnScrollChangeListener(OnScrollChangeListener l) {}
    public interface OnClickListener { void onClick(View v); }
    public interface OnScrollChangeListener {
        void onScrollChange(View v, int scrollX, int scrollY, int oldScrollX, int oldScrollY);
    }
}
""",
        "android/view/ViewGroup.java": """package android.view;
import android.content.Context;
public abstract class ViewGroup extends View implements ViewParent {
    public ViewGroup(Context context) { super(context); }
    public void addView(View child) {}
    public void addView(View child, LayoutParams params) {}
    public void setClipToPadding(boolean clipToPadding) {}
    public static class LayoutParams {
        public static final int MATCH_PARENT = -1;
        public static final int WRAP_CONTENT = -2;
        public LayoutParams(int width, int height) {}
    }
    public static class MarginLayoutParams extends LayoutParams {
        public MarginLayoutParams(int width, int height) { super(width, height); }
        public void setMargins(int left, int top, int right, int bottom) {}
        public void setMarginStart(int start) {}
        public void setMarginEnd(int end) {}
    }
}
""",
        "android/widget/LinearLayout.java": """package android.widget;
import android.content.Context;
import android.view.ViewGroup;
public class LinearLayout extends ViewGroup {
    public static final int HORIZONTAL = 0;
    public static final int VERTICAL = 1;
    public LinearLayout(Context context) { super(context); }
    public void setOrientation(int orientation) {}
    public void setGravity(int gravity) {}
    public static class LayoutParams extends ViewGroup.MarginLayoutParams {
        public LayoutParams(int width, int height) { super(width, height); }
        public LayoutParams(int width, int height, float weight) { super(width, height); }
    }
}
""",
        "android/widget/ScrollView.java": """package android.widget;
import android.content.Context;
import android.view.ViewGroup;
public class ScrollView extends ViewGroup {
    public ScrollView(Context context) { super(context); }
    public void setFillViewport(boolean fillViewport) {}
}
""",
        "android/widget/TextView.java": """package android.widget;
import android.content.Context;
import android.graphics.Typeface;
import android.view.View;
public class TextView extends View {
    public TextView(Context context) { super(context); }
    public void setText(CharSequence text) {}
    public void setText(int resid) {}
    public void setTextSize(int unit, float size) {}
    public void setTextColor(int color) {}
    public void setTypeface(Typeface tf) {}
    public void setGravity(int gravity) {}
    public void setLineSpacing(float add, float mult) {}
    public void setSingleLine(boolean singleLine) {}
}
""",
        "android/widget/ImageView.java": """package android.widget;
import android.content.Context;
import android.view.View;
public class ImageView extends View {
    public ImageView(Context context) { super(context); }
    public void setImageResource(int resId) {}
    public void setScaleType(ScaleType scaleType) {}
    public enum ScaleType { CENTER_INSIDE }
}
""",
        "android/widget/CompoundButton.java": """package android.widget;
import android.content.Context;
public abstract class CompoundButton extends TextView {
    public CompoundButton(Context context) { super(context); }
    public boolean isChecked() { return false; }
    public void setChecked(boolean checked) {}
    public void setOnCheckedChangeListener(OnCheckedChangeListener listener) {}
    public interface OnCheckedChangeListener {
        void onCheckedChanged(CompoundButton buttonView, boolean isChecked);
    }
}
""",
        "android/widget/Switch.java": """package android.widget;
import android.content.Context;
public class Switch extends CompoundButton {
    public Switch(Context context) { super(context); }
}
""",
        "android/app/Activity.java": """package android.app;
import android.content.ContentResolver;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.res.Resources;
import android.os.Bundle;
import android.view.View;
public class Activity extends Context {
    public ContentResolver getContentResolver() { return null; }
    public Resources getResources() { return null; }
    public Resources.Theme getTheme() { return null; }
    public Context createDeviceProtectedStorageContext() { return null; }
    public SharedPreferences getSharedPreferences(String name, int mode) { return null; }
    protected void onCreate(Bundle savedInstanceState) {}
    protected void onResume() {}
    public void setContentView(View view) {}
    public void finish() {}
}
""",
        "android/app/AlertDialog.java": """package android.app;
import android.content.Context;
import android.content.DialogInterface;
public class AlertDialog {
    public static class Builder {
        public Builder(Context context) {}
        public Builder setTitle(CharSequence title) { return this; }
        public Builder setTitle(int titleId) { return this; }
        public Builder setSingleChoiceItems(CharSequence[] items, int checkedItem, DialogInterface.OnClickListener listener) { return this; }
        public Builder setNegativeButton(int textId, DialogInterface.OnClickListener listener) { return this; }
        public AlertDialog show() { return null; }
    }
}
""",
        "android/R.java": """package android;
public final class R {
    public static final class attr {
        public static final int selectableItemBackgroundBorderless = 0x0101045c;
    }
}
""",
    }
    for rel, code in stubs.items():
        path = os.path.join(stub_dir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(code)


def write_app_sources(src_dir):
    pkg_dir = os.path.join(src_dir, "com", "note3port", "buttons")
    os.makedirs(pkg_dir, exist_ok=True)

    with open(os.path.join(pkg_dir, "ButtonsActivity.java"), "w", encoding="utf-8") as f:
        f.write(r"""package com.note3port.buttons;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ContentResolver;
import android.content.Context;
import android.content.DialogInterface;
import android.content.SharedPreferences;
import android.graphics.Typeface;
import android.os.Bundle;
import android.provider.Settings;
import android.util.Log;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.CompoundButton;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Switch;
import android.widget.TextView;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.FileReader;
import java.io.IOException;
import java.nio.charset.StandardCharsets;

public class ButtonsActivity extends Activity {
    private static final String TAG = "Note3Buttons";
    private static final String CFG_DIR = "/data/misc/hlte_buttons";
    private static final String CFG_PATH = "/data/misc/hlte_buttons/keylight.cfg";
    private static final String PREFS_NAME = "note3_buttons";

    private static final String KEY_BUTTON_KEY_LIGHT = "button_key_light";
    private static final String KEY_DOUBLE_TAB_LAUNCH = "double_tab_launch";
    private static final String KEY_ANYKEY_MODE = "anykey_mode";
    private static final String KEY_INCALL_POWER = "incall_power_button_behavior";
    private static final String KEY_VOLUME_HUSH = "volume_hush_gesture";
    private static final String KEY_HAPTIC_FEEDBACK = "haptic_feedback_enabled";

    private static final int[] TIMEOUT_VALUES = new int[] { 1500, 3000, 6000, 10000, -1 };
    private static final String[] TIMEOUT_NUMS = new String[] { "1.5", "3", "6", "10", "" };

    private static final int[] QUICK_CAMERA_VALUES = new int[] { 0, 1, 3 };
    private static final int[] PREVENT_RINGING_VALUES = new int[] { 0, 1, 2 };

    private boolean mBacklightEnabled = true;
    private int mTimeoutMs = 1500;
    private boolean mTouchOnly = false;
    private boolean mSpenLight = true;
    private boolean mSuppressCallbacks = false;

    private Switch mSwBacklight;
    private View mRowTimeout;
    private TextView mTvTimeoutValue;
    private View mRowTouchOnly;
    private Switch mSwTouchOnly;
    private View mRowSpenLight;
    private Switch mSwSpenLight;

    private TextView mTvQuickCameraValue;
    private Switch mSwHomeAnswer;
    private Switch mSwPowerEndCall;
    private TextView mTvPreventRingingValue;
    private Switch mSwTouchFeedback;

    private float mDensity;
    private int mColorBg;
    private int mColorTextPrimary;
    private int mColorTextSecondary;
    private int mColorSubheader;
    private int mColorAccentText;
    private int mColorDivider;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        mDensity = getResources().getDisplayMetrics().density;
        mColorBg = getColor(R.color.oneui_bg);
        mColorTextPrimary = getColor(R.color.oneui_text_primary);
        mColorTextSecondary = getColor(R.color.oneui_text_secondary);
        mColorSubheader = getColor(R.color.oneui_subheader_text);
        mColorAccentText = getColor(R.color.oneui_accent_text);
        mColorDivider = getColor(R.color.oneui_divider);

        buildUi();
    }

    @Override
    protected void onResume() {
        super.onResume();
        refreshAllStates();
    }

    private int dp(int value) {
        return Math.round(value * mDensity);
    }

    private void buildUi() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(mColorBg);

        // Compact 56dp One UI toolbar (title fades in as the large One UI header scrolls away)
        LinearLayout toolbar = new LinearLayout(this);
        toolbar.setOrientation(LinearLayout.HORIZONTAL);
        toolbar.setGravity(Gravity.CENTER_VERTICAL);
        toolbar.setBackgroundColor(mColorBg);
        toolbar.setPaddingRelative(dp(8), 0, dp(16), 0);

        ImageView backBtn = new ImageView(this);
        backBtn.setImageResource(R.drawable.ic_oneui_back);
        backBtn.setScaleType(ImageView.ScaleType.CENTER_INSIDE);
        backBtn.setContentDescription(getString(R.string.button_pref_title));
        backBtn.setClickable(true);
        backBtn.setFocusable(true);
        TypedValue tvAttr = new TypedValue();
        if (getTheme().resolveAttribute(android.R.attr.selectableItemBackgroundBorderless, tvAttr, true)) {
            backBtn.setBackgroundResource(tvAttr.resourceId);
        }
        backBtn.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                finish();
            }
        });
        toolbar.addView(backBtn, new LinearLayout.LayoutParams(dp(48), dp(48)));

        final TextView toolbarTitle = new TextView(this);
        toolbarTitle.setText(R.string.button_pref_title);
        toolbarTitle.setTextColor(mColorTextPrimary);
        toolbarTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 20f);
        toolbarTitle.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        toolbarTitle.setSingleLine(true);
        toolbarTitle.setAlpha(0f);
        LinearLayout.LayoutParams ttLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        ttLp.setMarginStart(dp(8));
        toolbar.addView(toolbarTitle, ttLp);

        root.addView(toolbar, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(56)));

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setOverScrollMode(View.OVER_SCROLL_ALWAYS);
        scroll.setClipToPadding(false);

        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPaddingRelative(0, 0, 0, dp(28));

        // Authentic One UI 2.0 expanded header block
        LinearLayout heroHeader = new LinearLayout(this);
        heroHeader.setOrientation(LinearLayout.VERTICAL);
        heroHeader.setGravity(Gravity.CENTER);
        heroHeader.setPaddingRelative(dp(24), dp(12), dp(24), dp(20));

        final TextView expandedTitle = new TextView(this);
        expandedTitle.setText(R.string.button_pref_title);
        expandedTitle.setTextColor(mColorTextPrimary);
        expandedTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 32f);
        expandedTitle.setTypeface(Typeface.create("sans-serif-light", Typeface.NORMAL));
        expandedTitle.setGravity(Gravity.CENTER);
        heroHeader.addView(expandedTitle, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        content.addView(heroHeader, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(104)));

        final float collapseRange = dp(72);
        scroll.setOnScrollChangeListener(new View.OnScrollChangeListener() {
            @Override
            public void onScrollChange(View v, int scrollX, int scrollY, int oldScrollX, int oldScrollY) {
                float progress = Math.min(1f, Math.max(0f, scrollY / collapseRange));
                expandedTitle.setAlpha(1f - Math.min(1f, progress * 1.4f));
                float tbAlpha = Math.max(0f, (progress - 0.35f) / 0.65f);
                toolbarTitle.setAlpha(tbAlpha);
            }
        });

        // === Section 1: Capacitive Button Backlight ===
        addSectionHeader(content, getString(R.string.button_backlight_title), false);
        LinearLayout cardBacklight = createOneUiCard();

        mSwBacklight = addSwitchRow(cardBacklight,
                getString(R.string.button_backlight_enabled), null,
                new CompoundButton.OnCheckedChangeListener() {
                    @Override
                    public void onCheckedChanged(CompoundButton buttonView, boolean isChecked) {
                        if (mSuppressCallbacks) return;
                        mBacklightEnabled = isChecked;
                        saveKeylightConfig();
                        updateBacklightDependentUi();
                    }
                });
        addDivider(cardBacklight);

        mTvTimeoutValue = addPickerRow(cardBacklight,
                getString(R.string.backlight_timeout_title), null,
                new View.OnClickListener() {
                    @Override
                    public void onClick(View v) {
                        showTimeoutDialog();
                    }
                });
        mRowTimeout = (View) mTvTimeoutValue.getParent().getParent();
        addDivider(cardBacklight);

        mSwTouchOnly = addSwitchRow(cardBacklight,
                getString(R.string.button_backlight_only_when_pressed_title), null,
                new CompoundButton.OnCheckedChangeListener() {
                    @Override
                    public void onCheckedChanged(CompoundButton buttonView, boolean isChecked) {
                        if (mSuppressCallbacks) return;
                        mTouchOnly = isChecked;
                        saveKeylightConfig();
                    }
                });
        mRowTouchOnly = (View) mSwTouchOnly.getParent();
        addDivider(cardBacklight);

        mSwSpenLight = addSwitchRow(cardBacklight,
                getString(R.string.spen_backlight_title),
                getString(R.string.spen_backlight_summary),
                new CompoundButton.OnCheckedChangeListener() {
                    @Override
                    public void onCheckedChanged(CompoundButton buttonView, boolean isChecked) {
                        if (mSuppressCallbacks) return;
                        mSpenLight = isChecked;
                        saveKeylightConfig();
                    }
                });
        mRowSpenLight = (View) mSwSpenLight.getParent();
        content.addView(cardBacklight, cardLayoutParams());

        // === Section 2: Home button ===
        addSectionHeader(content, getString(R.string.hardware_keys_home_key_title), true);
        LinearLayout cardHome = createOneUiCard();

        mTvQuickCameraValue = addPickerRow(cardHome,
                getString(R.string.sec_quick_launch_camera), null,
                new View.OnClickListener() {
                    @Override
                    public void onClick(View v) {
                        showQuickCameraDialog();
                    }
                });
        addDivider(cardHome);

        mSwHomeAnswer = addSwitchRow(cardHome,
                getString(R.string.home_answer_call_title),
                getString(R.string.home_answer_call_summary),
                new CompoundButton.OnCheckedChangeListener() {
                    @Override
                    public void onCheckedChanged(CompoundButton buttonView, boolean isChecked) {
                        if (mSuppressCallbacks) return;
                        putSystemInt(KEY_ANYKEY_MODE, isChecked ? 1 : 0);
                    }
                });
        content.addView(cardHome, cardLayoutParams());

        // === Section 3: Power & Volume buttons ===
        addSectionHeader(content, getString(R.string.power_and_volume_title), true);
        LinearLayout cardPowerVol = createOneUiCard();

        mSwPowerEndCall = addSwitchRow(cardPowerVol,
                getString(R.string.power_end_call_title),
                getString(R.string.power_end_call_summary),
                new CompoundButton.OnCheckedChangeListener() {
                    @Override
                    public void onCheckedChanged(CompoundButton buttonView, boolean isChecked) {
                        if (mSuppressCallbacks) return;
                        putSecureInt(KEY_INCALL_POWER, isChecked ? 2 : 1);
                    }
                });
        addDivider(cardPowerVol);

        mTvPreventRingingValue = addPickerRow(cardPowerVol,
                getString(R.string.gesture_prevent_ringing_screen_title),
                getString(R.string.gesture_prevent_ringing_title),
                new View.OnClickListener() {
                    @Override
                    public void onClick(View v) {
                        showPreventRingingDialog();
                    }
                });
        content.addView(cardPowerVol, cardLayoutParams());

        // === Section 4: Haptic feedback ===
        addSectionHeader(content, getString(R.string.touchscreen_gestures_haptic_feedback_title), true);
        LinearLayout cardHaptics = createOneUiCard();

        mSwTouchFeedback = addSwitchRow(cardHaptics,
                getString(R.string.sec_vibrate_on_touch_title),
                getString(R.string.sec_vibrate_on_touch_summary),
                new CompoundButton.OnCheckedChangeListener() {
                    @Override
                    public void onCheckedChanged(CompoundButton buttonView, boolean isChecked) {
                        if (mSuppressCallbacks) return;
                        putSystemInt(KEY_HAPTIC_FEEDBACK, isChecked ? 1 : 0);
                    }
                });
        content.addView(cardHaptics, cardLayoutParams());

        scroll.addView(content, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        root.addView(scroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        setContentView(root);
    }

    private LinearLayout.LayoutParams cardLayoutParams() {
        return new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
    }

    private LinearLayout createOneUiCard() {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackgroundResource(R.drawable.oneui_card_bg);
        card.setClipToOutline(true);
        return card;
    }

    private void addSectionHeader(LinearLayout parent, String title, boolean topSpace) {
        TextView tv = new TextView(this);
        tv.setText(title);
        tv.setTextColor(mColorSubheader);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
        tv.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        tv.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        tv.setPaddingRelative(dp(24), dp(topSpace ? 20 : 4), dp(24), dp(8));
        parent.addView(tv, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
    }

    private void addDivider(LinearLayout card) {
        View div = new View(this);
        div.setBackgroundColor(mColorDivider);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, Math.max(1, Math.round(0.6f * mDensity)));
        lp.setMarginStart(dp(24));
        lp.setMarginEnd(dp(24));
        card.addView(div, lp);
    }

    private Switch addSwitchRow(LinearLayout card, String title, String summary,
                                CompoundButton.OnCheckedChangeListener listener) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setBackgroundResource(R.drawable.oneui_row_ripple);
        row.setPaddingRelative(dp(24), dp(15), dp(20), dp(15));
        row.setClickable(true);
        row.setFocusable(true);

        LinearLayout textBox = new LinearLayout(this);
        textBox.setOrientation(LinearLayout.VERTICAL);
        textBox.setPaddingRelative(0, 0, dp(16), 0);

        TextView tvTitle = new TextView(this);
        tvTitle.setText(title);
        tvTitle.setTextColor(mColorTextPrimary);
        tvTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17f);
        tvTitle.setTypeface(Typeface.create("sans-serif", Typeface.NORMAL));
        tvTitle.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        textBox.addView(tvTitle, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        if (summary != null && summary.length() > 0) {
            TextView tvSum = new TextView(this);
            tvSum.setText(summary);
            tvSum.setTextColor(mColorTextSecondary);
            tvSum.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f);
            tvSum.setLineSpacing(dp(2), 1f);
            tvSum.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
            LinearLayout.LayoutParams slp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            slp.setMargins(0, dp(2), 0, 0);
            textBox.addView(tvSum, slp);
        }

        row.addView(textBox, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        final Switch sw = new Switch(this);
        sw.setOnCheckedChangeListener(listener);
        row.addView(sw, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        row.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                if (sw.isEnabled()) {
                    sw.setChecked(!sw.isChecked());
                }
            }
        });

        card.addView(row, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        return sw;
    }

    private TextView addPickerRow(LinearLayout card, String title, String subtitle,
                                  View.OnClickListener onClick) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setBackgroundResource(R.drawable.oneui_row_ripple);
        row.setPaddingRelative(dp(24), dp(15), dp(24), dp(15));
        row.setClickable(true);
        row.setFocusable(true);
        row.setOnClickListener(onClick);

        LinearLayout textBox = new LinearLayout(this);
        textBox.setOrientation(LinearLayout.VERTICAL);

        TextView tvTitle = new TextView(this);
        tvTitle.setText(title);
        tvTitle.setTextColor(mColorTextPrimary);
        tvTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17f);
        tvTitle.setTypeface(Typeface.create("sans-serif", Typeface.NORMAL));
        tvTitle.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        textBox.addView(tvTitle, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        if (subtitle != null && subtitle.length() > 0) {
            TextView tvSub = new TextView(this);
            tvSub.setText(subtitle);
            tvSub.setTextColor(mColorTextSecondary);
            tvSub.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f);
            tvSub.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
            LinearLayout.LayoutParams subLp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            subLp.setMargins(0, dp(2), 0, 0);
            textBox.addView(tvSub, subLp);
        }

        TextView tvValue = new TextView(this);
        tvValue.setTextColor(mColorAccentText);
        tvValue.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
        tvValue.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        LinearLayout.LayoutParams vlp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        vlp.setMargins(0, dp(3), 0, 0);
        textBox.addView(tvValue, vlp);

        row.addView(textBox, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        card.addView(row, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        return tvValue;
    }

    private void refreshAllStates() {
        loadKeylightConfig();
        mSuppressCallbacks = true;
        try {
            mSwBacklight.setChecked(mBacklightEnabled);
            mSwTouchOnly.setChecked(mTouchOnly);
            mSwSpenLight.setChecked(mSpenLight);
            mTvTimeoutValue.setText(formatTimeoutLabel(mTimeoutMs));
            updateBacklightDependentUi();

            int dbl = getSystemInt(KEY_DOUBLE_TAB_LAUNCH, 1);
            mTvQuickCameraValue.setText(formatQuickCameraLabel(dbl));

            mSwHomeAnswer.setChecked(getSystemInt(KEY_ANYKEY_MODE, 0) == 1);
            mSwPowerEndCall.setChecked(getSecureInt(KEY_INCALL_POWER, 1) == 2);

            int hush = getSecureInt(KEY_VOLUME_HUSH, 0);
            mTvPreventRingingValue.setText(formatPreventRingingSummary(hush));

            mSwTouchFeedback.setChecked(getSystemInt(KEY_HAPTIC_FEEDBACK, 1) != 0);
        } finally {
            mSuppressCallbacks = false;
        }
    }

    private void updateBacklightDependentUi() {
        boolean on = mBacklightEnabled;
        float alpha = on ? 1f : 0.4f;
        mRowTimeout.setEnabled(on);
        mRowTimeout.setClickable(on);
        mRowTimeout.setAlpha(alpha);

        mRowTouchOnly.setEnabled(on);
        mRowTouchOnly.setClickable(on);
        mRowTouchOnly.setAlpha(alpha);
        mSwTouchOnly.setEnabled(on);

        mRowSpenLight.setEnabled(on);
        mRowSpenLight.setClickable(on);
        mRowSpenLight.setAlpha(alpha);
        mSwSpenLight.setEnabled(on);
    }

    private String formatTimeoutLabel(int timeoutMs) {
        if (timeoutMs < 0) {
            return getString(R.string.backlight_timeout_unlimited);
        }
        for (int i = 0; i < TIMEOUT_VALUES.length; i++) {
            if (TIMEOUT_VALUES[i] == timeoutMs && TIMEOUT_NUMS[i].length() > 0) {
                return getString(R.string.timeout_seconds_fmt, TIMEOUT_NUMS[i]);
            }
        }
        return getString(R.string.timeout_seconds_fmt, String.valueOf(timeoutMs / 1000));
    }

    private void showTimeoutDialog() {
        final CharSequence[] labels = new CharSequence[TIMEOUT_VALUES.length];
        int checked = 0;
        for (int i = 0; i < TIMEOUT_VALUES.length; i++) {
            labels[i] = formatTimeoutLabel(TIMEOUT_VALUES[i]);
            if (TIMEOUT_VALUES[i] == mTimeoutMs) {
                checked = i;
            }
        }
        new AlertDialog.Builder(this)
                .setTitle(R.string.backlight_timeout_title)
                .setSingleChoiceItems(labels, checked, new DialogInterface.OnClickListener() {
                    @Override
                    public void onClick(DialogInterface dialog, int which) {
                        if (which >= 0 && which < TIMEOUT_VALUES.length) {
                            mTimeoutMs = TIMEOUT_VALUES[which];
                            saveKeylightConfig();
                            mTvTimeoutValue.setText(formatTimeoutLabel(mTimeoutMs));
                        }
                        dialog.dismiss();
                    }
                })
                .setNegativeButton(R.string.dialog_cancel, null)
                .show();
    }

    private String formatQuickCameraLabel(int val) {
        if (val == 1) {
            return getString(R.string.quick_launch_home_label);
        }
        if (val == 3) {
            return getString(R.string.quick_launch_power_label);
        }
        return getString(R.string.prevent_ringing_option_none_summary);
    }

    private void showQuickCameraDialog() {
        final CharSequence[] labels = new CharSequence[] {
                getString(R.string.prevent_ringing_option_none_summary),
                getString(R.string.quick_launch_home_label),
                getString(R.string.quick_launch_power_label)
        };
        int cur = getSystemInt(KEY_DOUBLE_TAB_LAUNCH, 1);
        int checked = 0;
        for (int i = 0; i < QUICK_CAMERA_VALUES.length; i++) {
            if (QUICK_CAMERA_VALUES[i] == cur) {
                checked = i;
            }
        }
        new AlertDialog.Builder(this)
                .setTitle(R.string.sec_quick_launch_camera)
                .setSingleChoiceItems(labels, checked, new DialogInterface.OnClickListener() {
                    @Override
                    public void onClick(DialogInterface dialog, int which) {
                        if (which >= 0 && which < QUICK_CAMERA_VALUES.length) {
                            int v = QUICK_CAMERA_VALUES[which];
                            putSystemInt(KEY_DOUBLE_TAB_LAUNCH, v);
                            mTvQuickCameraValue.setText(formatQuickCameraLabel(v));
                        }
                        dialog.dismiss();
                    }
                })
                .setNegativeButton(R.string.dialog_cancel, null)
                .show();
    }

    private String formatPreventRingingSummary(int val) {
        if (val == 1) {
            return getString(R.string.prevent_ringing_option_vibrate_summary);
        }
        if (val == 2) {
            return getString(R.string.prevent_ringing_option_mute_summary);
        }
        return getString(R.string.prevent_ringing_option_none_summary);
    }

    private void showPreventRingingDialog() {
        final CharSequence[] labels = new CharSequence[] {
                getString(R.string.prevent_ringing_option_none),
                getString(R.string.prevent_ringing_option_vibrate),
                getString(R.string.prevent_ringing_option_mute)
        };
        int cur = getSecureInt(KEY_VOLUME_HUSH, 0);
        int checked = 0;
        for (int i = 0; i < PREVENT_RINGING_VALUES.length; i++) {
            if (PREVENT_RINGING_VALUES[i] == cur) {
                checked = i;
            }
        }
        new AlertDialog.Builder(this)
                .setTitle(R.string.gesture_prevent_ringing_screen_title)
                .setSingleChoiceItems(labels, checked, new DialogInterface.OnClickListener() {
                    @Override
                    public void onClick(DialogInterface dialog, int which) {
                        if (which >= 0 && which < PREVENT_RINGING_VALUES.length) {
                            int v = PREVENT_RINGING_VALUES[which];
                            putSecureInt(KEY_VOLUME_HUSH, v);
                            mTvPreventRingingValue.setText(formatPreventRingingSummary(v));
                        }
                        dialog.dismiss();
                    }
                })
                .setNegativeButton(R.string.dialog_cancel, null)
                .show();
    }

    private SharedPreferences getDePrefs() {
        Context de = createDeviceProtectedStorageContext();
        return de.getSharedPreferences(PREFS_NAME, MODE_PRIVATE);
    }

    private void loadKeylightConfig() {
        SharedPreferences prefs = getDePrefs();
        mBacklightEnabled = prefs.getBoolean("enabled", true);
        mTimeoutMs = prefs.getInt("timeout_ms", 1500);
        mTouchOnly = prefs.getBoolean("touch_only", false);
        mSpenLight = prefs.getBoolean("spen_light", true);

        File cfg = new File(CFG_PATH);
        if (!cfg.isFile()) {
            return;
        }
        BufferedReader br = null;
        try {
            br = new BufferedReader(new FileReader(cfg));
            String line;
            while ((line = br.readLine()) != null) {
                if (line.startsWith("enabled=")) {
                    mBacklightEnabled = Integer.parseInt(line.substring(8).trim()) != 0;
                } else if (line.startsWith("timeout_ms=")) {
                    int t = Integer.parseInt(line.substring(11).trim());
                    if (t != 0) {
                        mTimeoutMs = t;
                    }
                } else if (line.startsWith("touch_only=")) {
                    mTouchOnly = Integer.parseInt(line.substring(11).trim()) != 0;
                } else if (line.startsWith("spen_light=")) {
                    mSpenLight = Integer.parseInt(line.substring(11).trim()) != 0;
                }
            }
        } catch (Throwable t) {
            Log.w(TAG, "Failed reading " + CFG_PATH, t);
        } finally {
            if (br != null) {
                try {
                    br.close();
                } catch (IOException ignored) {
                }
            }
        }
    }

    private void saveKeylightConfig() {
        getDePrefs().edit()
                .putBoolean("enabled", mBacklightEnabled)
                .putInt("timeout_ms", mTimeoutMs)
                .putBoolean("touch_only", mTouchOnly)
                .putBoolean("spen_light", mSpenLight)
                .apply();

        putSystemInt(KEY_BUTTON_KEY_LIGHT, mBacklightEnabled ? mTimeoutMs : 0);

        String payload = "enabled=" + (mBacklightEnabled ? "1" : "0") + "\n"
                + "timeout_ms=" + mTimeoutMs + "\n"
                + "touch_only=" + (mTouchOnly ? "1" : "0") + "\n"
                + "spen_light=" + (mSpenLight ? "1" : "0") + "\n";

        try {
            File dir = new File(CFG_DIR);
            if (!dir.exists()) {
                dir.mkdirs();
            }
            File tmp = new File(CFG_DIR, "keylight.cfg.tmp");
            File target = new File(CFG_PATH);
            FileOutputStream fos = new FileOutputStream(tmp);
            try {
                fos.write(payload.getBytes(StandardCharsets.UTF_8));
                fos.flush();
            } finally {
                fos.close();
            }
            tmp.setReadable(true, false);
            if (!tmp.renameTo(target)) {
                FileOutputStream direct = new FileOutputStream(target);
                try {
                    direct.write(payload.getBytes(StandardCharsets.UTF_8));
                    direct.flush();
                } finally {
                    direct.close();
                }
                target.setReadable(true, false);
            }
        } catch (Throwable t) {
            Log.w(TAG, "Failed writing " + CFG_PATH, t);
        }
    }

    private int getSystemInt(String key, int defVal) {
        try {
            return Settings.System.getInt(getContentResolver(), key, defVal);
        } catch (Throwable t) {
            return defVal;
        }
    }

    private void putSystemInt(String key, int val) {
        try {
            ContentResolver cr = getContentResolver();
            Settings.System.putInt(cr, key, val);
        } catch (Throwable t) {
            Log.w(TAG, "Settings.System.putInt failed: " + key, t);
        }
    }

    private int getSecureInt(String key, int defVal) {
        try {
            return Settings.Secure.getInt(getContentResolver(), key, defVal);
        } catch (Throwable t) {
            return defVal;
        }
    }

    private void putSecureInt(String key, int val) {
        try {
            ContentResolver cr = getContentResolver();
            Settings.Secure.putInt(cr, key, val);
        } catch (Throwable t) {
            Log.w(TAG, "Settings.Secure.putInt failed: " + key, t);
        }
    }
}
""")

    with open(os.path.join(pkg_dir, "ButtonsSearchProvider.java"), "w", encoding="utf-8") as f:
        f.write(r"""package com.note3port.buttons;

import android.content.Context;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.provider.SearchIndexablesContract;
import android.provider.SearchIndexablesProvider;

public class ButtonsSearchProvider extends SearchIndexablesProvider {
    private static final String ACTION = "com.note3port.buttons.ACTION_BUTTONS_SETTINGS";
    private static final String PKG = "com.note3port.buttons";
    private static final String CLS = "com.note3port.buttons.ButtonsActivity";

    @Override
    public boolean onCreate() {
        return true;
    }

    @Override
    public Cursor queryXmlResources(String[] projection) {
        return null;
    }

    @Override
    public Cursor queryNonIndexableKeys(String[] projection) {
        return null;
    }

    @Override
    public Cursor queryRawData(String[] projection) {
        String[] cols = SearchIndexablesContract.INDEXABLES_RAW_COLUMNS;
        MatrixCursor cursor = new MatrixCursor(cols);
        Context ctx = getContext();
        if (ctx == null) {
            return cursor;
        }
        try {
            String screen = ctx.getString(R.string.button_pref_title);
            addRow(cursor, cols.length, "note3_buttons_root",
                    screen, ctx.getString(R.string.button_pref_summary),
                    screen, "buttons capacitive backlight key light home power volume s pen");
            addRow(cursor, cols.length, "note3_buttons_backlight",
                    ctx.getString(R.string.button_backlight_title),
                    ctx.getString(R.string.button_backlight_enabled),
                    screen, "backlight capacitive keys illumination led touchkey");
            addRow(cursor, cols.length, "note3_buttons_timeout",
                    ctx.getString(R.string.backlight_timeout_title), null,
                    screen, "timeout duration backlight capacitive key light");
            addRow(cursor, cols.length, "note3_buttons_spen",
                    ctx.getString(R.string.spen_backlight_title),
                    ctx.getString(R.string.spen_backlight_summary),
                    screen, "s pen stylus capacitive buttons backlight");
            addRow(cursor, cols.length, "note3_buttons_quick_cam",
                    ctx.getString(R.string.sec_quick_launch_camera), null,
                    screen, "camera double press home power quick launch");
            addRow(cursor, cols.length, "note3_buttons_home_answer",
                    ctx.getString(R.string.home_answer_call_title),
                    ctx.getString(R.string.home_answer_call_summary),
                    screen, "answer call home button");
            addRow(cursor, cols.length, "note3_buttons_power_end",
                    ctx.getString(R.string.power_end_call_title),
                    ctx.getString(R.string.power_end_call_summary),
                    screen, "end call power button hang up");
            addRow(cursor, cols.length, "note3_buttons_prevent_ringing",
                    ctx.getString(R.string.gesture_prevent_ringing_screen_title),
                    ctx.getString(R.string.gesture_prevent_ringing_title),
                    screen, "prevent ringing mute vibrate volume power");
        } catch (Throwable ignored) {
        }
        return cursor;
    }

    private static void addRow(MatrixCursor cursor, int colCount, String key,
                               String title, String summary, String screenTitle, String keywords) {
        Object[] row = new Object[colCount];
        row[SearchIndexablesContract.COLUMN_INDEX_RAW_RANK] = 1;
        row[SearchIndexablesContract.COLUMN_INDEX_RAW_TITLE] = title;
        row[SearchIndexablesContract.COLUMN_INDEX_RAW_SUMMARY_ON] = summary;
        row[SearchIndexablesContract.COLUMN_INDEX_RAW_KEYWORDS] = keywords;
        row[SearchIndexablesContract.COLUMN_INDEX_RAW_SCREEN_TITLE] = screenTitle;
        row[SearchIndexablesContract.COLUMN_INDEX_RAW_ICON_RESID] = 0;
        row[SearchIndexablesContract.COLUMN_INDEX_RAW_INTENT_ACTION] = ACTION;
        row[SearchIndexablesContract.COLUMN_INDEX_RAW_INTENT_TARGET_PACKAGE] = PKG;
        row[SearchIndexablesContract.COLUMN_INDEX_RAW_INTENT_TARGET_CLASS] = CLS;
        row[SearchIndexablesContract.COLUMN_INDEX_RAW_KEY] = key;
        row[SearchIndexablesContract.COLUMN_INDEX_RAW_USER_ID] = -1;
        cursor.addRow(row);
    }
}
""")


def zipalign_apk(in_apk, out_apk):
    """4-byte align uncompressed entries (especially resources.arsc) per Android 10 requirement."""
    with zipfile.ZipFile(in_apk, "r") as zin, zipfile.ZipFile(out_apk, "w") as zout:
        offset = 0
        for info in zin.infolist():
            data = zin.read(info.filename)
            compress = zipfile.ZIP_STORED if info.filename == "resources.arsc" else zipfile.ZIP_DEFLATED
            zi = zipfile.ZipInfo(info.filename)
            zi.compress_type = compress
            zi.date_time = (2020, 1, 1, 0, 0, 0)
            zi.external_attr = 0o644 << 16
            if compress == zipfile.ZIP_STORED:
                # Local file header = 30 + len(filename) + len(extra)
                fname_len = len(info.filename.encode("utf-8"))
                rem = (offset + 30 + fname_len) % 4
                pad = (4 - rem) % 4
                if pad:
                    zi.extra = b"\x00" * pad
                zout.writestr(zi, data, compress_type=zipfile.ZIP_STORED)
                offset += 30 + fname_len + len(zi.extra) + len(data)
            else:
                zout.writestr(zi, data, compress_type=zipfile.ZIP_DEFLATED)
                # Track exact end offset via underlying file tell
                offset = zout.fp.tell()


def verify_dex_against_framework(apk_path, framework_jar):
    """Verify every android.* method & class referenced in apk classes.dex exists in Android 10 framework.jar."""
    def read_uleb128(data, pos):
        res = 0; shift = 0
        while True:
            b = data[pos]; pos += 1
            res |= (b & 0x7f) << shift
            if not (b & 0x80): break
            shift += 7
        return res, pos

    def parse_dex_syms(d):
        str_cnt, str_off = struct.unpack_from("<II", d, 56)
        type_cnt, type_off = struct.unpack_from("<II", d, 64)
        proto_cnt, proto_off = struct.unpack_from("<II", d, 72)
        field_cnt, field_off = struct.unpack_from("<II", d, 80)
        meth_cnt, meth_off = struct.unpack_from("<II", d, 88)
        cls_cnt, cls_off = struct.unpack_from("<II", d, 96)
        sc = {}
        def gs(idx):
            if idx in sc: return sc[idx]
            off = struct.unpack_from("<I", d, str_off + idx * 4)[0]
            _, p = read_uleb128(d, off)
            s = d[p : d.index(b"\x00", p)].decode("utf-8", "replace")
            sc[idx] = s
            return s
        def ts(idx):
            return None if idx == 0xFFFFFFFF else gs(struct.unpack_from("<I", d, type_off + idx * 4)[0])
        def ps(idx):
            _, ret_idx, params_off = struct.unpack_from("<III", d, proto_off + idx * 12)
            params = []
            if params_off:
                cnt = struct.unpack_from("<I", d, params_off)[0]
                for k in range(cnt):
                    params.append(ts(struct.unpack_from("<H", d, params_off + 4 + k * 2)[0]))
            return "(" + "".join(params) + ")" + ts(ret_idx)
        classes = {}
        for i in range(cls_cnt):
            c_idx, _, sup_idx, if_off, _, _, cdata_off, _ = struct.unpack_from("<IIIIIIII", d, cls_off + i * 32)
            cn = ts(c_idx)
            ifaces = []
            if if_off:
                icnt = struct.unpack_from("<I", d, if_off)[0]
                for k in range(icnt):
                    ifaces.append(ts(struct.unpack_from("<H", d, if_off + 4 + k * 2)[0]))
            classes[cn] = (ts(sup_idx), ifaces, cdata_off)
        meths = []
        for i in range(meth_cnt):
            c_idx, p_idx, n_idx = struct.unpack_from("<HHI", d, meth_off + i * 8)
            meths.append((ts(c_idx), gs(n_idx), ps(p_idx)))
        flds = []
        for i in range(field_cnt):
            c_idx, t_idx, n_idx = struct.unpack_from("<HHI", d, field_off + i * 8)
            flds.append((ts(c_idx), gs(n_idx), ts(t_idx)))
        return classes, meths, flds, d

    # Index all defined classes, methods & fields across framework.jar
    fw_classes = {}
    fw_defined_meths = {}
    fw_defined_flds = {}
    with zipfile.ZipFile(framework_jar) as zf:
        for dn in [n for n in zf.namelist() if n.endswith(".dex")]:
            d = zf.read(dn)
            classes, meths, flds, _ = parse_dex_syms(d)
            for cn, (sup, ifaces, cdata_off) in classes.items():
                fw_classes[cn] = (sup, ifaces)
                if cdata_off == 0:
                    continue
                p = cdata_off
                sf, p = read_uleb128(d, p)
                if_, p = read_uleb128(d, p)
                dm, p = read_uleb128(d, p)
                vm, p = read_uleb128(d, p)
                for cnt in (sf, if_):
                    fid = 0
                    for _ in range(cnt):
                        diff, p = read_uleb128(d, p); _, p = read_uleb128(d, p)
                        fid += diff
                        fc, fn, ft = flds[fid]
                        fw_defined_flds.setdefault(fc, set()).add((fn, ft))
                for cnt in (dm, vm):
                    mid = 0
                    for _ in range(cnt):
                        diff, p = read_uleb128(d, p); _, p = read_uleb128(d, p); _, p = read_uleb128(d, p)
                        mid += diff
                        mc, mn, mp = meths[mid]
                        fw_defined_meths.setdefault(mc, set()).add((mn, mp))

    def has_method_in_hierarchy(cls, name, proto):
        visited = set()
        stack = [cls]
        while stack:
            c = stack.pop()
            if not c or c in visited: continue
            visited.add(c)
            if (name, proto) in fw_defined_meths.get(c, ()):
                return True
            sup, ifaces = fw_classes.get(c, (None, ()))
            if sup: stack.append(sup)
            for itf in ifaces: stack.append(itf)
        return False

    def has_field_in_hierarchy(cls, name, ftype):
        visited = set()
        stack = [cls]
        while stack:
            c = stack.pop()
            if not c or c in visited: continue
            visited.add(c)
            if (name, ftype) in fw_defined_flds.get(c, ()):
                return True
            sup, ifaces = fw_classes.get(c, (None, ()))
            if sup: stack.append(sup)
            for itf in ifaces: stack.append(itf)
        return False

    with zipfile.ZipFile(apk_path) as za:
        _, app_meths, app_flds, _ = parse_dex_syms(za.read("classes.dex"))

    missing = []
    for c, n, p in app_meths:
        if c.startswith("Landroid/"):
            if not has_method_in_hierarchy(c, n, p):
                missing.append(f"METHOD {c}->{n}{p}")
    for c, n, t in app_flds:
        if c.startswith("Landroid/"):
            if not has_field_in_hierarchy(c, n, t):
                missing.append(f"FIELD {c}->{n}:{t}")

    if missing:
        raise RuntimeError("Missing Android framework references in classes.dex:\n  " + "\n  ".join(missing))
    print(f"Verified ALL {len([m for m in app_meths if m[0].startswith('Landroid/')])} Android method refs & "
          f"{len([f for f in app_flds if f[0].startswith('Landroid/')])} field refs against real Android 10 framework.jar: 100% MATCH!", flush=True)


def main():
    print("1. Extracting multi-language strings from LineageParts.apk and SecSettings.apk...", flush=True)
    lp_tr = extract_strings_from_apk(LINEAGE_PARTS_APK, LP_STRINGS)
    sec_tr = extract_strings_from_apk(SEC_SETTINGS_APK, SEC_STRINGS)
    merged = {}
    for src in (lp_tr, sec_tr):
        for loc, kv in src.items():
            merged.setdefault(loc, {}).update(kv)

    tmp_dir = tempfile.mkdtemp(prefix="note3_buttons_build_", dir=SCRATCH)
    try:
        res_dir = os.path.join(tmp_dir, "res")
        stub_dir = os.path.join(tmp_dir, "stubs")
        src_dir = os.path.join(tmp_dir, "src")
        gen_dir = os.path.join(tmp_dir, "gen")
        cls_dir = os.path.join(tmp_dir, "classes")
        dex_dir = os.path.join(tmp_dir, "dex")
        compiled_res = os.path.join(tmp_dir, "compiled_res.zip")
        manifest_path = os.path.join(tmp_dir, "AndroidManifest.xml")
        res_apk = os.path.join(tmp_dir, "res.apk")
        unsigned_apk = os.path.join(tmp_dir, "unsigned.apk")
        aligned_apk = os.path.join(tmp_dir, "aligned.apk")

        os.makedirs(gen_dir)
        os.makedirs(cls_dir)
        os.makedirs(dex_dir)

        write_resources(res_dir, merged)
        write_manifest(manifest_path)
        write_android_stubs(stub_dir)
        write_app_sources(src_dir)

        print("2. Compiling resources with aapt2...", flush=True)
        subprocess.run(["aapt2", "compile", "--dir", res_dir, "-o", compiled_res], check=True)
        subprocess.run([
            "aapt2", "link",
            "-I", FWRES_APK,
            "--manifest", manifest_path,
            "--java", gen_dir,
            "--min-sdk-version", "29",
            "--target-sdk-version", "29",
            "-o", res_apk,
            compiled_res,
        ], check=True)

        print("3. Compiling Java sources (Java 8 bytecode) with javac...", flush=True)
        java_files = []
        for root_d in (stub_dir, gen_dir, src_dir):
            for dp, _, fns in os.walk(root_d):
                for fn in fns:
                    if fn.endswith(".java"):
                        java_files.append(os.path.join(dp, fn))
        subprocess.run([
            JAVAC, "-source", "8", "-target", "8", "-encoding", "UTF-8",
            "-d", cls_dir,
        ] + java_files, check=True)

        # Feed ONLY our app classes (com/note3port/buttons/*.class) to d8!
        app_classes = []
        app_cls_root = os.path.join(cls_dir, "com", "note3port", "buttons")
        for dp, _, fns in os.walk(app_cls_root):
            for fn in fns:
                if fn.endswith(".class"):
                    app_classes.append(os.path.join(dp, fn))
        print(f"4. Converting {len(app_classes)} classes to classes.dex with d8...", flush=True)
        subprocess.run([
            JAVA, "-cp", D8_JAR, "com.android.tools.r8.D8",
            "--release", "--min-api", "29",
            "--output", dex_dir,
        ] + app_classes, check=True)

        # Package res_apk + classes.dex -> unsigned_apk -> 4-byte align -> sign
        print("5. Packaging, 4-byte aligning, and v1+v2+v3 signing Note3Buttons.apk...", flush=True)
        shutil.copy2(res_apk, unsigned_apk)
        with zipfile.ZipFile(unsigned_apk, "a") as z:
            z.write(os.path.join(dex_dir, "classes.dex"), "classes.dex", compress_type=zipfile.ZIP_DEFLATED)
        zipalign_apk(unsigned_apk, aligned_apk)

        subprocess.run([
            JAVA, "-jar", APKSIGNER_JAR, "sign",
            "--min-sdk-version", "24",
            "--key", KEY_PK8, "--cert", KEY_PEM,
            "--v1-signing-enabled", "true",
            "--v2-signing-enabled", "true",
            "--v3-signing-enabled", "true",
            "--out", OUT_APK, aligned_apk,
        ], check=True)

        subprocess.run([JAVA, "-jar", APKSIGNER_JAR, "verify", "-v", OUT_APK], check=True)

        print("6. Verifying classes.dex against real Android 10 framework.jar...", flush=True)
        verify_dex_against_framework(OUT_APK, FRAMEWORK_JAR)

        sz = os.path.getsize(OUT_APK)
        print(f"\nSUCCESS: Built {OUT_APK} ({sz:,} bytes)!", flush=True)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
