"""Opens LifeLink in its own window instead of a browser tab.
Run it with: python desktop.py"""
import webview

from app import create_app

if __name__ == "__main__":
    webview.create_window("LifeLink", create_app(sample=True), width=1280, height=820,
                          min_size=(800, 600))
    webview.start()
