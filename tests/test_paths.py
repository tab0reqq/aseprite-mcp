"""ASEPRITE_ALLOWED_DIRS keeps every tool inside the allowed folders.

These tests never start Aseprite: a refused call must return before it would.
"""
import os

import pytest
from conftest import run

from aseprite_mcp.core import commands, fonts, paths
from aseprite_mcp.tools import canvas, export, preview, view


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    """An allowed folder, a forbidden sibling, and Aseprite that must not run."""
    allowed = tmp_path / "allowed"
    outside = tmp_path / "outside"
    allowed.mkdir()
    outside.mkdir()
    monkeypatch.setenv("ASEPRITE_ALLOWED_DIRS", str(allowed))

    def no_aseprite(args):
        raise AssertionError(f"Aseprite was started for a refused path: {args}")

    monkeypatch.setattr(commands.AsepriteCommand, "run_command", staticmethod(no_aseprite))
    return allowed, outside


def denied(result):
    assert str(result).startswith("Access denied"), result


def test_path_inside_allowed_folder_passes(dirs):
    allowed, _ = dirs
    assert paths.check_path(str(allowed / "hero.aseprite")) is None
    assert paths.check_path(str(allowed / "sub" / "new" / "hero.png")) is None
    assert paths.check_path(str(allowed)) is None


def test_absolute_path_outside_is_refused(dirs):
    _, outside = dirs
    assert paths.check_path(str(outside / "hero.aseprite"))
    assert paths.check_path("/etc/passwd")
    assert paths.check_path(os.path.expanduser("~/.ssh/id_rsa"))


def test_dot_dot_escape_is_refused(dirs):
    allowed, _ = dirs
    assert paths.check_path(str(allowed / ".." / "outside" / "x.png"))


def test_sibling_with_shared_prefix_is_refused(dirs, tmp_path):
    assert paths.check_path(str(tmp_path / "allowed-evil" / "x.png"))


def test_symlink_leading_outside_is_refused(dirs):
    allowed, outside = dirs
    (allowed / "link").symlink_to(outside, target_is_directory=True)
    assert paths.check_path(str(allowed / "link" / "x.png"))


def test_relative_path_resolves_against_cwd(dirs, monkeypatch):
    allowed, outside = dirs
    monkeypatch.chdir(allowed)
    assert paths.check_path("hero.aseprite") is None
    monkeypatch.chdir(outside)
    assert paths.check_path("hero.aseprite")


def test_several_folders_are_allowed(tmp_path, monkeypatch):
    a, b = tmp_path / "a", tmp_path / "b"
    monkeypatch.setenv("ASEPRITE_ALLOWED_DIRS", f"{a}{os.pathsep}{b}")
    assert paths.check_path(str(a / "x.png")) is None
    assert paths.check_path(str(b / "x.png")) is None
    assert paths.check_path(str(tmp_path / "c" / "x.png"))


def test_unset_falls_back_to_default_folder(monkeypatch):
    monkeypatch.delenv("ASEPRITE_ALLOWED_DIRS", raising=False)
    default = os.path.realpath(os.path.expanduser(paths.DEFAULT_ALLOWED_DIR))
    assert paths.allowed_dirs() == [default]
    assert paths.check_path(os.path.join(default, "x.png")) is None
    assert paths.check_path("/etc/passwd")


def test_empty_setting_falls_back_to_default_folder(monkeypatch):
    monkeypatch.setenv("ASEPRITE_ALLOWED_DIRS", "  ")
    assert paths.allowed_dirs() == [os.path.realpath(os.path.expanduser(paths.DEFAULT_ALLOWED_DIR))]


def test_tools_refuse_before_starting_aseprite(dirs):
    allowed, outside = dirs
    inside = str(allowed / "hero.aseprite")
    denied(run(canvas.create_canvas(16, 16, str(outside / "hero.aseprite"))))
    denied(run(export.export_sprite(inside, str(outside / "hero.png"))))
    denied(run(export.import_image_as_layer(inside, str(outside / "photo.png"), "ref")))
    denied(run(export.export_layers(inside, str(outside))))
    denied(run(view.view_sprite(inside, output_filename="/tmp/../etc/x.png")))


def test_keyword_arguments_are_checked(dirs):
    _, outside = dirs
    denied(run(canvas.create_canvas(width=16, height=16, filename=str(outside / "x.aseprite"))))


def test_empty_optional_path_is_not_checked(dirs):
    allowed, _ = dirs
    # view_sprite on a missing file inside the folder: the guard lets it through
    # (output_filename="" is skipped), and the tool reports the missing file.
    out = run(view.view_sprite(str(allowed / "missing.aseprite"), output_filename=""))
    assert "not found" in str(out)


def test_preview_server_outside_is_refused(dirs):
    _, outside = dirs
    denied(run(preview.start_preview_server(str(outside), 8765)))


def test_font_path_outside_is_refused(dirs):
    _, outside = dirs
    font = outside / "evil.ttf"
    font.write_bytes(b"")
    with pytest.raises(fonts.FontError, match="Access denied"):
        fonts.load_font(str(font))


def test_every_path_parameter_is_guarded():
    """Each registered tool with a path argument runs through guard_paths."""
    from aseprite_mcp import mcp

    tools = mcp._tool_manager.list_tools()
    guarded = [t for t in tools if any(paths.is_path_param(p) for p in t.parameters.get("properties", {}))]
    assert guarded
    for t in guarded:
        assert hasattr(t.fn, "__wrapped__"), f"{t.name} is not wrapped by guard_paths"
