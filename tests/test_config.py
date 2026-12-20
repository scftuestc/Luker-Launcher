import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from luker_launcher.config import DEFAULT_CLOSE_BEHAVIOR, DEFAULT_PORT, Config
from luker_launcher.project import ProjectProfile
from luker_launcher.theme import DEFAULT_THEME, LEGACY_THEME_ALIASES, PRESET_THEMES
from tests.support.projects import isolated_project_environment


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.config_path = Path(self.temp_dir.name) / "launcher_config.json"

    def tearDown(self):
        self.temp_dir.cleanup()

    def _write(self, data) -> None:
        self.config_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def _make_luker_dir(self, port_text: str) -> Path:
        luker_dir = Path(self.temp_dir.name) / "Luker"
        luker_dir.mkdir(exist_ok=True)
        (luker_dir / "config.yaml").write_text(port_text, encoding="utf-8")
        return luker_dir

    def test_default_config_reads_once_on_first_use(self):
        with patch("luker_launcher.config.get_app_dir", return_value=self.config_path.parent):
            config = Config()

        self._write({"theme": "deepseek"})
        self.assertEqual(config.theme_name, "deepseek")
        self._write({"theme": "dagong_white"})
        self.assertEqual(config.theme_name, "deepseek")

    def test_missing_file_uses_defaults(self):
        config = Config(self.config_path)
        self.assertEqual(config.theme_name, DEFAULT_THEME)
        self.assertFalse(config.use_pwa_mode)
        self.assertTrue(config.blur_enabled)
        self.assertEqual(config.close_behavior, DEFAULT_CLOSE_BEHAVIOR)
        self.assertIsNone(config.luker_path)
        self.assertIsNone(config.load_error)

    def test_invalid_json_uses_defaults(self):
        self.config_path.write_text("{not json", encoding="utf-8")
        config = Config(self.config_path)
        self.assertEqual(config.theme_name, DEFAULT_THEME)
        self.assertIsNone(config.luker_path)
        self.assertIsNotNone(config.load_error)

    def test_invalid_json_does_not_log_before_logging_is_configured(self):
        self.config_path.write_text("{not json", encoding="utf-8")

        with self.assertNoLogs("luker_launcher.config", level="WARNING"):
            self.assertIsNotNone(Config(self.config_path).load_error)

    def test_invalid_utf8_config_uses_defaults(self):
        self.config_path.write_bytes(b'{"theme": "\xff"}')

        config = Config(self.config_path)

        self.assertEqual(config.theme_name, DEFAULT_THEME)
        self.assertIsNone(config.luker_path)
        self.assertIsNotNone(config.load_error)

    def test_utf8_bom_config_is_read_normally(self):
        self.config_path.write_bytes(
            b'\xef\xbb\xbf' + json.dumps({"theme": "deepseek"}).encode("utf-8")
        )

        config = Config(self.config_path)

        self.assertEqual(config.theme_name, "deepseek")
        self.assertIsNone(config.load_error)

    def test_non_object_json_uses_defaults(self):
        self.config_path.write_text("[]", encoding="utf-8")

        config = Config(self.config_path)

        self.assertEqual(config.theme_name, DEFAULT_THEME)
        self.assertIsNone(config.luker_path)
        self.assertIsNotNone(config.load_error)

    def test_report_load_error_emits_warning_only_once(self):
        self.config_path.write_text("{not json", encoding="utf-8")
        config = Config(self.config_path)

        with self.assertLogs("luker_launcher.config", level="WARNING") as logs:
            self.assertTrue(config.report_load_error())

        self.assertIn("读取配置失败", logs.output[0])
        self.assertIsNone(config.load_error)
        self.assertFalse(config.report_load_error())

    def test_normalize_drops_wrong_types(self):
        self._write(
            {
                "use_pwa_mode": "false",
                "blur_enabled": "false",
                "close_behavior": "unknown",
                "theme": "unknown",
                "luker_path": 123,
                "unknown_key": True,
            }
        )
        config = Config(self.config_path)
        self.assertFalse(config.use_pwa_mode)
        self.assertTrue(config.blur_enabled)
        self.assertEqual(config.close_behavior, DEFAULT_CLOSE_BEHAVIOR)
        self.assertEqual(config.theme_name, DEFAULT_THEME)
        self.assertIsNone(config.luker_path)

    def test_legacy_theme_ids_are_migrated(self):
        for legacy, current in LEGACY_THEME_ALIASES.items():
            with self.subTest(legacy=legacy):
                self._write({"theme": legacy})
                config = Config(self.config_path)
                self.assertEqual(config.theme_name, current)
                colors = config.get_theme_colors()
                for key, value in colors.items():
                    self.assertEqual(value, PRESET_THEMES[current][key])
                self.assertNotIn("name", colors)

    def test_legacy_theme_id_is_migrated_by_setter(self):
        config = Config(self.config_path)
        config.theme_name = "deep_blue"

        self.assertEqual(config.theme_name, "keji_orange")
        saved = json.loads(self.config_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["theme"], "keji_orange")

    def test_haji_purple_theme_roundtrips(self):
        config = Config(self.config_path)
        config.theme_name = "haji_purple"

        self.assertEqual(config.theme_name, "haji_purple")
        saved = json.loads(self.config_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["theme"], "haji_purple")
        self.assertEqual(Config(self.config_path).theme_name, "haji_purple")

    def test_retired_jingfen_purple_id_falls_back_to_default(self):
        self._write({"theme": "jingfen_purple"})
        config = Config(self.config_path)

        self.assertEqual(config.theme_name, DEFAULT_THEME)
        self.assertNotIn("jingfen_purple", LEGACY_THEME_ALIASES)

    def test_legacy_path_key_is_supported(self):
        self._write({"sillytavern_path": "D:/Old/Luker"})
        config = Config(self.config_path)
        self.assertEqual(config.luker_path, "D:/Old/Luker")

        config.luker_path = "D:/New/Luker"
        saved = json.loads(self.config_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["luker_path"], "D:/New/Luker")
        self.assertNotIn("sillytavern_path", saved)

    def test_legacy_gcl_keys_are_ignored_and_removed_on_save(self):
        self._write(
            {
                "luker_path": "D:/Luker",
                "gcl_enabled": True,
                "gcl_bat_path": "D:/Old/start.bat",
                "gcl_url": "http://127.0.0.1:7861/",
                "blur_enabled": True,
            }
        )
        config = Config(self.config_path)
        self.assertEqual(config.luker_path, "D:/Luker")
        self.assertTrue(config.blur_enabled)

        config.blur_enabled = False

        saved = json.loads(self.config_path.read_text(encoding="utf-8"))
        self.assertFalse(any(key.startswith("gcl_") for key in saved))
        self.assertEqual(saved["luker_path"], "D:/Luker")
        self.assertFalse(saved["blur_enabled"])

    def test_theme_callbacks_isolate_failure_and_allow_repeated_removal(self):
        config = Config(self.config_path)
        calls = []

        def fail(_colors):
            raise RuntimeError("callback failed")

        config.add_theme_change_callback(fail)
        config.add_theme_change_callback(calls.append)
        with self.assertLogs("luker_launcher.config", level="ERROR") as logs:
            config.theme_name = "deepseek"
        self.assertIn("主题回调执行失败", logs.output[0])
        self.assertEqual(calls, [config.get_theme_colors()])

        config.remove_theme_change_callback(fail)
        config.remove_theme_change_callback(calls.append)
        config.remove_theme_change_callback(calls.append)
        config.theme_name = "keji_orange"
        self.assertEqual(len(calls), 1)

    def test_blur_callback_can_be_removed(self):
        config = Config(self.config_path)
        calls = []

        def callback(enabled):
            calls.append(enabled)

        config.add_blur_change_callback(callback)
        config.blur_enabled = False
        self.assertEqual(calls, [False])

        config.remove_blur_change_callback(callback)
        config.blur_enabled = True
        self.assertEqual(calls, [False])

    def test_close_behavior_roundtrips(self):
        config = Config(self.config_path)
        config.close_behavior = "tray"

        saved = json.loads(self.config_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["close_behavior"], "tray")

        reloaded = Config(self.config_path)
        self.assertEqual(reloaded.close_behavior, "tray")

    def test_invalid_close_behavior_is_ignored(self):
        config = Config(self.config_path)
        config.close_behavior = "tray"
        config.close_behavior = "invalid"

        self.assertEqual(config.close_behavior, "tray")
        saved = json.loads(self.config_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["close_behavior"], "tray")

    def test_close_behavior_callback_can_be_removed(self):
        config = Config(self.config_path)
        calls = []

        def callback(value):
            calls.append(value)

        config.add_close_behavior_change_callback(callback)
        config.close_behavior = "exit"
        self.assertEqual(calls, ["exit"])

        config.remove_close_behavior_change_callback(callback)
        config.close_behavior = "ask"
        self.assertEqual(calls, ["exit"])

    def test_blur_enabled_roundtrips(self):
        config = Config(self.config_path)
        config.blur_enabled = False

        saved = json.loads(self.config_path.read_text(encoding="utf-8"))
        self.assertFalse(saved["blur_enabled"])
        self.assertFalse(self.config_path.with_name(self.config_path.name + ".tmp").exists())

        reloaded = Config(self.config_path)
        self.assertFalse(reloaded.blur_enabled)

    def test_dagong_white_disables_blur_but_keeps_saved_preference(self):
        self._write({"theme": "dagong_white", "blur_enabled": True})
        config = Config(self.config_path)

        self.assertFalse(config.blur_available)
        self.assertFalse(config.blur_enabled)

        config.theme_name = "keji_orange"

        self.assertTrue(config.blur_available)
        self.assertTrue(config.blur_enabled)

    def test_save_is_atomic_and_roundtrips(self):
        config = Config(self.config_path)
        config.theme_name = "deepseek"
        config.use_pwa_mode = True

        saved = json.loads(self.config_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["theme"], "deepseek")
        self.assertTrue(saved["use_pwa_mode"])
        self.assertFalse(self.config_path.with_name(self.config_path.name + ".tmp").exists())

        reloaded = Config(self.config_path)
        self.assertEqual(reloaded.theme_name, "deepseek")
        self.assertTrue(reloaded.use_pwa_mode)

    def test_theme_colors_are_copies(self):
        config = Config(self.config_path)
        colors = config.get_theme_colors()
        colors["bg"] = "#000000"
        self.assertNotEqual(PRESET_THEMES[DEFAULT_THEME]["bg"], "#000000")

    def test_manual_browser_target_uses_project_port_even_for_legacy_path(self):
        root = self._make_luker_dir("port: 8123")
        package = root / "package.json"
        package.write_text('{"name":"sillytavern"}', encoding="utf-8")
        self._write({"sillytavern_path": str(root)})
        config = Config(self.config_path)
        with isolated_project_environment(LUKER_PORT="8900", SILLYTAVERN_PORT="8700"):
            self.assertEqual(
                config.get_browser_target(), (ProjectProfile.SILLYTAVERN, "http://127.0.0.1:8700")
            )
            os.environ["SILLYTAVERN_PORT"] = "invalid"
            self.assertIsNone(config.get_server_url())
            del os.environ["SILLYTAVERN_PORT"]
            self.assertEqual(config.get_server_url(), "http://127.0.0.1:8123")
            package.write_text('{"name":"@funnycups/luker"}', encoding="utf-8")
            self.assertEqual(
                config.get_browser_target(), (ProjectProfile.LUKER, "http://127.0.0.1:8900")
            )

    def _browser_config(self, project: ProjectProfile, yaml: str) -> Config:
        root = self._make_luker_dir(yaml)
        (root / "package.json").write_text(json.dumps({"name": project.value}), encoding="utf-8")
        self._write({"luker_path": str(root)})
        return Config(self.config_path)

    @isolated_project_environment()
    def test_https_browser_override_leaves_server_port_unchanged(self):
        for project in (ProjectProfile.LUKER, ProjectProfile.SILLYTAVERN):
            with self.subTest(project=project):
                config = self._browser_config(
                    project,
                    "browserLaunch:\n  hostname: 'chat.example.org' # browser only\n"
                    '  port: "8443"\nport: 8123\nssl:\n  enabled: true # TLS\n',
                )
                self.assertEqual(
                    config.get_browser_target(), (project, "https://chat.example.org:8443")
                )
                self.assertEqual(config.get_server_port(), 8123)

    @isolated_project_environment()
    def test_ssl_environment_matches_node_for_probe_and_browser(self):
        for project, key in (
            (ProjectProfile.LUKER, "LUKER_SSL_ENABLED"),
            (ProjectProfile.SILLYTAVERN, "SILLYTAVERN_SSL_ENABLED"),
        ):
            config = self._browser_config(project, "port: 8123\nssl:\n  enabled: true\n")
            for value, scheme in (
                ("1", "https"),
                ("0", "https"),
                ("off", "https"),
                (" ", "https"),
                (" FaLsE ", "http"),
                ("", "http"),
            ):
                with self.subTest(project=project, value=value):
                    os.environ[key] = value
                    port, address = config.get_server_options(project)
                    expected = f"{scheme}://127.0.0.1:8123"
                    self.assertEqual(address.probe_url(port), expected)
                    self.assertEqual(config.get_browser_target(), (project, expected))
            del os.environ[key]

    @isolated_project_environment(
        LUKER_SSL_ENABLED="false",
        SILLYTAVERN_SSL_ENABLED="1",
        LUKER_BROWSER_LAUNCH_AVOID_LOCALHOST="1",
        SILLYTAVERN_BROWSERLAUNCH_AVOIDLOCALHOST="false",
        SILLYTAVERN_PROTOCOL_IPV6="true",
    )
    def test_dual_stack_browser_uses_project_boolean_overrides(self):
        config = self._browser_config(ProjectProfile.LUKER, "port: 8123\n")
        self.assertEqual(config.get_server_url(), "http://[::1]:8123")
        port, address = config.get_server_options(ProjectProfile.LUKER)
        self.assertEqual(address.probe_url(port), "http://127.0.0.1:8123")
        del os.environ["LUKER_SSL_ENABLED"]
        self.assertEqual(config.get_server_url(), "https://[::1]:8123")
        config = self._browser_config(ProjectProfile.SILLYTAVERN, "port: 8123\n")
        self.assertEqual(config.get_server_url(), "https://localhost:8123")
        os.environ["SILLYTAVERN_BROWSERLAUNCH_AVOIDLOCALHOST"] = "1"
        self.assertEqual(config.get_server_url(), "https://[::1]:8123")
        # protocol.ipv6 只接受 true、false 或 auto，不按通用布尔值转换。
        os.environ["SILLYTAVERN_PROTOCOL_IPV6"] = "1"
        self.assertEqual(config.get_server_url(), "https://127.0.0.1:8123")

    @isolated_project_environment(SILLYTAVERN_PORT="9191")
    def test_ipv6_auto_browser_inherits_effective_server_port(self):
        config = self._browser_config(
            ProjectProfile.SILLYTAVERN,
            "port: 8123\nprotocol:\n    ipv4: false\n    ipv6: true\n"
            "browserLaunch:\n  hostname: 'auto'\n  port: -1 # inherit\n",
        )
        self.assertEqual(
            config.get_browser_target(), (ProjectProfile.SILLYTAVERN, "http://[::1]:9191")
        )

    @isolated_project_environment()
    def test_luker_browser_environment_priority_is_rechecked_with_cached_yaml(self):
        config = self._browser_config(ProjectProfile.LUKER, "browserLaunch:\n  port: 8001\n")
        os.environ.update(
            LUKER_BROWSERLAUNCH_PORT="8004",
            LUKER_BROWSER_LAUNCH_PORT="8003",
            SILLYTAVERN_BROWSERLAUNCH_PORT="8002",
            SILLYTAVERN_BROWSER_LAUNCH_PORT="8005",
        )
        for key, port in (
            ("LUKER_BROWSERLAUNCH_PORT", 8004),
            ("LUKER_BROWSER_LAUNCH_PORT", 8003),
            ("SILLYTAVERN_BROWSERLAUNCH_PORT", 8002),
            ("SILLYTAVERN_BROWSER_LAUNCH_PORT", 8005),
        ):
            self.assertEqual(
                config.get_browser_target(), (ProjectProfile.LUKER, f"http://127.0.0.1:{port}")
            )
            del os.environ[key]
        self.assertEqual(
            config.get_browser_target(), (ProjectProfile.LUKER, "http://127.0.0.1:8001")
        )

    @isolated_project_environment()
    def test_sillytavern_ignores_luker_browser_environment(self):
        config = self._browser_config(
            ProjectProfile.SILLYTAVERN, "browserLaunch:\n  hostname: local.example\n  port: 8123\n"
        )
        os.environ.update(
            LUKER_BROWSERLAUNCH_HOSTNAME="luker.example",
            LUKER_BROWSER_LAUNCH_PORT="9000",
            LUKER_SSL_ENABLED="true",
            SILLYTAVERN_BROWSERLAUNCH_HOSTNAME="st.example",
        )
        self.assertEqual(
            config.get_browser_target(), (ProjectProfile.SILLYTAVERN, "http://st.example:8123")
        )

    @isolated_project_environment()
    def test_browser_hostname_rejects_paths_and_user_info(self):
        for name in ("host.example/path", "local@host.example", "https://host.example"):
            with self.subTest(name=name):
                config = self._browser_config(
                    ProjectProfile.LUKER, f"port: 8123\nbrowserLaunch:\n  hostname: '{name}'\n"
                )
                self.assertEqual(
                    config.get_browser_target(), (ProjectProfile.LUKER, "http://127.0.0.1:8123")
                )

    def test_server_port_reads_only_top_level(self):
        luker_dir = Path(self.temp_dir.name) / "Luker"
        luker_dir.mkdir()
        (luker_dir / "Start.bat").write_text("", encoding="utf-8")
        (luker_dir / "server.js").write_text("", encoding="utf-8")
        (luker_dir / "config.yaml").write_text(
            "port: 8123\nbrowserLaunch:\n  port: 9999\n",
            encoding="utf-8",
        )

        config = Config(self.config_path)
        config.luker_path = str(luker_dir)
        self.assertEqual(config.get_server_port(), 8123)

    def test_invalid_port_falls_back_to_default(self):
        luker_dir = Path(self.temp_dir.name) / "Luker"
        luker_dir.mkdir()
        (luker_dir / "Start.bat").write_text("", encoding="utf-8")
        (luker_dir / "server.js").write_text("", encoding="utf-8")
        (luker_dir / "config.yaml").write_text("port: 70000\n", encoding="utf-8")

        config = Config(self.config_path)
        config.luker_path = str(luker_dir)
        self.assertEqual(config.get_server_port(), DEFAULT_PORT)

    def test_valid_luker_path_accepts_regular_files(self):
        luker_dir = Path(self.temp_dir.name) / "Luker"
        luker_dir.mkdir()
        (luker_dir / "Start.bat").write_text("", encoding="utf-8")
        (luker_dir / "server.js").write_text("", encoding="utf-8")

        config = Config(self.config_path)
        self.assertTrue(config.is_valid_luker_path(str(luker_dir)))

    def test_luker_path_rejects_directories_named_like_files(self):
        luker_dir = Path(self.temp_dir.name) / "Luker"
        luker_dir.mkdir()
        (luker_dir / "Start.bat").mkdir()
        (luker_dir / "server.js").mkdir()

        config = Config(self.config_path)
        self.assertFalse(config.is_valid_luker_path(str(luker_dir)))

    def test_luker_path_requires_both_files(self):
        luker_dir = Path(self.temp_dir.name) / "Luker"
        luker_dir.mkdir()
        (luker_dir / "Start.bat").write_text("", encoding="utf-8")

        config = Config(self.config_path)
        self.assertFalse(config.is_valid_luker_path(str(luker_dir)))

    def test_invalid_utf8_luker_config_yaml_falls_back(self):
        luker_dir = Path(self.temp_dir.name) / "Luker"
        luker_dir.mkdir()
        (luker_dir / "config.yaml").write_bytes(b"port: 8123\n\xff")
        config = Config(self.config_path)
        config.luker_path = str(luker_dir)

        self.assertEqual(config.get_server_port(), DEFAULT_PORT)

    def test_luker_config_yaml_with_bom_is_read(self):
        luker_dir = Path(self.temp_dir.name) / "Luker"
        luker_dir.mkdir()
        (luker_dir / "config.yaml").write_bytes(b"\xef\xbb\xbfport: 8125\n")
        config = Config(self.config_path)
        config.luker_path = str(luker_dir)

        self.assertEqual(config.get_server_port(), 8125)

    def test_oversized_port_number_falls_back_without_raising(self):
        luker_dir = self._make_luker_dir("port: " + "9" * 5000 + "\n")
        config = Config(self.config_path)
        config.luker_path = str(luker_dir)

        self.assertEqual(config.get_server_port(), DEFAULT_PORT)

    def test_server_port_is_cached_until_file_changes(self):
        luker_dir = self._make_luker_dir("port: 8123\n")
        config_yaml = luker_dir / "config.yaml"
        config = Config(self.config_path)
        config.luker_path = str(luker_dir)
        original = Path.read_text
        reads: list[Path] = []

        def counting_read(path_obj, *args, **kwargs):
            reads.append(path_obj)
            return original(path_obj, *args, **kwargs)

        with patch.object(Path, "read_text", new=counting_read):
            self.assertEqual(config.get_server_port(), 8123)
            self.assertEqual(config.get_server_port(), 8123)

        self.assertEqual(reads, [config_yaml])

        config_yaml.write_text("port: 8124\n", encoding="utf-8")
        stat = config_yaml.stat()
        os.utime(config_yaml, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))

        with patch.object(Path, "read_text", new=counting_read):
            self.assertEqual(config.get_server_port(), 8124)

        self.assertEqual(len(reads), 2)

    def test_missing_luker_config_yaml_warns_once(self):
        luker_dir = Path(self.temp_dir.name) / "Luker"
        luker_dir.mkdir()
        config = Config(self.config_path)
        config.luker_path = str(luker_dir)

        with self.assertLogs("luker_launcher.config", level="WARNING") as logs:
            self.assertEqual(config.get_server_port(), DEFAULT_PORT)
            self.assertEqual(config.get_server_port(), DEFAULT_PORT)

        self.assertEqual(len(logs.output), 1)

    def test_port_recovers_after_luker_config_appears(self):
        luker_dir = Path(self.temp_dir.name) / "Luker"
        luker_dir.mkdir()
        config = Config(self.config_path)
        config.luker_path = str(luker_dir)

        with self.assertLogs("luker_launcher.config", level="WARNING"):
            self.assertEqual(config.get_server_port(), DEFAULT_PORT)

        (luker_dir / "config.yaml").write_text("port: 8123\n", encoding="utf-8")

        self.assertEqual(config.get_server_port(), 8123)

    def test_null_byte_luker_path_falls_back(self):
        self._write({"luker_path": "C:/bad\u0000x"})
        config = Config(self.config_path)

        self.assertEqual(config.get_server_port(), DEFAULT_PORT)

    def test_save_with_unencodable_value_cleans_temp_file(self):
        config = Config(self.config_path)
        temp_path = self.config_path.with_name(self.config_path.name + ".tmp")

        config.pwa_app_id = "\ud800"

        self.assertFalse(temp_path.exists())

    def test_save_failure_keeps_value_in_memory_and_logs_error(self):
        config = Config(self.config_path)
        blocked = Path(self.temp_dir.name) / "blocked.json"
        blocked.mkdir()
        config.config_path = blocked

        with self.assertLogs("luker_launcher.config", level="ERROR") as logs:
            config.theme_name = "deepseek"

        self.assertEqual(config.theme_name, "deepseek")
        self.assertIn("保存配置失败", logs.output[0])

    def test_unknown_keys_are_dropped_when_saving(self):
        self._write({"luker_path": "D:/Luker", "future_key": {"nested": True}})
        config = Config(self.config_path)

        config.use_pwa_mode = True

        saved = json.loads(self.config_path.read_text(encoding="utf-8"))
        self.assertNotIn("future_key", saved)
        self.assertEqual(saved["luker_path"], "D:/Luker")


if __name__ == "__main__":
    unittest.main()
