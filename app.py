"""Starts LifeLink. The pages are in lifelink/web.py.

On your computer: python app.py
On Vercel: the site imports "app" from this file.
"""
from lifelink.db import open_database
from lifelink.web import create_app

app = create_app(open_database())

if __name__ == "__main__":
    app.run(port=5000)
