"""Shared test setup: tests never reach the internet for exchange rates."""
import os

os.environ["ACCENOVE_FX_LIVE"] = "0"
