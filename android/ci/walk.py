"""Signs in to the test build (against mock_api.py) and screenshots every main screen.

Labels are read from the app's own string files, so the same walk runs in every language.
Usage: python3 walk.py <language> <light|dark>
"""
import re
import subprocess
import sys
import time

APP = "com.forkwiseai.app"
RES = "android/app/src/main/res"
LANG, THEME = sys.argv[1], sys.argv[2]


def strings(folder):
    text = open(RES + "/" + folder + "/strings.xml", encoding="utf-8").read()
    found = {}
    for name, value in re.findall(r'<string name="([a-z_0-9]+)"[^>]*>(.*?)</string>', text):
        found[name] = value.replace("\\'", "'").replace("&amp;", "&").replace("\\n", "\n")
    return found


S = strings("values")
if LANG != "en":
    S.update(strings("values-" + LANG))


def adb(*args):
    return subprocess.run(["adb", *args], capture_output=True, text=True).stdout


def nodes():
    import os
    xml = ""
    for _ in range(5):
        if os.path.exists("ui.xml"):
            os.remove("ui.xml")
        adb("shell", "uiautomator", "dump", "/sdcard/ui.xml")
        adb("pull", "/sdcard/ui.xml", "ui.xml")
        if os.path.exists("ui.xml"):
            xml = open("ui.xml", encoding="utf-8").read()
            break
        time.sleep(2)
    result = []
    for node in re.findall(r"<node [^>]*>", xml):
        found_text = re.search(r' text="([^"]*)"', node)
        found_desc = re.search(r' content-desc="([^"]*)"', node)
        found_bounds = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', node)
        if not found_bounds:
            continue
        text = found_text.group(1) if found_text else ""
        desc = found_desc.group(1) if found_desc else ""
        bounds = tuple(map(int, found_bounds.groups()))
        result.append((text.replace("&amp;", "&").replace("&#10;", "\n"), desc.replace("&amp;", "&"), bounds))
    return result


def tap(label, exact=True):
    label = label.strip()
    for text, desc, (a, b, c, d) in nodes():
        if (text == label or desc == label) if exact else (label in text or label in desc):
            adb("shell", "input", "tap", str((a + c) // 2), str((b + d) // 2))
            time.sleep(1.6)
            return True
    print("  not found:", label)
    return False


def tap_key(key, exact=True):
    return tap(S[key], exact)


def shot(name):
    time.sleep(1.4)
    path = "shots/live-%s-%s-%s.png" % (LANG, THEME, name)
    with open(path, "wb") as out:
        out.write(subprocess.run(["adb", "exec-out", "screencap", "-p"], capture_output=True).stdout)
    print("  shot", name)


def back():
    adb("shell", "input", "keyevent", "KEYCODE_BACK")
    time.sleep(1.2)


SIZE = re.search(r"(\d+)x(\d+)", adb("shell", "wm", "size"))
WIDTH, HEIGHT = (int(SIZE.group(1)), int(SIZE.group(2))) if SIZE else (1080, 2400)


def swipe_up():
    x = str(WIDTH // 2)
    adb("shell", "input", "swipe", x, str(int(HEIGHT * 0.75)), x, str(int(HEIGHT * 0.3)), "600")
    time.sleep(1.2)


def swipe_down():
    x = str(WIDTH // 2)
    adb("shell", "input", "swipe", x, str(int(HEIGHT * 0.3)), x, str(int(HEIGHT * 0.75)), "600")
    time.sleep(1.2)


def home():
    """Back to the main screen from anywhere, through the app's own link."""
    adb("shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", "forkwise://new", APP)
    time.sleep(2.5)


def menu():
    if not tap_key("open_menu"):
        home()
        tap_key("open_menu")


adb("shell", "pm", "clear", APP)
adb("shell", "pm", "grant", APP, "android.permission.RECORD_AUDIO")
adb("shell", "cmd", "uimode", "night", "yes" if THEME == "dark" else "no")
adb("shell", "cmd", "locale", "set-app-locales", APP, "--locales", LANG)
adb("shell", "am", "start", "-W", "-n", APP + "/.MainActivity")
time.sleep(5)

print(LANG, THEME)
shot("01-welcome")
tap_key("have_account")
tap_key("email")
adb("shell", "input", "text", "sara@example.com")
tap_key("password")
adb("shell", "input", "text", "secret123")
shot("02-signin-filled")
adb("shell", "input", "keyevent", "KEYCODE_ENTER")
time.sleep(5)
shot("03-home")

menu()
shot("04-drawer")
tap("Landing page for the bakery")
time.sleep(2)
shot("05-chat-answer")
swipe_down()
swipe_down()
shot("06-chat-steps")
tap(S["steps"].replace("%1$d", "4")) or tap(S["steps"].replace("%1$d", "۴"))
shot("07-chat-steps-open")
tap("Forkwise Pro")
shot("08-model-sheet")
back()
tap_key("attach")
shot("09-attach-sheet")
tap_key("menu_skills")
time.sleep(2)
shot("09b-skill-picker")
back()
tap_key("more")
shot("10-chat-menu")
back()

menu()
tap("تحقیق بازار عطر در دبی")
time.sleep(3)
shot("11-live-run")

menu()
tap("Sara Karimi")
shot("12-settings")
swipe_up()
shot("13-settings-more")
swipe_up()
shot("14-settings-end")
swipe_down()
swipe_down()
swipe_down()
tap_key("security")
shot("15-security")
back()
tap_key("plan_and_usage")
shot("16-usage")
back()
tap_key("profile")
shot("17-profile")
back()
swipe_up()
tap_key("appearance")
shot("18-appearance")
back()
swipe_up()
tap_key("about")
shot("19-about")
home()
menu()
tap_key("menu_projects")
shot("20-projects")
back()
menu()
tap_key("menu_automations")
shot("21-automations")
back()
menu()
tap_key("menu_skills")
shot("22-skills")
back()
menu()
tap_key("menu_plugins")
shot("23-plugins")
back()

home()
tap_key("talk")
time.sleep(3)
shot("24-voice")
back()
