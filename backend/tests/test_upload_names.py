"""The phone app's fetch (Expo) URL-encodes file names; uploads keep the real name, Persian included."""
from app.routes.files import clean_name, given_name


def test_encoded_names_are_decoded():
    assert given_name("holiday%20photo.jpg") == "holiday photo.jpg"
    assert given_name("%D9%81%D8%A7%DA%A9%D8%AA%D9%88%D8%B1.pdf") == "فاکتور.pdf"
    assert clean_name(given_name("%D9%81%D8%A7%DA%A9%D8%AA%D9%88%D8%B1.pdf")) == "فاکتور.pdf"


def test_plain_names_are_left_alone():
    assert given_name("report.pdf") == "report.pdf"
    assert given_name("100% done.txt") == "100% done.txt"
    assert given_name("bad%FF.txt") == "bad%FF.txt"
    assert given_name(None) == "file"
