"""Shared test setup: tests never reach the internet for exchange rates."""
import os

os.environ["ACCENOVA_FX_LIVE"] = "0"
