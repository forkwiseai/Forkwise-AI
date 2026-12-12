#!/usr/bin/env bash
# Installs the APK on an emulator, opens the first screens in a few languages and themes,
# saves screenshots to shots/ and fails if the app crashed.
set -u
APP=com.forkwiseai.app
mkdir -p shots
adb install -r forkwise-android.apk
adb logcat -c

tap_text() {
  rm -f ui.xml
  for try in 1 2 3 4 5; do
    adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1
    adb pull /sdcard/ui.xml ui.xml >/dev/null 2>&1 && break
    sleep 2
  done
  python3 - "$1" <<'PY'
import re, subprocess, sys
xml = open("ui.xml", encoding="utf-8").read()
for node in re.findall(r"<node [^>]*>", xml):
    text = re.search(r' text="([^"]*)"', node)
    desc = re.search(r' content-desc="([^"]*)"', node)
    if (text and text.group(1) == sys.argv[1]) or (desc and desc.group(1) == sys.argv[1]):
        a, b, c, d = map(int, re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', node).groups())
        subprocess.run(["adb", "shell", "input", "tap", str((a + c) // 2), str((b + d) // 2)])
        sys.exit(0)
print("not found:", sys.argv[1])
PY
  sleep 2
}

shot() { sleep 2; adb exec-out screencap -p > "shots/$1.png"; echo "shot $1"; }

start() {
  adb shell am force-stop $APP
  adb shell am start -W -n $APP/.MainActivity >/dev/null
  sleep 5
}

for theme in no yes; do
  adb shell cmd uimode night $theme
  for lang in en fa; do
    adb shell cmd locale set-app-locales $APP --locales $lang
    start
    name="$lang-$( [ $theme = yes ] && echo dark || echo light )"
    shot "$name-1-welcome"
    if [ $lang = en ]; then tap_text "Continue with email"; else tap_text "ادامه با ایمیل"; fi
    shot "$name-2-signup"
    if [ $lang = en ]; then tap_text "Already have an account? Sign in"; else tap_text "حساب دارید؟ وارد شوید"; fi
    shot "$name-3-signin"
    adb shell input keyevent KEYCODE_BACK; sleep 1
    adb shell input keyevent KEYCODE_BACK; sleep 1
    if [ $lang = en ]; then tap_text "Language"; else tap_text "زبان"; fi
    shot "$name-4-language"
  done
done

# A tablet-sized window: the layout must stay centred and readable.
adb shell wm size 1600x2560; adb shell wm density 320
adb shell cmd uimode night no
adb shell cmd locale set-app-locales $APP --locales en
start
shot "tablet-welcome"
adb shell wm size reset; adb shell wm density reset

# Signed in: the test build talks to the mock server, and every main screen is opened.
adb uninstall $APP >/dev/null
adb install -r forkwise-test.apk
python3 android/ci/mock_api.py &
sleep 2
python3 android/ci/walk.py en light
python3 android/ci/walk.py fa dark

adb logcat -d > shots/logcat.txt
if grep -qE "FATAL EXCEPTION" shots/logcat.txt; then
  grep -A40 "FATAL EXCEPTION" shots/logcat.txt | head -80
  echo "The app crashed."
  exit 1
fi
echo "No crash."
