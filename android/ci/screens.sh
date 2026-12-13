#!/usr/bin/env bash
# Signs in to the test build (against mock_api.py), opens every main screen in English (light)
# and Persian (dark), saves screenshots to shots/ and fails if the app crashed.
set -u
APP=com.forkwiseai.app
mkdir -p shots
adb install -r forkwise-test.apk
adb logcat -c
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
