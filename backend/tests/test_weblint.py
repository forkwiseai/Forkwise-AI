"""Each check reproduces a mistake from a real failed run (an online shop built by a weak model)."""
from pathlib import Path

from app.agent import weblint, tools


def make(root, files):
    for rel, text in files.items():
        path = Path(root) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


SHOP = {
    "web/package.json": "{}",
    "web/src/main.jsx": "import { BrowserRouter } from 'react-router-dom'\nroot.render(<BrowserRouter><App /></BrowserRouter>)\n",
    "web/src/App.jsx": "import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';\nexport default () => <Router><Routes><Route path=\"/\" element={<Home />} /><Route path=\"/cart\" element={<Cart />} /></Routes></Router>\n",
    "web/src/pages/Home.jsx": "const API_BASE = 'http://localhost:8000';\nfetch('http://localhost:8000/api/products')\n",
    "web/src/pages/Cart.jsx": "import React, { motion } from 'framer-motion';\nconst r = fetch('${apiBase}/api/ai/chat', {})\n",
    "web/vite.config.js": "proxy: { '/api': { target: 'http://127.0.0.1:8000' } }",
    "api/requirements.txt": "fastapi\nuvicorn[standard]\n",
    "api/app/main.py": "from fastapi import FastAPI\nfrom jose import jwt\nfrom passlib.context import CryptContext\n",
    "api/app/schemas/user.py": "from pydantic import BaseModel, EmailStr\n",
    "api/app/routes/auth.py": "from fastapi.security import OAuth2PasswordRequestForm\n",
}


def test_finds_every_mistake_of_the_failed_shop(tmp_path):
    make(tmp_path, SHOP)
    (tmp_path / "web/src/hooks").mkdir(parents=True)
    (tmp_path / "web/src/services").mkdir(parents=True)
    text = "\n".join(weblint.project_problems(tmp_path, "یه سایت فروشگاهی کامل بساز"))
    assert "More than one router" in text and "web/src/App.jsx" in text and "web/src/main.jsx" in text
    assert "http://localhost:8000" in text and "vite.config" not in text.split("calls")[0]
    assert "framer-motion does not have" in text
    assert "inside quotes" in text
    for package in ("python-jose", "passlib", "email-validator", "python-multipart"):
        assert package in text
    assert "Empty folders" in text and "web/src/hooks" in text
    assert "sign in" in text and "privacy policy" in text and "checkout" in text


def test_clean_project_has_no_problems(tmp_path):
    make(tmp_path, {
        "web/package.json": "{}",
        "web/src/main.jsx": "import { BrowserRouter } from 'react-router-dom'\n<BrowserRouter><App /></BrowserRouter>",
        "web/src/App.jsx": "import { Routes, Route } from 'react-router-dom'\n<Routes><Route path=\"/\" /></Routes>",
        "web/src/pages/Home.jsx": "import { motion } from 'framer-motion'\nimport React, { useState } from 'react'\nfetch(`/api/products?page=${page}`)\n",
        "api/requirements.txt": "fastapi\npython-jose[cryptography]\npasslib[bcrypt]\nemail-validator\npython-multipart\n",
        "api/app/main.py": "from jose import jwt\nfrom passlib.context import CryptContext\nfrom app.db import connect\n",
        "api/app/db.py": "import sqlite3\n",
    })
    assert weblint.project_problems(tmp_path, "a todo app") == []


def test_size_check_counts_lines_not_bytes(tmp_path):
    make(tmp_path, {"a/small.py": "x = 1\n" * 100, "a/big.py": "x = 1\n" * 500})
    text = " ".join(weblint.project_problems(tmp_path / "a"))
    assert "big.py (500 lines)" in text and "small.py" not in text
    assert "Very large" not in " ".join(weblint.project_problems(tmp_path / "a", written={"small.py"}))


def test_scaffold_records_lines_not_characters():
    source = Path(tools.__file__).read_text()
    assert "run.wrote[sandbox.relative(run.wid, file_path)] = len(text)" not in source


def test_edit_matches_despite_trailing_spaces_and_indent():
    text = "    try {\n      const res = await fetch('${apiBase}/api/ai/chat', {\n        method: 'POST',\n        headers: { \n          'Content-Type': 'application/json',\n"
    old = "const res = await fetch('${apiBase}/api/ai/chat', {\n  method: 'POST',\n  headers: {\n"
    new = "const res = await fetch(`${apiBase}/api/ai/chat`, {\n  method: 'POST',\n  headers: {\n"
    changed, problem = tools.replace_once(text, old, new, False, "x.jsx")
    assert problem == ""
    assert "      const res = await fetch(`${apiBase}/api/ai/chat`, {\n        method: 'POST',\n        headers: {\n          'Content-Type'" in changed


def test_loose_edit_refuses_ambiguous_matches():
    text = "  a()\n  b()\n\n  a()\n  b()\n"
    changed, problem = tools.replace_once(text, "a() \nb()", "c()", False, "x.js")
    assert changed is None and "not found" in problem


def test_hint_is_short():
    text = "\n".join("line " + str(i) for i in range(400))
    old = "\n".join("lime " + str(i) for i in range(100, 160))
    hint = tools.nearest_hint(text, old)
    assert hint.count("\n") < 16
