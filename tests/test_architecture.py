import ast
import re
import sys
import unittest
from collections.abc import Collection
from graphlib import CycleError, TopologicalSorter
from importlib.util import resolve_name
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "luker_launcher"


def module_identity(path: Path) -> tuple[str, str]:
    """返回模块全名和它相对导入时所在的包。"""
    relative = path.relative_to(ROOT).with_suffix("")
    parts = list(relative.parts)
    is_package = parts[-1] == "__init__"
    if is_package:
        parts.pop()
    module = ".".join(parts)
    package = module if is_package else module.rpartition(".")[0]
    return module, package


def imported_modules(path: Path, text: str, known: Collection[str]) -> list[str]:
    source, package = module_identity(path)
    tree = ast.parse(text, filename=str(path))
    modules: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            try:
                base = resolve_name("." * node.level + (node.module or ""), package)
            except ImportError:  # 相对导入越过顶层包
                continue
            # __init__.py 从本包导入子模块时，包自身不构成自环。
            if not (base == source == package):
                modules.append(base)
            for alias in node.names:
                child = f"{base}.{alias.name}"
                if child in known:  # 普通函数、常量等成员不产生模块依赖
                    modules.append(child)
    return modules


def package_modules() -> dict[str, list[str]]:
    paths = {module_identity(path)[0]: path for path in sorted(PACKAGE.rglob("*.py"))}
    return {
        name: imported_modules(path, path.read_text(encoding="utf-8"), paths)
        for name, path in paths.items()
    }


def non_stdlib_imports(imports: list[str]) -> list[str]:
    return [name for name in imports if name.partition(".")[0] not in sys.stdlib_module_names]


def check_cycles(modules: dict[str, list[str]]) -> None:
    graph = {source: modules.keys() & imports for source, imports in modules.items()}
    TopologicalSorter(graph).prepare()


def imports_under(module: str, prefix: str) -> bool:
    return module == prefix or module.startswith(prefix + ".")


class ArchitectureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.modules = package_modules()

    def assert_no_dependency(self, source_prefix: str, forbidden_prefix: str) -> None:
        for source, imports in self.modules.items():
            if not imports_under(source, source_prefix):
                continue
            for target in imports:
                if imports_under(target, forbidden_prefix):
                    self.fail(f"{source} 不应导入 {target}")

    def test_services_do_not_depend_on_ui_tray_or_application(self):
        for forbidden in (
            "luker_launcher.ui",
            "luker_launcher.tray",
            "luker_launcher.application",
            "tkinter",
            "customtkinter",
        ):
            with self.subTest(forbidden=forbidden):
                self.assert_no_dependency("luker_launcher.services", forbidden)

    def test_log_domain_does_not_depend_on_presentation(self):
        for forbidden in (
            "luker_launcher.ui",
            "luker_launcher.tray",
            "luker_launcher.application",
            "tkinter",
            "customtkinter",
        ):
            with self.subTest(forbidden=forbidden):
                self.assert_no_dependency("luker_launcher.log", forbidden)

    def test_config_does_not_depend_on_presentation(self):
        for forbidden in (
            "luker_launcher.ui",
            "luker_launcher.tray",
            "luker_launcher.application",
        ):
            with self.subTest(forbidden=forbidden):
                self.assert_no_dependency("luker_launcher.config", forbidden)

    def test_lifecycle_coordinator_does_not_depend_on_ui_or_tk(self):
        for forbidden in ('luker_launcher.ui', 'tkinter', 'customtkinter'):
            with self.subTest(forbidden=forbidden):
                self.assert_no_dependency(
                    'luker_launcher.application.lifecycle_coordinator', forbidden
                )

    def test_ui_does_not_depend_on_application(self):
        self.assert_no_dependency("luker_launcher.ui", "luker_launcher.application")

    def test_ctk_private_access_is_isolated(self):
        patterns = (
            r"\._textbox\b",
            r"\._get_widget_scaling\b",
            r"\._canvas\b",
            r"\._draw_engine\b",
            r"\._scrollbar\b",
            r"\._current_height\b",
            r"\._border_spacing\b",
            r"\._hover_state\b",
            r"\._button_color\b",
            r"\._button_hover_color\b",
            r"\._minimum_pixel_length\b",
            r"window_dpi_scaling_dict",
            r"ScalingTracker\.get_window_dpi_scaling",
        )
        for path in sorted((PACKAGE / "ui").rglob("*.py")):
            if path.name == "ctk_adapter.py":
                continue
            text = path.read_text(encoding="utf-8")
            for pattern in patterns:
                if re.search(pattern, text):
                    self.fail(f"{path.relative_to(ROOT)} 直接访问 CTk 私有接口：{pattern}")

    def test_infrastructure_does_not_depend_on_application_or_presentation(self):
        for forbidden in (
            "luker_launcher.application",
            "luker_launcher.ui",
            "luker_launcher.tray",
            "tkinter",
            "customtkinter",
        ):
            with self.subTest(forbidden=forbidden):
                self.assert_no_dependency("luker_launcher.infrastructure", forbidden)

    def test_process_does_not_depend_on_application_or_presentation(self):
        for forbidden in (
            "luker_launcher.application",
            "luker_launcher.ui",
            "luker_launcher.tray",
            "tkinter",
            "customtkinter",
        ):
            with self.subTest(forbidden=forbidden):
                self.assert_no_dependency("luker_launcher.process", forbidden)

    def test_theme_and_paths_only_use_stdlib(self):
        for module in ("luker_launcher.theme", "luker_launcher.paths"):
            self.assertEqual(non_stdlib_imports(self.modules[module]), [], module)

    def test_stdlib_check_rejects_project_and_third_party_imports(self):
        self.assertEqual(
            non_stdlib_imports(
                ["os.path", "collections.abc", "luker_launcher.config", "PIL.Image"]
            ),
            ["luker_launcher.config", "PIL.Image"],
        )

    def test_only_entrypoints_import_bootstrap(self):
        allowed = {"luker_launcher.__main__"}
        for source, imports in self.modules.items():
            if source in allowed:
                continue
            for target in imports:
                if imports_under(target, "luker_launcher.bootstrap"):
                    self.fail(f"{source} 不应导入启动入口 {target}")

    def test_production_code_lives_in_package(self):
        root_modules = sorted(path.name for path in ROOT.glob("*.py"))
        self.assertEqual(root_modules, ["main.py"])

    def test_main_is_a_thin_entrypoint(self):
        text = (ROOT / "main.py").read_text(encoding="utf-8")
        imports = imported_modules(ROOT / "main.py", text, self.modules)

        self.assertEqual(imports, ["luker_launcher.bootstrap.entrypoint"])
        self.assertNotIn("tkinter", text)
        self.assertNotIn("customtkinter", text)

    def test_from_import_includes_submodules_but_not_members_or_aliases(self):
        known = {
            "luker_launcher.services",
            "luker_launcher.services.git",
            "luker_launcher.services.github",
            "luker_launcher.services.npm",
            "luker_launcher.services.version_models",
            "luker_launcher.ui",
            "luker_launcher.ui.ctk_adapter",
        }
        imports = imported_modules(
            PACKAGE / "services/version.py",
            "from luker_launcher.services import git as vcs, github, npm\n"
            "from .version_models import VersionError\n"
            "from ..ui import ctk_adapter as adapter",
            known | {"luker_launcher.ui.buttons"},
        )
        self.assertCountEqual(imports, known)

    def test_relative_import_above_top_level_is_ignored(self):
        imports = imported_modules(
            PACKAGE / "theme.py", "from ... import helper\nfrom ..os import path", self.modules
        )
        self.assertEqual(imports, [])

    def test_package_import_only_cycles_when_child_imports_back(self):
        modules = {"luker_launcher": [], "luker_launcher.theme": []}
        modules["luker_launcher"] = imported_modules(
            PACKAGE / "__init__.py", "from . import theme", modules
        )
        check_cycles(modules)
        modules["luker_launcher.theme"] = ["luker_launcher"]
        with self.assertRaises(CycleError):
            check_cycles(modules)

    def test_no_import_cycles(self):
        try:
            check_cycles(self.modules)
        except CycleError as error:
            self.fail(f"检测到导入环: {' -> '.join(reversed(error.args[1]))}")


if __name__ == "__main__":
    unittest.main()
