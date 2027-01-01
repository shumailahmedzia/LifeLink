"""Starts LifeLink. The pages are in lifelink/web.py.

On your computer: python app.py
On Vercel: the site imports "app" from this file.

START HERE when reading the code. docs/CODE_GUIDE.md explains the whole project.
"""
from lifelink.db import open_database
from lifelink.web import create_app

# 1. open the database   2. build the website on top of it
app = create_app(open_database())

if __name__ == "__main__":
    app.run(port=5000)
