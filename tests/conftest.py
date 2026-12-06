"""Shared test set-up. Runs before any test file is imported.

Tests never reach a real model (specs 112, 103, 121), whatever is in a local .env: the model
settings are blanked here, before backend/llm.py reads .env (it never overrides what is set).
"""
import os

for name in ("LLM_PROVIDER", "LLM_API_KEY", "LLM_MODEL", "LLM_VISION_MODEL"):
    os.environ[name] = ""
