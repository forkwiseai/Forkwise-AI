"""Regression tests for the Persian shop run that looked like raw HTML: index.css lost @import "tailwindcss",
the model could not see screenshots, two of three context summaries were broken, and the answers drifted into
English, German and stray Korean."""
from app.agent import runs, scaffolds, sitecheck, weblint

TW4 = '{"devDependencies": {"tailwindcss": "^4.0.0", "@tailwindcss/vite": "^4.0.0"}}'


def test_css_entry_without_tailwind_import_is_flagged():
    found = weblint.css_problems("src/index.css", '@import url("https://fonts.example/x");\n@theme { --color-ink: #111; }\n', TW4)
    assert found and "@import \"tailwindcss\"" in found[0]


def test_tailwind3_directives_in_tailwind4_project_are_flagged():
    found = weblint.css_problems("src/index.css", "@tailwind base;\n@tailwind components;\n@tailwind utilities;\n", TW4)
    assert found and "Tailwind 3 syntax" in found[0]


def test_correct_entry_is_clean():
    assert weblint.css_problems("src/index.css", '@import url("https://fonts.example/x");\n@import "tailwindcss";\n@theme {}\n', TW4) == []
    assert weblint.css_problems("src/components/card.css", ".card{}", TW4) == []


def test_project_with_utility_classes_but_no_loaded_tailwind():
    files = [("web/package.json", TW4), ("web/src/App.jsx", '<main className="grid gap-6 p-4"/>'), ("web/src/theme.css", "body{}")]
    assert any("no stylesheet loads Tailwind" in item for item in weblint.tailwind_problems(files))


def test_scaffold_speaks_the_users_language():
    assert scaffolds.detect_language("یه سایت فروشگاهی کاملا حرفه ای برام بساز") == "fa"
    assert scaffolds.detect_language("build me a shop") == "en"
    files, _, _ = scaffolds.files_for("react", "فروشگاه", "shop", "fa")
    assert '<html lang="fa" dir="rtl">' in files["index.html"]
    assert '@import "tailwindcss";' in files["src/index.css"]
    assert "fa-IR-u-ca-persian" in files["src/lib/locale.js"]
    english, _, _ = scaffolds.files_for("react", "Shop", "shop")
    assert '<html lang="en">' in english["index.html"]


def page(**extra):
    data = {"covered": [], "checked": 10, "colors": [], "images": [], "media": 3, "words": 500, "wide": 1280, "width": 1280,
            "height": 800, "gap": None, "links": [], "utility": {"tried": 0, "worked": 0, "sample": []}, "empties": 0,
            "blankSrc": 0, "rtlChars": 0, "latinChars": 300, "dir": "ltr", "lang": "en"}
    data.update(extra)
    return data


def test_sitecheck_reports_unstyled_page_and_empty_boxes():
    found = sitecheck.judge(1280, page(utility={"tried": 20, "worked": 2, "sample": ["grid", "flex"]}, empties=2))
    assert any("unstyled" in item for item in found)
    assert any("empty boxes" in item for item in found)
    assert sitecheck.judge(1280, page(utility={"tried": 20, "worked": 19, "sample": []})) == []


def test_sitecheck_reports_persian_page_without_rtl():
    found = sitecheck.judge(1280, page(rtlChars=400, latinChars=20, dir="ltr"))
    assert any("right-to-left" in item for item in found)
    assert sitecheck.judge(1280, page(rtlChars=400, latinChars=20, dir="rtl")) == []


def test_broken_summaries_are_rejected():
    assert not runs.summary_ok('[called write_file {"path": "/workspace/shop/web/src/pages/Shop.jsx", "content": "import x"}]' + "x" * 600)
    assert not runs.summary_ok("I need to verify my contrast fixes actually took effect.")
    good = "## Goal\nShop.\n## Done so far\nAPI.\n## Files and state\n- web/src/App.jsx\n## Still to do\nLogin page.\n" + "detail " * 80
    assert runs.summary_ok(good)


def test_language_drift_is_caught():
    request = "یه سایت فروشگاهی کاملا حرفه ای برام بساز"
    german = "fix contrast vergleich abgeschlossen. Zusammenfassung: 8 Seiten hatten Text mit Kontrast 1.0:1, das wurde nicht gelesen und ist jetzt behoben in allen Dateien."
    assert runs.language_problem(request, german)
    korean = "فایل README اضافه شد با 설명 کامل پروژه، روش نصب، اجرای بک‌اند و فرانت‌اند، تست‌ها و مسیرهای سایت که همه درست کار می‌کنند و بررسی شدند."
    assert runs.language_problem(request, korean)
    persian = "فروشگاه آماده است. صفحه‌های ورود، ثبت‌نام، سبد خرید و پرداخت ساخته شدند و با مرورگر بررسی شدند. فایل `web/src/App.jsx` مسیرها را دارد و همه چیز تست شده است."
    assert runs.language_problem(request, persian) == ""
