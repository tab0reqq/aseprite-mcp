"""Lua escape hatch (script.py)."""
from conftest import ok, run

from aseprite_mcp.tools import script


def test_run_lua_script_is_disabled_by_default(sprite, monkeypatch):
    monkeypatch.delenv("ASEPRITE_ENABLE_LUA", raising=False)
    out = run(script.run_lua_script('print("hi")', sprite))
    assert out.startswith("run_lua_script is disabled")


def test_run_lua_script_returns_printed_output(sprite, monkeypatch):
    monkeypatch.setenv("ASEPRITE_ENABLE_LUA", "1")
    out = ok(run(script.run_lua_script(
        'local spr = app.activeSprite print("size=" .. spr.width .. "x" .. spr.height)',
        sprite)))
    assert "size=32x32" in out


def test_run_lua_script_rejects_empty(monkeypatch):
    monkeypatch.setenv("ASEPRITE_ENABLE_LUA", "1")
    assert run(script.run_lua_script("  ")) == "Script cannot be empty"
